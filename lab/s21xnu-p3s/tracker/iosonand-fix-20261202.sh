#!/bin/sh
# Corrige e atualiza o S21 Ultra no tracker iOSOnAnd depois do kit 43 (log 27).
# - problema 19 (travada do Safari) e 16: o "16,8 s" era 16,8 ms (contador em nanossegundos);
# - problema 18 (listras): o que o 0184 fez no log 27 (ainda sem a conferência visual);
# - detalhe da GPU: 0184 já rodou (kits 37-43);
# - melhor resultado do fork s21xnu e a linha de resumo do aparelho.
# Uso no Termux:  sh iosonand-fix-20261202.sh
# A chave é pedida sem aparecer na tela e não é gravada em lugar nenhum. O cli.mjs só roda se o sha256 for o
# revisado (CLI_SHA abaixo, ou o seu CLI_SHA no ambiente); se mudou, pare e revise o arquivo antes.
set -eu
CLI_JS=${CLI_JS:-$HOME/.local/share/iosonand/cli.mjs}
CLI_SHA=${CLI_SHA:-3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4}
export TRACKER_URL=https://hackios.appaiproxy.com
SLUG=s21-ultra-5g
SRC=https://github.com/rguisantos/S21-baremetal/blob/aabd16e1c78dc37ccbf4733cf9bc08b1d3d77996/docs/references/tracker-s21u-20261202-te.md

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

echo "== gpu (continua works; 0184 já rodou)"
cli status-set "$SLUG" gpu works --version "iOS 16.7.16" --source "$SRC" \
  --detail "backboardd draws the iOS UI with the Mali-G78 through Mesa/EAGL (SM-G998B, s21xnu fork, kits 37-43, 2026-12-02): 9.8 ms GL time per frame unplugged (kit 42, log 26), 13.6-14.2 ms while charging hot (kit 43, log 27). Kit 43 copies to the panel only between transfers (fork 0184; log 27: 3900 copies, no timeout); whether that ends the stripes is not checked yet. Open: horizontal stripes, black band over the status-bar clock in Photos, one freeze opening Safari."

echo "== problema 19: corrigir (16,8 s era 16,8 ms)"
cli gpu-issue-set "$SLUG" 19 --title "freeze when opening Safari (seen once)" --source "$SRC" \
  --cause "Unknown. Not SweetMali's lock: its longest wait was 16.8 ms in log 26 and 24 ms over all of log 27 (one panel copy). This issue first said 16.8 s: a nanosecond counter misread (corrected 2026-12-02)."

echo "== problema 16: causa corrigida"
cli gpu-issue-set "$SLUG" 16 --source "$SRC" \
  --cause "SweetMali's lock held ~200 ms each time a full-screen buffer was freed (empty page-table scan; log 23: 'destroy held sm_lock 197-226 ms'); buffer allocation and IOSurface wiring were also moved out of the lock (fork 0181). An earlier text cited 7.1 s and 16.8 s lock waits: those were 7.1 ms and 16.8 ms (nanosecond counter misread)."

echo "== problema 18 (listras): o que o 0184 fez"
cli gpu-issue-set "$SLUG" 18 --source "$SRC" \
  --cause "Not proven. The panel runs in command mode and is sent on every TE while the Mali copy writes the same buffer at other times; the stripes stayed with a 4 ms copy (log 24). Fork 0184 masks the TE trigger around the copy after the transfer in progress ends (log 27: 3900 copies, wait 1.3 ms avg, 6.6 ms max, no timeout); whether the stripes are gone is not checked yet."

echo "== depois"
cli status-get --device "$SLUG" --area gpu
cli gpu-get "$SLUG"

echo "== melhor resultado do fork s21xnu"
cli fork-sync --repo rguisantos/s21xnu --device "$SLUG" \
  --best-result "XNU patches for the S21 Ultra (p3s): panel, touch, buttons, battery, UFS writes, BCM4389 Wi-Fi (WPA2), 8 CPUs, 4 GB of RAM, and SweetMali, the Mali-G78 driver that Mesa Panfrost draws the iOS UI through"

echo "== linha de resumo do aparelho (se o tracker aceitar de um mantenedor)"
cli device-set "$SLUG" --best-result "Native XNU boot of iOS 16.7.16 to the home screen on 8 CPUs with 4 GB of RAM: touch, buttons, battery, storage writes and Wi-Fi (WPA2, Safari) work, and the UI is drawn by the Mali-G78 through Mesa" \
  || echo "aviso: o tracker não aceitou mudar a linha de resumo do aparelho (pode ser só para admin); o resto já foi gravado"
