#!/usr/bin/env python3
"""Build dist/pycharm-debugger.skill from the distributable skill source."""
import os
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "pycharm-debugger"
ARCHIVE = ROOT / "dist" / "pycharm-debugger.skill"


def main():
    ARCHIVE.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ARCHIVE.parent) as scratch:
        target = Path(scratch) / ARCHIVE.name
        with ZipFile(target, "w") as archive:
            sources = []
            for directory, children, files in os.walk(SKILL):
                children[:] = [name for name in children if not name.startswith(".") and name not in ("__pycache__", "node_modules")]
                sources.extend(Path(directory) / name for name in children + files if not name.startswith("."))
            for source in sorted(sources):
                name = source.relative_to(SKILL.parent)
                if source.is_symlink():
                    raise ValueError(f"Distributions require a regular file: {name}")
                if source.is_file() and source.suffix != ".pyc":
                    entry = ZipInfo(name.as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
                    entry.create_system = 3
                    entry.external_attr = (0o100755 if os.access(source, os.X_OK) else 0o100644) << 16
                    archive.writestr(entry, source.read_bytes(), compress_type=ZIP_DEFLATED)
        target.replace(ARCHIVE)
    print(ARCHIVE.relative_to(ROOT))


if __name__ == "__main__":
    main()
