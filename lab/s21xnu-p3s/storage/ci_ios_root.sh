#!/bin/bash
# Monta a raiz HFS+ do iOS 16.7.16 (20H392, iPhone X) para o fim da userdata do
# p3s, num runner Linux do GitHub (workflow .github/workflows/ios-root.yml).
#
#   ci_ios_root.sh S21XNU_CLONE WORKDIR OUTDIR [TAMANHO]
#
# S21XNU_CLONE: o s21xnu no commit fixado (tools/mkiosroot.sh e os ajustes de
# raiz do projeto original). WORKDIR: disco grande e vazio (no runner, /mnt).
# Precisa de sudo, apfs-fuse, mkfs.hfsplus/fsck.hfsplus, rsync, o módulo
# hfsplus e a variável IOS_ROOT_SENHA (12+ caracteres).
#
# 1. baixa o IPSW da Apple e confere o SHA-256 fixado (api.ipsw.me, 29/11);
# 2. extrai só os três DMGs que o BuildManifest aponta (ipsw_members.py);
# 3. tools/mkiosroot.sh; depois os ajustes que levaram o S21+ à tela inicial:
#    sweet-root-tweaks.py, s21-setup-skip.py, s21-root-fixes.py (fuso
#    America/Campo_Grande no lugar de Asia/Seoul); fsck;
# 4. grava em OUTDIR só a imagem comprimida e CIFRADA (gzip | openssl
#    aes-256-cbc, pbkdf2 200000), em pedaços de 1000 MiB (iosroot.partN, com
#    PARTES.sha256), mais um manifesto com os hashes. A imagem tem software
#    da Apple: o artefato nunca sai em claro.
set -euo pipefail

[[ $# -ge 3 ]] || { sed -n '2,20p' "$0"; exit 2; }
s21xnu=$(realpath "$1") work=$2 out=$3 size=${4:-16G}
here=$(cd "$(dirname "$0")" && pwd)

IPSW_URL="https://updates.cdn-apple.com/2025FallFCS/fullrestores/122-77006/1158E502-D76D-4226-AA06-ED5E30CD1111/iPhone10,3,iPhone10,6_16.7.16_20H392_Restore.ipsw"
IPSW_SIZE=6171035648
IPSW_SHA256=ece1194f7e233e9109c5790a8d23a4564a10a254e15ec5b09978a343265568fb
TZ_WANT=/var/db/timezone/zoneinfo/America/Campo_Grande

[[ ${#IOS_ROOT_SENHA} -ge 12 ]] || { echo "IOS_ROOT_SENHA ausente ou curta (12+ caracteres)" >&2; exit 1; }
[[ -x $s21xnu/tools/mkiosroot.sh ]] || [[ -f $s21xnu/tools/mkiosroot.sh ]] || { echo "sem tools/mkiosroot.sh em $s21xnu" >&2; exit 1; }
mkdir -p "$work" "$out"
[[ -z $(ls -A "$out") ]] || { echo "$out precisa estar vazio" >&2; exit 1; }
df -h "$work"

echo "== 1. IPSW"
ipsw=$work/ipsw.zip
curl -fL --retry 5 --retry-delay 10 -o "$ipsw" "$IPSW_URL"
[[ $(stat -c %s "$ipsw") == "$IPSW_SIZE" ]] || { echo "tamanho do IPSW não bate" >&2; exit 1; }
echo "$IPSW_SHA256  $ipsw" | sha256sum -c -

echo "== 2. DMGs"
dmg=$work/dmg
mkdir -p "$dmg"
python3 - "$ipsw" "$dmg" "$here/ipsw_members.py" <<'PY'
import json, subprocess, sys, zipfile
ipsw, dst, picker = sys.argv[1:]
with zipfile.ZipFile(ipsw) as z:
    z.extract("BuildManifest.plist", dst)
    names = json.loads(subprocess.run([sys.executable, picker, dst + "/BuildManifest.plist"],
                                      check=True, capture_output=True, text=True).stdout)
    for key, name in names.items():
        print(key, name, z.getinfo(name).file_size, flush=True)
        z.extract(name, dst)            # zipfile confere o CRC-32 ao ler
    json.dump(names, open(dst + "/members.json", "w"))
PY
rm -f "$ipsw"
os_dmg=$dmg/$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["os"])' "$dmg/members.json")
sys_dmg=$dmg/$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["systemos"])' "$dmg/members.json")
app_dmg=$dmg/$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["appos"])' "$dmg/members.json")
df -h "$work"

echo "== 3. raiz"
img=$work/iosroot.img
(cd "$s21xnu" && TMPDIR=$work bash tools/mkiosroot.sh "$os_dmg" "$sys_dmg" "$app_dmg" "$img" "$size")
rm -rf "$dmg"
mnt=$work/mnt
sudo mkdir -p "$mnt"
sudo mount -t hfsplus -o loop,rw,force "$img" "$mnt"
trap 'sudo umount "$mnt" 2>/dev/null || true' EXIT
sudo python3 "$s21xnu/tools/sweet-root-tweaks.py" "$mnt"
sudo python3 "$s21xnu/tools/s21-setup-skip.py" "$mnt"
sudo python3 "$s21xnu/tools/s21-root-fixes.py" "$mnt"
tz=$mnt/private/var/db/timezone/localtime
# /var é um link absoluto (/private/var) dentro da imagem: resolve os links
# a partir da raiz montada, não do runner
if sudo python3 - "$mnt" "$TZ_WANT" <<'PY'
import os, sys
root, path = sys.argv[1], sys.argv[2]
parts, cur, hops = path.strip("/").split("/"), root, 0
while parts:
    nxt = os.path.join(cur, parts.pop(0))
    if os.path.islink(nxt):
        hops += 1
        if hops > 40:
            sys.exit(1)
        t = os.readlink(nxt)
        parts = t.strip("/").split("/") + parts
        cur = root if t.startswith("/") else cur
        continue
    cur = nxt
sys.exit(0 if os.path.isfile(cur) else 1)
PY
then
	sudo ln -sfn "$TZ_WANT" "$tz"
	echo "fuso -> $TZ_WANT"
else
	echo "aviso: $TZ_WANT não existe na imagem; fuso mantido"
fi
sudo df -h "$mnt"
sudo umount "$mnt"
trap - EXIT
fsck.hfsplus -f -y "$img" | grep -v 'Illegal name' || true
fsck.hfsplus -f -n "$img"

echo "== 4. saída cifrada"
raw_sha=$(sha256sum "$img" | cut -d' ' -f1)
raw_bytes=$(stat -c %s "$img")
gzip -1 -c "$img" | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:IOS_ROOT_SENHA -out "$out/iosroot.img.gz.enc"
rm -f "$img"
enc_sha=$(sha256sum "$out/iosroot.img.gz.enc" | cut -d' ' -f1)
# pedaços de 1000 MiB, cada um num artefato: um download corrompido no
# celular se refaz só naquele pedaço (29/11: o zip inteiro de 6,2 GB chegou
# com o tamanho certo e o hash errado)
(cd "$out" && split -b 1000M -d -a 1 iosroot.img.gz.enc iosroot.part && rm iosroot.img.gz.enc &&
	sha256sum iosroot.part* > PARTES.sha256 && cat PARTES.sha256)
nparts=$(ls "$out"/iosroot.part* | wc -l)
cat > "$out/iosroot.json" <<EOF
{
  "ipsw": "iPhone10,3,iPhone10,6_16.7.16_20H392_Restore.ipsw",
  "ipsw_sha256": "$IPSW_SHA256",
  "s21xnu_commit": "$(git -C "$s21xnu" rev-parse HEAD)",
  "image_bytes": $raw_bytes,
  "image_sha256": "$raw_sha",
  "encrypted_file": "iosroot.img.gz.enc",
  "encrypted_sha256": "$enc_sha",
  "parts": $nparts,
  "cipher": "openssl enc -aes-256-cbc -pbkdf2 -iter 200000 (gzip -1 dentro)"
}
EOF
cat "$out/iosroot.json"
ls -l "$out"
