#!/usr/bin/env python3
"""Testes do s21-troca.sh com arquivos no lugar da BOOT e do vendor_boot (dash e bash)."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
SIZE = 1 << 20
SHELLS = [s for s in ("dash", "bash") if shutil.which(s)]


def image(tag, magic=b"ANDROID!"):
    data = bytearray(SIZE)
    data[:len(magic)] = magic
    data[16:16 + len(tag)] = tag
    return bytes(data)


class TrocaTests(unittest.TestCase):
    shell = "dash"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = pathlib.Path(self.tmp.name)
        self.dl = t / "Download"                  # onde o usuário baixa os arquivos
        self.dl.mkdir()
        for f in ("s21-troca.sh", "s21xnu-switch.sh"):
            shutil.copy(HERE / f, self.dl / f)
        self.boot, self.vendor = t / "BOOT", t / "VENDOR_BOOT"
        self.store, self.marker = t / "cache" / "s21xnu", t / "rebooted"
        self.android = image(b"ksu-kernel")
        self.vb = image(b"vendor-ksu", b"VNDRBOOT")
        self.boot.write_bytes(self.android)
        self.vendor.write_bytes(self.vb)
        self.test_img = self.dl / "sonda.img"
        self.test_img.write_bytes(image(b"sonda"))

    def run_t(self, *args, script=None, ok=True, stdin=None, recovery="0"):
        env = dict(os.environ, S21XNU_BOOT_DEV=str(self.boot), S21XNU_VENDOR_DEV=str(self.vendor),
                   S21XNU_DIR=str(self.store), S21XNU_REBOOT="touch %s" % self.marker,
                   S21XNU_RECOVERY=recovery)
        script = script or self.dl / "s21-troca.sh"
        r = subprocess.run([self.shell, str(script)] + list(args), env=env, capture_output=True,
                           text=True, input=stdin)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        else:
            self.assertNotEqual(r.returncode, 0, r.stdout)
        return r

    def prepara(self):
        r = self.run_t("prepara", str(self.test_img))
        self.assertIn("pronto", r.stdout)
        return self.store / "s21-troca.sh"

    def test_prepara_guarda_tudo_na_cache(self):
        self.prepara()
        for f in ("stock-boot.img", "xnu-boot.img", "SHA256SUMS", "s21xnu-switch.sh",
                  "s21-troca.sh", "vendor_boot.img", "VENDOR_SHA256SUMS"):
            self.assertTrue((self.store / f).is_file(), f)
        self.assertEqual((self.store / "stock-boot.img").read_bytes(), self.android)
        self.assertEqual((self.store / "vendor_boot.img").read_bytes(), self.vb)
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.boot.read_bytes(), self.android)    # prepara não troca nada

    def test_ciclo_teste_e_android_pela_copia_da_cache(self):
        t = self.prepara()
        shutil.rmtree(self.dl)                     # na recovery, o Download some (criptografado)
        self.run_t("teste", script=t, recovery="1")
        self.assertEqual(self.boot.read_bytes(), image(b"sonda"))
        self.assertTrue(self.marker.exists())
        self.marker.unlink()
        r = self.run_t("estado", script=t, recovery="1")
        self.assertIn("xnu", r.stdout)
        self.assertIn("igual à cópia guardada", r.stdout)
        self.run_t("android", script=t, recovery="1")
        self.assertEqual(self.boot.read_bytes(), self.android)
        self.assertTrue(self.marker.exists())

    def test_android_aceita_boot_recompactado(self):
        # a Fox recompacta a BOOT ao entrar: a volta tem de aceitar BOOT desconhecida
        t = self.prepara()
        self.run_t("teste", script=t)
        self.boot.write_bytes(image(b"recompactado-pela-fox"))
        self.run_t("android", script=t, recovery="1")
        self.assertEqual(self.boot.read_bytes(), self.android)

    def test_emergencia_regrava_vendor_boot(self):
        t = self.prepara()
        self.run_t("teste", script=t)
        self.vendor.write_bytes(image(b"vendor-estragado", b"VNDRBOOT"))
        r = self.run_t("estado", script=t)
        self.assertIn("DIFERENTE", r.stdout)
        r = self.run_t("emergencia", script=t, recovery="1")
        self.assertIn("vendor_boot regravado e conferido", r.stdout)
        self.assertEqual(self.vendor.read_bytes(), self.vb)
        self.assertEqual(self.boot.read_bytes(), self.android)

    def test_emergencia_recusa_copia_corrompida(self):
        t = self.prepara()
        self.vendor.write_bytes(image(b"outro", b"VNDRBOOT"))
        with open(self.store / "vendor_boot.img", "r+b") as f:
            f.seek(100)
            f.write(b"X")
        self.run_t("emergencia", script=t, ok=False)
        self.assertEqual(self.vendor.read_bytes(), image(b"outro", b"VNDRBOOT"))   # não gravou

    def test_copia_do_vendor_boot_e_da_primeira_vez(self):
        self.prepara()
        self.vendor.write_bytes(image(b"vendor-novo", b"VNDRBOOT"))
        r = self.run_t("prepara", str(self.test_img))
        self.assertIn("já existe; mantida", r.stdout)
        self.assertEqual((self.store / "vendor_boot.img").read_bytes(), self.vb)

    def test_menu(self):
        t = self.prepara()
        r = self.run_t(script=t, stdin="1\n")
        self.assertIn("BOOT", r.stdout)
        self.run_t(script=t, stdin="2\n")
        self.assertEqual(self.boot.read_bytes(), image(b"sonda"))
        self.run_t(script=t, stdin="3\n")
        self.assertEqual(self.boot.read_bytes(), self.android)

    def test_sem_preparo(self):
        r = self.run_t("android", ok=False)
        self.assertIn("rode 'prepara", r.stderr)
        self.assertEqual(self.boot.read_bytes(), self.android)


@unittest.skipUnless("bash" in SHELLS, "bash ausente")
class TrocaTestsBash(TrocaTests):
    shell = "bash"


if __name__ == "__main__":
    unittest.main()
