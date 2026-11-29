#!/system/bin/sh
# s21-troca.sh — menu simples para alternar o SM-G998B entre o Android e o
# boot de teste (sonda/XNU), com tudo guardado em /cache/s21xnu.
#
# A /cache é o lugar certo para a volta: a recovery (Fox) sempre a monta,
# enquanto o armazenamento interno fica criptografado lá. Este script usa o
# s21xnu-switch.sh (que guarda e confere a BOOT) e acrescenta uma cópia do
# vendor_boot atual para emergência.
#
# Uso (root no Android ou Terminal da Fox):
#   sh s21-troca.sh prepara TESTE.img   guarda BOOT atual, vendor_boot e o teste em /cache
#   sh /cache/s21xnu/s21-troca.sh       menu
#   sh /cache/s21xnu/s21-troca.sh estado | teste | android | emergencia
#
# Variáveis (testes): S21XNU_BOOT_DEV, S21XNU_VENDOR_DEV, S21XNU_DIR,
# S21XNU_REBOOT, S21XNU_RECOVERY (1 = agir como na recovery).
set -u

DIR=${S21XNU_DIR:-/cache/s21xnu}
SW=$DIR/s21xnu-switch.sh
VBK=$DIR/vendor_boot.img
VSUMS=$DIR/VENDOR_SHA256SUMS
HERE=$(cd "$(dirname "$0")" && pwd)

die() { echo "s21-troca: ERRO: $*" >&2; exit 1; }
say() { echo "s21-troca: $*"; }
sha() { sha256sum "$1" | cut -d' ' -f1; }

dev_of() {
	for n in "$@"; do
		[ -e "/dev/block/by-name/$n" ] && { readlink -f "/dev/block/by-name/$n"; return; }
	done
	die "partição $1 não encontrada em /dev/block/by-name"
}
vendor_dev() {
	if [ -n "${S21XNU_VENDOR_DEV:-}" ]; then echo "$S21XNU_VENDOR_DEV"; else dev_of vendor_boot VENDOR_BOOT; fi
}
size_of() {
	if [ -b "$1" ]; then blockdev --getsize64 "$1"; else wc -c < "$1" | tr -d ' '; fi
}
sha_dev() { dd if="$1" bs=4096 count=$(( $(size_of "$1") / 4096 )) 2>/dev/null | sha256sum | cut -d' ' -f1; }

in_recovery() {
	[ -n "${S21XNU_RECOVERY:-}" ] && { [ "$S21XNU_RECOVERY" = 1 ]; return; }
	grep -q 'bootmode=2' /proc/cmdline 2>/dev/null
}

# Na recovery reinicia pelo kernel (sysrq), sem as rotinas de reinício da
# Fox, que recompactam a BOOT (observado em 27/11). No Android, reboot normal.
reboot_now() {
	sync
	if [ -n "${S21XNU_REBOOT:-}" ]; then $S21XNU_REBOOT; return; fi
	if in_recovery; then
		say "reiniciando pelo kernel (sysrq)"
		echo b > /proc/sysrq-trigger
	else
		reboot
	fi
}

need_cache() {
	[ -n "${S21XNU_DIR:-}" ] && return 0
	grep -q ' /cache ' /proc/mounts 2>/dev/null || mount /cache 2>/dev/null
	grep -q ' /cache ' /proc/mounts 2>/dev/null || die "/cache não está montada (rode 'mount /cache')"
}

need_files() {
	[ -f "$SW" ] || die "nada preparado em $DIR; rode 'prepara TESTE.img' primeiro"
}

# Cópia do vendor_boot só na primeira vez: se já existir, confere e mantém
# (a de emergência é a do momento em que o teste foi preparado).
save_vendor() {
	v=$(vendor_dev)
	if [ -f "$VBK" ] && [ -f "$VSUMS" ]; then
		[ "$(sha "$VBK")" = "$(cut -d' ' -f1 "$VSUMS")" ] || die "vendor_boot.img guardado não confere"
		say "cópia do vendor_boot já existe; mantida ($(cut -c1-16 "$VSUMS")…)"
		return
	fi
	dd if="$v" of="$VBK.tmp" bs=4096 2>/dev/null || die "não consegui ler $v"
	h=$(sha "$VBK.tmp")
	[ "$h" = "$(sha_dev "$v")" ] || { rm -f "$VBK.tmp"; die "cópia do vendor_boot difere da partição"; }
	mv "$VBK.tmp" "$VBK"
	echo "$h  vendor_boot.img" > "$VSUMS"
	say "vendor_boot guardado ($(echo "$h" | cut -c1-16)…)"
}

prepara() {
	[ $# -eq 1 ] || die "uso: prepara TESTE.img"
	[ -f "$1" ] || die "$1 não existe"
	need_cache
	mkdir -p "$DIR"
	# espaço: BOOT atual + teste + vendor_boot (64 MiB cada) com folga
	free=$(df -k "$DIR" 2>/dev/null | awk 'NR==2 {print $4}')
	[ -z "$free" ] || [ "$free" -ge 204800 ] || [ -f "$SW" ] ||
		die "pouco espaço em $DIR (${free} KiB livres; precisa de ~200 MiB)"
	sh "$HERE/s21xnu-switch.sh" install "$1" || die "o install recusou; nada foi trocado"
	save_vendor
	if [ "$HERE/s21-troca.sh" != "$DIR/s21-troca.sh" ]; then
		cp "$HERE/s21-troca.sh" "$DIR/s21-troca.sh"
	fi
	chmod 755 "$DIR/s21-troca.sh" "$SW" 2>/dev/null
	say "pronto. Daqui em diante: sh $DIR/s21-troca.sh"
}

estado() {
	need_cache; need_files
	sh "$SW" status
	v=$(vendor_dev); hv=$(sha_dev "$v")
	if [ -f "$VSUMS" ] && [ "$hv" = "$(cut -d' ' -f1 "$VSUMS")" ]; then
		say "vendor_boot: igual à cópia guardada ($(echo "$hv" | cut -c1-16)…)"
	else
		say "vendor_boot: DIFERENTE da cópia guardada (atual $(echo "$hv" | cut -c1-16)…)"
	fi
	(cd "$DIR" && sha256sum -c SHA256SUMS VENDOR_SHA256SUMS 2>&1 | sed 's/^/s21-troca: arquivo /')
}

teste() {
	need_cache; need_files
	sh "$SW" to-xnu --no-reboot || die "não gravei o teste"
	say "BOOT com o teste. Reiniciando."
	reboot_now
}

android() {
	need_cache; need_files
	sh "$SW" to-android --no-reboot || die "não consegui regravar o boot do Android"
	say "BOOT do Android de volta. Reiniciando."
	reboot_now
}

# Último recurso: regrava o boot do Android e também o vendor_boot guardado
# (para o caso de algo ter mexido nele). Sempre conferido por hash.
emergencia() {
	need_cache; need_files
	[ -f "$VBK" ] && [ -f "$VSUMS" ] || die "sem cópia do vendor_boot em $DIR"
	[ "$(sha "$VBK")" = "$(cut -d' ' -f1 "$VSUMS")" ] || die "vendor_boot.img guardado não confere; não gravo"
	sh "$SW" to-android --no-reboot || die "não consegui regravar o boot do Android"
	v=$(vendor_dev)
	if [ "$(sha_dev "$v")" = "$(sha "$VBK")" ]; then
		say "vendor_boot já é o guardado"
	else
		[ "$(size_of "$v")" = "$(size_of "$VBK")" ] || die "tamanho do vendor_boot difere da cópia"
		dd if="$VBK" of="$v" bs=4096 2>/dev/null && sync
		[ "$(sha_dev "$v")" = "$(sha "$VBK")" ] || die "a releitura do vendor_boot não confere"
		say "vendor_boot regravado e conferido"
	fi
	say "Reiniciando no Android."
	reboot_now
}

menu() {
	echo
	echo "  s21-troca — $DIR"
	echo "  1) estado   (o que está gravado agora)"
	echo "  2) teste    (grava o boot de teste e reinicia)"
	echo "  3) android  (volta o boot do Android e reinicia)"
	echo "  4) emergencia (boot do Android + vendor_boot guardado)"
	echo "  0) sair"
	printf "  escolha: "
	read -r op
	case "$op" in
		1) estado ;; 2) teste ;; 3) android ;; 4) emergencia ;; *) exit 0 ;;
	esac
}

case "${1:-}" in
	prepara) shift; prepara "$@" ;;
	estado) estado ;;
	teste) teste ;;
	android) android ;;
	emergencia) emergencia ;;
	"") menu ;;
	*) die "comando desconhecido: $1 (prepara, estado, teste, android, emergencia)" ;;
esac
