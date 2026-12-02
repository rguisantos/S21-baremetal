#!/bin/sh
# Atualiza o S21 Ultra no tracker iOSOnAnd com os kits 40-42 (8 núcleos, 4 GB, travadas da GPU, temperatura).
# Uso no Termux:  sh iosonand-perf-20261202.sh
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum. O cli.mjs só roda se o sha256 for o
# revisado (CLI_SHA abaixo, ou o seu CLI_SHA no ambiente); se mudou, pare e revise o arquivo antes.
set -eu
CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
CLI_SHA=${CLI_SHA:-3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4}
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
SRC=https://github.com/rguisantos/S21-baremetal/blob/366da80c6a72bc2707db8333271dbccf87f06518/docs/references/tracker-s21u-20261202-perf.md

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
cli status-get --device "$SLUG" --area thermal
cli gpu-get "$SLUG"

echo "== gpu (continua works; detalhe atualizado)"
cli status-set "$SLUG" gpu works --version "iOS 16.7.16" --source "$SRC" \
  --detail "backboardd draws the iOS UI with the Mali-G78 through Mesa/EAGL (SM-G998B, s21xnu fork, kits 37-42, 2026-12-02). Kit 42 (8 CPUs, 4 GB): 9.8 ms GL time per frame (log 26); the ~200 ms stalls at buffer frees are gone (logs 24-26). Open: horizontal stripes in animations (fork 0184 not yet booted), black band over the status-bar clock in Photos, one rare freeze opening Safari."

echo "== thermal in-progress"
cli status-set "$SLUG" thermal in-progress --version "iOS 16.7.16" --source "$SRC" \
  --detail "SoC sensors cap the clocks and the charge current (SM-G998B, 2026-12-02, log 25: 'dvfs tmu: HOT: clocks held low at big 85', released at 78 C; 'SoC 70 C: charge cap 500 mA'). The battery temperature register is not updated under iOS, so it no longer caps the clocks (fork 0182, log 24). Charging under load reached 92-93 C on the big cores before the cap."

echo "== registro da GPU"
cli gpu-set "$SLUG" --method gles \
  --stack "CoreAnimation (backboardd) -> libs21eagl (EAGL) -> Mesa 26.2.4 Panfrost -> libs21drm -> SweetMali (XNU) -> Mali-G78" \
  --fps 76-102 --fps-note "hakios-gl average GL time per frame 9.8-13.1 ms (logs 25-26, kits 41-42, 8 CPUs, SM-G998B, 2026-12-02); render time per frame, not a measured display rate; the panel refreshes at 60 Hz" \
  --repos rguisantos/s21xnu --version "iOS 16.7.16" --source "$SRC" \
  --detail "OpenGL ES through Mesa Panfrost; the panel is refreshed at 60 Hz by a Mali copy job."

echo "== problema 16 (travadinhas ao abrir apps) corrigido"
cli gpu-issue-set "$SLUG" 16 --state fixed \
  --fix "fork 0181 (buffer allocation and IOSurface wiring outside the GPU lock) and 0183 (fast empty-table check on unmap): no long lock holds in logs 24-26 (kits 40-42, 2026-12-02); apps open fast"

echo "== problema novo: travada rara ao abrir um app"
cli gpu-issue-add "$SLUG" "rare multi-second freeze when opening an app (Safari)" --kind slow --state open --source "$SRC" \
  --cause "Not proven; log 26 shows one GPU submit waiting 16.8 s for the driver's lock around then, holder not logged; fork 0184 logs holds and waits with time and process (not yet booted)"

echo "== depois"
cli status-get --device "$SLUG" --area gpu
cli status-get --device "$SLUG" --area thermal
cli gpu-get "$SLUG"

echo "== melhor resultado"
cli fork-sync --repo rguisantos/S21-baremetal --device "$SLUG" \
  --best-result "iOS 16.7.16 boots natively to the home screen on 8 CPUs with 4 GB of RAM; the UI is drawn by the Mali-G78 through Mesa; touch, battery, storage writes and Wi-Fi (WPA2, Safari) work"

echo "== atualização de progresso na página do aparelho"
cli update "$SLUG" --text "Galaxy S21 Ultra (SM-G998B): iOS 16.7.16 now runs on 8 CPUs (Cortex-A78 + X1) with 4 GB of RAM and the UI drawn by the Mali-G78 through Mesa Panfrost, about 10 ms of GL time a frame; the short stalls when opening apps are fixed, one rare longer freeze is still open (kernel logs 24-26, 2026-12-02). Evidence: $SRC"
