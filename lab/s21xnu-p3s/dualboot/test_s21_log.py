#!/usr/bin/env python3
"""Testes do s21-log.sh com um pmsg falso (dash e bash)."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHELLS = [s for s in ("dash", "bash") if shutil.which(s)]


class S21LogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.dir = self.tmp / "cache"
        self.dir.mkdir()
        self.dl = self.tmp / "Download"
        self.dl.mkdir()
        self.pmsg = self.tmp / "pmsg"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_log(self, shell, *args, recovery="0"):
        env = {
            "PATH": "/usr/bin:/bin",
            "S21XNU_DIR": str(self.dir),
            "S21XNU_PMSG": str(self.pmsg),
            "S21XNU_DOWNLOAD": str(self.dl),
            "S21XNU_RECOVERY": recovery,
        }
        return subprocess.run([shell, str(HERE / "s21-log.sh"), *args], env=env,
                              capture_output=True, text=True)

    def test_saves_numbered_copies_without_nuls(self):
        self.pmsg.write_bytes(b"wifi: W4 PASS: the firmware is up\x00\x00\nsweet hid: x\n")
        for shell in SHELLS:
            with self.subTest(shell=shell):
                for f in self.dir.glob("xnu-log-*"):
                    f.unlink()
                r1 = self.run_log(shell)
                r2 = self.run_log(shell)
                self.assertEqual(r1.returncode, 0, r1.stderr)
                self.assertEqual(r2.returncode, 0, r2.stderr)
                one = (self.dir / "xnu-log-1.txt").read_bytes()
                self.assertNotIn(b"\x00", one)
                self.assertTrue((self.dir / "xnu-log-2.txt").exists())
                self.assertIn("linhas wifi: 1", r1.stdout)
                self.assertIn("W4 PASS", r1.stdout)
                self.assertTrue((self.dl / "xnu-log-1.txt").exists())

    def test_warns_when_not_ios_and_no_download_in_recovery(self):
        self.pmsg.write_bytes(b"recovery stuff\n")
        for shell in SHELLS:
            with self.subTest(shell=shell):
                for f in list(self.dir.glob("xnu-log-*")) + list(self.dl.glob("*")):
                    f.unlink()
                r = self.run_log(shell, recovery="1")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("AVISO", r.stdout)
                self.assertEqual(list(self.dl.glob("*")), [])

    def test_missing_pmsg_fails(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                r = self.run_log(shell)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("su", r.stderr)

    def test_volta_runs_troca_android(self):
        self.pmsg.write_bytes(b"wifi: x\n")
        (self.dir / "s21-troca.sh").write_text('echo "troca $1"\n')
        for shell in SHELLS:
            for arg in ("volta", "-volta"):
                with self.subTest(shell=shell, arg=arg):
                    r = self.run_log(shell, arg, recovery="1")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertIn("guardado", r.stdout)
                    self.assertIn("troca android", r.stdout)

    def test_volta_without_pmsg_still_goes_back(self):
        (self.dir / "s21-troca.sh").write_text('echo "troca $1"\n')
        for shell in SHELLS:
            for arg in ("volta", "-volta"):
                with self.subTest(shell=shell, arg=arg):
                    r = self.run_log(shell, arg, recovery="1")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertIn("AVISO", r.stderr)
                    self.assertIn("troca android", r.stdout)
                    self.assertEqual(list(self.dir.glob("xnu-log-*")), [])

    def test_volta_without_troca_fails_and_says_mount(self):
        self.pmsg.write_bytes(b"wifi: x\n")
        for shell in SHELLS:
            with self.subTest(shell=shell):
                r = self.run_log(shell, "volta", recovery="1")
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("mount /cache", r.stderr)


if __name__ == "__main__":
    unittest.main()
