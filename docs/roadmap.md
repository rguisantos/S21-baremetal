# Roadmap e estado do S21-baremetal

O [passo a passo no aparelho](guia-aparelho-p3s.md) cobre desbloqueio, vbmeta, Fox R13, sonda e XNU, com Heimdall no Linux Mint. A [S Pen](s21xnu-spen-p3s.md) (Wacom W9020 em hsi2c_9 no r22 de varejo) tem o decodificador de pacotes conferido contra o driver Samsung; o driver XNU e o HID de caneta faltam. O contrato de placas no r22 é igual ao do r17. O [Wi-Fi BCM4389 C1 no HZC2](s21xnu-wifi-bcm4389-hzc2.md) tem firmware, NVRAM e CLM identificados no Android de referência. A preparação da NVRAM foi corrigida no host. O [patch XNU 0149](s21xnu-wifi-bcm4389-hzc2.md#enumeração-no-xnu-patch-0149) aceita o endpoint 14e4:4441, lê o chipid e para antes do driver do BCM4375; e o [0150](s21xnu-wifi-bcm4389-hzc2.md#firmware-no-bcm4389-patch-0150) carrega o firmware pelo caminho ARM CA7 do driver Samsung; ambos verificados no host e compilados no fork, não executados no aparelho. **Atualização (01/12):** no aparelho, o firmware sobe, o scan lista as redes e o join associa (kits 18 a 27, patches 0153 a 0162). No kit 28 (0163, 511 buffers de recepção, como o bcmdhd) o host recebeu o primeiro quadro, a mensagem 1 do handshake WPA2, e respondeu a mensagem 2; em seguida o firmware travou (`TRAP 4`, escrita no endereço 0). Os kits 29 (0164, prioridade do EAPOL) e 30 (0166, endereço do AP e buffer de trap) repetiram o trap, e as duas hipóteses foram descartadas; o kit 30 trouxe os dados estendidos do trap (registradores, pilha, código 1). **Atualização (02/12):** o trap era uma parada proposital do firmware, que espera os quadros já convertidos pelo host para 802.3 + LLC/SNAP (`host_sfhllc`, como faz o bcmdhd). Com o 0168 (kit 32) o handshake fecha, o link sobe e o Safari abre sites com a hora acertada à mão. O 0169 lê o RTC do PMIC no boot para a hora vir certa (a testar no kit 33). Pendências: a senha da rede não fica salva, as páginas aparecem em branco e a tela de Wi-Fi demora; detalhes no [worklog](../worklog.md) e a [evidência para o tracker](references/tracker-s21u-20261202-wifi.md).

**Estado atual (27/11): caminho XNU no S21 Ultra.** O port público s21xnu (XNU iOS 16 no S21+, mesmo Exynos 2100) foi adaptado ao p3s em [s21xnu no p3s](xnu-s21xnu-p3s.md): [contrato de hardware](xnu-s21xnu-p3s.md#resultado-21-itens-iguais-5-diferentes) com 21 itens iguais e 5 diferentes (painel 1440x3200, Wi-Fi BCM4389); [carga direta pelo S-Boot](xnu-s21xnu-p3s.md#carga-direta-pelo-s-boot-2611) sem Linux, com 7 bytes de padding exigidos pelo ramdisk vendor ímpar e handoff 57/57 no QEMU; [patches XNU 0146/0147](xnu-s21xnu-p3s.md#toque-e-tela-no-p3s-patches-xnu-0146-e-0147-2611) para toque e tela e [0148](xnu-s21xnu-p3s.md#escala-para-ocupar-o-painel-patch-xnu-0148-2611) para ocupar a largura do painel; [rodapé AVB de laboratório](xnu-s21xnu-p3s.md#rodapé-avb-de-laboratório-2611), [alternância Android ↔ XNU](xnu-s21xnu-p3s.md#alternar-android-e-s21xnu-sem-odin-2611) e [sonda que mostra o handoff na tela](xnu-s21xnu-p3s.md#sonda-que-fotografa-o-handoff-2611), reunidos no [kit do primeiro boot](xnu-s21xnu-p3s.md#kit-do-primeiro-boot-2611). O [kit do segundo boot](xnu-s21xnu-p3s.md#kit-do-segundo-boot-o-xnu-pelo-s-boot-2711) monta o boot.img do XNU do fork pelo S-Boot, com raiz em sobreposição de RAM.  **Primeiro teste no aparelho (27/11):** desbloqueio OEM, vbmeta desativado e Fox R13 funcionaram pelo Heimdall; o [backup e a sessão](references/aparelho-p3s-20261127.json) estão registrados. A sonda com tela deixou o logo da Samsung por mais de 2 min, sem tela vermelha e sem reinício; a [sonda cega](s21xnu-sonda-cega-p3s.md) grava marcas no PMU, que se leem no log do S-Boot pela Fox, e é o próximo teste.

No HZC2, os 274 módulos do ramdisk e os [dois módulos da partição vendor](a0-vendor-modules-hzc2.md) cobrem todos os 276 nomes observados no aparelho. O [leitor de bugreport](a0-runtime-identity-hzc2.md) identifica o banner Samsung nessa captura. A carga do candidato segue pendente.

A [comparação com a MonsterROM](a0-monsterrom-hzc2.md) confirmou os campos de vendor_boot no original e em B, a igualdade de .text em dois pares de módulos e a configuração embutida no vmlinux alinhado. O bugreport HZC2 original lista os dois módulos carregados. A execução e a aceitação do candidato A0 seguem em aberto.

A [reprodução do resolvedor em host](a0-modprobe-host-replay-hzc2.md) executou uma referência AOSP fixada com controles stock e backend simulado: 274 módulos únicos, duas tentativas equivalentes a EEXIST e todas as 3654 dependências antes dos consumidores. Dois controles de falha recusaram a lista. A softdep memory_group_manager não está no conjunto; sua opcionalidade no resolvedor não prova funcionamento da GPU. Sem execução Samsung ou equivalência runtime; A0 aberto.

O [init stock e seu resolvedor de módulos](a0-init-module-loader-hzc2.md) foram identificados no boot enviado: FirstStageMain chega a LoadListedModules, LoadWithAliases e InsmodWithDeps antes de Insmod. As 151 relações fora da lista literal não demonstram falha de carga; a implementação resolve dependências e o percurso selecionado é reverso. São bindings estáticos do ELF fixado, sem execução ou aprovação runtime; A0 aberto.

A [verificação do vendor_boot stock](capture-a0-stock-load-validation-hzc2.md) conferiu o arquivo enviado contra os pins HZC2 e aprovou os arquivos reais de carga: 274 módulos, 569 dependências declaradas e 3654 arestas em modules.dep, sem ausências ou ciclos. Há 151 relações fora da ordem literal de modules.load; resolver dependências é distinto de insmod sequencial. O loader userspace continua pendente; A0 aberto.

A [verificação da carga de módulos](capture-a0-module-load-plan-hzc2.md) confirma que o inventário fixado dos 274 módulos tem 569 dependências declaradas, todas resolvidas e sem ciclos. O novo verificador gera uma ordem proposta e pode confrontar modules.load/modules.dep do vendor_boot stock. Esses arquivos não estão neste ambiente: sua validação e o comportamento do loader permanecem pendentes. PRs #89–#91 integrados; A0 aberto.

O [caminho de leitura do vbmeta HZC2](lk-vbmeta-load-hzc2.md) liga a entrada selecionada ao callback +24, à normalização VBMETA e à busca na tabela de partições em memória. O fallback para o footer de boot exige retorno 3 da leitura inicial e predicados locais específicos; strings VBMETA_SAMSUNG/SYSTEM não demonstram seleção alternativa. São 25 testes novos, 48 regressões AVB e baseline 9/9. Isso delimita a rota estática, sem provar bytes instalados, leitura física ou confiança. Validação offline continuada; PR #91 aberto, main preservada e nenhuma ação no aparelho.

A [comparação do pai candidato com stock e B](capture-a0-parent-hzc2.md) recuperou o vbmeta do BL HZC2 e completou os controles positivos: boot/vendor_boot stock passam os hashes diretos, enquanto os dois protótipos B divergem. RSA AVB confere com a chave embutida por dois métodos; isso não identifica o pai instalado nem estabelece confiança Samsung ou valida SignerVer03. São 32 testes novos, 378 A0 aprovados e baseline 9/9. O bundle B original e os 30 resultados observados de cópia permanecem preservados; anterioridade do pré-registro não verificável no remoto. A0 aberto, A1 não iniciado, main preservada e nenhuma ação no aparelho.

A [execução anterior do plano A0](capture-a0-execucao-hzc2.md) registrou a saída documental não identificada da Image e calculou três opções de pacote para decisão do usuário. O runner de dimensionamento agora vincula objcopy/strip a 275 entradas seladas e verifica buffers antes de emitir CPIO e reler gzip; a execução real manteve todos os hashes medidos. Uma cópia real de dhd cortada em 35 MiB foi recusada e preservada, sem escritor identificado. Aceitação Samsung e KMI/runtime seguem bloqueados; nenhuma opção foi adotada e A1 não começou.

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

A [origem do host/buffers UFS](lk-ufs-host-memory-hzc2.md) agora liga alocação, publicação, configuração e programação de bases. A [leitura ampliada do FlopKernel](flop-ufs-dma-reference.md) esclarece granularidade PRDT, DMA/IOCC e driver UART. O backend/pool e a construção de tradução têm continuação acima; granule herdado, coerência DMA, produtor da configuração e gates RPMB seguem abertos.

A [conclusão UFS local](lk-ufs-completion-hzc2.md) liga descritores, espera e origem do byte SCSI ao consumidor RPMB. LUN68→0xc4 conferida; OCS zero e status SCSI permanecem planos separados. A origem do host/buffers tem continuação acima; backend/atributos, posse/coerência e gates RPMB, serviço seguro e persistência física continuam abertos.

A [ligação nominal scsirpmb→SCSI→UFS](lk-rpmb-transport-hzc2.md) foi fechada no caminho selecionado, incluindo registro, métodos e classificador de status. Descritores/espera/resposta e origem nominal do host/índice têm continuação acima; gates, instalação ativa e persistência continuam abertos.

O [FlopKernel Exynos2100](flop-kernel-reference.md) foi conferido em revisão fixa: há fontes p3s e layout RPMB compatível com a interpretação local do LK. Entregues leitor offline e probe C, com26 testes. O transporte Linux via WSM/IRQ permanece distinto; os callbacks do LK têm continuação acima e a implementação segura segue aberta.

O [backend dos contadores](lk-rpmb-hzc2.md) chega a `scsirpmb` e aos pedidos seguros `0xc2001018`/`0xc200101c`. Ordem de dados/resultados e limites de autenticação estão delimitados localmente; retorno zero não prova persistência. Registro/destinos têm continuação acima; origem dos gates, completion e fonte validada do serviço seguro permanecem abertas.

Os [verificadores Samsung](lk-samsung-checks-hzc2.md) estão delimitados localmente: seleção/pedido ao monitor 0xffffffffffffff10, revisão para rollback e efeitos de política custom. O zero local inclui skip/fallback e não prova aceitação física. O backend tem continuação acima; implementação segura, persistência, predicados vivos de política e fornecedor da chave AVB permanecem abertos; contratos físicos de carga/memória/captura continuam pendentes.

A [conferência de Build-id e os helpers de partições](lk-build-id-partitions-hzc2.md) estão delimitados localmente: comparação de prefixo, cache vbmeta/super, palavra de política e caminhos com efeitos de estado. Retorno zero não certifica leitura nova ou aceitação física. Os verificadores têm continuação acima; origem da política 0xaaa70c, preservação dos caches e fornecedor seguro da chave seguem abertos.

O [wrapper AVB e seu chamador](lk-avb-wrapper-hzc2.md) têm corpo local e retornos delimitados: red nominal leva a laço; retorno normal é o resultado do slot, descartado no chamador. Isso não estabelece bypass ou carga física. A conferência de Build-id e os corpos locais de partições têm continuação acima; origem da continuação tolerada e fornecedor seguro da chave seguem abertos; contratos físicos de carga/memória/captura continuam pendentes.

O [verificador vbmeta](lk-avb-signature-hzc2.md) distingue cabeçalho, hash e assinatura RSA; tabelas de algoritmos e conversão para erros do slot conferidas. Sucesso criptográfico permanece separado da confiança na chave. O wrapper tem continuação na análise acima; origem da continuação tolerada e fornecedor seguro da chave seguem abertos. Carga, memória e captura do diagnóstico físico continuam pendentes.

O [callback AVB de confiança](lk-avb-key-trust-hzc2.md) está ligado nominalmente ao pedido `vbmeta` por SMC, com status de I/O separado do byte de confiança. Tabela AvbOps, consulta de desbloqueio e classificação local green/yellow/orange/red conferidas. A [chave embutida](lk-embedded-avb-key-hzc2.md) permanece distinta até prova de igualdade com a fornecida pelo monitor. O verificador criptográfico tem continuação na análise acima; o wrapper está delimitado na continuação acima; aparelho de uso pessoal permanece fora dos ensaios.

Os [serviços da tabela DMC17](newtime-dmc-table-services-hzc2.md) foram delimitados: leitura do primeiro ID, escrita em todas as duplicatas e consumidor separado por método+100→0x615ec. Esse publicador faz quatro stores e retorna0 sem ACK local. Próximo: ID30/leitor0x61c70 e aplicação real da tabela em relação à cauda; restante de0x5a2b8 segue aberto; um produtor local de0xabcd1234 foi delimitado na continuação acima, sem prova de unicidade global.

O [carregador DMC17 e cauda](newtime-dmc-loader-hzc2.md) têm seus corpos locais delimitados. O teste de tamanho não aborta; publicações precedem a cauda, que relê controles e pode editar descritores/chamar serviços. Alcançabilidade, valores vivos e ordem física seguem abertos.

A [continuação do callback0](newtime-domain0-callees-hzc2.md) fecha as duas folhas0x59e34/0x5a004, delimita count0→índice255 e liga o modo2 ao DMC17→carregador0x647ac→método0x65124, sob gates/bindings preservados.

O [helper do canal direto](newtime-fast-apply-hzc2.md) percorre1–7/11–18, despacha dependências sem os skips externos e termina com clear/retorno0 sem agregar erros dos callees. O clear AP0x15900104 continua sem ligação a uma barreira DMC; não foi demonstrada liberação de DMC8/9 pelo canal direto.

A [rota direta do canal3](newtime-fast-channel-hzc2.md) chega ao método +0 DVFS. Seu gate compara0xa590010c com0xabcd1234, diferente do0x1234abcd de init7; o trecho local não lê0x104.

A [ordem selecionada BL2/ACPM](newtime-dmc-init-order-hzc2.md) mostra o ACK0x108 antes da entrada tardia de publicação das máscaras. O magic0x10c marca outra etapa; init9 e as stores tardias seguem sem ordem demonstrada.

A [ponte BL2→DMC](newtime-dmc-bl2-producer-hzc2.md) identifica os produtores de AP0x02073660/64/68 e o diretório NEWTIME correspondente ao core. Os valores condicionais vêm das tabelas0x81/82/83 e0xa1. Próximo: ordem/alcançabilidade real e alias, mantendo as origens físicas em aberto.

A [continuação DMC de configuração](newtime-dmc-config-hzc2.md) liga comando20 a uma store por descritor e demonstra a base alternativa do cache h/g2. A origem nominal do cabeçalho/diretório está ligada ao BL2 na continuação acima; alias e valores vivos, ordem efetiva e recebimento desse comando permanecem condicionais.

A [auditoria DMC 8/9](newtime-dmc-method12-hzc2.md) fecha a cadeia nominal de despacho, condicionada à instalação/preservação das raízes. As stores por descritor e as origens BL2 das máscaras/base foram ligadas nas continuações acima. O valor vivo e o efeito físico continuam abertos.

Os [setters FVP de limite/habilitação](newtime-policy-writers-hzc2.md) não selecionam diretamente o relay nos caminhos delimitados. O comando6 posterior relê as políticas. Outros produtores/eventos, estado físico e valores runtime do DMC permanecem abertos.

A [continuação do dispatcher ACPM](newtime-dispatch-completion-hzc2.md) não usa o retorno FVP como guard local do avanço da fila; sua saída normal selecionada devolve0. Políticas externas e hooks permanecem abertos; valores runtime do DMC continuam abertos.

A [separação dos retornos FVP](newtime-return-planes-hzc2.md) confirma que erro u32 pode coexistir com resposta publicada zero e cache não atualizado. Repetição explícita do pedido ainda seleciona o helper sob estado preservado; retry automático e resultado físico continuam abertos.

Atualizado em **2026-11-03 (Campo Grande)**. Base técnica revisada:
[main até o PR #87, b090537](https://github.com/rguisantos/S21-baremetal/commit/b090537371f8d1d245e865c5b924f4ec3833a19b),
com [baseline obrigatório e CI](baseline-validation.md) aprovados e
[contrato do diagnóstico Samsung](samsung-diagnostic-contract.md) consolidado nesta continuação.
Alvo: **Galaxy S21 Ultra SM-G998B/p3s, Exynos 2100, stock G998BXXSJHZC2 / Android 15**.

**Estamos entre a validação de laboratório e o primeiro diagnóstico no
telefone.** Há código funcional e testes em QEMU, uma base DTS que reproduz
o DTB stock e modelos conferidos das chamadas do LK. Ainda faltam o caminho
de carregamento físico, as garantias de entrada/memória e uma forma de
recuperar o resultado. Nenhum diagnóstico ou R10 foi executado no S21.

A [revisão global de 25/10](repository-review-2026-10-25.md) rerodou o
baseline selecionado: 43 casos FDT, 60 de contêiner após build, 17 de
materialização, 12 do diagnóstico e um handoff R10 real com cinco recusas.
O comando único e CI foram integrados no PR #33. A matriz de carga/recuperação
e o leitor offline dos 128 bytes estão implementados; o baseline exige também
17 testes do leitor e sua integração QEMU. Próxima investigação principal:
uma interface concreta de carga e aquisição, observando as restrições do
último estado informado. A proposta cooperativa no início desta página substitui a expansão paralela de NEWTIME como prioridade operacional; os resultados abaixo são históricos.

Na frente NEWTIME, a [revisão de cópias parametrizadas](newtime-copy-arguments-hzc2.md)
agora cobre as 47 referências e seus wrappers, incluindo as 44 pendentes.
Não há transporte comprovado da célula do slot 47. A continuação estática
encontrou o [escritor das quatro bases e os descritores](newtime-channel-origins-hzc2.md).
Há uma chamada nominal via slot 18 e dois modelos de diretório novo;
preservação/metadados reais continuam abertos. A [continuação do slot 20](newtime-slot20-hzc2.md)
liga X5 a zero ou buffer local em nove chamadas selecionadas. O despacho e
X0 do slot 47 continuam abertos, inclusive após buscas adicionais de
encodings/endereço. O escopo QEMU continua igual.
Os [dois switches relativos](newtime-jump-tables-hzc2.md) têm 25 entradas
enumeradas, sem destino imediato no slot 47. A
[continuação comum](newtime-common-continuation-hzc2.md) tem 227 PCs,
sete chamadas e layout de resultado delimitado. A [folha MIF 0x1a668](newtime-mif-bins-hzc2.md)
publica dois bins e um valor bruto em três células globais nominais. O
[resultado de 0x1a804](newtime-secondary-result-hzc2.md) identifica retorno
B/Qnew e campos u16. A [cadeia MARGIN](newtime-margin-hzc2.md) filtra os
casos 0/19 com tag 255 sob preservação, restringindo a hipótese de soma
dupla em Q=B. A [folha do slot 38](newtime-slot38-hzc2.md) liga a máscara
da coluna 13 a uma store de byte, com cinco caminhos u8 condicionais.
O [buffer e sua restauração](newtime-slot38-buffers-hzc2.md) vêm das colunas
6/7; o endereço B calculado fica fora dos slots nos perfis completos fixados.
Backup de 72 bytes e restauração não excluem efeitos transitórios do método +56.
Limites ASV de n/W19, bases dinâmicas e gates/aliases permanecem fronteiras; não há
exclusão de chamador por toda a imagem.

O [método +56](newtime-method56-hzc2.md) agora está ligado nominalmente a
uma publicação de comando6 e ao poll sem timeout sintático. O dado foi
ligado ao vetor MIF sob raízes estáveis/roundtrip u16. O destinatário
nominal está descrito abaixo; valores físicos e BR posterior seguem abertos.
A restauração do buffer B não cobre essas stores.

A [ponte ACPM/FVP/DVFS](newtime-command6-hzc2.md) liga o canal1 ao comando6
e ao serviço plugin7; o receptor 0x59be4 está auditado abaixo. A projeção da resposta
remove low16; o zero esperado pelo BL2 não prova sucesso físico. Filas e
serviços continuam sujeitos a aliases/gates e preservação.

A [seleção FVP](newtime-fvp-effective-hzc2.md) agora delimita máximo
unsigned de três entradas e limite condicional posterior. Indicador e
espelho usam o máximo anterior ao limite; erro do relay não desfaz as
stores locais selecionadas. Permanecem abertas as origens runtime das
entradas concorrentes/limites, sem inferir sucesso físico.

A [auditoria do receptor DVFS](newtime-dvfs-receiver-hzc2.md) confirma
modo0→callback, mas a primeira transição não tem retorno testado antes da
final, que relê B. Init avança sub por52 e depende de dados após handshake;
limiar seleciona caminhos, broadcast tem limite exclusivo/quatro registros.
O método+12 DMC/subcomandos8/9 está ligado na auditoria acima, sem tratar
retorno0 local como agregação de aceitação ou aplicação física.

O [gate ECT](newtime-ect-gate-hzc2.md) tem decisão delimitada por SMC X64
e finalize W32. A reserva corrigida inclui o descritor16 antes de total+4;
os onze bytes INTSCI adjacentes cabem na reserva maior. Monitoração opaca,
preservação e alcance real das cópias/callbacks seguem condicionais.

A [auditoria ASV/GEN](newtime-asv-gen-hzc2.md) agora delimita n=13 e W19 sob
inicialização/preservação para MIF/INTSCI. A leitura GEN externa estava uma
palavra adiante; caminho habilitado, subkeys reais e pedidos SMC foram
corrigidos. Valores físicos e preservação, além de slot47/X0, seguem abertos.

O [levantamento RDX](lk-dump-export-hzc2.md) delimitou quatro regiões fixas
e o encaminhamento de bytes. A [origem dinâmica foi encontrada](lk-rdx-memory-origin-hzc2.md):
`0xee370` constrói bancos de 512 MiB; o primeiro par conservado cobre a
janela candidata da sonda. O backend tem binding nominal DWC3. A sonda atual
não retorna cooperativamente ao LK; a combinação com RDX exige uma rota
compatível de carga e aquisição independente ou retomada com preservação.
A busca de origem/cobertura nominal está encerrada, sem canal físico demonstrado.

A [continuação de retorno](lk-payload-return-hzc2.md) também está mapeada:
epílogo da Image → wrapper `sbl_boot` → `thread_exit()`. O valor retornado é
descartado; não há transferência direta ao RDX nos blocos selecionados.
Uma retomada cooperativa precisa definir o produtor de observação e validar
seu contexto, sem presumir que acrescentar RET recupere o registro.

## Estado por frente

“Concluído” vale para o escopo da evidência indicada. Testes de laboratório
não mudam o estado de validação no telefone.

| Frente | Estado atual | Evidência / o que falta |
|---|---|---|
| R8/R9: fundamentos e microkernel | **Concluído no QEMU** | Regressão 4/4 PASS; MMU, ELs, GIC/timer, EL0/SVC/preempção |
| R10 em uma CPU | **Validado no laboratório; pendente no S21** | Main real com carregador EL2 sintético, timer IRQ e cinco recusas; faltam contrato Samsung, memória e acessos reais |
| Diagnóstico mínimo de entrada | **Implementado e testado no QEMU** | Padrão: 12 casos, seis aceitos e seis recusados; 128 entradas relocadas verificadas em etapa anterior. [Leitor de símbolos corrigido para locale português](entry-diagnostic.md#leitura-de-símbolos-com-locale-português--2026-10-30), com cinco regressões no CI e baseline local em pt_BR |
| Firmware, fontes e DTB base | **Base identificada; análise da cadeia em andamento** | BL e imagens de boot inventariados; três listas DTS corrigidas reproduzem os 389876 bytes da base HZC2 |
| Construção de RAM no LK / produtor BL2 | **DRAM observada no log do bootloader; mapa físico pendente** | [Bugreport HZC2](dram-observed-hzc2.md): Samsung/D1Z, 12.000000GB e palavra 0001000850500130 no LAST KMSG. Getters LK usam campos do cache de AP0x02073600; igualdade do driver com outra palavra não é classificação universal de D1Z. Publicação/empacotamento condicionais conferidos no laboratório; demais slots, SRAM ao vivo, limites e FDT final abertos |
| Cache/MMU e argumentos finais LK | **Helper conferido; cadeia final ainda parcial** | Helper: 352 cenários anteriores; [chamadas finais](lk-final-edges.md): 1834 instruções conferidas e 29 testes de host. Bindings mutáveis, SMC anterior e estado físico ainda abertos |
| Preparação do monitor e lista LK | **Buffers e offsets corroborados; provedor aberto** | [Fontes HASH](epbl-hash-provenance-hzc2.md): dez offsets ACE/Fireplace e dialecto DMA concordam; nomes dos contadores corrigidos, 83 testes. Modo 0x19 não implementado no emulador Exynos9830; dados/algoritmo HZC2, vetores e transformação abertos. Inventário anterior: 1095 instruções/114 alvos/177 acessos MMIO |
| SEC_PGTBL/LDFW | **Campos LK observados; provedor aberto** | [Bugreport de 27/10](bugreport-boot-hzc2.md): SEC_PGTBL 0xe0000000/0x1300000; SEC_DRAM 0xb8a00000/0x7600000. Valores formatados pelo LK, não registradores brutos do provedor. FDT final e DRM candidato cifrado seguem abertos |
| UART e recuperação de logs | **Log stock recuperado; canal do diagnóstico ainda pendente** | Bugreport via rish/Shizuku fornecido pelo usuário contém log do bootloader; UART/pinmux/clock e recuperação dos 128 bytes do diagnóstico próprio continuam sem medição |
| Primeiro diagnóstico físico | **Pendente** | Depende dos critérios de carregamento, região da imagem, entrada e leitura do registro abaixo |
| Consulta USB Download no Mint | **PIT lida no aparelho** | [Sessão Heimdall concluída e 48 entradas](download-pit-observation-hzc2.md), com BOOT/VENDOR_BOOT/RECOVERY identificados. Bootloader ainda informado como travado; carga própria e leitura de RAM não demonstradas |
| XNU/Darwin no QEMU | **Init próprio e referência iOS gráfica executados** | SpringBoard, Ajustes e Geral conferidos em PNG nativo 1125×2436; quatro CPUs, kernel prebuilt e imagens APFS identificados; sem hardware Samsung |
| Contrato/adaptador XNU | **X2 parcial; recursos e memória UEFI conferidos no QEMU** | Loader recompilado, payload/janela reservados, quatro mapas completos; 22 critérios positivos, oito recusas, 22 testes de memória/evidência e 16 de recursos; falta contrato físico Samsung |
| Display ramfb QEMU | **Contrato e reserva executados com XNU** | 25 critérios gráficos, 22 sem display, três recusas e 62 testes de host; interface local reproduzida no ensaio de referência separado |
| Disco residente e userland no consumidor EFI | **Perfil gráfico executado no QEMU** | [iOS com perfil explícito](xnu-guarded-userland.md): uma CPU, 7 GiB, 1,66 GiB de folga, mapas/boot_args capturados e Ajustes/Geral/Sobre por toque; sem Samsung |
| Preparação do userland HackiOS | **Imagens construídas e checkpoint restaurado** | Três DMGs com CRC/SHA-256, 407 plists 0644, 19 arquivos prebuilt conferidos; patch exato e fonte ramfb corrigida; [ensaio gráfico](hackios-userland-qemu.md) |
| R10 físico, depois SMP/periféricos | **Etapas futuras** | Uma CPU primeiro; PSCI/SMP, SPIs, MCT e display após comprovar a base |

As contagens acima pertencem a suítes diferentes e não devem ser somadas
como uma porcentagem de prontidão. A etapa anterior do perfil iOS concluiu
interface, retorno nativo de 900 s e conferência dos quatro mapas, com três
recusas QEMU, 74 testes de host e quatro controles semânticos. A análise
anterior delimitou 13 saídas pendentes e dois produtores VBAR. Nesta entrega,
o protocolo EPBL liga buffers e configurações em 1095 instruções/114 alvos,
com 177 acessos MMIO conferidos e 33 testes novos/36 regressões. A entrada
DMA é candidata; seus dados, a transformação e os vetores seguem abertos.
O dispatcher parcial/pedido in-place e as etapas BL2 anteriores mantêm suas
contagens próprias. A entrada vetorial e o conteúdo runtime das tabelas seguem abertos.
Esses ensaios EPBL não executaram firmware. A continuação de memória
executou somente a folha BL2 de 44 instruções no QEMU, em 66 casos
sintéticos; não executou inicialização Samsung nem alterou o estado físico.
O kernel XNU continua prebuilt.

## Dois marcos físicos com requisitos diferentes

**Marco A — recuperar o primeiro registro de entrada.** A
[Image de diagnóstico](entry-diagnostic.md) aceita EL1/EL2 com M=C=0,
registra argumentos, EL, SCTLR, MPIDR e endereços em 128 bytes dentro da
própria imagem. O código dispensa pilha e não lê FDT nem chama serviços ou
acessa periféricos. Para esse marco, é necessário comprovar propriedade e coerência
da imagem inteira e obter um canal de recuperação do registro. O diagnóstico
não descobre RAM livre e não garante persistência após reset.

**Marco B — executar o R10 no telefone em uma CPU.** Exige também FDT
efetivo com bancos/reservas/initrd válidos, região da imagem/pilhas
reservada, entrada compatível e acesso ICC/timer permitido. O R10 atual
exige EL2; a normalização para EL1 observada na entrada do LK não mede
o EL no salto final. Essa decisão depende da evidência de entrada.

O contrato do R10 exige memória e reservas confiáveis suficientes para
validar a região completa da imagem/pilhas e os demais buffers usados.
Na prioridade atual, a investigação de memória se limita às dependências
explicitadas na proposta cooperativa. A expansão NEWTIME permanece pausada;
a região inteira de cada artefato exige posse e preservação demonstradas.
Recuperar o código DRM em claro também não é requisito universal para o
diagnóstico mínimo; é a lacuna específica da análise do handler seguro.

## Próximas entregas, em ordem de prioridade

A [branch pública rebased-11](xfwdrev-kernel-reference.md), fixada em
756951a, fornece outra referência de drivers/config p3s e uma candidata
para instrumentação Linux. Três compilações DTS e duas aplicações de
overlay passaram no host, sem bancos RAM; o driver UART é idêntico ao já
recebido. Kexec e /dev/mem estão desativados na configuração consultada.
Antes de usar essa alternativa para observar o FDT recebido e as reservas,
é necessário validar o build e um caminho físico de instalação/leitura.
Isso ainda não resolve EL2, o registro de entrada ou o canal de recuperação.

| Prioridade | Trabalho concreto | Critério de conclusão |
|---|---|---|
| **P0 — reprodução implementada** | Runner constrói ELF novo e exige host/QEMU com logs, resumo e timeout; workflow versionado em PRs/main | Baseline local passou, incluindo 60 casos de contêiner e sete controles do runner; conferir o check `R10 baseline` e a revisão automática do head exato em cada PR |
| **P1 — percurso e observação** | Implementar A0–A2 da [proposta cooperativa](marco-a-carga-captura-recuperacao.md): fonte/build, produtor de entrada, continuação Linux e exportador limitado no mesmo boot | Captura preservada e adquirida em laboratório; fonte/política/instalação/restauração p3s e decisão física continuam gates separados; não adicionar RET à sonda WFE |
| **P1 — entrada e coerência** | Validar estado aceito/recusado, contrato da continuação original, seção retida e extensão da Image da rota cooperativa | Argumentos/SP/estado preservados, memória não zerada/liberada e cópias/relocações cobertas; evidência QEMU não certifica o telefone |
| **P2 — memória dinâmica** | Frentes NEWTIME/DMC/ASV pausadas; bancos/reservas/FDT só recebem trabalho imediato quando uma dependência nomeada da rota o exigir | Não inventar RAM livre a partir de DTB estático ou tabelas LK; retomada da engenharia reversa requer alvo e critério de parada ligados à captura |
| **P3 — carregamento do diagnóstico** | A0/A3/A4 da proposta: pacote offline, fonte/configuração/módulos/política, aceitação e restauração | Nenhuma instalação antes de fechar as dependências e obter autorização específica; desbloqueio não é inferido |
| **P4 — primeiro diagnóstico no S21** | Captura cooperativa física somente após gates; a sonda standalone mantém seu contrato próprio | Registro ligado à Image instrumentada/contexto e lido no mesmo boot; não generalizar para WFE, R10 ou XNU nem declarar Marco A standalone concluído |
| **P5 — R10 em uma CPU** | Adaptar entrada ao observado; integrar FDT final, exceções, GIC herdado e timer | Boot e IRQs observados no aparelho, respeitando memória/reservas e sem falhas silenciosas |
| **P6 — expansão** | SMP, expansão XNU e periféricos não necessários à captura pausados | Retomar somente após observação/entrada/memória suficientes e funcionamento de uma CPU; critérios próprios por recurso |

**Registro histórico da frente de memória, agora pausada: seguir
argumentos das cópias parametrizadas e wrappers que possam transportar 0x31580,
a origem de X0 e preservação do binding/método,
além dos leitores de AP0x0207365c e semântica dos campos candidatos.**
A [investigação de transportes](newtime-transports-hzc2.md) afastou sete
cópias fixas e delimitou 47 referências parametrizadas, com três origens
examinadas; o transporte e X0 continuam abertos.
A [auditoria do slot47](newtime-slot47-hzc2.md) descartou quatro
candidatos de outra tabela; não resolveu o despacho verdadeiro.
O [binding até a SMC](newtime-smc-binding-hzc2.md) liga um inicializador
concreto ao método +72 e deriva candidatos SFR_W, sem resposta do monitor.
O [rastreio das recargas](newtime-reloads-hzc2.md) avançou parcialmente
o primeiro item: outro leitor da coluna 1 e bases MMIO mutáveis.
O [plano NEWTIME consolidado](newtime-plan-consolidated-hzc2.md) adota
newtime-consumers-hzc2.md em substituição às seções 2.8–2.13 do plano
recebido. Depois vêm a semântica dos comandos, o mapeamento vddcal e o
grafo entre publicação/configuração/calibração. Os consumidores fora da
cadeia do callback permanecem fora do escopo de execução.

Histórico das evidências que sustentam essa frente:

O [consumidor Linux](bl2-kernel-consumers-hzc2.md) lê AP0x02073600 como
`dram_type`, imprime `DEVFREQ : dram:` e compara uma constante também
presente no BL2 HZC2. A palavra DRAM foi observada no log do bootloader;
a linha DEVFREQ permanece ausente nas coletas analisadas. Fonte pública
e binário em execução continuam distintos. CHIPID corrobora o gate das
bases como `main_rev == 1`, sem
medir esse valor; bootstat oferece outra pista de parâmetros de tempo.
O [callback NEWTIME](boot-metadata-hzc2.md) foi resolvido nominalmente,
com store u64 por ponteiro atualizado a partir de 0x15900108. O destino
seria 0x02073600 sob a cadeia preservada se o registrador fosse 0x38e00;
o [produtor ACPM](acpm-handshake-hzc2.md) publica exatamente 0x38e00 em
local 0xa5900108 e espera zero. Seu inicializador e um consumidor Thumb da
assinatura DRAM foram ligados nominalmente; DTS nomeia IPC/SRAM AP.
GNU conferiu 100 palavras AArch64 e 141 instruções Thumb. Alias de hardware,
amostra recebida e preservação seguem condicionais. A
[tabela ECT/NEWTIME](newtime-ect-hzc2.md) agora está ligada ao lookup:
57 descritores, 22 seletores especiais incluindo 0xcafe, parser original
e prefixo até o primeiro store em 56 casos QEMU. O argumento/frame e as
16 células selecionadas foram conferidos sob bindings de laboratório;
80 testes de host e GNU de 353 palavras passaram. A
[continuação do registro](newtime-record-hzc2.md) delimita layout de 0x2400,
alocador, cópias e erros sem rollback: 11264 combinações no modelo, 196
casos QEMU com ramos fornecidos, seis casos da folha e 92 testes de host.
O gate é reamostrado e segue sem valores reais; o primeiro u64 foi
conferido no retorno direto nesses bindings. Os efeitos selecionados de
0x1fdb8 foram seguidos no [relatório de erro](newtime-error-hzc2.md);
chamadores, aliases/bindings físicos e FDT final continuam abertos.
Os argumentos bootstat no LK também
foram ligados: BL1 recebe literal 100; nomes não comprovam durações.
O [rastreio anterior à consulta](bl2-geometry-record-hzc2.md) identifica
recargas de 64 bits para o primeiro slot, com nibble 4–7 copiado a um byte
de estado. O literal intermediário `0xcafe` e a chamada nominal da função
com a segunda recarga foram delimitados, mantendo os callbacks abertos.

As cópias fixas podem transportar a palavra para `0x021ab600` e depois
`0x9004a600`; isso não mapeia bytes do arquivo nem observa uma execução.
Uma limpeza condicional pede 44 bytes zero e outra restauração transfere
seis campos de 32 bits, todos fora da primeira palavra. Foram 70 testes e
GNU de 148 palavras/dez destinos/nove ponteiros ou literais. O registro e
os três slots restantes continuam sem valores reais.

A [consulta](bl2-geometry-query-hzc2.md) e a [reescrita das bases](bl2-query-base-rewrite-hzc2.md)
conservam suas condições e hipóteses. Os planos iniciais não presumem uma
configuração ativa. As 66 execuções QEMU anteriores validaram somente a
folha de aritmética, sem medir geometria ou capacidade do S21.

A prioridade física continua fechar entrada/coerência e um canal de leitura
para o diagnóstico mínimo. As duas frentes podem avançar com evidências
independentes. O total BL2 também pode sofrer limite no cache LK e não
substitui as respostas soc_info/SEC_PGTBL/Harx ou o resultado do editor FDT.

Na preparação EPBL, a [comparação de fontes HASH](epbl-hash-provenance-hzc2.md)
corrobora dez offsets e o layout DMA, mas o modo `0x19`, os dados reais e a
transformação continuam abertos. O [rastreio de buffers](epbl-protocol-hzc2.md)
e o [grafo](epbl-frontier-hzc2.md) delimitam as fronteiras; repetir respostas
MMIO simuladas não demonstra sua resolução no HZC2.

O [TZAR](tzar-crypto-hzc2.md) e a [ligação ioctl](teegris-ioctl-boundary-hzc2.md)
levam ao wrapper X7=15/SVC #0. A [etapa BiEn/TZSW](tzsw-bien-hzc2.md)
recusou a hipótese Exynos9830 em duas implementações AES, sem plaintext
aceito. Esta rota depende de código em claro correspondente; não repetir a
hipótese recusada nem transformar esse bloqueio em requisito universal do
diagnóstico. Os READMEs de build anexos não fornecem o consumidor SVC.

## Frente XNU/Darwin em laboratório

**Expansão pausada na prioridade atual.** Preservar os resultados abaixo;
retomada exige vínculo com os marcos de observação física da proposta.

Os dois projetos [HackiOS examinados por commit](hackios-xnu-reference.md)
oferecem uma base XNU ARM genérica, carregador Mach-O/boot_args, APFS e
adaptações de userland iOS 16.5. Seu alvo físico é redwood/Snapdragon; não
há port p3s entregue. Após a revisão estática, foi
[reproduzido o boot XNU com programa próprio no QEMU](xnu-qemu-lab.md).
O baseline usou kernel e loader prebuilt verificados. A variante atual
recompila o loader e valida suas reservas UEFI; a referência iOS gráfica foi executada separadamente com as imagens APFS
preparadas. Build XNU a partir dos fontes e execução física continuam pendentes.

| Etapa | Estado / dependência |
|---|---|
| X0 — referência e diferenças | Concluída: 7 hashes prebuilt conferidos; gerador reconhece CPUs, mas deixa GIC TODO no nosso DTB 2+1 células |
| X1 — XNU + programa mínimo no QEMU | Concluído com prebuilt externo: caso positivo, controle negativo e 13 testes de host; build dos fontes segue como validação separada |
| X2 — contrato Samsung → XNU | Parcial: codec/projeção, consumidor EFI e reservas UEFI executados no QEMU; plano de memória e entrada Samsung verificáveis continuam pendentes, separados do ABI FDT do R10 |
| X3 — XNU físico em uma CPU | Depende de carregamento, memória, entrada e observação demonstrados nos marcos físicos acima |
| X4 — APFS/userland/interface | SpringBoard e navegação em Ajustes reproduzidos no QEMU pelo ABI upstream; checkpoint com restauração conferida. Userland completo das imagens preparadas executado no consumidor validado com perfil explícito, uma CPU e capturas de interação. Próximo: repetição fria automatizada e avanço dos contratos físicos P1/P2 |

Essa frente não conclui P1–P6 ou os Marcos A/B. GICR, timer virtual/físico,
USB/UEFI Qualcomm e Mali exigem adaptações próprias. Não é necessário
reenviar firmware para continuar a análise; a revisão contém fontes,
limites e critérios de aceitação dessa frente.

O usuário aprovou investigar a futura escolha Android/XNU no telefone.
A [estratégia](dual-boot-strategy.md) separa o laboratório já executado,
diagnóstico físico, adaptação XNU, userland/interface e seleção de boot.
O [contrato binário](xnu-boot-contract.md) foi conferido com os buffers do
laboratório, e o [adaptador de recursos](xnu-fdt-adapter.md) já preserva
GIC/CPUs/PSCI/timer do FDT. A [variante EFI](xnu-efi-adapter-lab.md) já
consome o fragmento no QEMU. A [validação de memória UEFI](xnu-uefi-memory.md)
agora exige reservas exatas do payload/janela e cruza os buffers com quatro
mapas completos. A RAM sintética do FDT não é mais a declaração usada para
essa conferência. Recursos periféricos ainda usam o perfil QEMU fixado.
P1/P2 seguem abertos; a base HZC2 não gerou plano físico.

As falhas de preparação trazidas no relato GLM foram
[reproduzidas com entradas sintéticas](hackios-userland-host.md). Os
checkpoints gráficos agora constam como execução concluída no relato do GLM,
com loader modificado; PNGs/log bruto ainda não recebidos aqui. O
[defeito ramfb do prebuilt foi reproduzido localmente](xnu-ramfb-audit.md),
com correção na fonte e seis controles. O [contrato/reserva do framebuffer já foi conferido com o kernel](xnu-video-contract.md).
A interface local e a interação já foram reproduzidas com as imagens identificadas,
inclusive no consumidor EFI validado. Isso não altera o estado de XNU físico,
display Exynos ou escolha de boot; a prioridade atual é P1/P2.

## Critérios para iniciar o Marco A

1. **Carregamento:** percurso Samsung identificado, artefato compatível e
   condições de recuperação definidas. Compilar ELF ou S21R10 não demonstra
   esse percurso; o shim legado permanece em quarentena.
2. **Região e coerência:** toda a Image, inclusive o registro, pertence ao
   diagnóstico e não colide com dados/firmware necessários. O carregador
   fornece código coerente e as condições de tradução/cache são conhecidas.
3. **Entrada:** caminho avaliado para as condições aceitas ou para uma recusa
   observável. A Image não instala vetores para traps de firmware superior.
4. **Resultado:** meio demonstrado de ler o registro no estado em que ele
   existe; não presumir que sobreviva a reset ou perda de energia.

Esses critérios ainda estão abertos. O teste QEMU não estabelece um comando
de flash/chainload Samsung.

## Arquivos e evidências

**Os arquivos já enviados bastam para continuar a investigação estática.**
BL HZC2, boot/vendor_boot/dtbo, fontes Samsung/deltas, DTS e referência Proton
já foram recebidos e analisados no escopo documentado. Os READMEs de build
não fornecem o estado de entrada ou o FDT dinâmico.

O que falta é evidência específica: estado de entrada no aparelho, resultado
dos ajustes FDT e um canal de observação. Para continuar a análise interna do
handler DRM cifrado, falta código HZC2 em claro com origem verificável ou
fonte correspondente. Isso não é pedido de reenvio do LDFW cifrado.

As coletas diretas usaram **uid=2000(shell)/Shizuku ou ADB**. FDT, mapas
e nós de log solicitados não ficaram disponíveis para o shell; o serviço
dumpstate recuperou texto de boot stock, como documentado nas coletas de
24/10 e [27/10](bugreport-boot-hzc2.md); `exynos_el2_log` foi confirmado como
**UNREADABLE**, sem conteúdo capturado. Não repetir as mesmas coletas,
pedir um log inexistente ou pressupor root. Uma nova coleta deve primeiro
demonstrar uma mudança relevante de acesso/canal.

Em 30/10, uma interface distinta foi observada: [Download pelo Heimdall](download-pit-observation-hzc2.md)
negociou a sessão USB, leu 48 entradas PIT e liberou a interface no Mint.
A consulta está concluída e não requer repetição. Isso identifica destinos
de armazenamento, sem fornecer FDT final, mapa de RAM, aceitação de imagem
própria ou canal do registro de entrada. OEM LOCK permanece informado ON(U).

A [continuação Android](runtime-collection.md#links-de-armazenamento-e-sete-leituras-negadas--2026-10-30)
obteve 40 links (35 partições correspondentes à PIT e cinco dispositivos),
mas os sete atributos de geometria solicitados foram negados. Não repetir
essa coleta sem mudança relevante de acesso. A análise estática do
[handler de transição](lk-device-state-switch-hzc2.md) delimitou cópia do
pedido de wipe e despacho de armazenamento antes do setter; não houve
execução ou preparação de uma confirmação destrutiva no telefone.

## Evidências que sustentam este estado

| Área | Referências |
|---|---|
| Laboratório e implementação | [Validação anterior](validation-2026-10-20.md), [R10 em uma CPU](r10-single-cpu.md), [carregador EL2 QEMU](qemu-el2-loader.md), [diagnóstico](entry-diagnostic.md) |
| Firmware e base textual | [Stock HZC2](stock-firmware-hzc2.md), [BL e handoff](bootloader-hzc2.md), [entrada LK](sboot-layout-hzc2.md), [cache e argumentos finais](lk-cache-handoff.md), [recompilação DTS](dts-source-roundtrip.md) |
| Cópias e FDT | [Cópia da Image](lk-kernel-copy.md), [layout v3](lk-v3-layout.md), [seleção/overlays](lk-dtb-pipeline.md), [ajustes dinâmicos](lk-dynamic-fdt.md) |
| RAM e serviços | [Construtor dos bancos](lk-memory-bank-constructor.md), [uH earlymem](el2-earlymem-hzc2.md), [intervalos enviados ao uH](lk-uh-range-registration.md), [recorte Harx](lk-harx-memory-gap.md), [SEC_PGTBL/LDFW](sec-pgtbl-hzc2.md) |
| Observação | [Console](lk-console-handoff.md), [roteamento](uart-routing.md), [pinmux BL2](bl2-uart-hzc2.md), [clocks](uart-clock-stages.md), [gates](uart-gates.md), [log em memória](lk-memory-log.md) |
| Limites de acesso atuais | [Coleta Shizuku](runtime-collection.md), [logs de boot](boot-log-collection.md), [log Harx bloqueado](harx-log-observation.md) |

A base desta continuação é a main após o PR #44 (`a12a8e2`). O
[worklog](../worklog.md) e a [auditoria de integrações](../PR_INTEGRATION.md)
conservam a sequência histórica. Esta página organiza prioridades e
critérios atuais. Baseline/CI e matriz do diagnóstico estão implementados;
identificar uma interface Samsung disponível e comprovar aquisição/preservação
dos bytes continuam como próxima investigação principal.

O [ramo de panic](lk-panic-recovery-hzc2.md) foi resolvido estaticamente:
parada ou ERET ao contexto salvo, sem entrada fixa RDX. Não usar RET/panic
como plano de captura; definir produtor, contexto e preservação verificáveis.

Continuação de 27/10: [0x151b10 delimitada](lk-postcopy-policy-hzc2.md) como dispatcher com configuração CP/fingerprint via SMC. Retorno zero local não certifica aceitação; serviços seguros e demais efeitos transitivos permanecem abertos. Próxima fronteira: consultas de política 0x157230 e validação anterior à cópia.

Continuação: [origem imediata do bitmap](lk-policy-bitmap-hzc2.md) liga workspace+0x29f68 → response+0x120 → 0xcd6618 → 0x157230. O produtor é get_token_mode; produção do workspace, token ativo e autenticação da Image seguem abertos.

Continuação: [escritor do workspace](lk-token-modes-hzc2.md) identificado em 0x13a998 para comando 21: até 128 IDs de 0..255, OR nos quatro u64. Próxima fronteira: parser 0x136eb0 e helper 0x138740; token ativo e autenticação da Image continuam desconhecidos.

Continuação de observação: [bugreport de 27/10](bugreport-boot-hzc2.md) liga seis campos de intervalos ao LK e confirma mensagem do ramo de prefixo do token. No cenário condicional, SEC_DRAM termina na base Harx e o construtor solicita um intervalo zero; resultado no editor/FDT final permanece aberto. Odin/Download fora desta continuação por escolha do usuário.

Continuação do editor: [16 casos QEMU com código HZC2 original](lk-zero-bank-editor-hzc2.md) confirmam reg zero quando há espaço e edições parciais nos erros. W0 final não agrega sucesso das três operações. Próxima fronteira: transformações/consumidores posteriores, mantendo FDT físico e canal do diagnóstico pendentes.

Continuação após os bancos: [edição PSCI do LK](lk-psci-final-edit-hzc2.md) troca smc→hvc sob flag Harx, com mensagem de sucesso no LAST KMSG e 24 casos QEMU. Não inferir método final pelo DTB base; não ativar fallback ou chamadas PSCI no R10. Callees posteriores e FDT físico continuam abertos.

NEWTIME/opção 2: [observações no gate entregues](newtime-gate-observation-scope-hzc2.md), sem consumidores novos. Estado inicial e final ff em 31c30/31f30, sem escritas, e trilhas idênticas à referência. Predição de scratch zero refutada; próxima execução além do gate não está incluída nesse resultado.
