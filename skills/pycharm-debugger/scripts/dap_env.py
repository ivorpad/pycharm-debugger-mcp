#!/usr/bin/env python3
"""Find a project's Python interpreter and optionally prepare it for debugpy."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def env_python(prefix):
    if os.name == "nt":
        scripts = prefix / "Scripts" / "python.exe"
        return scripts if scripts.exists() else prefix / "python.exe"
    return prefix / "bin" / "python"


def command_output(args, cwd):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def select_python(project, explicit):
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_absolute():
            path = project / path
        return path, "explicit"
    for name in (".venv", "venv"):
        if (project / name / "pyvenv.cfg").is_file() or (project / name / "conda-meta").is_dir():
            return env_python(project / name), name

    pin = next((p / ".python-version" for p in (project, *project.parents)
                if (p / ".python-version").is_file()), None)
    if pin or os.environ.get("PYENV_VERSION"):
        if shutil.which("pyenv"):
            return Path(command_output(["pyenv", "which", "python"], project)), "pyenv"
        versions = (os.environ.get("PYENV_VERSION") or pin.read_text().strip()).split()
        if len(versions) == 1 and shutil.which("uv"):
            python = command_output(["uv", "python", "find", "--system", "--no-python-downloads", versions[0]], project)
            return Path(python), "version pin via uv"
        raise ValueError("Cannot resolve the project Python version. Supply --python with its executable.")
    for name in ("VIRTUAL_ENV", "CONDA_PREFIX"):
        if os.environ.get(name):
            return env_python(Path(os.environ[name])), name
    if shutil.which("pyenv"):
        return Path(command_output(["pyenv", "which", "python"], project)), "pyenv"
    return Path(shutil.which("python3") or shutil.which("python") or sys.executable), "PATH"


PROBE = """
import importlib.util, json, pathlib, sys
version = None
if importlib.util.find_spec('debugpy') is not None:
    import debugpy
    version = debugpy.__version__
print(json.dumps(dict(python=sys.executable, version=sys.version.split()[0],
    prefix=sys.prefix, virtualenv=sys.prefix != sys.base_prefix, conda=(pathlib.Path(sys.prefix)/'conda-meta').is_dir(),
    debugpy=version, pip=importlib.util.find_spec('pip') is not None)))
"""


def probe(python):
    return json.loads(command_output([python, "-c", PROBE], Path(__file__).resolve().parent))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inspect", "prepare"))
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--python", help="Explicit interpreter, including the project SDK path from PyCharm")
    args = parser.parse_args()
    project = args.project.resolve(strict=True)
    if not project.is_dir():
        parser.error("--project must be a directory")
    python, origin = select_python(project, args.python)
    info = probe(python)
    if args.action == "prepare" and info["debugpy"] is None:
        prefix = Path(info["prefix"])
        active_conda = os.environ.get("CONDA_PREFIX")
        named_conda = info["conda"] and (
            prefix.parent == project or
            (active_conda and prefix == Path(active_conda) and os.environ.get("CONDA_DEFAULT_ENV") not in (None, "base"))
        )
        if not (info["virtualenv"] or named_conda):
            target = project / ".venv"
            target.mkdir(exist_ok=False)
            subprocess.run([python, "-m", "venv", "--system-site-packages", target], check=True, stdout=sys.stderr)
            python, origin = env_python(target), ".venv created from " + str(python)
            info = probe(python)
        if info["pip"]:
            install = [python, "-m", "pip", "install", "debugpy"]
        elif shutil.which("uv"):
            install = ["uv", "pip", "install", "--python", python, "debugpy"]
        else:
            raise ValueError(f"Install pip into {python} or provide uv to install debugpy.")
        subprocess.run(install, check=True, cwd=project, stdout=sys.stderr)
        info = probe(python)
        if info["debugpy"] is None:
            raise ValueError(f"debugpy is still unavailable in {python}")
    print(json.dumps({**info, "selectedBy": origin, "project": str(project)}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"DAP environment: {exc}")
