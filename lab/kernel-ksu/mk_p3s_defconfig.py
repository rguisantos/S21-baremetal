#!/usr/bin/env python3
"""Deriva exynos2100-p3sxxx_defconfig a partir do exynos2100-t2sxxx_defconfig.

A fonte oficial G996BXXUEHYD5 (Linux 5.4.242) traz só o defconfig do t2s.
Os defconfigs Samsung do t2s e do p3s diferem em poucas linhas (tela, Wi-Fi,
câmeras, S Pen, sensor laser); essa diferença está em p3s_defconfig_delta.txt.

Uso: mk_p3s_defconfig.py <t2s_defconfig> <delta> <saida>

Falha se uma linha '-' do delta não existir no t2s: assim uma fonte diferente
da esperada não gera um p3s silenciosamente errado.
"""
import re
import sys

SYM = re.compile(r'^(?:# )?(CONFIG_[A-Za-z0-9_]+)(?:=| is not set)')


def symbol(line):
    m = SYM.match(line.strip())
    return m.group(1) if m else None


def derive(t2s_text, delta_text):
    lines = t2s_text.splitlines()
    present = {l.strip() for l in lines}
    removes, adds = [], []
    for raw in delta_text.splitlines():
        if raw.startswith('-') and symbol(raw[1:]):
            removes.append(raw[1:].strip())
        elif raw.startswith('+') and symbol(raw[1:]):
            adds.append(raw[1:].strip())
    missing = [r for r in removes if r not in present]
    if missing:
        raise SystemExit('defconfig t2s inesperado; faltam: ' + ', '.join(missing))
    drop = {symbol(r) for r in removes} | {symbol(a) for a in adds}
    out = [l for l in lines if symbol(l) not in drop]
    out.append('# p3s (S21 Ultra): linhas de p3s_defconfig_delta.txt')
    out.extend(adds)
    return '\n'.join(out) + '\n'


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    with open(argv[1]) as f:
        t2s = f.read()
    with open(argv[2]) as f:
        delta = f.read()
    with open(argv[3], 'w') as f:
        f.write(derive(t2s, delta))


if __name__ == '__main__':
    main(sys.argv)
