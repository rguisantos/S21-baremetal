#!/bin/bash
# Compila o kernel Samsung 5.4.242 do S21 Ultra (p3s) com KernelSU Next e
# monta o zip AnyKernel3. Usado pelo workflow kernel-ksu.yml; roda também
# localmente com as mesmas variáveis.
#
#   KSRC      árvore do kernel (fonte oficial Samsung, já com o delta opcional)
#   CLANG_DIR clang-r383902 (AOSP, o mesmo do README_Kernel.txt da Samsung)
#   GCC_DIR   aarch64-linux-android-4.9 (AOSP; binutils GNU)
#   GCC32_DIR arm-linux-androideabi-4.9 (AOSP; vDSO compat32)
#   AK3_DIR   checkout do osm0sis/AnyKernel3
#   DIST      diretório de saída
#   KSU_DIR   checkout git do KernelSU-Next (padrão: $KSRC/KernelSU-Next)
#   P3S_DRIVERS_SRC  árvore Samsung com drivers/input/wacom e drivers/sensors/vl53l5
#             (drivers LEGO só do p3s, ausentes da fonte G996B)
#   STOP_AFTER_CONFIG=1  para depois de conferir o .config
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
: "${KSRC:?}" "${CLANG_DIR:?}" "${GCC_DIR:?}" "${GCC32_DIR:?}" "${AK3_DIR:?}" "${DIST:?}"
KSU_DIR=${KSU_DIR:-$KSRC/KernelSU-Next}
JOBS=${JOBS:-$(nproc)}
DEFCONFIG=exynos2100-p3sxxx_defconfig
DIST=$(mkdir -p "$DIST" && cd "$DIST" && pwd)

cd "$KSRC"

# 1) defconfig do p3s (a fonte HYD5 do G996B só traz o do t2s)
if [ -f arch/arm64/configs/$DEFCONFIG ]; then
  echo "defconfig p3s presente na árvore"
else
  python3 "$HERE/mk_p3s_defconfig.py" arch/arm64/configs/exynos2100-t2sxxx_defconfig \
    "$HERE/p3s_defconfig_delta.txt" arch/arm64/configs/$DEFCONFIG
fi
cp "$HERE/ksu.config" arch/arm64/configs/ksu.config

# 1b) drivers do p3s que a Samsung só inclui na fonte do G998B (S Pen W9020 e
# sensor laser VL53L5), ligados como os demais drivers LEGO da árvore
for d in input/wacom sensors/vl53l5; do
  [ -d drivers/$d ] && continue
  [ -n "${P3S_DRIVERS_SRC:-}" ] && [ -d "$P3S_DRIVERS_SRC/drivers/$d" ] || { echo "falta drivers/$d (P3S_DRIVERS_SRC)"; exit 1; }
  cp -a "$P3S_DRIVERS_SRC/drivers/$d" drivers/$d
  sed -i "0,/^endmenu/s||source \"drivers/$d/Kconfig\" # p3s: lab/kernel-ksu\nendmenu|" drivers/Kconfig
  echo "obj-y += $d/ # p3s: lab/kernel-ksu" >> drivers/Makefile
  echo "driver p3s importado: drivers/$d"
done
# header uapi do VL53L5 que acompanha o driver LEGO
h=include/uapi/linux/sensor/range_sensor.h
if [ ! -f $h ]; then
  mkdir -p "$(dirname $h)" && cp "$P3S_DRIVERS_SRC/$h" $h && echo "header p3s importado: $h"
fi

# Includes relativos do TUI quebram o build com O= (scripts/patches, A0)
TUI_PATCH=$HERE/../../scripts/patches/p3s-tui-srctree.patch
if patch -p1 --dry-run -s -f < "$TUI_PATCH" >/dev/null 2>&1; then
  patch -p1 -s < "$TUI_PATCH"; echo "patch TUI aplicado"
else
  grep -q 'I$(srctree)/drivers/misc/tzdev' drivers/misc/tui/Makefile || { echo "patch TUI não aplica"; exit 1; }
fi

# 2) KernelSU Next no drivers/ (mesmo efeito do kernel/setup.sh do projeto)
[ -d "$KSU_DIR/kernel" ] || { echo "KernelSU-Next ausente em $KSU_DIR"; exit 1; }
ln -sfn "$(realpath --relative-to=drivers "$KSU_DIR/kernel")" drivers/kernelsu
grep -q 'kernelsu/' drivers/Makefile || printf '\nobj-$(CONFIG_KSU) += kernelsu/\n' >> drivers/Makefile
grep -q 'drivers/kernelsu/Kconfig' drivers/Kconfig || \
  sed -i '0,/^endmenu/s//source "drivers\/kernelsu\/Kconfig"\n\nendmenu/' drivers/Kconfig

# 2b) hooks manuais do KernelSU nos fontes (modo CONFIG_KSU_MANUAL_HOOK).
# Idempotente: pula se já aplicado (a sentinela em kernel/reboot.c é o marcador
# que o próprio Kbuild do KernelSU exige).
HOOKS_PATCH=$HERE/../../scripts/patches/p3s-vfs-hooks.patch
if grep -q 'ksu_handle_sys_reboot' kernel/reboot.c; then
  echo "hooks manuais já presentes"
elif patch -p1 --dry-run -s -f < "$HOOKS_PATCH" >/dev/null 2>&1; then
  patch -p1 -s < "$HOOKS_PATCH"; echo "patch de hooks manuais aplicado"
else
  echo "patch de hooks manuais não aplica limpo"; exit 1
fi
for f in fs/exec.c fs/open.c fs/stat.c fs/read_write.c drivers/input/input.c kernel/reboot.c; do
  grep -q 'ksu_handle_' "$f" || { echo "hook ausente em $f"; exit 1; }
done

# 3) compilação (variáveis do README_Kernel.txt da Samsung)
export ARCH=arm64 PLATFORM_VERSION=11 ANDROID_MAJOR_VERSION=r SEC_BUILD_CONF_VENDOR_BUILD_OS=15
export LOCALVERSION=   # definida e vazia: sem "+" de árvore modificada
export PATH="$CLANG_DIR/bin:$GCC_DIR/bin:$GCC32_DIR/bin:$PATH"
# Mesmos argumentos do build p3s que já concluiu no A0 (check_capture_a0_build_profile.py)
MK=(make O=out ARCH=arm64 LLVM=1 HOSTCC=gcc HOSTCXX=g++
    CROSS_COMPILE=aarch64-linux-android- CROSS_COMPILE_COMPAT=arm-linux-androideabi-
    CLANG_TRIPLE=aarch64-linux-gnu-)

"${MK[@]}" $DEFCONFIG ksu.config
python3 "$HERE/check_config.py" out/.config "$HERE/p3s_defconfig_delta.txt" "$HERE/ksu.config" \
  arch/arm64/configs/$DEFCONFIG
[ "${STOP_AFTER_CONFIG:-0}" = 1 ] && { echo "STOP_AFTER_CONFIG: só configuração"; exit 0; }
"${MK[@]}" -j"$JOBS"
rm -rf out/mods
"${MK[@]}" INSTALL_MOD_PATH="$PWD/out/mods" INSTALL_MOD_STRIP=1 modules_install

KREL=$(cat out/include/config/kernel.release)
MODROOT=out/mods/lib/modules/$KREL
echo "kernel.release: $KREL"
grep -q 'CONFIG_KSU=y' out/.config
grep -q ' ksu_' out/System.map || { echo "símbolos do KernelSU ausentes no vmlinux"; exit 1; }

# 4) zip AnyKernel3
AK=$DIST/ak3
rm -rf "$AK"
mkdir -p "$AK"
cp -a "$AK3_DIR/META-INF" "$AK3_DIR/tools" "$AK3_DIR/LICENSE" "$AK"
cp "$HERE/anykernel/anykernel.sh" "$AK/anykernel.sh"
mkdir -p "$AK/p3s/modules"
cp "$HERE"/anykernel/p3s/*.sh "$AK/p3s/"
cp out/arch/arm64/boot/Image "$AK/p3s/Image"
echo "$KREL" > "$AK/p3s/kernel.release"

dups=$(find "$MODROOT" -name '*.ko' -printf '%f\n' | sort | uniq -d)
[ -z "$dups" ] || { echo "nomes de módulo repetidos: $dups"; exit 1; }
find "$MODROOT" -name '*.ko' -exec cp {} "$AK/p3s/modules/" \;
depmod -b out/mods "$KREL"
sed -E 's#[^ :]*/##g' "$MODROOT/modules.dep" > "$AK/p3s/modules/modules.dep.names"
cp "$MODROOT/modules.alias" "$MODROOT/modules.softdep" "$AK/p3s/modules/"
python3 "$HERE/check_modules.py" "$AK/p3s/modules" "$HERE/../../docs/references/capture-a0-modules-hzc2.json"

KSU_VER=$(git -C "$KSU_DIR" describe --tags --always)
NAME=ksun-p3s-${KREL}-${KSU_VER}
(cd "$AK" && zip -qr9 "$DIST/$NAME.zip" .)
cp out/.config "$DIST/$NAME.config"
cp out/System.map "$DIST/$NAME.System.map"
(cd "$DIST" && sha256sum "$NAME.zip" "$NAME.config" "$NAME.System.map" > SHA256SUMS && cat SHA256SUMS)
echo "módulos: $(ls "$AK/p3s/modules"/*.ko | wc -l)"
du -sh "$AK/p3s/Image" "$AK/p3s/modules"
unzip -l "$DIST/$NAME.zip" | grep -v '\.ko$' 
