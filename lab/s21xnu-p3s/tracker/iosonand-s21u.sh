#!/bin/sh
# iosonand-s21u.sh — registra o port do Galaxy S21 Ultra (p3s) no tracker iOSOnAnd.
#
# Roda na máquina do usuário (Termux ou PC, Node 18+). O cli.mjs fica FORA do repo,
# em ~/.local/share/iosonand/cli.mjs, e só roda se o sha256 bater com o revisado
# (CLI_SHA). O token nunca vai para arquivo: vem de TRACKER_TOKEN ou é digitado.
#
#   sh iosonand-s21u.sh conferir             check + whoami + catalog
#   sh iosonand-s21u.sh registrar            repo-add S21-baremetal com aparelho novo
#   sh iosonand-s21u.sh estados <slug>       repo-claim s21xnu + estados + preferências
set -u

CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
export TRACKER_URL=${TRACKER_URL:-https://hackios.appaiproxy.com}
REPO_KIT=rguisantos/S21-baremetal
REPO_KERNEL=rguisantos/s21xnu
SRC=https://github.com/rguisantos/S21-baremetal/blob/f7c7c2f404b768dbdfff131e635c797e831899e9/docs/references/tracker-s21u-20261201.md
OS_VERSION="iOS 16.7.16"

die() { echo "iosonand-s21u: ERRO: $*" >&2; exit 1; }

[ -f "$CLI_JS" ] || die "$CLI_JS não existe (baixe com curl, ver docs)"
sha=$(sha256sum "$CLI_JS" | cut -d' ' -f1)
echo "cli.mjs sha256 $sha"
[ -n "${CLI_SHA:-}" ] || die "defina CLI_SHA com o sha256 revisado do cli.mjs"
[ "$sha" = "$CLI_SHA" ] || die "o cli.mjs mudou ($sha != $CLI_SHA): revise de novo antes de rodar"
if [ -z "${TRACKER_TOKEN:-}" ]; then
	printf 'TRACKER_TOKEN (não aparece na tela): '
	stty -echo 2>/dev/null; read -r TRACKER_TOKEN; stty echo 2>/dev/null; echo
fi
# só a chave: sem CR/espaços; se vier outra coisa colada junto, para sem mostrar o valor
TRACKER_TOKEN=$(printf '%s' "$TRACKER_TOKEN" | tr -d '\r\n\t ')
case "$TRACKER_TOKEN" in
ion_*) ;;
*) die "a chave tem de começar com ion_ (cole só a chave, e rode um comando por vez)" ;;
esac
printf '%s' "$TRACKER_TOKEN" | grep -Eq '^ion_[A-Za-z0-9_-]{16,}$' ||
	die "a chave tem caracteres a mais (cole só a chave, e rode um comando por vez)"
export TRACKER_TOKEN
cli() { node "$CLI_JS" "$@"; }

# primeira área da lista que o tracker conhece (saída de "areas")
pick() {
	for a in "$@"; do
		printf '%s\n' "$AREAS" | grep -qw -- "$a" && { echo "$a"; return 0; }
	done
	return 1
}

setarea() {         # setarea <slug> <estado> <detalhe> <candidatos...>
	dev=$1; st=$2; det=$3; shift 3
	if a=$(pick "$@"); then
		echo "== $a: $st"
		cli status-set "$dev" "$a" "$st" --detail "$det" --source "$SRC" --os ios --version "$OS_VERSION" &&
			cli status-get --device "$dev" --area "$a"
	else
		echo "== sem área para: $* (pulado)"
	fi
}

case "${1:-}" in
conferir)
	cli check
	cli whoami
	cli catalog "Galaxy S21 Ultra"
	;;
registrar)
	cli repo-add "$REPO_KIT" --new-device "Galaxy S21 Ultra 5G" --model p3s --soc "Exynos 2100"   # nome do catálogo do tracker
	;;
estados)
	dev=${2:-}
	[ -n "$dev" ] || die "uso: sh iosonand-s21u.sh estados <slug do aparelho>"
	cli repo-claim "$REPO_KERNEL" --device "$dev" || cli repo-add "$REPO_KERNEL" --device "$dev"
	AREAS=$(cli areas) || die "areas falhou"
	M="Galaxy S21 Ultra SM-G998B (p3s), iOS 16.7.16 (20H392), native XNU boot (s21xnu fork)"
	setarea "$dev" works "$M: boots from BOOT to the lock screen and home screen (Photos, Settings), observed on the phone 2026-11-30; Android kept." \
		boot boot-home-screen
	setarea "$dev" works "$M: sec_ts touch (touch_ts=1) unlocks and navigates; Vol+ and Vol- held 3 s reboot to recovery; observed 2026-11-30." \
		touch touch-buttons
	setarea "$dev" works "$M: iOS shows the battery percentage and charging state (MAX77705, read-only service), observed 2026-11-30." \
		battery battery-reporting
	setarea "$dev" in-progress "$M: Mali-G78 copies the frame (gpu 1 cpu 0), image letterboxed 1125x2436 in the middle of the panel; full screen still scaled on the CPU. 2026-11-30." \
		gpu-compositing gpu
	setarea "$dev" in-progress "$M: BCM4389 firmware 20.80.87.4 loads, scans hear 2.4/5 GHz, Settings lists networks and a WPA2 join associates, but received frames are dropped (rxnobuf) so the handshake fails; 2026-12-01, kits 18-26." \
		wifi
	mkdir -p "$HOME/.config/iosonand"
	P="$HOME/.config/iosonand/agent-prefs.json"
	node -e '
		const fs = require("fs"), p = process.argv[1], d = process.argv[2], day = new Date().toISOString().slice(0, 10);
		let j = {}; try { j = JSON.parse(fs.readFileSync(p, "utf8")); } catch (e) {}
		for (const r of ["rguisantos/S21-baremetal", "rguisantos/s21xnu"])
			j[r + " " + d] = { updates: "auto", posts: "auto", asked: day };
		fs.writeFileSync(p, JSON.stringify(j, null, 2) + "\n");
		console.log("preferências em " + p);' "$P" "$dev"
	cli whoami
	;;
*)
	die "uso: sh iosonand-s21u.sh conferir | registrar | estados <slug>"
	;;
esac
