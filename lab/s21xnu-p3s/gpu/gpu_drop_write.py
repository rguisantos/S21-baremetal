#!/usr/bin/env python3
"""Grava os arquivos da GPU (Mesa/Panfrost do fork) num pacote no trecho do iOS da userdata (patch 0176 do fork).

O Android não escreve no HFS+ da raiz do iOS; o kernel com o 0176 (boot-arg
s21drop=BLOCO) copia os arquivos do pacote para /usr/bin da raiz no boot,
antes do launchd, conferindo o SHA-256 de cada um. Os arquivos são os do
artefato mesa-ios-p3s do workflow mesa-ios.yml do fork, conferidos pelos
hashes fixados aqui (ARTEFATO); nenhum outro arquivo é aceito.

Rodar como root no Android (Termux), com o zip do artefato extraído numa pasta:

  su -c "... gpu_drop_write.py PASTA"                          # simula
  su -c "... gpu_drop_write.py PASTA --confirmar GRAVAR-GPU"   # grava e relê
  su -c "... gpu_drop_write.py --conferir"                     # só relê
  su -c "... gpu_drop_write.py PASTA --gl-args 'gltrace=1-99999 ...' --confirmar GRAVAR-GPU"

--metal PASTA_METAL põe também o Metal por processo (kernel com o 0210, boot-args sweetmetal=2 s21metal=1):
libredwoodair.dylib, libs21metalon.dylib e RedwoodMetal.bundle/{RedwoodMetal,Info.plist}, do artefato
mesa-ios-p3s rodado com air=1 (branch claude/p3s-metal), conferidos pelos hashes de METAL.

--gl-args põe também /usr/bin/s21-gl.args no pacote (EAGL V43 o lê junto com os
boot-args): uma linha curta de opções do EAGL (gl.../vblur=..., só letras,
números e , . - _), sem precisar de outra imagem de boot.

O pacote fica GPU_AFTER_IMAGE blocos depois do fim da imagem do iOS (o blob do
Wi-Fi fica em +16 e tem menos de 2 MiB), dentro do trecho do iOS e da janela
ufsmapw. Formato (o mesmo do s21_drop.c): bloco 0 = "S21XNU-DROP-1" com zeros
até 16 bytes, u32 quantidade; a partir do byte 32, uma entrada de 160 bytes por
arquivo: caminho[96], u32 primeiro bloco (relativo ao pacote), u32 bytes,
u32 modo, u32 livre, sha256[32], 16 livres; cada arquivo começa num bloco novo.
"""
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "storage"))
from ios_root_write import BLOCK, LOG_DIR, Refused, check_tail, need, userdata_layout, battery_ok  # noqa: E402

MAGIC = b"S21XNU-DROP-1\0\0\0"
WORD = "GRAVAR-GPU"
GPU_AFTER_IMAGE = 4096         # 16 MiB depois do fim da imagem
ENTRY = 160
DEST = "/usr/bin/"

# mesa-ios.yml do fork rguisantos/s21xnu, run 47462046441 (commit 7396073): libs21eagl V53 (uploads grandes conferidos
# contra o mapa de memória do processo; só as linhas que existem vão à GPU: logs 55/57, memcpy do backboardd fora de
# um mapeamento em glTexImage2D); libs21drm V52 da run 47437458924 (mesmos bytes); libs21ci igual à run 47252956449;
# os outros seis são os mesmos bytes da run 46897465950 (commit b432037)
ARTEFATO = {
    "libEGL.1.dylib": "72ae3d6e5a174897b11487439310f71c5ddbcffc63f84e3c3091530fc44357ed",
    "libEGL.dylib": "273bf66741266f47af5274a4268d18e57464a0ae936c07b441accafec2600b98",
    "libGLESv2.2.dylib": "8abca4e119e0681c6a1c9bb78b423d2b52618d107420ae0ebbf9bf2a4157c3c0",
    "libGLESv2.dylib": "42294d28442171ee9eb64f128d4a3e2d6c7fefd5a59dc1b7b7e58080a472d6b6",
    "libgallium-26.2.4.dylib": "ee914f4008aec912d654564e6332bc2d07b805c99bcf0185ca7f16b12edb9b49",
    "libs21drm.dylib": "fa5e79e4c04dc57bbc7dd4902e8e3781d419b865ef1f2784297fde1676ea569a",
    "libs21ci.dylib": "77a27c55f8e3984e291980269656a0febd20715baad1fd3589ec633514bb598e",
    "libs21eagl.dylib": "ea52d10493918cbf5275e1f59c966316c0724d6a329502380be3108bf45112ba",
    "s21-gpu-test": "a00d00ff4584e7b637d2c13619244895c3debae8fded33ffb9063ef7c6f3b6ea",
}

# mesa-ios.yml com air=1 do fork (branch claude/p3s-metal), run METAL_RUN: o driver Metal do Jesvi-iOS (MIT)
# sobre o nosso Mesa 26.2.4 Panfrost. Caminhos relativos a /usr/bin; o 0210 do kernel aceita um nível de .bundle.
METAL_RUN = "47494647268"
METAL = {
    "libredwoodair.dylib": ("31c7a01c01a2592fc0e96ca7e561e2bb69154a51c7e9984f9cab5349333d7fc5", 0o755),
    "libs21metalon.dylib": ("19129abb798cb58a08ea15aa686baf4760d32b93c6452bbf251bd33822106029", 0o755),
    "RedwoodMetal.bundle/RedwoodMetal": ("a9178f5d9632a14ba5584c1ceb159079fdfa6709b52378e83468bbb7fbcd9058", 0o755),
    "RedwoodMetal.bundle/Info.plist": ("96f6896e6e1137cb92ffd735bc58ee87a5be1de06c2fb414f8bd75eb0e930d3d", 0o644),
}


def dest_ok(path):
    """O mesmo que path_ok() do s21_drop.c (0176 + 0210): /usr/bin/NOME ou /usr/bin/NOME.bundle/ARQUIVO."""
    # O kernel recebe path[96] como string C: NUL embutido faria duas entradas
    # Python diferentes virarem o mesmo destino após o truncamento.
    if not isinstance(path, str) or "\0" in path or not path.isascii():
        return False
    rest = path[len(DEST):] if path.startswith(DEST) else ""
    if not rest or ".." in path or not 0 < len(path.encode("ascii")) < 96:
        return False
    parts = rest.split("/")
    if len(parts) == 1:
        return True
    return len(parts) == 2 and parts[0].endswith(".bundle") and len(parts[0]) > len(".bundle") and parts[1] != ""


def build_pack(files):
    """files: lista de (caminho absoluto, bytes, modo). Devolve o pacote alinhado a 4 KiB."""
    need(0 < len(files) <= (BLOCK - 32) // ENTRY, "quantidade de arquivos inválida")
    paths = [path for path, _, _ in files]
    need(len(set(paths)) == len(paths), "destinos duplicados no pacote")
    hdr = bytearray(BLOCK)
    hdr[:16] = MAGIC
    struct.pack_into("<I", hdr, 16, len(files))
    body = bytearray()
    for i, (path, data, mode) in enumerate(files):
        pb = path.encode()
        need(dest_ok(path) and data, "caminho ou arquivo inválido: %s" % path)
        first = 1 + len(body) // BLOCK
        e = 32 + i * ENTRY
        hdr[e:e + len(pb)] = pb
        struct.pack_into("<IIII", hdr, e + 96, first, len(data), mode & 0o777, 0)
        hdr[e + 112:e + 144] = hashlib.sha256(data).digest()
        body += data + bytes(-len(data) % BLOCK)
    return bytes(hdr + body)


def parse_pack(head):
    """Lê o cabeçalho: lista de (caminho, primeiro bloco, bytes, modo, sha256 hex)."""
    need(len(head) == BLOCK, "cabeçalho incompleto")
    need(head[:16] == MAGIC, "sem cabeçalho do pacote")
    n = struct.unpack_from("<I", head, 16)[0]
    need(0 < n <= (BLOCK - 32) // ENTRY, "quantidade inválida no cabeçalho")
    out = []
    for i in range(n):
        e = 32 + i * ENTRY
        path = head[e:e + 96].split(b"\0")[0].decode()
        first, size, mode, _ = struct.unpack_from("<IIII", head, e + 96)
        need(first >= 1 and size > 0, "posição ou tamanho inválido no cabeçalho")
        out.append((path, first, size, mode, head[e + 112:e + 144].hex()))
    return out


GL_ARGS_PATH = DEST + "s21-gl.args"
GL_ARGS_TOKEN = re.compile(r"^(gl[a-z][a-z0-9_]*|vblur|s21glerr|touch_lat)=[0-9A-Za-z,._-]{1,40}$")


def gl_args_file(text):
    """A linha de opções do EAGL para /usr/bin/s21-gl.args, conferida token a token."""
    words = text.split()
    need(0 < len(words) <= 12 and len(text) <= 200, "--gl-args: de 1 a 12 opções, até 200 caracteres")
    for w in words:
        need(GL_ARGS_TOKEN.match(w) is not None, "--gl-args: opção não aceita: %r" % w)
    return (GL_ARGS_PATH, (" ".join(words) + "\n").encode(), 0o644)


def load_artifact(src):
    files = []
    for name, want in ARTEFATO.items():
        with open(os.path.join(src, name), "rb") as f:
            data = f.read()
        need(hashlib.sha256(data).hexdigest() == want, "%s: SHA-256 diferente do artefato fixado" % name)
        files.append((DEST + name, data, 0o755))
    return files


def load_metal(src):
    files = []
    for name, (want, mode) in METAL.items():
        with open(os.path.join(src, name), "rb") as f:
            data = f.read()
        need(hashlib.sha256(data).hexdigest() == want, "%s: SHA-256 diferente do artefato Metal fixado" % name)
        files.append((DEST + name, data, mode))
    return files


def pack_block(rec):
    return rec["tail_start_block"] + rec["blocks"] + GPU_AFTER_IMAGE


def write_pack(dev, blk, pack, lo, hi):
    need(lo <= blk and blk + len(pack) // BLOCK <= hi, "pacote fora do trecho")
    fd = os.open(dev, os.O_WRONLY)
    try:
        need(os.pwrite(fd, pack, blk * BLOCK) == len(pack), "pwrite curto")
        os.fsync(fd)
    finally:
        os.close(fd)


def read_pack(dev, blk, nbytes):
    fd = os.open(dev, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        return os.pread(fd, nbytes, blk * BLOCK)
    finally:
        os.close(fd)


def check_readback(head, read_all):
    need(read_all[:BLOCK] == head, "cabeçalho relido difere do esperado")
    ents = parse_pack(head)
    for path, first, size, _, sha in ents:
        got = hashlib.sha256(read_all[first * BLOCK:first * BLOCK + size]).hexdigest()
        need(got == sha, "%s: relido com SHA-256 %s" % (path, got))
    return ents


def parse_cli(argv):
    """Parser estrito: preserva caminhos iguais e rejeita opções/posicionais desconhecidos."""
    if argv == ["--conferir"]:
        return {"conferir": True, "mesa": None, "metal": None, "gl_args": None, "confirmar": None}
    opts = {"conferir": False, "mesa": None, "metal": None, "gl_args": None, "confirmar": None}
    flags = {"--metal": "metal", "--gl-args": "gl_args", "--confirmar": "confirmar"}
    i = 0
    while i < len(argv):
        item = argv[i]
        if item in flags:
            key = flags[item]
            need(opts[key] is None, "%s não pode ser repetido" % item)
            need(i + 1 < len(argv) and not argv[i + 1].startswith("--"), "%s exige um valor" % item)
            opts[key] = argv[i + 1]
            i += 2
        elif item.startswith("--"):
            raise Refused("opção desconhecida: %s" % item)
        else:
            need(opts["mesa"] is None, "informe apenas uma pasta Mesa")
            opts["mesa"] = item
            i += 1
    need(opts["mesa"] is not None, "pasta Mesa ausente")
    return opts


def main(argv):
    try:
        opts = parse_cli(argv)
        need(os.geteuid() == 0, "rode como root (su -c ...)")
        part, part_blocks, sb = userdata_layout()
        with open(os.path.join(LOG_DIR, "ios-tail.json")) as f:
            tail = json.load(f)
        start, max_blocks = check_tail(tail, part, part_blocks, sb)
        with open(os.path.join(LOG_DIR, "ios-root.json")) as f:
            rec = json.load(f)
        need(rec["tail_start_block"] == start, "ios-root.json não bate com o trecho")
        blk = pack_block(rec)
        dev = "/dev/block/" + part
        lo, hi = start, start + max_blocks
        if opts["conferir"]:
            need(lo <= blk < hi, "cabeçalho fora do trecho")
            head = read_pack(dev, blk, BLOCK)
            ents = parse_pack(head)
            total = max(f + -(-s // BLOCK) for _, f, s, _, _ in ents)
            need(blk + total <= hi, "pacote fora do trecho")
            check_readback(head, read_pack(dev, blk, total * BLOCK))
            for path, first, size, mode, sha in ents:
                print("%s: %d bytes, modo %o, sha256 %s ok" % (path, size, mode, sha[:16]))
            print("pacote íntegro no bloco %d. Boot-arg: s21drop=%d" % (blk, blk))
            return 0
        files = load_artifact(opts["mesa"])
        if opts["metal"] is not None:
            files += load_metal(opts["metal"])
            print("metal: %d arquivos (precisa do kernel com o 0210 e sweetmetal=2 s21metal=1)" % len(METAL))
        if opts["gl_args"] is not None:
            files.append(gl_args_file(opts["gl_args"]))
            print("gl.args: %s" % files[-1][1].decode().strip())
        pack = build_pack(files)
        print("pacote: %d bytes (%d blocos) para o bloco %d da %s; imagem termina em %d"
              % (len(pack), len(pack) // BLOCK, blk, part, start + rec["blocks"]))
        need(blk >= start + rec["blocks"] + 16 + 1024 and blk + len(pack) // BLOCK <= hi,
             "pacote fora do espaço livre do trecho")
        if opts["confirmar"] != WORD:
            print("SIMULAÇÃO: nada foi gravado. Para gravar: --confirmar %s" % WORD)
            return 0
        ok, cap, _ = battery_ok()
        need(ok, "bateria em %s%% sem carregador" % cap)
        write_pack(dev, blk, pack, lo, hi)
        ents = check_readback(pack[:BLOCK], read_pack(dev, blk, len(pack)))
        for path, first, size, mode, sha in ents:
            print("%s: %d bytes no bloco %d, sha256 ok" % (path, size, blk + first))
        print("gravado e conferido. Boot-arg: s21drop=%d" % blk)
        return 0
    except Refused as e:
        print("RECUSADO: %s" % e)
        return 2
    except OSError as e:
        print("ERRO: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
