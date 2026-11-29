#!/usr/bin/env python3
"""Testes do kit kernel-ksu (defconfig p3s, conferência do .config e troca de
módulos do vendor_boot), sem compilar o kernel."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_config  # noqa: E402
import check_modules  # noqa: E402
import mk_p3s_defconfig  # noqa: E402

DELTA = open(os.path.join(HERE, 'p3s_defconfig_delta.txt')).read()
FRAG = open(os.path.join(HERE, 'ksu.config')).read()
SHELLS = [s for s in ('dash', 'bash', 'busybox') if shutil.which(s)]


def _delta(sign):
    return [l[1:] for l in DELTA.splitlines()
            if l.startswith(sign) and mk_p3s_defconfig.symbol(l[1:])]


def removes():
    return _delta('-')


def adds():
    return _delta('+')


def test_defconfig_derivation():
    t2s = '\n'.join(['CONFIG_FOO=y', '# CONFIG_BCM4389 is not set'] + removes()) + '\n'
    out = mk_p3s_defconfig.derive(t2s, DELTA)
    lines = out.splitlines()
    assert 'CONFIG_FOO=y' in lines
    for r in removes():
        assert r not in lines, r
    for a in adds():
        assert lines.count(a) == 1, a
    assert '# CONFIG_BCM4389 is not set' not in lines
    try:
        mk_p3s_defconfig.derive('CONFIG_FOO=y\n', DELTA)
    except SystemExit as e:
        assert 'inesperado' in str(e)
    else:
        raise AssertionError('t2s incompleto deveria falhar')


def good_config():
    lines = adds() + [
        'CONFIG_KSU=y', 'CONFIG_KSU_MANUAL_HOOK=y',
        '# CONFIG_KSU_SYSCALL_TABLE_HOOK is not set',
        '# CONFIG_KSU_KPROBES_HOOK is not set', '# CONFIG_UH is not set',
        'CONFIG_LOCALVERSION="-ksun-p3s"', 'CONFIG_KPROBES=y',
    ]
    return '\n'.join(lines) + '\n'


def test_check_config():
    assert check_config.check(good_config(), DELTA, FRAG) == []
    # modo manual exigido: se vier a tabela de syscalls (e não o manual), falha
    bad = good_config().replace('CONFIG_KSU_MANUAL_HOOK=y', '# CONFIG_KSU_MANUAL_HOOK is not set')
    bad = bad.replace('# CONFIG_KSU_SYSCALL_TABLE_HOOK is not set', 'CONFIG_KSU_SYSCALL_TABLE_HOOK=y')
    bad += 'CONFIG_KDP_CRED=y\nCONFIG_BCM4375=m\n'
    errs = check_config.check(bad, DELTA, FRAG)
    joined = '\n'.join(errs)
    assert 'CONFIG_KSU_MANUAL_HOOK' in joined
    assert 'CONFIG_KSU_SYSCALL_TABLE_HOOK' in joined
    assert 'CONFIG_KDP_CRED' in joined
    assert 'CONFIG_BCM4375' in joined
    assert 'CONFIG_RBIN' in check_config.check(good_config() + 'CONFIG_RBIN=y\n', DELTA, FRAG)[0]


def test_dropped_report():
    defconfig = 'CONFIG_A=y\nCONFIG_B=m\n# CONFIG_C is not set\nCONFIG_UH=y\nCONFIG_KDP_CRED=y\n'
    config = 'CONFIG_A=y\n# CONFIG_UH is not set\n'
    assert check_config.dropped(config, defconfig, FRAG) == ['CONFIG_B=m -> None']


def test_check_modules():
    inv = {'modules': {'lib/modules/a.ko': {}, 'lib/modules/b.ko': {}}}
    _, missing, extra, vmiss = check_modules.check({'a.ko', 'z.ko', 'input_booster_lkm.ko'}, inv)
    assert missing == ['b.ko'] and extra == ['z.ko'] and vmiss == ['sec_debug_sched_info.ko']
    real = json.load(open(os.path.join(HERE, '..', '..', 'docs', 'references',
                                       'capture-a0-modules-hzc2.json')))
    assert len(real['modules']) == 274


def write(path, text):
    with open(path, 'w') as f:
        f.write(text)


def make_tree(tmp, prefix, with_c=True):
    md = os.path.join(tmp, 'rd', 'lib', 'modules')
    nd = os.path.join(tmp, 'new')
    os.makedirs(md)
    os.makedirs(nd)
    for n in ('a.ko', 'b.ko', 'c.ko', 'x.ko'):
        write(os.path.join(md, n), 'old ' + n)
    write(os.path.join(md, 'modules.load'), 'a.ko\nb.ko\n')
    write(os.path.join(md, 'modules.dep'),
          f'{prefix}a.ko:\n{prefix}b.ko: {prefix}a.ko\n{prefix}c.ko:\n{prefix}x.ko:\n')
    write(os.path.join(md, 'modules.alias'), 'alias old a\n')
    for n in ('a.ko', 'b.ko', 'c.ko', 'z.ko') if with_c else ('a.ko', 'b.ko', 'z.ko'):
        write(os.path.join(nd, n), 'new ' + n)
    write(os.path.join(nd, 'modules.dep.names'), 'a.ko:\nb.ko: c.ko a.ko\nc.ko:\nz.ko:\n')
    write(os.path.join(nd, 'modules.alias'), 'alias new a\n')
    write(os.path.join(nd, 'modules.softdep'), '# softdep\n')
    return md, nd


def run_vbmods(shell, md, nd):
    script = os.path.join(HERE, 'anykernel', 'p3s', 'vbmods.sh')
    cmd = [shell, '-c', f'. "{script}"; replace_vendor_boot_modules "$1" "$2"; echo rc=$? n=$VBM_COUNT',
           'sh', md, nd]
    if shell == 'busybox':
        cmd.insert(1, 'sh')
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def read(path):
    with open(path) as f:
        return f.read()


def test_vbmods():
    assert SHELLS, 'nenhum shell POSIX disponível'
    for shell in SHELLS:
        for prefix in ('/lib/modules/', ''):
            with tempfile.TemporaryDirectory() as tmp:
                md, nd = make_tree(tmp, prefix)
                out = run_vbmods(shell, md, nd)
                assert 'rc=0 n=3' in out, (shell, out)
                for n in ('a.ko', 'b.ko', 'c.ko'):
                    assert read(os.path.join(md, n)) == 'new ' + n
                assert read(os.path.join(md, 'x.ko')) == 'old x.ko'
                assert not os.path.exists(os.path.join(md, 'z.ko'))
                # b ganhou a dependência c (nova); c entra na modules.load antes
                # de b, em ordem topológica (dep antes de quem depende).
                assert read(os.path.join(md, 'modules.load')) == 'a.ko\nc.ko\nb.ko\n'
                assert 'modules.load com 1 dep' in out
                # modules.dep segue a mesma ordem topológica do fecho (a, c, b).
                assert read(os.path.join(md, 'modules.dep')) == (
                    f'{prefix}a.ko:\n{prefix}c.ko:\n{prefix}b.ko: {prefix}c.ko {prefix}a.ko\n')
                assert read(os.path.join(md, 'modules.alias')) == 'alias new a\n'
                assert sorted(os.listdir(md)) == sorted(
                    ['a.ko', 'b.ko', 'c.ko', 'x.ko', 'modules.load', 'modules.dep',
                     'modules.alias', 'modules.softdep'])
        # dependência ausente no build: nada muda
        with tempfile.TemporaryDirectory() as tmp:
            md, nd = make_tree(tmp, '/lib/modules/', with_c=False)
            before = {n: read(os.path.join(md, n)) for n in os.listdir(md)}
            out = run_vbmods(shell, md, nd)
            assert 'rc=1' in out and 'c.ko' in out, (shell, out)
            assert {n: read(os.path.join(md, n)) for n in os.listdir(md)} == before


def test_vbmods_no_reorder():
    # modules.load stock já em ordem topológica e com todas as deps -> inalterada.
    for shell in SHELLS:
        with tempfile.TemporaryDirectory() as tmp:
            md, nd = make_tree(tmp, '/lib/modules/')
            write(os.path.join(md, 'modules.load'), 'a.ko\nc.ko\nb.ko\n')
            out = run_vbmods(shell, md, nd)
            assert 'rc=0 n=3' in out, (shell, out)
            assert read(os.path.join(md, 'modules.load')) == 'a.ko\nc.ko\nb.ko\n'
            assert 'modules.load com 0 dep' in out


def test_vbmods_load_path_prefix():
    # modules.load stock com prefixo de caminho -> preservado na nova lista.
    for shell in SHELLS:
        with tempfile.TemporaryDirectory() as tmp:
            md, nd = make_tree(tmp, '/lib/modules/')
            write(os.path.join(md, 'modules.load'), '/lib/modules/a.ko\n/lib/modules/b.ko\n')
            out = run_vbmods(shell, md, nd)
            assert 'rc=0 n=3' in out, (shell, out)
            assert read(os.path.join(md, 'modules.load')) == (
                '/lib/modules/a.ko\n/lib/modules/c.ko\n/lib/modules/b.ko\n')


def run_backup_base(shell, sdcard, cache):
    script = os.path.join(HERE, 'anykernel', 'p3s', 'preflight.sh')
    code = (f'. "{script}"\n'
            'mount() { :; }\n'
            'p3s_backup_base; echo "rc=$?"')
    env = dict(os.environ, P3S_SDCARD_BASES=sdcard, P3S_CACHE_BASES=cache)
    cmd = [shell, '-c', code]
    if shell == 'busybox':
        cmd.insert(1, 'sh')
    return subprocess.run(cmd, capture_output=True, text=True, env=env).stdout


def test_backup_base():
    # /proc/... não é criável: simula um destino não gravável.
    for shell in SHELLS:
        with tempfile.TemporaryDirectory() as sd, tempfile.TemporaryDirectory() as ca:
            # sdcard gravável -> escolhe o sdcard
            out = run_backup_base(shell, sd, ca)
            assert out.splitlines()[0] == f'{sd}/ksun-p3s-backup', (shell, out)
            assert 'rc=0' in out
            # sdcard não gravável -> cai no /cache
            out = run_backup_base(shell, '/proc/ksun-x/sd', ca)
            assert out.splitlines()[0] == f'{ca}/ksun-p3s-backup', (shell, out)
            assert 'rc=0' in out
            # nenhum gravável -> rc=1, sem base
            out = run_backup_base(shell, '/proc/ksun-x/sd', '/proc/ksun-x/ca')
            assert out.strip() == 'rc=1', (shell, out)


def test_hooks_patch_declares_each_call():
    # Todo ksu_handle_* chamado pelo patch precisa ter extern declarado nele.
    patch = open(os.path.join(HERE, '..', '..', 'scripts', 'patches',
                              'p3s-vfs-hooks.patch')).read()
    added = [l[1:] for l in patch.splitlines() if l.startswith('+')]
    called, declared = set(), set()
    for l in added:
        m = re.search(r'\bksu_handle_(\w+)\(', l)
        if not m:
            continue
        (declared if 'extern int ksu_handle_' in l else called).add(m.group(1))
    assert called, 'patch não chama nenhum hook'
    assert called <= declared, f'sem extern: {called - declared}'
    # sentinela exigida pelo Kbuild do KernelSU em modo manual
    assert 'sys_reboot' in called


def test_shell_syntax():
    for shell in SHELLS:
        for rel in ('anykernel/anykernel.sh', 'anykernel/p3s/vbmods.sh', 'anykernel/p3s/preflight.sh'):
            cmd = [shell, '-n', os.path.join(HERE, rel)]
            if shell == 'busybox':
                cmd.insert(1, 'sh')
            subprocess.run(cmd, check=True)
    subprocess.run(['bash', '-n', os.path.join(HERE, 'build.sh')], check=True)


if __name__ == '__main__':
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for t in tests:
        t()
        print('ok', t.__name__)
    print(f'{len(tests)} testes ok (shells: {" ".join(SHELLS)})')
