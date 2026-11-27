"""Record the Python events delivered alongside the IDE debugger for one script run."""
import atexit
import itertools
import json
import os
import re
import runpy
import sys
import threading
import tokenize
import types
from functools import lru_cache
from pathlib import Path


HELPER = Path(__file__).resolve()
PRIVATE = re.compile(r"passw|secret|token|credential|api_?key|authorization", re.I)


def preview(value, depth=0):
    kind = type(value)
    if value is None or kind is bool or kind is float:
        return repr(value)
    if kind is int:
        return str(value) if value.bit_length() <= 128 else "<large integer>"
    if kind is str:
        return repr(value[:96]) + ("…" if len(value) > 96 else "")
    if (kind is dict or kind is list or kind is tuple) and depth < 2:
        if kind is dict:
            items = []
            for key, item in tuple(itertools.islice(value.items(), 6)):
                shown = "<redacted>" if type(key) is str and PRIVATE.search(key) else preview(item, depth + 1)
                items.append(f"{preview(key, depth + 1)}: {shown}")
            left, right = "{", "}"
        else:
            items = [preview(item, depth + 1) for item in value[:6]]
            left, right = ("[", "]") if kind is list else ("(", ")")
        if len(value) > 6:
            items.append(f"… ({len(value)} items)")
        return left + ", ".join(items) + right
    return "<opaque>"


def local_values(frame, redacted):
    names = {}
    for name, value in list(frame.f_locals.items()):
        if type(name) is not str or name.startswith("__"):
            continue
        if redacted or PRIVATE.search(name):
            names[name] = "<redacted>"
            continue
        names[name] = preview(value)
        if name != "self" or type(type(value)) is not type:
            continue
        # Inspect ordinary instance storage without calling user-defined properties or __getattr__.
        cls = type(value)
        for base in type.__getattribute__(cls, "__mro__"):
            descriptor = type.__getattribute__(base, "__dict__").get("__dict__")
            if type(descriptor) is types.GetSetDescriptorType:
                fields = descriptor.__get__(value, cls)
                if type(fields) is dict:
                    for field, item in tuple(itertools.islice(fields.items(), 24)):
                        if type(field) is str:
                            names["self." + field] = "<redacted>" if PRIVATE.search(field) else preview(item)
                break
    return names


def encoded(value):
    # This JSON is embedded in an HTML script data block.
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")


class Capture:
    def __init__(self, root, folder, entry):
        self.root, self.folder, self.entry = root, folder, entry
        self.sources = {}
        self.source_text = {}
        self.active = {}
        self.calls = itertools.count(1)
        self.events = 0
        self.redacted = os.environ.get("ARG_ORIGIN_VALUES") == "redacted"
        self.pid = os.getpid()
        self.codes = {}
        self.log = None
        self.lock = threading.RLock()
        self.closed = False
        self.failure = None

    @lru_cache(maxsize=4096)
    def source(self, filename):
        if filename.startswith("<") or not filename.endswith((".py", ".pyw")):
            return None
        path = Path(filename).resolve()
        if path == HELPER or not path.is_relative_to(self.root) or path.is_relative_to(self.folder):
            return None
        name = path.relative_to(self.root).as_posix()
        if name in self.sources:
            return name
        try:
            with tokenize.open(path) as stream:
                code = stream.read()
                self.source_text[name] = code
                self.sources[name] = code.removesuffix("\n").split("\n") if code else []
        except (OSError, SyntaxError, UnicodeError):
            self.sources[name] = []
        return name

    def listen(self, kind):
        def callback(code, offset, *args):
            if os.getpid() != self.pid:
                return
            frame = sys._getframe(1)
            self.record(frame, kind, code, offset, args)
        return callback

    def record(self, frame, kind, code, offset, args):
        with self.lock:
            if self.closed or self.failure:
                return
            try:
                self.observe(frame, kind, code, offset, args)
            except Exception as error:
                self.failure = type(error).__name__
                print(f"Execution Playback stopped recording ({self.failure}).", file=sys.stderr)

    def observe(self, frame, kind, code, offset, args):
        file = self.source(code.co_filename)
        if file is None:
            return
        key = id(frame)
        if kind == "call" or key not in self.active:
            self.active[key] = next(self.calls)
        if id(code) not in self.codes:
            sys.monitoring.set_local_events(self.tool, code, self.local_events)
            self.codes[id(code)] = code
        stack = []
        parent = frame.f_back
        while parent is not None:
            caller = self.active.get(id(parent))
            if caller is not None:
                stack.append(caller)
            parent = parent.f_back
        line = offset if kind == "line" else frame.f_lineno
        names = local_values(frame, self.redacted)
        row = dict(id=self.events + 1, kind=kind, file=file, line=line, function=code.co_qualname,
                   call=self.active[key], parent=stack[0] if stack else None, stack=stack, thread=threading.get_ident(),
                   locals=names)
        if kind in ("exception", "unwind", "throw"):
            row["exception"] = type.__getattribute__(type(args[0]), "__name__")
        if kind in ("return", "yield"):
            row["value"] = "<redacted>" if self.redacted or PRIVATE.search(code.co_name) else preview(args[0])
        self.log.write(encoded(row) + "\n")
        self.events += 1
        if kind in ("return", "unwind"):
            self.active.pop(key, None)

    @staticmethod
    @lru_cache(maxsize=2048)
    def lines_by_offset(code):
        return {offset: line for start, end, line in code.co_lines() for offset in range(start, end, 2)}

    def jump(self, code, offset, destination):
        # LINE alone omits a debugger step when a loop jumps back on the same source line.
        if destination > offset or os.getpid() != self.pid:
            return
        lines = self.lines_by_offset(code)
        line = lines.get(destination)
        if line is not None and line == lines.get(offset):
            frame = sys._getframe(1)
            self.record(frame, "line", code, line, ())

    def start(self):
        mon = sys.monitoring
        for tool in (3, 4):
            try:
                mon.use_tool_id(tool, "Execution Playback")
                break
            except ValueError:
                continue
        else:
            raise RuntimeError("No free CPython monitoring slot for Execution Playback")
        self.tool = tool
        ev = mon.events
        callbacks = {ev.PY_START: "call", ev.PY_RESUME: "resume", ev.PY_THROW: "throw",
                     ev.LINE: "line", ev.PY_RETURN: "return", ev.PY_YIELD: "yield",
                     ev.RAISE: "exception", ev.PY_UNWIND: "unwind"}
        branches = (ev.BRANCH_LEFT, ev.BRANCH_RIGHT) if hasattr(ev, "BRANCH_LEFT") else (ev.BRANCH,)
        for flag in (ev.JUMP, *branches):
            mon.register_callback(tool, flag, self.jump)
        self.local_events = ev.LINE | ev.PY_RETURN | ev.PY_YIELD | ev.JUMP
        for flag in branches:
            self.local_events |= flag
        self.log = (self.folder / "steps.jsonl").open("x", encoding="utf-8")
        for flag, kind in callbacks.items():
            mon.register_callback(tool, flag, self.listen(kind))
        mon.set_events(tool, ev.PY_START | ev.PY_RESUME | ev.PY_THROW | ev.RAISE | ev.PY_UNWIND)

    def finish(self, outcome):
        with self.lock:
            self.closed = True
        if self.failure:
            outcome = "Incomplete recording (" + self.failure + ")"
        mon = sys.monitoring
        mon.set_events(self.tool, 0)
        for code in self.codes.values():
            mon.set_local_events(self.tool, code, 0)
        mon.free_tool_id(self.tool)
        self.log.close()
        meta = dict(entry=self.entry, outcome=outcome, count=self.events, sources=self.sources,
                    sourceText=self.source_text, pythonVersion=sys.version.split()[0])
        (self.folder / "recording.json").write_text(encoded(meta), encoding="utf-8")
        template = HELPER.with_name("viewer_template.html").read_text(encoding="utf-8")
        before, after = template.split("__EXECUTION_DATA__")
        tmp = self.folder / "playback.tmp"
        with tmp.open("w", encoding="utf-8") as html, (self.folder / "steps.jsonl").open(encoding="utf-8") as steps:
            html.write(before + '{"recording":' + encoded(meta) + ',"events":[')
            for i, step in enumerate(steps):
                if i:
                    html.write(",")
                html.write(step)
            html.write("]}" + after)
        tmp.replace(self.folder / "execution_playback.html")


def main():
    root, folder, script = (Path(x).resolve() for x in sys.argv[1:4])
    if not hasattr(sys, "monitoring") or sys.version_info[:2] not in ((3, 12), (3, 13), (3, 14), (3, 15)):
        raise SystemExit("Execution Playback requires a local CPython 3.12–3.15 interpreter.")
    if not getattr(sys, "_is_gil_enabled", lambda: True)():
        raise SystemExit("Execution Playback requires a GIL-enabled interpreter.")
    trace = Capture(root, folder, script.name)
    sys.argv = [str(script), *sys.argv[4:]]
    sys.path[0] = str(script.parent)
    trace.start()
    outcome = "Entry script finished"

    def finish():
        if os.getpid() == trace.pid:
            trace.finish(outcome)

    atexit.register(finish)
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as error:
        outcome = "Exited" if error.code is None else "Exited with " + preview(error.code)
        raise
    except BaseException as error:
        outcome = "Stopped with " + type.__getattribute__(type(error), "__name__")
        raise


if __name__ == "__main__":
    main()
