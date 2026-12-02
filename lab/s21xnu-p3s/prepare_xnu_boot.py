#!/usr/bin/env python3
"""Kit do segundo boot no SM-G998B HZC2: o XNU do fork pelo S-Boot (depois da foto da sonda).

  prepare_xnu_boot.py --stock-dir DIR --s21xnu CLONE --kernel kernel.development.sweet --out NOVO_DIR
                      [--filefrag ff.txt | --ios-root ios-root.json] [--sweetwifi N] [--cpus N] [--lab-key PEM]

DIR: boot.img e vendor_boot.img do AP HZC2 (conferidos pelos pins, como na
sonda). CLONE: s21xnu no commit fixado e limpo; a série do fork
(lab/s21xnu-p3s/fork/0001–0007) é aplicada numa cópia. KERNEL: o
kernel.development.sweet do artefato `xnu-kernel` do fork; precisa conter
as marcas dos patches 0146, 0148, 0149 e 0150 (o 0150 com o BAR2 primeiro).

O script compila o shim BOARD=p3s (com as linhas da sonda e o patch 0004,
que desmascara o trigger do DECON0 antes de saltar para o XNU), gera o ADT
(`mkadt.py --board=p3s --highmem`, com o mapa UFS se houver --filefrag),
o payload SWEETXNU (`mkpayload.py`) e o boot.img com o rodapé AVB de
laboratório; confere o payload contra o hand-off do LK
(mk_sboot_bootimg.check_payload_memory); e grava boot.img,
AP_s21xnu_xnu.tar(.md5), s21xnu-switch.sh, ROTEIRO-XNU.md, relatorio.json e
SHA256SUMS.

Linha de comando do kernel: verbosa, framebuffer escalado (sweetfb_scale=1),
toque no painel 1440x3200. Com --filefrag (saída de `filefrag -v` do
iosroot.img em /data), raiz pelo mapa UFS com sobreposição em RAM
(ufsov=1: nada é gravado no UFS). Sem ele, o kernel sobe até procurar a
raiz. Com --ios-root (o /cache/s21xnu/ios-root.json que o
storage/ios_root_write.py grava depois de pôr a raiz em claro no fim da
userdata), o mapa UFS tem um trecho só: (0, bloco inicial, blocos). Nada é
gravado no aparelho, e a linha de comando nunca leva `ufsrw`: o log
persistente do fork (0047) grava em first_block + nblocks sem passar pelo
mapa, o que, com a raiz no fim da userdata, cairia no meio do f2fs.
"""
import argparse
import hashlib
import json
import struct
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mk_sboot_bootimg as mk  # noqa: E402
import prepare_first_boot as kit  # noqa: E402
import verify_p3s_profile as vp  # noqa: E402

FORK_SERIES = sorted((HERE / "fork").glob("000[1-7]-*.patch"))
KERNEL_MARKS = {
    "0146 toque": b"touch_panel_w",
    "0148 escala": b"sweetfb_scale",
    "0149 BCM4389": b"14e4:4441 p3s",
    "0150 CA7": b"SYSMEM rev %u coreinfo",
    "0150 BAR2 primeiro": b"BAR2 (%llu KB) first at",
}
MACHO_MAGIC = b"\xcf\xfa\xed\xfe"
# kernels do fork identificados pelo SHA-256 que o workflow imprime no log (série 0008); 0151 não deixa marca
# no binário, então só esta tabela diz se o kernel tem a correção do HID
KERNELS = HERE.parent.parent / "docs" / "references" / "s21xnu-fork-kernels.json"
UFS_MAP_MAX = 8192                      # "SWEET UFS: extent cap 8192"
# RAM do XNU: janela a partir de 0x8c0000000 (HIGH_PHYS_BASE do mkadt), 2048 MiB por padrão. O maior trecho
# contínuo de "System RAM" no banco alto do aparelho é 0x89a800000-0xa0bffffff (/proc/iomem do Android no
# SM-G998B, 02/12/2026); a janela tem de terminar antes de 0xa0c000000. --ram-mb maior passa --mem-size ao mkadt
# (0005-p3s-mkadt-mem-size.patch); o padrão gera a mesma ADT de antes.
RAM_BASE, RAM_END, RAM_MB_DEFAULT = 0x8c0000000, 0xa0c000000, 2048
PATCH5 = HERE / "0005-p3s-mkadt-mem-size.patch"
# touch_ts=1: liga o driver de toque sec_ts (0094); sem ele o SweetHIDTouch abre
# mas nunca recebe toques (p3s, 30/11). Pinos, endereço 0x48 e LDOs do p3s
# iguais aos do t2s (docs/references/s21xnu-board-contract-p3s-t2s-r22-20261127.json)
BASE_ARGS = "-v debug=0xc serial=3 keepsyms=1 sweetfb_scale=1 touch_ts=1 touch_panel_w=1440 touch_panel_h=3200"
# unentitled_ios_sim_launch=1: o kernel do fork é XNU_TARGET_OS_OSX e recusa
# binários de plataforma iOS (launchd morto com CS_KILLED, namespace 9 code
# 0xe) sem esse tunable; NOTES.md do s21xnu, boot 0029u, e no p3s em 29/11
ROOT_ARGS = "rd=ufsroot0 ufsroot=userdata ufsov=1 ufsovmb=1024 rootrw=1 unentitled_ios_sim_launch=1"
SU_OV_MAXBLOCKS = 1 << 24               # 0084: a sobreposição em RAM cobre até 64 GiB
IOS_ROOT_RESERVE = 16                   # storage/ios_root_write.py: fim da partição (length=-20480)


def ufsmap_from_ios_root(rec):
    """Mapa UFS de um trecho só a partir do ios-root.json do aparelho."""
    for k in ("tail_start_block", "blocks", "partition_blocks", "sha256", "gpt_name"):
        kit.need(k in rec, "ios-root.json sem %s" % k)
    start, blocks, part = rec["tail_start_block"], rec["blocks"], rec["partition_blocks"]
    kit.need(rec["gpt_name"] == "userdata", "a raiz precisa estar na userdata (ufsroot=userdata)")
    kit.need(isinstance(start, int) and isinstance(blocks, int) and start > 0 and blocks > 0, "trecho inválido")
    kit.need(start + blocks <= part - IOS_ROOT_RESERVE, "o trecho passa do fim da partição menos a reserva")
    kit.need(start + blocks < 1 << 32, "bloco além de 32 bits")
    kit.need(blocks <= SU_OV_MAXBLOCKS, "raiz maior que a sobreposição em RAM aceita")
    kit.need(len(rec["sha256"]) == 64, "sha256 inválido no ios-root.json")
    return struct.pack("<III", 0, start, blocks)


def identify_kernel(data, table=KERNELS):
    known = json.loads(pathlib.Path(table).read_text())["kernels"]
    k = known.get(kit.sha(data))
    if k is None:
        return {"known": False, "note": "kernel fora da tabela: marcas até 0150 conferidas; a correção HID 0151 "
                                         "não é identificável no binário"}
    return dict(known=True, **k)


def check_kernel(data):
    kit.need(data[:4] == MACHO_MAGIC, "kernel: não é Mach-O arm64 (magic %s)" % data[:4].hex())
    missing = [k for k, m in KERNEL_MARKS.items() if m not in data]
    kit.need(not missing, "kernel sem os patches do p3s: falta %s" % ", ".join(missing))


# Interface do iOS sem o console por cima, 30 Hz e sem o amostrador de
# processos (linhas "SMP --- sample N"), como o boot0105.sh do projeto
# original na tela inicial do S21+; os panics deixam de aparecer na tela
GUI_ARGS = "sweetfb_noconsole=1 sweetfb_hz=30 sweetsample=-"
# 0083: UFS em HS-G4 (o boot0105.sh do original usa); só troca o modo do link,
# a leitura de teste é do primeiro bloco da partição
UFSHS_ARGS = "ufshs=1"


def mapw_args(rec, mode):
    """Argumentos do 0152 (fork): escritas pelo mapa dentro do trecho do iOS.

    mode "teste": só grava, relê e compara um bloco do trecho fora da imagem
    (start + blocos + 8); mode "ligado": a raiz passa a gravar no disco (sem a
    sobreposição em RAM). Janela [início do trecho, fim da partição - reserva)."""
    kit.need(mode in ("teste", "ligado"), "modo de escrita inválido: %s" % mode)
    ufsmap_from_ios_root(rec)                      # mesmas travas do mapa
    lo = rec["tail_start_block"]
    hi = rec["partition_blocks"] - IOS_ROOT_RESERVE
    test = lo + rec["blocks"] + 8
    kit.need(lo + rec["blocks"] <= hi and test < hi, "a imagem não deixa bloco livre para o teste")
    if mode == "teste":
        return "ufsmapw_test=%d ufsmapw_lo=%d ufsmapw_hi=%d" % (test, lo, hi)
    return "ufsmapw=1 ufsmapw_lo=%d ufsmapw_hi=%d ufsmapw_test=%d" % (lo, hi, test)


def cmdline(cpus, sweetwifi, with_root, gui=False, ufshs=False):
    kit.need(1 <= cpus <= 8, "--cpus fora de 1..8")
    kit.need(0 <= sweetwifi <= 4, "--sweetwifi fora de 0..4")
    kit.need(not (sweetwifi >= 4 and not with_root),
             "--sweetwifi=4 precisa da raiz (--filefrag): o firmware vem de /usr/local/etc/wifi")
    args = "%s cpus=%d" % (BASE_ARGS, cpus)
    if with_root:
        args += " " + ROOT_ARGS
    if sweetwifi:
        args += " sweetwifi=%d" % sweetwifi
    if gui:
        kit.need(with_root, "--gui só faz sentido com a raiz do iOS")
        # o mudo do 0067 só cala o _cnputs; com serial=3 o kprintf continua
        # desenhado pelo console "serial" de framebuffer (0003), por cima da
        # interface (p3s, kit 7, 30/11): sem serial=3 nada é desenhado
        args = args.replace(" serial=3", "") + " " + GUI_ARGS
    if ufshs:
        kit.need(with_root, "--ufshs só com a raiz do iOS")
        args += " " + UFSHS_ARGS
    kit.need("ufsrw" not in args, "ufsrw na linha de comando (gravaria no UFS)")
    kit.need(not with_root or "ufsov=1" in args, "raiz sem a sobreposição em RAM (ufsov=1)")
    return args


def roteiro(rep):
    root = rep["root"]
    lines = [
        "# Segundo boot: XNU no SM-G998B (p3s)",
        "",
        "Usar só depois da foto da sonda conferida (ROTEIRO.md do primeiro kit).",
        "",
        "boot.img: `%s`" % rep["bootimg"]["sha256"],
        "kernel: `%s` (%d bytes)" % (rep["kernel_sha256"], rep["kernel_bytes"]),
        "build: %s" % (("fork `%s`, run %s, patches até %s" % (rep["kernel_build"]["fork_commit"],
                                                                rep["kernel_build"]["run_id"],
                                                                rep["kernel_build"]["patches_up_to"]))
                       if rep["kernel_build"].get("known") else "**%s**" % rep["kernel_build"]["note"]),
        "",
        "Linha de comando do kernel:",
        "",
        "    %s" % rep["cmdline"],
        "",
        "## Gravar",
        "",
        "Opção A, root no Android ou shell do TWRP (o backup stock feito na sonda",
        "é mantido; só a imagem do shim é trocada). Se a BOOT ainda tem a sonda,",
        "o primeiro comando a troca pelo stock; com o stock na BOOT, só avisa:",
        "",
        "    sh /cache/s21xnu/s21xnu-switch.sh to-android --no-reboot",
        "    sh s21xnu-switch.sh install boot.img",
        "    sh s21xnu-switch.sh to-xnu",
        "",
        "Opção B, Odin: AP = `AP_s21xnu_xnu.tar.md5`.",
        "",
        "Volta: Volume+ e Power para o TWRP e `sh /cache/s21xnu/s21xnu-switch.sh",
        "to-android`, ou pelo Odin com AP = `AP_stock_boot.tar.md5` do kit da sonda.",
        "",
        "## O que deve aparecer",
        "",
        "1. Tela do loader com as linhas ENTRY/IMAGE/INITRD/FB, agora com o",
        "   payload SWEETXNU achado em vez do motivo de recusa.",
        "2. Log verboso do XNU em tela cheia (1440x3118 com borda de 41 linhas).",
    ]
    if root and rep.get("ios_root"):
        r = rep["ios_root"]
        lines += [
            "3. Raiz no fim da userdata: bloco %d, %d blocos (sha256 `%s`)," % (r["start"], r["blocks"], r["sha256"]),
            "   mapa UFS de um trecho só, com sobreposição em RAM: nada é gravado no",
            "   UFS; tudo some no reboot. Linhas esperadas: `SWEET UFS: ufsmap 1",
            "   extents, %d blocks` e `\"userdata\" on LUN 0: first block 0x…`." % r["blocks"],
            "   Antes do boot, no Android: `ios_root_write.py --conferir`.",
        ]
    elif root:
        lines += [
            "3. Raiz pelo mapa UFS (%d extents) com sobreposição em RAM: nada é" % rep["ufs_extents"],
            "   gravado no UFS; tudo some no reboot.",
        ]
    if root and not rep.get("d22ap_adt_sha256"):
        lines += ["   **Sem /product do D22AP:** o SpringBoard morre no asset BoundingPathBitmap."]
    elif root:
        lines += ["   /product do D22AP: DeviceTree `%s`." % rep["d22ap_adt_sha256"]]
    else:
        lines += ["3. Sem --filefrag: o kernel para procurando a raiz. Esse já é o marco."]
    if rep["sweetwifi"]:
        lines += [
            "4. Linhas `wifi:` com sweetwifi=%d: `endpoint 14e4:4441`, `W2 PASS` (tamanhos" % rep["sweetwifi"],
            "   dos BARs), `W2b PASS … chip 4389` (nível 3) e, no nível 4, `W4 PASS: the",
            "   firmware is up` ou o `W4 FAIL` com o motivo.",
        ]
    lines += [
        "",
        "Fotografar cada tela que parar. Nunca usar `ufsrw` (grava no UFS).",
        "",
    ]
    return "\n".join(lines)


def prepare(stock_boot, stock_vendor, shim, payload, kernel, lab_key_pem, out, extra):
    kit.need(not out.exists(), "diretório de saída precisa ser novo: %s" % out)
    img, rep = mk.build(stock_boot, stock_vendor, shim, payload)
    body_sha = rep["sha256"]
    img = kit.avb_lab.transplant(stock_boot, img, *kit.avb_lab.openssl_lab_key(lab_key_pem))
    kit.need(len(img) == len(stock_boot), "tamanho da partição mudou")
    q = kit.describe(img)
    kit.need(kit.layout(img)["avb"]["all_hashes_match"] and kit.signature_valid(q), "AVB de laboratório inválido")
    rep.update(avb="lab", body_sha256=body_sha, sha256=kit.sha(img), boot_img_size=len(img))
    report = {"schema": "s21xnu-xnu-boot-kit/1", "bootimg": rep, "kernel_sha256": kit.sha(kernel),
              "kernel_bytes": len(kernel), "payload_sha256": kit.sha(payload), "shim_sha256": kit.sha(shim)}
    report.update(extra)
    tar, tar_md5 = kit.odin_tar(img, "AP_s21xnu_xnu.tar")
    out.mkdir(parents=True)
    files = {"boot.img": img, "AP_s21xnu_xnu.tar": tar, "AP_s21xnu_xnu.tar.md5": tar_md5,
             "s21xnu-switch.sh": kit.SWITCH.read_bytes(), "ROTEIRO-XNU.md": roteiro(report).encode()}
    for name, data in files.items():
        (out / name).write_bytes(data)
    (out / "s21xnu-switch.sh").chmod(0o755)
    report["files"] = {k: kit.sha(v) for k, v in files.items()}
    (out / "relatorio.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    names = sorted(files) + ["relatorio.json"]
    (out / "SHA256SUMS").write_text("".join("%s  %s\n" % (kit.sha((out / n).read_bytes()), n) for n in names))
    return report


def build_inputs(s21xnu, kernel_path, filefrag, cpus, sweetwifi, tmp, ios_root=None, d22ap=None, gui=False,
                 ufshs=False, mali=False, extra_args="", mapw=None, ram_mb=RAM_MB_DEFAULT):
    """Shim, ADT e payload a partir do clone fixado + série do fork (usa o toolchain de verify_p3s_profile)."""
    vp.pinned_clone(s21xnu)
    tree = tmp / "s21xnu"
    shutil.copytree(pathlib.Path(s21xnu).resolve(), tree, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    kit.need(len(FORK_SERIES) == 7, "série do fork incompleta: %d arquivos" % len(FORK_SERIES))
    for p in FORK_SERIES:
        subprocess.run(["patch", "-p1", "--batch", "-s", "-i", str(p)], cwd=tree, check=True)
    # /product do DeviceTree real do D22AP (arquivo da Apple, fora do git): o
    # mkadt copia para a ADT; sem ele o MobileGestalt não acha a identidade e o
    # SpringBoard morre no asset BoundingPathBitmap-1125x2436 (p3s, 30/11)
    d22ap_sha = None
    if d22ap:
        data = pathlib.Path(d22ap).read_bytes()
        kit.need(len(data) > 1024 and b"product\0" in data, "%s não parece um DeviceTree com /product" % d22ap)
        dst = tree / "research" / "ipsw-x" / "d22ap.adt"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        d22ap_sha = hashlib.sha256(data).hexdigest()
    # 0004: trigger do DECON0 desmascarado antes do loader (a tela do XNU
    # depende disso) e reset do shim pelo PMU; observados no aparelho em 27/11
    subprocess.run(["patch", "-p1", "--batch", "-s", "-i", str(kit.PATCH4)], cwd=tree, check=True)
    subprocess.run(["patch", "-p1", "--batch", "-s", "-i", str(PATCH5)], cwd=tree, check=True)
    shim = vp.build_shim(tree, "p3s", vp.cross_env(str(tmp)))
    kernel = pathlib.Path(kernel_path).read_bytes()
    check_kernel(kernel)
    env = dict(os.environ)
    kit.need(not (filefrag and ios_root), "use --filefrag ou --ios-root, não os dois")
    with_root = bool(filefrag or ios_root)
    extra = {"root": with_root, "ufs_extents": 0, "kernel_build": identify_kernel(kernel),
             "d22ap_adt_sha256": d22ap_sha}
    if ios_root:
        ufsmap = tmp / "ufsmap.bin"
        ufsmap.write_bytes(ufsmap_from_ios_root(ios_root))
        extra["ufs_extents"] = 1
        extra["ios_root"] = {"start": ios_root["tail_start_block"], "blocks": ios_root["blocks"],
                             "sha256": ios_root["sha256"]}
        env["UFSMAP"] = str(ufsmap)
    if filefrag:
        ufsmap = tmp / "ufsmap.bin"
        subprocess.run([sys.executable, "tools/mkufsmap.py", str(pathlib.Path(filefrag).resolve()), str(ufsmap)],
                       cwd=tree, check=True, stdout=subprocess.DEVNULL)
        n = ufsmap.stat().st_size // 12
        kit.need(0 < n <= UFS_MAP_MAX, "mapa UFS com %d extents (o kernel aceita até %d)" % (n, UFS_MAP_MAX))
        extra["ufs_extents"] = n
        env["UFSMAP"] = str(ufsmap)
    args = cmdline(cpus, sweetwifi, with_root, gui, ufshs)
    if mapw:
        # 0152 do fork: sem ufsov, com a janela do trecho; só com --ios-root
        kit.need(bool(ios_root), "--escrita precisa de --ios-root")
        kit.need(" ufsov=1 ufsovmb=1024" in args, "linha de comando sem a sobreposição para trocar")
        args = args.replace(" ufsov=1 ufsovmb=1024", " " + mapw_args(ios_root, mapw))
        extra["mapw"] = mapw
    adt, payload = tmp / "adt.bin", tmp / "payload.bin"
    adt_cmd = [sys.executable, "tools/mkadt.py", str(adt), "--board=p3s", "--highmem"]
    if mali:
        # Mali-G78 do original (0111/0120/0121): mali=1 liga a GPU e o DVFS das
        # CPUs (clusters a 1794/2080/2288 MHz) com o governador de carga;
        # sweetgpucomp=1 copia as camadas para o painel pela GPU. O mkadt tira
        # 2 MiB do topo da RAM para a GPU e diz o endereço (gpu_scratch=)
        kit.need(with_root, "--mali só com a raiz do iOS")
        adt_cmd.append("--gpu-scratch")
    kit.need(1024 <= ram_mb and ram_mb % 2 == 0, "--ram-mb: pelo menos 1024 e par")
    kit.need(RAM_BASE + ram_mb * 0x100000 <= RAM_END, "--ram-mb %d passa do fim da RAM contínua (0x%x): máximo %d" %
             (ram_mb, RAM_END, (RAM_END - RAM_BASE) // 0x100000))
    if ram_mb != RAM_MB_DEFAULT:
        adt_cmd.append("--mem-size=0x%x" % (ram_mb * 0x100000))
    r = subprocess.run(adt_cmd, cwd=tree, env=env, check=True, capture_output=True, text=True)
    if mali:
        found = [w for w in r.stderr.split() if w.startswith("gpu_scratch=0x")]
        kit.need(len(found) == 1, "mkadt não informou o gpu_scratch")
        args += " mali=1 %s sweetgpucomp=1" % found[0]
    if extra_args:
        # ajustes de teste (governador, Hz); substituem o mesmo argumento já presente
        bad = [w for w in extra_args.split() if w.split("=")[0] in ("ufsrw", "ufsroot", "rd", "ufsov", "sweetlog")]
        kit.need(not bad, "argumentos proibidos em --extra-args: %s" % bad)
        keys = {w.split("=")[0] for w in extra_args.split()}
        args = " ".join(w for w in args.split() if w.split("=")[0] not in keys) + " " + " ".join(extra_args.split())
    subprocess.run([sys.executable, "tools/mkpayload.py", str(pathlib.Path(kernel_path).resolve()), str(adt),
                    str(payload), "--cmdline", args], cwd=tree, check=True, stdout=subprocess.DEVNULL)
    extra.update(cmdline=args, sweetwifi=sweetwifi, cpus=cpus, ram_mb=ram_mb, adt_sha256=kit.sha(adt.read_bytes()))
    return shim, payload.read_bytes(), kernel, extra


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stock-dir", required=True)
    ap.add_argument("--s21xnu", required=True)
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--filefrag")
    ap.add_argument("--ios-root", help="ios-root.json do aparelho (/cache/s21xnu), raiz no fim da userdata")
    ap.add_argument("--ufshs", action="store_true", help="UFS em HS-G4 (ufshs=1)")
    ap.add_argument("--escrita", choices=("teste", "ligado"),
                    help="0152: teste de escrita num bloco fora da imagem, ou raiz gravando no disco")
    ap.add_argument("--extra-args", default="", help="argumentos de boot a mais (sem ufsrw/ufsov/rd/ufsroot/sweetlog)")
    ap.add_argument("--mali", action="store_true", help="GPU Mali, DVFS das CPUs e cópia pela GPU (mali=1 ...)")
    ap.add_argument("--gui", action="store_true", help="sem console sobre a interface (sweetfb_noconsole=1 ...)")
    ap.add_argument("--d22ap-adt", help="DeviceTree do D22AP (workflow DeviceTree D22AP); dá o /product da ADT")
    ap.add_argument("--sweetwifi", type=int, default=0)
    ap.add_argument("--cpus", type=int, default=1)
    ap.add_argument("--ram-mb", type=int, default=RAM_MB_DEFAULT,
                    help="RAM do XNU em MiB a partir de 0x8c0000000 (padrão 2048; máximo até 0xa0c000000)")
    ap.add_argument("--lab-key", help="PEM RSA4096 (o mesmo da sonda); sem ele, gera um em OUT/lab-key.pem")
    ap.add_argument("--vendor-boot", help="vendor_boot.img cru do aparelho, quando não é o stock "
                    "(variante fixada em docs/references/vendor-boot-variants-p3s.json)")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out).resolve()
    try:
        pins = json.loads(kit.PINS.read_text())
        stock_dir = pathlib.Path(a.stock_dir)
        boot = kit.load_stock(stock_dir, "boot.img", pins)
        vendor, variant = kit.load_vendor(stock_dir, pins, a.vendor_boot)
        with tempfile.TemporaryDirectory() as t:
            tmp = pathlib.Path(t)
            ios_root = json.loads(pathlib.Path(a.ios_root).read_text()) if a.ios_root else None
            shim, payload, kernel, extra = build_inputs(a.s21xnu, a.kernel, a.filefrag, a.cpus, a.sweetwifi, tmp,
                                                        ios_root, a.d22ap_adt, a.gui, a.ufshs, a.mali, a.extra_args,
                                                        a.escrita, a.ram_mb)
            extra["vendor_boot_variant"] = variant
            key = pathlib.Path(a.lab_key) if a.lab_key else tmp / "lab-key.pem"
            if not a.lab_key:
                subprocess.run(["openssl", "genrsa", "-out", str(key), "4096"], check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            report = prepare(boot, vendor, shim, payload, kernel, key, out, extra)
            if not a.lab_key:
                shutil.copy(key, out / "lab-key.pem")
    except (kit.KitError, mk.ContractError, ValueError) as e:
        print("RECUSADO:", e, file=sys.stderr)
        return 2
    print("kit em", out)
    print("boot.img", report["bootimg"]["sha256"])
    print("cmdline", report["cmdline"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
