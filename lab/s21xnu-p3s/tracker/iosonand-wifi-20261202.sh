#!/bin/sh
# Atualiza o Wi-Fi do S21 Ultra no tracker iOSOnAnd (kit 32, 2026-12-02).
# Uso no Termux:  sh tracker-wifi-20261202.sh
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum.
set -eu
CLI_JS=$HOME/.local/share/iosonand/cli.mjs
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
SRC=https://github.com/rguisantos/S21-baremetal/blob/a1e01ed9fc6ddde819aa12d88afb30a72d8b7a6e/docs/references/tracker-s21u-20261202-wifi.md

sha=$(sha256sum "$CLI_JS" | cut -d' ' -f1)
[ "$sha" = "${CLI_SHA:-}" ] || { echo "ERRO: o cli.mjs ($sha) não bate com CLI_SHA; revise antes" >&2; exit 1; }
if [ -z "${TRACKER_TOKEN:-}" ]; then
	printf 'chave: '; stty -echo 2>/dev/null; read -r TRACKER_TOKEN; stty echo 2>/dev/null; echo
fi
TRACKER_TOKEN=$(printf '%s' "$TRACKER_TOKEN" | tr -d '\r\n\t ')
printf '%s' "$TRACKER_TOKEN" | grep -Eq '^ion_[A-Za-z0-9_-]{16,}$' || { echo "ERRO: cole só a chave (ion_...)" >&2; exit 1; }
export TRACKER_TOKEN
cli() { node "$CLI_JS" "$@"; }

echo "== antes"
cli status-get --device "$SLUG" --area wifi
echo "== status-set wifi works"
cli status-set "$SLUG" wifi works --version "iOS 16.7.16" --source "$SRC" \
  --detail "BCM4389 joins WPA2-PSK and browses (SM-G998B, s21xnu fork 0168, kernel e4a2cfea, 2026-12-02; log: W6 PASS joined -50 dBm 2462 MHz, about 35,000 frames / 42 MB received). Safari opened google.com and apple.com with the date set by hand. Gaps: clock starts in 1970 each boot (fork 0169 RTC read, not yet confirmed on the phone), the network password is not kept across boots, pages render blank, Settings > Wi-Fi list takes about 2 min."
echo "== depois"
cli status-get --device "$SLUG" --area wifi
echo "== melhor resultado"
cli fork-sync --repo rguisantos/S21-baremetal --device "$SLUG" \
  --best-result "iOS 16.7.16 boots natively to the home screen; touch, battery, storage writes and Wi-Fi (WPA2, Safari browsing) work"
