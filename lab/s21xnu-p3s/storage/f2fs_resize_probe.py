#!/usr/bin/env python3
"""Sonda (só leitura) para encolher a userdata do SM-G998B sem formatar.

Rodar como root no Android (Termux):

  su -c "LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/python3 f2fs_resize_probe.py"

Não altera nada. Mostra:
  - o dispositivo do /data (dm-default-key por cima da sda34) e as opções de
    montagem (checkpoint desativado impede o resize);
  - o superbloco f2fs: tamanho em blocos e o tamanho de uma seção (o novo
    tamanho tem de ser múltiplo dela);
  - os tamanhos da partição, do dm e do disco, e se há espaço livre depois da
    userdata no fim do disco;
  - a chamada F2FS_IOC_RESIZE_FS com o tamanho ATUAL. Pelo código do kernel
    (fs/f2fs/gc.c, f2fs_resize_fs, fonte Samsung HYD5 9a7841b), ela volta
    antes de qualquer mudança: 0 se o tamanho atual for múltiplo da seção,
    EINVAL se não for (o alinhamento é conferido antes do caso "mesmo
    tamanho"). Nos dois casos o ioctl existe e passou pelas checagens de
    permissão (EPERM) e de somente leitura (EROFS); ENOTTY seria "não existe".

--sem-ioctl pula a chamada (só leituras).
"""
import errno
import fcntl
import os
import struct
import sys

F2FS_MAGIC = 0xF2F52010
F2FS_IOC_RESIZE_FS = 0x4008F510          # _IOW(0xf5, 16, __u64)
SB_OFFSET = 1024
BLOCK = 4096


def mount_of(path="/data"):
    best = None
    with open("/proc/mounts") as f:
        for line in f:
            dev, mnt, fstype, opts = line.split()[:4]
            if mnt == path:
                best = (dev, fstype, opts)
    return best


def parse_super(raw):
    """Campos do f2fs_super_block (include/linux/f2fs_fs.h) a partir do offset 1024."""
    sb = raw[SB_OFFSET:SB_OFFSET + 256]
    magic, major, minor = struct.unpack_from("<IHH", sb, 0)
    (log_sectorsize, log_sectors_per_block, log_blocksize, log_blocks_per_seg,
     segs_per_sec, secs_per_zone, checksum_offset) = struct.unpack_from("<7I", sb, 8)
    block_count, = struct.unpack_from("<Q", sb, 36)
    section_count, segment_count = struct.unpack_from("<II", sb, 44)
    return {"magic": magic, "version": "%d.%d" % (major, minor), "log_blocksize": log_blocksize,
            "blocks_per_seg": 1 << log_blocks_per_seg, "segs_per_sec": segs_per_sec,
            "block_count": block_count, "section_count": section_count, "segment_count": segment_count}


def sysfs_sectors(name, field="size"):
    try:
        with open("/sys/class/block/%s/%s" % (name, field)) as f:
            return int(f.read())
    except OSError:
        return None


def gib(nbytes):
    return "%.2f GiB" % (nbytes / 2**30)


def main(argv):
    out = []
    say = lambda s: (print(s), out.append(s))  # noqa: E731
    m = mount_of()
    if not m:
        say("ERRO: /data não aparece em /proc/mounts")
        return 2
    dev, fstype, opts = m
    say("/data: %s %s" % (dev, fstype))
    say("opções: %s" % opts)
    if fstype != "f2fs":
        say("ERRO: /data não é f2fs")
        return 2
    if "checkpoint=disable" in opts:
        say("AVISO: checkpoint desativado; o kernel recusaria o resize agora")

    real = os.path.realpath(dev)
    with open(real, "rb") as f:
        raw = f.read(BLOCK)
    sb = parse_super(raw)
    if sb["magic"] != F2FS_MAGIC:
        say("ERRO: superbloco sem magic f2fs em %s (lido 0x%08x)" % (real, sb["magic"]))
        return 2
    blks_per_sec = sb["blocks_per_seg"] * sb["segs_per_sec"]
    say("f2fs %s: block_count=%d (%s), seção=%d blocos (%s), seções=%d"
        % (sb["version"], sb["block_count"], gib(sb["block_count"] * BLOCK), blks_per_sec,
           gib(blks_per_sec * BLOCK), sb["section_count"]))

    dm = os.path.basename(real)
    dm_bytes = (sysfs_sectors(dm) or 0) * 512
    slaves = os.listdir("/sys/class/block/%s/slaves" % dm) if os.path.isdir("/sys/class/block/%s/slaves" % dm) else []
    say("dm %s: %s; por baixo: %s" % (dm, gib(dm_bytes), " ".join(slaves) or "?"))
    for part in slaves:
        start, size = sysfs_sectors(part, "start"), sysfs_sectors(part)
        disk = os.path.basename(os.path.dirname(os.path.realpath("/sys/class/block/%s" % part)))
        disk_size = sysfs_sectors(disk)
        say("partição %s: início setor %s, %s; disco %s: %s" % (part, start, gib((size or 0) * 512), disk,
                                                            gib((disk_size or 0) * 512)))
        if start is not None and size is not None and disk_size:
            tail = disk_size - (start + size)
            say("livre no fim do disco depois de %s: %d setores (%s; a GPT reserva ~5 setores de 4 KiB)"
                % (part, tail, gib(tail * 512)))
        if size and sb["block_count"] * BLOCK > size * 512:
            say("AVISO: o f2fs diz ser maior que a partição")

    st = os.statvfs("/data")
    say("statvfs: livre %s de %s" % (gib(st.f_bavail * st.f_frsize), gib(st.f_blocks * st.f_frsize)))

    if "--sem-ioctl" in argv:
        say("ioctl pulado (--sem-ioctl)")
        return 0
    fd = os.open("/data", os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.ioctl(fd, F2FS_IOC_RESIZE_FS, struct.pack("<Q", sb["block_count"]))
        say("RESIZE_FS com o tamanho atual: 0 (o ioctl existe e aceitaria um tamanho menor)")
    except OSError as e:
        name = errno.errorcode.get(e.errno, e.errno)
        if e.errno == errno.EINVAL and sb["block_count"] % blks_per_sec:
            say("RESIZE_FS com o tamanho atual: EINVAL, como esperado (tamanho atual não é múltiplo da "
                "seção): o ioctl existe e passou por permissão e somente leitura; nada mudou")
        else:
            say("RESIZE_FS com o tamanho atual: %s (%s)" % (name, e.strerror))
    finally:
        os.close(fd)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
