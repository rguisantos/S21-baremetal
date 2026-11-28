#!/usr/bin/env python3
"""Confere o .config final do kernel p3s + KernelSU Next.

Uso: check_config.py <.config> <p3s_defconfig_delta.txt> <ksu.config> [defconfig]

O Kconfig descarta em silêncio símbolos que não existem na árvore ou cujas
dependências faltam. Falha se uma linha do delta p3s ou do fragmento KSU não
chegou ao .config. Com o defconfig, lista também (sem falhar) as opções
ligadas no defconfig que o Kconfig descartou.
"""
import re
import sys

SYM = re.compile(r'^(?:# )?(CONFIG_[A-Za-z0-9_]+)(?:=(.*)| is not set)$')
# Opções cujo valor final é imposto pelo Kconfig, não pelo fragmento.
IGNORE = {'CONFIG_LOCALVERSION_AUTO'}
# Saem junto com UH/RKP/KDP (dependências).
DEPENDENTS = ('CONFIG_KDP_CRED', 'CONFIG_KDP_NS', 'CONFIG_RKP_FIMC_CHECK')


def parse(text):
    vals = {}
    for line in text.splitlines():
        m = SYM.match(line.strip())
        if m:
            vals[m.group(1)] = m.group(2)  # None = "is not set"
    return vals


def delta_expect(delta_text):
    exp = {}
    for raw in delta_text.splitlines():
        if raw[:1] not in '+-':
            continue
        m = SYM.match(raw[1:].strip())
        if not m:
            continue
        sym, val = m.group(1), m.group(2)
        if raw[0] == '+':
            exp[sym] = val
        else:
            exp.setdefault(sym, None)  # sai do t2s; '+' do mesmo símbolo prevalece
    return exp


def off(v):
    return v in (None, 'n')


def check(config_text, delta_text, frag_text):
    cfg = parse(config_text)
    errors = []
    expect = delta_expect(delta_text)
    for sym, val in parse(frag_text).items():
        if sym not in IGNORE:
            expect[sym] = val
    for sym in DEPENDENTS:
        expect[sym] = None
    for sym, val in sorted(expect.items()):
        got = cfg.get(sym)
        if val is None:
            if not off(got):
                errors.append(f'{sym}: deveria estar desligado, obtido {got}')
        elif got != val:
            errors.append(f'{sym}: esperado {val}, obtido {got}')
    return errors


def dropped(config_text, defconfig_text, frag_text):
    cfg, frag = parse(config_text), parse(frag_text)
    out = []
    for sym, val in sorted(parse(defconfig_text).items()):
        if val is None or sym in frag or sym in DEPENDENTS:
            continue
        if cfg.get(sym) != val:
            out.append(f'{sym}={val} -> {cfg.get(sym)}')
    return out


def main(argv):
    if len(argv) not in (4, 5):
        raise SystemExit(__doc__)
    texts = [open(p).read() for p in argv[1:]]
    if len(texts) == 4:
        lost = dropped(texts[0], texts[3], texts[2])
        for d in lost:
            print('AVISO defconfig', d)
        print(f'{len(lost)} opções do defconfig mudaram no .config')
    errors = check(*texts[:3])
    for e in errors:
        print('ERRO', e)
    if errors:
        raise SystemExit(1)
    print('config ok')


if __name__ == '__main__':
    main(sys.argv)
