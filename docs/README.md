# Guia da documentação

## iOS 16 no S21 Ultra (caminho atual, 09/12/2026)

| Documento | Assunto |
|-----------|---------|
| [guia-aparelho-p3s.md](guia-aparelho-p3s.md) | Passo a passo no aparelho: backup, desbloqueio, Fox, KernelSU, troca pelo celular |
| [s21xnu-raiz-ios-p3s.md](s21xnu-raiz-ios-p3s.md) | Raiz do iOS no fim da userdata, CI da raiz, tela inicial, escritas |
| [xnu-s21xnu-p3s.md](xnu-s21xnu-p3s.md) | Kit XNU no p3s: contrato de hardware, boot.img pelo S-Boot, patches |
| [s21xnu-wifi-bcm4389-hzc2.md](s21xnu-wifi-bcm4389-hzc2.md) | Wi-Fi BCM4389: firmware, NVRAM, CLM e driver |
| [s21xnu-spen-p3s.md](s21xnu-spen-p3s.md) | S Pen (Wacom W9020) |
| [kernel-ksu.md](kernel-ksu.md) | Kernel Android com KernelSU Next |
| [estudo-oneios-p3s.md](estudo-oneios-p3s.md) | Estudo do OneiOS (alternativa avaliada) |
| [namios-comparacao-p3s.md](namios-comparacao-p3s.md) | NamiOS e ios-redfin (iOS 16.7.16): o que serve para vídeo, câmera e modem |
| [references/tracker-s21u-20261201.md](references/tracker-s21u-20261201.md) | Estado inicial observado por área (kits iniciais) |
| [references/tracker-s21u-20261204-display.md](references/tracker-s21u-20261204-display.md) | Correções de crashes de CoreImage/Lock Screen e page flip DPU (kits 51–54) |
| [references/tracker-s21u-20261208.md](references/tracker-s21u-20261208.md) | Tela 120 Hz HS120, brilho manual, Metal escopado (Astronomia), estabilidade e térmica (kits 86–97) |
| [references/tracker-s21u-20261209.md](references/tracker-s21u-20261209.md) | Passcode persistente, Wi-Fi auto-join + TKIP, Safari sRGB, háptico CS40L25A e sonda BT (kits 98–108) |

O estado de cada rodada está no [`worklog.md`](../worklog.md) e os patches
do kernel (`0146`–`0234`) estão consolidados na `main` do fork [`rguisantos/s21xnu`](https://github.com/rguisantos/s21xnu) (ver `NOTES.md`).

## Pesquisa anterior (bare-metal, LK, A0)

O texto abaixo registra a pesquisa anterior ao caminho XNU, na ordem em que
foi escrita.

**Estado atual (26/11): caminho XNU no S21 Ultra.** O port público s21xnu (XNU iOS 16 no S21+, mesmo Exynos 2100) foi adaptado ao p3s em [s21xnu no p3s](xnu-s21xnu-p3s.md): [contrato de hardware](xnu-s21xnu-p3s.md#resultado-21-itens-iguais-5-diferentes) com 21 itens iguais e 5 diferentes (painel 1440x3200, Wi-Fi BCM4389); [carga direta pelo S-Boot](xnu-s21xnu-p3s.md#carga-direta-pelo-s-boot-2611) sem Linux, com 7 bytes de padding exigidos pelo ramdisk vendor ímpar e handoff 57/57 no QEMU; [patches XNU 0146/0147](xnu-s21xnu-p3s.md#toque-e-tela-no-p3s-patches-xnu-0146-e-0147-2611) para toque e tela e [0148](xnu-s21xnu-p3s.md#escala-para-ocupar-o-painel-patch-xnu-0148-2611) para ocupar a largura do painel; [rodapé AVB de laboratório](xnu-s21xnu-p3s.md#rodapé-avb-de-laboratório-2611), [alternância Android ↔ XNU](xnu-s21xnu-p3s.md#alternar-android-e-s21xnu-sem-odin-2611) e [sonda que mostra o handoff na tela](xnu-s21xnu-p3s.md#sonda-que-fotografa-o-handoff-2611), reunidos no [kit do primeiro boot](xnu-s21xnu-p3s.md#kit-do-primeiro-boot-2611). **Próximo passo:** desbloqueio OEM, TWRP e a foto da sonda no aparelho; nada foi executado no telefone ainda.

A [comparação com a MonsterROM](a0-monsterrom-hzc2.md) confirmou os campos de vendor_boot no original e em B, a igualdade de .text em dois pares de módulos e a configuração embutida no vmlinux alinhado. A0 segue aberto para execução e aceitação.

A [reprodução do resolvedor em host](a0-modprobe-host-replay-hzc2.md) executou uma referência AOSP fixada com controles stock e backend simulado: 274 módulos únicos, duas tentativas equivalentes a EEXIST e todas as 3654 dependências antes dos consumidores. Dois controles de falha recusaram a lista. A softdep memory_group_manager não está no conjunto; sua opcionalidade no resolvedor não prova funcionamento da GPU. Sem execução Samsung ou equivalência runtime; A0 aberto.

O [init stock e seu resolvedor de módulos](a0-init-module-loader-hzc2.md) foram identificados no boot enviado: FirstStageMain chega a LoadListedModules, LoadWithAliases e InsmodWithDeps antes de Insmod. As 151 relações fora da lista literal não demonstram falha de carga; a implementação resolve dependências e o percurso selecionado é reverso. São bindings estáticos do ELF fixado, sem execução ou aprovação runtime; A0 aberto.

A [verificação do vendor_boot stock](capture-a0-stock-load-validation-hzc2.md) conferiu o arquivo enviado contra os pins HZC2 e aprovou os arquivos reais de carga: 274 módulos, 569 dependências declaradas e 3654 arestas em modules.dep, sem ausências ou ciclos. Há 151 relações fora da ordem literal de modules.load; resolver dependências é distinto de insmod sequencial. O loader userspace continua pendente; A0 aberto.

A [verificação da carga de módulos](capture-a0-module-load-plan-hzc2.md) confirma que o inventário fixado dos 274 módulos tem 569 dependências declaradas, todas resolvidas e sem ciclos. O novo verificador gera uma ordem proposta e pode confrontar modules.load/modules.dep do vendor_boot stock. Esses arquivos não estão neste ambiente: sua validação e o comportamento do loader permanecem pendentes. PRs #89–#91 integrados; A0 aberto.

O [caminho de leitura do vbmeta HZC2](lk-vbmeta-load-hzc2.md) liga a entrada selecionada ao callback +24, à normalização VBMETA e à busca na tabela de partições em memória. O fallback para o footer de boot exige retorno 3 da leitura inicial e predicados locais específicos; strings VBMETA_SAMSUNG/SYSTEM não demonstram seleção alternativa. São 25 testes novos, 48 regressões AVB e baseline 9/9. Isso delimita a rota estática, sem provar bytes instalados, leitura física ou confiança. Validação offline continuada; PR #91 aberto, main preservada e nenhuma ação no aparelho.

A [comparação do pai candidato com stock e B](capture-a0-parent-hzc2.md) recuperou o vbmeta do BL HZC2 e completou os controles positivos: boot/vendor_boot stock passam os hashes diretos, enquanto os dois protótipos B divergem. RSA AVB confere com a chave embutida por dois métodos; isso não identifica o pai instalado nem estabelece confiança Samsung ou valida SignerVer03. São 32 testes novos, 378 A0 aprovados e baseline 9/9. O bundle B original e os 30 resultados observados de cópia permanecem preservados; anterioridade do pré-registro não verificável no remoto. A0 aberto, A1 não iniciado, main preservada e nenhuma ação no aparelho.

A [execução anterior do plano A0](capture-a0-execucao-hzc2.md) registrou a saída documental não identificada da Image e calculou três opções de pacote para decisão do usuário. O runner de dimensionamento agora vincula objcopy/strip a 275 entradas seladas e verifica buffers antes de emitir CPIO e reler gzip; a execução real manteve todos os hashes medidos. Uma cópia real de dhd cortada em 35 MiB foi recusada e preservada, sem escritor identificado. Aceitação Samsung e KMI/runtime seguem bloqueados; nenhuma opção foi adotada e A1 não começou.

O [plano A0 de fases e gates](capture-a0-plano-hzc2.md) organiza atribuição da Image, decisão de empacotamento, assinatura/aceitação e KMI/política runtime. A integridade é transversal desde a Fase 1; um bloqueio registrado não libera A1, e a saída não identificada não aprova empacotamento por si só. Decisões de pacote e OEM permanecem com o usuário.

A [investigação da origem do corte](capture-a0-copy-origin-hzc2.md) não encontrou limite de 25 MiB nos scripts fixados; um controle RLIMIT_FSIZE reproduziu o prefixo com erro explícito, sem atribuição histórica. O [mecanismo do delta da Image](capture-a0-image-producer-hzc2.md) foi localizado pelo kallsyms stock: -24576 antes de ALIGN e -40960 de padding somam -65536. A opção/objeto/função anterior continua desconhecida. Sem preenchimento ou geometria adotados; A0 aberto.

A [auditoria da cópia e do delta da Image](capture-a0-copy-image-delta-hzc2.md) confirmou os 2133 payloads preservados e vinculou o hash truncado ao prefixo exato de 25 MiB de mali_kbase. A extração agora relê os destinos. Os 64 KiB foram decompostos na região PE anterior a initdata, com dados/cauda virtual de mesmo tamanho. Autor do corte e causa produtora da redução continuam desconhecidos; nenhum preenchimento ou geometria foi adotado.

O [dimensionamento dos payloads reais](capture-a0-payload-sizes-hzc2.md) gerou a Image de 29403648 bytes, 65536 menor que o payload stock. O ramdisk gzip-9 com 274 módulos como preservados tem 103744124 bytes; cópias com --strip-debug reduzem a 11774882, 242375 menor que o stock, com metadados e seções alocadas preservados. Os payloads menores são menores que os slots medidos, sem prova de capacidade física, e continuam recusados pelo montador antigo de igualdade exata. Sem padding ou geometria nova adotados; assinatura/aceitação Samsung, KMI e política runtime mantêm A0 aberto.

O [contêiner de laboratório com geometria fixa](capture-a0-container-hzc2.md) preserva o round-trip de boot/vendor_boot e assina mutações sintéticas com SHA256_RSA4096 e a chave de teste publicada pelo AOSP. O avbtool fixado confirma os casos positivos e recusa digest/assinatura obsoletos. Isso não monta o kernel/ramdisk real nem valida SignerVer03, confiança da chave ou aceitação Samsung; A0 continua aberto.

O [build completo com ThinLTO alinhado](capture-a0-aligned-full-hzc2.md) concluiu vmlinux e 276 módulos. O conjunto selecionado de 274 recompilados tem 13722 imports e 13996 versões, sem lacunas ou CRCs divergentes nas regras verificadas. A proposta offline passa ao kernel e módulos desse mesmo build. KMI, política runtime e contêiner modificado continuam pendentes em A0; o aparelho permanece intocado.

A [proposta anterior de módulos HZC2](capture-a0-module-policy-hzc2.md) selecionava como referência o kernel candidato e os 274 módulos do vendor_boot original, com alternativa recompilada restrita aos mesmos nomes. Os 13722 imports fortes têm fornecedor; não há divergências nos CRCs presentes nem falhas GPL/namespaces nas regras modeladas. Dois imports de s2mpb02_mfd não têm registro de versão: a fonte permite com aviso, mas a cobertura estrita fica incompleta. A0 permanece aberto para essas lacunas, política runtime, proveniência KMI e contêiner modificado.

O [build p3s acompanhado](capture-a0-crc-trace-hzc2.md) concluiu vmlinux e 276 módulos com LTO/CFI/compat32 preservados. O Module.symvers final cobriu os 2763 requisitos de CRC stock, sem ausências ou divergências. Os seis CRCs antes ausentes chegaram aos agregados e ao linker; a falha anterior não se reproduziu. A0 segue aberto para compatibilidade/política de módulos, proveniência KMI e contêiner.

A [rodada anterior do perfil p3s](capture-a0-build-profile-hzc2.md) fixou o ambiente vendor OS, confirmou os controles críticos e corrigiu três includes TUI para O=. Sua tentativa completa falhou com seis exports sem CRC; a continuação acompanhada acima registra o build concluído e mantém a causa daquela ocorrência não demonstrada.

O [inventário de módulos stock](capture-a0-modules-hzc2.md) identificou 274 módulos no vendor ramdisk, 13995 registros de versão e 2763 nomes com CRC exigido, sem conflitos entre consumidores. Todos esperam `module_layout=0x1e5b7ab7`; a continuação de build acima registra a comparação do candidato. A0 continua aberto para compatibilidade e contêiner.

A [proposta única de carga, captura e recuperação](marco-a-carga-captura-recuperacao.md) passa a orientar o trabalho imediato: captura cooperativa em uma Image Linux de diagnóstico e exportação somente de leitura no mesmo boot. É uma proposta ainda não implementada; a sonda WFE, o Marco A standalone e a decisão OEM continuam separados. NEWTIME/DMC/ASV, expansão XNU e SMP ficam pausados.

O [A0 offline HZC2](capture-a0-hzc2.md) fixou fonte Samsung 5.4.242/configuração p3s e Clang 11/r383902, com inventário stock reproduzido. O round-trip magiskboot preserva os payloads, mas altera extensões/rodapés e invalida os hashes AVB: **A0 parcial e bloqueado**, sem avanço para A1 ou operação no telefone.

A [conferência das duas chaves KMI](capture-a0-kmi-hzc2.md) encontrou duas listas stock ausentes da fonte recebida e dez símbolos da whitelist sem origem fechada nas listas disponíveis. O gerador original passou seis controles isolados de caminhos/exports/layout; a extração dos requisitos reais e a comparação do candidato têm continuação acima. A compatibilidade continua aberta em A0.

A [repetição do repack](capture-a0-repack-extent-hzc2.md) produziu três saídas idênticas por imagem mesmo com mtimes diferentes. A extensão `SignerVer03` é omitida nesse percurso; o rodapé AVB fica fora do hash. Dos 586/3474 bytes alterados, 584/651 ficam dentro do intervalo original. Isso explica o controle reprovado, sem fornecer um packer de payload modificado.

O [caminho candidato IOCC do UFS](lk-ufs-iocc-hzc2.md) agora separa bypass PHY e coerência: a tabela alternativa com consulta1 usa endereço/máscara compatíveis com o FlopKernel. OR preserva bits antigos; consultas distintas podem combinar tabela e máscara. São32 casos originais em QEMU com alvos em RAM e26 testes novos, sem prova de DMA físico.

A [entrada LK e o granule herdado](lk-entry-granule-hzc2.md) foram ensaiados com código original: EL2h desce para EL1h, EL1t é preservado e o TCR fornecido permanece intacto. O getter retorna4/64/16KiB conforme TG0; o perfil4KiB continua condicionado. São24 entradas,48 chamadas do getter em QEMU e14 testes novos.

O [produtor local do magic DVFS](newtime-dmc-magic-hzc2.md) foi confirmado em `0x369a0`: publica `0xabcd1234`, toca a campainha do canal3 e espera limpeza externa. A reprodução corrige a identificação do trecho como EL3 e limita a alegação de escritor único. São22 testes novos, mais14 da referência ACPM/ECT com oito fontes FlopKernel.

A [construção da tradução do pool UFS](lk-pool-mmu-hzc2.md) foi conferida: no perfil EL1/4KiB, as 3043 páginas têm identidade de estágio1 e atributos normais cacheáveis, RW/PXN. O código original gerou as tabelas previstas em seis casos QEMU; 21 testes novos. Granule herdado, estado vivo e coerência DMA continuam separados.

O [pool que abastece o heap UFS](lk-heap-pool-hzc2.md) foi ligado ao provedor de páginas: faixa nominal `[0xe8c1d000,0xe9800000)`, com 3043 páginas. São 28 casos do código original em QEMU, incluindo falha que mantém o host publicado sem buffers; 17 testes novos. Estado físico e identidade DMA continuam pendentes.

A [origem do host e buffers UFS](lk-ufs-host-memory-hzc2.md) está ligada nominalmente ao alocador e às tabelas locais, com 19 testes novos. O cruzamento ampliado com FlopKernel esclarece PRDT em bytes, DMA e seleção de driver UART. Alinhamento e stores de endereços permanecem separados da coerência física.

A [preparação e conclusão UFS do LK](lk-ufs-completion-hzc2.md) agora liga LUN68→0xc4, descritores, polling e publicação do status SCSI. São635 palavras GNU e21 testes novos. Os retornos de espera, OCS, SCSI e autenticação RPMB foram separados; conclusão física e persistência seguem sem observação.

O [registro e transporte RPMB do LK](lk-rpmb-transport-hzc2.md) agora ligam nominalmente `scsirpmb` aos wrappers, callbacks SCSI IN/OUT e entrada UFS. São992 palavras GNU e16 testes novos. Instalação ativa, host, completion e persistência continuam sem observação física.

A [referência FlopKernel Exynos2100](flop-kernel-reference.md) confirma o layout RPMB com probe C do host e acrescenta um leitor offline de frames, com 26 testes novos. Revisão fixada em `4553117`; suporte de fonte para p3s confirmado. Interfaces Linux/monitor/LK e estado do aparelho permanecem separados.

O [backend RPMB dos contadores](lk-rpmb-hzc2.md) está ligado aos pacotes locais, callbacks `scsirpmb` e pedidos seguros de nonce/MAC. A análise confere 1.156 palavras GNU e 16 testes novos; distingue revisões de rollback, contador de escrita e efeitos anteriores aos testes de autenticação. Persistência e implementação segura continuam abertas.

Os [verificadores Samsung chamados pelas partições](lk-samsung-checks-hzc2.md) agora têm papéis separados: seleção/pedido de assinatura ao monitor, comparação de revisão para rollback e política de binário personalizado. São 801 palavras GNU e 16 testes novos. Retornos zero, fallbacks e efeitos de política foram distinguidos da aceitação física de uma Image.

A [conferência de Build-id e os helpers de partições](lk-build-id-partitions-hzc2.md) estão delimitados localmente. O checker compara um prefixo entre caches atribuídos a vbmeta/super; atualização, terminação e valor da política permanecem sem medição. São 1.497 palavras GNU e 14 testes novos, sem execução de firmware Samsung.

O [wrapper AVB e seu chamador](lk-avb-wrapper-hzc2.md) têm os retornos locais delimitados: red conserva um laço antes do epílogo; o retorno normal preserva o resultado do slot e é descartado imediatamente pelo chamador. Pedidos de metadados ao monitor foram identificados. São 847 palavras GNU e 17 testes novos; aceitação física e efeitos dos serviços seguros continuam abertos.

O [verificador vbmeta e caminho RSA](lk-avb-signature-hzc2.md) agora tem resultados separados de cabeçalho, hash e assinatura, com seis combinações SHA/RSA e padding PKCS#1 v1.5 conferidos. São 1.147 palavras GNU e 18 testes novos. A conversão desses resultados para o slot foi delimitada; confiança da chave e autorização final de boot continuam etapas distintas.

O [callback de confiança AVB](lk-avb-key-trust-hzc2.md) foi ligado nominalmente ao pedido de chave `vbmeta` no monitor. O consumidor separa status de I/O e confiança; consulta de desbloqueio e classificação local dos rótulos também foram delimitadas. São 342 palavras GNU e 13 testes novos; aceitação final e igualdade com a chave embutida continuam abertas.

- [Serviços da tabela DMC17 e consumidor](newtime-dmc-table-services-hzc2.md): primeiro resultado/todas as escritas, acumulador ID18, aliases e publicador por entrada0→entrada4; 21 testes.

- [Carregador DMC17 e cauda](newtime-dmc-loader-hzc2.md): comparação sem aborto, linhas por argumentos distintos, publicações e releituras de controle; 20 testes.

- [Callback0, truncamento de índice e DMC17](newtime-domain0-callees-hzc2.md): duas folhas com stores, count0→255, carregador e segundo método por raízes distintas; 20 testes.

- [Helper DVFS e dependências do canal direto](newtime-fast-apply-hzc2.md): quinze entradas, retorno/clear sem agregação de erros e seleção transitiva de domínio0; 20 testes.

- [Canal direto3 e gate DVFS +0](newtime-fast-channel-hzc2.md): evento128/máscara8, dois magics distintos e17 testes; clear0x104 sem barreira demonstrada.
- [Ordem dos handshakes e publicação DMC](newtime-dmc-init-order-hzc2.md): ACK0x108, magic0x10c e entrada tardia BL2; ordem parcial e 13 testes.

- [Produtor BL2 das máscaras e base DMC](newtime-dmc-bl2-producer-hzc2.md): três stores concretas, fonte ECT e concordância condicional de cache/fallback; 13 testes.

- [Escrita DMC por descritor e cache h/g2](newtime-dmc-config-hzc2.md): comando20, store calculada, aliases condicionais e duas origens do cache; 16 testes.

- [DMC método +12 e subcomandos 8/9](newtime-dmc-method12-hzc2.md): cadeia nominal, retornos, polls e correções dos modelos/testes GLM; 78 testes.

- [Setters de política FVP](newtime-policy-writers-hzc2.md): limites, habilitação u32 e recomputação em nova invocação comando6.

- [Conclusão do dispatcher ACPM](newtime-dispatch-completion-hzc2.md): logging, avanço do índice e saída sem agregação de erros.

- [Retornos FVP e cache](newtime-return-planes-hzc2.md): resultado u32, low16 construído e header publicado; nova invocação após falha.

A entrada do projeto é o [README principal](../README.md). Este índice separa implementação, evidências e histórico. Os documentos descrevem testes de software; nenhum registra execução R10 no telefone.

## Implementação e testes atuais

- [Roadmap e estado atual](roadmap.md): evidências, prioridades e critérios separados para diagnóstico físico e R10 em uma CPU.
- [Baseline obrigatório e CI](baseline-validation.md): comando único, ELF novo, host/QEMU, logs, timeout e recusa de skips.
- [s21xnu no p3s](xnu-s21xnu-p3s.md): contrato de hardware S21 Ultra × S21+ (21 iguais, 5 diferentes), perfil de painel para shim/ADT e opções de carga.
- [Wi-Fi BCM4389 no HZC2](s21xnu-wifi-bcm4389-hzc2.md): arquivos do vendor, patches XNU 0149/0150 e simulação da carga do firmware.
- [Passo a passo no aparelho](guia-aparelho-p3s.md): desbloqueio, vbmeta, Fox R13, backup, sonda, volta e primeiro boot do XNU, com Heimdall no Linux Mint.
- [Raiz do iOS sem apagar o Android](s21xnu-raiz-ios-p3s.md): encolher o f2fs da userdata online e gravar a raiz HFS+ no fim da partição, sem mexer na GPT.
- [Sonda cega](s21xnu-sonda-cega-p3s.md): marcas no PMU (INFORM2/INFORM3) lidas no log do S-Boot, depois de a sonda com tela não mostrar nada no aparelho (27/11).
- [S Pen no p3s](s21xnu-spen-p3s.md): Wacom W9020 por revisão de placa, decodificador conferido contra o driver Samsung.
- [XNU no QEMU](xnu-qemu-lab.md): kernel/loader prebuilt, init próprio, execução positiva e controle negativo; [objetivo Android/XNU](dual-boot-strategy.md).
- [Contrato binário XNU](xnu-boot-contract.md): 28 testes de host, layout C independente, captura de boot_args/árvore Apple e recusa da base HZC2 incompleta.
- [Adaptador FDT → recursos Apple](xnu-fdt-adapter.md): 29 testes, projeção HZC2 com proveniência e política de memória sem alocação.
- [Integração EFI do adaptador](xnu-efi-adapter-lab.md): build do loader e primeira integração dos recursos.
- [Memória UEFI no QEMU](xnu-uefi-memory.md): payload/janela reservados, quatro mapas completos, 22 critérios positivos, oito recusas e 22 testes de memória/evidência; 16 testes de recursos reexecutados.
- [Vídeo entregue ao XNU](xnu-video-contract.md): contrato capturado em arm_init, framebuffer reservado, driver observado, controle headless e três recusas.
- [ramfb do HackiOS](xnu-ramfb-audit.md): defeito do prebuilt confirmado por memória/desmontagem, correção na fonte, seis controles e capturas EFI reais.
- [Userland pelo consumidor EFI validado](xnu-guarded-userland.md): perfil explícito em uma CPU, capturas UEFI/boot_args, interface e retorno nativo conferidos.
- [Disco residente](xnu-resident-contract.md): descritor versionado, reservas e papéis md0/md1.
- [Interface pelo loader de referência](hackios-userland-qemu.md): imagens preparadas, checkpoint e ensaio de quatro CPUs.
- [Preparação do userland HackiOS](hackios-userland-host.md): quatro falhas trazidas no relato GLM, seis fixtures de jobs, quatro controles Bash e patch conferido.
- [Trecho final LK HZC2](lk-final-edges.md): grafo estático limitado, callbacks conhecidos, leituras SCTLR_EL1 e fronteira do SMC; 29 testes de host.
- [Diagnóstico de entrada EL1/EL2](entry-diagnostic.md): Image independente, registro de estado e 12 casos QEMU no teste padrão; leitor de símbolos corrigido para cabeçalhos traduzidos, com cinco regressões no CI.
- [A0: cópia truncada e delta da Image](capture-a0-copy-image-delta-hzc2.md): prefixo de 25 MiB confirmado, destino relido e deltas de arquivo/runtime decompostos por PE.
- [A0: dimensão da Image e ramdisks reais](capture-a0-payload-sizes-hzc2.md): perfis como preservados/strip-debug, compressão controlada e limite de igualdade exata.
- [A0: contêiner offline com geometria fixa](capture-a0-container-hzc2.md): preservação das regiões opacas, controles RSA/hash e conferência AOSP com chave de laboratório; sem aceitação Samsung.
- [A0: build completo alinhado e auditoria](capture-a0-aligned-full-hzc2.md): 276 módulos conferidos por etapa, 274 selecionados sem lacunas de versão e proposta de conjunto coerente.
- [A0: etapas LTO e correção candidata](capture-a0-module-stages-hzc2.md): diferença de imports reproduzida, snapshots conservados e 37 versões no módulo isolado corrigido.
- [A0: helpers de pilha e modpost](capture-a0-stack-versions-hzc2.md): usos reais de SSP, geração nativa de 37 registros e fronteira da causa ainda não medida.
- [A0: proposta e política de módulos](capture-a0-module-policy-hzc2.md): conjuntos de 274, metadados/fornecedores, vermagic e duas lacunas de versão permitidas com aviso.
- [A0: build completo e rastro de CRCs](capture-a0-crc-trace-hzc2.md): vmlinux/276 módulos, 2763 requisitos stock cobertos e limites da amostragem.
- [A0: fonte e integridade stock HZC2](capture-a0-hzc2.md): pins Samsung/Clang, IKCONFIG, round-trip Magisk reprovado por AVB e controle de inventário sem alterações.
- [Contrato do diagnóstico Samsung](samsung-diagnostic-contract.md): matriz de carga/recuperação, condições pendentes e leitor offline de registros/capturas QEMU.
- [Perfis de dump e encaminhamento RDX](lk-dump-export-hzc2.md): quatro regiões fixas, descritores dinâmicos e envio nominal; disponibilidade e retenção ainda pendentes.
- [Origem da memória RDX e conclusão para a sonda](lk-rdx-memory-origin-hzc2.md): produtor `0xee370`, bancos de 16 bytes agrupados em pares, cobertura nominal da janela candidata e binding DWC3; a sonda atual não retorna cooperativamente ao LK.
- [Continuação de retorno da Image no LK](lk-payload-return-hzc2.md): epílogos, wrapper `sbl_boot` e saída da thread; retorno nominal descarta o valor da Image e não transfere diretamente ao RDX nos blocos selecionados.
- [Panic e recuperação de contexto](lk-panic-recovery-hzc2.md): parada local ou ERET para contexto salvo; aquisição RDX não demonstrada.

- [R10 em uma CPU](r10-single-cpu.md): entrada, exceções, GIC e timer.
- [FDT e política de memória](fdt-resources.md).
- [Formato S21R10](payload-format.md): empacotador e validação.
- [Carregador EL2 no QEMU](qemu-el2-loader.md): materialização, main real e recusas.
- [Validação anterior](validation-2026-10-20.md) e [revisão histórica de 21/10](repository-review-2026-10-21.md).

- [Revisão atual do projeto e próximos passos](repository-review-2026-10-25.md): baseline rerodado, cobertura condicionada ao ELF, CI e prioridade do diagnóstico observável.

## Evidências do aparelho e fontes externas

- [Download USB e PIT observados](download-pit-observation-hzc2.md): sessão Heimdall concluída no Mint, 48 entradas e destinos boot/vendor_boot/recovery identificados; sem carga própria ou aquisição de RAM.
- [Transição de estado LK e pedido de wipe](lk-device-state-switch-hzc2.md): 238 palavras GNU, literal completa e chamada de armazenamento antes do setter; [links Android e geometria negada](runtime-collection.md#links-de-armazenamento-e-sete-leituras-negadas--2026-10-30), sem executar transição.

- [ASV/GEN, n e W19](newtime-asv-gen-hzc2.md): GEN após dois u32, n=13, caminho habilitado candidato, subkeys e pedidos SMC corrigidos; posições e condições de preservação.
- [Gate ECT, retorno e reserva corrigida](newtime-ect-gate-hzc2.md): testes X64/W32, SMC opacos, assinatura atual, continuidade condicional e descritor16 antes do incremento total+4.

- [Slot 38 e máscara da coluna 13](newtime-slot38-hzc2.md): folha de 13 palavras, dois produtores nominais do ponteiro, máscara comum e cinco caminhos u8 condicionais; efeito de um byte e aliases abertos.
- [Buffer do slot38 e restauração](newtime-slot38-buffers-hzc2.md): colunas 6/7, 88 perfis completos, janelas delimitadas e seis cópias; restauração condicional, sem excluir efeitos do método +56.
- [Método +56, fila e resposta](newtime-method56-hzc2.md): binding nominal até comando6, palavra runtime low24, publicação/espera e limites da restauração; GNU207/14/107 e 32 testes.
- [Comando6: ACPM, FVP e DVFS](newtime-command6-hzc2.md): canal1 e pares de filas, receptor FVP, serviço plugin7 e projeção do header; 25 testes e GNU814/932/112/10/96.
- [Valor efetivo FVP](newtime-fvp-effective-hzc2.md): máximo unsigned, limite posterior, indicadores anteriores ao limite, releitura e retorno sem rollback local; 28 testes e4608 fixtures sobre palavras Thumb cruas.
- [Receptor DVFS e auditoria GLM](newtime-dvfs-receiver-hzc2.md): modo0/callback, primeira falha não agregada, dados vivos do init, limiar sem recusa e broadcast exclusivo; 28 regressões próprias e47 externas reproduzidas com limites.

- [Hardware](../EXYNOS2100_HARDWARE.md) e [firmware stock HZC2](stock-firmware-hzc2.md).
- [Fontes Samsung e READMEs recebidos](samsung-reference.md).
- [Kernel público xfwdrev/rebased-11](xfwdrev-kernel-reference.md): revisão fixada, comparação de fontes, três compilações DTS e dois overlays no host; sem build completo ou observação física.
- [Menções BL2 e consumidores no kernel](bl2-kernel-consumers-hzc2.md): registro DRAM em 0x02073600, constante comum ao BL2, bootstat e gate CHIPID; sem valores runtime.
- [NEWTIME e argumentos bootstat](boot-metadata-hzc2.md): callback nominal, ponteiro mutável/alias condicional do registro DRAM e literal 100 no campo BL1; GNU de 156 palavras, sem medições físicas.
- [Publicação ACPM e NEWTIME](acpm-handshake-hzc2.md): produtor Thumb de 0x38e00, confirmação zero e comparação DRAM no payload; DTS fixado, GNU AArch64/Thumb e aliases/preservação condicionais.
- [ECT/NEWTIME e primeira escrita](newtime-ect-hzc2.md): 57 descritores, 22 seletores incluindo 0xcafe, parser/prefixo originais em 56 casos QEMU; 80 testes e GNU de 353 palavras, sem estado físico.
- [Registro NEWTIME e erros posteriores](newtime-record-hzc2.md): layout de 0x2400 bytes, gate reamostrado, alocador e erro 4 sem rollback; 11264 combinações no modelo, 196 casos QEMU com ramos explícitos e seis da folha do alocador. Sem amostras MMIO ou registro físico.
- [Erro NEWTIME, dump e depuração](newtime-error-hzc2.md): flags em +0x24, dump de 104 palavras e console nominal; 26 casos do dump/14 do fragmento de flags no QEMU, 101 testes e GNU de 662 palavras. Efeitos completos e estado físico abertos.
- [Empacotamento da geometria após o marcador](bl2-geometry-packing-hzc2.md): quatro slots zerados/reconstruídos, extensão 0x31 e modos do slot 0/3; 100 cenários QEMU com retornos fornecidos mais 100 execuções da folha, 111 testes e GNU de 386 palavras. Sem respostas físicas.
- [Segunda publicação da geometria](bl2-geometry-publication-hzc2.md): slot → wrapper → ponteiro R, cópia fixa e duas amostras distintas; 160 cenários QEMU com MMU sintética e chamadas originais, 119 testes e GNU de 464 palavras. Sem alias ou registro físico observado.
- [DRAM observada no bugreport HZC2](dram-observed-hzc2.md): Samsung/D1Z, 12GB e assinatura B; campos distintos da igualdade usada no driver, extrator com lista de permissão e seis casos dos getters LK.
- [Colunas 1 e 12 da NEWTIME](newtime-columns-hzc2.md): chaves de subtabelas, leitores estáticos e quatro execuções contínuas com parada antes do gate, sem respostas MMIO; parâmetros físicos ainda abertos.
- [Transportes da célula NEWTIME](newtime-transports-hzc2.md): sete cópias fixas sem interseção, 47 referências parametrizadas e três origens examinadas; despacho/X0 abertos.
- [Argumentos das cópias NEWTIME](newtime-copy-arguments-hzc2.md): 47 referências revisadas, wrappers e índices assinados; ponteiros de canal/metadados ainda abertos, sem transporte comprovado da célula.
- [Origem dos canais NEWTIME](newtime-channel-origins-hzc2.md): escritor concreto das quatro bases, chamada nominal via slot 18 e descritores de registro/recuperação; preservação e metadados reais continuam abertos.
- [Slot 20 e origem de X5](newtime-slot20-hzc2.md): nove chamadas nominais, sete X5 zero e duas com buffer calculado de 64 bytes; novas buscas limitadas não resolvem o slot 47.
- [MARGIN e filtro dos consumidores](newtime-margin-hzc2.md): duas matrizes de 13×12, publicação do handle e tabela de nomes corrigida; tags 255 pulam a store em Q no caminho preservado.
- [Resultado secundário de 0x1a804](newtime-secondary-result-hzc2.md): identidade Q=B nos caminhos rápidos, metadados u16 e interação das stores de correção.
- [Chamada MIF e bins NEWTIME](newtime-mif-bins-hzc2.md): tabela de 13 limiares, X0/X1 na chamada e contrato de saída corrigido após auditoria dos anexos.
- [Continuação comum NEWTIME](newtime-common-continuation-hzc2.md): 227 PCs, sete chamadas e layout de palavras/bytes; bases e efeitos numéricos ainda condicionais.
- [Dois switches e entradas relativas](newtime-jump-tables-hzc2.md): arrays em 0x30108/0x30130, 25 entradas e 16 destinos distintos; continuação comum e callbacks preservados como fronteiras.
- [Auditoria do slot 47](newtime-slot47-hzc2.md): candidatos de outra base descartados, cobertura LDR/LDP e semântica de X0 zero; origem verdadeira ainda aberta.
- [Binding NEWTIME até a SMC](newtime-smc-binding-hzc2.md): inicializador concreto, método +72 e endereços candidatos pela convenção pública SFR_W; sem chamada ao monitor.
- [Recargas e bindings NEWTIME](newtime-reloads-hzc2.md): outro leitor da coluna 1, 15 envios indiretos, escritores de 0x31998 e bases MMIO mutáveis; GNU324, sem nova execução.
- [Plano NEWTIME consolidado](newtime-plan-consolidated-hzc2.md): referência atual após substituição das seções 2.8–2.13 do plano recebido, PCs de despacho precisos, pendências e limite de execução preservado.
- [Consumidores NEWTIME e vddcal](newtime-consumers-hzc2.md): leitor da coluna 12, escritor de 0x31c30, fluxo 108→162 bytes, slots nominais e limites do diretório vddcal; análise estática, GNU1171 e 53 testes.
- [Proveniência dos binários grandes](binary-provenance.md): 17 arquivos de pelo menos 5 MiB, hashes/blobs, matches de .deb locais e digest de asset oficial; limites de autenticação explícitos.
- [DTS enviados e recompilação HZC2](dts-source-roundtrip.md): patch de três listas de CPUs, identidade binária da base stock e limites dos overlays genérico/P3S.
- [Proton: fonte](proton-reference.md), [binários](proton-binary.md) e [contrato do carregador Samsung](loader-contract.md).
- [Referência TWRP](twrp-reference.md) e [limites da coleta Shizuku](runtime-collection.md).
- [HackiOS/XNU](hackios-xnu-reference.md): possibilidades de laboratório Darwin, contratos distintos, exercício do gerador com HZC2 e dependências do port Exynos.

## Histórico e decisões

- [Integração dos PRs](../PR_INTEGRATION.md).
- [Revisão do branch kilo](branch-packer-review.md): por que seu packer e as alegações de SMP não devem substituir a main.
- [Worklog](../worklog.md): registro cronológico, não guia de execução atual.
- [Notas arquivadas](archive/exynos2100-notes-legacy.md): hipóteses antigas preservadas.

## Organização dos diretórios

| Diretório | Finalidade |
|---|---|
| `r8/` | Código R8/R9/R10, Makefile e fixtures/testes C/assembly |
| `lab/xnu/` | Init Darwin, codecs/validação, adaptador de recursos FDT e patch externo auditado; kernel/loader e UEFI externos |
| `shim/` | Shim legado em quarentena e componentes atuais do contêiner; consultar os documentos antes de executar |
| `scripts/` | Testes, bootstrap, inspeção e ferramentas históricas; [catálogo](../scripts/README.md) |
| `tools/` | Empacotador e toolchain/QEMU local; binários grandes preexistentes |
| `samsung_kernel/` | Recorte de referência, **não** árvore compilável completa; [escopo](../samsung_kernel/README.md) |
| `docs/archive/` | Documentação superada conservada para rastreabilidade |

`build/`, logs e caches Python são gerados e ignorados. Não adicionar dumps privados, pacotes firmware ou novos toolchains para documentar uma análise: registrar origem, tamanho e hash. A remoção dos binários já versionados exigiria planejar a distribuição offline; não foi feita nesta organização.

## BL HZC2 recebido

[Inventário, integridade e primeira análise do salto para o kernel](bootloader-hzc2.md). O pacote BL solicitado já foi recebido e analisado; não há novo arquivo necessário para continuar a análise estática. Atualização: PR #4 posteriormente criado, revisado e encerrado como substituído pela main. A análise do BL agora rastreia a origem do deslocamento do kernel e a construção dinâmica de nós RAM.

- [Splits do sboot HZC2 e entrada LK em EL1](sboot-layout-hzc2.md): validação do detector, inspeção reproduzível e revisão do relatório externo atualizado.

- [Fronteira do prefixo EPBL](epbl-frontier-hzc2.md): grafo de 1182 instruções, 13 saídas pendentes, segundo produtor de VBAR e referência SSS delimitada; 36 testes de host, sem ligação runtime dos vetores.

- [Buffers e protocolo MMIO EPBL](epbl-protocol-hzc2.md): 48 bytes → material 32/IV 16, resultado comparado de 32 bytes, entrada DMA candidata e status/polling; 69 testes e conferência GNU de 177 acessos. Sem plaintext ou ligação dos handlers.

- [Proveniência HASH e diferenças entre referências](epbl-hash-provenance-hzc2.md): dez offsets ACE/Fireplace corroborados, contador baixo/alto corrigido e modo 0x19 não implementado no emulador Exynos9830; 83 testes, sem atribuir algoritmo HZC2.

- [Preparação EPBL e dispatcher parcial](epbl-preparation-hzc2.md): pedido in-place/MMIO, normalização dos IDs, guarda e duas tabelas; entrada vetorial/handlers ainda abertos; 34 testes de host.

- [Estado anterior do descritor BL2](descriptor-provenance-hzc2.md): sete cópias fixas sem interseção, duplicata com campos ainda desconhecidos e distinção do limite LK; 40 testes, sem inicialização demonstrada.

- [Origem do modo e descritor BL2](bl2-service-chain-hzc2.md): retorno X2, seletor W, campos herdados do pedido -0xe6 e referências iniciais das tabelas; 38 testes de host, sem serviço seguro executado.

- [Preparação do monitor e mutações da lista LK](monitor-preparation-hzc2.md): argumentos BL2 -0xe7, segundo objeto condicionado, saltos B/BL e consulta de metadados; serviços seguros e lista viva continuam abertos.

- [Console LK e handoff final HZC2](lk-console-handoff.md): caminho de saída e pista de base 0x10540000.

- [Cache/MMU e trecho final do LK](lk-cache-handoff.md): helper restrito ao EL atual, operandos set/way e argumentos finais condicionais; 352 cenários com acessos de sistema substituídos, sem coerência física comprovada.

- [Roteamento UART, jig e coleta somente de leitura](uart-routing.md).

- [Log em memória LK/debug-snapshot](lk-memory-log.md): cursor, preservação pelo kernel e leitor offline.

- [Coleta limitada de logs pelo rish](boot-log-collection.md): interfaces de snapshot, metadados e limites.

- [Cópia da Image e destino de salto no LK](lk-kernel-copy.md): contexto e caminhos Android v2/v3.

- [Modelo offline LK v3](lk-v3-layout.md): kernel, ramdisks concatenados, extensão Image e região DTB, com testes de host.

- [Pipeline DTB/DTBO/DPM](lk-dtb-pipeline.md): ponteiro vendor ligado ao buffer do kernel, seletor por revisão e oito candidatos de host.

- [Escritas dinâmicas no FDT](lk-dynamic-fdt.md): initrd ligado às cópias, checagem parcial de chosen, reservas condicionais e origem do tamanho de RAM.

- [Construtor de bancos RAM no LK](lk-memory-bank-constructor.md): nove entradas explícitas, chamadas ao escritor e blocos altos de 512 MiB; 268 cenários Unicorn e 44 testes de host, sem valores reais ou FDT final.

- [Produtor do tamanho de RAM no BL2](bl2-ram-size-hzc2.md): escrita em `0x02038848`, callbacks nominais e folha de geometria; 66 execuções isoladas QEMU, 34 testes e GNU de 300 palavras, sem capacidade real ou mapa final.

- [Consulta da geometria no BL2](bl2-geometry-query-hzc2.md): callbacks nominais até MMIO, campos de dois/sete bits e cinco bases; 48 testes e GNU de 82 palavras/12 ponteiros, com respostas e bindings físicos ainda desconhecidos.

- [Reescrita das bases da consulta BL2](bl2-query-base-rewrite-hzc2.md): cinco u64 condicionados a um nibble de registrador, com preservação do estado no ramo sem escrita; 58 testes e reconstrução GNU de cinco stores, sem configuração ativa presumida.

- [Registro anterior da geometria BL2](bl2-geometry-record-hzc2.md): duas recargas de `0x02073600`, marcador e cópias/restaurações condicionais; 70 testes e GNU de 148 palavras, mantendo desconhecidos os bytes e os demais slots.

- [uH earlymem e Harx soc_info](el2-earlymem-hzc2.md): handler do HVC ligado ao LK, efeitos de alocação e relatório offline vinculado aos três hashes HZC2.

- [Intervalos LK → uH](lk-uh-range-registration.md): percurso dos nós memory do FDT, primeira tupla de reg, comando 2 e checagem offline dos argumentos.

- [Intervalo Harx no construtor de RAM](lk-harx-memory-gap.md): retornos constantes do serviço OEM, condição do LK e dependências ainda abertas.

- [Log Harx e coleta bloqueada](harx-log-observation.md): fonte/configuração/DTB cruzados; atributo presente, UNREADABLE no shell e nenhuma página capturada.

- [SEC_PGTBL e LDFW](sec-pgtbl-hzc2.md): seis registros, cifragem DRM, entrega -0x500 e 52 status na fonte; contratos distintos de carga/consulta/proteção. Chamador conferido em 248 cenários Unicorn, provedor ainda sem código em claro.

- [Kernel Exynos-2100/universal2100](exynos-2100-reference.md): comparação fixada por commit, aproveitamento e limites.

- [UART0 no intervalo BL2 HZC2](bl2-uart-hzc2.md): pinmux compatível, chamadas diretas e configuração nominal.

- [Clocks UART0 entre BL2 e LK](uart-clock-stages.md): tabelas PERIC0, wrapper principal e divisor.

- [Gates e QCH UART0](uart-gates.md): sincronizador de reset, IPCLK/PCLK, campos CAL e limites da busca estática.

- [Arquivo TZAR e fronteira criptográfica HZC2](tzar-crypto-hzc2.md): 44 registros descomprimidos e identificados, tradução de seletores e percursos EVP/dispositivo separados. Quinze testes e conferência GNU de 15 símbolos/127 instruções/34 destinos; não identifica o modo EPBL `0x19`.

- [Ligação ioctl e fronteira SVC do TEEGRIS](teegris-ioctl-boundary-hzc2.md): calls/PLT/GOT/relocação e versão requerida conferidos até libtzsl; X7=15/SVC #0, limites de erro e retorno. Trinta testes, metadados GNU e 24 instruções/quatro destinos; handler e dispositivo ainda pendentes.

- [Envelope BiEn e candidatos TZSW HZC2](tzsw-bien-hzc2.md): região candidata de 641264 bytes, quatro fontes fixadas e um ensaio negativo reproduzido por duas implementações AES. Quinze testes; candidato inválido retorna exit 1, sem salvar firmware/plaintext ou aceitar digest substituído.

- [Configuração LK após a cópia](lk-postcopy-policy-hzc2.md): CP debug, informações ao monitor e proteção nominal de fingerprint; aceitação da Image permanece aberta.

- [Origem do bitmap de política LK](lk-policy-bitmap-hzc2.md): transporte nominal de 32 bytes do contexto de token às consultas CP/fingerprint; valores reais desconhecidos.

- [Escritor dos bits de modo do token](lk-token-modes-hzc2.md): comando 21, lista limitada e acumulação OR; erros locais não demonstram publicação global.

- [Boot HZC2 observado no bugreport](bugreport-boot-hzc2.md): intervalos SEC_DRAM/SEC_PGTBL/Harx, ramo de prefixo do token e cenário condicional de bancos; extrato por lista de permissão.

- [Banco zero no editor FDT HZC2](lk-zero-bank-editor-hzc2.md): código original aceita reg de tamanho zero em fixture; edições parciais e retorno final que pode ocultar falha de reg, com 16 casos QEMU.

- [Alteração PSCI no FDT pelo LK](lk-psci-final-edit-hzc2.md): edição condicional smc→hvc, mensagem observada no boot e 24 casos QEMU; método da base estática não é o método final certificado.

- [Observação NEWTIME no gate](newtime-gate-observation-scope-hzc2.md): snapshots no runner com preflight preservado; ponteiro e scratch ff inalterados, predição de scratch zero refutada, sem execução após o gate.
