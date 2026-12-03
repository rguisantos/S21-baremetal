#!/bin/sh
# Registra no tracker iOSOnAnd que os botões brancos da Central de Controle do S21 Ultra foram
# consertados (EAGL V46, vibrancy; logs 43 e 44, 2026-12-03).
# Uso no Termux:  sh iosonand-vibrancy-20261203.sh
# Se já houver um problema de GPU sobre esses botões, o script para e mostra; rode de novo com
# ISSUE_ID=número para marcá-lo como consertado em vez de criar outro.
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum. O cli.mjs só roda se o sha256 for o
# revisado (CLI_SHA abaixo, ou o seu CLI_SHA no ambiente); se mudou, pare e revise o arquivo antes.
set -eu
CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
CLI_SHA=${CLI_SHA:-3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4}
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
ISSUE_ID=${ISSUE_ID:-}
SRC=https://github.com/rguisantos/S21-baremetal/blob/64e1ad4e63bcfb2b4b146c085fa4fe42c7d3677b/docs/references/tracker-s21u-20261203-vibrancy.md

sha=$(sha256sum "$CLI_JS" | cut -d' ' -f1)
[ "$sha" = "$CLI_SHA" ] || { echo "ERRO: o cli.mjs ($sha) não bate com o revisado ($CLI_SHA); revise antes" >&2; exit 1; }
cli() { node "$CLI_JS" "$@"; }

CAUSE="CoreAnimation draws the toggle's disc with no program, as its function 45 (vcm, vibrant colour matrix), and passes the function's numbers to CA::OGL::GLESContext::function_uniform(). The EAGL bridge was never told which function a draw was (the Galaxy S7 port's ca_hooks.c, which watches that call, had not been brought over), so it drew the mask as a plain texture: white (SM-G998B, kit 49, EAGL V45, log 43: function 90 'not known', the toggle's pixel went from 23,77,105 to 255,255,255)."
FIX="EAGL V46 (s21xnu commit cffc01d, CI run 47185453033, libs21eagl 06157cb1) imports ca_hooks.c (MIT). Log 44 (2026-12-03): both CoreAnimation hooks watched; the toggle draw is function 45 with its 20-number colour matrix and leaves 31,112,154 (a tinted disc) instead of white; group vibrancy runs too. The user reports the Control Center looks right."

echo "== problemas de GPU agora"
issues=$(cli gpu-issues "$SLUG")
printf '%s\n' "$issues"

if [ -z "$ISSUE_ID" ] && printf '%s' "$issues" | grep -Eqi 'control center|toggle|central de controle'; then
	echo "PARADO: já existe um problema sobre a Central de Controle acima. Rode de novo com ISSUE_ID=número para marcá-lo consertado." >&2
	exit 1
fi

if [ -z "${TRACKER_TOKEN:-}" ]; then
	printf 'chave: '; stty -echo 2>/dev/null; read -r TRACKER_TOKEN; stty echo 2>/dev/null; echo
fi
TRACKER_TOKEN=$(printf '%s' "$TRACKER_TOKEN" | tr -d '\r\n\t ')
printf '%s' "$TRACKER_TOKEN" | grep -Eq '^ion_[A-Za-z0-9_-]{16,}$' || { echo "ERRO: cole só a chave (ion_...)" >&2; exit 1; }
export TRACKER_TOKEN

if [ -n "$ISSUE_ID" ]; then
	echo "== problema $ISSUE_ID: consertado"
	cli gpu-issue-set "$SLUG" "$ISSUE_ID" --state fixed --kind white-widgets --cause "$CAUSE" --fix "$FIX" \
	  --source "$SRC" --version "iOS 16.7.16"
else
	echo "== problema novo, já consertado"
	cli gpu-issue-add "$SLUG" "white Control Center toggles (vibrancy drawn as a plain white mask)" --kind white-widgets \
	  --state fixed --cause "$CAUSE" --fix "$FIX" --source "$SRC" --version "iOS 16.7.16"
fi

echo "== depois"
cli gpu-issues "$SLUG"
