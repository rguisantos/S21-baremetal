# S21-baremetal — iOS 16 no Galaxy S21 Ultra (Exynos 2100)

Port experimental do **iOS 16.7.16** para o **Samsung Galaxy S21 Ultra
(SM-G998B, codinome `p3s`, Exynos 2100)**, com boot nativo pela partição
BOOT: o S-Boot da Samsung carrega o kernel **XNU** (o kernel de código aberto
da Apple, `xnu-8796`) diretamente, sem Linux no meio. O Android continua
instalado e com os dados intactos; a troca entre os dois é feita por script.

> **Projeto de pesquisa, não é um sistema para uso diário.** O iOS sobe até a
> tela inicial com toque, Wi-Fi e a interface desenhada pela GPU; áudio,
> câmera e dados móveis não funcionam. Requer bootloader desbloqueado (queima
> o Knox) e recovery personalizada.

*English summary: experimental native boot of iOS 16.7.16 on the Exynos
Galaxy S21 Ultra through the stock S-Boot, using a fork of the open-source
XNU kernel. Android stays installed; the iOS root lives in the raw tail of
the userdata partition. Status table below.*

## Estado atual (02/12/2026)

Observado no aparelho, com log ou foto. Detalhes e provas em
[`docs/references/tracker-s21u-20261201.md`](docs/references/tracker-s21u-20261201.md),
[`docs/references/tracker-s21u-20261202-gpu.md`](docs/references/tracker-s21u-20261202-gpu.md)
e no [`worklog.md`](worklog.md).

| Área | Estado | Observação |
|------|--------|------------|
| Boot até a tela inicial | ✅ funciona | Tela de bloqueio, desbloqueio e tela inicial (Fotos, Ajustes) |
| Toque e botões | ✅ funciona | Touch `sec_ts`; Vol+ e Vol− por 3 s reiniciam na recovery |
| Bateria | ✅ funciona | Porcentagem e estado de carga no iOS (leitura do MAX77705) |
| Armazenamento | ✅ funciona | Leitura e escrita na raiz do iOS; ajustes persistem entre boots |
| GPU (Mali-G78) | ✅ funciona | A interface do iOS é desenhada pela GPU com Mesa (Panfrost) e OpenGL ES (kits 37-42); ~10 ms de render por quadro. Pendências: listras horizontais nas animações (fork 0184 em teste), faixa preta no relógio do Fotos, uma travada rara ao abrir apps |
| Wi-Fi (BCM4389) | ✅ funciona | WPA2 conecta e navega (fork 0168); lista de redes em ~11-23 s, hora certa pelo RTC (0169). Pendência: a senha da rede não fica salva entre boots |
| CPU / desempenho | ✅ funciona | 8 núcleos estáveis (kit 41), com o iOS nos A78 + X1; DVFS com governador de carga |
| Memória | ✅ funciona | 4 GB para o iOS (kit 42, `--ram-mb 4096`), sem processos encerrados por falta de memória |
| Temperatura | 🟡 em andamento | Limites pelos sensores do próprio SoC (clocks e carga); a temperatura da bateria não é atualizada fora do Android (fork 0182 deixa de usá-la para os clocks) |
| Áudio, câmera, Bluetooth, dados móveis | ❌ não funciona | Não implementados |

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
