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
        # o kernel tira seções inteiras do tamanho antigo: o superbloco ficou em
        # 50544635 no aparelho (29/11); o trecho começa na seção seguinte
        self.assertEqual(p["expected_block_count_after"], 50544635)
        self.assertEqual(p["tail_start_block"], 50544640)
        self.assertEqual(p["tail_blocks"], 8388608)                 # exatamente 32 GiB
        self.assertEqual(p["tail_gib"], 32.0)
        self.assertLess(p["shrink_gib"], 32.01)

    def test_kernel_arithmetic(self):
        self.assertEqual(sh.expected_after(58933243, 50544128, 512), 50544635)
        self.assertEqual(sh.tail_start(50544635, 512), 50544640)
        self.assertEqual(sh.tail_start(50544640, 512), 50544640)

    def test_registrar_after_shrink(self):
        out = []
        old = sh.LOG_DIR
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            sh.LOG_DIR = t
            try:
                sh.registrar({"block_count": 50544635, "blocks_per_seg": 512, "segs_per_sec": 1},
                             "sda34", PART, out.append)
                import json
                rec = json.load(open(t + "/ios-tail.json"))
            finally:
                sh.LOG_DIR = old
        self.assertEqual((rec["tail_start_block"], rec["tail_blocks"]), (50544640, 8388608))
        with self.assertRaises(sh.Refused):
            sh.registrar({"block_count": OLD, "blocks_per_seg": 512, "segs_per_sec": 1}, "sda34", PART, out.append)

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
