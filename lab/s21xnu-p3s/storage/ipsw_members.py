#!/usr/bin/env python3
"""Escolhe no BuildManifest.plist do IPSW do iPhone X (20H392) os três DMGs que o
tools/mkiosroot.sh do fork precisa: OS, Cryptex1,SystemOS e Cryptex1,AppOS.

  ipsw_members.py BuildManifest.plist      # imprime JSON {"os": ..., "systemos": ..., "appos": ...}

Usa a identidade d22ap "Customer Erase Install (IPSW)" e confere os nomes
contra os observados pelo projeto original (NOTES.md do s21xnu, 15/10 e 16/10):
OS 087-86698-044, SystemOS 087-86593-047, AppOS 087-86715-047.
"""
import json
import plistlib
import sys

BUILD = "20H392"
BOARD = "d22ap"
VARIANT = "Customer Erase Install (IPSW)"
COMPONENTS = {"os": "OS", "systemos": "Cryptex1,SystemOS", "appos": "Cryptex1,AppOS"}
EXPECTED = {"os": "087-86698-044.dmg", "systemos": "087-86593-047.dmg", "appos": "087-86715-047.dmg"}


class Refused(Exception):
    pass


def pick(manifest):
    if manifest.get("ProductBuildVersion") != BUILD:
        raise Refused("build %r, esperado %s" % (manifest.get("ProductBuildVersion"), BUILD))
    ids = [i for i in manifest.get("BuildIdentities", [])
           if i.get("Info", {}).get("DeviceClass", "").lower() == BOARD and i["Info"].get("Variant") == VARIANT]
    if len(ids) != 1:
        raise Refused("%d identidades %s/%s" % (len(ids), BOARD, VARIANT))
    man = ids[0].get("Manifest", {})
    out = {}
    for key, comp in COMPONENTS.items():
        path = man.get(comp, {}).get("Info", {}).get("Path")
        if not path:
            raise Refused("sem %s na identidade" % comp)
        if path != EXPECTED[key]:
            raise Refused("%s é %s, esperado %s" % (comp, path, EXPECTED[key]))
        out[key] = path
    return out


def main(argv):
    try:
        with open(argv[0], "rb") as f:
            print(json.dumps(pick(plistlib.load(f))))
        return 0
    except (Refused, IndexError, OSError, plistlib.InvalidFileException) as e:
        print("RECUSADO: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
