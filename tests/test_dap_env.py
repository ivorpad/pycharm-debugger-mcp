"""Environment selection checks that never install a dependency."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import venv


SCRIPT = Path(__file__).resolve().parents[1] / "skills/pycharm-debugger/scripts/dap_env.py"
spec = importlib.util.spec_from_file_location("dap_env", SCRIPT)
dap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dap)


class DapEnvironmentTest(unittest.TestCase):
    def test_venv_identity_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            venv.EnvBuilder(with_pip=False).create(project / ".venv")
            selected, origin = dap.select_python(project, None)
            self.assertEqual(origin, ".venv")
            self.assertTrue(Path(dap.probe(selected)["prefix"]).samefile(project / ".venv"))
            self.assertEqual(dap.select_python(project, sys.executable), (Path(sys.executable), "explicit"))

    def test_inherited_unresolved_pin_does_not_select_unrelated_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            (parent / ".python-version").write_text("unavailable")
            project = parent / "src"
            project.mkdir()
            with patch.object(dap.shutil, "which", return_value=None):
                with self.assertRaisesRegex(ValueError, "resolve"):
                    dap.select_python(project, None)

    def test_ready_interpreter_is_reused_on_prepare(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            command = ["dap_env.py", "prepare", "--project", str(project), "--python", sys.executable]
            with patch.object(sys, "argv", command), patch.object(dap, "probe", return_value={"debugpy": "ready"}), \
                    patch.object(dap.subprocess, "run") as install, contextlib.redirect_stdout(io.StringIO()) as output:
                dap.main()
            install.assert_not_called()
            self.assertEqual(json.loads(output.getvalue())["selectedBy"], "explicit")
            self.assertFalse((project / ".venv").exists())


if __name__ == "__main__":
    unittest.main()
