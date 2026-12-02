#!/bin/sh
# Atualiza o S21 Ultra no tracker iOSOnAnd depois do kit 44 (log 28): listras corrigidas (fork 0184).
# Uso no Termux:  sh iosonand-stripes-20261202.sh
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum. O cli.mjs só roda se o sha256 for o
# revisado (CLI_SHA abaixo, ou o seu CLI_SHA no ambiente); se mudou, pare e revise o arquivo antes.
set -eu
CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
CLI_SHA=${CLI_SHA:-3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4}
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
SRC=https://github.com/rguisantos/S21-baremetal/blob/d31b168d71728ce2fbfcc62c467f991ec7beb5c3/docs/references/tracker-s21u-20261202-stripes.md

sha=$(sha256sum "$CLI_JS" | cut -d' ' -f1)
[ "$sha" = "$CLI_SHA" ] || { echo "ERRO: o cli.mjs ($sha) não bate com o revisado ($CLI_SHA); revise antes" >&2; exit 1; }
if [ -z "${TRACKER_TOKEN:-}" ]; then
	printf 'chave: '; stty -echo 2>/dev/null; read -r TRACKER_TOKEN; stty echo 2>/dev/null; echo
fi
TRACKER_TOKEN=$(printf '%s' "$TRACKER_TOKEN" | tr -d '\r\n\t ')
printf '%s' "$TRACKER_TOKEN" | grep -Eq '^ion_[A-Za-z0-9_-]{16,}$' || { echo "ERRO: cole só a chave (ion_...)" >&2; exit 1; }
export TRACKER_TOKEN
cli() { node "$CLI_JS" "$@"; }

echo "== antes"
cli status-get --device "$SLUG" --area gpu
cli gpu-get "$SLUG"

echo "== gpu (continua works; listras corrigidas)"
cli status-set "$SLUG" gpu works --version "iOS 16.7.16" --source "$SRC" \
  --detail "backboardd draws the iOS UI with the Mali-G78 through Mesa/EAGL (SM-G998B, s21xnu fork, kits 37-44, 2026-12-02): 9.1-10.0 ms GL time per frame unplugged (kit 44, log 28). The horizontal stripes in animations are fixed (fork 0184: the panel copy waits for the panel's TE transfer; log 28, user). Open: black band over the status-bar clock after quick app opens and closes, one freeze opening Safari."

echo "== problema 18 (listras): corrigido"
cli gpu-issue-set "$SLUG" 18 --state fixed --source "$SRC" \
  --cause "The panel runs in command mode and is sent on every TE while the Mali copy wrote the same buffer at other times; a transfer that overlapped a copy sent rows of two frames (the stripes stayed with a 4 ms copy, log 24)." \
  --fix "fork 0184 (boot-arg sweette=1): the panel copy masks the display controller's TE trigger and waits for the transfer in progress, so the panel only gets whole frames. Kit 44 (SM-G998B, 2026-12-02): the user reports the stripes gone; log 28: 2700 copies, no timeout."

echo "== problema 17 (faixa preta): título e causa"
cli gpu-issue-set "$SLUG" 17 --source "$SRC" --title "black band over the status-bar clock after quick app opens and closes" \
  --cause "Not proven. Seen in Photos and in other apps after opening and closing them quickly (kit 44, user, 2026-12-02). Fork 0186 logs when the status-bar clock area of the panel turns black, with the time, to match it with the GPU client's lines."

echo "== depois"
cli status-get --device "$SLUG" --area gpu
cli gpu-get "$SLUG"

echo "== atualização de progresso na página do aparelho"
cli update "$SLUG" --text "Galaxy S21 Ultra (SM-G998B), iOS 16.7.16: the fast horizontal stripes in animations are fixed. The panel runs in command mode and was sent while the Mali-G78 copied the frame into it; the copy now waits for the panel's TE transfer and holds the trigger until it is done (s21xnu fork 0184, kit 44, 2026-12-02). Evidence: $SRC"
