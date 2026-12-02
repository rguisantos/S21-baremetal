# Kit do iOS no Galaxy S21 Ultra (p3s)

Ferramentas que montam e trocam o boot do iOS 16.7.16 no SM-G998B. Visão
geral e estado em [`README.md`](../../README.md) da raiz.

| Arquivo | Função |
|---------|--------|
| `prepare_xnu_boot.py` | Monta o `boot.img` do XNU (kernel do fork, DeviceTree D22AP, argumentos de boot, AVB de laboratório) |
| `prepare_first_boot.py` | Kit da sonda (primeiro boot, mostra o handoff na tela) |
| `dualboot/s21-troca.sh` | Prepara, testa e volta entre Android e iOS (Termux root ou recovery) |
| `dualboot/s21xnu-switch.sh` | Troca de baixo nível da partição BOOT |
| `dualboot/s21-log.sh` | Salva o log do XNU (pstore) em `/cache/s21xnu` |
| `storage/f2fs_shrink_userdata.py` | Encolhe o f2fs da userdata para liberar o trecho do iOS |
| `storage/ci_ios_root.sh`, `ipsw_members.py` | Raiz do iOS a partir do IPSW (usado pelo CI) |
| `storage/ios_root_write.py` | Grava e confere a raiz no fim da userdata |
| `wifi/wifi_fw_write.py` | Grava o blob de firmware do Wi-Fi no trecho do iOS |
| `xnu/0168-s21-p3s-eagl-backboardd-env.patch`, `xnu/verify_eagl_0168.py` | Shim EAGL/Panfrost no backboardd (OpenGL ES; Metal futuro) |
| `tracker/iosonand-s21u.sh` | Registra o port no tracker iOSOnAnd (roda na máquina do usuário) |

Os testes (`test_*.py`) rodam no workflow `baseline.yml`.

## Perfil p3s para o s21xnu (registro da primeira etapa)

**Atalho:** `python3 lab/s21xnu-p3s/prepare_first_boot.py --stock-dir AP_HZC2/
--s21xnu s21xnu/ --out kit-sonda/` gera o kit completo da sonda (boot.img
com AVB de laboratório, tar do Odin, script de alternância e roteiro).
Depois da foto: `prepare_xnu_boot.py --stock-dir AP_HZC2/ --s21xnu s21xnu/
--kernel kernel.development.sweet --out kit-xnu/ [--filefrag ff.txt]
[--sweetwifi N] --lab-key kit-sonda/lab-key.pem` gera o boot.img do XNU.

Patch sobre [s21xnu](https://github.com/jimmycarles9991-glitch/s21xnu) em
`a128f07b04987e60f5e13e2ce67b19ae009672cd`: `BOARD=t2s|p3s|p3s-window` no
`shim/build-s21.sh` e `--board=` no `tools/mkadt.py`. Análise e limites em
[docs/xnu-s21xnu-p3s.md](../../docs/xnu-s21xnu-p3s.md).

```bash
git clone https://github.com/jimmycarles9991-glitch/s21xnu && git -C s21xnu checkout a128f07
python3 lab/s21xnu-p3s/verify_p3s_profile.py s21xnu --json resultado.json
# aplicar no clone:
git -C s21xnu apply ../lab/s21xnu-p3s/0001-board-p3s-framebuffer.patch   # ou patch -p1
BOARD=p3s-window bash s21xnu/shim/build-s21.sh
python3 s21xnu/tools/mkadt.py adt.bin --highmem --board=p3s-window
```

O verificador usa o cross-compilador de `tools/root` quando presente. Não
compila XNU nem toca no aparelho.

## boot.img para o S-Boot (sem Linux)

```bash
BOARD=p3s bash s21xnu/shim/build-s21.sh          # depois do patch
python3 lab/s21xnu-p3s/mk_sboot_bootimg.py --stock-boot boot.img \
  --vendor-boot vendor_boot.img --shim s21xnu/shim/out/Image \
  [--payload payload.bin] --out boot-s21xnu.img --json relatorio.json
python3 lab/s21xnu-p3s/qemu/run_handoff.py s21xnu   # handoff LK modelado no QEMU
```

Sem `--payload` sai a sonda (diagnóstico na tela e reboot em 40 s). Com
`0002-probe-lk-handoff-facts.patch` aplicado depois do 0001, a sonda mostra
EL, x0, endereço da Image, initrd e geometria do framebuffer; veja
`qemu/probe_screenshot.py`.
`--avb-lab-key lab.pem` (RSA4096) entrega a partição inteira com rodapé AVB
de laboratório transplantado do stock, como o port MonsterROM. Limites
e pré-requisitos em [docs/xnu-s21xnu-p3s.md](../../docs/xnu-s21xnu-p3s.md).

## Toque e tela no p3s (patches XNU 0146 e 0147)

`xnu/0146-s21-touch-panel-geometry.patch`, `xnu/0147-s21-p3s-letterbox-display.patch`
e, opcionalmente, `xnu/0148-s21-p3s-scaled-display.patch` (boot-arg
`sweetfb_scale=1`, iPhone X escalado para 1440x3118) vão em `xnu/patches/` do s21xnu. No S21 Ultra (perfis `p3s` ou
`p3s-window`), passar `touch_panel_w=1440 touch_panel_h=3200` no `--cmdline`
do `mkpayload.py`. Verificação da série e teste de host:
`python3 lab/s21xnu-p3s/xnu/verify_xnu_touch_patch.py --s21xnu S --dxb D --xnu X`.

## Alternar Android ↔ s21xnu (sem Odin)

Root no Android: `sh s21xnu-switch.sh install boot-s21xnu.img` e depois
`to-xnu`. Para voltar: TWRP (Volume+ e Power) e
`sh /cache/s21xnu/s21xnu-switch.sh to-android`. Só a BOOT é regravada.
Detalhes em [docs/xnu-s21xnu-p3s.md](../../docs/xnu-s21xnu-p3s.md#alternar-android-e-s21xnu-sem-odin-2611).
