#!/usr/bin/env python3
"""Testes do blob de firmware do Wi-Fi (wifi_fw_write.py, lido pelo 0153 do fork)."""
import hashlib
import os
import pathlib
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wifi_fw_write as w  # noqa: E402

FILES = [("bcm4389-sta.bin", os.urandom(1234567)), ("bcm4389-nvram-semco.txt", b"a=1\n" * 300),
         ("bcm4389-clm.blob", os.urandom(4096))]


class Tests(unittest.TestCase):
    def test_layout_matches_kernel(self):
        blob = w.build_blob(FILES)
        self.assertEqual(len(blob) % 4096, 0)
        self.assertEqual(blob[:16], b"S21XNU-WIFI-FW1\0")
        self.assertEqual(struct.unpack_from("<I", blob, 16)[0], 3)
        for i, (name, data) in enumerate(FILES):
            e = 32 + i * 96                      # como o wf_blob_file() do 0153
            self.assertEqual(blob[e:e + 48].split(b"\0")[0].decode(), name)
            first, size = struct.unpack_from("<II", blob, e + 48)
            self.assertGreaterEqual(first, 1)
            self.assertEqual(blob[first * 4096:first * 4096 + size], data)
            self.assertEqual(blob[e + 56:e + 88], hashlib.sha256(data).digest())

    def test_readback_and_corruption(self):
        blob = w.build_blob(FILES)
        self.assertEqual(len(w.check_readback(blob[:4096], blob)), 3)
        bad = bytearray(blob)
        bad[4096 * 2] ^= 1
        with self.assertRaises(w.Refused):
            w.check_readback(blob[:4096], bytes(bad))

    def test_block_and_bounds(self):
        rec = {"tail_start_block": 50544640, "blocks": 4194304}
        blk = w.blob_block(rec)
        self.assertEqual(blk, 54738960)
        self.assertNotEqual(blk, 54738952)                       # bloco de teste do 0152
        with tempfile.TemporaryDirectory() as t:
            dev = os.path.join(t, "dev")
            with open(dev, "wb") as f:
                f.truncate(64 * 4096)
            blob = w.build_blob(FILES[1:])
            with self.assertRaises(w.Refused):
                w.write_blob(dev, 60, blob, 0, 61)               # passaria do fim do trecho
            w.write_blob(dev, 10, blob, 0, 64)
            self.assertEqual(w.read_blob(dev, 10, len(blob)), blob)
            self.assertEqual(w.read_blob(dev, 0, 4096 * 10), bytes(4096 * 10))

    def test_refusals(self):
        with self.assertRaises(w.Refused):
            w.build_blob([])
        with self.assertRaises(w.Refused):
            w.build_blob([("x" * 48, b"1")])
        with self.assertRaises(w.Refused):
            w.parse_blob(bytes(4096))


if __name__ == "__main__":
    unittest.main()
