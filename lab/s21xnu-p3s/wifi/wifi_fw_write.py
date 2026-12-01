#!/usr/bin/env python3
"""Grava o firmware do Wi-Fi BCM4389 num blob no trecho do iOS da userdata (patch 0153 do fork).

O Android não escreve no HFS+ da raiz do iOS; o kernel com o 0153 lê os três
arquivos deste blob (boot-arg sweetwififw=BLOCO), conferindo o SHA-256 de cada
um. Os arquivos são os do próprio aparelho (/vendor/firmware/wifi), conferidos
pelos hashes fixados no prepare_wifi_files.py; não entram em nenhum repositório.

Rodar como root no Android (Termux):

  su -c "... wifi_fw_write.py"                          # simula
  su -c "... wifi_fw_write.py --confirmar GRAVAR-WIFI"  # grava e relê
  su -c "... wifi_fw_write.py --conferir"               # só relê

O blob fica no bloco BLOB_BLOCK da userdata: depois da imagem do iOS e do bloco
de teste de escrita do 0152, dentro do trecho do iOS (ios-tail.json) e da
janela ufsmapw. Formato: bloco 0 = "S21XNU-WIFI-FW1\\0", u32 quantidade, e a
partir do byte 32 uma entrada de 96 bytes por arquivo: nome[48], u32 primeiro
bloco (relativo ao blob), u32 bytes, sha256[32], 8 livres; cada arquivo começa
num bloco novo.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "storage"))
from prepare_wifi_files import FILES  # noqa: E402
from ios_root_write import BLOCK, LOG_DIR, Refused, check_tail, need, userdata_layout, battery_ok  # noqa: E402

VENDOR = "/vendor/firmware/wifi"
MAGIC = b"S21XNU-WIFI-FW1\0"
WORD = "GRAVAR-WIFI"
BLOB_AFTER_IMAGE = 16          # blocos depois do fim da imagem (o teste do 0152 fica em +8)
ENTRY = 96


def build_blob(files):
    """files: lista de (nome, bytes). Devolve o blob alinhado a 4 KiB."""
    need(0 < len(files) <= (BLOCK - 32) // ENTRY, "quantidade de arquivos inválida")
    hdr = bytearray(BLOCK)
    hdr[:16] = MAGIC
    struct.pack_into("<I", hdr, 16, len(files))
    body = bytearray()
    for i, (name, data) in enumerate(files):
        nb = name.encode()
        need(0 < len(nb) < 48 and data, "nome ou arquivo inválido: %s" % name)
        first = 1 + len(body) // BLOCK
        e = 32 + i * ENTRY
        hdr[e:e + len(nb)] = nb
        struct.pack_into("<II", hdr, e + 48, first, len(data))
        hdr[e + 56:e + 88] = hashlib.sha256(data).digest()
        body += data + bytes(-len(data) % BLOCK)
    return bytes(hdr + body)


def parse_blob(head):
    """Lê o cabeçalho: lista de (nome, primeiro bloco, bytes, sha256 hex)."""
    need(head[:16] == MAGIC, "sem cabeçalho do blob")
    n = struct.unpack_from("<I", head, 16)[0]
    out = []
    for i in range(n):
        e = 32 + i * ENTRY
        name = head[e:e + 48].split(b"\0")[0].decode()
        first, size = struct.unpack_from("<II", head, e + 48)
        out.append((name, first, size, head[e + 56:e + 88].hex()))
    return out


def blob_block(rec):
    return rec["tail_start_block"] + rec["blocks"] + BLOB_AFTER_IMAGE


def load_vendor(src=VENDOR):
    files = []
    for vendor, (target, want) in FILES.items():
        with open(os.path.join(src, vendor), "rb") as f:
            data = f.read()
        need(hashlib.sha256(data).hexdigest() == want, "%s: SHA-256 diferente do fixado (outra revisão?)" % vendor)
        files.append((target, data))
    return files


def write_blob(dev, blk, blob, lo, hi):
    need(lo <= blk and blk + len(blob) // BLOCK <= hi, "blob fora do trecho")
    fd = os.open(dev, os.O_WRONLY)
    try:
        need(os.pwrite(fd, blob, blk * BLOCK) == len(blob), "pwrite curto")
        os.fsync(fd)
    finally:
        os.close(fd)


def read_blob(dev, blk, nbytes):
    fd = os.open(dev, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        return os.pread(fd, nbytes, blk * BLOCK)
    finally:
        os.close(fd)


def check_readback(blob_head, read_all):
    """Confere cada arquivo do blob relido contra o SHA-256 do cabeçalho."""
    ents = parse_blob(blob_head)
    for name, first, size, sha in ents:
        got = hashlib.sha256(read_all[first * BLOCK:first * BLOCK + size]).hexdigest()
        need(got == sha, "%s: relido com SHA-256 %s" % (name, got))
    return ents


def main(argv):
    def arg(name):
        return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None
    try:
        need(os.geteuid() == 0, "rode como root (su -c ...)")
        part, part_blocks, sb = userdata_layout()
        with open(os.path.join(LOG_DIR, "ios-tail.json")) as f:
            tail = json.load(f)
        start, max_blocks = check_tail(tail, part, part_blocks, sb)
        with open(os.path.join(LOG_DIR, "ios-root.json")) as f:
            rec = json.load(f)
        need(rec["tail_start_block"] == start, "ios-root.json não bate com o trecho")
        blk = blob_block(rec)
        dev = "/dev/block/" + part
        lo, hi = start, start + max_blocks
        if "--conferir" in argv:
            head = read_blob(dev, blk, BLOCK)
            ents = parse_blob(head)
            total = max(f + -(-s // BLOCK) for _, f, s, _ in ents)
            check_readback(head, read_blob(dev, blk, total * BLOCK))
            for name, first, size, sha in ents:
                print("%s: %d bytes, sha256 %s ok" % (name, size, sha[:16]))
            print("blob íntegro no bloco %d" % blk)
            return 0
        blob = build_blob(load_vendor(arg("--vendor") or VENDOR))
        print("blob: %d bytes (%d blocos) para o bloco %d da %s; imagem termina em %d"
              % (len(blob), len(blob) // BLOCK, blk, part, start + rec["blocks"]))
        need(blk >= start + rec["blocks"] and blk + len(blob) // BLOCK <= hi, "blob fora do espaço livre do trecho")
        if arg("--confirmar") != WORD:
            print("SIMULAÇÃO: nada foi gravado. Para gravar: --confirmar %s" % WORD)
            return 0
        ok, cap, _ = battery_ok()
        need(ok, "bateria em %s%% sem carregador" % cap)
        write_blob(dev, blk, blob, lo, hi)
        ents = check_readback(blob[:BLOCK], read_blob(dev, blk, len(blob)))
        for name, first, size, sha in ents:
            print("%s: %d bytes no bloco %d, sha256 ok" % (name, size, blk + first))
        print("gravado e conferido. Boot-args: sweetwifi=4 sweetwififw=%d" % blk)
        return 0
    except Refused as e:
        print("RECUSADO: %s" % e)
        return 2
    except OSError as e:
        print("ERRO: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
