# S21-baremetal — iOS 16 no Galaxy S21 Ultra (Exynos 2100)

Port experimental do **iOS 16.7.16** para o **Samsung Galaxy S21 Ultra
(SM-G998B, codinome `p3s`, Exynos 2100)**, com boot nativo pela partição
BOOT: o S-Boot da Samsung carrega o kernel **XNU** (o kernel de código aberto
da Apple, `xnu-8796`) diretamente, sem Linux no meio. O Android continua
instalado e com os dados intactos; a troca entre os dois é feita por script.

> **Projeto de pesquisa, não é um sistema para uso diário.** O iOS sobe até a
> tela inicial em **120 Hz** nativos com toque, Wi-Fi (auto-join + Keychain),
> Safari, código de acesso, brilho manual e interface desenhada pela Mali-G78;
> áudio, câmera e dados móveis ainda não funcionam. Requer bootloader
> desbloqueado (queima o Knox) e recovery personalizada.

*English summary: experimental native boot of iOS 16.7.16 on the Exynos
Galaxy S21 Ultra through the stock S-Boot, using a fork of the open-source
XNU kernel. Android stays installed; the iOS root lives in the raw tail of
the userdata partition. Status table below.*

## Estado atual (09/12/2026)

Observado no aparelho (`SM-G998B`, `p3s`), com log ou confirmação visual.
Detalhes e evidências em
[`docs/references/tracker-s21u-20261201.md`](docs/references/tracker-s21u-20261201.md),
[`docs/references/tracker-s21u-20261204-display.md`](docs/references/tracker-s21u-20261204-display.md),
[`docs/references/tracker-s21u-20261208.md`](docs/references/tracker-s21u-20261208.md),
[`docs/references/tracker-s21u-20261209.md`](docs/references/tracker-s21u-20261209.md)
e no [`worklog.md`](worklog.md). Todos os patches (`0146`–`0234`) estão
consolidados na `main` de [`rguisantos/s21xnu`](https://github.com/rguisantos/s21xnu) (PR #10).

| Área | Estado | Observação |
|------|--------|------------|
| Boot e estabilidade | ✅ funciona | Boot nativo via S-Boot em 8 núcleos + 4 GiB RAM (DVFS); 0 crashes de SpringBoard/backboardd e 0 panics nos kits 95–107 |
| Tela 120 Hz e GPU (Mali-G78) | ✅ funciona | Painel `s6e3had` em `1440×3200 @ 120,54 Hz` HS120 (`0221`, `sweet120=1`), escala via DPU + double-buffer page flip (`0201`–`0209`, 0 flips atrasados), Mesa 26.2.4 Panfrost GLES (`libs21eagl` 2048 slots IOSurface, teto BO 1536 MiB `0220`, pool 4 MiB `0216`, `S21FPS120`, ~8,4 ms/quadro) |
| Safari / WebKit | ✅ funciona | Gama `sRGB` no ADT + limpeza única do cache `MobileGestalt` (`0230`): 0 superfícies `'b3a8'`, 572 superfícies `BGRA` renderizadas, páginas carregando normalmente no Safari (`xnu-log-115.txt`) |
| Metal (escopado) | 🟡 em andamento | `RedwoodMetal.bundle` → `libredwoodair.dylib` (AIR→NIR) → Mesa Panfrost (`s21metal=2`); papel de parede Astronomia (`AegirPoster`), miniatura e os 5 cartões da galeria renderizam e animam na Mali-G78; correções de AIR para `PridePosterExtension` (`S21AIR107`/`108`) e `PosterBoard` (`S21PBD108`) no kit 108 |
| Toque, teclado e botões | ✅ funciona | Touch `sec_ts` escalado para o painel inteiro (`0205`/`0207`), teclado na tela; Vol+ e Vol− por 3 s reiniciam na recovery |
| Wi-Fi (`BCM4389`) | ✅ funciona | WPA2-PSK e WPA/TKIP (`0228`), persistência no Keychain (`0222`), troca entre múltiplas redes e reconexão automática (`auto-join` em 17,9 s após reboot, `0224`) verificados (`xnu-log-112`/`113`) |
| Código de acesso (Passcode) | ✅ funciona | `sweetpasscode=2` (`0222` + `0223`): keybag do sistema salvo entre reboots e desbloqueio da tela de bloqueio validado no aparelho (`xnu-log-108`/`109`) |
| Brilho manual | ✅ funciona | Controle deslizante da Central de Controle atua no painel via `AppleARMBacklight` → DSIM0 DCS `0x51` (`0208`/`0225`, `sweetbl=1`, 0 falhas); brilho automático aguarda driver do sensor de luz ambiente (`0213` pronto no HID) |
| Bateria, RTC e térmica | ✅ funciona | Métricas reais do `MAX77705` (`0211`/`0212`), RTC `S2MPS23` (`0169`), 4 degraus TMU CPU/GPU (78/82/86/92 °C) + termistores GPADC + limitação de carga (`0187`) validados em 120 Hz |
| Armazenamento e Arquivos | ✅ funciona | Escrita UFS mapeada (`0152`/`0165`), fsctls HFSX `APFSIOC_SYNC_ROOT_*` (`0226`) e confiança de apps (`S21TRUST102`) |
| Háptico (`CS40L25A`) | 🟡 em andamento | Cirrus Logic `CS40L25A` (`0x40`, `devid=0x0040A25A`) validado vibrando no hardware (`0227`); dispositivo `/dev/redwood-haptic` pronto (`0233`); integração HAL Actuator do iOS em seguida |
| Bluetooth (`BCM4389`) | 🟡 em andamento | Sonda Exynos 2100 UART1 (`0x10840000`) + `CMU_PERIC1`/`BT_EN`/`BT_WAKE` adicionada (`0232`/`0234`, `sweetbt=1`) |
| Desligar / Reiniciar | 🟡 em andamento | `PMU_PS_HOLD_CONTROL` (`0x1586030c`) + `INFORM3` + `SWRESET` ligados incondicionalmente a `PE_halt_restart` (`0225`/`0229`/`0234`) |
| Áudio, câmera, dados móveis | ❌ não funciona | Não implementados |

## Como funciona

```
S-Boot (Samsung) ──► BOOT: boot.img do kit
                        ├─ shim + XNU (fork rguisantos/s21xnu) + DeviceTree D22AP
                        └─ argumentos de boot (raiz, GPU, Wi-Fi, bateria…)
XNU ──► UFS (driver próprio) ──► raiz HFS+ do iOS nos últimos 32 GiB da userdata
                                  (abaixo do f2fs do Android, que foi encolhido)
```

- **Kernel:** fork [`rguisantos/s21xnu`](https://github.com/rguisantos/s21xnu)
  do port do S21+ (`jimmycarles9991-glitch/s21xnu`), com os patches do p3s
  (painel 1440×3200, toque, UFS com escrita mapeada, Wi-Fi BCM4389, log em
  pstore). Compilado pelo GitHub Actions do fork.
- **Raiz do iOS:** montada pelo workflow [`ios-root.yml`](.github/workflows/ios-root.yml)
  a partir do IPSW oficial da Apple (baixado pelo próprio runner) e gravada
  no fim da userdata por [`ios_root_write.py`](lab/s21xnu-p3s/storage/ios_root_write.py).
- **DeviceTree:** extraído do IPSW pelo workflow [`ios-devicetree.yml`](.github/workflows/ios-devicetree.yml).
- **Kit de boot:** [`prepare_xnu_boot.py`](lab/s21xnu-p3s/prepare_xnu_boot.py)
  monta o `boot.img` (assinatura AVB de laboratório, argumentos de boot).
- **Troca Android ↔ iOS:** [`s21-troca.sh`](lab/s21xnu-p3s/dualboot/s21-troca.sh)
  pelo Termux (root) ou pela recovery; volta ao Android a qualquer momento.
- **Log:** o XNU grava o log no pstore (ramoops); [`s21-log.sh`](lab/s21xnu-p3s/dualboot/s21-log.sh)
  salva na recovery com um comando.

Nenhum arquivo da Apple (IPSW, raiz, DeviceTree, firmware) nem da Samsung é
versionado. Os artefatos do CI que contêm material da Apple saem
criptografados com um segredo do repositório.

## Requisitos

- Galaxy S21 Ultra **Exynos SM-G998B**, firmware **G998BXXSJHZC2** (outros
  firmwares não foram testados).
- Bootloader desbloqueado, vbmeta desativado, recovery **OrangeFox R13**
  e root (KernelSU) no Android.
- Espaço livre para reservar 32 GiB no fim da userdata.
- PC com Linux (Heimdall) para a preparação inicial; depois disso, o ciclo
  de teste roda só pelo celular (Termux + recovery).

## Começando

1. [Passo a passo no aparelho](docs/guia-aparelho-p3s.md): backup,
   desbloqueio, vbmeta, Fox, kernel KernelSU e a troca pelo celular.
2. [Raiz do iOS no fim da userdata](docs/s21xnu-raiz-ios-p3s.md): encolher o
   f2fs, gerar a raiz pelo CI e gravar.
3. [Kit XNU no p3s](docs/xnu-s21xnu-p3s.md): como o `boot.img` é montado e
   quais argumentos de boot são usados.
4. [Wi-Fi BCM4389](docs/s21xnu-wifi-bcm4389-hzc2.md): firmware, NVRAM e o
   estado do driver.

Ciclo de teste pelo celular:

```sh
su
sh /cache/s21xnu/s21-troca.sh prepara /data/media/0/Download/<kit>.img
sh /cache/s21xnu/s21-troca.sh teste          # reinicia no iOS
# no iOS: Vol+ e Vol− por 3 s → recovery
sh /cache/s21xnu/s21-log.sh volta            # na Fox: salva o log e volta ao Android
```

> **Segurança:** nunca trave o bootloader com imagens que não sejam stock;
> não atualize o firmware pelo celular; mantenha o backup das partições
> BOOT, RECOVERY e VBMETA. A volta ao Android é sempre o boot stock.

## Estrutura do repositório

| Caminho | Conteúdo |
|---------|----------|
| [`lab/s21xnu-p3s/`](lab/s21xnu-p3s/) | Kit do iOS no p3s: montagem do boot.img, troca, raiz, Wi-Fi, testes |
| [`lab/s21xnu-p3s/dualboot/`](lab/s21xnu-p3s/dualboot/) | `s21-troca.sh`, `s21xnu-switch.sh`, `s21-log.sh` |
| [`lab/s21xnu-p3s/storage/`](lab/s21xnu-p3s/storage/) | Encolher o f2fs, montar e gravar a raiz do iOS |
| [`lab/s21xnu-p3s/wifi/`](lab/s21xnu-p3s/wifi/) | Blob de firmware do Wi-Fi no trecho do iOS |
| [`lab/s21xnu-p3s/tracker/`](lab/s21xnu-p3s/tracker/) | Registro do port no tracker iOSOnAnd |
| [`lab/kernel-ksu/`](lab/kernel-ksu/) | Kernel Samsung com KernelSU Next para o Android |
| [`docs/`](docs/) | Guias, análises e [índice](docs/README.md) |
| [`docs/references/`](docs/references/) | Evidências do aparelho (JSON e resumos) |
| [`worklog.md`](worklog.md) | Diário técnico de cada rodada |
| `scripts/`, `tools/`, `r8/`, `shim/`, `samsung_kernel/` | Pesquisa anterior (bare-metal, LK, A0) |

## Integração contínua

| Workflow | Função |
|----------|--------|
| `baseline.yml` | Testes do kit e dos scripts (Python, dash e bash) |
| `ios-root.yml` | Raiz HFS+ do iOS 16.7.16 a partir do IPSW, criptografada, em partes de 1000 MiB |
| `ios-devicetree.yml` | DeviceTree D22AP extraído do IPSW, criptografado |
| `kernel-ksu.yml` | Kernel Android com KernelSU Next |

O kernel XNU é compilado no workflow `xnu.yml` do fork
[`rguisantos/s21xnu`](https://github.com/rguisantos/s21xnu).

## Créditos e referências

- [`jimmycarles9991-glitch/s21xnu`](https://github.com/jimmycarles9991-glitch/s21xnu)
  e ios-sweet / HakiOS: o port do XNU para o Galaxy S21+ que serve de base.
- [`N1709/z3sios`](https://github.com/N1709/z3sios) e
  [`jesvi-eulah/Jesvi-iOS`](https://github.com/jesvi-eulah/Jesvi-iOS):
  drivers do S20 (Exynos 990), incluindo o driver de Wi-Fi Broadcom adaptado.
- Driver bcmdhd do BCM4389 (Pixel 6), publicado pelo Google: referência do
  protocolo do Wi-Fi.
- Apple: [XNU](https://github.com/apple-oss-distributions/xnu) de código aberto.
- Acompanhamento público: tracker [iOSOnAnd](https://hackios.appaiproxy.com).

## Pesquisa anterior

Antes do caminho XNU, este repositório estudou o boot bare-metal do Exynos
2100 (análise do S-Boot/LK, AVB, UFS, RPMB, DVFS e o plano A0 de captura). Esse
material continua em [`docs/`](docs/README.md) e o README antigo está
arquivado em [`docs/archive/README-historico-ate-20261201.md`](docs/archive/README-historico-ate-20261201.md).

## Aviso

Projeto independente, sem vínculo com a Apple ou a Samsung. iOS, iPhone e
XNU são marcas da Apple; Galaxy e Exynos são marcas da Samsung. Use por sua
conta e risco: desbloquear o bootloader apaga os dados e invalida o Knox de
forma permanente.
