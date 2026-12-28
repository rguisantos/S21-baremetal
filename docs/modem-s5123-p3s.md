# Modem S5123 no S21 Ultra: estudo do primeiro passo

Data: 27/12/2026 (horário de Campo Grande). Alvo: SM-G998B (`p3s`, Exynos 2100), iOS 16.7.16, kernel do ramo `claude/kit125`
de [`rguisantos/s21xnu`](https://github.com/rguisantos/s21xnu).

**Este documento é um estudo por leitura de código.** Nada foi compilado, gravado ou testado no aparelho. O que
outros projetos dizem que funciona é relato dos autores, não medição nossa.

## Conclusão

- Ligar o modem pelo nosso kernel parece viável. O modem fica dentro do Exynos 2100 e conversa por memória
  compartilhada. Não precisa de SPI nem de PCIe, como no S20.
- O [s21-modem](https://github.com/PhialsBasement/s21-modem) relata, no mesmo SM-G998B e em Linux, registro na rede,
  dados móveis, SMS e chamadas VoLTE com a operadora Telstra. O teto conhecido deste hardware é, portanto, mais alto
  do que "o modem liga, mas não registra".
- O [Jesvi-iOS](https://github.com/jesvi-eulah/Jesvi-iOS) relata LTE, SMS e VoLTE no **iOS 16.5** do Galaxy S20 LTE, que usa
  um modem da mesma família (S5123). É a melhor referência para a ponte com o iOS.
- Não achei prova de 5G nem de eSIM neste modem fora do Android. Os dois ficam sem previsão.
- O primeiro kit deve só ler registradores. Ligar o modem vem depois que o calor estiver resolvido.

## Projetos lidos

| Projeto | Commit | Aparelho | O que o autor relata |
|---|---|---|---|
| [papadopouloskyriakos/unboundsrv](https://github.com/papadopouloskyriakos/unboundsrv) | `670182c` | SM-G998B, Linux | Modem liga em cerca de 2 s, fica online e responde. **Nunca foi testado com chip**, então não houve tentativa de registro |
| [PhialsBasement/s21-modem](https://github.com/PhialsBasement/s21-modem) | `1cd7f76` | SM-G998B, Linux com o kernel da Samsung | Registro, dados, VoLTE e SMS por IMS, só na Telstra. Sem 2G/3G e sem emergência |
| [jesvi-eulah/Jesvi-iOS](https://github.com/jesvi-eulah/Jesvi-iOS) | `1b184e5` | SM-G980F, iOS 16.5 | Dados LTE, VoLTE e SMS. Registro na Jio em cerca de 20 s |
| [appmeloncreator/iTensor](https://github.com/appmeloncreator/iTensor) | `92a29f7`, ramo `kernel` | Pixel 9 Pro, iOS | Exynos 5400 com driver no kernel, registro LTE e chamadas no app Telefone |

Os documentos de celular do Jesvi-iOS são de datas diferentes. `s20.md` e `flow.md` param em 12/11 e dizem que não há LTE.
`provisioning.md`, de 20/11, e o README são posteriores e relatam o registro.

## O que o nosso kernel já tem

| Necessidade | Situação no kit 125 |
|---|---|
| Chamada ao monitor seguro (SMC) | Existe em `0028` (`su_smc`), usada pelo UFS |
| Registradores do PMU `0x15860000` | Já mapeados por vários patches |
| Mapear memória sem cache | `ml_io_map_unmappable` com `VM_WIMG_WCOMB`, usado no Wi-Fi (`0142`) |
| Memória do modem livre | Sim, no papel. O modem usa `0x880000000-0x88d7fffff` e `0x890000000-0x899ffffff`. O XNU começa em `0x8c0000000` |
| Ler a partição do firmware | Falta. O driver UFS só expõe a partição do iOS |
| Interrupções do modem | Faltam. O nosso GIC só trata o timer e o sinal entre núcleos, então a primeira versão consulta por tempo |
| Serviço de telefonia do iOS | Falta. O CommCenter foi retirado da raiz por `sweet-root-tweaks.py` |

A origem e o grau de conferência de cada endereço estão em [Conferência dos endereços](#conferência-dos-endereços).

## Como o modem é ligado

Fatos extraídos do módulo `p3s-cpif` e do `cpboot.py`. Nenhum código foi copiado.

### Endereços

| Item | Valor |
|---|---|
| Região do firmware (CP) | `0x880000000`, `0x0d000000` bytes |
| Voz (VSS) | `0x88d000000`, `0x00800000` bytes |
| Mensagens (IPC) | `0x890000000`, `0x00800000` bytes |
| Pacotes de entrada (PKTPROC) | `0x890800000`, `0x01000000` bytes |
| Mailbox | `0x15940000`, SPI 11 a 15 |
| Reset pedido pelo modem | SPI 476 |
| `AP2CP_CFG` | `0x14020000`. Só acessar com o modem alimentado: sem energia, o acesso derruba o aparelho |
| Controle no IPC | base + `0xc0`: `ap2cp_msg` +0, `cp2ap_msg` +4, estado do AP +8, estado do modem +`0xc` |

### Energia (deslocamentos no PMU)

1. `CP_CTRL_S` bit 3 = 1, pelo monitor seguro (`0x82000700`; leitura 3, escrita 4).
2. `SYSTEM_OUT` (`0x3c20`) bit 9 = 1.
3. Esperar `VGPIO_TX_MONITOR` (`0x0a10`) bit 29, depois 280 µs.
4. `CP_OUT` (`0x3920`) bit 22 = 1.
5. `CP_CONFIGURATION` (`0x3900`) bit 0 = 1.
6. Esperar `CP_STATUS` (`0x3904`) bit 0 e `CP_IN` (`0x3924`) bit 4.

Cada espera precisa de limite (200 ms na referência). Se falhar, `CP_CONFIGURATION` volta a 0.

**A ordem é obrigatória.** O autor viu a sequência curta (EVT0) travar o firmware de energia até reiniciar. No nosso
caso isso atingiria também botões, relógio e o desligamento do kit 125, que usam o mesmo ACPM.

### Firmware e partida

0. Antes de cada pedido ao monitor seguro desta lista, ligar o clock do SSS com a chamada `0x82001011` (argumento 0) e
   desligá-lo depois (argumento 1). O driver da Samsung faz isso em volta de todos eles.
1. Pedir a inicialização segura (modo 2). A janela de pacotes (modo 11) deve ser configurada mesmo que o modo 2
   responda `CP_NOT_WORKING`.
2. Copiar para a região CP as partes listadas no índice (TOC) da partição `radio`, mais a cópia da NV em RAM.
3. Pedir a verificação de assinatura: índice (modo 7), VSS (modo 12), BOOT e MAIN (modo 0). Enquanto a resposta for
   "não terminou", repetir com o modo 8.
4. Preencher controle e tabelas de clock MIF, CP_CPU e CP. Com tabelas vazias, o modem reinicia cerca de 4 s depois.
5. Escrever 1 em `AP2CP_CFG` e esperar o estado do modem ficar diferente de zero.
6. Trocar `0x900D`/`0xA00D` e `0x9F00`/`0xAF00` com o carregador.
7. Responder `INIT_START` com `PIF_INIT_DONE`, e `PHONE_START` com `INIT_END`. O modem fica online.
8. Atender o serviço de NV (canal 245). Segundo o s21-modem, sem ele o modem não chega a online.

O Jesvi-iOS usa a mesma troca `INIT_START`/`PHONE_START` no S20 e traz um exemplo já executado em XNU.

## Conferência dos endereços

Feita em 27/12/2026, só no computador, com duas leituras do aparelho enviadas pelo dono: `dtbo` completo e os primeiros
16 KiB de `radio`. O `dtbo` tem SHA-256 `f7c96bf0…`, o mesmo do [HZC2 original](stock-firmware-hzc2.md). Fonte pública: [android_kernel_samsung_ex2100](https://github.com/xfwdrev/android_kernel_samsung_ex2100),
commits `9a7841b` (pacote da Samsung, HYD5), `ebaac6c` (ramo `GXJE`) e `756951a` (ramo `rebased-11`).

| Item | Resultado | Grau |
|---|---|---|
| Regiões `0x880000000` e `0x890000000`, PMU `0x15860000` | Iguais. O `exynos2100.dts` público tem o SHA-256 `586ca569…`, o mesmo que [reproduz o DTB HZC2](dts-source-roundtrip.md) | Provado no HZC2 |
| Mailbox, SPI 11 a 15, SPI 476, `AP2CP_CFG`, divisão CP/VSS/IPC/PKTPROC, controle em `+0xc0` | Lidos no `dtbo` do aparelho, iguais nas oito revisões de placa; conferem também com a tabela HYK1 do unboundsrv | Provado no HZC2 |
| Sequência de energia, bits e espera de 280 µs | Igual, na mesma ordem, a `pmucal_cp_exynos2100.h` da Samsung, sem mudança nos três commits | Confirmado na fonte da Samsung, não no binário HZC2 |
| `CP_CTRL_S` (`0x3914`) por `0x82000700`, leitura 3 e escrita 4 | Igual em `pmucal_cp.h` | Idem |
| Tabelas de clock MIF, CP_CPU e CP | Lidas na ECT do aparelho pela etapa 1; iguais às do unboundsrv | Provado no aparelho |
| Índice (TOC) do firmware do modem | Lido no aparelho. Seis entradas, no formato que o s21-modem espera | Provado; CRC de BOOT, MAIN, VSS e INFO certos na etapa 1 |

Os oito overlays do HZC2 e os do ramo público `GXJE`, compilados com `dtc -a 4`, diferem em nove linhas cada: endereços
internos do kernel Linux (`kallsyms_*`, `_einittext`, `swapper_pg_dir`), que mudam a cada compilação. O resto é igual.

A ordem curta que travou o aparelho do autor do unboundsrv também existe na fonte da Samsung, na pasta
`exynos2100_evt0`. A ordem deste documento é a da pasta `exynos2100`, usada no chip de varejo (EVT1). A etapa 1
leu `00111b09`: o chip deste aparelho é **EVT1.1**. A etapa 2 deve repetir a leitura e recusar se não for EVT1.

### Índice do firmware do modem

| Parte | Posição em `radio` | Destino na região CP | Tamanho | CRC gravado |
|---|---|---|---|---|
| TOC | `0x0` | `0x8000` | `0x410` | não tem |
| BOOT | `0x420` | `0x0` | `0x3b3c` | `0xc27a3a1a` |
| MAIN | `0x3f60` | `0x10000` | `0x3cfddf4` | `0x1f366c8e` |
| VSS | `0x3d01d60` | `0xd000000` | `0x550474` | `0x1ebbdb1b` |
| NV | fora de `radio` | `0x9a00000` | `0x100000` | não tem |
| OFFSET | não é carregada | não se aplica | `0x80000` | não tem |
| INFO | `0x42521e0` | `0x9000` | `0x2dc` | `0xecba2407` |

Destino é o endereço do índice com a máscara `0x3fffffff`. Todas as partes cabem nas regiões, sem sobreposição, e VSS cai
no início da região de voz. A etapa 1 calculou os CRCs no aparelho, e todos conferem.
Os arquivos recebidos não foram versionados no Git.

## IMEI e EFS

O IMEI e a calibração ficam na EFS. Uma escrita errada ali pode ser irreversível. Regras para qualquer kit do modem:

- Nenhum caminho de escrita para `radio`, `efs`, `sec_efs` ou `cpefs`. O leitor novo deve recusar escrita por construção,
  com a faixa da partição conferida em cada leitura.
- O modem **pede para gravar** a NV depois de ligar. Essas gravações vão para uma cópia em RAM e somem ao reiniciar.
- Não montar a EFS: montar pode reproduzir o journal, o que escreve no disco.
- Não registrar IMEI, IMSI, ICCID, número ou conteúdo da NV em log. Os logs vão para um repositório no GitHub.
- Antes do primeiro teste que liga o modem, ter um backup de `efs`, `sec_efs`, `cpefs` e `radio` fora do aparelho.
- Não usar NV de outro aparelho e não alterar o IMEI.

## Plano

Um parâmetro de boot, `s21cp=N`, executa até a etapa N. Sem ele, nada é tocado. Nome e números são proposta.

| Etapa | O que faz | Escreve no hardware? | Passa se |
|---|---|---|---|
| 0 | No computador: conferir endereços no DTBO HZC2 e o índice do firmware | Não | **Feita em 27/12/2026**; CRC e tabelas de clock vieram na etapa 1 |
| 1 | Ler a revisão do chip, o estado do modem no PMU e o índice e o CRC da partição `radio` | Não | Valores no log e iOS igual ao de antes. **Passou em 27/12/2026** |
| 2 | Ligar a energia do modem, ler o estado e desligar | Sim, energia | `CP_STATUS` vai a 1 e volta a 0; botões seguem funcionando |
| 3 | Copiar o firmware para a RAM e pedir a assinatura | Sim, RAM e monitor seguro | Todas as verificações respondem 0 |
| 4 | Partida completa, com a NV em RAM | Sim, modem ligado | Modem online por 10 minutos, sem reiniciar |
| 5 | Perguntar versão e se há chip | Sim, mensagens | Versão no log e "chip presente", sem identificadores |

O rádio fica desligado nas etapas 1 a 5. Ligar o rádio e registrar na rede é outra decisão.

Regras: um kit por etapa; a etapa seguinte só começa com o log da anterior; a etapa 2 espera o resultado do calor do
kit 126, porque o aparelho já reiniciou a 105 °C sem o modem ligado.

### Resultado da etapa 1

Kit `modem-1.zip`, kernel do run [52198924257](https://github.com/rguisantos/s21xnu/actions/runs/52198924257), log 135 (27/12/2026, no
repositório privado de logs, SHA-256 `9f32f4fb…`). Primeira vez que o código do modem rodou no aparelho.

| Leitura | Valor |
|---|---|
| Revisão do Exynos (`0x10000010`) | `00111b09`, EVT1.1 |
| `CP_CONFIGURATION` / `CP_STATUS` | `0` / `0`: o carregador deixa o modem **desligado** |
| `CP_OUT` / `CP_IN` | `00800003` / `0000000c`: bits 22 e 4 em 0, como a sequência espera |
| `SYSTEM_OUT` / `VGPIO_TX_MONITOR` | `80400000` / `cde10000`: bits 9 e 29 em 0 |
| Partição `radio` | 17920 blocos, 6 entradas; CRC certo em BOOT, MAIN, VSS e INFO |
| MIF (MHz) | 3172 2730 2535 2288 2028 1716 1539 1352 1014 845 676 546 421 |
| CP_CPU (MHz) | 1599 1498 1232 1066 933 800 600 400 300 |
| CP (MHz) | 492 491 490 |

A ECT traz os níveis do maior para o menor; o driver da Samsung os entrega ao modem do menor para o maior. O log não tem pânico nem
reinício por calor. As falhas do `bluetoothd` são do kit 126, que serviu de base.

## Depois do primeiro passo

1. **Registro e chip:** protocolo Samsung IPC 4.1. Referência: `ril4.py` do s21-modem.
2. **Dados:** interface `utun` alimentada pelos pacotes do modem, como no Jesvi-iOS e no iTensor.
3. **Barra de sinal e Ajustes:** no Jesvi-iOS são telas e ganchos próprios, porque o CommCenter não fala com este modem.
4. **SMS e chamadas:** IMS da operadora e um provedor CallKit. As chamadas dependem do alto-falante e do microfone.
5. **5G e eSIM:** sem referência que funcione neste modem.

Nas operadoras do Brasil, dados tendem a depender só do APN. VoLTE pode exigir ajuste por operadora. Nenhum dos projetos
foi testado aqui.

## Dúvidas em aberto

- O monitor seguro aceita estes pedidos vindos do nosso kernel? O UFS já usa SMC, mas não estes comandos.
- A região do modem pode ser lida antes de ligá-lo? A referência avisa que a leitura pode falhar; a etapa 1 não tenta.
- O que acontece se o iOS reiniciar com o modem ligado? O reinício deve antes desligar o modem; falta projetar.
- Quanto o modem esquenta e gasta? Sem medida.

## Licenças

unboundsrv e s21-modem são GPL-2.0. No Jesvi-iOS, o auxiliar combinado do modem é GPL-2.0, com partes MIT. Este estudo usa
fatos (endereços, ordem, valores). Trazer código de qualquer um exige o sim do dono e a conferência da licença.
