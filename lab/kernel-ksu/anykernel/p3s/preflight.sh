# preflight.sh - conferências e backup antes de gravar (busybox ash, AnyKernel3).
# Usa ui_print/abort do ak3-core.sh.

p3s_part() { # <nome> -> caminho do bloco
  for d in /dev/block/by-name /dev/block/bootdevice/by-name; do
    [ -e "$d/$1" ] && { echo "$d/$1"; return 0; }
  done
  return 1
}

# Destino do backup: /sdcard (a FBE da One UI 7 pode deixá-lo inacessível na
# recovery) e, como fallback, /cache (não é FBE nestes aparelhos). As listas
# são sobrescrevíveis para teste.
: "${P3S_SDCARD_BASES:=/data/media/0 /sdcard}"
: "${P3S_CACHE_BASES:=/cache}"

p3s_writable() { # <dir> -> 0 se dá para criar e escrever ksun-p3s-backup/
  mkdir -p "$1/ksun-p3s-backup" 2>/dev/null || return 1
  ( : > "$1/ksun-p3s-backup/.wtest" ) 2>/dev/null || return 1
  rm -f "$1/ksun-p3s-backup/.wtest"
  return 0
}

p3s_backup_base() { # -> imprime <dir>/ksun-p3s-backup gravável, ou retorna 1
  for d in $P3S_SDCARD_BASES; do
    [ -d "$d" ] || mount /data 2>/dev/null
    p3s_writable "$d" && { echo "$d/ksun-p3s-backup"; return 0; }
  done
  for d in $P3S_CACHE_BASES; do
    mount "$d" 2>/dev/null
    p3s_writable "$d" && { echo "$d/ksun-p3s-backup"; return 0; }
  done
  return 1
}

p3s_magisk_state() { # <img> <workdir> -> clean | magisk | noramdisk | unknown
  rm -rf "$2"; mkdir -p "$2"
  ( cd "$2" && magiskboot unpack "$1" ) >/dev/null 2>&1
  # No One UI 7 a boot.img normalmente não tem ramdisk (fica no vendor_boot):
  # sem ramdisk não há Magisk para achar aqui, não é anomalia.
  [ -f "$2/ramdisk.cpio" ] || { echo noramdisk; return 0; }
  ( cd "$2" && magiskboot cpio ramdisk.cpio test ) >/dev/null 2>&1
  case $? in 0) echo clean;; 1) echo magisk;; *) echo unknown;; esac
}

p3s_preflight() {
  local bl when bak base p dev bstate vstate vmounted

  bl=$(getprop ro.boot.bootloader 2>/dev/null)
  [ "$bl" ] || bl=$(sed -n 's/.*androidboot.bootloader=\([^ ]*\).*/\1/p' /proc/cmdline)
  ui_print "Bootloader: ${bl:-desconhecido}"
  case $bl in
    G998B*) ;;
    *) abort "Este zip é só para o SM-G998B (S21 Ultra Exynos). Abortando...";;
  esac
  case $bl in
    *HZC2|*HZA6|*HYD5) ;;
    *) ui_print "Aviso: kernel feito para a linha One UI 7 (HYD5/HZA6/HZC2).";;
  esac

  # Backup obrigatório de boot e vendor_boot antes de qualquer escrita.
  base=$(p3s_backup_base) || abort "Sem destino gravável para backup (/sdcard sob FBE e /cache indisponível). Abortando..."
  when=$(date +%Y%m%d-%H%M%S)
  bak=$base/$when
  mkdir -p "$bak" || abort "Não consegui criar $bak. Abortando..."
  for p in boot vendor_boot; do
    dev=$(p3s_part $p) || abort "Partição $p não encontrada. Abortando..."
    dd if="$dev" of="$bak/$p.img" bs=1048576 2>/dev/null || abort "Backup de $p falhou. Abortando..."
  done
  (cd "$bak" && sha256sum boot.img vendor_boot.img > SHA256SUMS)
  case $base in
    /cache/*) ui_print "Backup em $bak";
              ui_print "Aviso: /sdcard indisponível; backup foi para /cache, que um factory reset apaga. Copie para fora depois.";;
    *) ui_print "Backup: $bak";;
  esac

  # Magisk e KernelSU não convivem: exigir boot e vendor_boot sem Magisk.
  rm -rf "$AKHOME/p3s-check"
  bstate=$(p3s_magisk_state "$bak/boot.img" "$AKHOME/p3s-check/boot")
  vstate=$(p3s_magisk_state "$bak/vendor_boot.img" "$AKHOME/p3s-check/vendor_boot")
  rm -rf "$AKHOME/p3s-check"
  ui_print "Magisk: boot=$bstate vendor_boot=$vstate"
  case $bstate in magisk) abort "Magisk no boot. Desinstale o Magisk (Restaurar imagens) e grave de novo. Abortando...";; esac
  case $vstate in magisk) abort "Magisk no vendor_boot. Desinstale o Magisk (Restaurar imagens) e grave de novo. Abortando...";; esac

  # Módulos na partição vendor não são trocados por este zip. Só montamos
  # /vendor se ainda não estiver montada, e desmontamos ao sair.
  vmounted=0
  if ! grep -q ' /vendor ' /proc/mounts 2>/dev/null; then
    mount -o ro /vendor 2>/dev/null && vmounted=1
  fi
  if [ -d /vendor/lib/modules ]; then
    n=$(ls /vendor/lib/modules/*.ko 2>/dev/null | wc -l)
    [ "$n" -gt 0 ] && ui_print "Aviso: $n módulo(s) em /vendor/lib/modules ficam stock e podem não carregar."
  fi
  [ "$vmounted" = 1 ] && umount /vendor 2>/dev/null
}
