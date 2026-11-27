#!/usr/bin/env python3
"""Start one local script under debugpy and announce its bound endpoint before execution."""
import argparse
import json
import os
from pathlib import Path
import runpy
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0, help="Loopback port, or 0 for an available port")
    parser.add_argument("script", type=Path)
    parser.add_argument("args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    script = args.script.resolve(strict=True)
    if not script.is_file():
        parser.error("expected a Python script")
    import debugpy

    host, port = debugpy.listen(("127.0.0.1", args.port))
    print(json.dumps(dict(state="listening", host=host, port=port, pid=os.getpid(),
                          python=sys.executable, script=str(script))), flush=True)
    debugpy.wait_for_client()
    sys.path[0] = str(script.parent)
    sys.argv = [str(script), *args.args]
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
