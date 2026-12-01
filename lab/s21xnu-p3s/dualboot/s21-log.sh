#!/system/bin/sh
# s21-log.sh — guarda o log do XNU (pstore pmsg) em /cache/s21xnu.
#
# O XNU espelha o log no pmsg do ramoops; ele só sobrevive até o próximo boot
# que escreve no pmsg (Fox ou Android). Rode na PRIMEIRA parada da Fox depois
# do teste (Vol+ e Vol- por 3 s no iOS), no Terminal da Fox:
#
#   sh /cache/s21xnu/s21-log.sh          guarda xnu-log-N.txt e resume
#   sh /cache/s21xnu/s21-log.sh volta    guarda e volta para o Android
#
# No Android (root) também copia o log para Download (legível pelo app).
# Variáveis (testes): S21XNU_DIR, S21XNU_PMSG, S21XNU_DOWNLOAD, S21XNU_RECOVERY.
set -u

DIR=${S21XNU_DIR:-/cache/s21xnu}
SRC=${S21XNU_PMSG:-/sys/fs/pstore/pmsg-ramoops-0}
DL=${S21XNU_DOWNLOAD:-/data/media/0/Download}

say() { echo "s21-log: $*"; }
die() { echo "s21-log: ERRO: $*" >&2; exit 1; }

in_recovery() {
	[ -n "${S21XNU_RECOVERY:-}" ] && { [ "$S21XNU_RECOVERY" = 1 ]; return; }
	grep -q 'bootmode=2' /proc/cmdline 2>/dev/null
}

count() { grep -c -i "$1" "$2" 2>/dev/null || true; }

[ -d "$DIR" ] || die "$DIR não existe"
[ -r "$SRC" ] || die "$SRC não existe ou sem permissão (rode como root: su)"

n=1
while [ -e "$DIR/xnu-log-$n.txt" ]; do n=$((n + 1)); done
OUT=$DIR/xnu-log-$n.txt
# sem os bytes nulos do ramoops, para o grep tratar como texto
tr -d '\000' < "$SRC" > "$OUT" || die "não consegui gravar $OUT"
sync

bytes=$(wc -c < "$OUT" | tr -d ' ')
wifi=$(count 'wifi:' "$OUT")
sweet=$(count 'sweet' "$OUT")
say "guardado $OUT ($bytes bytes; linhas wifi: $wifi, sweet: $sweet)"
if [ "$wifi" = 0 ] && [ "$sweet" = 0 ]; then
	say "AVISO: não parece log do iOS (o pstore já foi sobrescrito por outro boot?)"
else
	grep -i 'W[0-9][a-z]* \(PASS\|FAIL\)\|Phase mismatch\|TRAP\|timed out\|escan\|networks\|panic' "$OUT" | tail -n 25
fi

if ! in_recovery && [ -d "$DL" ]; then
	cp "$OUT" "$DL/" && chmod 644 "$DL/xnu-log-$n.txt" && say "cópia em $DL/xnu-log-$n.txt"
fi

if [ "${1:-}" = volta ]; then
	[ -f "$DIR/s21-troca.sh" ] || die "$DIR/s21-troca.sh não encontrado"
	exec sh "$DIR/s21-troca.sh" android
fi
