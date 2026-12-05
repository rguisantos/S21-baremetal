#!/usr/bin/env python3
"""Testes do pacote GPU/Mesa + Metal, incluindo caminhos de bundle do patch 0210."""
import hashlib
import json
import os
import pathlib
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import gpu_drop_write as g  # noqa: E402

FILES = [("/usr/bin/libs21eagl.dylib", os.urandom(123457), 0o755), ("/usr/bin/s21-gpu-test", b"x" * 5000, 0o755)]
METAL_FILES = [
    ("/usr/bin/libredwoodair.dylib", b"air" * 100, 0o755),
    ("/usr/bin/libs21metalon.dylib", b"shim" * 100, 0o755),
    ("/usr/bin/RedwoodMetal.bundle/RedwoodMetal", b"driver" * 100, 0o755),
    ("/usr/bin/RedwoodMetal.bundle/Info.plist", b"plist", 0o644),
]


class Tests(unittest.TestCase):
    def test_layout_matches_kernel(self):
        p = g.build_pack(FILES)
        self.assertEqual(len(p) % 4096, 0)
        self.assertEqual(p[:16], b"S21XNU-DROP-1\0\0\0")
        self.assertEqual(struct.unpack_from("<I", p, 16)[0], 2)
        for i, (path, data, mode) in enumerate(FILES):
            e = 32 + i * 160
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
        for path in ("/usr/lib/x.dylib", "/usr/bin/../sbin/launchd", "/usr/bin/a/b", "usr/bin/x", "/usr/bin/", "/usr/bin/x.bundle/../x", "/usr/bin/valid\0alias"):
            with self.assertRaises(g.Refused):
                g.build_pack([(path, b"1", 0o755)])
        with self.assertRaises(g.Refused):
            g.build_pack([])
        self.assertFalse(g.dest_ok("/usr/bin/valid\0alias"))
        self.assertFalse(g.dest_ok("/usr/bin/caf\u00e9.dylib"))
        with self.assertRaises(g.Refused):
            g.build_pack([FILES[0], (FILES[0][0], b"second payload", 0o755)])

    def test_readback_refuses_changed_header(self):
        pack = g.build_pack(FILES)
        changed = bytearray(pack)
        changed[32 + 96 + 8] ^= 1
        with self.assertRaises(g.Refused):
            g.check_readback(pack[:g.BLOCK], changed)

    def test_header_refuses_short_read_and_invalid_payload_position(self):
        head = g.build_pack(FILES)[:g.BLOCK]
        with self.assertRaises(g.Refused):
            g.parse_pack(head[:-1])
        for offset in (32 + 96, 32 + 100):
            changed = bytearray(head)
            struct.pack_into("<I", changed, offset, 0)
            with self.subTest(offset=offset), self.assertRaises(g.Refused):
                g.parse_pack(changed)

    def test_conferir_refuses_to_read_past_reserved_space(self):
        head = g.build_pack(FILES)[:g.BLOCK]
        start = 100
        root = {"tail_start_block": start, "blocks": 50}
        block = g.pack_block(root)
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(tmp, "ios-tail.json").write_text("{}")
            pathlib.Path(tmp, "ios-root.json").write_text(json.dumps(root))
            with (
                patch.object(g.os, "geteuid", return_value=0),
                patch.object(g, "LOG_DIR", tmp),
                patch.object(g, "userdata_layout", return_value=("test", 10000, {})),
                patch.object(g, "check_tail", return_value=(start, block - start + 1)),
                patch.object(g, "read_pack", return_value=head) as read_pack,
                patch("builtins.print") as output,
            ):
                self.assertEqual(g.main(["--conferir"]), 2)
                read_pack.assert_called_once_with("/dev/block/test", block, g.BLOCK)
                output.assert_called_once_with("RECUSADO: pacote fora do trecho")

    def test_bundle_paths_allowed_only_one_level(self):
        for path in ("/usr/bin/RedwoodMetal.bundle/RedwoodMetal", "/usr/bin/RedwoodMetal.bundle/Info.plist"):
            self.assertTrue(g.dest_ok(path))
        for path in ("/usr/bin/a.bundle/b/c", "/usr/bin/.bundle/a", "/usr/bin/a.bundle/", "/usr/bin/a..bundle/b"):
            self.assertFalse(g.dest_ok(path))
        p = g.build_pack(METAL_FILES)
        entries = g.parse_pack(p[:g.BLOCK])
        self.assertEqual([e[0] for e in entries[-2:]], [METAL_FILES[-2][0], METAL_FILES[-1][0]])
        self.assertEqual([e[3] for e in entries[-2:]], [0o755, 0o644])

    def test_artifact_pins(self):
        self.assertEqual(len(g.ARTEFATO), 9)
        self.assertIn("libs21ci.dylib", g.ARTEFATO)
        self.assertEqual(g.ARTEFATO["libs21eagl.dylib"], "ea52d10493918cbf5275e1f59c966316c0724d6a329502380be3108bf45112ba")
        for name, sha in g.ARTEFATO.items():
            self.assertNotIn("/", name)
            self.assertEqual(len(bytes.fromhex(sha)), 32)
        with tempfile.TemporaryDirectory() as t:
            for name in g.ARTEFATO:
                with open(os.path.join(t, name), "wb") as f:
                    f.write(b"not the build")
            with self.assertRaises(g.Refused):
                g.load_artifact(t)

    def test_metal_artifact_pins_and_modes(self):
        self.assertEqual(len(g.METAL), 4)
        self.assertEqual(g.METAL_RUN, "47494647268")
        self.assertEqual(g.METAL["RedwoodMetal.bundle/Info.plist"][1], 0o644)
        for name, (sha, mode) in g.METAL.items():
            self.assertEqual(len(bytes.fromhex(sha)), 32)
            self.assertIn(mode, (0o644, 0o755))

    def test_pack_contains_unique_entries(self):
        p = g.build_pack(FILES + METAL_FILES)
        entries = g.parse_pack(p[:g.BLOCK])
        self.assertEqual(len(entries), 6)
        self.assertEqual(len({e[0] for e in entries}), len(entries))
        self.assertEqual(len(g.check_readback(p[:g.BLOCK], p)), 6)

    def test_real_mesa_artifact_all_13_files(self):
        mesa = os.environ.get("S21_MESA_ARTIFACT_DIR")
        if not mesa:
            self.skipTest("defina S21_MESA_ARTIFACT_DIR para testar o artefato real")
        files = g.load_artifact(mesa) + g.load_metal(mesa)
        self.assertEqual(len(files), 13)
        self.assertEqual(len({f[0] for f in files}), 13)
        pack = g.build_pack(files)
        entries = g.parse_pack(pack[:g.BLOCK])
        self.assertEqual(len(entries), 13)
        self.assertEqual(len(g.check_readback(pack[:g.BLOCK], pack)), 13)

    def test_block_and_bounds(self):
        rec = {"tail_start_block": 50544640, "blocks": 4194304}
        blk = g.pack_block(rec)
        self.assertEqual(blk, 50544640 + 4194304 + 4096)
        self.assertGreater(blk, 54738960 + 1024)
        with tempfile.TemporaryDirectory() as t:
            dev = os.path.join(t, "dev")
            with open(dev, "wb") as f:
                f.truncate(128 * 4096)
            p = g.build_pack(FILES)
            with self.assertRaises(g.Refused):
                g.write_pack(dev, 120, p, 0, 121)
            g.write_pack(dev, 10, p, 0, 128)
            self.assertEqual(g.read_pack(dev, 10, len(p)), p)

    def test_gl_args_file_accepts_eagl_options(self):
        path, data, mode = g.gl_args_file("gltrace=1-99999 gltrace_place=205,448,235,478 gltrace_look=1")
        self.assertEqual((path, mode), ("/usr/bin/s21-gl.args", 0o644))
        self.assertEqual(data, b"gltrace=1-99999 gltrace_place=205,448,235,478 gltrace_look=1\n")
        pack = g.build_pack([(path, data, mode)])
        self.assertEqual(g.parse_pack(pack[:4096])[0][0], "/usr/bin/s21-gl.args")
        self.assertEqual(g.gl_args_file("glsb3=1")[1], b"glsb3=1\n")

    def test_gl_args_file_refuses_other_text(self):
        for bad in ["", "rm -rf /", "gltrace=1;reboot", "foo=1", "gltrace=$(id)", "glx=" + "1" * 50]:
            with self.assertRaises(g.Refused):
                g.gl_args_file(bad)


    def test_cli_preserves_same_mesa_and_metal_path(self):
        opts = g.parse_cli(["mesa-p3s", "--metal", "mesa-p3s"])
        self.assertEqual(opts["mesa"], "mesa-p3s")
        self.assertEqual(opts["metal"], "mesa-p3s")
        self.assertFalse(opts["conferir"])

    def test_cli_accepts_all_supported_options(self):
        opts = g.parse_cli(["mesa-p3s", "--metal", "mesa-p3s", "--gl-args", "gltrace=1", "--confirmar", "GRAVAR-GPU"])
        self.assertEqual(opts, {
            "conferir": False,
            "mesa": "mesa-p3s",
            "metal": "mesa-p3s",
            "gl_args": "gltrace=1",
            "confirmar": "GRAVAR-GPU",
        })

    def test_cli_refuses_missing_repeated_and_unknown_options(self):
        bad_args = [
            ["mesa", "--metal"],
            ["mesa", "--gl-args"],
            ["mesa", "--confirmar"],
            ["mesa", "--metal", "one", "--metal", "two"],
            ["mesa", "--unknown", "x"],
            ["--conferir", "--metal", "mesa"],
            ["mesa", "extra"],
        ]
        for args in bad_args:
            with self.subTest(args=args), self.assertRaises(g.Refused):
                g.parse_cli(args)
        self.assertTrue(g.parse_cli(["--conferir"])["conferir"])


if __name__ == "__main__":
    unittest.main()
