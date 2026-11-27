import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CAPTURE = Path(__file__).resolve().parents[1] / "src/main/resources/playback/capture.py"
VALIDATE = Path(__file__).with_name("validate_viewer.cjs")
SCRIPT = """import sys
from helper import sequence
def total():
    n = 0
    for _ in range(4): n += 1
    while n < 7: n += 1
    return n
assert total() == 7
for number in sequence():
    print(number)
api_key = 'hidden-' + 'value'
user_text = '</script><b>hello</b>'
print(sys.argv[1])
raise ValueError('expected')
"""
HELPER = """def sequence():
    yield 1
    yield 2
"""


class PlaybackTest(unittest.TestCase):
    def test_recording_and_viewer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src, output = root / "src", root / "capture"
            src.mkdir()
            output.mkdir()
            (src / "main.py").write_text(SCRIPT)
            (src / "helper.py").write_text(HELPER)
            result = subprocess.run([sys.executable, CAPTURE, src, output, src / "main.py", "my argument"],
                                    text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "1\n2\nmy argument\n")
            self.assertIn("ValueError: expected", result.stderr)
            meta = json.loads((output / "recording.json").read_text())
            self.assertEqual(meta["outcome"], "Stopped with ValueError")
            self.assertEqual(meta["sources"], {"main.py": SCRIPT.splitlines(), "helper.py": HELPER.splitlines()})
            raw = (output / "steps.jsonl").read_text()
            self.assertNotIn("hidden-value", raw)
            self.assertNotIn("</script>", raw)
            events = list(map(json.loads, raw.splitlines()))
            self.assertEqual([e["id"] for e in events], list(range(1, len(events) + 1)))
            self.assertEqual(meta["count"], len(events))
            # CPython changed the bytecode for the final while-condition check in 3.14.
            # Compare with this interpreter's own debugger line stream.
            reference = []
            def trace(frame, kind, arg):
                if kind == "line" and frame.f_code.co_name == "total":
                    reference.append(frame.f_lineno)
                return trace
            total = SCRIPT[SCRIPT.index("def total"):SCRIPT.index("assert total")]
            namespace = {}
            exec(compile("\n\n" + total, "reference.py", "exec"), namespace)
            previous = sys.gettrace()
            try:
                sys.settrace(trace)
                namespace["total"]()
            finally:
                sys.settrace(previous)
            self.assertEqual([e["line"] for e in events if e["function"] == "total" and e["kind"] == "line"], reference)
            gen = [e for e in events if e["function"] == "sequence"]
            self.assertEqual(len({e["call"] for e in gen}), 1)
            self.assertEqual([e["value"] for e in gen if e["kind"] == "yield"], ["1", "2"])
            self.assertEqual(events[-1]["kind"], "unwind")
            html = output / "execution_playback.html"
            self.assertNotIn("</script><b>hello", html.read_text())
            subprocess.run(["node", VALIDATE, html], check=True)

    def test_redacted_and_worker_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            output = src / "results"
            output.mkdir()
            target = src / "thread.py"
            target.write_text("import threading, time\ndef work():\n    time.sleep(.05)\n    result = 'worker'\n    return result\nthreading.Thread(target=work).start()\n")
            subprocess.run([sys.executable, CAPTURE, src, output, target], check=True,
                           env=dict(os.environ, ARG_ORIGIN_VALUES="redacted"))
            events = list(map(json.loads, (output / "steps.jsonl").read_text().splitlines()))
            end = [e for e in events if e["kind"] == "return" and e["function"] == "work"]
            self.assertEqual(len(end), 1)
            self.assertEqual(end[0]["value"], "<redacted>")
            self.assertEqual(end[0]["locals"]["result"], "<redacted>")


if __name__ == "__main__":
    unittest.main()
