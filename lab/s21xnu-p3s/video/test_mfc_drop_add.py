#!/usr/bin/env python3
"""Testes de mfc_drop_add.py: o pacote num arquivo comum no lugar da userdata."""
import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import mfc_drop_add as m  # noqa: E402

g = m.g
FILES = [("/usr/bin/libs21eagl.dylib", os.urandom(123457), 0o755), ("/usr/bin/RedwoodMetal.bundle/Info.plist", b"plist", 0o644)]
FW = os.urandom(700000)
LIB = bytes.fromhex("cffaedfe0c0000010000000006000000") + bytes(500) + b"/usr/bin/libs21mfc.dylib\0" + os.urandom(60001)
START, IMAGE, ROOM = 100, 50, 4096 + 50 + 1024


def disk_of(pack):
    return bytearray(START * 4096) + bytearray(b"\x5a" * (IMAGE + 4096) * 4096) + pack + bytearray(b"\x5a" * (START + ROOM - START - IMAGE - 4096) * 4096)


class Tests(unittest.TestCase):
    def apply(self, old, fw, *more):
        head, first, body, _ = m.add(old, [(m.DEST, fw, 0o644), *more])
        self.assertGreaterEqual(first * 4096, len(old))
        return head + old[4096:].ljust(first * 4096 - 4096, b"\0") + body

    def test_keeps_the_others(self):
        old = g.build_pack(FILES)
        new = self.apply(old, FW)
        ents = g.check_readback(new[:4096], new)
        self.assertEqual(ents[:2], g.parse_pack(old[:4096]))
        self.assertEqual((ents[2][0], ents[2][2], ents[2][3]), ("/usr/bin/mfc_fw.bin", len(FW), 0o644))
        self.assertEqual(new, g.build_pack(FILES + [(m.DEST, FW, 0o644)]))
        self.assertEqual(new[4096:len(old)], old[4096:])

    def test_again_and_another_version(self):
        one = self.apply(g.build_pack(FILES), FW)
        self.assertIsNone(m.add(one, [(m.DEST, FW, 0o644)]))
        two = self.apply(one, FW[4:])
        ents = g.check_readback(two[:4096], two)
        self.assertEqual([e[0] for e in ents].count(m.DEST), 1)
        self.assertEqual(len(ents), 3)
        g.check_readback(one[:4096], one[:4096] + two[4096:])      # o cabeçalho antigo ainda vale

    def test_library(self):
        lib = (m.LIB_DEST, LIB, 0o755)
        one = self.apply(g.build_pack(FILES), FW)
        two = self.apply(one, FW, lib)                                # só ela entra
        self.assertEqual(two, g.build_pack(FILES + [(m.DEST, FW, 0o644), lib]))
        self.assertIsNone(m.add(two, [(m.DEST, FW, 0o644), lib]))
        both = self.apply(g.build_pack(FILES), FW, lib)
        self.assertEqual(both, two)
        three = self.apply(two, FW, (m.LIB_DEST, LIB + b"2", 0o755))  # outra versão: a antiga sai da lista
        ents = g.check_readback(three[:4096], three)
        self.assertEqual([e[0] for e in ents].count(m.LIB_DEST), 1)
        self.assertEqual([e[0] for e in ents if e[0] != m.LIB_DEST], [f[0] for f in FILES] + [m.DEST])
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "l")
            for data, good in ((LIB, True), (LIB[:12] + b"\x02" + LIB[13:], False), (LIB.replace(b"mfc", b"xyz"), False), (b"", False)):
                pathlib.Path(p).write_bytes(data)
                if good:
                    self.assertEqual(m.read_library(p), LIB)
                else:
                    self.assertRaises(m.Refused, m.read_library, p)

    def test_damaged_pack_refused(self):
        bad = bytearray(g.build_pack(FILES))
        bad[5000] ^= 1
        with self.assertRaises(m.Refused):
            m.add(bytes(bad), [(m.DEST, FW, 0o644)])

    def test_firmware_sizes(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f")
            for data in (b"", FW[:4096], FW[:-1], bytes(700000), FW + FW):
                pathlib.Path(p).write_bytes(data)
                with self.assertRaises(m.Refused):
                    m.read_firmware(p)
            pathlib.Path(p).write_bytes(FW)
            self.assertEqual(m.read_firmware(p), FW)

    def test_command_line(self):
        self.assertEqual(m.parse_cli([]), (m.SOURCE, None, False))
        self.assertEqual(m.parse_cli(["--confirmar", "GRAVAR-VIDEO"]), (m.SOURCE, None, True))
        self.assertEqual(m.parse_cli(["--biblioteca", "x"]), (m.SOURCE, "x", False))
        for bad in (["x"], ["--confirmar"], ["--confirmar", "sim"], ["--firmware", "a", "--firmware", "b"], ["--outra", "1"]):
            with self.assertRaises(m.Refused):
                m.parse_cli(bad)

    def run_main(self, disk, args, battery=True, room=ROOM, writes=None):
        """main() com um arquivo comum no lugar da partição; devolve (saída, texto, disco depois)."""
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            dev, fw = os.path.join(d, "dev"), os.path.join(d, "fw")
            pathlib.Path(dev).write_bytes(disk)
            pathlib.Path(fw).write_bytes(FW)
            pathlib.Path(d, "lib").write_bytes(LIB)
            args = [os.path.join(d, "lib") if a == "LIB" else a for a in args]
            pathlib.Path(d, "ios-tail.json").write_text("{}")
            pathlib.Path(d, "ios-root.json").write_text(json.dumps({"tail_start_block": START, "blocks": IMAGE}))
            real_read, real_write, out = g.read_pack, g.write_pack, io.StringIO()

            def write(_, blk, data, lo, hi):
                if writes is not None:
                    writes.append(blk)
                real_write(dev, blk, data, lo, hi)

            with patch.object(m, "userdata_layout", lambda: ("sda99", 0, None)), patch.object(m, "LOG_DIR", d), \
                    patch.object(m, "check_tail", lambda *a: (START, room)), patch.object(m.os, "geteuid", lambda: 0), \
                    patch.object(m, "battery_ok", lambda: (battery, 10, "")), \
                    patch.object(g, "read_pack", lambda _, blk, n: real_read(dev, blk, n)), \
                    patch.object(g, "write_pack", write), contextlib.redirect_stdout(out):
                code = m.main(["--firmware", fw] + args)
            return code, out.getvalue(), pathlib.Path(dev).read_bytes()

    def test_whole_run(self):
        pack = g.build_pack(FILES)
        disk, at = bytes(disk_of(pack)), START + IMAGE + 4096
        code, text, after = self.run_main(disk, [])
        self.assertEqual((code, after), (0, disk))
        self.assertIn("SIMULAÇÃO", text)
        writes = []
        code, text, after = self.run_main(disk, ["--confirmar", m.WORD], writes=writes)
        self.assertEqual(code, 0, text)
        self.assertEqual(writes, [at + len(pack) // 4096, at])          # os dados antes do cabeçalho
        want = g.build_pack(FILES + [(m.DEST, FW, 0o644)])
        self.assertEqual(after[at * 4096:at * 4096 + len(want)], want)
        self.assertEqual(after[:at * 4096], disk[:at * 4096])
        self.assertEqual(after[at * 4096 + len(want):], disk[at * 4096 + len(want):])
        code, text, again = self.run_main(after, ["--confirmar", m.WORD])
        self.assertEqual((code, again), (0, after))
        self.assertIn("já tem este firmware", text)
        code, text, last = self.run_main(after, ["--biblioteca", "LIB", "--confirmar", m.WORD])
        want = g.build_pack(FILES + [(m.DEST, FW, 0o644), (m.LIB_DEST, LIB, 0o755)])
        self.assertEqual((code, last[at * 4096:at * 4096 + len(want)]), (0, want), text)
        self.assertNotIn("entra: /usr/bin/mfc_fw.bin", text)
        self.assertIn("s21mfc=5", text)

    def test_refusals_write_nothing(self):
        disk = bytes(disk_of(g.build_pack(FILES)))
        blank = bytes(disk_of(bytearray(8192)))
        for d, kw, say in ((disk, {"battery": False}, "bateria"), (blank, {}, "não há pacote"), (disk, {"room": IMAGE + 4096 + 40}, "não cabe")):
            code, text, after = self.run_main(d, ["--confirmar", m.WORD], **kw)
            self.assertEqual((code, after), (2, d), text)
            self.assertIn(say, text)


if __name__ == "__main__":
    unittest.main()
