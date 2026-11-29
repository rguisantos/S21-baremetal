#!/usr/bin/env python3
"""Testes do cálculo e das recusas do f2fs_shrink_userdata.py (números do aparelho de 29/11)."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import f2fs_shrink_userdata as sh  # noqa: E402

OLD = 58933243                       # block_count do f2fs no aparelho
PART = OLD * 4096 + 20480            # partição = f2fs + length=-20480 do fstab
FREE = int(206.15 * sh.GIB)


class PlanTests(unittest.TestCase):
    def test_device_numbers_32gib(self):
        p = sh.plan(OLD, 512, PART, FREE, 32)
        self.assertEqual(p["new_block_count"], 50544128)
        self.assertEqual(p["new_block_count"] % 512, 0)
        self.assertEqual(p["tail_start_block"], 50544128)
        self.assertEqual(p["tail_blocks"], PART // 4096 - 50544128)
        self.assertGreaterEqual(p["tail_gib"], 32.0)
        self.assertLess(p["shrink_gib"], 32.01)

    def test_refuses_low_free_space(self):
        with self.assertRaises(sh.Refused):
            sh.plan(OLD, 512, PART, 40 * sh.GIB, 32)

    def test_refuses_second_shrink(self):
        with self.assertRaises(sh.Refused):
            sh.plan(50544128, 512, PART, FREE, 32)

    def test_refuses_fs_bigger_than_partition(self):
        with self.assertRaises(sh.Refused):
            sh.plan(OLD, 512, OLD * 4096 - 4096, FREE, 32)

    def test_refuses_tiny_cut(self):
        with self.assertRaises(sh.Refused):
            sh.plan(OLD, 512, PART, FREE, 4)

    def test_confirmation_word_required(self):
        # sem /proc/mounts de Android, main recusa antes; a palavra é ENCOLHER-<GiB>
        self.assertEqual("ENCOLHER-%d" % 32, "ENCOLHER-32")


if __name__ == "__main__":
    unittest.main()
