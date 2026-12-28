# NamiOS e ios-redfin comparados com a nossa base: vídeo, câmera e modem

Data: 27/12/2026 (horário de Campo Grande). Alvo: SM-G998B (`p3s`, Exynos 2100), iOS 16.7.16.

**Estudo por leitura de código.** Nada foi compilado, copiado para os nossos kits ou testado no aparelho. O que "funciona" nos
outros projetos é relato dos autores.

## Conclusão

- O repositório que mais nos serve não é o NamiOS, e sim o anterior do mesmo autor, o
  [ios-redfin](https://github.com/DenialOfGravity/ios-redfin). Ele roda **a mesma versão que nós**: iOS 16.7.16 (20H392) do
  iPhone X sobre o XNU 8796.141.3, também derivado do ios-sweet. O NamiOS é iOS 27.3.
- Os dois rodam em um Pixel 5 (Snapdragon). Os drivers do chip não servem. O que serve é a parte que conversa com o iOS.
- **Câmera: maior ganho.** Dá para trocar a parte iOS planejada (Jesvi, feita para o 16.5) pela do ios-redfin.
- **Vídeo: ganho médio.** O decodificador do Scion continua melhor para o nosso chip; do ios-redfin vêm o jeito de carregá-lo e os testes.
- **Modem: ganho grande, mas distante.** Existe um CommCenter original da Apple funcionando no nosso iOS exato. Usá-lo exige um
  tradutor para o modem Samsung, que ninguém escreveu.

## O que foi lido

| Projeto | Commit | iOS | Papel aqui |
|---|---|---|---|
| [ios-redfin](https://github.com/DenialOfGravity/ios-redfin) | `96c45b3` | 16.7.16 (20H392) | Principal doador |
| [NamiOS](https://github.com/DenialOfGravity/NamiOS) | `0758cc7` | 27.3 (24C69) | Ideias e correções posteriores |
| [scion-kernel](https://github.com/Scion-Project/scion-kernel) | `00d42ed` | 16.5 e 27 | Doador atual do vídeo |
| [Jesvi-iOS](https://github.com/jesvi-eulah/Jesvi-iOS) | `1b184e5` | 16.5 | Doador atual da câmera e referência do modem |
| s21xnu `claude/kit-video`, `claude/camera`, `claude/kit-modem` | `8850440`, `f2ca5d7`, `34c821c` | 16.7.16 | Nossos ramos |

## Vídeo

| Ponto | Nós | ios-redfin / NamiOS | Vale trazer? |
|---|---|---|---|
| Driver do chip | MFC da Samsung (`0259` a `0261`), não testado | Venus da Qualcomm | Não |
| Decodificador do iOS | Planejado: `mfc_decoder.c` do Scion (iOS 16.5), que já fala com o MFC | `phone/video/vtvenus.c`, relatado como funcionando no 16.7.16 | Manter o Scion e usar este como referência |
| Como o iOS o carrega | O Scion injeta uma biblioteca no `mediaserverd` | Arquivo `/System/Library/VideoDecoders/ExampleIPB.videodecoder`, que o VideoToolbox abre sozinho e chama `ExampleIPBDecoderRegister` | **Sim.** É um fato, dispensa a injeção |
| Safari esperando o primeiro quadro | O kernel já pede a ordem de decodificação (`mfc_session_decode_order`) | O NamiOS falhou no Safari até fazer o mesmo | Já temos; falta testar o caso |
| Duas decodificações ao mesmo tempo | Uma sessão por vez | Recusa a segunda na criação, e o iOS usa o software; sem isso o `mediaserverd` travava | **Sim**, conferir na integração |
| Testes | CRC no kernel, com 6 quadros | `vtdecode` (`--crc`, `--lockstep`, `--sync`) e `avplay`, pelo caminho dos aplicativos | **Sim** |
| Codificador | Não temos | `vtvenc.c`, ligado ao Venus | Depois; o iOS tem um HEVC por software |

O decodificador não cobre YouTube no Safari acima de 360p: segundo o autor, o iOS 16.7 só libera esse modo no iPad.

## Câmera

O contrato entre o kernel e o iOS é o mesmo nos três projetos: `/dev/redwood-camera`, cabeçalho `RWFRAME1` de 120 bytes, RAW10. Isso
confirma a etapa 5 do nosso plano, e o nosso kernel pode atender a parte iOS de qualquer um deles.

| Ponto | Plano atual (Jesvi) | ios-redfin |
|---|---|---|
| Versão do iOS | 16.5, com endereços fixos do 16.5 nos ganchos | 16.7.16; ganchos por nome de classe e método |
| Tamanho (`camera_device.c`, `camera_isp.c`, `inject_media.c`) | 5.477 linhas | 9.031 linhas, mesma origem (HackiOS) |
| O que o autor relata | Câmeras do S20 | Fotos de 12 MP, vídeo 4K30 e 1080p60, flash, foco, time-lapse |
| Carga | Biblioteca injetada | Dentro do plug-in de áudio que o `mediaserverd` já abre. O nosso `SweetAudio.driver` é da mesma família |

Continua nosso ou do Jesvi: sensor 3J1, energia, CSIS e DMA do Exynos. O ios-redfin não ajuda nessa parte.

Achados que evitam retrabalho:

1. **Rotação no conversor de imagem.** A prévia pede um giro de 90° ao `AppleM2ScalerCSCDriver` (opções em `+0x20`, bit 2). O nosso substituto
   (`0145`, `0219`) registra essas opções no log, mas não gira. Sem isso a prévia deve sair errada. O ios-redfin tem o caminho pronto em
   `SweetM2Scaler.cpp`; o NamiOS mediu 100 a 160 ms por quadro no caminho geral e 5 a 8 ms no caminho direto.
2. **Cor sem arquivos da Qualcomm.** `camera_isp.c` faz a cor na CPU. O ajuste por sensor vem de um arquivo opcional; o do 3J1 terá de ser nosso.
3. **Usar primeiro o modo 1824x1368**, como já planejado. O NamiOS fica em 10 a 19 quadros por segundo com imagem feita na CPU.
4. **`camera-noml`** desliga classificação de cena e outros extras que pedem GPU. Bom começo para o nosso Metal ainda parcial.
5. **A primeira câmera deve se apresentar como traseira principal** (`BackFacingCamera`), mesmo sendo uma tele. O ios-redfin só declara principal,
   frontal e ultra-angular; o zoom entre lentes fica para depois. Isto é dedução nossa, não teste.

## Modem

| Ponto | Nós | ios-redfin / NamiOS | Vale trazer? |
|---|---|---|---|
| Ligar o modem | S5123, memória compartilhada (etapas 1 a 5) | MPSS da Qualcomm | Não |
| Língua do modem | Samsung IPC 4.1 | QMI | Não |
| Rede de dados | Planejado: `utun` | `sweet_pdp.c`: interfaces `pdp_ip0` a `pdp_ip7`, com nomes que o iOS trata como celular. 629 linhas; a única ligação com o resto é uma chave de boot | **Sim**, candidato direto na fase de dados |
| Serviço de telefonia | CommCenter retirado da raiz | CommCenter original, sem modificação, sobre um modem Apple simulado (`SweetABP.cpp`, `sweet_abp.c`; 2.891 linhas) | **Sim**, mas só com o tradutor abaixo |
| Tradutor | Não existe | `sweet_qmux.c` (6.513 linhas) repassa QMI a um modem que já fala QMI | Só como lista do que o CommCenter pergunta |
| Barra de sinal | Telas próprias, como no Jesvi | Nó `baseband` na árvore do aparelho e cache do MobileGestalt refeito | **Sim**, junto com o CommCenter |

**VoLTE não vem daqui.** No NamiOS o próprio modem Qualcomm faz o registro e a voz, e o kernel só abre a conexão. O ios-redfin não tem
VoLTE. Para o S5123 as referências continuam sendo o Jesvi e o s21-modem, em que o processador principal faz o IMS.

Há então dois caminhos para a fase de telefonia:

- **A, como o Jesvi:** serviço e ganchos próprios. Já foi feito com um modem da mesma família. Menos integrado ao iOS.
- **B, com o CommCenter original:** escrever um tradutor de QMI para Samsung IPC (no mínimo CTL, DMS, NAS, UIM, WDS, WMS e VOICE). Fica
  mais próximo de um iPhone, e é muito mais trabalho, sem exemplo pronto.

Recomendação: nada muda nas etapas 1 a 5. Depois, começar por A para dados e SMS, com `sweet_pdp.c` no lugar do `utun`, e só então avaliar B.
Não religar o CommCenter antes disso: sem modem que responda, ele entra em repetição.

## Licenças

| Parte | Licença | Observação |
|---|---|---|
| Câmera, lado iOS (`phone/audio/`, `phone/camera/`) | MIT (HackiOS e ios-redfin) | Levar o aviso de licença |
| Vídeo, lado iOS (`phone/video/`) | MIT (ios-flame) | Idem |
| Kernel (`SweetM2Scaler`, `SweetABP`, `sweet_pdp`) | APSL 2.0, no kernel modificado | Compatível com o nosso kernel |
| `phone/store/` do NamiOS | Partes em GPL-3.0 | Não faz parte deste estudo; não misturar |
| `phone/fastrpc/` do ios-redfin | GPL-3.0 | Não precisamos |

Os créditos são os declarados nos `CREDITS.md` dos projetos; a origem de cada linha não foi auditada. Arquivos de ajuste de cor e firmware da Qualcomm não
estão nos repositórios e não nos servem.

**Regra do projeto:** código de terceiros só entra com o sim do Romário. Este estudo não trouxe nenhum. Em 28/12/2026 (UTC) ele
disse sim ao código do ios-redfin e do NamiOS para câmera (parte iOS e giro de imagem) e vídeo (testes), com créditos e licenças. O modem não entrou na pergunta.

## Ordem sugerida

1. Testes já prontos no aparelho: `camera-1` e `s21mfc=2..4`. Nada deste estudo os altera.
2. Ensinar o giro de 90° ao nosso conversor de imagem.
3. Vídeo: registrar o decodificador pela pasta `VideoDecoders` e testar com `vtdecode`.
4. Câmera: quando houver uma foto crua, usar a parte iOS do ios-redfin.
5. Modem: `sweet_pdp.c` na fase de dados.
