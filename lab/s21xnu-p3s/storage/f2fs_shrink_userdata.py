#!/usr/bin/env python3
"""Encolhe o f2fs da userdata do SM-G998B, online, para abrir espaço no fim da
partição para a raiz do iOS (passo 1 do plano em docs/s21xnu-raiz-ios-p3s.md).

Rodar como root no Android (Termux), DEPOIS do backup:

  su -c "LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/python3 f2fs_shrink_userdata.py"            # simula
  su -c "LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/python3 f2fs_shrink_userdata.py --confirmar ENCOLHER-32"

Depois de um encolhimento já feito, --registrar só grava o trecho livre
(sem chamar o ioctl).

Por padrão só simula: lê tudo, calcula e mostra o que faria. Com
--confirmar ENCOLHER-<GiB> chama F2FS_IOC_RESIZE_FS (fs/f2fs/gc.c,
f2fs_resize_fs: só encolhe, move os dados do trecho final, grava checkpoint e
desfaz se falhar). A partição e a GPT não mudam; só o f2fs passa a usar menos.

Recusa se: /data não for f2fs num dm sobre a partição userdata; o checkpoint
estiver desativado; a bateria estiver abaixo de 50 % sem carregador; o
espaço livre não cobrir 1,5 vez o corte; ou o f2fs já for menor que a
partição (resize anterior). Depois confere o superbloco e o statvfs e grava
o trecho livre (bloco inicial e quantidade, em blocos de 4 KiB contados do
início da partição) em /cache/s21xnu/ios-tail.json e no log.

Na prática não há volta pelo celular: o ioctl não cresce o f2fs, e crescer
exige o resize.f2fs offline com o /data decifrado. O Android só fica com
menos espaço; uma formatação de fábrica devolve tudo (e apaga o iOS do fim).
"""
import errno
import fcntl
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from f2fs_resize_probe import F2FS_IOC_RESIZE_FS, F2FS_MAGIC, BLOCK, mount_of, parse_super  # noqa: E402

GIB = 1 << 30
LOG_DIR = "/cache/s21xnu"


class Refused(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Refused(msg)


def plan(block_count, blks_per_sec, part_bytes, free_bytes, ios_gib):
    """Novo block_count (múltiplo da seção) e o trecho livre no fim da partição."""
    need(ios_gib >= 8, "tamanho para o iOS muito pequeno")
    part_blocks = part_bytes // BLOCK
    need(block_count <= part_blocks, "o f2fs diz ser maior que a partição")
    need(part_blocks - block_count < 16, "o f2fs já é menor que a partição (%d blocos sobrando); resize anterior? "
         "Use --registrar para só gravar o trecho" % (part_blocks - block_count))
    cut = ios_gib * GIB // BLOCK
    new = (block_count - cut) // blks_per_sec * blks_per_sec
    need(new > 0, "corte maior que o f2fs")
    shrink = (block_count - new) * BLOCK
    need(free_bytes >= shrink * 3 // 2, "pouco espaço livre: %.1f GiB livres para cortar %.1f GiB"
         % (free_bytes / GIB, shrink / GIB))
    after = expected_after(block_count, new, blks_per_sec)
    start = tail_start(after, blks_per_sec)
    return {"old_block_count": block_count, "new_block_count": new, "section_blocks": blks_per_sec,
            "expected_block_count_after": after,
            "shrink_gib": round(shrink / GIB, 3), "partition_blocks": part_blocks,
            "tail_start_block": start, "tail_blocks": part_blocks - start,
            "tail_gib": round((part_blocks - start) * BLOCK / GIB, 3)}


def expected_after(old, new, blks_per_sec):
    """O que o superbloco diz depois: f2fs_resize_fs tira seções inteiras do
    tamanho ANTIGO (secs = (old-new)/seção, update_sb_metadata(-secs)), então
    a sobra não alinhada do tamanho antigo continua no block_count.
    Observado em 29/11: 58933243 -> 50544635 pedindo 50544128."""
    return old - (old - new) // blks_per_sec * blks_per_sec


def tail_start(block_count, blks_per_sec):
    """Primeiro bloco do trecho do iOS: o block_count do f2fs arredondado para
    cima até a seção (nunca dentro do que o f2fs declara usar)."""
    return -(-block_count // blks_per_sec) * blks_per_sec


def read_super(dev):
    fd = os.open(dev, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)   # sem cache velho do superbloco
        raw = os.pread(fd, BLOCK, 0)
    finally:
        os.close(fd)
    sb = parse_super(raw)
    need(sb["magic"] == F2FS_MAGIC, "superbloco sem magic f2fs em %s" % dev)
    return sb


def record(p, part, say):
    p.update(partition=part, date=time.strftime("%Y-%m-%d %H:%M:%S"))
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(os.path.join(LOG_DIR, "ios-tail.json"), "w") as f:
        json.dump(p, f, indent=2)
    say("trecho do iOS: bloco %d da %s, %d blocos (%.3f GiB); gravado em %s/ios-tail.json"
        % (p["tail_start_block"], part, p["tail_blocks"], p["tail_gib"], LOG_DIR))


def registrar(sb, part, part_bytes, say):
    """Sem encolher: grava o trecho livre de um f2fs já encolhido."""
    sec = sb["blocks_per_seg"] * sb["segs_per_sec"]
    part_blocks = part_bytes // BLOCK
    need(part_blocks - sb["block_count"] >= 8 * GIB // BLOCK, "o f2fs não foi encolhido (sobra < 8 GiB)")
    start = tail_start(sb["block_count"], sec)
    p = {"block_count": sb["block_count"], "section_blocks": sec, "partition_blocks": part_blocks,
         "tail_start_block": start, "tail_blocks": part_blocks - start,
         "tail_gib": round((part_blocks - start) * BLOCK / GIB, 3)}
    record(p, part, say)


def battery():
    def rd(name):
        try:
            with open("/sys/class/power_supply/battery/" + name) as f:
                return f.read().strip()
        except OSError:
            return None
    cap = rd("capacity")
    return (int(cap) if cap and cap.isdigit() else None), rd("status")


def main(argv):
    ios_gib = 32
    if "--gib" in argv:
        ios_gib = int(argv[argv.index("--gib") + 1])
    word = "ENCOLHER-%d" % ios_gib
    confirm = "--confirmar" in argv and argv[argv.index("--confirmar") + 1] == word
    log = []

    def say(s):
        print(s)
        log.append(s)

    try:
        m = mount_of()
        need(m and m[1] == "f2fs", "/data não é f2fs")
        dev, _, opts = m
        need("checkpoint=disable" not in opts, "checkpoint do f2fs desativado (atualização pendente?)")
        real = os.path.realpath(dev)
        dm = os.path.basename(real)
        slaves = os.listdir("/sys/class/block/%s/slaves" % dm)
        need(len(slaves) == 1, "dm do /data com %d dispositivos por baixo" % len(slaves))
        part = slaves[0]
        need(os.path.realpath("/dev/block/by-name/userdata") == "/dev/block/" + part,
             "%s não é a partição userdata" % part)
        with open("/sys/class/block/%s/size" % part) as f:
            part_bytes = int(f.read()) * 512
        sb = read_super(real)
        if "--registrar" in argv:
            say("f2fs: %d blocos (%.2f GiB) na %s de %.2f GiB"
                % (sb["block_count"], sb["block_count"] * BLOCK / GIB, part, part_bytes / GIB))
            registrar(sb, part, part_bytes, say)
            return 0
        st = os.statvfs("/data")
        free = st.f_bavail * st.f_frsize
        p = plan(sb["block_count"], sb["blocks_per_seg"] * sb["segs_per_sec"], part_bytes, free, ios_gib)
        cap, status = battery()
        need(cap is None or cap >= 50 or status in ("Charging", "Full"),
             "bateria em %s%% sem carregador; carregue até 50%% ou ligue o carregador" % cap)
        say("/data: %s sobre %s (userdata); bateria %s%% %s" % (dm, part, cap, status or ""))
        say("f2fs: %d -> %d blocos (corte de %.3f GiB); livre agora %.1f GiB"
            % (p["old_block_count"], p["new_block_count"], p["shrink_gib"], free / GIB))
        say("trecho para o iOS: bloco %d da %s, %d blocos (%.3f GiB)"
            % (p["tail_start_block"], part, p["tail_blocks"], p["tail_gib"]))
        if not confirm:
            say("SIMULAÇÃO: nada foi alterado. Para encolher: --confirmar %s" % word)
            return 0

        say("encolhendo... (pode levar minutos; não desligue a tela nem o celular)")
        t0 = time.time()
        fd = os.open("/data", os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.ioctl(fd, F2FS_IOC_RESIZE_FS, struct.pack("<Q", p["new_block_count"]))
        except OSError as e:
            say("o kernel recusou: %s (%s); o f2fs continua como estava, a menos que o dmesg diga "
                "'resize_fs failed, should run fsck' (aí o fsck do próximo boot repara)"
                % (errno.errorcode.get(e.errno, e.errno), e.strerror))
            return 1
        finally:
            os.close(fd)
        os.sync()
        after = read_super(real)
        st = os.statvfs("/data")
        say("feito em %.0f s; superbloco: %d blocos; statvfs: %.1f GiB total, %.1f GiB livres"
            % (time.time() - t0, after["block_count"], st.f_blocks * st.f_frsize / GIB,
               st.f_bavail * st.f_frsize / GIB))
        need(after["block_count"] == p["expected_block_count_after"],
             "o superbloco mostra %d blocos; o esperado era %d" % (after["block_count"], p["expected_block_count_after"]))
        record(p, part, say)
        return 0
    except Refused as e:
        say("RECUSADO: %s" % e)
        return 2
    finally:
        try:
            os.makedirs(LOG_DIR, exist_ok=True)
            with open(os.path.join(LOG_DIR, "shrink.log"), "a") as f:
                f.write("== %s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), " ".join(argv)))
                f.write("\n".join(log) + "\n")
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
