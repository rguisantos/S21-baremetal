#!/bin/sh
# Registra no tracker iOSOnAnd (S21 Ultra, 2026-12-04, logs 47-52):
#  - SpringBoard caindo com o Texto em Negrito (CoreImage): consertado (0197 + libs21ci, log 48)
#  - backboardd caindo no editor da tela de bloqueio: consertado (shim V48, log 50)
#  - uma atualização de progresso: troca de página na tela (0201 + 0202, logs 51 e 52)
# Uso no Termux:  sh iosonand-display-20261204.sh
# Se já houver um problema de GPU sobre um desses crashes, o script para e mostra; rode de novo com
# ISSUE_BOLD=número e/ou ISSUE_EDITOR=número para marcar o existente como consertado em vez de criar outro.
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum. O cli.mjs só roda se o sha256 for o
# revisado (CLI_SHA abaixo, ou o seu CLI_SHA no ambiente); se mudou, pare e revise o arquivo antes.
set -eu
CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
CLI_SHA=${CLI_SHA:-3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4}
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
ISSUE_BOLD=${ISSUE_BOLD:-}
ISSUE_EDITOR=${ISSUE_EDITOR:-}
SRC=https://github.com/rguisantos/S21-baremetal/blob/f938534f946b72b7fad2c945f3ad7fcee66faf72/docs/references/tracker-s21u-20261204-display.md
VER="iOS 16.7.16"

sha=$(sha256sum "$CLI_JS" | cut -d' ' -f1)
[ "$sha" = "$CLI_SHA" ] || { echo "ERRO: o cli.mjs ($sha) não bate com o revisado ($CLI_SHA); revise antes" >&2; exit 1; }
cli() { node "$CLI_JS" "$@"; }

B_CAUSE="With no Metal device, iOS 16's CoreImage falls back to OpenGL ES and CI::GLContext::init() calls glDisable through a zeroed table (SM-G998B, kits 49/50, logs 45 and 47: SpringBoard pc 0x0 lr CoreImage+0x19c58c, twice at 55-56 s; the Home Screen never came with Bold Text on)."
B_FIX="Kernel 0197 + libs21ci (s21xnu commits 4357d85/6f2e4c8, mesa-ios CI run 47252956449, libs21ci 77a27c55): apps get a CIContext whose OpenGL ES fallback answers nil. Log 48 (kit 51, 2026-12-04): 'S21CI: SpringBoard: CoreImage's OpenGL ES fallback answers nil', Home Screen with Bold Text, no SpringBoard crash."
E_CAUSE="backboardd sig 11 in the Lock Screen editor (adding a widget, clock styles): a memcpy to NULL in Mesa's st_update_array_templ (kernel 0198 backtrace, log 49); u_upload_alloc got no buffer because the DRM shim refused a buffer object silently (512 slots while the kernel allows 1024)."
E_FIX="Shim V48 (s21xnu commit 452e386, mesa-ios CI run 47345678229, libs21drm 1bba1af4) with kernel 0196: 1024 slots and every refusal logged. Log 50 (kit 52, 2026-12-04): about 6 minutes of trying to make the editor crash, none; gpucomp ok=10500 fail=0, no refusals."
UPD="S21 Ultra (SM-G998B), 2026-12-04: page flips on the panel. Kernel 0201+0202 (s21xnu ff7fca9, CI run 47379559980) adds a second 1440x3200 buffer in low RAM and points the DPU's DMA channel at the finished one instead of masking the TE around each GPU copy. Logs 51/52 (kit 54): 4500 and 4200 flips, 0 late, TE 60.3 Hz, no tearing in the user's video. Also fixed: SpringBoard crash with Bold Text (CoreImage GL fallback) and backboardd crash in the Lock Screen editor (shim slots). Next: the DPU reading iOS's layer without the GPU copy. Evidence: $SRC"

echo "== problemas de GPU agora"
issues=$(cli gpu-issues "$SLUG")
printf '%s\n' "$issues"

if [ -z "$ISSUE_BOLD" ] && printf '%s' "$issues" | grep -Eqi 'bold|negrito|coreimage'; then
	echo "PARADO: já existe um problema sobre o Negrito/CoreImage acima. Rode de novo com ISSUE_BOLD=número." >&2
	exit 1
fi
if [ -z "$ISSUE_EDITOR" ] && printf '%s' "$issues" | grep -Eqi 'lock screen editor|editor|st_update_array'; then
	echo "PARADO: já existe um problema sobre o editor da tela de bloqueio acima. Rode de novo com ISSUE_EDITOR=número." >&2
	exit 1
fi

if [ -z "${TRACKER_TOKEN:-}" ]; then
	printf 'chave: '; stty -echo 2>/dev/null; read -r TRACKER_TOKEN; stty echo 2>/dev/null; echo
fi
TRACKER_TOKEN=$(printf '%s' "$TRACKER_TOKEN" | tr -d '\r\n\t ')
printf '%s' "$TRACKER_TOKEN" | grep -Eq '^ion_[A-Za-z0-9_-]{16,}$' || { echo "ERRO: cole só a chave (ion_...)" >&2; exit 1; }
export TRACKER_TOKEN

if [ -n "$ISSUE_BOLD" ]; then
	echo "== problema $ISSUE_BOLD: consertado"
	cli gpu-issue-set "$SLUG" "$ISSUE_BOLD" --state fixed --kind crash --cause "$B_CAUSE" --fix "$B_FIX" --source "$SRC" --version "$VER"
else
	echo "== Negrito/CoreImage: problema novo, já consertado"
	cli gpu-issue-add "$SLUG" "SpringBoard crashes at every start with Bold Text on (CoreImage OpenGL ES fallback)" --kind crash \
	  --state fixed --cause "$B_CAUSE" --fix "$B_FIX" --source "$SRC" --version "$VER"
fi

if [ -n "$ISSUE_EDITOR" ]; then
	echo "== problema $ISSUE_EDITOR: consertado"
	cli gpu-issue-set "$SLUG" "$ISSUE_EDITOR" --state fixed --kind crash --cause "$E_CAUSE" --fix "$E_FIX" --source "$SRC" --version "$VER"
else
	echo "== editor da tela de bloqueio: problema novo, já consertado"
	cli gpu-issue-add "$SLUG" "backboardd crashes in the Lock Screen editor (Mesa upload buffer NULL)" --kind crash \
	  --state fixed --cause "$E_CAUSE" --fix "$E_FIX" --source "$SRC" --version "$VER"
fi

echo "== atualização de progresso (só texto)"
cli update "$SLUG" --text "$UPD"

echo "== depois"
cli gpu-issues "$SLUG"
