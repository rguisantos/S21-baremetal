#!/usr/bin/env python3
"""Acrescenta o firmware do decodificador de vídeo (MFC), e a biblioteca que o oferece ao iOS, ao pacote que o iOS copia no boot.

O firmware é da Samsung e está no Android deste mesmo aparelho, em /vendor/firmware/mfc_fw.bin. Ele não vai para o
git nem sai do aparelho: esta ferramenta o lê ali e o põe, como /usr/bin/mfc_fw.bin, no pacote que
gpu/gpu_drop_write.py gravou (o do boot-arg s21drop=BLOCO). Os arquivos que já estão no pacote ficam como estão, com os
mesmos bytes e no mesmo lugar. O kernel (0260 do fork, s21mfc=3 a 5) pede ao hipervisor que confira a assinatura.

A biblioteca (libs21mfc.dylib, userland/s21mfc do fork) só é usada com s21mfc=5: o kernel a põe no mediaserverd (0262).

Rodar como root no Android (Termux):

  su -c "... mfc_drop_add.py"                              # simula: mostra o pacote de agora e o que mudaria
  su -c "... mfc_drop_add.py --confirmar GRAVAR-VIDEO"     # grava e relê
  su -c "... mfc_drop_add.py --firmware ARQUIVO ..."       # outro caminho de origem
  su -c "... mfc_drop_add.py --biblioteca libs21mfc.dylib ..."   # o firmware e a biblioteca

Gravar de novo a Mesa com gpu_drop_write.py refaz o pacote sem o firmware. O que o iOS já copiou para /usr/bin continua na raiz dele
até a raiz ser regravada; depois disso, rode esta ferramenta outra vez.

Ordem da gravação: primeiro os dados novos, depois do fim do que existe, e só então o cabeçalho. Se faltar energia no meio, o
cabeçalho antigo ainda vale e aponta para dados que não mudaram.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gpu"))
import gpu_drop_write as g  # noqa: E402
from gpu_drop_write import BLOCK, LOG_DIR, Refused, battery_ok, check_tail, need, userdata_layout  # noqa: E402

WORD = "GRAVAR-VIDEO"
SOURCE = "/vendor/firmware/mfc_fw.bin"
DEST = "/usr/bin/mfc_fw.bin"
LIB_DEST = "/usr/bin/libs21mfc.dylib"
LEAST, MOST = 0x10000, 0x100000         # os limites do kernel (MF_FW_LEAST e MF_FW_BYTES do s21_mfc.c)


def read_firmware(path):
    with open(path, "rb") as f:
        data = f.read(MOST + 1)
    need(LEAST <= len(data) <= MOST and len(data) % 4 == 0, "%s: tamanho que o kernel não aceita (%d bytes lidos)" % (path, len(data)))
    need(len(set(data[:4096])) > 1, "%s: começo do arquivo vazio" % path)
    return data


def read_library(path):
    with open(path, "rb") as f:
        data = f.read((4 << 20) + 1)
    # Mach-O de 64 bits, arm64, biblioteca dinâmica (MH_DYLIB)
    need(len(data) <= 4 << 20 and data[:8] == bytes.fromhex("cffaedfe0c000001") and data[12:16] == b"\x06\0\0\0",
         "%s: não é uma biblioteca arm64" % path)
    need(LIB_DEST.encode() in data[:32768], "%s: não é a libs21mfc" % path)
    return data


def blocks(size):
    return -(-size // BLOCK)


def end_of(ents):
    """Primeiro bloco livre depois dos arquivos do pacote, relativo a ele."""
    return max(first + blocks(size) for _, first, size, _, _ in ents)


def add(old, files):
    """old: o pacote inteiro como está no disco. files: lista de (destino, dados, modo). Devolve (cabeçalho novo, bloco dos dados
    novos, dados novos, destinos que entram), ou None se o pacote já tem todos assim."""
    ents = g.check_readback(old[:BLOCK], old)
    need(all(g.dest_ok(e[0]) for e in ents) and all(g.dest_ok(f[0]) for f in files), "o pacote tem um destino que o kernel não aceita")
    have = {(e[0], e[3], e[4]) for e in ents}
    new = [(dest, data, mode, hashlib.sha256(data).hexdigest()) for dest, data, mode in files]
    new = [f for f in new if (f[0], f[2], f[3]) not in have]
    if not new:
        return None
    keep = [e for e in ents if e[0] not in {f[0] for f in new}]
    # uma versão diferente vai para depois de tudo: o cabeçalho antigo segue válido até o novo ser gravado
    first, body = end_of(ents), b""
    added = []
    for dest, data, mode, sha in new:
        added.append((dest, first + len(body) // BLOCK, len(data), mode, sha))
        body += data + bytes(-len(data) % BLOCK)
    count = len(keep) + len(added)
    need(count <= (BLOCK - 32) // g.ENTRY, "o pacote está cheio")
    head = bytearray(BLOCK)
    head[:16] = g.MAGIC
    head[16:20] = count.to_bytes(4, "little")
    for i, (path, at, size, mode, digest) in enumerate(keep + added):
        e = 32 + i * g.ENTRY
        head[e:e + len(path)] = path.encode("ascii")
        for k, v in enumerate((at, size, mode, 0)):
            head[e + 96 + 4 * k:e + 100 + 4 * k] = v.to_bytes(4, "little")
        head[e + 112:e + 144] = bytes.fromhex(digest)
    return bytes(head), first, body, [a[0] for a in added]


def show(ents):
    for path, first, size, mode, sha in ents:
        print("  %s: %d bytes, modo %o, sha256 %s" % (path, size, mode, sha[:16]))


def parse_cli(argv):
    opts = {"--firmware": SOURCE, "--biblioteca": None, "--confirmar": None}
    need(len(argv) % 2 == 0 and all(a in opts for a in argv[::2]) and len(set(argv[::2])) == len(argv) // 2,
         "uso: mfc_drop_add.py [--firmware ARQUIVO] [--biblioteca ARQUIVO] [--confirmar %s]" % WORD)
    opts.update(zip(argv[::2], argv[1::2]))
    need(opts["--confirmar"] in (None, WORD), "a palavra é %s" % WORD)
    return opts["--firmware"], opts["--biblioteca"], opts["--confirmar"] == WORD


def main(argv):
    try:
        source, library, write = parse_cli(argv)
        need(os.geteuid() == 0, "rode como root (su -c ...)")
        part, part_blocks, sb = userdata_layout()
        with open(os.path.join(LOG_DIR, "ios-tail.json")) as f:
            start, max_blocks = check_tail(json.load(f), part, part_blocks, sb)
        with open(os.path.join(LOG_DIR, "ios-root.json")) as f:
            rec = json.load(f)
        need(rec["tail_start_block"] == start, "ios-root.json não bate com o trecho")
        blk, hi, dev = g.pack_block(rec), start + max_blocks, "/dev/block/" + part
        need(start + rec["blocks"] <= blk < hi, "cabeçalho fora do trecho")
        files = [(DEST, read_firmware(source), 0o644)] + ([(LIB_DEST, read_library(library), 0o755)] if library else [])
        head = g.read_pack(dev, blk, BLOCK)
        need(head[:16] == g.MAGIC, "não há pacote no bloco %d: grave a Mesa antes, com gpu_drop_write.py" % blk)
        total = end_of(g.parse_pack(head))
        need(blk + total <= hi, "pacote fora do trecho")
        old = g.read_pack(dev, blk, total * BLOCK)
        change = add(old, files)
        print("pacote de agora, no bloco %d:" % blk)
        show(g.parse_pack(head))
        if change is None:
            print("ele já tem %s; nada a fazer. Boot-arg: s21drop=%d" % ("estes arquivos" if library else "este firmware", blk))
            return 0
        new_head, first, body, dests = change
        need(blk + first + len(body) // BLOCK <= hi, "não cabe no espaço livre do trecho")
        for dest, data, _ in files:
            if dest in dests:
                print("entra: %s, %d bytes, sha256 %s" % (dest, len(data), hashlib.sha256(data).hexdigest()))
        print("a partir do bloco %d" % (blk + first))
        if not write:
            print("SIMULAÇÃO: nada foi gravado. Para gravar: --confirmar %s" % WORD)
            return 0
        ok, cap, _ = battery_ok()
        need(ok, "bateria em %s%% sem carregador" % cap)
        g.write_pack(dev, blk + first, body, start, hi)
        need(g.read_pack(dev, blk + first, len(body)) == body, "os dados relidos diferem; o cabeçalho antigo não foi tocado")
        g.write_pack(dev, blk, new_head, start, hi)
        show(g.check_readback(new_head, g.read_pack(dev, blk, first * BLOCK + len(body))))
        print("gravado e conferido. Boot-args: s21drop=%d s21mfc=%d" % (blk, 5 if library else 4))
        return 0
    except Refused as e:
        print("RECUSADO: %s" % e)
        return 2
    except OSError as e:
        print("ERRO: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
