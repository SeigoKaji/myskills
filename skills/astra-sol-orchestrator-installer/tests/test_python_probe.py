"""Offline probe tests. NOT a Windows PowerShell execution test."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('astra_python_probe', ROOT/'tools/probe_python.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class PythonProbeTests(unittest.TestCase):
    def test_available_python(self):
        info=probe.probe()
        self.assertTrue(info['ok'])
        self.assertEqual(info['version'],list(sys.version_info[:3]))
        self.assertEqual(info['executable'],sys.executable)
        self.assertEqual(info['platform'],sys.platform)

    def test_old_python_is_distinguished(self):
        with patch.object(sys,'version_info',(3,10,15)):
            info=probe.probe()
        self.assertFalse(info['ok'])
        self.assertEqual(info['version'],[3,10,15])
        self.assertIn('too old',info['reason'])

    def test_missing_tomllib_is_distinguished(self):
        with patch.dict(sys.modules,{'tomllib':None}):
            info=probe.probe()
        self.assertFalse(info['ok'])
        self.assertIn('tomllib',info['reason'])

    def test_broken_standard_library_is_distinguished(self):
        fake=Mock()
        fake.loads.side_effect=RuntimeError('test-only failure')
        with patch.dict(sys.modules,{'tomllib':fake}):
            info=probe.probe()
        self.assertFalse(info['ok'])
        self.assertIn('test-only failure',info['reason'])

    def test_main_success_json_and_exit_code(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):code=probe.main()
        self.assertEqual(code,0)
        self.assertEqual(len(out.getvalue().splitlines()),1)
        self.assertTrue(json.loads(out.getvalue().removeprefix(probe.MARKER))['ok'])

    def test_main_old_python_json_and_exit_code(self):
        out=io.StringIO()
        with patch.object(sys,'version_info',(3,9,0)), contextlib.redirect_stdout(out):
            code=probe.main()
        self.assertEqual(code,11)
        self.assertFalse(json.loads(out.getvalue().removeprefix(probe.MARKER))['ok'])

    def test_script_path_with_spaces_and_japanese_and_no_bytecode(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/'My User 日本語';folder.mkdir()
            script=folder/'probe python.py'
            shutil.copy2(ROOT/'tools/probe_python.py',script)
            before=set(folder.rglob('*'))
            result=subprocess.run([sys.executable,'-I','-B',str(script)],capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertTrue(result.stdout.startswith(probe.MARKER))
            self.assertTrue(json.loads(result.stdout.removeprefix(probe.MARKER))['ok'])
            self.assertEqual(before,set(folder.rglob('*')))

    def test_old_probe_requires_embedded_quotes_to_survive(self):
        # Model the effect only. This does not execute any PowerShell runtime.
        old='import sys; print("ASTRA_PYTHON_OK" if sys.version_info >= (3,11) else "TOO_OLD")'
        result=subprocess.run([sys.executable,'-I','-B','-c',old.replace('"','')],capture_output=True,text=True,timeout=15)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('NameError',result.stderr)

    def test_wrapper_uses_script_not_inline_python(self):
        # Static regression check, not an end-to-end shell compatibility test.
        text=(ROOT/'install.ps1').read_text()
        self.assertNotIn(' -c ',text)
        self.assertIn('-I -B $probeFile',text)
        self.assertIn('[string]$PythonExe',text)
        self.assertIn('[switch]$DiagnosePython',text)
        self.assertIn('Get-Command $name -CommandType Application -All',text)
        self.assertEqual(len(probe.MARKER),19)
        self.assertIn('Substring(19)',text)

    def test_wrapper_restores_process_local_autoinstall_environment(self):
        # Static regression check. Native environment propagation is untested here.
        text=(ROOT/'install.ps1').read_text()
        self.assertIn("SetEnvironmentVariable('PYTHON_MANAGER_AUTOMATIC_INSTALL', '0', 'Process')",text)
        self.assertIn('} finally {',text)
        self.assertIn("SetEnvironmentVariable($name, $savedEnv[$name], 'Process')",text)


if __name__=='__main__':
    unittest.main()
