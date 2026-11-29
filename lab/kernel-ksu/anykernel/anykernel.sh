### AnyKernel3 - Galaxy S21 Ultra (p3s, SM-G998B)
### Kernel Samsung 5.4.242 (fonte oficial G996BXXUEHYD5) + KernelSU Next
## Base: osm0sis/AnyKernel3. Script: rguisantos/s21-baremetal lab/kernel-ksu.

### AnyKernel setup
properties() { '
kernel.string=Samsung 5.4.242 HYD5 + KernelSU Next (p3s)
do.devicecheck=1
do.modules=0
do.systemless=0
do.cleanup=1
do.cleanuponabort=0
device.name1=p3s
device.name2=p3sxxx
device.name3=SM-G998B
device.name4=
device.name5=
supported.versions=
supported.patchlevels=
supported.vendorpatchlevels=
'; } # end properties

### 1) vendor_boot: módulos do kernel novo no ramdisk
# Gravado primeiro: se algo falhar aqui, nada foi escrito ainda.
BLOCK=vendor_boot;
IS_SLOT_DEVICE=0;
RAMDISK_COMPRESSION=auto;
# O flag do vbmeta é corrigido só uma vez, no boot (seção 2); aqui fica 0 para
# não reescrever o bloco vbmeta duas vezes. (Achado da revisão do PR #124.)
PATCH_VBMETA_FLAG=0;
NO_MAGISK_CHECK=1;

# import functions/variables and setup patching - see for reference (DO NOT REMOVE)
. tools/ak3-core.sh;
. $AKHOME/p3s/preflight.sh;
. $AKHOME/p3s/vbmods.sh;

ui_print "Kernel: $(cat $AKHOME/p3s/kernel.release)";
p3s_preflight;

dump_boot;
if [ -d "$RAMDISK/lib/modules" ]; then
  P3S_MODDIR=$RAMDISK/lib/modules;
elif [ -d "$VENDORRD/ramdisk/lib/modules" ]; then
  P3S_MODDIR=$VENDORRD/ramdisk/lib/modules;
else
  abort "lib/modules não encontrado no vendor_boot. Abortando...";
fi;
replace_vendor_boot_modules "$P3S_MODDIR" "$AKHOME/p3s/modules" >&2 \
  || abort "Módulos incompatíveis com este vendor_boot (nada foi gravado). Abortando...";
ui_print "vendor_boot: $VBM_COUNT módulos trocados";
write_boot;
## end vendor_boot install

### 2) boot: só o kernel (ramdisk stock preservado)
BLOCK=boot;
IS_SLOT_DEVICE=0;
RAMDISK_COMPRESSION=auto;
PATCH_VBMETA_FLAG=auto;
NO_MAGISK_CHECK=1;
reset_ak;

cp -f $AKHOME/p3s/Image $AKHOME/Image;
split_boot;
flash_boot;
## end boot install

ui_print "Pronto. Instale o app KernelSU Next depois do primeiro boot.";
ui_print "Para voltar: grave os .img do backup pela recovery.";
