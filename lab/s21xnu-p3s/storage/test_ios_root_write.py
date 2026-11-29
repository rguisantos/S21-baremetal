#!/usr/bin/env python3
"""Testes das travas e da gravação do ios_root_write.py (números do aparelho de 29/11; o
"dispositivo" é um arquivo temporário)."""
import gzip
import hashlib
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ios_root_write as w  # noqa: E402

BLOCK = 4096
PART_BLOCKS = 58933248
SB = {"block_count": 50544635, "blocks_per_seg": 512, "segs_per_sec": 1}
TAIL = {"partition": "sda34", "partition_blocks": PART_BLOCKS, "tail_start_block": 50544640,
        "tail_blocks": 8388608, "block_count": 50544635, "section_blocks": 512}


def hfs_image(blocks, sig=b"HX"):
    data = bytearray(os.urandom(blocks * BLOCK))
    data[1024:1026] = sig
    return bytes(data)


class TailTests(unittest.TestCase):
    def test_device_numbers(self):
        start, max_blocks = w.check_tail(dict(TAIL), "sda34", PART_BLOCKS, SB)
        self.assertEqual(start, 50544640)
        self.assertEqual(max_blocks, 8388608 - w.RESERVE_BLOCKS)
        self.assertGreaterEqual(w.RESERVE_BLOCKS * BLOCK, 20480)     # length=-20480 do fstab

    def test_refusals(self):
        bad = [
            ("sda33", PART_BLOCKS, SB, dict(TAIL)),                                  # outra partição
            ("sda34", PART_BLOCKS + 512, SB, dict(TAIL)),                            # partição mudou
            ("sda34", PART_BLOCKS, dict(SB, block_count=50544641), dict(TAIL)),      # f2fs cresceu
            ("sda34", PART_BLOCKS, SB, dict(TAIL, tail_start_block=50545152, tail_blocks=8388096)),  # trecho longe
            ("sda34", PART_BLOCKS, SB, dict(TAIL, tail_blocks=8388600)),             # incoerente
        ]
        for part, pb, sb, tail in bad:
            with self.assertRaises(w.Refused):
                w.check_tail(tail, part, pb, sb)

    def test_plan(self):
        max_blocks = 8388608 - w.RESERVE_BLOCKS
        p = w.plan(16 << 30, 50544640, max_blocks)
        self.assertEqual(p["blocks"], 4194304)
        self.assertEqual(p["gib"], 16.0)
        for nbytes in (16 << 30 | 512, 0, (max_blocks + 1) * BLOCK):
            with self.assertRaises(w.Refused):
                w.plan(nbytes, 50544640, max_blocks)

    def test_header(self):
        self.assertEqual(w.check_image_header(hfs_image(1, b"H+")), "H+")
        self.assertEqual(w.check_image_header(hfs_image(1, b"HX")), "HX")
        for head in (hfs_image(1, b"\x53\xef"), b"\0" * 1000):
            with self.assertRaises(w.Refused):
                w.check_image_header(head)


class WriteTests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        d = pathlib.Path(self.t.name)
        self.dev = d / "dev"
        self.before = os.urandom(64 * BLOCK)
        self.dev.write_bytes(self.before)
        self.img = hfs_image(20)
        self.raw = d / "iosroot.img"
        self.raw.write_bytes(self.img)
        self.gz = d / "iosroot.img.gz"
        with gzip.open(self.gz, "wb") as f:
            f.write(self.img)
        self.sha = hashlib.sha256(self.img).hexdigest()

    def tearDown(self):
        self.t.cleanup()

    def test_scan_raw_and_gz(self):
        for p in (self.raw, self.gz):
            self.assertEqual(w.scan_image(str(p)), (len(self.img), self.sha, "HX"))

    def test_write_only_inside_tail(self):
        start = 32
        for p in (self.raw, self.gz):
            self.dev.write_bytes(self.before)
            self.assertEqual(w.write_image(str(self.dev), str(p), start, 20, 30), self.sha)
            after = self.dev.read_bytes()
            self.assertEqual(after[:start * BLOCK], self.before[:start * BLOCK])        # "f2fs" intacto
            self.assertEqual(after[start * BLOCK:(start + 20) * BLOCK], self.img)
            self.assertEqual(after[(start + 20) * BLOCK:], self.before[(start + 20) * BLOCK:])
            self.assertEqual(w.read_back(str(self.dev), start, 20), self.sha)

    def test_write_refuses_overflow(self):
        # a imagem tem 20 blocos e o trecho só 16: recusa antes de passar do limite
        w.CHUNK, old = BLOCK, w.CHUNK
        try:
            with self.assertRaises(w.Refused):
                w.write_image(str(self.dev), str(self.raw), 32, 20, 16)
        finally:
            w.CHUNK = old
        self.assertEqual(self.dev.read_bytes()[(32 + 16) * BLOCK:], self.before[(32 + 16) * BLOCK:])


if __name__ == "__main__":
    unittest.main()
