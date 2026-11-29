#!/usr/bin/env python3
"""Testes do ipsw_members.py com um BuildManifest sintético no formato da Apple."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ipsw_members as im  # noqa: E402


def manifest(board="d22ap", variant=im.VARIANT, build="20H392", **paths):
    p = dict(im.EXPECTED)
    p.update(paths)
    comps = {c: {"Info": {"Path": p[k]}} for k, c in im.COMPONENTS.items()}
    other = {"Info": {"DeviceClass": "d22ap", "Variant": "Customer Upgrade Install (IPSW)"},
             "Manifest": {c: {"Info": {"Path": "x.dmg"}} for c in im.COMPONENTS.values()}}
    d221 = {"Info": {"DeviceClass": "d221ap", "Variant": im.VARIANT}, "Manifest": comps}
    return {"ProductBuildVersion": build,
            "BuildIdentities": [other, d221, {"Info": {"DeviceClass": board, "Variant": variant}, "Manifest": comps}]}


class Tests(unittest.TestCase):
    def test_pick(self):
        self.assertEqual(im.pick(manifest()), im.EXPECTED)

    def test_refusals(self):
        for m in (manifest(build="20H380"), manifest(board="d20ap"), manifest(variant="Customer Upgrade Install (IPSW)"),
                  manifest(os="087-00000-000.dmg")):
            with self.assertRaises(im.Refused):
                im.pick(m)


if __name__ == "__main__":
    unittest.main()
