#!/bin/sh
# Marca no tracker iOSOnAnd o problema 17 do S21 Ultra (faixa preta / relógio que sumia) como consertado:
# não voltou desde a EAGL V42 (logs 40 e 44, 2026-12-03), com a ressalva de que a causa não foi provada.
# Uso no Termux:  sh iosonand-clock-20261203.sh
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum. O cli.mjs só roda se o sha256 for o
# revisado (CLI_SHA abaixo, ou o seu CLI_SHA no ambiente); se mudou, pare e revise o arquivo antes.
set -eu
CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
CLI_SHA=${CLI_SHA:-3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4}
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
ISSUE_ID=17
SRC=https://github.com/rguisantos/S21-baremetal/blob/7aba4aba05c79cc086c76695969ceb29aadf19a7/docs/references/tracker-s21u-20261203-clock.md

sha=$(sha256sum "$CLI_JS" | cut -d' ' -f1)
[ "$sha" = "$CLI_SHA" ] || { echo "ERRO: o cli.mjs ($sha) não bate com o revisado ($CLI_SHA); revise antes" >&2; exit 1; }
cli() { node "$CLI_JS" "$@"; }

echo "== problema $ISSUE_ID agora"
issues=$(cli gpu-issues "$SLUG")
printf '%s\n' "$issues" | grep -A4 "\"id\": $ISSUE_ID," || true
# Só mexe no 17 se ele ainda for o da faixa preta sobre o relógio.
printf '%s\n' "$issues" | grep -A4 "\"id\": $ISSUE_ID," | grep -qi 'black band over the status-bar clock' ||
	{ echo "PARADO: o problema $ISSUE_ID não é mais o da faixa preta; me mostre a saída acima." >&2; exit 1; }

if [ -z "${TRACKER_TOKEN:-}" ]; then
	printf 'chave: '; stty -echo 2>/dev/null; read -r TRACKER_TOKEN; stty echo 2>/dev/null; echo
fi
TRACKER_TOKEN=$(printf '%s' "$TRACKER_TOKEN" | tr -d '\r\n\t ')
printf '%s' "$TRACKER_TOKEN" | grep -Eq '^ion_[A-Za-z0-9_-]{16,}$' || { echo "ERRO: cole só a chave (ion_...)" >&2; exit 1; }
export TRACKER_TOKEN

echo "== problema $ISSUE_ID: consertado (com ressalva)"
cli gpu-issue-set "$SLUG" "$ISSUE_ID" --state fixed --version "iOS 16.7.16" --source "$SRC" \
  --title "black band over the status-bar clock / clock vanishing after quick app opens and closes" \
  --cause "Likely Mesa texture-name reuse: CoreAnimation deletes a screen-size, IOSurface-backed snapshot texture, Mesa hands the name out again at once, and CoreAnimation's next draw still uses that name (SM-G998B, kit 49, EAGL V41, log 39: caught twice). Not proven: the exact case did not come up again in logs 40-44." \
  --fix "EAGL V42 (s21xnu commit ad0c5c2, libs21eagl b8afff2a; kept in V46) keeps the names of deleted IOSurface-backed textures for 120 frames, so they are not handed out again while CoreAnimation may still draw with them. Not seen since: in logs 40 (V42) and 44 (V46), 2026-12-03, the user tried to make the clock vanish and the black band come back, and neither happened. Reopen if it comes back."

echo "== depois"
cli gpu-issues "$SLUG" | grep -A6 "\"id\": $ISSUE_ID," || true
