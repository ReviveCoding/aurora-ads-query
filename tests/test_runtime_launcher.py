import os
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = shutil.which("pwsh") or (shutil.which("powershell.exe") if os.name == "nt" else None)


class RuntimeLauncherTests(unittest.TestCase):
    def test_both_windows_entry_points_resolve_image_identity(self):
        start = (ROOT / "Start-G4.cmd").read_text()
        env = (ROOT / "g4-env.cmd").read_text()
        resolver = 'scripts\\resolve_runtime.ps1'
        self.assertIn(f'"{resolver}" -Prepare', start)
        self.assertLess(env.index(resolver), env.index("if not defined G4_RESOLVED_IMAGE"))
        self.assertLess(env.index("if not defined G4_RESOLVED_IMAGE"), env.index("docker run"))
        self.assertIn('"%G4_RESOLVED_IMAGE%" %*', env)
        self.assertNotIn("g4-local:py31214-gcc142", env)

    @unittest.skipUnless(POWERSHELL, "native PowerShell required for mocked Docker transitions")
    def test_mock_docker_preparation(self):
        subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-File",
                        str(ROOT / "tests/test_runtime.ps1")], check=True, timeout=20)
