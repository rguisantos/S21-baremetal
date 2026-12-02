#!/bin/sh
# Atualiza GPU, OpenGL ES e Wi-Fi do S21 Ultra no tracker iOSOnAnd (kits 36-39, 2026-12-02).
# Uso no Termux:  sh iosonand-gpu-20261202.sh
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum. O cli.mjs só roda se o sha256 for o
# revisado (CLI_SHA abaixo, ou o seu CLI_SHA no ambiente); se mudou, pare e revise o arquivo antes.
set -eu
CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
CLI_SHA=${CLI_SHA:-3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4}
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
SRC=https://github.com/rguisantos/S21-baremetal/blob/e1a7871b010981c7d1b982c47e516ebdcd0f2111/docs/references/tracker-s21u-20261202-gpu.md

sha=$(sha256sum "$CLI_JS" | cut -d' ' -f1)
[ "$sha" = "$CLI_SHA" ] || { echo "ERRO: o cli.mjs ($sha) não bate com o revisado ($CLI_SHA); revise antes" >&2; exit 1; }
if [ -z "${TRACKER_TOKEN:-}" ]; then
	printf 'chave: '; stty -echo 2>/dev/null; read -r TRACKER_TOKEN; stty echo 2>/dev/null; echo
fi
TRACKER_TOKEN=$(printf '%s' "$TRACKER_TOKEN" | tr -d '\r\n\t ')
printf '%s' "$TRACKER_TOKEN" | grep -Eq '^ion_[A-Za-z0-9_-]{16,}$' || { echo "ERRO: cole só a chave (ion_...)" >&2; exit 1; }
export TRACKER_TOKEN
cli() { node "$CLI_JS" "$@"; }

echo "== áreas aceitas (o cli recusa um slug desconhecido antes de enviar)"
cli areas

echo "== antes"
cli status-get --device "$SLUG" --area gpu
cli status-get --device "$SLUG" --area gles
cli status-get --device "$SLUG" --area wifi
cli gpu-get "$SLUG"

echo "== gles works"
cli status-set "$SLUG" gles works --version "iOS 16.7.16" --source "$SRC" \
  --detail "Mesa 26.2.4 Panfrost on the Mali-G78 (SM-G998B, s21xnu fork 0175/0176, kit 36, 2026-12-02; log: backboardd's EAGL bridge 'ES3 context created via Mesa Panfrost', 'OpenGL ES 3.1 Mesa 26.2.4; Mali-G78 MC14', GPU jobs ret 0)."

echo "== gpu works"
cli status-set "$SLUG" gpu works --version "iOS 16.7.16" --source "$SRC" \
  --detail "backboardd draws the iOS UI with the Mali-G78 through Mesa/EAGL (SM-G998B, s21xnu fork 0178-0180, kits 37-38, 2026-12-02; log 22: 3400+ frames, no pool exhausted, 18.4-19.4 ms GL time per frame). Open: short stalls opening apps (fixes 0181 confirmed in part, 0183 not yet), a black band over the status-bar clock in Photos, horizontal stripes in animations."

echo "== registro da GPU"
cli gpu-set "$SLUG" --method gles \
  --stack "CoreAnimation (backboardd) -> libs21eagl (EAGL) -> Mesa 26.2.4 Panfrost -> libs21drm -> SweetMali (XNU) -> Mali-G78" \
  --fps 51-54 --fps-note "hakios-gl average GL time per frame 18.4-19.4 ms after 3000-3400 frames (log 22, kit 38, SM-G998B, 2026-12-02); render time per frame, not a measured display rate" \
  --repos rguisantos/s21xnu --version "iOS 16.7.16" --source "$SRC" \
  --detail "OpenGL ES through Mesa Panfrost; the panel is refreshed at 60 Hz by a Mali copy job."

echo "== problemas de GPU (abertos)"
cli gpu-issue-add "$SLUG" "short stalls when opening apps" --kind slow --state open --source "$SRC" \
  --cause "SweetMali's lock held by BO allocation/IOSurface wiring (fork 0181, confirmed in log 23) and by the empty page-table scan on BO free, ~200 ms each (fork 0183, built, not yet confirmed)"
cli gpu-issue-add "$SLUG" "black band over the status-bar clock in Photos" --kind black-ui --state open --source "$SRC" \
  --cause "Not proven; near it the log shows a full-screen texture refilled from an IOSurface (13381 KB)"
cli gpu-issue-add "$SLUG" "fast horizontal stripes during animations" --kind artifacts --state open --source "$SRC" \
  --cause "Not proven; seen with the clocks capped by a stale battery temperature (fork 0182, not yet confirmed), when the panel copy took ~16.8 ms, about one 60 Hz refresh"

echo "== wifi (continua works; detalhe atualizado)"
cli status-set "$SLUG" wifi works --version "iOS 16.7.16" --source "$SRC" \
  --detail "BCM4389 joins WPA2-PSK and browses (SM-G998B, s21xnu fork 0168, 2026-12-02). Settings > Wi-Fi lists networks about 23 s after boot (fork 0177/0174, kit 36; was ~5 min); the clock is read from the PMIC RTC at boot (fork 0169). Gap: the network password is not kept across boots."

echo "== depois"
cli status-get --device "$SLUG" --area gpu
cli status-get --device "$SLUG" --area gles
cli status-get --device "$SLUG" --area wifi
cli gpu-get "$SLUG"

echo "== melhor resultado"
cli fork-sync --repo rguisantos/S21-baremetal --device "$SLUG" \
  --best-result "iOS 16.7.16 boots natively to the home screen; the UI is drawn by the Mali-G78 through Mesa; touch, battery, storage writes and Wi-Fi (WPA2, Safari) work"
