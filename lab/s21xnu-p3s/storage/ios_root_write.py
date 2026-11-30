#!/usr/bin/env python3
"""Grava a raiz HFS+ do iOS no trecho livre do fim da userdata (passo 5 do
plano em docs/s21xnu-raiz-ios-p3s.md), sem tocar no f2fs do Android.

Rodar como root no Android (Termux), com a imagem já copiada para o celular:

  su -c "LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/python3 ios_root_write.py IMG --sha256 HEX"                      # simula
  su -c "LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/python3 ios_root_write.py IMG --sha256 HEX --confirmar GRAVAR-IOS"
  su -c "LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/python3 ios_root_write.py --conferir"                            # relê
  su -c "... ios_root_write.py --ler-bloco N"       # bloco do teste de escrita do kernel (0152), só leitura

IMG: iosroot.img do `tools/mkiosroot.sh` do fork, cru ou em .gz (lido em
fluxo). HEX: o `sha256sum` da imagem CRUA, calculado no PC.

Por padrão só simula: confere tudo e lê a imagem inteira uma vez (hash e
tamanho), sem gravar. Com --confirmar GRAVAR-IOS: confere de novo, grava a
imagem na partição crua (por baixo do dm do /data) a partir do bloco do
/cache/s21xnu/ios-tail.json, sincroniza, descarta o cache e relê o trecho
gravado conferindo o hash. Grava /cache/s21xnu/ios-root.json (bloco inicial,
blocos, hash), que o kit do XNU usa para o mapa UFS de um trecho só.

Recusa se: não for root; /data não for f2fs num dm sobre a userdata; o
ios-tail.json não bater com a partição; o superbloco do f2fs, lido agora,
declarar blocos dentro do trecho; a imagem não tiver assinatura HFS+ ou HFSX,
não for múltiplo de 4 KiB ou não couber no trecho menos a reserva do fim
(o fstab reserva os últimos 20 KiB: length=-20480); o hash não bater com
--sha256; ou a bateria estiver abaixo de 30 % sem carregador.

Cada pwrite é conferido contra os limites do trecho antes de ir ao disco.
"""
import gzip
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from f2fs_resize_probe import BLOCK, F2FS_MAGIC, mount_of, parse_super  # noqa: E402
from f2fs_shrink_userdata import tail_start  # noqa: E402

LOG_DIR = "/cache/s21xnu"
WORD = "GRAVAR-IOS"
RESERVE_BLOCKS = 16          # >= 20480 bytes do length=-20480 do fstab, arredondado com folga
CHUNK = 4 << 20
HFS_SIGNATURES = (b"H+", b"HX")


class Refused(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Refused(msg)


def check_tail(tail, part, part_blocks, sb):
    """O trecho registrado ainda é livre: mesma partição, mesmo tamanho, e o
    f2fs (superbloco lido agora) termina antes dele."""
    need(tail.get("partition") == part, "ios-tail.json é da %s, o /data está sobre %s" % (tail.get("partition"), part))
    need(tail.get("partition_blocks") == part_blocks,
         "a partição mudou de tamanho (%s no registro, %d agora)" % (tail.get("partition_blocks"), part_blocks))
    sec = sb["blocks_per_seg"] * sb["segs_per_sec"]
    start = tail["tail_start_block"]
    need(sb["block_count"] <= start, "o f2fs declara %d blocos, além do início do trecho (%d)" % (sb["block_count"], start))
    need(start == tail_start(sb["block_count"], sec), "o trecho registrado (%d) não é a seção seguinte ao f2fs (%d)"
         % (start, tail_start(sb["block_count"], sec)))
    need(start % sec == 0, "trecho fora do alinhamento de seção")
    need(tail["tail_blocks"] == part_blocks - start, "ios-tail.json incoerente")
    return start, tail["tail_blocks"] - RESERVE_BLOCKS


def check_image_header(head):
    need(len(head) >= 1026, "imagem curta demais")
    sig = head[1024:1026]
    need(sig in HFS_SIGNATURES, "sem assinatura HFS+/HFSX no offset 1024 (achei %r)" % sig)
    return sig.decode()


def open_image(path):
    return gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")


def scan_image(path):
    """Lê a imagem inteira uma vez: (bytes, sha256, assinatura)."""
    h = hashlib.sha256()
    n = 0
    sig = None
    with open_image(path) as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            if sig is None:
                sig = check_image_header(b)
            h.update(b)
            n += len(b)
    need(sig is not None, "imagem vazia")
    return n, h.hexdigest(), sig


def plan(img_bytes, start, max_blocks):
    need(img_bytes % BLOCK == 0, "imagem de %d bytes não é múltiplo de 4 KiB" % img_bytes)
    blocks = img_bytes // BLOCK
    need(0 < blocks <= max_blocks, "imagem de %d blocos não cabe no trecho (%d)" % (blocks, max_blocks))
    need(start + blocks < 1 << 32, "bloco além de 32 bits (o mapa UFS é u32)")
    return {"tail_start_block": start, "blocks": blocks, "gib": round(blocks * BLOCK / 2**30, 3)}


def write_image(dev, path, start, blocks, max_blocks, progress=None):
    """Grava em fluxo; cada pwrite é conferido contra [start, start+max_blocks)."""
    lo, hi = start * BLOCK, (start + max_blocks) * BLOCK
    end = (start + blocks) * BLOCK
    h = hashlib.sha256()
    fd = os.open(dev, os.O_WRONLY)
    try:
        off = lo
        with open_image(path) as f:
            while True:
                b = f.read(CHUNK)
                if not b:
                    break
                need(lo <= off and off + len(b) <= min(hi, end), "pwrite fora do trecho em %d" % off)
                h.update(b)
                w = os.pwrite(fd, b, off)
                need(w == len(b), "pwrite curto em %d" % off)
                off += w
                if progress:
                    progress(off - lo, end - lo)
        need(off == end, "a imagem mudou de tamanho durante a gravação")
        os.fsync(fd)
    finally:
        os.close(fd)
    return h.hexdigest()


def read_back(dev, start, blocks):
    h = hashlib.sha256()
    fd = os.open(dev, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        off, end = start * BLOCK, (start + blocks) * BLOCK
        while off < end:
            b = os.pread(fd, min(CHUNK, end - off), off)
            need(b, "leitura curta em %d" % off)
            h.update(b)
            off += len(b)
    finally:
        os.close(fd)
    return h.hexdigest()


def userdata_layout():
    m = mount_of()
    need(m and m[1] == "f2fs", "/data não é f2fs")
    real = os.path.realpath(m[0])
    slaves = os.listdir("/sys/class/block/%s/slaves" % os.path.basename(real))
    need(len(slaves) == 1, "dm do /data com %d dispositivos por baixo" % len(slaves))
    part = slaves[0]
    need(os.path.realpath("/dev/block/by-name/userdata") == "/dev/block/" + part, "%s não é a userdata" % part)
    with open("/sys/class/block/%s/size" % part) as f:
        part_blocks = int(f.read()) * 512 // BLOCK
    fd = os.open(real, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        sb = parse_super(os.pread(fd, BLOCK, 0))
    finally:
        os.close(fd)
    need(sb["magic"] == F2FS_MAGIC, "superbloco sem magic f2fs")
    return part, part_blocks, sb


def battery_ok():
    def rd(name):
        try:
            with open("/sys/class/power_supply/battery/" + name) as f:
                return f.read().strip()
        except OSError:
            return None
    cap, status = rd("capacity"), rd("status")
    capn = int(cap) if cap and cap.isdigit() else None
    return capn is None or capn >= 30 or status in ("Charging", "Full"), capn, status


def main(argv):
    log = []

    def say(s):
        print(s, flush=True)
        log.append(s)

    def arg(name):
        return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None

    try:
        need(os.geteuid() == 0, "rode como root (su -c ...)")
        part, part_blocks, sb = userdata_layout()
        with open(os.path.join(LOG_DIR, "ios-tail.json")) as f:
            tail = json.load(f)
        start, max_blocks = check_tail(tail, part, part_blocks, sb)
        dev = "/dev/block/" + part
        say("f2fs: %d blocos; trecho livre: bloco %d da %s, até %d blocos (%.3f GiB)"
            % (sb["block_count"], start, part, max_blocks, max_blocks * BLOCK / 2**30))

        if "--ler-bloco" in argv:
            # 0152 (ufsmapw_test): o kernel grava S21XNU-MAPW-TEST + carimbo num
            # bloco do trecho fora da imagem; aqui só se lê esse bloco
            n = int(arg("--ler-bloco"))
            need(start <= n < start + max_blocks, "bloco %d fora do trecho" % n)
            fd = os.open(dev, os.O_RDONLY)
            try:
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                b = os.pread(fd, BLOCK, n * BLOCK)
            finally:
                os.close(fd)
            say("bloco %d: %s" % (n, b[:24].hex()))
            ok = b[:16] == b"S21XNU-MAPW-TEST" and all(b[i] == (i * 7 + 1) & 0xFF for i in range(24, BLOCK))
            say("marca do teste de escrita: %s" % ("PRESENTE (carimbo 0x%x)" % int.from_bytes(b[16:24], "little")
                                                 if ok else "ausente"))
            return 0

        if "--conferir" in argv:
            with open(os.path.join(LOG_DIR, "ios-root.json")) as f:
                rec = json.load(f)
            need(rec["tail_start_block"] == start and rec["partition"] == part, "ios-root.json não bate com o trecho")
            say("relendo %d blocos..." % rec["blocks"])
            got = read_back(dev, start, rec["blocks"])
            need(got == rec["sha256"], "a raiz no disco não bate: %s, esperado %s" % (got, rec["sha256"]))
            say("raiz íntegra: %s" % got)
            return 0

        img = next((a for a in argv if not a.startswith("--") and a not in (arg("--sha256"), arg("--confirmar"))), None)
        need(img and os.path.isfile(img), "informe o caminho da imagem (iosroot.img ou .img.gz)")
        want = (arg("--sha256") or "").lower()
        need(len(want) == 64, "informe --sha256 com o sha256sum da imagem crua (do PC)")
        say("lendo a imagem para conferir (%s)..." % img)
        nbytes, digest, sig = scan_image(img)
        p = plan(nbytes, start, max_blocks)
        say("imagem %s: %d blocos (%.3f GiB), sha256 %s" % (sig, p["blocks"], p["gib"], digest))
        need(digest == want, "o sha256 da imagem não bate com o do PC (cópia corrompida?)")
        ok, cap, status = battery_ok()
        need(ok, "bateria em %s%% sem carregador; ligue o carregador" % cap)
        if arg("--confirmar") != WORD:
            say("SIMULAÇÃO: nada foi gravado. Para gravar: --confirmar %s" % WORD)
            return 0

        part2, blocks2, sb2 = userdata_layout()          # de novo, logo antes de gravar
        need((part2, blocks2, sb2["block_count"]) == (part, part_blocks, sb["block_count"]), "o /data mudou durante a conferência")
        say("gravando em %s a partir do byte %d..." % (dev, start * BLOCK))
        t0 = time.time()
        last = [0]

        def progress(done, total):
            pct = done * 100 // total
            if pct >= last[0] + 10:
                last[0] = pct
                print("  %d%%" % pct, flush=True)

        wrote = write_image(dev, img, start, p["blocks"], max_blocks, progress)
        need(wrote == want, "a imagem lida durante a gravação mudou (%s)" % wrote)
        say("gravado em %.0f s; relendo do disco..." % (time.time() - t0))
        back = read_back(dev, start, p["blocks"])
        need(back == want, "a releitura não bate: %s" % back)
        _, _, sb3 = userdata_layout()
        need(sb3["block_count"] == sb["block_count"], "o superbloco do f2fs mudou")
        rec = dict(p, partition=part, gpt_name="userdata", partition_blocks=part_blocks, sha256=want,
                   hfs_signature=sig, image=os.path.basename(img), date=time.strftime("%Y-%m-%d %H:%M:%S"))
        with open(os.path.join(LOG_DIR, "ios-root.json"), "w") as f:
            json.dump(rec, f, indent=2)
        say("raiz gravada e conferida; registro em %s/ios-root.json (copie para o PC para o kit do XNU)" % LOG_DIR)
        return 0
    except Refused as e:
        say("RECUSADO: %s" % e)
        return 2
    except OSError as e:
        say("ERRO: %s" % e)
        return 1
    finally:
        try:
            with open(os.path.join(LOG_DIR, "ios-root.log"), "a") as f:
                f.write("== %s %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), " ".join(argv), "\n".join(log)))
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
