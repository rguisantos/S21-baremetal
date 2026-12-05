#!/usr/bin/env python3
"""Testes do pacote da GPU (gpu_drop_write.py, lido pelo s21_drop.c do 0176)."""
import hashlib
import os
import pathlib
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gpu_drop_write as g  # noqa: E402

FILES = [("/usr/bin/libs21eagl.dylib", os.urandom(123457), 0o755), ("/usr/bin/s21-gpu-test", b"x" * 5000, 0o755)]


class Tests(unittest.TestCase):
    def test_layout_matches_kernel(self):
        p = g.build_pack(FILES)
        self.assertEqual(len(p) % 4096, 0)
        self.assertEqual(p[:16], b"S21XNU-DROP-1\0\0\0")
        self.assertEqual(struct.unpack_from("<I", p, 16)[0], 2)
        for i, (path, data, mode) in enumerate(FILES):
            e = 32 + i * 160                     # como o s21_drop_install() do 0176
            self.assertEqual(p[e:e + 96].split(b"\0")[0].decode(), path)
            first, size, m, z = struct.unpack_from("<IIII", p, e + 96)
            self.assertGreaterEqual(first, 1)
            self.assertEqual((size, m, z), (len(data), mode, 0))
            self.assertEqual(p[first * 4096:first * 4096 + size], data)
            self.assertEqual(p[e + 112:e + 144], hashlib.sha256(data).digest())

    def test_readback_and_corruption(self):
        p = g.build_pack(FILES)
        self.assertEqual(len(g.check_readback(p[:4096], p)), 2)
        bad = bytearray(p)
        bad[4096 + 7] ^= 1
        with self.assertRaises(g.Refused):
            g.check_readback(p[:4096], bytes(bad))

    def test_paths_refused(self):
        for path in ("/usr/lib/x.dylib", "/usr/bin/../sbin/launchd", "/usr/bin/a/b", "usr/bin/x", "/usr/bin/",
                     "/usr/bin/.bundle/x", "/usr/bin/A.bundle/", "/usr/bin/A.bundle/b/c", "/usr/bin/A.bundle/../x"):
            with self.assertRaises(g.Refused):
                g.build_pack([(path, b"1", 0o755)])
        with self.assertRaises(g.Refused):
            g.build_pack([])

    def test_bundle_paths(self):
        p = g.build_pack([("/usr/bin/RedwoodMetal.bundle/RedwoodMetal", b"m", 0o755),
                          ("/usr/bin/RedwoodMetal.bundle/Info.plist", b"p", 0o644)])
        self.assertEqual([e[0] for e in g.check_readback(p[:4096], p)],
                         ["/usr/bin/RedwoodMetal.bundle/RedwoodMetal", "/usr/bin/RedwoodMetal.bundle/Info.plist"])

    def test_metal_pins(self):
        self.assertEqual(len(g.METAL), 4)
        for name, (sha, mode) in g.METAL.items():
            self.assertTrue(g.dest_ok(g.DEST + name), name)
            self.assertEqual(len(bytes.fromhex(sha)), 32)
            self.assertIn(mode, (0o755, 0o644))
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "RedwoodMetal.bundle"))
            for name in g.METAL:
                with open(os.path.join(t, name), "wb") as f:
                    f.write(b"not the build")
            with self.assertRaises(g.Refused):
                g.load_metal(t)

    def test_artifact_pins(self):
        self.assertEqual(len(g.ARTEFATO), 9)
        self.assertIn("libs21ci.dylib", g.ARTEFATO)
        for name, sha in g.ARTEFATO.items():
            self.assertNotIn("/", name)
            self.assertEqual(len(bytes.fromhex(sha)), 32)
        with tempfile.TemporaryDirectory() as t:
            for name in g.ARTEFATO:
                with open(os.path.join(t, name), "wb") as f:
                    f.write(b"not the build")
            with self.assertRaises(g.Refused):
                g.load_artifact(t)

    def test_block_and_bounds(self):
        rec = {"tail_start_block": 50544640, "blocks": 4194304}
        blk = g.pack_block(rec)
        self.assertEqual(blk, 50544640 + 4194304 + 4096)
        self.assertGreater(blk, 54738960 + 1024)                     # depois do blob do Wi-Fi
        with tempfile.TemporaryDirectory() as t:
            dev = os.path.join(t, "dev")
            with open(dev, "wb") as f:
                f.truncate(128 * 4096)
            p = g.build_pack(FILES)
            with self.assertRaises(g.Refused):
                g.write_pack(dev, 120, p, 0, 121)
            g.write_pack(dev, 10, p, 0, 128)
            self.assertEqual(g.read_pack(dev, 10, len(p)), p)


if __name__ == "__main__":
    unittest.main()


def test_gl_args_file_accepts_eagl_options():
    path, data, mode = g.gl_args_file("gltrace=1-99999 gltrace_place=205,448,235,478 gltrace_look=1")
    assert path == "/usr/bin/s21-gl.args" and mode == 0o644
    assert data == b"gltrace=1-99999 gltrace_place=205,448,235,478 gltrace_look=1\n"
    pack = g.build_pack([(path, data, mode)])
    assert g.parse_pack(pack[:4096])[0][0] == "/usr/bin/s21-gl.args"
    # EAGL V47: option names with digits (glsb3=1, the small shadow blur)
    assert g.gl_args_file("glsb3=1")[1] == b"glsb3=1\n"


def test_gl_args_file_refuses_other_text():
    import pytest
    for bad in ["", "rm -rf /", "gltrace=1;reboot", "foo=1", "gltrace=$(id)", "glx=" + "1" * 50]:
        with pytest.raises(g.Refused):
            g.gl_args_file(bad)
