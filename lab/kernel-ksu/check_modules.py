#!/usr/bin/env python3
"""Confere os módulos do build contra o inventário stock do HZC2.

Uso: check_modules.py <dir com os .ko> <docs/references/capture-a0-modules-hzc2.json>

O inventário (A0) lista os 274 módulos do ramdisk do vendor_boot stock
G998BXXSJHZC2. O zip só grava se todos existirem no build (vbmods.sh); este
script antecipa essa recusa para o CI, sem precisar do aparelho.
"""
import json
import os
import sys

VENDOR_PARTITION = ('input_booster_lkm.ko', 'sec_debug_sched_info.ko')


def check(built, inventory):
    stock = sorted(os.path.basename(p) for p in inventory['modules'])
    missing = [n for n in stock if n not in built]
    extra = sorted(set(built) - set(stock) - set(VENDOR_PARTITION))
    vendor_missing = [n for n in VENDOR_PARTITION if n not in built]
    return stock, missing, extra, vendor_missing


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    built = {n for n in os.listdir(argv[1]) if n.endswith('.ko')}
    with open(argv[2]) as f:
        inventory = json.load(f)
    stock, missing, extra, vendor_missing = check(built, inventory)
    print(f'{inventory["firmware"]}: {len(stock)} módulos no vendor_boot stock, '
          f'{len(built)} no build')
    for n in extra:
        print('extra (fora do vendor_boot stock):', n)
    for n in vendor_missing:
        print('AVISO módulo da partição vendor ausente:', n)
    for n in missing:
        print('ERRO ausente no build:', n)
    if missing:
        raise SystemExit(1)
    print('módulos ok')


if __name__ == '__main__':
    main(sys.argv)
