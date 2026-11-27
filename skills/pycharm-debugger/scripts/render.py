#!/usr/bin/env python3
"""Validate a saved Execution Lab bundle and write a self-contained viewer."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.error import URLError
from urllib.request import Request, urlopen


RESOURCE_ROOT = Path(__file__).resolve().parents[1] / "templates"
VALIDATE = r"""
const fs = require('node:fs');
const vm = require('node:vm');
(async () => {
  const template = fs.readFileSync(process.argv[1], 'utf8');
  const core = [...template.matchAll(/<script>([\s\S]*?)<\/script>/g)]
    .map(match => match[1]).find(script => script.startsWith('/* Execution recording v1.0.'));
  if (!core) throw new Error('Missing recording validator in template');
  const sandbox = {module: {exports: {}}, require, process};
  vm.runInNewContext(core, sandbox, {timeout: 10000});
  const bundle = JSON.parse(fs.readFileSync(0, 'utf8'));
  const api = sandbox.module.exports;
  const validation = api.validateBundle(bundle);
  if (!validation.ok) throw new Error(validation.errors.slice(0, 12).join('\n'));
  const hashes = await api.verifySourceHashes(bundle);
  if (!hashes.ok) throw new Error(hashes.errors.slice(0, 12).join('\n'));
})().catch(error => {console.error(error.message); process.exitCode = 1;});
"""


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"Duplicate JSON property {key!r}")
        value[key] = item
    return value


def publish_new(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary = Path(temp.name)
        try:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
            os.link(temporary, path)
        finally:
            temporary.unlink()


def load_json(text):
    return json.loads(text, object_pairs_hook=unique_object,
                      parse_constant=lambda value: invalid_constant(value))


def invalid_constant(value):
    raise ValueError(f"Unsupported JSON number {value}")


def validate_bundle(bundle, template_path):
    node = shutil.which("node")
    if not node:
        raise ValueError("Node.js is required for the recording validator. No npm packages are needed.")
    result = subprocess.run(
        [node, "-e", VALIDATE, str(template_path)],
        input=json.dumps(bundle, ensure_ascii=True, allow_nan=False),
        text=True, capture_output=True, timeout=60,
    )
    if result.returncode:
        raise ValueError("Recording validation failed\n" + result.stderr.strip())


def verify_dependency(data, spec):
    if hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Handlebars SHA-256 differs from templates/dependencies.json")
    text = data.decode("utf-8")
    if re.search(r"</script", text, re.IGNORECASE):
        raise ValueError("Handlebars contains a closing script tag")
    return text


def handlebars(args):
    spec = load_json((RESOURCE_ROOT / "dependencies.json").read_text())["handlebars"]
    if args.handlebars_file:
        return verify_dependency(args.handlebars_file.read_bytes(), spec)
    cached = args.cache_dir / f"handlebars-{spec['version']}.min.js"
    if cached.exists():
        return verify_dependency(cached.read_bytes(), spec)
    if args.offline:
        raise ValueError(f"No verified Handlebars cache at {cached}. Use --handlebars-file or run once online.")
    request = Request(spec["url"], headers={"User-Agent": "execution-lab/1.0"})
    with urlopen(request, timeout=30) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Unexpectedly large Handlebars download")
    text = verify_dependency(data, spec)
    try:
        publish_new(cached, data)
    except FileExistsError:
        verify_dependency(cached.read_bytes(), spec)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path, help="Exported Execution Lab protocol 1.0 JSON")
    parser.add_argument("output", type=Path, help="New HTML file to create")
    parser.add_argument("--cache-dir", type=Path,
                        default=Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "pycharm-debugger")
    parser.add_argument("--handlebars-file", type=Path, help="Use a local dependency with the pinned SHA-256")
    parser.add_argument("--offline", action="store_true", help="Require a cached or supplied dependency")
    args = parser.parse_args()
    try:
        if os.path.lexists(args.output):
            raise ValueError(f"Output already exists: {args.output}")
        bundle = load_json(args.bundle.read_text(encoding="utf-8"))
        template_path = RESOURCE_ROOT / "execution_lab.html"
        template = template_path.read_text(encoding="utf-8")
        for marker in ("__PLAYBACK_CATALOG__", "__HANDLEBARS_CDN__"):
            if template.count(marker) != 1:
                raise ValueError(f"Expected one {marker} marker in template")
        validate_bundle(bundle, template_path)
        dependency = handlebars(args)
        catalog = [{"id": "playback", "title": bundle["run"]["title"], "bundle": bundle}]
        encoded = json.dumps(catalog, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
        encoded = encoded.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
        # Insert data last so marker-like text inside source or notes stays literal.
        page = template.replace("__HANDLEBARS_CDN__", dependency).replace("__PLAYBACK_CATALOG__", encoded)
        publish_new(args.output, page.encode("utf-8"))
        print(f"Rendered {len(bundle['events'])} recorded events to {args.output}")
    except (OSError, ValueError, URLError, subprocess.SubprocessError) as error:
        parser.exit(1, str(error) + "\n")


if __name__ == "__main__":
    main()
