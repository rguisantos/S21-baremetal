#!/usr/bin/env python3
"""Confere o .config final do kernel p3s + KernelSU Next.

Uso: check_config.py <.config> <p3s_defconfig_delta.txt> <ksu.config>

O Kconfig descarta em silêncio símbolos que não existem na árvore ou cujas
dependências faltam. Este script garante que o que pedimos chegou ao .config.
"""
import re
import sys

SYM = re.compile(r'^(?:# )?(CONFIG_[A-Za-z0-9_]+)(?:=(.*)| is not set)$')
# Opções cujo valor final é imposto pelo Kconfig, não pelo fragmento.
IGNORE = {'CONFIG_LOCALVERSION_AUTO'}


def parse(text):
    vals = {}
    for line in text.splitlines():
        m = SYM.match(line.strip())
        if m:
            vals[m.group(1)] = m.group(2)  # None = "is not set"
    return vals


def check(config_text, delta_text, frag_text):
    cfg = parse(config_text)
    errors = []
    for raw in delta_text.splitlines():
        if raw.startswith('+CONFIG_'):
            sym, val = raw[1:].strip().split('=', 1)
            if cfg.get(sym) != val:
                errors.append(f'{sym}: esperado {val}, obtido {cfg.get(sym)}')
        elif raw.startswith('-CONFIG_'):
            sym = raw[1:].split('=', 1)[0]
            if cfg.get(sym) is not None:
                errors.append(f'{sym}: deveria estar desligado (t2s), obtido {cfg[sym]}')
    for sym, val in parse(frag_text).items():
        if sym in IGNORE:
            continue
        got = cfg.get(sym)
        if val is None:
            if got not in (None, 'n'):
                errors.append(f'{sym}: deveria estar desligado, obtido {got}')
        elif got != val:
            errors.append(f'{sym}: esperado {val}, obtido {got}')
    # Dependentes que precisam sair junto com UH/RKP/KDP.
    for sym in ('CONFIG_KDP_CRED', 'CONFIG_KDP_NS', 'CONFIG_RKP_FIMC_CHECK'):
        if cfg.get(sym) not in (None, 'n'):
            errors.append(f'{sym}: deveria ter saído, obtido {cfg[sym]}')
    return errors


def main(argv):
    if len(argv) != 4:
        raise SystemExit(__doc__)
    texts = [open(p).read() for p in argv[1:]]
    errors = check(*texts)
    for e in errors:
        print('ERRO', e)
    if errors:
        raise SystemExit(1)
    print('config ok')


if __name__ == '__main__':
    main(sys.argv)
