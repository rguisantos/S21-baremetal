#!/bin/sh
# Marca "Keyboard input" do S21 Ultra no tracker iOSOnAnd (teclado na tela, 2026-12-03).
# Uso no Termux:  sh iosonand-keyboard-20261203.sh
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum.
set -eu
CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
CLI_SHA=${CLI_SHA:-3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4}
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
AREA=${AREA:-}
SRC=https://github.com/rguisantos/S21-baremetal/blob/b2dbc90e2a7589d3a0670d3950409c03f86132ed/docs/references/tracker-s21u-20261203-keyboard.md

sha=$(sha256sum "$CLI_JS" | cut -d' ' -f1)
[ "$sha" = "$CLI_SHA" ] || { echo "ERRO: o cli.mjs ($sha) mudou; revise antes" >&2; exit 1; }
cli() { node "$CLI_JS" "$@"; }

# Acha o nome (slug) da área do teclado na lista do próprio tracker.
slugs=$(cli areas | sed -n 's/.*"slug": *"\([^"]*\)".*/\1/p')
[ -n "$AREA" ] || AREA=$(printf '%s\n' "$slugs" | grep -i keyboard | head -1)
printf '%s\n' "$slugs" | grep -qx "$AREA" || { echo "ERRO: área do teclado não achada; slugs: $(echo $slugs). Rode com AREA=nome" >&2; exit 1; }
echo "área: $AREA"

if [ -z "${TRACKER_TOKEN:-}" ]; then
	printf 'chave: '; stty -echo 2>/dev/null; read -r TRACKER_TOKEN; stty echo 2>/dev/null; echo
fi
TRACKER_TOKEN=$(printf '%s' "$TRACKER_TOKEN" | tr -d '\r\n\t ')
printf '%s' "$TRACKER_TOKEN" | grep -Eq '^ion_[A-Za-z0-9_-]{16,}$' || { echo "ERRO: cole só a chave (ion_...)" >&2; exit 1; }
export TRACKER_TOKEN

echo "== antes"
antes=$(cli status-get --device "$SLUG" --area "$AREA")
printf '%s\n' "$antes"
# Não sobrescreve um estado posto à mão por um mantenedor.
if printf '%s' "$antes" | grep -Eqi 'maintainer|owner\)'; then
	echo "PARADO: esse estado foi posto por um mantenedor; me mostre a saída acima antes de mudar." >&2; exit 1
fi
echo "== status-set $AREA works"
cli status-set "$SLUG" "$AREA" works --version "iOS 16.7.16" --source "$SRC" \
  --detail "On-screen iOS keyboard (touchscreen) enters text (SM-G998B, s21xnu kits, 2026-12-02/03). The Wi-Fi password is typed in Settings > Wi-Fi on each boot (not kept) and the WPA2-PSK join succeeds (kit 32 log: W6 PASS joined); URLs typed in Safari load; date and time set by hand in Settings (user's report). Not tested: USB/Bluetooth keyboards, S Pen handwriting, dictation."
echo "== depois"
cli status-get --device "$SLUG" --area "$AREA"
