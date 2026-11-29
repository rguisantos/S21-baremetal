#!/usr/bin/env python3
"""Testes do f2fs_resize_probe.py: leitura do superbloco e número do ioctl."""
import pathlib
import struct
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import f2fs_resize_probe as probe  # noqa: E402


def superblock(block_count, log_blocks_per_seg=9, segs_per_sec=1):
    raw = bytearray(4096)
    struct.pack_into("<IHH7IQII", raw, 1024, probe.F2FS_MAGIC, 1, 15, 9, 3, 12,
                     log_blocks_per_seg, segs_per_sec, 1, 0, block_count, 1000, 1000)
    return bytes(raw)


class ProbeTests(unittest.TestCase):
    def test_ioctl_number(self):
        # _IOW(F2FS_IOCTL_MAGIC=0xf5, 16, __u64), como em include/uapi/linux/f2fs.h
        self.assertEqual(probe.F2FS_IOC_RESIZE_FS, (1 << 30) | (8 << 16) | (0xF5 << 8) | 16)

    def test_parse_superblock(self):
        sb = probe.parse_super(superblock(58982400))
        self.assertEqual(sb["magic"], probe.F2FS_MAGIC)
        self.assertEqual(sb["version"], "1.15")
        self.assertEqual(sb["block_count"], 58982400)
        self.assertEqual(sb["blocks_per_seg"], 512)
        self.assertEqual(sb["segs_per_sec"], 1)

    def test_section_alignment(self):
        sb = probe.parse_super(superblock(1000 * 512 * 4, segs_per_sec=4))
        self.assertEqual(sb["block_count"] % (sb["blocks_per_seg"] * sb["segs_per_sec"]), 0)


if __name__ == "__main__":
    unittest.main()
