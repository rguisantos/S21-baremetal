# Kernel stock Samsung + KernelSU Next (AnyKernel3) para o S21 Ultra

Zip AnyKernel3 para gravar pela recovery (OrangeFox) no SM-G998B com One UI 7
stock. O kernel é compilado no GitHub Actions
([`kernel-ksu.yml`](../.github/workflows/kernel-ksu.yml)); o código do kit
está em [`lab/kernel-ksu/`](../lab/kernel-ksu/).

## O que entra no zip

| Peça | Origem fixada |
|---|---|
| Fonte do kernel | Samsung OSRC **G996BXXUEHYD5**, Linux 5.4.242, importada em `xfwdrev/android_kernel_samsung_ex2100@9a7841b` (branch `OSRC`) |
| Defconfig p3s | `exynos2100-t2sxxx_defconfig` da fonte + [delta t2s→p3s](../lab/kernel-ksu/p3s_defconfig_delta.txt) (painel S6E3HAD, Wi-Fi BCM4389, câmeras, S Pen W9020, laser VL53L5, sem RBIN) |
| Drivers só do p3s | `drivers/input/wacom` (S Pen) e `drivers/sensors/vl53l5` (laser AF): a Samsung não os põe na fonte do G996B; vêm da árvore universal2100 GXJE (`xfwdrev@ebaac6c`), ligados como os outros drivers LEGO |
| KernelSU Next | `v3.4.0-legacy` (`8af3d4f`), branch para kernels não-GKI, hooks manuais nos fontes (`CONFIG_KSU_MANUAL_HOOK`) |
| Toolchain | Clang r383902 e GNU 4.9 do AOSP, os mesmos do `README_Kernel.txt` e dos [pins do A0](references/capture-a0-build-pins-hzc2.json); hashes do `clang`, `clang.real` e `ld.lld` conferidos |
| Empacotamento | `osm0sis/AnyKernel3@41f04bd` com [`anykernel.sh`](../lab/kernel-ksu/anykernel/anykernel.sh) próprio |

### Por que HYD5 e não HZC2

O pacote Samsung do HZC2 é um **delta** de 34 arquivos (`G998BXXSJHZA6_kernel.tar.gz`)
aplicado sobre a fonte HYD5 ([referência](samsung-reference.md)). Não há cópia
pública do delta; a base HYD5 do G996B é pública e é a mesma árvore universal2100
(muda só o defconfig, que o kit deriva). Para compilar com o delta, rode o
workflow manualmente com `delta_url` (link direto para o `.tar.gz`, por exemplo um
asset de release) e `delta_sha256`. O kernel continua 5.4.242.

### Mudanças sobre o stock

Só o mínimo para o KernelSU ([`ksu.config`](../lab/kernel-ksu/ksu.config)):
`CONFIG_KSU`, e saem `UH`/`RKP` (hipervisor que trava o texto do kernel),
`KDP` (proteção de `struct cred`) e `DEFEX` (mata processos root). FIVE, PROCA,
DM-verity, FIPS e o resto ficam como no stock. O build falha se alguma opção
pedida não chegar ao `.config` ([`check_config.py`](../lab/kernel-ksu/check_config.py)).

### Hooks manuais (modo não-GKI)

No 5.4 não-GKI os kprobes de syscall são desaconselhados e o patch da tabela de
syscalls, embora compile e apareça no `System.map`, não é o caminho indicado.
Este build usa o modo **manual** do KernelSU Next (`CONFIG_KSU_MANUAL_HOOK=y`):
os `ksu_handle_*` são chamados direto dos fontes por
[`scripts/patches/p3s-vfs-hooks.patch`](../scripts/patches/p3s-vfs-hooks.patch),
aplicado pelo build antes do `make`. São seis pontos, com as assinaturas exatas
do KernelSU Next `v3.4.0-legacy`: `fs/exec.c` (`ksu_handle_execveat`), `fs/open.c`
(`ksu_handle_faccessat`), `fs/stat.c` (`ksu_handle_stat`), `fs/read_write.c`
(`ksu_handle_vfs_read`), `drivers/input/input.c` (`ksu_handle_input_handle_event`,
tecla de volume p/ safe mode) e `kernel/reboot.c` (`ksu_handle_sys_reboot`, o
supercall; é também a sentinela que o Kbuild do KernelSU exige em modo manual).
Cada chamada vem depois das declarações locais (sem
`-Wdeclaration-after-statement`) e sob `#ifdef CONFIG_KSU`. O patch aplica limpo
com `git apply` e `patch -p1`, e é idempotente no build.

### Módulos do vendor_boot

Tirar UH/RKP/KDP muda tipos do kernel e, portanto, os CRCs dos símbolos: os 274
módulos stock do ramdisk do vendor_boot deixariam de carregar. O zip leva os
módulos do mesmo build e troca, no vendor_boot, exatamente os da `modules.load`
stock e suas dependências, mantendo a ordem da Samsung e o formato do
`modules.dep` ([`vbmods.sh`](../lab/kernel-ksu/anykernel/p3s/vbmods.sh)). Se faltar
algum módulo no build, nada é gravado; o CI já confere os 274 nomes contra o
[inventário stock HZC2](references/capture-a0-modules-hzc2.json)
([`check_modules.py`](../lab/kernel-ksu/check_modules.py)). Os dois módulos da partição vendor
(`input_booster_lkm.ko`, `sec_debug_sched_info.ko`,
[A0](a0-vendor-modules-hzc2.md)) ficam stock e podem não carregar; nenhum dos
dois é necessário para o boot.

## O que o zip faz na recovery

1. Confere o modelo (`p3s` / `SM-G998B`, bootloader `G998B*`).
2. Copia `boot` e `vendor_boot` para `ksun-p3s-backup/<data>/`, com `SHA256SUMS`.
   Usa `/sdcard` (`/data/media/0`); se a FBE da One UI 7 o deixar inacessível na
   recovery, cai para `/cache/ksun-p3s-backup/` e avisa (um factory reset apaga
   o `/cache`, então copie o backup para fora depois).
3. Recusa se o boot tiver Magisk.
4. Troca os módulos do vendor_boot e grava.
5. Troca só o kernel do boot (ramdisk e cabeçalho stock preservados) e grava.

## Como usar

1. **Tire o Magisk do boot**: no app Magisk, *Desinstalar → Restaurar imagens*
   (sem reiniciar), ou grave o `boot.img` stock do HZC2.
2. Baixe o zip da página de *Releases* do repositório (pre-release
   `kernel-ksu-…`) e confira o SHA-256 das notas.
3. Na OrangeFox: *Install* → zip → deslizar. Leia o log até `Pronto`.
4. Reinicie, instale o app **KernelSU Next** da mesma versão (`v3.4.0`).

**Voltar ao stock:** na OrangeFox, *Terminal*:

```sh
# ou /cache/ksun-p3s-backup/<data> se o backup caiu no /cache
cd /sdcard/ksun-p3s-backup/<data> && sha256sum -c SHA256SUMS
dd if=vendor_boot.img of=/dev/block/by-name/vendor_boot
dd if=boot.img of=/dev/block/by-name/boot
```

## Estado

Build completo no CI (runs 46191859220 e 46193739377): `5.4.242-ksun-p3s`, KernelSU Next
33294 (`v3.4.0-legacy`), 276 módulos (os 274 do vendor_boot stock mais os 2 da partição vendor), Image de 29.534.720 bytes, HMAC FIPS gerado pelo próprio Makefile
Samsung. Só duas opções do defconfig caem no Kconfig (`NGKPAD`,
`SEC_AUTO_INPUT`), as mesmas sem efeito no stock.

O CI valida o **build** dos hooks manuais: o Kbuild do KernelSU aborta se a
sentinela não estiver em `kernel/reboot.c`, o `check_config.py` exige
`CONFIG_KSU_MANUAL_HOOK=y` (e a tabela de syscalls/kprobes desligadas), e o
`System.map` tem os símbolos `ksu_`. **Nada foi executado no aparelho**: o boot do
kernel, a carga dos 274 módulos e os hooks efetivamente disparando (root
funcionando) dependem do primeiro teste no telefone.
