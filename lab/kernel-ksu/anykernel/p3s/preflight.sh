# preflight.sh - conferências e backup antes de gravar (busybox ash, AnyKernel3).
# Usa ui_print/abort do ak3-core.sh.

p3s_part() { # <nome> -> caminho do bloco
  for d in /dev/block/by-name /dev/block/bootdevice/by-name; do
    [ -e "$d/$1" ] && { echo "$d/$1"; return 0; }
  done
  return 1
}

p3s_preflight() {
  local bl when bak tmp p dev rc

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
  [ -d /data/media/0 ] || mount /data 2>/dev/null
  [ -d /data/media/0 ] || abort "Sem /sdcard (monte/descriptografe /data na recovery). Abortando..."
  when=$(date +%Y%m%d-%H%M%S)
  bak=/data/media/0/ksun-p3s-backup/$when
  mkdir -p "$bak" || abort "Não consegui criar $bak. Abortando..."
  for p in boot vendor_boot; do
    dev=$(p3s_part $p) || abort "Partição $p não encontrada. Abortando..."
    dd if="$dev" of="$bak/$p.img" bs=1048576 2>/dev/null || abort "Backup de $p falhou. Abortando..."
  done
  (cd "$bak" && sha256sum boot.img vendor_boot.img > SHA256SUMS)
  ui_print "Backup: /sdcard/ksun-p3s-backup/$when"

  # Magisk e KernelSU não convivem: exigir o boot sem Magisk.
  tmp=$AKHOME/p3s-check
  mkdir -p "$tmp"
  (cd "$tmp" && magiskboot unpack "$bak/boot.img" >/dev/null 2>&1 \
     && magiskboot cpio ramdisk.cpio test >/dev/null 2>&1)
  rc=$?
  rm -rf "$tmp"
  case $rc in
    0) ;;
    1) abort "Magisk no boot. Desinstale o Magisk (Restaurar imagens) e grave de novo. Abortando...";;
    *) ui_print "Aviso: ramdisk do boot não é o stock (teste magiskboot=$rc).";;
  esac

  # Módulos na partição vendor não são trocados por este zip.
  mount -o ro /vendor 2>/dev/null
  if [ -d /vendor/lib/modules ]; then
    n=$(ls /vendor/lib/modules/*.ko 2>/dev/null | wc -l)
    [ "$n" -gt 0 ] && ui_print "Aviso: $n módulo(s) em /vendor/lib/modules ficam stock e podem não carregar."
  fi
}
