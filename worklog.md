# Worklog — projeto S21 Ultra bare-metal (Exynos 2100)
Compactado a cada round (a pedido do usuário) para preservar o trabalho acumulado.

## Estado atual
- Fase 1 (QEMU) 100%: payload com header de Image arm64 + parser FDT + current_pc
- **DIA 2 (sem hardware) completo**: zona de morte da Fase 1 mapeada empiricamente;
  Fase 2 PIC validada (zona eliminada p/ deltas múltiplos de página, base não-RAM
  indiferente, radar de lixo provado com RAM suja); canários S/K; abl_triage.py;
  repack_day2 blindado; kit DAY2 empacotado
- Kit DAY1 v1.1: armadilha 11 corrigida (ladder regenerado com re-link forçado +
  check_payload_base.sh — 3 bases distintas verificadas)
- Próximo: cobaia na bancada → repack_day2 + flash → serial fecha base real/delta/RAM

## Mapa de artefatos
- Código F1:   download/exynos-baremetal-qemu/ (start.S v3, main.c v3, Makefile c/ force-link+ladders+check, check_payload_base.sh)
- Código F2:   download/exynos-baremetal-qemu-fase2/ (start.S v5 PIC+canários, main.c v5 reporte completo, payload_fase2.bin 3448 B)
- Kits:        download/exynos-baremetal-kit-DAY1 (v1.1) e kit-DAY2 (+ .tar.gz/.sha256, 25 MB)
- Experimentos: scripts/test_delta_sweep.sh + test_delta_*.log/.exc/.txt (F1) e test_delta_sweep_fase2.sh + test_delta2_* (F2)
- Análise:     scripts/abl_triage.py (boot img header + DTB scan + serial@/memory@ + strings) + kit-assets/ABL_EXTRACTION.md
- Repack:      scripts/kit-assets/repack_day2.sh (blindado: sanity+dry-run+--force+verificação tripla) → BOOT_CUSTOM_F2.tar(.md5)
- Builds:      scripts/build_kit.sh (DAY1 v1.1) + build_kit_day2.sh (com smoke embutido)
- magiskboot:  scripts/magiskboot/ (v30.7, make_boot_v3.py, demo_repack.sh, verify_repack.py, boot.img, custom_boot.img, BOOT_CUSTOM.tar)
- Toolchain:   scripts/toolchain/env/bin/aarch64-conda-linux-gnu-* (conda-forge, user-space)
- QEMU:        scripts/toolchain/qemu-root/usr/bin/qemu-system-aarch64 (10.0.13) via scripts/run_qemu.sh (T=…s)
- Testes:      scripts/test_header_qemu.sh + test_header_*.log + boot*.log

## Armadilhas documentadas (NÃO reincidir)
 1. Makefile: Edit/MultiEdit converte tabs→espaços ("missing separator") — fix: sed -i 's/^ \{8\}/\t/'; sempre conferir grep -cP '^\t'
 2. GCC -O2 dobra leitura de BSS não-volatile em 0 (variável "some") — fix: static volatile
 3. QEMU do sandbox pendura no shutdown (SIGTERM ignorado, timeout externo ineficaz) — fix: bg + sleep + kill -9
 4. -kernel ELF → x0=0; -kernel raw → x0=DTB (0x44000000) — teste fiel ao handoff do ABL = SEMPRE raw
 5. -bios none não é keyword ARM mainline; NIC default exige efi-virtio.rom → -nic none
 6. boot.img v3: o header ocupa a PRIMEIRA página inteira — kernel em offset 4096 (não 1580!); desalinhado, o magiskboot lê "raw" em vez de LZ4
 7. magiskboot v30: sem estado entre unpack/repack — re-lê a imagem ORIGINAL p/ detectar o formato do kernel (com boot stock Samsung, recompressação idêntica à de fábrica)
 8. QEMU com header "ARM\x64": carrega em RAMbase+2MB FIXO (ignora text_offset); sem o magic: RAMbase+0 — o magic MUDA o comportamento de carga
 9. DTB: version está em hdr[5] (não pular off_rsvmap); QEMU 10 gera DTB de 1 MiB (totalsize com padding)
10. Payload tolera carga DESLOCADA do link: ADRP/ADD PC-relativo reencontra código+rodata; SP/BSS (literais absolutos) caem em RAM — bss_probe imprime lixo se a região linkada não foi zerada = detector de deslocamento no aparelho
11. **LADDER FALSO (Dia 2)**: `make BOOT_BASE=X payload.bin` NÃO re-linka (BOOT_BASE não é dep do .elf) → ladder-r2/r3 copiavam o .bin da base anterior; kit Dia 1 v1.0 saiu com 4 payloads IDÊNTICOS linkados em 0x40200000 (bug ASSINTOMÁTICO: tudo "passava" porque o payload tolera deslocamento) — fix: target PHONY `force-link` como pré-requisito do .elf (re-linka sempre) + `check_payload_base.sh` conferindo o literal `__bss_start` (offset 0x88 do pool) contra a base do rótulo
12. **ADRP só relocaliza em múltiplos de 4096** (small model): delta sub-página desalinha os acessos a rodata em ±1 página (sintoma: canários SK + strings/hex lixo — o d_p40 do sweep); a "tolerância ADRP" da armadilha 10 só vale para deltas múltiplos de página; loaders conformes ao header (bit3 = placement 2 MB) carregam alinhados → o limite é teórico para o caso real; solução sub-página (se um dia for necessária): .rela.dyn processada em runtime (estilo u-boot)
13. O QEMU -M virt chama o nó UART de "pl011@9000000" — NÃO confiar no NOME do nó para achar UART; casar pelo COMPATIBLE (arm,pl011/ns16550a/samsung,exynos-uart); e as props do DTB vêm em ordem arbitrária (reg ANTES do compatible) → acumular por nó e decidir no END_NODE (implementado no abl_triage.py)
14. `.tar.md5` = tar BINÁRIO + md5 appendado: `tail -n 1` engole nulls do tar (command substitution ignora nulls silenciosamente e corrompe o check) — ler com `tail -c 64 | tr -cd '0-9a-f'`

## Rounds
### R1 — Task 1: estratégia
UART-first (observabilidade antes de mutação); sem fastboot (Odin/Heimdall/Download Mode); magiskboot > mkbootimg; atalho Samsung OSR; UART 1,8V lógico; jig 523kΩ/619kΩ; backup EFS antes de tudo.

### R2 — Task 2: skeleton QEMU
start.S (holding pen por MPIDR, SP 16B alinhado, BSS clear 8B) + link.ld + main.c (banner/EL/DTB/bss_probe); toolchain conda user-space + QEMU via deb unpack; boot validado ELF e raw; armadilhas 2-5 documentadas.

### R3 — Task 3: Caminho A (magiskboot + FDT)
Round-trip magiskboot validado byte a byte (armadilhas 6-7); main.c v2 com parser FDT (magic d00dfeed BE, totalsize, compatible/model, #address/#size-cells, memory@ reg com 2 cells); DTB real do QEMU parseado (0x40000000/128M); lacuna mapeada: headers v3/v4 NÃO têm campo de endereço de carga → solução R4.

### R4 — Task 4: header arm64 Image + ladder empírico
- booting.rst confirmado via fetch: layout 64B; flags bit0=endian (0=LE, 1=BE — INVERSO do intuitivo), bits1-2=page size, bit3=physical placement; res5@0x3C = PE COFF offset (0 = não-EFI); magic "ARM\x64" em 0x38
- Correções ao draft do usuário: flags 0x8→0xA (bit "LE" estava no bit errado; 0xA = kernel real LE/4KB); comentários de campo corrigidos
- start.S v3: header de 64B no byte 0 (code0 = b stext PC-relativo); TEXT_OFFSET_BYTES/IMAGE_SIZE_BYTES chegam via ld --defsym (defaults PROVIDE no link.ld)
- link.ld: ORIGIN = BOOT_BASE (--defsym) → trocar BOOT_BASE = só re-link (.o intactos)
- main.c v3: current_pc() via ADR offset 0 — imprime endereço REAL de execução (instrumento que fecha o ladder no hardware)
- Makefile: ladder-r1/r2/r3 → payload_<base>.bin; default BOOT_BASE=0x40200000 (carga medida do QEMU com header); test-2g (ensaio r1 em RAM 2G)
- Empírico (hexdump conforme booting.rst + 4 boots QEMU): armadilhas 8 e 10 descobertas; zero warnings; tabs verificados (23)
- Artefatos: payload_80000000.bin / payload_40000000.bin / payload_80080000.bin (2744 B cada) prontos para o repack magiskboot → BOOT_CUSTOM.tar → Odin AP (Auto Reboot OFF)

### R5 — Task 5: kit Dia 1 à prova de perda de chat (round atual)
- Banner main.c v4: "Exynos Baremetal Ativo - Fase 1" (casa com a expectativa de saída do Dia 1); 4 payloads regenerados (2744 B) e revalidados no QEMU (test_header_fase1.log — zero regressão)
- demo_repack.sh: PAYLOAD parametrizável por argv; pipeline sintético regenerado com payload_80000000.bin (header incluso)
- Kit reproduzível: download/exynos-baremetal-kit-DAY1/ → README.md (procedimento tático Dia 1 completo: backup EFS/OEM unlock/Knox wipe → extrair boot stock → repack → minicom 115200 8N1 + jig 523kΩ/1,8V → Odin AP sem Auto Reboot → força reboot Vol-+Power 7s), worklog.md, code/, payloads/ (4 bin), qemu/ (run+suíte+logs), magiskboot/ (v30.7 + make_boot_v3.py + repack_day1.sh c/ verificação byte a byte + .tar/.tar.md5), toolchain/ (SETUP.md + fetch_qemu.sh)
- Empacotado: download/exynos-baremetal-kit-DAY1.tar.gz (+ .sha256) — tudo autocontido exceto toolchain conda (reconstituível via SETUP.md)
- Calcanhar de Aquiles quantificado: colisão BSS/imagem só se delta carga-link < ~128 KiB (payload 2744 B + BSS/stack ~64 KiB); "invadir ROM" = Data Abort/hang, não sobrescrita; PIC/rebase dinâmico ADIADO para Fase 2 por decisão tática (literais absolutos = instrumento forense do deslocamento)
- Tática Dia 1 endossada; correções incorporadas no README (.tar.md5 opcional p/ Odin, 1,8V lógico, EFS/nvdata/omr/persistent como alvos de backup, nunca .pit custom)
- Smoke test final: kit descompactado em dir limpo → ./repack_day1.sh boot.img → unpack/repack/ROUNDTRIP OK byte a byte + BOOT_CUSTOM.tar (10240 B, ustar) + .tar.md5 — kit autossuficiente com caminhos relativos; autorais mantidos em scripts/kit-assets/ (fonte permanente do build_kit.sh)

### R6 — Task 6: Dia 2 SEM hardware (decisão: celular principal fora dos testes)
Decisão do usuário: sem flash no aparelho principal; rotas = esgotar QEMU + Fase 2 PIC + análise estática. Snapshot R5 de proteção criado antes de qualquer mutação.

- **Descoberta 1 (crítica, armadilha 11)**: primeiro delta sweep "passava em tudo" — suspeita → hashes dos 4 payloads do kit DAY1 IDÊNTICOS (todos linkados 0x40200000; literais do pool em 0x88: c0 0a 20 40). Causa: `payload.elf: $(OBJS) link.ld` não declara BOOT_BASE → make pula o re-link → ladder falso. Fix: force-link PHONY + check_payload_base.sh (literal == base+ALIGN16(size)); ladders regenerados (3 hashes distintos); kit DAY1 v1.1 regenerado e verificado de forma independente
- **Zona de morte F1 (sweep v2, 12 cenários)**: carga QEMU fixa em 0x40200000 (armadilha 8) + BOOT_BASE variável = simulador de ABL deslocado. Resultado: d≤0 ou d>0xAC0 → boot completo; d∈[9,0xAC0] → o clear ABSOLUTO apaga a própria imagem (d=+0x40: rodata → banner corrompido "Exynos Bar1"; d≥+0x300: .text → silêncio; d=0xAC0: header). B=0x60000000 (não-RAM): Data Abort FAR=0x60000ac0, ELR=0x40200068 (= `str xzr,[x0],#8` do clear) → no hardware: silêncio puro
- **Insight arquitetural**: no F1 deslocado, clear usa literais ABSOLUTOS (limpa BSS linkada) mas main.c acessa bss_probe via ADRP (lê BSS deslocada NÃO limpa) → radar funciona no aparelho (lixo do ABL) e é invisível no QEMU (RAM nasce zerada) — por isso o sweep F1 sempre imprime bss_probe=0
- **Fase 2 PIC (dir -fase2)**: start.S v5 computa delta=execução−link (adr − literal do pool), rebaseia BSS/SP (+delta) para junto da imagem (dentro do image_size do header — contrato do protocolo), canários 'S'/'K' via UART em assembly pré-SP, captura forense (bss_raw pré-clear, sp herdado) passada ao main(dtb,bss_raw,sp_boot,delta); main.c v5 reporta tudo; payload 3448 B; Makefile: %.S via gcc (cpp p/ #if ALVO_QEMU), make ALVO_QEMU=0 → aparelho
- **Sweep F2 v2 (armadilha 12 no caminho)**: deltas múltiplos de página (0, ±4K, ±64K, +2M, −0x1FE00000/unmap) → 100% limpos com delta reportado (base não-RAM: F1 abortava, PIC nem se abala); d_p40 sub-página → SK+strings lixo (ADRP ±1 page) → limite conhecido documentado (loaders 2MB-aligned não produzem delta sub-página); d_dirt (0xAA em C+0xD78, sujando só a BSS runtime): radar lê 0xaaaaaaaaaaaaaaaa + bss_probe pós-clear=0 → clear PIC limpa a BSS REAL (as 2 propriedades que o QEMU escondia, provadas com sujeira)
- **abl_triage.py**: boot image v0-v4 + kernel ARM\x64 + ELF + DTB scan (magic d00dfeed no blob inteiro) + nós de interesse por compatible (armadilha 13: pl011@9000000 não tem "serial" no nome) em qualquer profundidade + strings/endereços hex + tar.md5/AP de firmware direto; validado no virt.dtb (pl011 reg 0x9000000+0x1000, memory 0x40000000+0x8000000) e boot.img sintético; ABL_EXTRACTION.md (Frija/samfirm → AP tar → abl.img → triagem → Ghidra)
- **repack_day2.sh (blindado)**: sanity (magic ANDROID!/ARM\x64, sha256), --dry-run, recusa overwrite sem --force, verificação tripla (kernel==payload byte a byte, repack≤stock, md5 re-lido — armadilha 14 no caminho), BOOT_CUSTOM_F2.tar(.md5); paths absolutos (readlink -f — bug do mktemp achado no smoke)
- **Kit DAY2 (25 MB)**: code/ + payloads/payload_fase2.bin + experiments/ (2 sweeps + logs + .exc) + analysis/ (abl_triage + ABL_EXTRACTION) + magiskboot/ (repack_day2 + BOOT_CUSTOM_F2 oficial) + README-DAY2 (dicionário de leitura da serial: linhas ABL → S → K → banner → delta → memory@; S sem K = BSS não gravável; sem S = ABL não entregou) — smoke de autossuficiência ok (dry-run + real + --force em dir limpo)
- Pipeline sintético revalidado com payload_fase2 (ROUNDTRIP OK, lz4 2486→2360 B comprimido)

## 2026-10-20 — FDT, memória e atualização da documentação

- O usuário confirmou que as imagens são originais do mesmo HZC2/Android 15 em uso e que não tem root. Registrados os resultados já recebidos: rish UID 2000, FDT root:0400 inacessível, TAR live sem propriedades úteis e MemTotal agregado sem mapa físico. Não repetir coleta bloqueada nem confundir Shizuku com root. Relato sem diagnósticos privados em `docs/runtime-collection.md`.
- Substituída a sanidade superficial do FDT por parser limitado e sem alocação: header/blocos/tokens, memória 32/64 bits, reservas, initrd, CPUs por MPIDR completo, GICv3 e timer. A política recusa payload fora da RAM ou em conflito e descrições incompletas. Sem endereço de fallback para GIC na main.
- Corrigido o linker: pilhas passam a integrar o segmento data PT_LOAD e seu p_memsz. A validação em C não desfaz escritas anteriores de BSS/pilha; reserva e coerência da imagem continuam sendo responsabilidades do carregador.
- Fixtures independentes exercitam o C real com ASan/UBSan. Integração QEMU recebe DTB real gerado, fora do payload, e usa parser/política antes de GIC/timer. Encontrado e corrigido um abort de alinhamento: GCC fundia leituras byte a byte em LDR de 64 bits sobre propriedade alinhada só a 4; parser compilado com `-mstrict-align`.
- O parser inspecionou base HZC2, oito árvores com overlays e DTB TWRP: recursos extraídos, nenhum nó memory, boot recusado por ausência de RAM. Reservas dinâmicas/aninhadas também impedem certificar RAM livre.
- Referência indicada `xfwdrev/android_device_samsung_exynos2100`, branch android-12.1, commit 0d8b294: configuração TWRP e DTB compilado. O DTB p3s tem tabela Android de 64 bytes e confirma GIC/MPIDRs/timer, mas não resolve RAM. Header v2/offsets daquele recovery não são contrato de boot do HZC2 v3. Detalhes e hash em `docs/twrp-reference.md`.
- README reescrito; mapa de hardware atual substitui afirmações contraditórias. Notas antigas preservadas com aviso em `docs/archive/`. Documentadas evidências, testes reproduzíveis, hipóteses e pendências; nenhuma operação de flash/execução no telefone.


## 2026-10-20 — Instalador Proton e contrato Samsung

- Seguido do_build.sh → build/ckbuild.sh na tag v6.1.0 (a0d7323): Image, DTB conforme variante, tabela Android, boot v3 e vendor_boot v3 com ramdisk/módulos. ZIP copia Image + vendor_boot para AnyKernel3 r9s; TAR usa boot/vendor_boot LZ4.
- Fixado o AnyKernel consultado em 59517ec. anykernel.sh aceita p3s, recompõe boot e grava vendor_boot. Branch flutuante/pasta local no build impedem atribuir automaticamente esse SHA ao ZIP publicado. Digest de release registrado, ainda sem comparação com upload.
- Conferidos mkbootimg, documentação ARM64 e head.S: offsets de contêiner/header não comprovam PC; Linux aceita EL1 ou EL2, enquanto R10 exige EL2. A imagem ELF R10 atual não é um substituto validado para uma Image ARM64 Samsung.
- Não há binário sboot/Harx/ABL na árvore pública para reanálise; notas/strings históricas não fecham handoff, RAM ou estado de caches. Ambiente de execução permaneceu indisponível; análise via fontes textuais GitHub, sem extração de ZIP nem execução de scripts.
- Corrigido ABL_EXTRACTION.md: modelo G998B, separação BL/AP e retirada de pressupostos ABL/U-Boot/flash. Matriz de evidências e critérios da próxima Image de diagnóstico em docs/loader-contract.md. README e referência Proton atualizados; payload e partições não alterados.


## 2026-10-20 — Contêiner S21R10 e conferência binária Proton

- Workspace reconstruído por clone da main. Comparado branch kilo/slim-fjord-u2q sem mesclar o estado anterior que remove correções/testes posteriores.
- ZIP publicado Proton baixado: SHA-256 confere com API release. Image possui magic ARM64, versão Linux 5.4.302 e PE/EFI stub; corrigida conclusão de que não seria Linux. DTB extraído passou no parser e foi recusado por NO_RAM. initrd-end estático 0x841fffff é exclusivo no binding, portanto não descreve exatamente 2 MiB. Hashes e procedimento em docs/proton-binary.md.
- tools/mkpayload.py gera S21R10 v1 a partir de ELF AArch64 identity-linked, FDT e cmdline; inclui extensão PT_LOAD/BSS/pilhas, sem reserva fictícia de 2 GB ou relocação implícita. Consumidor C inspeciona limites antes de devolver plano; não copia nem salta.
- Loader legado removido do caminho executável: passava boot_args XNU em x0 para um consumidor FDT e fazia cópias sem validação. loader_boot agora recusa; entrada shim padrão estaciona antes de BSS/pilha/MMIO. Código legado não validado continua explicitamente em quarentena.
- 59 casos de empacotador/consumidor/inspeção de headers passaram, com ASan/UBSan no consumidor C. Build de cinco ELFs R8-R10 e shim; integração R10 em uma CPU preservada. Não houve SMP do shim, chainload no telefone ou flash.


## 2026-10-20 — Revisão reproduzida do empacotador no branch kilo

- Conferido kilo/slim-fjord-u2q em 9dca396: produtor grava ELF bruto como segmento, usa kernel_end relativo, ignora função de leitura da entrada e presume 2 GiB. Na reprodução, os bytes que seriam executados começaram por 7f454c46, kernel_end=0x18000 e nsegs=1, omitindo a semântica dos dois PT_LOAD/BSS/pilhas do R10 atual.
- Validador antigo com ASan/UBSan retornou ALL CHECKS PASSED para esse artefato e heap-buffer-overflow para arquivo de quatro bytes. Consumidor main recusou o mesmo payload sem erro de sanitizer.
- Adicionado caso específico de kernel_end relativo: suíte atual 60 PASS. Conferido que run_r10 com QEMU_ARGS=-smp4 só imprime aviso e não executa QEMU; não há prova de SMP/fastboot por esse comando. Evidências completas em docs/branch-packer-review.md. Sem mesclar regressões do branch ou realizar operações no aparelho.


## 2026-10-20 — Carregador EL2 QEMU → main R10 de produção

- Criada etapa payload_stage separada: usa FDT confiável independente, reserva da janela completa e exclusões de fonte/FDT/firmware/pilha antes de zerar/copiar bytes exatos. FDT empacotado precisa coincidir com o fornecido pelo chamador. 17 casos host ASan/UBSan com buffers/canários e recusas sem escrita.
- Novo firmware QEMU em 0x44000000, com stack PT_LOAD de 16 KiB e container produzido do ELF R10 linkado em 0x40080000. A entrada exige EL2 e MMU/D-cache desligadas; manutenção de cache por VA/DSB/IC/ISB e x0=FDT/x1..x3=0 antes do salto. Não ligado ao shim Samsung.
- O harness compara a janela inteira contra os PT_LOAD/FDT antes do salto; depois confirma CurrentEL=EL1, g_fdt correto, boot_status=1 e pelo menos cinco IRQs do timer na main/dispatcher reais. Backend UART é o único dispositivo substituído por PL011 QEMU. Quatro recusas de contêiner/contexto preservam destino; uma quinta recusa entrada EL1 antes de BSS/pilha.
- Sockets locais foram bloqueados pelo ambiente; observação GDB adaptada para pipes, sem servidor de rede. Teste completo passou em uma CPU. Fixture QEMU descreve essa única CPU e inclui página reservada para injeção de falha. Sem SMP ou operação no telefone.

## 2026-10-21 UTC — revisão e organização

Conferida main b7185e4 e relidos README_Kernel/README_Platform anexados, com hashes em docs/samsung-reference.md. Criados índice de documentação, catálogo de scripts e aviso de escopo do recorte samsung_kernel. Preservados caminhos e toolchain offline; scripts DAY1/DAY2 e snapshot antigo identificados como históricos. Registrada a necessidade prioritária de BL HZC2, separada das evidências de execução ainda indisponíveis; não repetida a coleta Shizuku bloqueada. Resultados da nova execução e limites em docs/repository-review-2026-10-21.md. Nenhum flash ou upload de diagnóstico privado.

## 2026-10-21 UTC — BL recebido e PRs conferidos

BL HZC2 recebido: 12 membros LZ4, MD5 do TAR válido e hashes brutos registrados em docs/bootloader-hzc2.md. Encontradas referências de código a configure_dtb/Starting kernel e bloco BLR com x0=0x8b080000, x1..3=0 e destino 0x80080000 mais estado lido em memória. Inspecionada preparação condicional de SCTLR por EL; estado real, relocação e FDT final permanecem não provados. Nenhum firmware bruto publicado ou executado. API GitHub sem PR aberto; #2/#3 confirmados mergeados. Pedido anterior de BL atendido.

## 2026-10-21 UTC — continuação BL e resolução PR #4

Rastreado escritor do deslocamento do salto: serviço SMC 0xc200101c, seis bits do retorno w2 deslocados por 15; ramo de erro força zero. Localizado global do FDT inicializado com 0x8b080000 e construtor memory@/reg/device_type, com bancos dependentes de estado runtime. Encontrada chamada HVC para reservas, sem reinterpretar PSCI SMC como HVC. Evidência e limites detalhados em docs/bootloader-hzc2.md. PR #4 novo revisado e encerrado como substituído pela main; validador antigo reproduz overflow. Testes atuais: contêiner 60 PASS; QEMU um handoff/25 IRQs e cinco recusas PASS. Nenhum driver ou firmware modificado.

## 2026-10-21 — splits HZC2 e contraprova à premissa EL2

Detector fixado em 0c0acea reproduz BL1/EPBL/BL2/LK/monitor; limite de LK usa tamanho fixo, não footer independente. Primeiro BL de LK (sboot+0xec000) chama 0xf9b4c: retorno imediato se EL1; SPSR 0x3c5 e ERET nos caminhos superiores. Saltos/FDT anteriores pertencem a LK. Corrigidos offsets de strings e BL com extensão de sinal (0x1efcd0→0x1c4820, não chamada externa 0x1001c4820). Ferramenta standard library somente leitura inspect_sboot_hzc2.py aceita hash exato e rejeita três entradas inválidas. Relatório completo em docs/sboot-layout-hzc2.md; main mantém contrato EL2 sintético até adaptação fundamentada. Branch kilo f624360 traz apenas documentação nova, sem corrigir packer ou implementar SMP. Nenhum firmware bruto publicado.


## 2026-10-21 — diagnóstico independente de entrada

Preparado Image ARM64 pequeno que registra x0–x3, CurrentEL, DAIF, SCTLR do
EL atual, MPIDR, SPSel, SP e endereços efetivos em área interna de 128 bytes.
Sem pilha, periféricos, FDT dereference ou transição de EL; recusa gravação
com M/C ligado. R10 continua exigindo EL2.

`python3 scripts/test_entry_diag.py`: 6/6 PASS em QEMU, EL1/EL2 e offsets
0/0x8000/0x1f8000. Conferidos registro, código e sentinelas. O teste carrega
Image bruto e injeta as relocações via GDB; não executa o LK Samsung.
[Documentação](docs/entry-diagnostic.md) detalha campos, pré-condições e
recusas ainda não exercitadas. Nenhum novo arquivo necessário nesta etapa;
canal físico de observação e contrato de carregamento seguem pendentes.

## 2026-10-21 — console LK e chamadas finais

Rastreada a mensagem final por objeto/tabela/callback até 0xef4c0. Encontrado escritor da base 0x10540000 em 0xef3e0, distinto de UART1 no DTB. Documentadas dependências de estado, chamadas de dump após preparação de cache e ausência de prova do EL final. Inspector hash-bound ampliado; nenhum firmware ou driver alterado. Ver [evidências](docs/lk-console-handoff.md).

## 2026-10-21 — UART0 identificada na fonte

Kernel.tar.gz recuperado com o hash anterior. DTS identifica 0x10540000 como UART0, canal debug 115200/8, pinctrl gpg0-2/gpg0-3, status disabled. Driver/cabeçalho corroboram offsets USI e TX. LK tem ramo que bloqueia fallback serial e callback adicional ainda sem transporte identificado. Novo inspetor somente leitura reproduz a evidência da fonte; nenhum pacote completo ou firmware adicionado ao Git.

## 2026-10-21 — gate do console e roteamento MUIC

Identificada decisão ifconn_get_jig_status, tabela ADC MUIC e correspondência com JIG UART/USB na fonte. Consultado MAX77705 específico selecionado no defconfig p3s; documentados AP/CP e rustproof. Criado coletor read-only de atributos novos para rish, sem repetir FDT/iomem negados. Inspetor de sboot ampliado com tabela e destinos. Nenhuma observação física, alteração sysfs ou teste Android declarado.

## 2026-10-21 — relatório UART/MUIC recebido

Coleta v1 efetivamente executada no SM-G998B/HZC2 via shell Shizuku. uart_en
presente 0660 system:radio, valor bloqueado; seleção AP/CP e ADC indisponíveis;
attached_dev = No VPS. Mensagem cruzada com lookup negativo no driver, sem
inferir ausência física de cabo ou UART desabilitada. Hash e achados registrados
em docs/runtime-collection.md, sem publicar o arquivo bruto. Não solicitar
repetição desta coleta. Estado de entrada e transporte físico seguem pendentes.

## 2026-10-21 — callback de log em memória

Rastreado callback 0xff6c8 até região 0xf0010000/2 MiB, cursor header+0x200 e wrap +0x208. DTS e debug-snapshot corroboram os mesmos endereços/offsets; kernel pode preservar e exportar last_kmsg sob condições. Criado leitor offline com 6 reconstruções/limites e 7 recusas PASS. Nenhum dump runtime adquirido ou escrita feita em região reservada.

## 2026-10-21 — coleta limitada de logs preparada

Confirmados callbacks read-only last_kmsg/first_kmsg e sec_log na fonte. Criado coletor para rish com metadados, limite 2 MiB/5 s por arquivo e recusa de pasta existente. Fixture host passou leitura exata, limite, ausência e recusa de sobrescrita; Android pendente. Documentado que proc captures não são dumps físicos para o leitor de snapshot.

## 2026-10-21 — coleta de logs recebida sem interfaces acessíveis

Relatório completo do coletor de boot logs recebido, uid=2000. last_kmsg,
first_kmsg e sec_log ausentes/ocultos; nenhum ramo de captura executado.
Hash e limites registrados em docs/boot-log-collection.md. Não solicitar
binários inexistentes nem repetir coleta. A ausência observada não demonstra
ausência de logs na RAM. Continuam pendentes contrato de boot e observação.

## 2026-10-21 — cópia do kernel ligada ao destino KASLR

Rastreado setup do contexto para cópias boot header v2/v3, destino x23 =
0x80080000 + deslocamento. Cópias usam bytes kernel e tamanho do contêiner;
mesmo campo participa do salto final. Inspector ampliado e diagnóstico
testado em EL1/EL2 nos 64 offsets: 128/128 PASS em QEMU, sem executar LK.
Contrato de verificação, RAM/reservas e observação física continuam pendentes.

## 2026-10-21 — recusa de entrada com bit de cache ligado

Fixture QEMU independente configura SCTLR.C por MRS/ORR/MSR/ISB em EL1/EL2
e salta para a Image real. As duas entradas foram recusadas antes de alterar
registro/código/sentinelas; argumentos e SP preservados. Teste padrão passou
6 entradas aceitas + 2 recusas. M ligada e caches sujas não são cobertos.
Sem mudança no código/contrato do diagnóstico ou R10 de produção.

## 2026-10-21 — MMU ligada e roadmap persistido

Fixture renomeada/ampliada para entry_diag_state.S: tabelas L0/L1 fornecidas
pelo harness, bloco identidade read-only na RAM QEMU, MAIR/TCR/TTBR0/TLBI
por EL. AT/PAR confirma leitura e falha de escrita antes de entrar na Image.
Teste padrão: seis entradas aceitas e seis recusas C/M/M|C em EL1/EL2 PASS.
Registro, código, sentinelas, tabelas, argumentos e SP preservados. Nenhuma
mudança no diagnóstico de produção ou execução física. Roadmap no repositório
registra o marco e a prioridade do contrato de carregamento/observação.

## 2026-10-21 — kernel Exynos-2100 indicado pelo usuário

Consultado lineage-22.2 no SHA 37c14d86996a49edbea8953f2523b202546b8958, Linux5.4.290. Comparados 18 arquivos com o Kernel.tar.gz recebido: 13 idênticos. Clocks CAL/binding/pinctrl deram ligações UART0 concretas; escrita pinmux LK 0x10430080 diverge do GPG0_CON 0x10430120 derivado da fonte. Diff GIC só trata readback VGIC e falha de CPU PM. Manifesto e relatório integrados sem alterar drivers ou reivindicar teste físico.

## 2026-10-21 — auditoria dos offsets pinmux

Macro e núcleo pinctrl confirmam offsets diretos. Fonte 2100: GPG0_CON
0x10430120, pinos 2/3; LK altera campos 6/7 em 0x10430080. Este offset
é gpp4/4 pinos no mapa2100, mas gpg0/8 no mapa9820 da árvore: hipótese de
legado, não prova. Word 0x10430120 existe em sboot+0x30565c, consumidor
ainda não identificado. Inspetor ampliado; nenhum acesso MMIO adicionado.

## 2026-10-21 — pinmux UART0 compatível encontrado antes do LK

Busca MOVZ/MOVK no sboot inteiro encontrou 0x1d46c configurando
0x10430120, máscara ffff00ff, valor3300. BLs em17e4c/1d5ac; rotina1d59c
passa nominais26MHz/115200 à configuração UART0. É sequência independente
do word30565c, cujo consumidor permanece desconhecido. Novo achado permite
hipótese de pinmux herdado no LK, sem confirmar execução/persistência.
Inspector e documentação atualizados; nenhum MMIO ou driver habilitado.

## 2026-10-21 — clocks UART0 e nominal do wrapper BL2

Encontradas tabelas mux/div PERIC0 em30670/30680 e duplicadas369c8/369d8.
UART_DBG seleciona IP0_USER e encoded divisor2; bit4 IP0_USER é ligado.
Entrada160c0 chama wrapper1d4b4 com 133250000/115200, gerando divisor71
compatível com LK0x47. Caminho26MHz anterior é separado, sem claim de
transição temporal. Inspector e docs ampliados; frequência real não medida.

## 2026-10-21 — origem nominal PLL_SHARED2 e auditoria offline

Identificados writes TOP mux2/div0 em169a8/1699c, repetidos36544/36538.
Fonte CAL liga PLL_SHARED2_D2 à tabela799500000/M123/P2/S1. Cadeia /2/1/3
fecha133250000 e divisorUART71. Nova auditoria offline hash-bound valida
as seleções e aritmética, recusando fontes/firmware diferentes. Gates/QCH
continuam sem estado de handoff determinado; nenhum acesso físico realizado.

## 2026-10-21 — gates UART0 e dependência separada do PCLK

Corrigida a descrição de 0x104020b8: gate do sincronizador de reset, distinto
de IPCLK em 0x10402030 e PCLK em 0x10402060. PCLK usa BUS_USER; os outros
dois usam DIV_CLK_PERIC0_UART_DBG. QCH em 0x10403014 tem campos próprios.
Auditoria ampliada para quatro fontes fixadas por hash, extraindo endereços,
campos e pais. Passou o caso real e recusou alteração individual das quatro
fontes (5/5 verificações), compilação Python e diff-check. Busca de literais
não encontrou os quatro endereços no sboot; isso não exclui acessos indiretos.
Write 0x14ce7c com offset 0x20b8 usa buffer de pilha, não CMU comprovada.
Novo documento registra o mapa e os limites; nenhum driver ou MMIO alterado.

## 2026-10-21 — modelo verificável do layout LK v3

BUS_USER/PERIC0: fonte mapeia 0x10400600, TOP10cc/18c4/20cc; busca direta
ampliada não resolveu estado efetivo. Mantida a lacuna, sem novos writes.
Retomado o contrato de carregamento: cópias 12e7f8/12e848 concatenam vendor
e boot ramdisks em 84080000, sem padding no destino. Helper149188 apenas
registra ponteiro staging da região DTB; consumidor final ainda pendente.
Boot/vendor originais recuperados, LZ4 e raw conferidos pelos hashes prévios.
Novo check_lk_v3_layout.py lê somente, limita inputs, exige firmware HZC2 e
offset explícito; recusa truncamento, formatos/offsets fora do modelo e
colisões. Sete testes de host passaram, incluindo 64 cenários e negativos.
CLI stock offset0 reproduziu kernel29469184, vendorRD12017257, bootRD701558,
DTB em vendor+b77000. Extensão Image excede cópia em4507136 bytes, sem
prova de zeroing. Inspector, README, índice e roadmap atualizados. Nenhum
empacotamento, acesso ao aparelho ou teste físico foi realizado.

## 2026-10-21 — consumidor DTB, seletor e segundo merge DPM

Globalcd3560 registrado por149188 é lido por149030('DTB'); tabela de
trabalho emfb400000 e seletor148d68 ligados. Primeiro intervalo inclusivo
custom0/custom1; conversão BE se custom1_BE<=ff, caso contrário loads LE.
Merges14935c/1493d0 usam17a900 (UFDT inferido), copiados para8b080000.
DPM check-header é BL1493a0, distinto do MOV em14939c; auditoria de palavras
conferiu esse offset antes da publicação. Estado do ramo/revisão não observado.
DTBO e DPM originais conferidos pelos hashes prévios. Seletor novo passou
em seis testes de host com fixtures independentes, limites e dois encodings.
Suíte conjunta layout/seleção: 13/13. Conferidos 31 cenários stock e recusas
CLI para DPM incorreto/revisão sem correspondência; auditoria UART preservada.
Aplicados oito overlays de placa e depois DPM com fdtoverlay/libfdt1.7.2:
8/8 candidatos,35 propriedades DPM alteradas, UART/GIC/timer/PSCI mantidos,
nenhum nó RAM. Três logs reserved-memory ficam disabled e security fica0;
isso não prova causa da indisponibilidade de logs ou liberação da memória.
Relatórios JSON sem blobs, documentação e índices atualizados. UFDT Samsung,
edições dinâmicas, reservas e execução no aparelho permanecem sem validação.

## 2026-10-21 — chosen/initrd, reservas e origem do tamanho de RAM

Escritor v3 de chosen ligado aos tamanhos dos headers: início84080000,
fim84ca12df, duas células de4 bytes, sem padding entre os ramdisks.
Modelo v3 passou a emitir os bytes esperados e aceitar --fdt para comparação
parcial, sem declarar mapa/reservas/bootabilidade validados. Os oito candidatos
placa+DPM foram recusados por chosen antigo; cells reserved-memory2/1 conferidos.
Leitor Python comum reforçado para recusar propriedades e caminhos duplicados,
que antes eram sobrescritos no dicionário. Testes reproduzem ocultação de
chosen antigo por segunda propriedade/nó. Suíte conjunta: 19/19.
Construtor148770 consulta larguras de células, escreve reg e compatible;
documentados el2_code, earlymem por HVC e kaslr, além de extras no ramo modo5,
sem assumir execução/sucesso. Getter11b758 lê64 bits de02038848 e usa cache;
setter11b798 pode limitar esse tamanho, chamado no caminho DRAMSIZE de147310.
Nenhum valor real desses serviços, mapa completo ou estado final foi capturado.
Inspector, relatório stock, README, catálogo e roadmap atualizados; sem writes
no telefone e sem novos arquivos solicitados ao usuário.

## 2026-10-22 UTC — uH earlymem e Harx soc_info

Membros uh.bin/harx.bin descomprimidos do BL HZC2 recebido, com hashes e
consumo LZ4 conferidos; nenhum blob novo no Git. HVC 0x83000004 do LK ligado
ao registro do callback 0x6c3c no uH, aplicação 0/comando 4, construtor
0x3368, tabela 0x16000 e ponteiro 0xc1401708. O handler 0x1708 altera lista
e estado, calcula tamanho no ramo automático, aloca e grava base de 64 bits
e tamanho de 32 bits nos buffers previamente zerados pelo LK. Não é consulta
pura; não se observaram os intervalos ou o resultado real.

Harx consulta 0x8200012e e exige versão 0x66001000, com mensagens soc_info.
LK usa o identificador legado -0x12e com a mesma versão, sem tradução
comprovada entre IDs. O header do kernel dá nome SJTAG ao ID positivo;
registrada a divergência sem importar essa semântica para o BL. O getter
Harx também lê 0x02038848, exige múltiplo de 1 GiB e evita leitura sem cache
quando a MMU de EL2 está ligada.

Novo inspetor com biblioteca padrão, leitura limitada e hash obrigatório
para as três imagens; relatório JSON só com metadados e instruções. Três
testes de limites passaram e 19 testes LK continuaram passando. README,
índices e roadmap atualizados. Continuação: origem dos intervalos uH e
tradução soc_info. Nenhum arquivo extra solicitado, serviço executado ou
acesso ao telefone realizado.

## 2026-10-22 UTC — origem dos intervalos LK → uH

Referência ao wrapper 0x209a38 localizada por ADRP+ADD em 0xfb4e0/0xfb4e8,
passada como callback ao percurso 0x148c38 em 0xfb4f0. O percurso compara
o prefixo memory do nome, lê a primeira tupla reg como base64/tamanho32
big-endian e chama o callback por BLR em 0x148d2c. Não filtra device_type,
status ou traduz ranges; não percorre tuplas adicionais. A chamada seguinte
0xfb4fc entra no escritor de reservas e pedido earlymem. Wrapper sempre
retorna zero, sem comprovar aceitação pelo uH.

Novo check_lk_uh_ranges.py vinculado ao sboot HZC2 na CLI, leitura FDT de
até 2 MiB e modelo limitado a células explícitas 2/1, tuplas completas e
fim sem overflow. Essas verificações de host não são atribuídas ao LK.
Relatório conserva ordem e tuplas ignoradas; não simula alocação ou memória
livre. Oito testes novos passaram; total com LK/EL2: 30 testes de host.
CLI sintética passou e DTB base stock de 389876 bytes foi recusado por
ausência de bancos. Hash do vendor_boot raw conferido novamente.

Inspetor EL2 e JSON ampliados com chamadas, palavras e handler do comando 2.
README, índices e roadmap atualizados. Próxima lacuna: valores/ramos usados
para construir os bancos e tradução soc_info, sem novo arquivo necessário
ou execução no aparelho.

## 2026-10-22 UTC — retorno constante do serviço de memória Harx

Helper LK 0xf9320 ligado ao HVC OEM 0xc6000020, separado do namespace uH.
Handler Harx 0x1534 reconhece o ID e usa tabela i16 em 0xc9c0, relativa
a 0x1b0c. Índices 0/1/2 chegam a caminhos MOVZ/MOVK: versão 0xe1200100,
base 0xc0000000 e tamanho 0x01400000. Resultado gravado no contexto por
0x2128. O chamador exige versão e conserva os buffers apenas no sucesso.

Ramo 0xfaf38–0xfaf58 cria RAM até a base Harx e avança x19 para o fim,
omitindo condicionalmente 20 MiB até 0xc1400000. Sem afirmar que esse ramo
executou ou que o restante está livre. Escritor do flag relativo 0x487c90
localizado em 0xf90d8, antes do HVC 0xc6000040, posteriormente identificado
como registro de callback/buffer de crash; flag 1 não prova sucesso desse
registro. Soc_info Harx tem nomes impressos distintos para
quantidade reservada (índice 1) e tamanho Secure DRAM (índice 20); mantida
a lacuna da tradução para o identificador legado LK.

Inspetor ampliado com decodificador limitado de folhas constantes, tabela
assinada, verificação do destino de saída e metadados do ramo LK. Três
testes novos de decodificação/recusa passaram; com LK e EL2: 33 testes de
host. CLI conferida nas três imagens recebidas; JSON, README, índices e
roadmap atualizados. Continuam pendentes respostas soc_info/SEC_PGTBL e
estado efetivo de boot. Nenhum arquivo adicional solicitado, serviço
executado, driver alterado ou acesso ao telefone realizado.

## 2026-10-22 UTC — candidato sysfs de log Harx

Fonte exynos-el2.c identificou atributo exynos_el2_log, modo declarado 0644,
getter HVC 0xc6000043 e store separado que reseta cursor. Configuração
embutida na Image stock extraída entre IKCFG_ST/ED: 203018 bytes, hash
55dde3bb7c52e99eccdb82b925a4b831c03fd32a19a2b64bdf7bda993e92a2e1;
EXYNOS_EL2=m e páginas de 4 KiB. DTB base tem /el2_dynamic_lv3. Isso não
prova módulo carregado, probe bem-sucedido ou permissão do shell.

Header HVC e handler Harx ligam índices 3/4 ao RAM log c1200000/200000.
Getter bb0 atualiza cursor em c48/c6c; reset b8c é outra operação, nunca
solicitada pelo coletor. Corrigida a classificação antiga de c6000040:
registro de callback/buffer de crash, confirmado por 1bc8→da0 e store e10,
sem generalizar a falha desse registro para toda a inicialização Harx.

Novo auditor offline exige hashes do Kernel.tar.gz e imagens boot/vendor,
verifica seis fontes e gera metadados sem extrair caminhos. Coletor faz
uma captura nova de até 4096 bytes/5 s, sem loop, aliases adicionais ou
escrita/reset do atributo; pode avançar o cursor durante leitura normal.
Sete testes novos passaram, inclusive limite, pasta existente e timeout;
total com LK/EL2: 40 testes de host. Evidências JSON, README, roadmap e
índices atualizados. Resultado no aparelho pendente; nenhuma das coletas
rish bloqueadas foi repetida. Soc_info/SEC_PGTBL continuam sem valores reais.

## 2026-10-22 UTC — coleta Harx recebida: atributo presente, leitura bloqueada

Recebido report.txt de 807 bytes, SHA-256
9aacaa65650eba56609b1f5755073dee98742c2b28c6181fd4ed9a21a3f7fead.
Horário informado 01:21:21 UTC, sem confirmação externa do relógio. Sessão
uid=2000, contexto shell; modelo/build/bootloader confirmam SM-G998B/HZC2.
Nó /sys/devices/platform/el2_dynamic_lv3/exynos_el2_log existe, ls mostra
0644 root:root e tamanho 4096. Teste -r retornou falso: UNREADABLE.

Coletor encerrou antes de abrir o atributo; não houve captura, READ_EXIT
ou chamada do getter por essa execução. Não solicitar el2-log.txt nem
repetir a coleta. 4096 é metadado sysfs, não quantidade de log disponível;
0644 não identifica a causa da restrição. Não atribuir especificamente a
SELinux sem evidência de política/auditoria. Presença corrobora atributo
do driver, sem revelar RAM, SEC_PGTBL ou estado de handoff.

Metadados sanitizados separados da evidência estática; original não publicado.
README, hardware, guia de coleta, índice e roadmap atualizados. Somente
documentação/metadados: JSON e diff conferidos, sem rerodar os 40 testes de
host anteriores. Análise estática segue com os arquivos já recebidos.

## 2026-10-21 Campo Grande / 2026-10-22 UTC — SEC_PGTBL e LDFW

LDFW extraído do membro exato do BL, consumo LZ4 completo, tamanho 8388608
e hash 9d52a013bffde6f3d734e02a359ce9323a7db75878fce60569f5989b63e057fd
conferidos. Marcador CryptoManagerV50 em 0x30 e nome ldfw.img em 0x3fc09c;
sem atribuir semântica de carga/decriptação aos campos e sem recuperar handler.
Mensagens LK indicam dependência LDFW, não localização comprovada do provedor.

Chamadas SMC 0x82002060 índices 1/2 em 0xfae40/0xfae90 isoladas. Base usa
X0 com sentinelas de 64 bits e alinhamento 1 MiB; tamanho usa W0, descarta
bits superiores e tem sentinelas de 32 bits. Em 0xfaeac, AND X1,X21,#0xfffff
testa novamente a base normalizada, não o tamanho. Sob a preservação de
X21/W22 esperada pelo chamador, esse teste não rejeita um tamanho desalinhado.
O modelo conserva essa aceitação e oferece guarda aritmética adicional,
sem confundi-la com checagem LK ou autorização de memória livre.

Novo inspetor stdlib exige as duas identidades antes de emitir evidência ou
cenário. Respostas são opcionais, explicitamente hipotéticas, sem padrões.
Sete testes novos passaram: sentinelas X/W, truncamento, alinhamento, wrap,
limites de input e CLI com firmware incorreto. CLI original e exemplo
sintético conferidos; relatório sem cenário versionado, sem novos blobs.
README, hardware, catálogo e roadmap atualizados. Nenhuma repetição das
coletas bloqueadas ou alteração de driver/payload. Próxima lacuna continua
sendo o provedor e os valores efetivos soc_info/SEC_PGTBL.

## 2026-10-21 Campo Grande / 2026-10-22 UTC — contêiner LDFW e Unicorn

Aplicadas as propostas de análise estática/emulação aos arquivos já recebidos.
Percurso por magic 0x10adab1e e tamanho +0x4 recupera seis registros até
0x3fc000: CryptoManagerV50, fmp_fw_V20, drm_fw, srpmb_fw, hdcp_fw e tail_fw.
Cabeçalho comum cruzado com U-Boot fixado em 3d9115a; offsets de tamanho,
versão e nome corroborados pelo próprio LK. Loop em 0xf6658–0xf6694;
0xf66b0 chama wrapper 0xf60e8, SMC -0x500 em 0xf60fc, buffer fa000000 e
prefixo de 3fc000 bytes. É entrega ao monitor, sem execução observada.

Formato relacionado Exynos9830, commit 5142272, interpreta +0x28 como
cifragem e +0x44/+0x48 como início/fim exclusivo. Cinco registros têm flag 1;
DRM em 0x228000 tem start_smc_id 0x82002000 e intervalo 0x228150–0x23a5b0,
74.848 bytes. A diferença de 0x60 para a consulta é pista, não dispatch
recuperado. Ensaio offline limitado com a hipótese/chave pública 9830 não
validou plaintext; nenhuma imagem modificada foi gravada ou publicada.
Algoritmo/chaves/IV/base runtime do HZC2 continuam sem validação. Apresentação
original OffensiveCon 2022 corrobora LDFWs cifrados na arquitetura S21.

No tail em claro, conferidos cinco leaves AArch64 MOV W0,#0;RET. Não foram
atribuídos ao SEC_PGTBL. Novo parser stdlib limita input/registros/tamanhos,
rejeita intervalos malformados e mantém assinatura/provedor não verificados.

Unicorn 2.1.4 instalado fora do Git. Novo harness executa o chamador real
0xfae2c–0xfaec8 e ramos de erro com somente três páginas RX. Intercepta SMC,
exige argumentos conhecidos, fornece duas respostas explícitas, omite printf
e envenena voláteis; orçamento de 256 visitas/1s por cenário. 80 combinações
e 64 pares de seed fixa, total 144, coincidiram com X21/W20/W22/X27 do modelo.
O tamanho sintético 0x1000 com base 0xe0000000 manteve W22=1. Provedor não executado;
sem retorno real, MMIO, mapa de RAM ou alegação de estado do aparelho.

14 testes de host passaram, incluindo sete novos de parser/identidade.
Relatórios metadata-only atualizados/versionados; README, hardware, índice,
catálogo e roadmap revistos. As suítes anteriores R8/R9/R10 não foram
reexecutadas, pois seus arquivos não mudaram. Para recuperar especificamente
o handler falta DRM HZC2 em claro com origem verificável ou fonte equivalente;
o contêiner cifrado e os READMEs já enviados não precisam ser reenviados.
Nenhuma coleta bloqueada foi repetida, sem root ou tracing no telefone.

## 2026-10-21 Campo Grande / 2026-10-22 UTC — enum DRM e contexto dos retornos

Conferida a sugestão de smc.h no Kernel.tar.gz já recebido. Arquivo real:
include/soc/samsung/exynos-smc.h, 8105 bytes, SHA c896ed8086009ae3055c6ac6b3164744c9e7cf7286a0ad993eba2b4792b7db49.
Header público em Exynos-2100/universal2100, commit 37c14d8, é idêntico
(Git blob 45c8d284835868ed8e9970340590c3294aba9fbd). Enum drmdrv_result_t
contém 52 valores, confirmando a família 0x1001–0x100b proposta pelo usuário.
SMC_PROTECTION_SET=82002010 e SMC_DRM_FW_LOADING=82002011 também confirmados.
Esse header não declara a consulta 82002060 ou o carregamento legado -500;
definições não fornecem corpo seguro, chaves ou enum produzido pela consulta.

Chamadores ION HPA, MFC ops/PM e GPU conferidos na fonte recebida: operações
de proteção testam DRMDRV_OK. Não transferido esse teste para SEC_PGTBL,
que usa zero como inválido. No LK, resposta de -500 passa por W0 signed,
casos -1/1230/1231, prefixo de assinatura fdaa e desempacotamento de
tentativas/falhas em 16 bits. Wrapper efetivo escreve X0=fffffffffffffb00.
Palavras/strings e metadados de fonte registrados, sem executar o serviço.

Opção --drm-header nos inspetor/emulador requer identidade exata. Parser de
enum aceita somente inteiros explícitos e rejeita expressões/duplicidades,
sem eval. Os 52 nomes são catálogo de status, sem reclassificar dados de RAM.
Unicorn repetiu os 144 cenários básicos e mais 104 injeções hipotéticas das
52 palavras como base/tamanho: 248/248 coincidiram. Exemplo fornecido 1003
como tamanho mantém W22=1 e fim e0001003; não demonstra retorno real do DRM.

20 testes de host passaram (14 anteriores e seis de enum/contexto/hash).
Relatórios JSON e documentação atualizados. Nenhuma suíte R8/R9/R10 foi
reexecutada, sem mudanças nesses componentes. O harness contém só o chamador
Normal World com SMC interceptado: não existe RAM Secure descriptografada
nele para dump. ELF também não é requisito garantido para plaintext LDFW.
Sem novos pedidos de arquivos já recebidos, sem coleta/root/tracing no telefone.

## 2026-10-22 Campo Grande — DTS recebidos e reprodução da base HZC2

Recuperados os dois DTS enviados e conferida identidade com os membros
exatos do Kernel.tar.gz c5ad9994…86bf2: base 495720 bytes/586ca569…8ca8 e
overlay UNIVERSAL2100 rev11 234843 bytes/e623b6ed…e43a. Os originais ficaram
intactos. A compilação direta da base produziu 2249 nós, com apenas três
propriedades diferentes da base binária HZC2: /ems/pe-list/list@0..2/cpus.
Escapes como \04 e \07 consumiam dígitos da próxima string como octal.

Patch de três linhas troca essas representações por listas separadas por
vírgula. Aplicação com GNU patch a uma cópia e compilação DTC 1.7.2 -a 4
reproduziram todos os 389876 bytes da base de vendor_boot em 0xb77040,
SHA d75cd25518112ec3a64235497b33f2caf84d60e8080b92c17ef98774c439aa2d.
Caminhos/propriedades também comparados com o parser estrito. Transporte
LZ4 de boot/vendor consumido integralmente e hashes brutos conferidos.
Ferramentas Debian extraídas fora do Git, sem root ou alteração de binários
versionados. Avisos herdados do compilador foram contados, sem alegar
validação de todos os bindings ou efeito observado no scheduler do telefone.

Overlay genérico compilou e aplicado à base tem 3311 nós, UART0 okay,
UART1 disabled. A referência P3S r17 do mesmo pacote tem 3778 nós depois
da aplicação e ambas UARTs okay. Seu DTBO compilado difere do hash stock
da entrada 2, embora tenha o mesmo tamanho; não foi feita a comparação
das propriedades desse overlay com o binário stock. Metadados rev11/0x11
não determinam a revisão efetivamente selecionada no aparelho.

As duas aplicações fdtoverlay 1.7.2 conservaram GIC/timer/PSCI e não criaram
nós RAM. Mantiveram initrd 84000000–841fffff e foram corretamente recusadas
pela checagem LK v3, cujo modelo stock produz 84080000–84ca12df, fim
exclusivo. Inventário bruto de reserved-memory: 46 descendentes, 29 com
reg, 16 size sem reg e um contêiner. Não deduzir endereços de heaps, código
DRM em claro ou RAM livre a partir dessas declarações.

Patch pequeno, relatório JSON e reprodução documentados; README, índice,
hardware, referência externa e roadmap atualizados. Nenhum blob de firmware
ou DTS completo acrescentado ao Git. R8/R9/R10 não mudaram e suas suítes
anteriores não foram reexecutadas. Sem nova coleta bloqueada, pedido de
reenvio, flash ou teste físico. Próxima lacuna: ajustes dinâmicos de memória
e estado/valores efetivos do LK.

## 2026-10-22 Campo Grande — aritmética do construtor de bancos RAM

Seguido o construtor 0xfad60 e os blocos 0xfb670–0xfb7cc no sboot HZC2
identificado por SHA. Pacote BL já recebido recuperado, SHA/MD5 de transporte
e consumo integral LZ4 conferidos; sboot/uH/Harx brutos bateram as identidades
anteriores. Capstone 5.0.7 e Unicorn 2.1.4 usados fora do Git, sem firmware,
dependências ou novos toolchains binários acrescentados ao repositório.

Modelo novo recebe nove entradas explícitas. Versão soc_info é comparada em
W com 66001000; base X=-1 e quantidade W=-1 estacionam antes dos bancos.
Cursor usa soma X da base com quantidade truncada para W. Recortes Harx e
SEC_PGTBL ligados às chamadas 0xf1570, tamanhos calculados em W, sem atribuir
validação de ordem/overlap às subtrações. Escritor formata memory@%lx e
reg como base de 64 bits/tamanho de 32; ferramenta registra bytes se escrito,
sem executar editor, criar árvore ou afirmar sucesso da modificação.

Acima de 2 GiB, o laço começa em 0x880000000 e pede blocos inteiros de
0x20000000, contando por teto do restante/512 MiB. Último bloco não é
reduzido ao restante. Caso artificial de 2 GiB+1 deixa 1fffffff bytes além
do restante fornecido; caso de 12 GiB fornecidos pede 20 blocos altos.
Não foram inferidos total efetivo, disponibilidade ou defeito no aparelho.

Harness executa três páginas RX originais e pilha RW de 128 KiB. Intercepta
SMC, substitui getter/Harx/printf e envenena voláteis, preservando callee-saved
esperados. Salta FAEF4→FAF28 para omitir preparação FDT, MMIO do flag e os
ramos de bootargs; termina em FAF84 ou nas três paradas soc_info. Captura
argumentos dos oito pontos de chamada ao escritor sem executá-lo. Limites:
4096 visitas/1s por caso, guardas de PC/SMC; nada de MMIO físico ou Secure
World mapeado. Limite de 128 chamadas é da representação host, não do LK.

268/268 cenários coincidiram: 192 combinações, 12 de borda e 64 da seed
fad60. São 263 fases concluídas e cinco paradas; máximo 877 visitas e 128
chamadas. CLI com cenário explícito também conferida. 44 testes de host LK
passaram, incluindo 17 novos para limiares, wraps, recortes, células, JSON
limitado/duplicado/profundo, identidade e recusa de firmware incorreto.

Ferramentas, relatórios metadata-only e reprodução documentados; README,
hardware, índice, catálogo e roadmap atualizados. R8/R9/R10 não mudaram;
suas suítes não foram reexecutadas. Nenhuma coleta bloqueada repetida,
pedido de reenvio ou teste/flash no telefone. Respostas efetivas dos serviços,
sucesso do editor e FDT final continuam abertos.

## 2026-10-22 Campo Grande — novo roadmap e estado consolidado

Revisada a main a048682 e a evidência das entregas para substituir o roadmap
acumulado por um estado por frente, prioridades P1–P6 e critérios de saída.
Separados dois marcos: primeiro registro de entrada no S21 e R10 físico em
uma CPU. A Image diagnóstica só grava em seu próprio intervalo, não lê FDT
ou usa pilha/periféricos. Para esse marco basta comprovar a região inteira,
coerência, entrada, carregamento e leitura; FDT/memória e reservas confiáveis
continuam requisitos do R10, investigados em paralelo. Não inferido que esses critérios
já estejam atendidos ou que o diagnóstico possa ser executado agora.

Prioridade imediata definida como auditoria final de entrada/coerência do LK,
com canal de observação e memória dinâmica em paralelo. DRM cifrado foi
tratado como limite específico da análise do provedor, sem torná-lo condição
universal para o diagnóstico mínimo. Mantidos bloqueios de coleta Shizuku,
arquivos já recebidos e distinção entre respostas simuladas/estado real.

README e índice apontam para o roadmap como entrada de planejamento. Main
e zero PRs abertos conferidos pelo GitHub. Revisão somente documental:
links, estrutura e consistência das contagens conferidos; suítes anteriores
não reexecutadas. Nenhum código de payload, firmware ou arquivo recebido
alterado; modificação local preexistente de magisk.apk ficou fora da entrega.

## 2026-10-22 Campo Grande — helper de cache e argumentos finais do LK

Iniciada P1 do novo roadmap no sboot HZC2 já recebido e identificado por
hash. Seguidos 18a3a8, seletores SCTLR, percurso 18997c/189848 e limpeza
189db8. M=1 chama DC CISW por set/way e limpa M/C somente no EL atual;
M=0/C=1 conserva C. I e SCTLR dos outros níveis permanecem inalterados.
Não há mudança de EL nos caminhos suportados do helper. LoC e CCSIDR são
interpretados com campos legados; não inferida geometria A55/A78/X1.

Modelo novo recebe nove entradas explícitas e conserva sequência de
CSSELR/DC/DSB/ISB/DAIF/SCTLR. Harness Unicorn executa as instruções originais
desde FBDD4 até o BLR e para no alvo sintético antes do payload. MRS/MSR/DC
e barreiras são fornecidos/registrados, sem simular tradução, cache suja,
traps ou RES1/RAO/WI. São omitidas chamadas IRQ-disable, modo/saída e printf,
sob preservação do estado de sistema; voláteis são envenenados. Sem alegar
que essas substituições executem cache ou validem coerência física.

352/352 cenários coincidiram: 288 matriz +64 seed18a3a8, 174 com manutenção
e 178 sem; 64 deslocamentos de kernel cobertos. Máximos 2370 visitas e 266
operandos DC. 14 testes novos passaram para M/C/I, EL ativo, DAIF, operandos,
guardas JSON e identidade. CLI com cenário M=0/C=1 em EL2 também conferida;
SCTLR_EL1 não foi alterado. Argumentos finais condicionais X0=8b080000,
X1–X3=0, alvo=80080000+offset_u32 e LR=FBE18 foram reproduzidos.

Fronteiras mantidas: SMC -3ff em FBDD0 antes do trecho, printf e callbacks
mutáveis depois do helper (BR em 20c624 e BLR em 20c4dc). Corpo direto de
F29A0/MMIO conhecido não fecha efeitos de seus chamados. Mascaramento
explícito força só IRQ; não presume DAIF completo ou EL final no aparelho.

Protocolo arm64 de boot foi lido no Kernel.tar.gz recebido (booting.rst,
11898 bytes/bf8bf803…24c), e TF-A v1.5 consultado como referência primária,
sem atribuir ao upstream identidade com Samsung. PoC/coerência de sistema
continua pendente; I-cache ligada é admitida pelo protocolo de boot.

Ferramentas, hashes de trechos, exemplo artificial e relatórios versionados;
README, hardware, índice, catálogo e roadmap atualizados. R8/R9/R10 e a
Image diagnóstica não mudaram; suas suítes e os 44 testes LK anteriores não
foram reexecutados. Sem firmware/dependências novos no Git, coleta bloqueada
repetida ou teste físico. Alteração preexistente do APK ficou fora do commit.

## 2026-10-22 — referências HackiOS / XNU indicadas pelo usuário

Clonados separadamente hackios-xnu-kernel em 8e611870 e hackios-xnu-userland
em 906425b7. Revisão direcionada dos perfis, contrato de carga, GIC/PSCI,
retorno/logs, substitutos IOKit, init/ABI, montagem de imagens e frontend
AIR/Mesa. Alvos upstream redwood/Snapdragon e QEMU; kernel, UEFI e iOS não
foram executados nesta revisão. Resultados de interface
gráfica e corpus AIR permanecem relatos upstream.

Conferidos 7/7 hashes do prebuilt/SHA256SUMS; formatos Mach-O arm64 e EFI
AArch64 identificados. Exercitado common/new-device.sh com DTB base HZC2
verificado por hash e DTC 1.7.2: oito CPUs, shift 8, small_cores=0x0f;
GIC ficou TODO porque o parser cobre quatro ou pelo menos oito células,
enquanto nosso reg tem seis (endereço 2, tamanho 1). Saída gerada somente
na cópia externa, sem perfil executável adicionado ao S21-baremetal.

Registrados contratos distintos XNUP/Mach-O/boot_args/árvore Apple e
S21R10/ELF/FDT; stride GICR fixo 0x20000 e mapa de 1 MiB versus os 2 MiB
HZC2; timer virtual INTID27 versus físico INTID30 do R10; dependência de
UEFI/protocolos USB Qualcomm. Retorno/log em RAM e framebuffer com CPU são
referências úteis, ainda sem backend Samsung. write_logs pode gravar em
logdump no alvo upstream. AIR → NIR é oportunidade de pesquisa, sem driver
Mali fornecido pelo caminho freedreno/ir3.

Nova referência e manifesto de hashes publicados; README, índice e
roadmap incluem X0–X4 como frente de laboratório. P1–P6 e os requisitos
físicos foram preservados. Nenhum arquivo adicional solicitado, IPSW/SDK
baixado, código de payload modificado ou suíte R8/R9/R10 reexecutada.
Modificação preexistente do APK e arquivos temporários do toolchain
permanecem fora da entrega.

## 2026-10-22 — XNU no QEMU e objetivo Android/XNU

Usuário aprovou continuar com a possibilidade futura de escolher Android
ou XNU/userland iOS. Criado laboratório separado: UEFI Debian não Secure
Boot, loader/kernel HackiOS prebuilt nos commits e hashes já examinados,
APFS mínimo e programa Darwin próprio em assembly. GNU as/objcopy geram
texto sem SDK; empacotador fixo cria Mach-O estático de 16 KiB. Nenhum
programa Apple de userland, IPSW ou SDK foi usado. Kernel não recompilado.

Diagnóstico roda como /sbin/launchd apenas pelo nome exigido na entrada;
confere PID1/UID0, conteúdo exato/EOF de um arquivo APFS, select de 200 ms
e avanço de relógio entre 100 ms e 10 s, depois pede RB_HALT. Corrigido
argumento opcional X2 de gettimeofday após conferir kern_time.c da base
Apple: residual não nulo podia produzir EFAULT. Ensaio de calibração com
hello upstream terminava em panic ao sair de PID1; casos finais usam nosso
programa e encerram sem panic, voltando ao carregador.

Caso final positivo: 17 critérios satisfeitos, QEMU saiu 0. Controle com
mesmo executável e arquivo do mesmo tamanho, alterado em um único byte:
FAIL APFS fixture, QEMU saiu 0, harness saiu 1. Isso demonstra recusa mesmo
com encerramento normal; as fases posteriores não foram executadas no
controle. 13 testes de host passaram, separados das duas execuções QEMU.

Runner verifica entradas por SHA/revisão, exige UEFI testada e pasta nova,
cria NVRAM/FAT próprios e registra comandos, hashes, resultado e serial.
Publicados relatório e transcrições completas em texto com controles
escapados; hashes brutos separados. Sem novos binários, imagens ou
dependências no Git. README, índices e roadmap registram X1 concluído
com prebuilt e D0–D4 até eventual escolha de boot. P1/P2 Samsung mantidos;
nenhum teste no S21, menu de boot ou userland iOS executado. R8/R9/R10 e
firmware recebido não mudaram; suas suítes não foram reexecutadas.

## 2026-10-22 — contrato binário XNU e captura no arm_init

Avançado X2 no host: codec próprio de boot_args revisão/versão 2, árvore
Apple canônica e política conservadora de intervalos. Conferidos 736 bytes
de estrutura e 13 offsets com sizeof/offsetof em C LP64, usando boot.h
Apple fixado por hash sem alterações; dois includes alheios ao layout
foram substituídos por stubs. Quatro fontes Apple identificadas no
manifesto. Não houve build do kernel XNU.

28 testes de host passaram: codecs, truncamentos, limites/overflow,
duplicidades, memória incompleta, buracos/reservas/sobreposições e recursos
incompatíveis. Fixture Samsung preserva GICR de 2 MiB, oito MPIDRs e SMC,
mas sua RAM é sintética e não autoriza memória no aparelho.

Nova execução QEMU com kernel/loader/UEFI já conferidos, FAT/NVRAM próprios
e breakpoint de execução no arm_init do prebuilt. Leitura GDB sem alterar
registradores/buffers capturou 736 bytes de argumentos e 14800 de árvore;
decode/encode reproduziu cada byte. x0 era virtual no estágio C; PA foi
derivado da janela linear. Não é observação da entrada MMU-off ou Samsung.
Breakpoint removido, execução retomada: 17 critérios PASS, QEMU saiu 0.

Consistência de memória usa declaração explícita da fixture QEMU de 6 GiB
e protege o contêiner de entrada. Não capturamos o mapa completo UEFI;
trust_established e hardware_ready continuam false. Parser C R10 existente
com ASan/UBSan aceitou a estrutura da base HZC2, mas recusou sua política:
sem bancos RAM, 29 reservas e uma não resolvida. Nenhum plano de carga
Samsung gerado.

Publicados contrato, manifesto com hashes/comandos e scripts de teste/
captura; README, índices, roadmap e estratégia agora marcam X2/D2 parcial.
Próximo X2: tradução FDT → árvore Apple com proveniência, sem preencher
RAM desconhecida. P1/P2 físicos mantidos; nenhum anexo adicional pedido,
binário bruto versionado, shim habilitado ou operação no aparelho. Suítes
antigas R8/R9/R10 e do init XNU não foram reexecutadas. APK preexistente e
temporários do toolchain excluídos da entrega.

## 2026-10-22 — projeção FDT Samsung e correções de preparação HackiOS

Usuário trouxe relato GLM-5.3 de execução do userland iOS no QEMU, ainda
em andamento. Heads upstream conferidos: kernel 8e611870, userland 906425b7,
iguais aos commits já auditados. Não recebemos nessa mensagem print final
ou serial bruto completo daquela execução; os checkpoints gráficos
permanecem relato externo. Nenhum download iOS/SDK ou sessão GUI local.

Continuado X2: inspetor C de host expõe o parser R10 existente, sem defaults
de destino ou alteração de produção. Adaptador reutiliza também o leitor
FDT limitado; cruza intervalos GIC e MPIDRs/ordem, lê PSCI/clock/timer
virtual explícitos e registra propriedades de origem. Projeta somente
recursos na árvore Apple, sem RAMDisk, janela DRAM, estado de CPUs ou
identidade Apple. Bases MMIO não são usadas para tocar hardware.

Base HZC2 gerou fragmento de 1944 bytes, reemitido byte a byte. Preservados
oito MPIDRs, SMC, GICD/10000, GICR/200000 e 26 MHz nominais; físico INTID30,
virtual INTID27, flag Linux use-physical-timer. Sem bancos RAM e com 29
reservas/indicador não resolvido, não gerou plano de carga. Initrd
declarado [84000000,841fffff) foi conservado: tamanho 1fffff, sem arredondar
para 2 MiB. FDT base não é o resultado dinâmico do bootloader.

29 testes novos passaram com ASan/UBSan, incluindo composição positiva de
memória sintética, bancos acima de 4 GiB e recusas por RAM/reservas/PSCI/
CPU/timer/GIC/corrupção/sobreposição. LeakSanitizer desativado porque o
host instrumentado não permite inspeção de threads; demais sanitizers
ativos. API de candidato protege initrd Linux e buffers vivos, exige
declaração explícita de completude e sempre conserva hardware_ready=false.

Relato GLM aproveitado por reprodução independente: seis fixtures de jobs
mostram colisão em RWA_PACKED16 com variável ausente/presente e modos
0664 sob umask002, conservados pelo leitor APFS original com UID/GID0.
Renomear iterador preserva nomes; umask022 produz modos0644/diretório0755.
Quatro fragmentos Bash reproduzem/controlam falhas de drawable_test
ausente e timedatectl com set-e. Patch preserva whitespace, foi conferido
por git apply --check e bash -n e não altera o checkout externo. Não foi
executado build completo, APFS completo ou launchd/SpringBoard.

Documentados adaptação, patch, hashes e ensaios; fragmento inteiro incluído
em hexadecimal no manifesto. README/índices/roadmap/estratégia atualizados.
Próximo X2: integrar projeção ao caminho de carga do laboratório com
memória explícita e contraprovas. P1/P2 físicos mantidos; nenhum arquivo
extra solicitado, operação no telefone ou reexecução das suítes antigas.
APK preexistente e temporários do toolchain fora da entrega.

## 2026-10-22 — consumidor EFI dos recursos, executado no QEMU

Integrada a projeção ao carregador de laboratório: variante compilada do
loader upstream 8e611870, com validador C freestanding e entrada adtres no
XNUP. Cópia do fonte verificada por hash; checkout externo intacto. EFI
AA64 de 71680 bytes, compilada com Clang/LLD 19.1.7, sem SDK Apple. Kernel
continua prebuilt; somente o carregador foi recompilado.

Fixture FDT explícita declara uma CPU, 6 GiB, HVC, 62,5 MHz e GIC QEMU.
Perfil acrescenta PL011; fragmento Apple de 908 bytes. Parser C limita
payload/nomes/padding/duplicidades e bounds Mach-O; consumidor exige o
perfil, compara CNTFRQ/MPIDR e confere intervalos antes do salto. Não é
parser geral Apple, autenticação de executáveis ou caminho Samsung.

Reinício do ambiente perdeu dependências/ensaios temporários e reabriu um
checkout antigo. Main recuperada por fast-forward, clones fixados e
ferramentas recompostos. Baseline antigo reexecutado por essa mudança de
ambiente: 17/17. Nenhum arquivo adicional solicitado ao usuário.

Execuções finais: positivo 20 critérios PASS, incluindo as marcas nativas
de recursos/layout. GDB somente leitura em arm_init conferiu GIC, CPU,
PSCI, contador, I/O/UART e reemissão de 736/14800 bytes; removido breakpoint
e retomado até init/APFS/timer/RB_HALT/retorno normal. Cinco recusas:
fragmento truncado, frequência alterada, GIC incompatível, entrada duplicada
e comando Mach-O zero. Todas sem marca de cópia/salto/Darwin/init e com
recusa explícita, apesar de QEMU sair 0.

16 testes de host do mesmo C passaram com ASan/UBSan, incluindo todos os
prefixos do fragmento e recusa do fragmento HZC2. Duas compilações em pastas
diferentes no mesmo host geraram EFI de SHA72bf433f...; isso não é build
independente do kernel. Fixture/memória UEFI não descrevem o S21; mapa
completo de reservas do firmware não foi capturado. hardware_ready=false.

Publicados código, instruções, manifestos de build/ferramentas e seis
transcrições; README, índices, estratégia e roadmap atualizados. Artefatos
brutos e dependências fora do Git. P1/P2 físicos mantidos; sem operação no
telefone, userland iOS ou SMP. Suítes R8/R9/R10 não reexecutadas; fontes
de produção e temporários de toolchain preservados fora desta alteração.

## 2026-10-22 (2026-10-23 UTC) — reservas e mapa completo UEFI no laboratório XNU

Continuado o item de memória proposto ao usuário. Main de partida 729e7f0.
Identificada lacuna concreta: o loader evitava o payload ao escolher a
janela, mas não reservava sua memória. Variante agora exige os 64 MiB
convencionais e faz AllocatePages/AllocateAddress/EfiLoaderData antes da
leitura. Seleção da janela usa mapa validado e exige status/endereço exatos.

Novo C freestanding limita GetMemoryMap a 64 KiB, 1024 descritores,
versão 1 e stride 40..256 em múltiplos de oito. Confere overflow,
alinhamento, sobreposição, cobertura integral e política de tipo/atributos.
Não presume tamanho 40 para caminhar o mapa nem ordem dos descritores.
ABI do prefixo conferido por static asserts. Mapas completos capturados
antes da reserva do payload, antes da reserva da janela, antes da cópia
e na preparação do salto. Falha de mapa/posse provoca recusa.

Execução final: 80/82/82/82 descritores, stride 48. Payload
[f0000000,f4000000), janela [f4000000,1be000000), duas reservas com status
0. UEFI juntou ambas num descritor LoaderData; corrigida a exclusão da
janela no percurso de cache para recortar ambos os lados de um descritor
sobreposto. Nenhuma validação de cache Samsung inferida desse ensaio.

Runner cruza os mapas reais com boot_args/árvore obtidos por GDB somente
leitura. RAM/reservas para essa conferência vêm de GetMemoryMap, não da
fixture FDT. Todos os segmentos, ramdisk, árvore e argumentos cobertos.
Mapas emitidos sem filtros, byte a byte em hexadecimal, após retorno ou
recusa; a última captura é usada na manutenção de cache, sem alocação ou
emissão dos mapas entre ela e o salto. UEFI continua residente, sem EBS.

Nove execuções finais PASS: positivo com 22 critérios; cinco recusas
anteriores de recursos/payload; três falhas de memória via APIs UEFI reais
em binários de teste separados (payload ocupado, página da janela tomada
por BootServicesData e página do payload devolvida). Cada falha exige
sucesso da API provocadora, recusa específica e ausência de cópia/salto/
Darwin/init. Positivo retomou até PID1/APFS/timer/RB_HALT/retorno normal.

22 testes novos de memória/evidência passaram, incluindo o mesmo C com
ASan/UBSan e verificador Python independente. Reexecutados os 16 testes
dos recursos, todos PASS. LeakSanitizer desativado pelo host instrumentado.
EFI normal final: 75264 bytes, SHA256
510b1dcb693a93db2de3ea2707884b18bac2533c1656cd7e7371a1f3d6b33430.
Kernel continua prebuilt; loader recompilado e init próprio reaproveitado
do baseline verificado.

Publicados nove logs completos, manifesto com hashes/comandos e guia de
reprodução; bytes dos mapas reconstruídos das transcrições e comparados
aos binários da execução. README/índices/roadmap/estratégia atualizados.
O registro é do mapa reportado pela UEFI naquele instante: não autentica
imagens arbitrárias, não prova preservação anterior do payload nem memória,
entrada, caches ou observação Samsung. P1/P2 físicos continuam abertos.
Nenhum arquivo adicional solicitado, flash, interface iOS ou SMP.
R8/R9/R10/shim e baseline anterior preservados; sem repetir essas suítes.


## 2026-10-23 — ramfb: prebuilt confirmado, correção e capturas reais

Novo relato GLM informa interface iOS funcional com bypass do ramfb no
loader. Prints/log bruto daquela sessão não recebidos; teste subsequente
do fluxo original ainda incompleto. Atualizado o estado externo sem
convertê-lo em reprodução local de iOS ou evidência Samsung.

Workspace restaurado com checkout anterior; main recuperada por fast-forward.
Fontes e toolchain recuperados pelos hashes publicados. Baseline XNU com
init próprio repetido: 17/17. O prebuilt original SHA9749fa6c... declara
800x600 após mudar o ramfb a 1125x2436. Desmontagem confirma print sem
releitura após gatilho; QMP somente leitura encontra control=0 em RAM.
A fonte original recompilada com Clang19/O1 funciona: falha demonstrada
por versão do binário, não generalizada a qualquer compilação.

Correção fonte: volatile, barreiras, leitura limitada da conclusão,
EFI_DEVICE_ERROR em erro/timeout; SCREEN só atualizado no sucesso.
Seis casos QEMU: prebuilt, rebuild original sem instrumentação, original
com padrão, corrigido com padrão, erro real por seletor somente leitura e
timeout por gatilho omitido. Todos com critérios satisfeitos. Captura PNG
nativa; PPM do QEMU tinha padding de linha e foi abandonado como formato
de captura para evitar diagonais artificiais no leitor de imagens.

Builder EFI do S21-baremetal aplica a correção; consumidor com mapas UEFI
retomou XNU/init/APFS/timer/RB_HALT com 22/22 critérios. Sem relaxar perfil
headless do verificador. Patch independente conferido com git apply --check.
Publicados manifesto, sete seriais completos, trecho de desmontagem,
capturas reais e guia; README/índices/roadmap atualizados. Nenhum novo firmware
necessário. Próximo gráfico: contrato/reserva do framebuffer com kernel,
então userland/interface. P1/P2 físicos continuam abertos.


## 2026-10-23 — contrato de vídeo no XNU e propriedade do framebuffer

Novo perfil explícito XR24, 1125x2436/stride4500/depth32/display1.
C ligado ao EFI confere geometria/overflow; binding guarda a alocação
bem-sucedida do ramfb. Antes da cópia e no mapa final, exige LoaderData WB,
sem atributos proibidos, separado do payload e da janela. boot_args também
conferido; padrão headless do verificador permanece recusando vídeo não
declarado. Python cruza os seis campos capturados com binding e os quatro
mapas brutos, inclusive a última página arredondada.

QEMU: captura somente leitura em arm_init EL1, 736 bytes/árvore completa
reemitidos; PNG nativo1125x2436. Campo base1bdced000, 10962000 bytes pixels,
reserva10964992 (a75000). Janela f4000000+ c8000000, sem sobreposição.
Retomada confirma MiniIOMobileFramebuffer1125x2436 sobre painel1125x2436,
PID1/APFS/timer/RB_HALT/retorno. 25/25 critérios com vídeo e 22/22 sem vídeo.

Três builds negativos recusados antes da cópia/salto: stride+1, SCREENbase
no payload e página do framebuffer ocupada via APIs UEFI reais com status0.
Uma tentativa anterior terminou no banner UEFI e foi recusada por ausência
da alocação; causa não estabelecida. Log incompleto preservado, sem contar
como negativa bem-sucedida. Execuções finais em invocações individuais,
sem retry automático: todos os cinco cenários passaram. Na conferência
final, dois logs paralelos divergiram dos hashes registrados; descartados
como evidência e reexecutados sequencialmente com arquivos íntegros.
Não foi atribuída uma causa não demonstrada a essas divergências.

12 testes novos do vídeo mais 28 de contrato e 22 de memória: 62/62.
Publicados manifesto, cinco seriais completos, testes, argumentos/árvore
binários capturados e PNG; README/roadmap/índices atualizados. Kernel ainda
prebuilt, init próprio, UEFI residente. Sem SpringBoard/input/iOS local,
SMP ou Samsung. Próximo gráfico é preparar/reproduzir o userland com
revisões, imagens, patches e interação identificáveis. P1/P2 físicos abertos.


## 2026-10-23 — disco residente no consumidor EFI restrito

Descritor binário `resident` versionado, preservando os quatro itens XNUP
obrigatórios e a cmdline restrita. Payload reservado antes do GOP; com
residente, janela inteira reservada antecipadamente. O primeiro acesso ao
cabeçalho exige EfiLoaderData para a imagem inteira; não é autenticação APFS
nem prova do estado anterior à aplicação EFI.

Dois discos conferidos no C antes da cópia/salto e pelo leitor Python na
árvore capturada: residente em md0, payload pequeno em md1. A prova usou
4 MiB de APFS próprio como residente e 16 KiB de zeros como md1; PID 1,
arquivo APFS, timer e retorno passaram. Capturamos boot_args, árvore e
primeiro bloco APFS em arm_init, com GDB somente de leitura.

Seis casos residentes passaram (29/30 critérios nos positivos sem/com vídeo,
quatro recusas); três regressões passaram (25/22 critérios e recusa de
framebuffer em 7 critérios). Os 62 testes de host passaram. Registramos a
fase de aquisição do framebuffer para conferir páginas convencionais antes
e EfiLoaderData depois, mantendo a política dos registros históricos.

Uma repetição parou ainda no firmware UEFI por timeout de 90 segundos;
o log anterior à aplicação foi preservado e excluído dos PASS. O retry
com diretório/NVRAM novos passou. Não atribuímos causa ao guard.

Ver [contrato e reprodução](docs/xnu-resident-contract.md) e
[relatório/hashes/mapas](docs/references/xnu-resident-20261023/report.json).
O userland iOS completo pelo consumidor restrito continua pendente de perfil
explícito, memória e nova evidência de interface. Nenhum teste Samsung foi
realizado nesta etapa.


## 2026-10-23 — perfil iOS no consumidor EFI validado

Perfil XNUP opcional de 32 bytes: versão/ID/epoch/reservado, tag restrita,
residente maior que 1 GiB e até 3 GiB, imagem pequena de até 8 MiB. O C gera
uma CPU, timer de retorno de 900 s e input virtio; nenhum argumento livre.
7 GiB declarados, pelo menos 1 GiB de folga real após topOfKernelData.
Recusa de 6 GiB antes de reservar a janela e ler o cabeçalho residente.

Captura somente de leitura em arm_init: boot_args/árvore/header APFS via
GDB e buffers UEFI/claims/perfil/framebuffer via QMP pmemsave. Mapa de
símbolos e base efetiva identificam as células. O leitor independente
recalcula reservas, discos md0/md1, folga e vídeo. Replay e quatro
adulterações com checksums atualizados foram exercitados. 74 testes de
host passaram; três recusas nativas com o mesmo EFI e compatibilidade
residente gráfica (30 critérios) e embedded headless (22) preservados.

A primeira tentativa revelou uma representação otimizada de frame_size:
o compilador guardava booleano e reconstruía a constante no C. As células
de observação passaram a volatile uint64_t. Outra tentativa mostrou a
interface, mas o observador cortou a reimpressão após retorno do kernel;
o prazo externo passou a ser 900+300 s após a retomada, mantendo o limite
nativo de 900 s. Uma sessão posterior se perdeu entre turnos, sem relatório
final. As três tentativas não contam como PASS completo.

O runner passou a exigir retorno nativo razão zero e quatro snapshots
reemitidos idênticos à captura inicial, além do contrato e processo zero.
Esses são os mapas da preparação, não um mapa novo após o userland.
O resultado final é registrado no manifesto e guia desta entrega.

Execução final aceita: 1024,6 s totais, retorno nativo de orçamento observado,
razão zero e QEMU zero. Os quatro mapas reemitidos coincidiram byte a byte,
com stride/versão/chave/claims iguais aos capturados na entrada. Replay do
pacote preservado e quatro controles semânticos passaram novamente.
SpringBoard, Ajustes, Geral e Sobre foram inspecionados individualmente;
Sobre exibe 16.5 e identidade iPhone X sintética. A confirmação humana fica
separada do campo automático de GUI. EFI efetivo na ESP, payload e todos os
bytes do backing residente conferidos contra os hashes identificados.

README, roadmap, índices e ferramentas atualizados. UEFI permanece ativo,
kernel prebuilt externo, sem rede/discos do host e sem teste Samsung.
Não foi necessário novo arquivo do aparelho nesta etapa QEMU. P1/P2 físicos
continuam pendentes; em consulta final, não há PR aberto no repositório.


## 2026-10-23 — grafo estático das chamadas finais LK HZC2

BL recebido recuperado e conferido pelo SHA-256 original; sboot exato 4 MiB.
Inspetor stdlib vinculado por hash, limite 8192 PCs, decodificador restrito de
controle e parada antes do BLR do payload. Grafo direto: 421 palavras; expansão
dos templates conhecidos: 1834 palavras/31 BL/18 saídas indiretas. Tabela de
91 halfwords com sinal e 26 destinos, 15 BLR do formatador e duas fronteiras
mutáveis (operações/lista) preservadas como hipóteses, sem completude runtime.

MRS SCTLR_EL1 em dois helpers de sincronização e preenchimento; DC ZVA
condicional, SEVL/WFE, máscara IRQ condicional e UART em polling sem timeout.
Nenhum MSR na forma de registrador ou ERET/SMC/HVC nos nós expandidos. Isso
não prova progresso nem preservação por callbacks não limitados, traps/MMIO
ou serviço seguro. Em EL2, SCTLR_EL1 pode divergir do SCTLR limpo pelo helper.

SMC anterior ligado ao wrapper SMC #0/RET, sem resultado testado pelo chamador.
Despacho de -0x3ff não localizado. Veneer do monitor aponta a helper/vetor que
não foram validados como plaintext nos bytes recebidos; hashes/palavras no
relatório, sem atribuir cifra por entropia ou executar código seguro.

GNU objdump 2.44 coincidiu em todas as 1834 palavras e 395 destinos relativos;
recortes direto e IRQ também conferidos. 15 testes novos e 14 regressões do
helper: 29 PASS. Não repetida a emulação 352/352, sem mudança em R10/diagnóstico
ou teste físico. README/roadmap/índices atualizados, inclusive um parágrafo
antigo que ainda tratava a interface QEMU já concluída como etapa futura.
Marco A ainda exige posse/coerência, carregamento e leitura dos 128 bytes.


## 2026-10-23 — pedidos BL2 do monitor e mutações da lista LK

Inspetor stdlib vinculado ao sboot HZC2 exato, sem executar serviço seguro.
Wrappers 0x16500/0x36218 byte a byte iguais (52 bytes): X0=-0xe7,
X2=0x40000, X3=0xe8000000; X1=0x1b61 para W0=0, 0x36c para W0=0x20,
zero nos demais modos. Correlações com 0x36c000/0x36c200 e intervalo
candidato de 0x40000 bytes não demonstram unidades, leitura, cópia ou
decriptação. Chamador testa W0 e estaciona se não zero; retorno real aberto.
Pedido posterior -0xe8 e palavras brutas do cabeçalho preservados sem
atribuir papel runtime a X3 ou propriedade de memória aos literais.

Busca ampliada de BL para B/BL encontrou inserção por salto de cauda em
0x16f6e4 e remoção em 0x16f714, objeto 0x31e5c8/callback 0x16f018.
Gate 0x170750 retorna zero; wrappers não alteram a lista e corpo do callback
retorna cedo sob instruções inalteradas e chamada normal. Helpers de lista
ligam/desligam campos 0/8 sem escrever callback +16. Sem prova geral de
aliases, escritores indiretos, imutabilidade da tabela ou lista completa.
Grafo histórico de 1834 palavras mantido com bindings explícitos.

Consulta LK -0x12d usa buffer de 180 bytes e imprime informações do monitor;
não é dump plaintext do handler -0x3ff. IDs -0xe7/-0xe8/-0x12d/-0x3ff
separados. Nenhum serviço foi mockado como retorno real ou executado.

14 testes novos + 15 regressões do grafo: 29 PASS. GNU objdump 2.44
coincidiu nas 160 palavras e 31 destinos relativos dos blocos selecionados;
dados de tabela/cabeçalho excluídos da contagem. Evidência JSON, linhas
GNU e saída de testes versionadas, sem incluir firmware. README/roadmap e
índices atualizados; nova nota detalha premissas e lacunas. Sem mudança em
R10/diagnóstico e sem repetir ensaios QEMU ou coletas shell bloqueadas.
Próximo: provedor seguro e escritores indiretos, observação física em paralelo.


## 2026-10-23 — origem X2 do modo BL2 e campos herdados de -0xe6

Getter -0xe9 ligado ao veneer que zera X2, faz DSB/SMC e move X2 para X0.
Inicialização de X2 não é resposta medida. Seletor W confere truncamento,
LSRV módulo 32, subtração/limite sem sinal e tabela de onze bytes; quatro
modos possíveis (0, 0x14, 0x20, 0x40). Entrada X2 opcional sempre explícita
e marcada como hipotética. Sequência -0xed opcional, -0xe6/teste W0, store
MMIO intermediário e -0xe7/teste W0 preservada sem executar os serviços.

Intérprete restrito do construtor original -0xe6, até o BL do veneer,
reconstrói argumentos e stores em dicionário de 28 bytes. Modo 0x14 não
escreve +0x18; 0x40 não escreve +0x10/+0x14/+0x18. Campos mantidos como
null, sem inventar memória inicial ou contrato do provedor. Limite 64 PCs,
recusa de loops/escapes, registradores desconhecidos e stores fora da janela;
pilha/prologo abstraídos após conferência, sem memória física acessada.
Correlações dos valores com intervalo LK não definem unidades ou operação.

ADR EPBL para VBAR candidato 0xe800 conferido; primeira palavra 831dc011
apresentada como indefinida pelo GNU, sem despacho seguro plaintext ligado.
Não atribuir cifra/semântica por aparência. Busca ADRP+ADD limitada encontrou
cinco referências selecionadas, inclusive célula stdout e tríade inicial
com o mesmo ponteiro. Não é censo geral de escritores/aliases em execução.

24 testes novos e 14 regressões: 38 PASS. GNU 2.44 coincidiu em 116 palavras
e 25 destinos de código; vetor bruto excluído dessa contagem. Conferência
GNU não é segunda execução independente do modelo. Relatórios e testes
versionados, README/roadmap/índices atualizados. Sem alteração R10 ou nova
execução QEMU/Samsung; serviços seguros, estado físico e leitura continuam
abertos. Nenhum novo arquivo necessário para esta investigação estática.


## 2026-10-23 — estado anterior do descritor: cópias fixas e limite LK

Checkout restaurado do GitHub após manutenção do ambiente; pacote BL original
recuperado e conferido pelo SHA-256 5b48c27798b103ec906112fc4baad1aacd8d39c970dae6c478d3bd559e2cf31f.
sboot descomprimido com tamanho/hash originais, sem alteração de firmware.

Inspetor vinculado por hash confere sete helpers BL2: três LDR X literais,
corpo de cópia W/pares X, CMP/B.LT e DSB/ISB/RET exatos. Intervalos positivos
divisíveis pelo passo, sem tocar memória física. Nenhum destino alcança
[0xe7ffe000,0xe7ffe01c). Isso exclui esses corpos/literais, não stores
arbitrários, preparação anterior ou efeitos seguros. Inicializador não localizado.

Construtores 0x1643c e 0x36154 têm os mesmos 140 bytes; modelo anterior
reproduz argumentos/campos e as mesmas lacunas nos quatro modos. Censo B/BL
alinhado encontra uma chamada direta ao primeiro e nenhuma ao segundo; não
prova duplicata inalcançável. Scan restrito MOVZ/MOVK encontra quatro
testemunhos para o descritor e quatro LK para 0xe7fffe00, valor distinto
0x1e00 acima, usado em limites SUB/CMP/branches e não em stores nesse recorte.
Nenhum dos dois valores aparece como literal LE contíguo de quatro/oito bytes;
não é prova contra outros encodings, aliases ou ponteiros externos.

16 testes novos + 24 regressões: 40 PASS. GNU objdump 2.44 coincide em 165
palavras/23 destinos relativos e 21 endereços de literais dos helpers.
Relatórios, saída de testes e nota com intervalos publicados; README, índices
e roadmap atualizados. O resultado é delimitação de hipóteses, sem preencher
campos desconhecidos ou aumentar prontidão física. Nenhum ensaio QEMU/Samsung
repetido. Serviços seguros, posse/coerência e recuperação do registro abertos.


## 2026-10-23 — preparação EPBL e dispatcher comum parcial

Prefixo legível liga chamada condicional 0x3044 à preparação 0x312c,
antes do candidato VBAR 0xe800. Flag externo e marcador SUCC podem pular
a preparação; STAR/FAIL e ramo de falha preservados sem execução.
Pedido 0x3878 -> 0x4248 -> 0x3ad4 usa origem=destino 0x02028700,
extensão 0xb6e0. MMIO na base 0x18330000 alimenta buffers; status
internos 0x1106/0x1107 não foram atribuídos aos retornos dos SMC.

Hipótese nominal de delta 0x02024000 consistente com ponteiro/version
em 0x4540 e registros EBRS/EBHS; mapeia o pedido para [0x4700,0xfde0).
Não é endereço físico medido ou reserva. Um ensaio exploratório de
SHA384/SHA512 + AES-CBC, com variantes de comprimento/byte order, não
produziu correspondência ao registro comparado sob hipótese SHA256.
Nenhum plaintext verificado foi recuperado; essas tentativas não foram
usadas para declarar algoritmo, chave, falha do firmware ou PASS.

Dispatcher comum 0x4424 normaliza prefixo FFFF por complemento+1 W e
OR 0x82000000. IDs -0xe6/-0xe7/-0x3ff/-0x500 continuam comandos
distintos, owner 66 nos exemplos. Guarda 0x43d8 testa bit 30 e recusaria
negativos se a chamada entrasse por ela; vetor/entrada efetivos não ligados.
Classificação via byte em ponteiro nominal 0x02034280, zero no arquivo
não é valor runtime. Bit 7 recusa; demais classes selecionam ponteiro
em slot de 32 bytes baseado em 0xe410, BLR X15 em 0x4494. A janela
conservadora [0xe410,0xf410) fica dentro da região candidata in-place.
Sem interpretar seus bytes como bindings runtime ou inventar handlers.

18 testes novos + 16 regressões: 34 PASS. GNU objdump 2.44 coincide em
311 palavras e 46 destinos relativos dos dez blocos prefixos; região
candidata/tabelas excluídas da contagem de código validado. Inspetor
stdlib, relatórios, testes, README/roadmap/índices atualizados. Nenhum
serviço seguro/MMIO executado, sem alteração de firmware/R10 ou teste
QEMU/Samsung. Próximo limite: entrada vetorial e transformação/preparação
verificável antes de resolver handlers; observação física segue em paralelo.


## 2026-10-23 — fronteira do prefixo EPBL e segundo produtor VBAR

Veneer ADR X30/B/RET confere continuação 0x3028. Grafo estático restrito
a [0x3000,0x4540), orçamento de 2048 PCs e cortes em [0x4700,0xfde0).
1182 instruções, 13 arestas diretas à região pendente; passos após BL
sob hipótese de retorno normal, ambas alternativas condicionais. Uma tabela
de quatro bytes 03 00 00 02 expande BR X9 a três destinos. BR X0 mantém
fronteira conservadora; helper MOV X0,XZR/RET não foi propagado para podar
condicional. Sem prova de viabilidade ou progresso. Dispatcher não visitado
por esse grafo direto não significa inalcançável por exceções, que são omitidas.

Segunda escrita VBAR em 0x4358, literal 0x02032800 em 0x43c0, concorda
com ADR relativo ao candidato 0xe800: delta 0x02024000. Caminho contém
BL 0xc9ec antes do writer e é parcialmente pendente. Janela de 16 vetores
[0xe800,0xf000) inteiramente na região pendente; entradas não vinculadas.
Janela conservadora dos slots não prova 128 descritores válidos alocados.

Referência primária s5p-sss.c do repositório Exynos-2100 fixada no commit
37c14d86996a49edbea8953f2523b202546b8958, blob recalculado
86a13b738c2deb168edf749b3268e57131bca22e. Compatibles s5pv210/exynos4210/
exynos5433-slim, offsets HASH distintos e definições antigas; não basta
para importar protocolo/algoritmo/chave do EPBL. Fonte não prova binding
no HZC2. Metadados e diferenças publicados, sem copiar o driver inteiro.

18 testes novos + 18 regressões: 36 PASS. GNU objdump 2.44 confere todas
as 1182 palavras/138 destinos e SHA do índice PC/palavra. Relatório guarda
intervalos e todas as saídas pendentes. README/roadmap/índices atualizados.
Nenhuma transformação, execução MMIO/firmware ou novo teste QEMU/S21.
Avanço seguinte depende de preparação/ligação verificáveis ou observação,
não de repetir modelos com respostas seguras inventadas.

## 2026-10-23 — protocolo EPBL: buffers, palavras DMA e resultados

Passo 1 solicitado após revisão da main ff90d419. BL original recuperado,
SHA-256 do pacote e sboot conferidos; nenhuma alteração de firmware.
Novo inspetor stdlib e conferidor GNU, com recortes/hash obrigatórios.

Rastreio liga seed de 32 bytes (candidato 0x469a) ao scratch de 128 bytes,
32 words enviados ao MMIO e 12 words lidos: primeira saída de 48 bytes.
Os primeiros 32 viram material da operação seguinte; os 16 restantes vão
ao campo IV. Request origem=destino 0x02028700, extensão 0xb6e0, modo 1,
direção 1, controle 0xfab. AES-256-CBC é inferência corroborada pelos bits
SSS publicados; não binding HZC2 ou material real recuperado.

Pares origem/destino do consumidor demonstram ordem alto32/baixo32/tamanho.
Aplicá-la às palavras 0/0x1fc00/0x3fc da primeira etapa indica candidato
[0x1fc00,0x1fffc), 1020 bytes. Essa interpretação corrige a leitura inicial
exploratória de endereço zero/tamanho 0x1fc00. Palavras brutas e inferência
ficam separadas; não se declarou ROM, fusíveis, RAM ou conteúdo conhecido.

Wrapper zera somente contadores do contexto; neste percurso eles evitam
ler estado não inicializado. O ramo final lê oito words/32 bytes e os
compara ao candidato EBHS+4. Status internos e cinco polls limitados foram
conferidos; DMA tem releitura após o limite. Nenhuma duração física inferida.

Fontes primárias SSS/Exynos9830 fixadas por commit/blob. Um ensaio com a
chave/IV públicos Exynos9830 não coincidiu com o registro sob hipótese
SHA-256; não gerou plaintext verificado ou binário publicado. Fonte HASH
correspondente, dados da entrada e saída real de 48 bytes continuam abertos.

33 testes novos + 36 regressões: 69 PASS. GNU 2.44 coincide em 1095 palavras,
114 destinos e 177 endereços/larguras/operações MMIO (38 leituras/139 escritas).
Conferidor independente interpreta texto GNU para endereços; não executa
fluxo de buffers ou hardware. Documentação/índices/roadmap atualizados.
Sem novo QEMU/S21, sem mudança R10/shim, sem ligação vetorial/SMC. Próxima
lacuna: binding/conteúdo da entrada candidata, semântica de 0x19 ou saída
observada, antes de validar transformação e handlers. Observação física
segue como frente separada; não repetidas coletas shell bloqueadas.

## 2026-10-23 — orientação permanente de commits e organização

Usuário determinou: sempre fazer commit e organizar o repositório. Orientação
registrada em AGENTS.md, com organização por módulo, atualização dos índices,
preservação de evidências e validação proporcional às mudanças. Entrega EPBL
mantida em branch próprio com código, relatório, referências e testes.


## 2026-10-23 — revisão/merge PR #5 e proveniência HASH

Usuário determinou concluir revisão e merge das entregas, além de commits e
organização. AGENTS.md atualizado. PR #5: head636c56a, revisão automática
sem achados/threads pendentes e conferência própria registrada. Merge
2df91f32 executado; main local sincronizada antes da continuação.

Nova referência Samsung GPL ace_sfr.h, perfil SSS v6, fornece os offsets HASH
que faltavam na comparação s5p-sss. Comparação executada com cinco fontes
por commit/SHA-256/blob: header ACE e quatro arquivos Fireplace Exynos9830.
Dez offsets HASH e palavras DMA alto/baixo/tamanho concordam. Bases distintas
11100000/1a520000/18330000 e cobertura parcial da primeira etapa preservadas.
Não se declarou binding físico ou entrada candidata identificada no S21.

Switch do emulador implementa 0x1a/0x1b como SHA512/HMAC-SHA512 e rejeita
0x19. Header legado dá outro nome ao nibble9. Nenhuma dessas definições
foi transferida para atribuir algoritmo HZC2 ou fabricar saída. BootROM de
outro SoC não foi usado como substituto da entrada HZC2.

Corrigida documentação que nomeava alto/baixo ao contrário: contexto+44
vai a MMIO+1030 e contexto+40 a+1034. Instruções originais intactas; dois
testes novos conferem a ligação e recusam a troca. Relatório reemitido.

12 testes novos de fontes +2 de contador +69 anteriores: 83 PASS. Comparação
real dos arquivos passou; conferência GNU reproduz a evidência anterior de
1095 palavras/114 destinos/177 acessos sem diferença. Header somente
pré-processado, sem execução C/emulador/firmware/MMIO. Fontes completas e
binários externos permanecem fora do Git. README/índices/roadmap atualizados.
Próximo bloqueio: implementação 0x19 correspondente, entrada verificável ou
saída real de48 bytes; vetores/SMC-3ff e diagnóstico físico continuam abertos.

## 2026-10-24 — TZAR HZC2 e fronteira criptográfica

Continuação sobre main 65040a6, PR #6 revisado/mergeado. BL e componente
tzar.img identificados pelos mesmos hashes já inventariados. Descompressão
do primeiro bloco interno LZ4, 6159648 bytes: arquivo de 44 registros
consumido integralmente, nomes/tamanhos/hashes publicados. Cauda de 4502836
bytes contabilizada por hash, sem interpretação completa. Nenhum binário
ou fonte proprietária integral adicionado ao Git.

Leitor restrito em memória usa liblz4 e ELF64 AArch64; offsets do contêiner
não precisam estar alinhados, e endereços ELF são traduzidos pelos segmentos.
Recusas para nomes duplicados/não canônicos, comprimentos, truncamento,
tabelas ELF, BSS e mapeamento ambíguo. Checker GNU usa duas cópias temporárias
com nomes controlados, removidas ao final. Nenhuma biblioteca executada.

libscrypto64 delega SHA384_Update/Final a SHA512_Update/Final. libteesl64
separa atualização EVP dos três seletores 500000d2/d4/d6 encaminhados ao
dispositivo /dev/crypto. Helper 281f8 produz 02010000/02030000/02040000 e
OR 1 quando W1=1; chamador prepara buffer 6c e ioctl 7. Atualização usa ioctl 1.
São códigos de API/pedido, sem equivalência demonstrada ao MMIO EPBL19.
Consumidor no driver, bytes DMA e saída real continuam pendentes.

15 testes passaram; GNU 2.44 confere 15 símbolos dinâmicos, 127 palavras e 34
destinos relativos. Aviso sh_info de libteesl preservado na evidência, sem
divergência nos recortes. README/índices/roadmap e integração atualizados.
Sem nova tentativa de chave, firmware/SMC/MMIO executado ou QEMU/S21.

## 2026-10-24 — ligação ioctl e fronteira SVC TEEGRIS

Continuação sobre main 2f31df4. PR #7 integrado após revisão própria;
revisão automática ainda pendente, sem apontamentos/threads retornados.
Nenhuma aprovação automática presumida. O mesmo TZAR HZC2 fornece libteesl
e libtzsl, com identidades já presentes no inventário de 44 entradas.

Novo leitor liga os dois calls de ioctl a PLT 9760, GOT 61698 e relocação
JUMP_SLOT do símbolo 67. VERNEED requer TEEGRIS_4/libtzsl.so, índice local 4;
a provedora tem SONAME correspondente e símbolo 98/ioctl em 8654, 72 bytes,
versão local 2 com o mesmo nome. Contrato declarado, sem resolução em execução
ou exclusão de interposição. Gramáticas restritas e testes de corrupção
para DYNAMIC, versões e RELA, com recusa de elos/slots ambíguos.

Wrapper completo de 18 instruções: estende W0/W1, preserva X2 até o trap,
prepara X7=15 e executa SVC #0 em 866c. Handler/consumidor após a exceção
não identificado. CMN/B.LS converte somente X0 entre -4095 e -1 para errno
positivo e W0 ffffffff; -4096 não entra nesse ramo. Fora dele, retorno
trunca a 32 bits e errno não é escrito no recorte. Modelo aceita u64 explícito;
nenhuma resposta de dispositivo foi injetada.

30 testes passaram (15 novos + 15 TZAR). GNU 2.44 confere índices/nomes de
versão, biblioteca requerida, SONAME, relocação, exportação e 24 palavras/
quatro destinos. Relatórios anteriores do TZAR reproduzidos byte a byte.
Leitor ELF compartilhado recusa sobreposição mesmo se só um segmento for
executável; checker compartilha apenas o runner GNU, mantendo o parse textual
independente da leitura binária. Índices/roadmap/integração atualizados.
Sem ELF/firmware/syscall/SMC/MMIO executado e sem novo QEMU/S21.

## 2026-10-24 — BiEn TZSW e validação de candidatos

Continuação sobre main cd8b512. Revisão automática do PR #8 confirmada
concluída sem achados no head fd78916; PR #7 ainda running, sem apontamentos.
READMEs anexos conferidos: instruções de build, sem implementação do consumidor
SVC. Firmware TZSW HZC2 permanece com tamanho/SHA-256 do inventário original.

Envelope BiEn em 0x10 e tag teegris; palavras LE 0x28/0x2c delimitam candidato
[0x1000,0x9d8f0), 641264 bytes, corroborado por palavras de extensão iguais.
Referência primária CreckerROM bc9aa70: quatro arquivos identificados por
SHA-256/blob. Utilitário declara Exynos9830, sem perfil Exynos2100. Fontes
somente lidas; AST lê constantes e perfil literal, sem importar/executar código.

Um conjunto público de parâmetros foi avaliado em memória. cryptography
50.0.2 e OpenSSL 3.0.13 coincidem no bundle e payload. SHA-256 e5440865...
difere do campo b24b95f1...; marcador de userboot ausente. Resultado negativo
sob essa hipótese, sem plaintext aceito, desassemblado ou salvo. Não exclui
algoritmo/layout/material diferente do HZC2. Nenhuma chave derivada emitida.

Novo inspetor valida futuros candidatos pelo tamanho, igualdade fora da
região e digest do original; digest substituído é recusado. Candidato
inválido: JSON de recusa e exit 1. Erros de entrada/referência: exit 2 sem
JSON parcial. Inspeção/ensaio negativo concluídos usam exit 0, sem declarar
sucesso criptográfico. Arquivo bruto real também recusado como candidato.

15 testes passaram, incluindo positivo sintético e controles de corrupção,
metadados, AST e referências. Identidade do original preservada. Relatório
guarda hashes, fontes, versões dos backends e limites; sem binários no Git.
Índices/roadmap/integração atualizados. Esta ramificação SVC depende de
código correspondente em claro; diagnóstico/entrada/observação e memória
seguem em paralelo. Sem novo QEMU/S21 ou execução de firmware/serviços.


## 2026-10-24 — produtor BL2 do total de RAM e folha de geometria

Continuação sobre main 169d704. PR #9 revisado/mergeado, revisão automática
completed sem achados no head 383656d, sem threads pendentes. A rota SVC
continua dependente de código em claro validado; investigação avançou na
frente de memória, sem repetir a hipótese criptográfica recusada.

Novo produtor: os calls 160bc/16128 levam ao inicializador 17e14, que chama
1dc90 em 18000 e publica X0 com STR de 64 bits em 02038848 no retorno.
O getter/cache/limite LK já era conhecido; corrigida a linha desatualizada
do construtor que dizia não ter recuperado o getter. Nenhum valor real
foi atribuído ao total do aparelho.

Caminho selecionado: helper 1d830 retorna em 1e85c, resultado é armazenado
na célula relativa 31940 e recarregado na cauda 1f9cc. Chamadas intermediárias
e possíveis escritores indiretos permanecem abertos. Três ponteiros brutos
em 31500/31558/31358 apontam nominalmente a 2f130/2fa98/2caec com delta
020ea000. Tradução e binding runtime explicitamente não comprovados.

Folha 2caec–2cb9c: quatro u64 em 31978..31990, tabela de sete u16 em 30080,
gate por byte, um/dois termos escolhidos pelo nibble da palavra zero,
índice >6 contribui zero, seletor 1 duplica, soma em MiB deslocada 20 bits.
Empacotamento candidato 2f130 liga os seletores 5/8 aos campos usados;
callback da consulta vem de 30f20, com retornos e resolução ainda abertos.

Inspetor exige tamanho/SHA-256 exatos; geometria é array explícito de quatro
u64, sem default e com leitura limitada a 4096 bytes. Dez testes novos
cobrem os ramos críticos, parser, overflow e recusa de imagem; 24 regressões
BL2 passaram (34 no conjunto), além de 73 regressões LK. CLI: cenário
sintético 12 GiB e quatro recusas exit 2/sem JSON conferidos. GNU 2.44 confere 300 palavras, 23 destinos e
12 operandos, incluindo construção do destino e acessos da folha.

No QEMU virt/EL1, somente as 44 instruções e 14 bytes de tabela originais
foram injetados. Image de diagnóstico é veículo, parando antes da execução.
33 cenários sintéticos × duas posições = 66/66 coincidiram, preservando
SP inválido, X19–X30, código/tabela/entradas/guardas. Inclui todos os índices,
modo global, gates, fator 1/2, bits altos e seed determinística 2caec.
Sem inicialização DRAM, callbacks, SMC/MMIO, escrita em 02038848 ou FDT.
Nenhum novo teste físico, R8/R9/R10 ou firmware proprietário adicionado.

README, índice, roadmap e referências de memória atualizados. Próxima
investigação: preparação/binding das consultas de geometria e célula 30f20;
seguem pendentes valores reais, limite LK, respostas seguras e mapa final.


## 2026-10-24 — callback da geometria BL2 seguido até MMIO

Continuação sobre main b3f8340. PR #10 integrado após revisão própria e
automática sem achados no head 84b5692; main limpa/sincronizada. READMEs
anexos conferidos: build de kernel Android 11 e módulos de plataforma
Android 15, sem implementação dessa consulta de bootloader.

Célula 30f20 contém 02112480, alvo nominal 28480; célula 31040 contém
0211424c, alvo nominal 2a24c. Células derivadas dos ADRP/ADD/loads do
chamador 2f130; delta 020ea000 permanece nominal, sem binding físico
ou exclusão de escritores das tabelas. Firmware continua tamanho/SHA
fixados, sem executar callbacks, serviços ou acessos físicos.

Consulta: 25 instruções. Slots 0..3 leem controle da própria base, inserem
W1[1:0] em 28..29 e W2[6:0] em 20..26, escrevem controle e literal 1 em
+4, leem 32 bits de +c e retornam em W0 (X0 zero-extended). Máscara
preservada c80fffff. Cinco u64 em 30f98: 1c036000/1c136000/1c236000/
1c336000/1a346000. Slot 4 lê controle inicial do slot 0 e usa slot 4 nos
acessos seguintes. W0 unsigned >4 retorna X0 00000000ffffffff, sem MMIO.
Não se atribuiu broadcast ou defeito a essa assimetria.

Preparação: 23 instruções, cinco bases em 30fc0: 1c040000/1c140000/
1c240000/1c340000/1a350000. Lê +50, escreve com bit 24 ligado e depois
limpo, preservando os demais; mesma assimetria do slot 4. Não restaura
bit 24 anterior. Nenhum polling/barreira ou serviço nos dois corpos;
conclusão do dispositivo e chamadas externas continuam desconhecidas.

Inspetor confere corpos completos e deriva tabelas/BFI; plano opcional
exige três u32 explícitos e conserva controle/resposta como desconhecidos,
sem calcular RAM ou injetar retorno. 14 novos testes + 34 regressões BL2
passaram (48). CLI: três planos simbólicos slots 0/4/5 e quatro recusas
exit 2 sem JSON. GNU 2.44: 82 palavras, seis destinos, 17 operandos,
dois BFI e 12 ponteiros; ponteiros extraídos do hexdump GNU, sem reutilizar
o leitor binário. Nenhum novo QEMU, hardware ou blob no Git.

README/índice/roadmap e integração atualizados. Próximo rastreio:
preparação dos controladores e escritores das tabelas 30e50/30fe8. Ainda
faltam bindings e respostas reais, eventual limite LK e mapa FDT final.


## 2026-10-24 — reescrita condicional das bases da consulta BL2

Continuação sobre main 5bccfd4, PR #11 revisado/mergeado com revisão
própria e automática sem achados no head b210c7f. Investigação de escritores
identificou um produtor positivo da tabela de bases 30f98, distinto de
escritores dos ponteiros de código 30e50/30fe8.

Corpo 2d270: callback da célula 31458, ponteiro 021183d0, alvo nominal
2e3d0. Getter constrói 10000010, lê W0, extrai bits 20..23 e retorna.
CMP W0,1/B.NE seleciona 15 instruções de construtor em 2d288..2d2c4.
Cinco STR X gravam 1c03f000/1c13f000/1c23f000/1c33f000/1a34f000 nas
células 30f98..30fb8, substituindo sob essa condição os valores iniciais
terminados em 6000. Ramo diferente de 1 não escreve/restaura; conserva
estado herdado. Sem valor de nibble ou configuração ativa inferidos.

Ligação selecionada: página X20 em 1dee4, ADD408/LDR32 em 1e0dc/e0 e
BLR em 1e0e4; célula nominal 31428 contém 02118ff0 -> 2eff0. Wrapper
chama diretamente 2d270 em 2effc, antes da fase de geometria no caminho
selecionado. Preservação de X20 pelas chamadas e bindings mutáveis não
comprovados fisicamente. O construtor não escreve a tabela 30fc0 ou
ponteiros de código; não há prova global de imutabilidade.

Intérprete de host restrito a ADRP, MOVZ/MOVK X, ADD X imediato com
LSL12 e STR X, até 16 instruções. Recusa unknowns, memória lida, calls,
branches, pilha, stores de outra largura/fora das cinco células e
duplicidade/incompletude. Cenário exige palavra u32 explícita e identifica
a tabela inicial do arquivo como hipótese. Consulta integrada continua
com controle e resposta desconhecidos. Inspetor anterior sinaliza que
não aplica reescrita e que seus valores são apenas iniciais do arquivo.

58 testes BL2 passaram (dez novos + 48 regressões); inclui 16 nibbles,
persistência no skip, larguras e recusas do construtor/CLI. CLI: três
planos condicionais e quatro recusas exit 2/sem JSON. GNU 2.44: 39 palavras,
dois destinos, sete operandos, cinco stores e sete ponteiros. Valores e
destinos dos stores reconstruídos independentemente pelo texto GNU.
Relatório GNU anterior da consulta reproduzido sem alteração; evidência
estática atualizada somente para explicitar o escopo das bases.

README, índice, roadmap e integração organizados. Nenhum novo QEMU,
firmware/MMIO/serviço executado ou blob adicionado. Próximo rastreio:
estado anterior/recargas da geometria, demais escritores e bindings; ainda
faltam respostas reais, eventual limite LK e mapa final.


## 2026-10-24 — registro anterior e recargas da geometria BL2

Continuação sobre main 4d4fd72, PR #12 revisado/mergeado com revisão própria
e automática sem achados no head 33ae7df. READMEs anexos novamente
conferidos: instruções de build, sem valores runtime do registro BL2.

Dois caminhos recarregam u64 de 02073600 para o primeiro slot relativo
31978 e extraem bits 4..7 para o byte 31939. Prefixo de 2d364, registrado
na célula 31580 -> 02117364, sem chamador resolvido nesta entrega; segundo
trecho em 2d568, com contexto de X6/X19 explicitado, load 2d7e0 e store
2d7e4. Nenhum conteúdo do registro, mapeamento de arquivo ou valor dos
três slots restantes foi recuperado.

1e2c0/1e2c4 produzem/gravam u64 cafe no mesmo slot antes dos calls
1e2d0 e 1e2e0. Células derivadas do chamador 31510 -> 021196c0/2f6c0 e
314c8 -> 02117568/2d568; segundo call passa W0=W1=12. Delta e preservação
de registradores são hipóteses nominais. Não se presumiu que chamadas,
ramos de erro ou callbacks retornem normalmente ou conservem estado.

Cópias 161d8 e 16200, já conferidas em etapa anterior, incluem a palavra:
02073600 -> 021ab600 -> 9004a600, sob seus literais. Sem execução/ordem ou
bytes observados. Ramo 2f744 pode chamar preenchimento de 44 bytes zero em
02073600; helper de nove instruções conferido para esse pedido. Outro gate
em 2f7fc controla seis transferências W de 021ab600+offset para
02073600+offset, nos offsets 28/4c/34/50/6c/a0. Nenhuma toca os primeiros
oito bytes. Isso não determina o estado após a função/cadeia inteira.

Novo inspetor somente estático: tamanho/SHA exatos, prefixos conferidos,
endereços por MOVZ/MOVK, larguras/registradores e spans com limites. Origem
conservada como unknown_record_u64; sem novos cenários de respostas ou
cálculo de RAM. 70 testes BL2 passaram (12 novos + 58 regressões), incluindo
recusas de imagem exit 2/sem JSON parcial. GNU 2.44: 148 palavras, dez
alvos, 18 operandos, quatro produtores, seis cópias de campos e nove
ponteiros/literais, conferidos por texto e hexdump independentes.

README/índice/roadmap/integração atualizados. Nenhum novo QEMU, execução de
firmware/MMIO/serviço, dump físico ou blob no Git. Próximo rastreio:
produtores da primeira palavra e gates de preservação/substituição. Ainda
faltam bytes reais, demais slots, bindings, respostas, limite LK e FDT final.

## 2026-10-24 — referência pública xfwdrev/rebased-11

Pedido do usuário para examinar android_kernel_samsung_ex2100/rebased-11.
Base local: main 69940c8 após PR #13 revisado/mergeado. Fixado commit
756951ae58e9e9eff789ea07bc5a9d07ed5e4ea0 (2026-10-19 UTC), árvore
3cb6380ea1348c26fc4eeea0d4562dedba88e0e0. Quinze arquivos selecionados,
com tamanhos, SHA-256 e identidade de blob Git no relatório; READMEs anexos
relidos, sem modificá-los.

Linux 5.4.304-openela, nome ChicletKernel e config p3s por fragmento.
build.sh descreve LLVM/Clang r614150, boot/vendor_boot v3 e metadados
Android 16; nenhum build completo executado ou compatibilidade inferida.
build_kernel.sh ainda chama defconfig t2sxxx ausente na lista consultada.
Config base desativa KEXEC/KEXEC_FILE/CRASH_DUMP/DEVMEM/UH e declara
console Samsung, PSTORE/RAM e DEBUG_SNAPSHOT_BUILT_IN. Isso não mede o
estado de Harx/EL2 nem comprova leitura/persistência de logs.

Hashes comparados com a evidência Samsung anterior: UART e overlay
UNIVERSAL2100 rev11 idênticos; Makefile, GIC, MCT e base DTS diferentes.
Base pública já corrige as três listas de CPUs. DTC/libfdt 1.7.2 extraídos
fora do checkout: três DTS compilados sem edição, alinhamento quatro, e
dois overlays aplicados. Parser FDT existente aceitou os cinco resultados.
Base 393452 bytes/2292 nós, diferente da base HZC2 comprovada. Genérico
aplicado: UART0 okay/UART1 disabled; p3s r22: ambas okay. Todos sem nós
RAM, com chosen initrd antigo; avisos de bindings preservados por categoria.

Documentação, índices, roadmap e integração atualizados. Candidata futura:
instrumentar um kernel Linux para observar FDT/reservas após validar build
e percurso físico de instalação/recuperação. Sem mudança no payload ou
nos decodificadores BL2, sem nova execução QEMU/telefone/serviços seguros.
Produtor do registro BL2, memória final e primeiro diagnóstico continuam
pendentes. Fontes externas, ferramentas e DTBs gerados não entraram no Git.

## 2026-10-24 — menções BL2 no kernel e consumidor do registro DRAM

Usuário esclareceu que a indicação do repositório visava suas menções a
BL2. Corrigido o foco da investigação anterior de build/DTS. Base main
51a8828, PR #14 com revisão própria concluída, automática ainda running.
Busca indexada bl2/BL2 retornou 75 caminhos no commit externo 756951a;
não é censo completo. Seguidas referências diretas Samsung e endereços
conhecidos, com 12 arquivos adicionais fixados por tamanho/SHA-256/blob.

exynos-devfreq.c, exynos_init_freq_table/DEVFREQ_MIF: ioremap de 1024 bytes
em 02073600, lê W alto em +4 e W baixo em +0, reconstrói u64 e imprime
DEVFREQ : dram: %llx. Comparação com 0001000860000110 rotulada dram d1z,
seguida de três OPP disables. Não é produtor nem amostra u64 atômica
comprovada. No BL2 HZC2, 14 palavras de 2f4d8 conferidas por prefixo e
helpers existentes: a mesma constante construída por quatro MOVZ/MOVK,
comparada em 2f504 com o slot 31978, recarregado do registro na etapa
anterior. Sem assumir execução, preservação ou conteúdo real.

CHIPID: variante Exynos 2100 rev_reg=10/main_rev_bit=20/sub_rev_bit=16,
mask=f e DTS chipid@10000000 corroboram o campo 10000010[23:20] como
main_rev. Gate BL2 nominal corresponde a main_rev==1, sem medir revisão
ou escolher bases ativas. Bootstat declara parâmetros BL1/BL2/BL3 0440 e
proc enhanced_boot_stat; sboot contém formatos correspondentes em
23b200/23b220/23b240. Xrefs/argumentos/runtime não seguidos nesta entrega.

Comentário GPU from BL2 seguido por frontend/backend/CAL/vclk: dados
em cache, atribuições ECT DVFS/GEN e ASV, e possível elevação pelo DT.
Comentário não prova escritor BL2 único. Separados exemplos de homônimos
em sysmmu e bio. Dois relatórios estáticos anteriores reproduzidos sem
alteração; fontes, palavras selecionadas, strings, campo CHIPID e links
conferidos. Documentação, índices, roadmap e integração organizados.
Nenhuma leitura MMIO, nova execução QEMU, kernel completo ou operação no
telefone. Próximo: obter observação verificável da palavra se houver log
disponível e seguir seus produtores; FDT/memória final continuam abertos.

## 2026-10-24 — callback NEWTIME e argumentos bootstat HZC2

Continuação sobre main 9cf76c2, PR #15 revisado/mergeado. Revisão automática
do #15 conferida completed sem achados no head 026f809; #14 ainda running.
Sem mudanças alheias no checkout de entrada. Não foi repetida a coleta
shell/Shizuku bloqueada ou qualquer ensaio físico.

Contexto X3 nominal 307e0 passado em 18000 a 1dc90; store condicionado em
31998. Wrapper 2f6c0 lê o slot 31978, contexto+40 e chama ponteiro inicial
da célula 30808, 021033fc -> 193fc. O callback consulta NEWTIME e chave
11111111. Em 19694 escreve u64 do frame+136 pelo ponteiro lido de 30520;
o frame recebe X0 na entrada, mas preservação e efeito líquido da função
completa não são declarados. Dados e linha escolhida continuam abertos.

30520 inicia como 02075600, mas 17fe8 atualiza a célula com 31a48+1800.
Escritor selecionado 17a0c recebe W de 15900108, soma 02039000 em W e
estende para X. Sob preservação da cadeia, destino02073600 exige word
38e00; é critério derivado, não medição ou cenário fornecido. Alias e
primeira escrita física no registro permanecem sem comprovação. A busca
exploratória local de constantes em blocos não foi tratada como censo.

Bootstat: três ADRP/ADD ligam formatos 23b200/220/240 aos índices 0/1/2 do
getter149848 e ao helper144618. Setter149830 usa tabela relativa cd3568,
stride8, valor W1 zero-extend armazenado em X; sem bounds nesses corpos.
Inventário BL no intervalo LK tem quatro calls: ee6ac(index0,literal100),
ee6e4(index1), eec30/eed50(index2). Os três últimos usam retorno111c40,
entrada0 e UMULH/shifts; 111c40 lê CNTPCT_EL0 e segue a1118f8. Unidades,
resultado, caminhos executados e entrega final ao kernel não verificados.
Os nomes BL1/2/3 não comprovam durações medidas dos três estágios.

Novo inspetor hash-bound e conferência GNU reproduzível: 156 palavras,
26 alvos, 39 operandos, três produtores e seis ponteiros/strings. Dumps de
strings pedidos em spans múltiplos de quatro, preservando o parser GNU
estrito compartilhado. 70 regressões BL2 passaram; seis recusas CLI de
imagem curta/longa/alterada, exit2 sem JSON parcial; py_compile, relatórios
e critério aritmético de alias conferidos. Documentação, índices, catálogo,
roadmap e integração organizados; sem novo QEMU/MMIO/serviço/telefone.
Próximo: origem/valor15900108, bindings/preservação e registro real, mantendo
demais escritores, slots, RAM/reservas e FDT final abertos.

## 2026-10-24 — publicação ACPM e destino condicional NEWTIME

Continuação sobre main 83fad63, PR #16 revisado/mergeado, revisão automática
completed sem achados no head 0791538. Um temporário de restauração não
rastreado foi preservado fora do checkout com SHA-256 conferido, antes de
abrir feat/acpm-handshake-provenance. Sem outras alterações alheias.

DTS público fixado no commit756951a, exynos2100.dts 501932 bytes, SHA
a92a3c3a2dcba40460d51343a23590d5f48c0ad3330ba33864e77aa446859f4e:
acpm_ipc declara IPC15900000/1000, SRAM02039000/41000 e initdata8000.
Coincide com registrador/base BL2; não comprova alias de porta ou runtime.
Os novos comandos exigem tamanho/SHA exatos dos dois arquivos e campos
do nó, sem parâmetros opcionais de valores de registrador/tabela.

Loops16228/16250 copiam nominalmente file38000..3d000 para0203d000 e
file3d000..67000 para02048800. Sob alias SRAM, locais4000..9000 e
f800..39800. Vetor SPf800/reset4261 e resetfile38260→main38c90 corroboram
o primeiro mapeamento; colocação/cópia/reset não executados. GNU ARM do
cross-binutils existente permite Thumb, sem dependência nova instalada.

Inicialização39b48 configura descritores locais7150/13; helper3998c
configura callback29601 no descritor7 (stride48), nominalfile56e00.
O laço38e6a testa byte+32, carrega callback+4 e BLX38e90. Descritor
inicial7 tem flag1; 56e1e chama56ee0. O caminho contém outras chamadas,
sem prova de preservação, alcance completo ou execução física.

56eee/56ef0 leem literais56fd8=a5900108 e56fdc=38e00. STR56ef2 publica
u32; poll56ef6/56efa espera zero. Depois guarda38e00 em célula2fbf4 e
38e00+1800=3a600 em2fd98. BL2call17eb0→17974 zera15900108 em179a8,
poll179e4 espera não zero; NOVA leitura179f8 pode diferir. SomaW com
02039000, storeX17a0c em31a48 e clear17a50. PonteiroNEWTIME30520
atualizado17fe8 com31a48+1800: publicação38e00 satisfaz destino02073600.
Aliases a5900108↔15900108 e localzero↔02039000, leitura/publicação,
execução e preservação continuam condicionais. Não é handshake executado.

ConsumidorThumb3f558 lê locais3a600/3a604 em dois W e compara assinatura
0001000860000110, igual ao BL2/devfreq. Sob aliasSRAM, endereçoAP02073600;
local3a600 fica além da segunda cópia, não é byte de arquivo nem valor
observado ou amostra atômica comprovada. Lookup/linhaNEWTIME e frame+136
seguem abertos; demais escritores, slots e mapaRAM/FDT não resolvidos.

Relatórios estático/GNU reproduzidos byte a byte: 100 palavras AArch64,
141 instruções Thumb/168halfwords, 10+14 alvos, 15 xrefs a literais,
34 operandos selecionados e22 spans de dados. 70 regressõesBL2 passaram;
12 recusasCLI (sboot/DTS curtos,longos,alterados, dois comandos) exit2
sem JSON parcial. py_compile, 278 links locais e diff --check passaram.
Documentação, índices, catálogo, roadmap e integração do PR16 atualizados.
Sem novoQEMU, kernel completo, firmware executado ou operação no telefone.
Próximo: lookup/linhaNEWTIME e preservação do frame/ponteiro; corroborar
aliases por fonte correspondente ou observação verificável.

## 2026-10-24 — ECT/NEWTIME e prefixo da primeira escrita no QEMU

Retomada da main be47018, PR #17 revisado/mergeado. A revisão automática
agora informa completed, sem achados ou pendências no head 46dbd46. Árvore
de entrada limpa; branch feat/newtime-ect-selection. Os READMEs anexos de
build foram relidos nos caminhos locais e não fornecem dados NEWTIME.

O loop 16278 tem origem nominal 02153000..02167000, arquivo69000..7d000,
e destino90000000. O caminho1ca68 guarda a própria origem02153000 em
31c10 e segue ao parserECT1c87c, sob gates anteriores não executados.
Bloco PARA007n com total_size110c4 e nove nomes/offsets. NEWTIME está em
70404..77994, 30096 bytes, versão0.81, 57 descritores. Registro309d0 tem
12 entradas de32; última30b30 contém nomeNEWTIME, comprimento7, callback
nominal1c3dc e handle inicialzero. Dispatcher1c9c4 chama parser de bloco;
1c3dc instala handle em entrada+24. Lookup1c55c por nome,1c83c por chave.

Chave11111111 tem corpo706bc, dados706c8, mode2/17colunas/22linhas u64.
Linha0 tem seletor0xcafe; linha10 tem0001000860000110, a assinatura já
comparada em BL2/Thumb/devfreq. Demais56 descritores usam mode1. Fontes
ECT .c/.h fixados no commit756951a, hashes e blobs no manifesto, corroboram
nomes, enum, campos e lookup. Não se presume identidade entre builds.

Prefixo193fc..19694 guarda entrada em frame+136; para comparação usa
low32 quando bit63 está ativo, senão u64 inteiro em frame+152. Helper
1c540 combina dois W. Linha encontrada copia16 células u64 para área de
pilha com144 bytes; store19694 recarrega entrada original de frame+136
e escreve pelo ponteiro de30520. Erros selecionados preparam3/2/1 para
nome/chave/linha ausentes. Formas vazias/corrompidas não são modeladas;
checagens de limites do novo leitor de host não são atribuídas ao BL2.

QEMU virt EL1, deltas40000000/40200000. Nenhuma instrução foi alterada;
ponteiros absolutos do registro foram relocados como dados. Heap, pilha,
destino e entradas fornecidos pelo laboratório. Parser original1c3dc e
helpers reconstruíram57 descritores em cada colocação; todos os campos
e ponteiros de dados conferidos. Não executado parserECT completo/gates.

56 casos de prefixo: 22 seletores embutidos e duas entradas bit63/low32cafe
por colocação, total48 primeiras escritas. Seleção,16células copiadas,
frame+136 e valor original de64bits no destino conferidos. Quatro controles
por colocação (linha ausente, positivo com bits altos, nome ausente, chave
ausente) deram1/1/3/2 antes do epílogo, total8, sem tocar destino. Positivos
param antes do STR19694, executam uma instrução e param19698; negativos
param199fc. Código, bloco fonte e sentinelas de pilha/destino intactos.
Sem stubs, respostas MMIO/SMC ou execução do corpo posterior, que contém
outras consultas/cópias/alocador e leitura158609bc[31]. Preservação
conferida só nesse prefixo/bindings, não na função inteira ou no telefone.

GNU2.44:353 palavras/50alvos/24operandos/8spans, inclusive30096 bytes
NEWTIME. Relatórios estático/GNU reproduzidos byte a byte; 10 testes novos
de limites/modos/seleção e70 regressões BL2 passaram. Nove recusasCLI dos
três comandos cobrem imagem curta/longa/alterada, exit2 sem JSON e antes
do QEMU. py_compile,291 links locais e diff --check passaram. Documentação,
índices, catálogo, roadmap e integração do PR17 organizados. Sem execução
física, observação DRAM, capacidadeRAM ou FDT final. Próximo: alocador,
gates e escritas posteriores; corroborar bindings/aliases ACPM.

## 2026-10-24 — construção condicional do registro NEWTIME

Continuação da main e9a8344, PR #18 revisado/mergeado; revisão automática
posterior completed sem achados no head a7c19d0. Checkout inicial limpo;
branch feat/newtime-record-lifecycle. Mantido o sboot HZC2 exato e os
limites entre fonte, modelo, execução de laboratório e estado físico.

Sufixo19698..19a24: versões ECT/NEWTIME em R+8/+12, diretório em R+1a0,
16 descritores de16 bytes até R+2a0; dados a partir de R+2a0. O cálculo W
para n=16 dá capacidade2160 e fim R+2400. Campo de tamanho usado em R+16
só é publicado no sucesso. Lacunas não são zeradas. R é o ponteiro ativo
de30520; hipótese de base estável e regiões disjuntas mantida explícita.

Folha18068 recebe pedido signed W, arredonda o próximo cursor a4, grava
31a50 antes da comparação unsigned com31a58, retorna ponteiro antigo sem
realinhá-lo e estaciona em18090 se exceder. Não retorna NULL nem desfaz
escritas. Pedidos das tabelas reais são positivos e pequenos; não se
atribuiu robustez geral ao alocador.

Gate158609bc[31] relido em19774 a cada iteração. Para índices0..8, ramo
ativo ajusta chave em+3 se nibble8, senão−3 em u64. Índices9..15 ignoram
a transformação. Foram enumeradas22 linhas×512 sequências efetivas:
8512 caminhos completos e2752 retornos4 por chave ausente, zero parques
do alocador nesses dados. Tamanho usado nos completos1da0..22dc, folga
mínima292 bytes. As contagens não são probabilidades ou amostras físicas.

Nove chaves ausentes:3128,312b,3148,3248,4248,4348,5148,5248,5348.
Linha3 não completa nenhum dos512 ramos no bloco embutido, sem presumir
que seja selecionada no telefone. Erro4 ocorre após escritas anteriores
e não publica o tamanho final; registro pode estar parcialmente gravado.
Sob base/intervalos preservados, as escritas posteriores do callback não
tocam seu primeiro u64. Wrapper2f6c0 encaminha status1/3/4 a1fdb8 com27,
status2 com5; outros retornam W0−3, inclusive0→fffffffd. Não executado
o helper1fdb8; seus efeitos permanecem fora da preservação conferida.

Novo ensaio QEMU materializa metadados no host e executa prefixo, blocos
originais, helpers e epílogo. Para em19770 antes do endereço/LDR/teste do
gate e escolhe explicitamente PC19788 ou19810: não há leitura MMIO,
resposta de registrador injetada ou execução do gate. Dois deltas de RAM,
40000000/40200000, com bindings de laboratório e nenhuma instrução
alterada. 96 combinações representativas e duas entradas bit63/low32cafe
por colocação:196 casos,142 retornos0 e54 retornos4. Registro completo
de2400 bytes comparado byte a byte, incluindo lacunas e erros parciais;
primeiro u64 preservado após retorno, ABI/SP e guardas conferidos. Código,
fonte ECT e metadados intactos. Seis execuções extras da folha18068
conferem encaixe, arredondamento e parque com cursor já avançado.

GNU2.44 conferiu270 palavras novas/24 alvos/37 operandos, além das353
palavras anteriores, total623. Relatórios estático/GNU reproduzidos byte
a byte; 12 testes novos e80 existentes passaram. Nove recusasCLI dos
três comandos (curta/longa/alterada) exit2 sem JSON antes do QEMU;
py_compile,295 links locais e diff --check passaram. Documentação,
índices, catálogo, roadmap e integração do PR18 organizados. Sem callback
físico, valores do gate/registro, RAM ou FDT final. Próximo: helper1fdb8,
chamadores e origem da geometria que substitui o marcador; corroborar
aliases e bindings ACPM.


## 2026-10-24 — flags, dump e depuração após erro NEWTIME

Continuação da main7723fbd, PR19 revisado/mergeado. Revisão automática
conferida completed sem achados no head d5db0ba. Quatro temporários de
restauração encontrados na toolchain foram preservados fora do repositório
com SHA-256 antes do checkout feat/newtime-error-debug; nenhum adicionado.

Helper1fdb8: sob console não nulo chama21574,20958,204d4,20200. O prefixo
de21574 foi selecionado, sem atribuir efeitos ao restante. 20958 atualiza
AP02073624 por OR u32 com1<<(W0&31), não atômico; argumentos27/5 vindos
do wrapper produzem08000000/20. SeR=02073600, campo+24hex, não primeiro
u64. Dump204d4 recebe endereço fixo02073600 e tamanho1a0, sem ler R de30520.
104 LDRs até0207379c, antes do diretório. Não contém store na fonte.

Contexto nominal307e0 aponta a30b50; +8puts1d560, +24conversor1d430.
Puts acrescenta CR antes de LF e usa1d4dc: espera bit1 de10540010, grava
word10540020 e pode escrever em buffer de log derivado de31c20. Sem
bindings, buffer disjunto ou canalUART físico observados. Não estendida
a preservação do primeiro u64 ao tratamento transitivo inteiro.

20200 lê10000000 e quatro words de020736d0..e0, chama slots indiretos,
pode entrar no laço20344 e usa outro dump1ffbc/saída via1ff18 callback
1ff3c. O helper externo tem WFI seguido por epílogo/RET, não branch para
si. Não presumidos alcance do WFI, despertar ou retorno ao chamador.
Restante de21574, efeitos dos callbacks e rotina física permanecem abertos.

Dumper: base alinhada a16, limiteW soma nibble+tamanho com wrap, LDRs
u32 mesmo quando exibidos como espaços antes de início desalinhado.
Pedidos curtos leem palavra inteira; zero desalinhado pode ler. LimitesW
fffffffd..ffffffff não terminam pelo wrap do contador em passos4, sob
retornos/acessos estáveis; modelados no host, sem varredura enormeQEMU.
Esses extremos não são os argumentos da chamada selecionada.

QEMU:26 dumps com conversor original e slot de saída substituído por RET
em RAM, GDBobserva strings/LDRs;14 fragmentos originais LSL/LDR/ORR/STR
2096c..2097c comX3 fornecido pelo harness para campo+24 em RAM. Dois deltas
40000000/40200000; fonte inteira2400, guardas, ABI/SP, código, strings e
contexto conferidos. Sem UART, MMIO, helper completo ou telefone executados.
GNU2.44:662 palavras/92alvos/34operandos,3ponteiros/9strings. Nove testes
novos e92 anteriores passaram; nove recusasCLI curta/longa/alterada com
exit2 sem JSON antes deQEMU. Relatórios estático/GNU reproduzidos byte a
byte, Python compilado e links locais conferidos. Índices, catálogo,
roadmap e integração19 atualizados. Próximo: origem da geometria após o
marcador, bindings das recargas e aliases ACPM, sem RAM/FDT físico final.


## 2026-10-24 — empacotamento de geometria após o marcador

Continuação da main 6c4e6da, PR20 revisado/mergeado; revisão automática
completed sem achados no head c48ed5f. Checkout inicial limpo e branch
feat/bl2-geometry-packing. Mesmo sboot exato, sem dependência ou blob novo.

Separados o registro AP02073600 e os slots de estado31978..31990. A
recarga2d7e0 pode trazer o próprio marcador escrito pelo NEWTIME anterior;
não garante geometria nova. Mais adiante, 1e85c chama1d830, que seleciona
nominalmente2f130, depois2fa98 e a folha2caec. Execução das fases e binding
runtime não observados; callbacks intermediários não foram executados.

2f130 zera cada slot por STR XZR em2f168 antes de consultas. Para dois
termos, seletor5 W inteiro não zero habilita6/7/8; um W não zero com byte
baixo zero também ativa. Conferidos arrays de respostas completas, modo
0/1/3, campos dos seletores5/6/7/8 e revisão de10000010[23:20]. Termo2
seletores6/7 ficam no scratch, sem empacotar nesses campos. Três constantes
exatas solicitam seletor49/termo3 e nibble56..59; as duas primeiras apagam
nibbles0..3, a terceira preserva todos. Coincidem com seletores das linhas
NEWTIME10/15/12, sem seleção física presumida.

W21 final é modo do slot3, retornado e gravado no byte31939; folha usa o
nibble do slot0. Casos sintéticos divergentes conferem a distinção, sem
alegar defeito ou condição física. O corpo não publica diretamente em
AP02073600; escritores posteriores/indiretos continuam abertos.

QEMU100 cenários (50 vetores em dois deltas40000000/40200000): executa
blocos originais, para antes de cada BLR de preparação/consulta e BL ao
helper CHIPID. Fornece X0 e ajusta LR/PC ao sucessor, preservando demais
registradores/memória nessas arestas. Não executa chamadas ou MMIO.
Cada cenário executa em seguida a folha original com os slots resultantes,
mais100 execuções da folha, sem o callback intermediário2fa98. Conferidos
ordem/argumentos de consultas, zero de cada slot, 784 bytes de estado,
ABI/SP, guardas, código, tabela e células de callbacks. Registro separado
de2400 bytes preservaCAFE no laboratório, sem prova do registro AP físico.

GNU2.44 conferiu386 palavras/27 alvos/33 operandos e7 ponteiros. Dez testes
novos e101 anteriores passaram. Nove recusas CLI curta/longa/alterada,
exit2 sem JSON antes deGNU/QEMU; relatórios estático/GNU reproduzidos byte
a byte, Python compilado, links e diff conferidos. README, índices, catálogo,
roadmap e integração20 atualizados. Próximo: publicação da geometria no
registro e callbacks intermediários, mantendo respostas/aliases reais e
RAM/FDT final como lacunas, sem repetir ensaios físicos bloqueados.


## 2026-10-24 — segunda publicação da geometria por NEWTIME

Continuação da main70dca68, PR21 revisado/mergeado e revisão automática
completed sem achados no head0469ec8. Checkout inicial limpo; branch
feat/bl2-geometry-publication. Mesmo sboot exato; sem blobs/dependências novos.

Após a chamada de cálculo1e85c, o fragmento1ea18..1ea4c incrementa contador
W31c28, copia para AP02073648, lê slot31978 e chama célula31510 nominal
wrapper2f6c0. Wrapper salva argumento em AP02073638 e relê31978 antes de
chamar contexto+40 nominal193fc. Prefixo seleciona NEWTIME/11111111 e
publica o u64 original da segunda amostra pelo ponteiro30520 em19694.
Não presume igualdade entre a amostra do chamador e a recarga do wrapper.

R e endereço fixo são destinos distintos. Ensaios com R02073600/02075600
conferem publicação no ponteiro sem converter a escolha em valor físico.
Erros3/2/1 do prefixo não desfazem contador e cópia fixa já gravados.
Alcançar o primeiro store não prova conclusão do callback: gate/sufixo,
erro4 e helper externo continuam fora da execução desta entrega.

Após retorno do wrapper, chamadas selecionadas1ea50→nominal2ef90 e
1ea60→nominal2d568. Primeiro pode atualizar158609bc a partir de metadados;
segundo contém recarga fixaAP02073600→31978. Essas operações e estados
posteriores não executados aqui. Fases intermediárias, bindings/aliases
físicos e preservação transitiva continuam abertos.

QEMU160 casos em dois deltas40000000/40200000: 74 primeiros stores e86
erros do prefixo. Vetores:22 seletores do bloco embutido, 50 saídas
materializadas do modelo do empacotador por colocação, R alternativo,
controles de nome/chave, bit63/contador wrap e três mudanças explícitas do
slot entre leituras (seis nos dois deltas). Nenhum retorno MMIO fornecido.

Fixture MMU já existente executa M1/C0 com tabelas RW do harness; identidade
RAM40000000..80000000 e alias virtual02000000..02200000 para RAM física
QEMU41000000/41200000. Mapeamento sintético, sem provar barramentoExynos.
Chamadas indiretas do chamador e wrapper realmente executam até19698 ou
199fc. Não há patch de instruções, salto sobre chamada ou reatribuição de
registrador de endereço. Não executa empacotador novamente, callbackinteiro,
erroexterno ou continuação; metadados do parser são materializados no host.

Conferidos LRs salvos, frame/entrada, linha/tail, contador, cópia fixa,
ponteiro, janela4400 com guardas nas visões virtual e física do laboratório,
pilha, fontes, metadados, código, contexto, slot e tabelas/fixtureMMU. Não
alegado ABI restaurado ao parar dentro do callback. GNU464 palavras,
111 novas+353 do prefixo,59 alvos/29 operandos/5 ponteiros. Oito testes
novos e111 anteriores passaram; nove recusas CLI curta/longa/alterada
exit2 sem JSON antes deGNU/QEMU, relatórios estático/GNU reproduzidos byte
a byte, Python compilado e links conferidos. README, índices, catálogo,
roadmap e integração21 organizados. Próximo: efeitos após retorno, recarga,
bindings físicos, respostas reais e RAM/FDT final, sem repetir coleta bloqueada.


## 2026-10-24 — bugreport DRAM e revisão da governança/proveniência

Usuário forneceu ZIP de bugreport e observações do aparelho HZC2. Leitura
local do arquivo exato (35232190 bytes, SHA d7d494cc...) sem comando no
telefone; extração privada fora do Git. Relatório público só com lista de
permissão: kernel atual HZC2/Android15/SM-G998B, dram_info01,08,00,12G,
LAST KMSG com0001000850500130, Samsung, D1Z e12.000000GB. Kernel HZA6 aparece
em PRINT RECOVERY LOG, mantido separado. Não publicado ZIP/cmdline/IDs/appdata.
Log persistido não é snapshot SRAM ao vivo; identidade atual não data todas
as mensagens. Bugreportz/rish/Shizuku é método informado pelo usuário, não
executado nesta análise; nenhuma cópia feita em /sdcard/Download.

Revisado restante do driver público de2702 linhas e todas as ocorrências
DRAM, com hash1133eb69.../commit756951a. RamoMIF lê alto/baixo AP02073600 e
aplica igualdade exata A0001000860000110. ObservadaB0001000850500130 não
coincide: é segundo caso especial do empacotador/linha15NEWTIME. LKpreenche
cacheaa7ea0 por leiturasWAP02073604/600 e usa bits8..15 parafabricante,
32..47 para processo. A/B/C compartilham fabricante1/processo8, retornando
Samsung/D1Z, com modos/densidades diferentes. Não concluída identidade do
stock5.4.242 com fork, política de frequência ou valores dos outros3slots.

229 palavras/36alvos/17operandos GNU; leitor confere5strings/literal1/1024.
Seis casos QEMU A/B/C em duas colocações executam cache/manufacturer/process
originais, com endereçosAP traduzidos paraRAM por MMUsintética, guardas e
ABI/SP. Sem executarprintf inteiro/telefone. Tamanhoformatado LKvem de
cache ouAP02038848, truncado emMiB e escalado, sem amostra exata do u64.
KERNELLOG tem17730linhas/2029531bytesUTF8/2352linhasNPU e zero DEVFREQdram.
Argumento log_buf_len256K não mede capacidade efetiva ou causa da ausência.

PR22 revisadoautomaticamente completed sem achados após merge; procedimento
anterior não aguardou. AGENTSagora exige completed do headexato antes do
merge, além de revisão própria, validações e threads. Autorização permanente
preservada; não se usa ausência dechecks como aprovação automática.

Auditados17arquivos rastreados>=5MiB com hashes/blobs/modos;13payloads
coincidem com .debs locais,3archives têmcontrole/hash, APK coincide comasset
oficial app-debug.apk/Magiskv30.7 (digestGitHub40729525...). Assinaturas/
origem remota dosdebs não autenticadas; manifesto explicitafronteira. Nenhum
binário adicionado/removido; somatório por caminho não é tamanhoGit, com
aliases deduplicados no manifesto. Bootstrap fixado para posterior organização.
Temporário de restauração preservado fora do repositório, sem incorporar.

Extrator tem nove testes de privacidade/seções/campos, incluindo canários e
texto de aplicativos. Passaram 128 testes de host (88 BL2, 31 NEWTIME e nove
novos), 15 recusas CLI com exit2/stdout vazio e compilação Python. Quatro
relatórios reproduzidos byte a byte, incluindo manifesto conferido com
--check. Links locais conferidos, com um caminho relativo legado corrigido.
README, índices, catálogo, roadmap e integração22 atualizados.
Próximo: preservação/recargas e campos reais restantes, sem
promover logpersistido a mapaRAM ou repetir coletas bloqueadas.


## 2026-10-24 — rastreabilidade da regra DRAM e conferência do PR #23

Conferidos novamente o merge 566c977 e o PR #23 por fetch/log/API, incluindo
head 16191d1, pais e árvore 4be5f5c. Comentário automático atualizado às
21:39:29 -04:00 contém completed e nenhum achado/pendência nesse head;
merge às 21:40:34, 65 segundos depois. updated_at não é um campo dedicado
de conclusão; a consulta da sessão anterior também antecedeu o envio do
merge. Zero threads. Metadados técnicos preservados em extrato JSON e
PR_INTEGRATION, sem confundir essa ordem com a falha anterior do PR #22.

Roadmap agora diz DRAM observada no log do bootloader. Incluídas referências
imutáveis às linhas 39, 40, 44 e 45 de inspect_dram_logging_hzc2.py:
fabricante=(word>>8)&255, processo=(word>>32)&65535; 1/8 selecionam Samsung/D1Z.
GNU reconferiu extração, branches e retorno dos ponteiros das strings no
sboot fixado. O getter de processo faz duas cargas: regra de palavra
estável, sem prova de atomicidade física. Não se deduz leitura direta dos
registradores ou identidade do driver stock. Ausência DEVFREQ segue aberta.

Nesta conferência, nove testes de privacidade/campos passaram; relatório
GNU229/36 alvos/17 operandos reproduzido byte a byte. Conferidos JSON da
cronologia, pais/árvore do merge, 697 links locais e diff. Alteração somente
documental; não houve novo ensaio QEMU nem operação no telefone.


## 2026-10-24 — colunas 1/12 da NEWTIME e callback com parada antes de MMIO

Plano recebido confrontado com sboot fixado. Confirmadas diferenças só nas
colunas 0/1/12 entre linhas 10/15; palavras impressas em log não observam
seleção/publicação do callback. Separados metadados parseados de 32 bytes,
scratch de 144 bytes e descritores de saída de 16 bytes. Colunas 1/12 são
chaves: 0x12b/0x11b (ou 0x128/0x118 conforme gate) selecionam 15 u32;
0x71/0x73 selecionam 44/41 u32. Planos condicionais com ramos iguais diferem
em 12 bytes no tamanho final. Valores/estabilidade de gate continuam abertos.

QEMU10.0.13 funciona pelo loader/bibliotecas do r8/Makefile; -help anuncia
-plugin. Não diagnosticado aborto no ambiente do relato. Runner novo usa
GNU e GDB: preflight de cada acesso inteiro, whitelist de código/RAM,
limite pré-fixado de 20000 instruções e recusa de memória não suportada.
Sem plugin carregado, resposta MMIO/SMC ou PC escolhido após o gate.
Quatro casos (linhas10/15, deltas40000000/40200000) executam continuamente
1355/1495 instruções e 580/645 acessos até parar antes de0x19774, X0=158609bc.
Cauda copiada, cabeçalho/cursor e guardas conferidos, com código/ECT/metadados
intactos. Zero leituras posteriores do scratch e do diretório de saída;
sem retorno completo. JSON contém PC/passo/endereço/valor/coluna e hash
da trilha, com a seleção publicada distinguida do conjunto coberto pelo hash.

Estática segue chaves em19820/1988c, lookup1982c→1c83c e cópia19964→19968.
Novo GNU188/11 alvos/10 operandos acompanha leitores posteriores. Coluna1:
offset em2d5f8→ponteiro31758; folha2e4b4 lê segundo u32, calcula0/28 e
destina resultado aAP0207365c. Coluna12: linhas em2d5e8→byte31698 e
offset2d708→ponteiro316a0; próximo leitor pendente. Não executados esses
consumidores posteriores ou nomeado timing físico/registro do controlador.

Novos dados de kernel/aparelho do plano marcados como informados, sem
confundir fonte2701/f69a com referência2702/1133. Fonte pública devfreq.c
fixada (1728 linhas, SHA2bab2a9c...) mostra available_frequencies percorrendo
profile->freq_table: lista isolada não prova OPP habilitada ou ramo não
executado. Ausência DEVFREQ permanece aberta. Sem dados privados novos.

Temporários de restauração encontrados no início preservados com hash fora
do Git. Documentação, README, índices, catálogo, roadmap e integração24
organizados. Próximo: leitor do payload316a0, uso deAP0207365c e limites
reais do registro; nenhum gate, registrador físico ou FDT final medido.

Validação: 141 testes de host (88 BL2, 44 NEWTIME incluindo13 novos e nove
do extrator), 12 recusas CLI exit2/stdout vazio e quatro controles com
orçamento de uma instrução. Quatro relatórios reproduzidos byte a byte,
incluindo QEMU e GNU623 anterior. GNU466 palavras da cadeia do stepper;
Python compilado, 709 links locais e diff conferidos. Registro inteiro
antes do gate comparado byte a byte; registry e ponteiros também conferidos.


## 2026-10-25 — leitor da coluna 12 e proveniência dos registros

Plano ampliado recebido confrontado com sboot/vddcal fixados. Identificado
0x2cdb8 como leitor do payload316a0 e contagem31698. Relê ambos, percorre
u32 e extrai bits16:12 e nibbles11:8/7:4/3:0. Seguidos helpers2cbec,
2cb9c e2cd1c ao slot25 de30e50, nominal27a7c: controle/data/comando em
bases30f98. Publicados modelos das85 palavras das subtabelas71/73;
sem execução, preservação real ou nomes físicos de timing estabelecidos.

Encontrado store25ef0 de retorno22014 em31c30 por endereço salvo noSP.
Provedor usa rótulos vref_soc_lv/vref_mem_lv e tamanho contagem*162.
25a98 lê scratch31f30 de108 bytes e atualiza registro162, sentido inverso
à hipótese recebida.31fa0 é área de dados com passo108, não tabela de
ponteiros neste caminho. ÂncoraS31688 não prova objeto da linguagem fonte.

Corrigidos quadro2272=2176+96 de26e14, uma/duas passagens de64 combinações,
modo2 em244f0 e slot25 (não26) em263e4.28480 faz escritas nos registradores.
Entrada26 de31408 confirmada nominalmente2dc18; entrada24 aponta2d568,
função que contém2d5f8.2cdb8 tem ponteiro313c8;2e4b4 é chamado em2f0d4.
244ac encaminha a244b8/25050. Buscas B/BL limitadas e ponteiros brutos não
viraram prova de alcançabilidade ou ordem runtime.

Em vddcal, registros40 começam8 bytes antes dos nomes; campo+24 coincide
com seus comprimentos. PonteiroNEWTIME ffff000000067630 termina em offset
que é interno ao parser candidato675e0. Tradução/vínculo do handler e
rota de despacho permanecem abertos. Não promovida stringNEWTIME a uma
segunda cadeia funcional, nem bits altosffff a prova de relocação.

Nenhum código fora do callback executado; nenhum novo QEMU necessário
para esta entrega estática. Mantida parada anterior19774/158609bc e
necessidade de decisão explícita para ampliar o escopo. Kernel stock,
OPPs, DEVFREQ, registrador vivo e FDT final continuam separados dos logs.
READMEs recebidos reconferidos, genéricos; sem nova divulgação de dados
pessoais. Cinco temporários de restauração preservados com hash fora doGit.

Validação:53 testes NEWTIME (nove novos), GNU1031+140 palavras,156 alvos
relativos,34 operandos,12 recusas CLI nas duas imagens/modos e quatro
relatórios reproduzidos byte a byte (dois novos e dois anteriores).
Python compilado, links locais/diff conferidos. Índices,README,roadmap e
integração25 atualizados; revisão automática do próximo head deve terminar
sem achados/pendências antes do merge. Próximo: semântica dos comandos da
coluna12, uso deAP0207365c, preservação dos slots e mapeamento vddcal.


## 2026-10-25 — plano NEWTIME consolidado após conferência do usuário

Registrada a orientação de substituir, como base de trabalho, as seções
2.8 a 2.13 do plano recebido pelo relatório newtime-consumers-hzc2.md.
Criado plano consolidado com níveis de evidência, correções, pendências,
próximas análises estáticas e critérios de conclusão. A confirmação do
usuário não foi tratada como nova execução ou prova de estado físico.

Precisados os três despachos: MOVs 263d8/2646c/264c4 carregam W2=26;
LDRs 263d4/26470/264cc usam deslocamentos 200/208/208; BLRs
263e4/26478/264d4 usam slots 25/26/26. Nove instruções reconferidas no
sboot fixado e no GNU. Mantidos como pontos fora do escopo de execução
26e14, 25b80, 2d5f8 e 2e4b4, além dos demais consumidores externos à
cadeia do callback. 67630 permanece offset interno ao parser candidato
vddcal, com mapeamento/vínculo pendentes.

Roadmap passou a apontar para o plano atual: primeiro leitores de
AP0207365c e preservação/recargas de ponteiros e slots; depois semântica
dos comandos, mapeamento vddcal e grafo entre as fases. README, índice,
relatório-base e auditoria da integração #26 atualizados. Nenhum script,
modelo, limite de execução ou resultado científico alterado.

Na retomada havia um log XNU local truncado: os 2560 bytes eram prefixo
exato dos 63167 bytes versionados. Cópia preservada com SHA-256 antes de
recuperar o conteúdo de HEAD; três temporários de ferramentas também
preservados fora do Git. Essa recuperação não gerou diff no log nem
nova evidência de execução.

Validação documental: relatório GNU1171/156 alvos/34 operandos reproduzido
byte a byte; links locais do projeto e diff conferidos. Sem nova suíte
ou QEMU, pois os executáveis e o harness não mudaram. A revisão automática
do novo head deve concluir sem achados/pendências antes da integração.

## 2026-10-25 — recargas NEWTIME e outro leitor da coluna 1

Base eb1f1d7, análise estática. Recuperado o BL fornecido e conferidos os
hashes anteriores de sboot/vddcal; nenhuma imagem adicionada ao Git.
Leitor reproduzível identifica 0x28808, alvo nominal do slot14 de30e50:
15 recargas do payload31758, 14 envios por BLR e um BR final. Os 14
primeiros valores são u32; o último usa LDRSW. Dispatch recarregado de
31998 com método+72; célula inicialmente zero, escrita condicionalmente
por1dcbc(X3) e2d394(X0). Origens e método ainda abertos.

Confirmadas recargas da coluna12 e mudança condicional das cinco bases
30f98 em2d270 (de finais6000 paraf000). Não foi afirmada preservação dos
slots nem exaustividade de aliases/escritas. StoreAP0207365c conferido;
nenhum leitor estabelecido. Ausência de literal u32/u64 não exclui
endereços calculados. Primeiro item do plano ficou parcial, com próxima
aresta31998/método+72. README, índice, plano e roadmap atualizados.

Validação: GNU324 palavras/18 alvos relativos, operandos dos15 envios
conferidos; relatório reproduzido byte a byte. Três recusas CLI (curto,
longo, alterado), 53 testes NEWTIME e links locais passaram; diff conferido.
Não houve execução QEMU ou no telefone nem ampliação de escopo. A revisão
automática do novo head deve concluir sem achados/pendências antes do merge.

## 2026-10-25 — inicializador de 31998 e binding nominal até SMC

Base a50a1db. Rastreado X3 preparado por17fbc/17fc0/17fc4 para tabela307e0,
fornecido porBL18000 a1dc90 e publicado condicionalmente em31998 por1dcbc.
Célula30828 (+72) contém02100420, nominalmente16420: SMC#0;RET. A cadeia
dos15 envios de28808 possui assim destino nominal concreto, condicionado
à preservação. Segundo escritor2d394 recebeX0 ainda sem origem; seu alvo
aparece no slot47 de31408 (célula31580). Execução/ordem não estabelecidas.

A convenção pública de include/soc/samsung/exynos-smc.h na revisão fixada
756951ae58e9e9eff789ea07bc5a9d07ed5e4ea0 usaSMC_CMD_REG=-101 eSFR_W.
Fonte reconferida por URL fixada, hash e linhas de macros registrados.
Inversão deriva15 endereços candidatos de1a340400 a1a3404b4 com lacunas;
nove valores diferem entre subtabelas12b/11b. Não há prova de atendimento,
resposta, nomes físicos de campos ou correspondência da fonte com o monitor
HZC2. Não houve execução QEMU/SMC/telefone nem ampliação do escopo.

Novo extrator e JSON reproduzidos byte a byte; 324 palavras anteriores mais
46 palavras/3 alvos/14 operandos novos conferidos no GNU. Três testes novos
sobre a inversão (conhecidos, limites/roundtrip e classes/tipos inválidos),
56 testes NEWTIME aprovados. Três recusas CLI por imagem curta/longa/alterada,
764 links locais, compilação Python e diff conferidos. Relatório, README,
índice, plano, roadmap e auditoria do PR28 atualizados. Próximo: despacho
do slot47/X0, escritores/aliases e semântica física dos campos candidatos;
AP0207365c e ordem real permanecem abertos. Revisão automática do novo head
deve terminar sem achados/pendências antes da integração.

## 2026-10-25 — auditoria parcial do slot47

Base a60cd37. A origem deX0 e o despacho verdadeiro da célula31580 não
foram resolvidos. Criado inventário reproduzível de26432 palavras BL2,
com LDRX unsigned e LDPX signed sem writeback, testando ambos os elementos.
Deslocamento376 aparece em quatro LDRs (24784/24adc/24ba0/2501c), nenhum
LDP. Nos caminhos de base selecionados, todos usam30fe8, célula31160,
ponteiro02116300/alvo2c300; não são oslot47 de31408/célula31580/alvo2d364.
Os quatroX0=4 não foram atribuídos ao escritor do binding. Retenção da
base conforme ABI e preservação das células continuam condições.

Busca B/BL para todas as instruções da função2d364–2d3bc não encontrou
candidato no intervalo BL2. Isso não exclui índices em registrador, cargas
literais/pre/post-indexadas, cópias, aliases ou outros módulos. Exploração
temporária por disassembly fora desse inventário não foi promovida a prova
de ausência. X0zero só pula store2d394; leituraAP02073600 já ocorre antes
do teste, e callbacks seguem depois. Não há observação runtime.

Relatório/extrator/JSON e quatro testes novos do decoder adicionados;
README, índice, plano, roadmap e auditoria doPR29 atualizados. Próxima
frente: exportações/cópias e bases recebidas que transportem31580, antes
de atribuir um valor aX0. Resultado parcial explicitado, sem ampliarQEMU.
Validação: GNU84 palavras/3 alvos/22 operandos, reprodução byte a byte,
60 testes NEWTIME, três recusasCLI, 772 links, Python e diff aprovados.
Revisão automática deve concluir sem achados/pendências no novo head antes
da integração; nenhuma chamada SMC ou execução no telefone.

## 2026-10-25 — transportes da célula31580, resultado parcial

Base dc5e745. Reaplicado o decoder dos sete corpos exatos de cópia à
janela nominal211b408–211b588. Nenhuma origem/destino intersecta a tabela;
nenhum transporte da célula211b580 por esses corpos/literais. Projeção
exige oito bytes completos, sem promover sobreposição parcial a ponteiro.
Preservação, aliases e execução seguem abertos.

Inventariados 46BL e1B para1fcc4 em16000–ec000; PCs reconferidos noGNU,
sem supor alcançabilidade. Três origens examinadas:211b630 (W19 não fechado),
211b668/32 bytes e21ab6a4/52 bytes. Nenhuma contém os bytes da célula;
destinos desconhecidos não excluem sobrescritas. Restam44 referências sem
análise de argumentos, além de indiretas/outros helpers. BuscaB/BL para
2d364 ampliada atéec000, sem candidato. Literais e formasMOVZ/MOVK
selecionadas não forneceram endereço da tabela/célula; não prova ausência
de exportação ou chamador. OrigemX0 continua sem solução.

Novo extrator, JSON e quatro testes de projeção; documentação atualizada,
README condensado mantendo os links históricos e auditoriaPR30 registrada.
Cinco temporários de ferramentas preexistentes foram preservados fora do
Git com hashes antes de remover suas cópias locais; nenhum binário adicionado.
Validação: GNU141 palavras/56 alvos/11 operandos, reprodução byte a byte,
64 testesNEWTIME e16 dos laços, três recusasCLI, 781 links, Python e diff
aprovados. Sem execuçãoQEMU/SMC/telefone ou ampliação de escopo. Próximo:
argumentos e wrappers das cópias parametrizadas, distinguindo transporte,
sobrescrita e uso como função. Revisão automática do novo head deve concluir
sem achados/pendências antes da integração.

## 2026-10-25 — revisão global e prioridades do projeto

Base 43356de, main remota/local conferidas; zero PRs/issues abertos antes
da entrega documental. Relidos os pontos de entrada, roadmap, código de
entrada/main R10, diagnóstico, linker, loader em quarentena, testes e
frentes Samsung/memória/XNU. READMEs anexos relidos nos caminhos locais.
Escopo selecionado, sem alegar auditoria linha a linha de todos os drivers.

Rerodados FDT43 e materialização17 sob ASan/UBSan; contêiner passou com59
antes do build e60 após compilar o ELF real. A diferença vem de teste
condicionado à existência de r8/build/r10_payload.elf. Compilação real
aprovada, com warnings preexistentes nos módulos experimentais MCT/SMP.
Diagnóstico QEMU:6 entradas+6 recusas. Loader com main real:1 handoff,
25 IRQs observadas e5 recusas. R8/R9 e XNU não foram repetidos nesta revisão.
Comandos, saídas PASS e hashes de logs/fontes registrados em JSON público,
sem firmware, dados do aparelho ou novos executáveis adicionados ao Git.

Não há workflow rastreado em .github. Recomendada como próxima implementação
uma validação única que construa o ELF real, recuse skips obrigatórios e
execute host/QEMU com CI. Implementação ainda planejada; lógica do payload
e testes não mudou. Próxima investigação principal: contrato de carga e
canal de recuperação dos128 bytes do diagnóstico Samsung, com estado de
entrada/coerência. NEWTIME e suas44 referências restantes ficam paralelas;
memória/FDT final e R10 de uma CPU precedem expansão e XNU físico.

Criada revisão global com escopo, resultados e critérios; roadmap atualizado
para base PR31, novos gates e rodapé atual. README e índice apontam para a
revisão atual; catálogo inclui leitores NEWTIME recentes. Documentação do
contêiner explicita59/60 conforme o build. Auditoria PR31 registrada.
Dois temporários preexistentes de ferramentas foram preservados fora do Git
com hashes antes de remover cópias locais. Sem comandos no telefone, flash,
SMC ou ampliação do escopo de execução de firmware. Links e diff conferidos;
revisão automática do novo head deve concluir sem achados/pendências antes
da integração, conforme AGENTS.md.

## 2026-10-25 — baseline obrigatório e workflow de validação

Base d46e787. Implementado scripts/validate_baseline.py: diretório novo,
compilação real antes dos testes, oito etapas obrigatórias, logs separados,
resumo JSON/hashes, timeout e falha se faltarem assinaturas de cobertura.
test_payload.py exige ELF real com --elf/default e sai2 se ausente; não
existe mais PASS59 por skip implícito. Importação das fixtures preservada.
Makefile mantém o default all e adiciona USE_SYSTEM_TOOLS=1 e tool_versions,
permitindo ignorar tools/root sem remover dependências offline.

Sete controles do runner passaram, incluindo exit0 sem cobertura, exit7
com PASS, ELF ausente, Python otimizado, diretório repetido e timeout com
descendente em outra sessão ignorando SIGTERM. Limpeza usa /proc/pidfds
para alcançar processos QEMU em novas sessões sem sinalizar PIDs reciclados.
Controles CLI de timeout inválido, reuso e timeout real também passaram;
o último deixou resumo failed e interrompeu as etapas posteriores.

Baseline completo local passou em build/baseline-final: FDT43,
contêiner60 com BSS/pilhas reais, materialização17, diagnóstico6+6 e
loader1+5;24 IRQs no caso positivo. GCC14.2/binutils2.44/QEMU10.0.13.
Warnings preexistentes de MCT/SMP preservados no log. UBSan fatal no runner.
Comandos, resultados, hashes de logs/fontes registrados em evidência JSON.

Workflow Baseline em PRs/main/manual usa Ubuntu24.04 e ferramentas APT,
com limite15min, token read-only, ações oficiais fixadas por SHA e
logs/resumo como artifact14dias. O YAML não é prova de sucesso hospedado;
conferir o check real e a revisão automática completed do head exato sem
achados/pendências antes de integrar. Não altera proteção de branch nem
substitui AGENTS.md. Pacotes/imagem hospedados ainda não são bit a bit fixos.

README, índice, catálogo, formato e roadmap atualizados; auditoria PR32
registrada. Próxima entrega principal: matriz do percurso Samsung e leitura
dos128 bytes, com acesso/entrada/coerência documentados. Sem execução de
firmware Samsung, SMC ou telefone, sem ampliação do escopo NEWTIME.

### Continuação — CI sem ROM de rede opcional

O primeiro run40240373832 doPR33 passou build e host43/60/17, mas falhou
na abertura GDB do diagnóstico com QEMU8.2.2 doUbuntu24.04. Nenhum merge
foi feito apesar da revisão automática completed limpa no head60b1d91.
Reprodução local desse QEMU, sem ROMs opcionais, mostrou a mensagem
failed to find romfile efi-virtio.rom; com -nic none ele inicia a espera GDB.
Desativada a NIC nos alvos do diagnóstico e loader, que não usam rede.
O harness do diagnóstico agora imprime stderr/QEMU antes de propagar erro,
preservando a causa no log do runner. Nenhuma mudança no código do payload.
Nova validação deve cobrir ambos QEMU10 e8 e repetir CI/revisão no novo head.

Baseline completo repetido e aprovado em QEMU10.0.13 e binário Ubuntu8.2.2,
ambos com GCC14.2/runtime local. O segundo ensaio usou caminho sem ROMs de
rede, sem instalar ipxe; todos43/60/17,12diagnóstico e1+5loader passaram.
Essa compatibilidade local não foi confundida com imagem hospedada.
Evidência atualizada com os dois conjuntos de logs e a falha inicial doCI.

A conferência externa encontrou um log de build incompleto no workspace,
divergente do hash calculado ao concluir a etapa. Captura alterada para
pipe com um único escritor de log antes do hash. O controle de integridade
agora inclui20KB de stderr de um descendente. Também reproduzida a ausência
de task/*/children e a diferença entre PIDs locais e /proc neste ambiente:
limpeza passa a seguir PPid/NSpid e o controle verifica morte por pidfd,
em vez de interpretar arquivo /proc ausente como processo encerrado.

## 2026-10-26 — contrato de carga/recuperação e leitor do registro

Base b70c3a9 apósPR33. Conferidos os contratos existentes de Image, cópia/salto
LK, coerência, logs/console, acesso shell e referência de kernel. READMEs
anexos relidos; são instruções de build, sem transporte de carga/recuperação.
Consolidada matriz do MarcoA: último relato sem root/travado, aceitação de
imagem própria, posse/coerência e aquisição continuam sem percurso completo
demonstrado. Logs stock/bugreport não equivalem à recuperação da Image própria;
debug-snapshot não é RAM livre. Nenhum novo acesso ao aparelho foi feito.

Adicionado inspect_entry_record.py:128bytes exatos, referência Image v1,
base esperada e snapshot completo opcional. Valida header/layout, marcador,
versão/tamanho, EL/M/C, DAIF/SPSel, reservas e endereços. Com snapshot, compara
todo o código/header e registro. Origem, frescor e autenticação continuam
explicitamente não verificados; marcador ausente não identifica uma recusa.
O leitor não dereferencia x0, não procura RAM e não escreve dados do aparelho.

Dezessete testes de host passaram. Harness QEMU usa o leitor nas seis entradas
aceitas e rejeita seis capturas sem marcador; conserva as verificações de
registradores/código/guards. Nova opção --output-dir exporta referência,
registros, snapshots e manifesto QEMU com hashes, recusando diretório existente.
Offset do leitor conferido contra símbolos ELF; nenhuma mudança no assembly.
Baseline/CI ganha nona etapa obrigatória e exige a integração do leitor.

README, índices, diagnóstico, baseline e roadmap atualizados; auditoriaPR33
registrada. Próximo: delimitar uma interface disponível de carga/aquisição,
seus despachos, permissões e preservação, mantendo a investigação estática.
Nenhuma liberação de MMIO/SMC, ampliação NEWTIME, flash ou mudança de bootloader.

Validação final: nove etapas do baseline passaram, incluindo43/60/17,
diagnóstico12, loader1+5 e leitor17. Roundtrip CLI de seis snapshots completos
e seis recusas passou, incluindo não sobrescrita de diretório. Nove hashes
dos logs e hashes de fontes/capturas registrados em evidência JSON. Quatro
remanescentes preexistentes de ferramentas preservados fora do Git antes
da organização local. Revisão automática limpa do head exato e CI devem
concluir antes do merge, conforme AGENTS.md.

## 2026-10-26 — perfis de dump e envio RDX estático

Base715a5e3. Verificado SHA exato do sboot e rastreados pontos ligados a
upload/RDX. Tabela245340 contém quatro entradas de40bytes, copiada para
pilha e convertida por12df68: log,boot_ram,auto_comment,summary.html.
Nenhuma cobre o envelope conservador da janela candidata do diagnóstico.
boot_ram corresponde à janela nominal da imagem LK e não à Image do kernel;
log exporta2MiB sem o cabeçalho exigido pelo leitor debug-snapshot.

Descritor de saída usa flag+0,nome+4,início+24,fim inclusivo+32,stride40.
A conta do fim é modular e o corpo não rejeita tamanho zero/overflow;
guardas do extrator são host. Caminhos acrescentam dados relativos0xcd31d0,
stride32,tamanho=[+8]+[+24],contador em2 e limite de unidades512MiB. Valores
de execução não foram obtidos nem preenchidos a partir dos12GB do log.

Registro de callbacks116e88/17b8d0, bits17/16 e setterORR de bit16 foram
delimitados. Recorte11786c encaminha blocos até0x80000 para112400/112338
e backend18c4c8, com ramo alternativo de armazenamento. Não é prova de
autorização de pedidos, bindings USB, retenção ou canal disponível no telefone.
Gate do cmd_upload e wrapper FMM têm fluxos diferentes; não se equiparam
FMM/AVB nem se atribui escrita de flag ao helper146ba0 não reconstruído.

Novo extrator exige hash/objdump, sem depender de Capstone ou executar firmware;
GNU488palavras/103alvos/61operandos. Quatorze testes novos cobrem layouts,
limites, fim modular e identidade recusada. Relatório, README, índices,
contrato, roadmap e auditoriaPR34 atualizados. Próximo: escritores da tabela
relativa0xcd31d0 e preservação de bindings/bytes no percurso candidato.
Nenhum MMIO/SMC/cliente de dispositivo, alteração de políticas, flash ou
ampliação QEMU; o diagnóstico continua estacionando em WFE sem saída USB.

Validação: 14 testes novos e 15 do decoder de fluxo passaram, relatório
reproduzido byte a byte, duas recusas CLI com cópias truncada/alterada do
sboot e original intacto. GNU488/103/61, Python, hashes e835 links conferidos.
Nenhum código do R10 foi alterado; CI do novo head deve validar o baseline
existente e a revisão automática deve concluir limpa antes de integrar.

## 2026-10-26 — origem RDX encontrada e conclusão para a sonda

Base ce67fc5 após PR35. A busca estática encontrou `0xee370`: o getter
147e88 retorna S=0xcd31a8, o store ee3d8 escreve o primeiro banco em S+0x28
e o laço escreve pares início/tamanho de16bytes, em unidades de512MiB.
No índice4, ee41c muda a base para0x880000000. O append15e0e8 consome dois
bancos por iteração; a string de nome é `ap`. Dois primeiros bancos
produzidos/conservados e append positivo dão o descritor
[0x80000000,0xc0000000), que contém todo o envelope candidato da sonda.
A origem/cobertura nominal está resolvida; não é mapa físico adquirido.

Cache0xaa7ea8 pode ser publicado por11b6c0/11b6f0/11b758 e limitado por
11b798; chamador147310 passa quatro bits. Os12GB do log não substituem a
leitura deAP0x02038848 ou a contagem consumida. O exemplo24 do relatório
é fornecido pelo host. Cauda ímpar lê tamanho adicional não inicializado
pelo produtor; modelo mantém desconhecido. Somar tamanhos não valida
contiguidade, wrap, RAM livre ou preservação de uma tabela alterada.

Tabela305530 e entradas de init29b148/29b178 ligam nominalmente o backend
ao DWC3: 113a60/18d1b0 publica operações,18d210 publica contexto,
slot+0x38→114fe0/114eb8,slot+0x48→114c18/114b10. Seleção de fa7b0 por
nível/flags e precedência dos bits17/16 delimitadas; sem execução ou
garantia de bindings mutáveis, endpoints, autorização completa ou progressoUSB.

Recompilada a fonte inalterada da sonda: Image384bytes,registro em256;
GNU e palavras conferem laços fechados `wfe;b` em0xd0/0xd8. Não contém
chamada/retorno/salto indireto no texto de entrada. Conclusão: a sonda
atual não retoma cooperativamente o LK para produzir o dump. Cobertura
existe no código; aquisição depende de percurso compatível e canal
independente ou retomada com preservação validada. Reset exige observação
de retenção, não está demonstrado. Nenhum `ret` foi acrescentado.

Extrator fixado por hash confere GNU839palavras/202alvos/85operandos,
slots e initrecords;16 testes novos+14 anteriores de dump+15 de fluxo
passaram. Relatórios novo/anterior reproduzidos byte a byte, duas cópias
truncada/alterada recusadas com exit2, original intacto. Prova dos laços,
hashes e comandos em `lk-rdx-memory-validation-20261026.json`.
README, índices, contrato, roadmap e auditoriaPR35 atualizados. Nenhum
firmware Samsung, MMIO/SMC, cliente de dispositivo ou telefone executado;
escopo NEWTIME preservado. Aguardar CI/revisão automática do head exato
e conferir threads antes do merge, conforme AGENTS.md.

Conferidos também845 links relativos do projeto, Python, diff e hashes das
fontes, relatório e dez logs de validação. Documentação de dependências
instaladas em tools/root ficou fora da conferência de links do projeto.

## 2026-10-26 — continuação de retorno da Image no LK

Base3cc06d6 após PR36. Seguido o retorno hipotético normal do BLR X4
em0xfbe14: epílogo0xfbe18 forçaW0=0, recupera X19/X20/X21/X29/X30 e
SP, depois RET. Dois tails do entry inicial `sbl_boot` restauram o frame
e fazem B para0xfbc10, conservando o link nominal do wrapper0xfaa54.
O wrapper força zero novamente, recupera seu frame e retorna a0xfa5f4,
que chama0x11aba8. A string de fallback identifica `thread_exit()`.

Descritor inicial0x29b030,entryFAB48,wrapperFAA40,construtor11a1e0/11a068,
campos thread+270/+278 e seedFA5D0 da pilha estão ligados estaticamente.
Nenhum desses bindings iniciais é medição de thread/contexto do telefone.
Os epílogos dependem de leituras da pilha e não restauram SCTLR/DAIF/TPIDR.
O bootstrap limpa IRQ antes de chamar, não no retorno da Image. Contexto
compatível e preservação não foram estabelecidos; BLR não fornece sozinho
uma ABI de retorno físico para o protocolo de Image.

Thread_exit guarda status em+280/estado5 em+2c e chama119f28. Se esse
scheduler retornar normalmente, alcança panic18f8a8. Corpos locais de
saída/panic não têm RET. Nenhuma transferência direta aos três pontos RDX
selecionados aparece nesses blocos, sem excluir callees, callbacks mutáveis,
outras threads, traps ou reset. O destino nominal é terminar a aplicação;
RET isolado não constitui mecanismo de observação cooperativa. Sonda
permanece em WFE, sem modificação ou execução adicional de firmware.

Novo extrator exige o sboot exato, GNU294palavras/57alvos/58operandos e
sete grafos locais com continuação de chamada explicitamente condicional.
14 testes novos e15 do decoder passaram; relatórios novo, RDX e chamadas
finais reproduzidos exatamente. Duas cópias truncada/alterada recusadas
com exit2 e original intacto. Comandos e hashes em evidência JSON.
README, índices, retorno, matriz Samsung e roadmap atualizados, com
auditoria do PR36. Três remanescentes preexistentes de ferramentas foram
preservados fora do Git com hashes antes da organização local.

CI pós-merge36 encontrado cancelado na instalação, sem baseline executado;
job reexecutado nesta continuação, separado do PASS do head antes do merge.
Nenhum MMIO/SMC, cliente USB, comando no aparelho ou ampliação NEWTIME.
Aguardar CI/revisão automática limpa do novo head e conferir threads antes
do merge, conforme AGENTS.md.

Conferidos859 links relativos e hashes das fontes, relatório e sete logs.
A segunda tentativa do run40431618302 concluiu success no merge3cc06d6,
job121992403220; auditoriaPR36 atualizada antes de publicar esta entrega.

## 2026-10-27 — panic e recuperação de contexto HZC2

Base 0d80be2. Resolvidas as rotinas 205788 (contador), 17d880 (halt) e
205818 (recuperação via contexto e ERET). Produtor 202800 guarda X30 como
PC; não há destino fixo RDX nesse mecanismo. Relatório, JSON e analisador
fixados pelo hash do firmware. GNU 223 palavras/25 destinos;
29 testes existentes do decoder/grafo passaram, reprodução exata e duas
recusas de entrada corrompida. Sem firmware executado ou sonda alterada.
A captura física segue pendente; esta entrega fecha a semântica local de panic.

## 2026-10-27 — configuração LK após a cópia

PR38 reproduzido byte a byte e 29 regressões passaram. Continuação identifica
0x151b10 como dispatcher com ações CP/fingerprint e serviços SMC concretos;
retorno normal zero não é prova de autenticação. Extrator fixado ao SHA,
201 palavras/60 destinos GNU, oito grafos e nove strings. Sem execução
Samsung ou alteração da sonda. Monitor e outros callees seguem fronteiras.

## 2026-10-27 — origem do bitmap de política

Base42d2bb6, CI pós-merge40453852082 success. Fonte sboot restaurada e hash
exato conferido. Encontrados bitmap de32 bytes, produtor get_token_mode,
cópia intermediária workspace+29f68 para resposta+120 e publicação cd6618.
423 palavras/93 destinos GNU; sem execução Samsung. Prefixo ENG e lookup
STEADY são evidência nominal; produção do workspace e valores reais abertos.

## 2026-10-27 — escritor dos modos do token

Base4546b24, PR40 integrado. Ligado comando21 às duas tabelas e ao handler
0x13a998: lista de até128 IDs≤255, OR em workspace+0x29f68 e bit5 ao completar
inclusive lista vazia. Erro tardio deixa escritas locais, mas o caller desvia
antes da publicação global. Parser136eb0/helper138740 e token ativo continuam
opacos. Evidência: [análise](docs/lk-token-modes-hzc2.md) e
[validação](docs/references/lk-token-modes-validation-20261027.json).

## 2026-10-27 — observação do boot stock via ADB/dumpstate

Base436b539; usuário encerrou a alternativa Odin e pediu continuidade com
as coletas recebidas. ZIP privado permaneceu fora do Git. Extrator por lista
de permissão preserva linhas/hashes e seis campos SEC_DRAM/SEC_PGTBL/Harx.
A adjacência SEC_DRAM→Harx produz chamada de tamanho zero no cenário do
construtor, sem prova de FDT final. Token: mensagem316 corresponde ao ramo
de prefixo diferente de ENG, não a prova de partição vazia/bitmap zero.
[Análise](docs/bugreport-boot-hzc2.md) e
[validação](docs/references/bugreport-boot-validation-20261027.json).

## 2026-10-27 — resultado local do banco zero no editor

Basec2e41bb. Seguidos 0xf1570, helpers e editor FDT original HZC2. Com
espaço, cria memory@c0000000 com reg de tamanho zero; falta de espaço deixa
edições parciais. Caso de reg ausente com tipo preexistente termina W0=0
apesar da falha de reg. Dezesseis casos QEMU, duas posições de laboratório,
substituições explícitas de snprintf/strtoul/printf e conferência de bytes,
ABI/sentinelas/código. Modelo do walker encaminha zero, guard uH falharia;
sem walker/HVC/uH físico ou FDT final capturado.
[Análise](docs/lk-zero-bank-editor-hzc2.md) e
[validação](docs/references/lk-bank-editor-validation-20261027.json).

## 2026-10-27 — PSCI editado depois dos bancos

Base8f88999. Seguido trecho posterior: 0xfb52c chama 0xf9470, que sob
flag Harx tenta smc→hvc em /psci/method. Mensagem do ramo após setprop
não negativo observada na linha409533 do LAST KMSG privado, tempo2.946751.
Extrato por lista de permissão separado preserva relatório anterior.
24 casos QEMU com implementação FDT/comparações originais, só printf
substituído; banco zero preservado nessa rotina. Comprimentos curtos aceitos
no ensaio não são evidência de dados malformados no aparelho. Corrigidas
afirmações que confundiam DTB base com método após edições do LK.
[Análise](docs/lk-psci-final-edit-hzc2.md) e
[validação](docs/references/lk-psci-final-validation-20261027.json).

## 2026-10-27 — observação NEWTIME/opção 2 no runner

Basea12a8e2. Revistos escopo/obs.gdb/patch recebidos; harness continue não
usado, originais preservados como referência. Runner mantém preflight,
20000 instruções e fronteiras; snapshots de entrada/parada sem instrução
guest, sem leitura do literal AP fora do envelope. Quatro casos param no
gate, 1355/1495 instruções, hashes iguais à referência. 31f30 já entra ff
no arquivo, sem escritas até o gate: predição zero refutada sem demonstrar
preenchimento pelo descritor. JSON por linha e comparador próprio entregues;
compare.py/run_case.sh originais não recebidos. Nenhum avanço de escopo.
[Relatório](docs/newtime-gate-observation-scope-hzc2.md) e
[validação](docs/references/newtime-gate-observation-validation-20261027.json).

## 2026-10-27 — argumentos das cópias NEWTIME

Base `5b3ef6a`; CI pós-merge do PR #45 aprovado. Revisadas as 44 referências
pendentes e mantidas as três anteriores: 47 locais de B/BL para 0x1fcc4,
mais referências de wrappers. Grupos de 24 strings, buffers, índices com
sinal e metadados delimitados. O único chamador direto de 0x25400 recebe
índice não negativo do laço selecionado sob preservação ABI. O buffer X5
de 64 bytes aponta para investigação do slot 20 de outra tabela. Sem transporte
comprovado de `0x31580` ou origem de X0 resolvida. GNU 1320/231/46, 84 testes
NEWTIME, reprodução exata, três recusas e baseline aprovados. Sem executar
firmware ou ampliar o escopo QEMU.
[Análise](docs/newtime-copy-arguments-hzc2.md) e
[validação](docs/references/newtime-copy-arguments-validation-20261027.json).

## 2026-10-27 — origem dos buffers de canal NEWTIME

Base `68eacaa`, CI pós-merge do PR #46 aprovado. Encontrado escritor
`0x2d468`: quatro bases desde `0x02075a00`, passo 4016, e configuração em
`0x020798c0`. Chamada nominal `0x2f73c`, slot 18 da tabela `0x31408`.
Diretório `0x0223f000` delimitado: registros de 24 bytes, origem/tamanho
u32, lookup de 15 posições sem limite pela contagem. Modelos novos com/sem
charac_lvcc permanecem condicionais; stores antecedem os guards, sem prova
geral de bounds ou rollback. GNU 428/70/64, 95 testes NEWTIME e baseline
aprovados. Sem execução Samsung ou ampliação QEMU; slot 47 ainda aberto.
[Análise](docs/newtime-channel-origins-hzc2.md) e
[validação](docs/references/newtime-channel-origins-validation-20261027.json).

## 2026-10-27 — slot 20 NEWTIME e origem de X5

Base `912edb3`, CI pós-merge do PR #47 aprovado. Scan LDR/LDP de 160 bytes
classifica 16 cargas; oito usam nominalmente `0x30fe8`/slot 20, com nove BLRs:
sete X5 zero, duas SP+0xc0. Delimitadas construção de 16 u32 por diferenças
de amostras + base aditiva, cópia de 64 bytes e leituras low16 no bit 13.
Sem valores físicos ou transporte demonstrado do slot 47. Busca adicional
de LDR literal/ADR/pares ADRP+ADD e offsets 1408/5504 mantém despacho/X0
abertos. GNU 486/48/41, 108 testes NEWTIME e baseline aprovados; análise
estática, sem avanço QEMU.
[Análise](docs/newtime-slot20-hzc2.md) e
[validação](docs/references/newtime-slot20-validation-20261027.json).

## 2026-10-28 — dois switches NEWTIME com entradas relativas

Base `e9bcc87`, CI pós-merge do PR #48 aprovado. Material externo v5
reproduzido (137 testes sem skips, JSON igual salvo caminho da entrada).
Enumerados independentemente os BRs `0x1ada4` e `0x2f928`: arrays
`0x30108`/`0x30130`, 20 halfwords/5 bytes e 12/4 destinos. Os anchors
`0x1ada8`/`0x2f92c` são código, não as tabelas. Nenhuma entrada aponta ao
slot 47; os grafos locais deixam `0x1a668`, `0x1aff0` e o callback em
`0x2fa78` como fronteiras. O callback usa nominalmente slot 38/`0x31538`
→ `0x2d2e4`, condicionado ao bit 12 de AP0x02073698 e à preservação.
GNU 256/26/26, 131 testes NEWTIME (23 novos), 1023 links e baseline
aprovados; sem executar firmware Samsung ou
ampliar QEMU. [Análise](docs/newtime-jump-tables-hzc2.md) e
[validação](docs/references/newtime-jump-tables-validation-20261028.json).

## 2026-10-28 — continuação comum NEWTIME

Base `054f5c8`, CI pós-merge do PR #49 aprovado. Seguido o grafo local de
`0x1aff0`: 227 PCs, sete BLs e RET 0x1b378. Leitor 0x1a26c extrai quatro
campos de 16 bits; os seletores dos 20 casos cobrem 24 palavras sob
preservação, sem limite demonstrado no default. Delimitados layout de
quatro bytes, low24, correções de byte e argumentos; helpers numéricos
permanecem opacos. Contagem signed<=0 e Q zero preservados como endereços
sintáticos possíveis, sem declarar fault/alcançabilidade. Bases dinâmicas
não excluem aliases de 0x31580/0x31998; slot 47 e X0 continuam abertos.
GNU 784/111/52, 151 testes NEWTIME (20 novos), reprodução exata, três
recusas, 1036 links e baseline aprovados. Sem execução Samsung ou avanço
QEMU. [Análise](docs/newtime-common-continuation-hzc2.md) e
[validação](docs/references/newtime-common-continuation-validation-20261028.json).

## 2026-10-28 — auditoria da folha MIF e anexos GLM

Complemento no PR #50 sobre head remoto a6013d1 (árvore equivalente ao
commit local 18c3ec2). Reproduzidos 29 testes, JSON byte a byte e 49 encodings
GNU dos anexos, após adaptação de caminhos/runtime locais. Confirmados
53 palavras, 13 limiares e stores globais 31a70/74/78. Corrigido contrato:
X2/X3 são limiares carregados, não X2=13; CMP do switch é 0x13; ADR não
deriva base absoluta. Scan externo tem falso positivo W/X e não demonstra
exclusividade de escritores/chamadores. X2..X7 não conservam argumentos
iniciais através de chamadas; exemplo condicional MARGIN handle zero deixa
X2=0. Dois overwrites de retorno conferidos por caminhos. Modelo próprio
comparado em 144 estados sintéticos nos quatro GPRs de saída, sem executar
no aparelho/QEMU. Extrator GNU 203/37/34, 167 testes NEWTIME (16 novos),
reprodução exata, três recusas, links locais e baseline aprovados. Slot 47
permanece aberto. [Auditoria](docs/newtime-mif-bins-hzc2.md) e
[validação](docs/references/newtime-mif-bins-validation-20261028.json).

Correção ao cruzar os dois extratores: o E/X26 da continuação pode ser
substituído pelo lookup MARGIN em 0x1ad74/0x1ad78 quando o handle de
0x1ad68 não é zero; a descrição anterior só registrava a busca inicial.
Extrator/JSON/validação corrigidos, reprodução e três recusas repetidas,
167 testes aprovados. O conjunto GNU da continuação agora é 784/111/56.

## 2026-10-28 — resultado secundário e identidade Q=B

Base remota `2abb0e6` no PR #50. Prompt entregue para a frente paralela
MARGIN/callback nominal 0x1b96c/handle 0x30a48. Nesta frente, seguido
0x1a804: 172 PCs, três BLs e um RET. O alocador antecede os gates; seletores
2/3 com gate zero retornam B, caso contrário retorna Qnew. Campos u16 em
Rentry+0x420/+0x422 transportam low16(ponteiro-Rlate), sem reconstrução
integral. Ajustes Y por campos de dois bits, contagem unsigned UMULL e
layout da palavra delimitados; FP/dados dinâmicos continuam opacos.
Casos 2/3 copiam o mesmo bit para tag W27 e gate; o helper restaura X27
no epílogo. Sob preservação, tag/gate zero dá Q=B; se o laço E executa com
byte estável, as duas stores somam duas vezes ao mesmo byte módulo 256.
Não é observação no aparelho nem conclusão física/vulnerabilidade.
GNU 482/47/91, 192 testes NEWTIME (25 novos), JSON exato, três recusas,
links e baseline aprovados. Sem avanço QEMU; slot 47/X0 ainda abertos.
[Análise](docs/newtime-secondary-result-hzc2.md) e
[validação](docs/references/newtime-secondary-result-validation-20261028.json).

## 2026-10-28 — MARGIN e correção da tabela de nomes

Base remota `4065cfe` no PR #50. Reproduzidos 44 testes, JSON byte a byte
(dois anexos idênticos) e 200 checks GNU. Confirmados callback 0x1b96c,
publicação 0x30a48 e payload MARGIN de 368 bytes, com MIF/INTSCI e matrizes
13×12. Corrigido o endereço derivado de 0x1825c: 0x30930, não 0x31930;
nomes são estáticos no arquivo. Os casos que casam são 0/19 e derivam tag
255 dos respectivos destinos da jump table. Sob o driver, nomes/registros
preservados e handles zero/construídos, a store em Q é pulada; E é zero nos
casos Q=B 2/3. O modelo anterior de soma dupla permanece condicional ao
código, mas não é demonstrado por esse dataset preservado. Modelos externos
não respeitavam o limite positivo count, wrap W no skip de nomes e wrap X
no bump; três contraexemplos registrados. H/R mantidos simbólicos porque
as alocações anteriores não foram modeladas. Ordenação é de programa, sem
prova de gates/sucesso real. GNU 595/111/62, 217 testes NEWTIME (25 novos),
JSON exato, três recusas, links e baseline aprovados. Sem avanço QEMU.
[Análise](docs/newtime-margin-hzc2.md) e
[validação](docs/references/newtime-margin-validation-20261028.json).

## 2026-10-28 — slot 38, coluna 13 e índice u8

Base remota `8b1dabd`, PR #50. Frente ASV/GEN n/W19 delegada pelo usuário
ao GLM; esta continuação segue a folha nominal 0x2d2e4. Treze palavras,
sem stores/calls, duas cargas anteriores ao retorno antecipado, comparação
signed, ASRV W e retorno index/-1 delimitados. Dois produtores de 0x318f0
somam offset W antes de SXTW, sob alias fixo da coluna 13 NEWTIME. As 22
linhas usam três subtabelas com mask=0x1ff. Nove chamadas diretas a 0x22370
enumeradas; cinco têm seletor 0 e LDRB -> slot22 nominal RET -> W1, levando
índice u8 ao slot38 sob preservação de slots/registros/frame. Só 0..7 passam;
8 é rejeitado mesmo com bit8 ligado. Índices negativos do contrato geral
não foram demonstrados nesses cinco caminhos. Retorno controla RMW byte
em X2+1 do dispatcher, limpando bit1; destino/aliases/gate não observados.
GNU363/35/73, 245 testes NEWTIME (28 novos) e comparação independente das
13 palavras em 3922 combinações. JSON reproduzido, três recusas CLI,
1097 links e baseline R10 recompilado aprovados. Sem execução de firmware
Samsung ou ampliação QEMU nesta análise; slot47/X0
continuam abertos. [Análise](docs/newtime-slot38-hzc2.md) e
[validação](docs/references/newtime-slot38-validation-20261028.json).

## 2026-10-28 — buffers do slot38 e restauração condicional

Base remota `0eae442`, continuação estática sem sobreposição com ASV/GEN
do GLM. X20/B vem de linhas das colunas 6/7; k u8 e controle low16 escolhem
ramo baixo/superior. 8512 planos completos (2752 com chave ausente excluídos)
formam 88 perfis das colunas 4..9. Em 33264 caminhos de host comprimidos,
as janelas B de 72 bytes ficam em [0x02074600,0x0207925c), sem alcançar a
tabela A/cache/binding nominais. Exclusão não cobre pilha/A/C/callees.
Os 880 caminhos aceitos por slot38 ficam nas linhas; 36 pares chave/linha
têm bit9 do primeiro u32 ligado na fonte preservada. Backup B em F+256
antecede a consulta, e restauração ocorre depois de três chamadas indiretas.
Retorno -1 não aborta o wrapper nem protege cópias anteriores. Seis cópias
e helper byte-a-byte delimitados; N inicial 16/17 cabe no frame de 448,
mas é relido. Backup alterado, alias de pilha, falha de retorno e N diferente
refutam a restauração incondicional. Slot20 nominal segue método dinâmico
[binding31998+56], mantido opaco. GNU193/15/94, 277 testes NEWTIME (32 novos)
e 90 casos dos produtores X20 decodificados independentemente. JSON exato,
três recusas CLI, 1110 links e baseline R10 recompilado aprovados. Sem execução Samsung
ou ampliação QEMU; slot47/X0 ainda abertos.
[Análise](docs/newtime-slot38-buffers-hzc2.md) e
[validação](docs/references/newtime-slot38-buffers-validation-20261028.json).

## 2026-10-28 — auditoria do retorno ASV/GEN do GLM

Base remota `3e3a868`. Recebidos dois JSONs ASV idênticos, mas sem o extrator
ASV ou a suíte anunciada de95 testes. Arquivos MARGIN/MIF anteriores não
substituem esses entregáveis. Auditoria própria confirma n13 e fórmulas
condicionais W19, mas encontra células GEN deslocadas um u32: corpo+8, não+12.
VMIF pode habilitar chaves0..12, VINTSCI2..12. F152 contém subkeys0/4 ou0/2,
não421/141; argumentos de fallback obrigatório não conferem. Compactação MIF
condicional modelada. Pedidos X1 corretos ffffffffc4002400/2401/2402.
Onze endereços após a matriz,13 leituras por W19 fixo; reserva total+4 é
distinta de matriz e origem copiada. NULL D pode ser lido antes da saída n0.
Extrator próprio GNU972/159/61, 298 testes NEWTIME (21 novos), JSON exato,
três recusas CLI, 1122 links e baseline R10 recompilado aprovados. Sem
execução Samsung ou ampliação QEMU nesta análise.
[Auditoria](docs/newtime-asv-gen-hzc2.md) e
[validação](docs/references/newtime-asv-gen-validation-20261028.json).

## 2026-10-28 — método +56, comando6 e fila antes da restauração

Base remota e00c9b1, PR #50. Slot20 nominal 2f488 usa binding31998+56;
provedor307e0 aponta por30818 para17d84. Wrapper chama17d1c, que lê low24
de M32[R+M16[R+20]+4*u32(k)] e publica {0,valor24,6,6}, distinguindo o
frame local {0,valor24,6,0}. Envio e espera são folhas; registradores
transportados conferidos por GNU, com reloads de base/passo explícitos.
Índices e endereços W32, shift W em cinco bits, UDIV zero e recarga P
delimitados. Poll exige status low4 não zero e palavra completa igual a0
nesse pacote; sem timeout sintático ou cópia de corpo da resposta.
Restaurar B não restaura fila/MMIO. Não demonstrada ligação de valor24 a
B ou consumo físico; retorno posterior via31040/2a24c ainda aberto.
Produtor do u16 ligado a1912c: primeiro domínio MIF, vetor U retornado
pela continuação ASV. Sob raízes/roundtrip preservados, valor24 é
level[k]*1000 mascarado; byte MARGIN superior é removido. Truncamento
u16 pode impedir roundtrip, e aliases U/B não foram excluídos.
Extrator próprio GNU207/14/107, 32 testes novos e 330 NEWTIME aprovados.
JSON reproduzido, três recusas CLI, links e baseline R10 recompilado
registrados na validação. Sem execução Samsung ou ampliação QEMU.
[Análise](docs/newtime-method56-hzc2.md) e
[validação](docs/references/newtime-method56-validation-20261028.json).

## 2026-10-29 — comando6, canal1, FVP e ponte para DVFS

Base a2b02e2, PR #50. Inicializador Thumb publica tabela73c0 em8008;
canal1 de passo72 corresponde aos campos BL2. Alocador15 canais, origem
8800 e primeiros dois registros preservados produzem TX8a50/RX8a10,
count3/stride16; não são amostras físicas ou índices iniciais atribuídos.
Evento128/máscaraexatamente2 seleciona plugin2 FVP. Inicializador3f000
publica receptor3f16c, comando na terceira palavra leva ao caso6 3f38c.
Domínio0 grava solicitação120f4; políticas dinâmicas formam valor efetivo.
API28/38b04 aplica gates de habilitação/callback/máscara; bitcaller2 é
permitido no mask inicialb34 do plugin7 DVFS. Método nominal5bb6c/modo0
chega à função59be4, mantida como próxima fronteira.
FVP escreve resultado interno low16 no header, mas publicação38738
readquire slot e remove low16 antes da sinalização. Para header alto0,
65536 resultados baixos projetam palavra0=0 sob slot/config preservados;
match BL2 não prova sucesso físico. Fila cheia do alocador pode entrar
no WFI local; sem execução do poll ou do firmware.
Extrator GNU814 instruções/932 halfwords/112 alvos/10 literais/96 operandos;
25 testes novos e355 NEWTIME aprovados, JSON exato, recusas CLI, links e
baseline R10 recompilado registrados na validação. Sem ampliação QEMU.
[Análise](docs/newtime-command6-hzc2.md) e
[validação](docs/references/newtime-command6-validation-20261029.json).

## 2026-10-29 — auditoria do gate ECT e correção da reserva ASV

Base45f316f. Recebido somente JSON do GLM (21913 bytes, SHA e04fdaa6...),
sem extrator/suíte52; as44 palavras presentes conferem. Árvore principal
confirmada sob retornos normais. Assinatura compara PARA e três bytes
atuais da origem, não constante007 diante de fonte alterada. Ramo de pulo
não faz store global direta selecionada, mas monitor e aliases são opacos.
Cópia/finalize posteriores são ordem de programa, não execução garantida.
Finalize ressample-233, testa W32, escreve metadados em e7ffe000 antes de
SMC-230 e zera a palavra MMIO inteira depois de seu retorno W0zero.
Auditoria encontrou erro próprio anterior: parser aloca/alinha16 antes de
somar total+4; cursor equivalente0x7a0d8, não7a0c8. Todos os11 bytes INTSCI
após a matriz ficam na reserva maior sob preservação, ainda fora da matriz
e do campo total. ASVscript/JSON/documentação corrigidos, três regressões.
Extrator do gate GNU534/121/63,24 testes novos; ASV GNU1027/169/69,24 testes.
382 NEWTIME, JSONs exatos, recusas, links e baseline registrados na validação.
Sem execução Samsung ou ampliação QEMU.
[Auditoria](docs/newtime-ect-gate-hzc2.md) e
[validação](docs/references/newtime-ect-gate-validation-20261029.json).

## 2026-10-29 — arbitragem FVP comando6/domínio0 antes do DVFS

Base4d36dd1, PR #50. Caso6 3f38c passa por3f6a4 e grava pedido em
core120f4. Máximo unsigned de pedido/+8/+12 forma M; limite em+16,
habilitado por core120a0 não zero, forma E=min(M,cap). Espelho12208 e
indicador12210 são anteriores ao limite. M>anterior pode gravar indicador0
mesmo quando o cap reduz E abaixo do anterior; igualdade M=anterior
preserva indicador. Gateauxiliar12214 não altera o caminho selecionado:
R0continua0 e rejeita a condição R0==1. Helper3f0d0 é chamado mesmo se
E=anterior, relê E e fornece ponteiros domínio/valor/modo0 ao relay7.
Retorno não zero não desfaz stores locais selecionadas; retorno zero
com índice signed>=0 relê frame+16 para cache, sem presumir que destinatário
preserve o valor apontado. Initialindex5 produz candidato core12714.
Arquivo S+16zero separado da escrita ffffffff do inicializador condicional.
GNU830instruções/983halfwords/150alvos/64operandos;28testes novos com4096
combinações limite e512fixtures determinísticas em interpretador cru Thumb.
410NEWTIME, JSONexato, recusas CLI, links e baseline registrados na validação.
Corpo59be4 segue frente complementar GLM; unidades, fontes físicas,
aliases, retornos dos plugins e slot47/X0 abertos. Sem execução Samsung.
[Análise](docs/newtime-fvp-effective-hzc2.md) e
[validação](docs/references/newtime-fvp-effective-validation-20261029.json).

## 2026-10-29 — auditoria da entrega GLM do receptor DVFS

Base ed48cba, PR #50. Recebidos extrator,47 testes,JSON e helper Thumb.
47 testes reproduzidos em cópia temporária com caminhos/GNU adaptados;
JSON idêntico normalizando somente GNU2.42→2.44.2341 registros em bytes
conferem,2314 PCs únicos incluindo sobreposições/pools, sem concluir
cobertura executável por essa contagem. Corrigido o teste externo que
preserva low16 apesar de declarar removê-los: interno10 publica0.
Modo0 liga5bb6c→59be4→598dc. Callback ignora primeiro retorno, relê B e
devolve apenas resultado final. Init: primeiros29 sub_i=38e00+52*i e
corrente de dados vivos depois do handshake; mais8 registros derivados.
Limiar2f230 escolhe caminhos2/3/1, não recusa. Broadcast587a4 tem quatro
registros e limite superior exclusivo; final usa máscaraf1/dadof0, limpa
bit24. Notificação usa célula direta2eccc+16. Localreturn0 não agrega
aceitação dos RPCs; estado terminal literaldom0, fontes/aliases abertos.
28 testes próprios incluem216 casos crus do callback, falha intermediária,
recarga B, init29 não zero, gates de limiar e quatro stores do broadcast.
438 NEWTIME, JSON exato, recusas, hashes/links e baseline registrados na
validação. Próxima frente: DMC método+12/subcmd8/9; FVP já auditado.
Sem execução Samsung, ampliação QEMU ou resolução do slot47/X0.
[Análise](docs/newtime-dvfs-receiver-hzc2.md) e
[validação](docs/references/newtime-dvfs-receiver-validation-20261029.json).

## 2026-10-29 — consolidação da PR #50 antes da integração

Reconciliados README, roadmap, plano NEWTIME e documento do comando6:
0x59be4 deixou de aparecer como tarefa futura após a auditoria do receptor;
próxima frente é DMC método+12/subcomandos8/9. Base do roadmap corrigida
para main após PR49 (054f5c8). Preservadas as fronteiras de valores vivos,
interfaces e slot47/X0. Nenhuma mudança de código ou evidência binária.

Na conferência do head6a237c0, CI R10 completed/success e zero threads;
revisão automática ainda running no head antigo a6013d1, e Entire registra
aprovação ausente e revisão do head atual pendente. Integração não registrada
como concluída: permanece dependente dos critérios de AGENTS.md.

## 2026-10-29 — retorno completo FVP, cache e header

Base5ec3ea2, merge PR50 confirmado remoto. Helper preserva resultado emR4,
caller emR5 e epílogo3f202 o devolve inteiro; header usa apenas low16 antes
da projeção posterior. Fixture R=65536 distingue cache não atualizado e
retorno completo não zero de header construído/publicado zero. Nova
invocação explícita do mesmo pedido ainda seleciona helper sob estado
preservado; não se conclui retry automático. Nove regressões adicionais,
sem executar firmware Samsung. DMC8/9 permanece frente complementar GLM.
[Documento](docs/newtime-return-planes-hzc2.md).

## 2026-10-29 — consumidor do retorno FVP no dispatcher

Head anterior0bb0a7e teve revisão automática completed sem achados e CI
success; Entire ainda exige aprovação. Continuação3929a..3933c confirma
retorno salvo emframe+4 para logging, avanço do índice sem guard local do
erro, count relido após callback e saída normal comR0=0. Fórmula de avanço
é comparação de igualdade comcount, não módulo para índices inválidos.
Nove testes novos incluem528 índices válidos,256 pares aleatórios e limites.
Sem inferir retry automático, efeitos físicos ou preservação pelos hooks.
[Documento](docs/newtime-dispatch-completion-hzc2.md).
Validação desta continuação:456 testes NEWTIME, JSON reproduzido exatamente,
três recusas CLI sem JSON parcial, GNU151 instruções/167 halfwords/13 alvos/
19 operandos e505 links locais válidos.

## 2026-10-29 — setters de limite/habilitação FVP

Base2d80c18. Comando4/canal1 grava cap por domínio low16; comando5 com
palavra3=2 grava habilitação u32 global, sem normalização booleana nem
o mesmo guard de canal. Trajetos selecionados respondem sem chamada
direta ao helper/relay ou store ao efetivo/cache; efeitos opacos e eventos
externos continuam abertos. Fixtures de palavras cruas encadeiam setters
com nova invocação comando6, que relê a política. Dez testes adicionados.
[Documento](docs/newtime-policy-writers-hzc2.md).
Validação:466 testes NEWTIME, JSON exato, três recusas CLI sem JSON parcial,
25 operandos adicionais e511 links locais válidos. Escopo GNU
reutilizado FVP830 instruções/983 halfwords/150 alvos.

## 2026-10-29 — auditoria independente DMC método +12 / 8/9

- Base `f1524a3` (PR #51). Material GLM original: 65 testes passaram e
  JSON reproduzido byte a byte com GNU 2.44. Hashes originais registrados no
  JSON revisado; fontes originais preservadas fora da árvore versionada.
- Ligados wrappers 0x581fc/0x58214 → relay → método 0x5f758 → handlers
  0x5fadc/0x5fbbc, sob instalação/preservação das raízes. Retorno 8 de
  0x59572 ignorado antes do 9; arg2 do 9 salvo/copiado mas não consumido
  posteriormente no corpo selecionado. Polls 0xa5863a30 sem timeout local.
- Corrigidos precedência do erro -11, low8 do shift, despacho por índice
  após wrap, resultado de memória/h desconhecido. Retirada exclusão global
  de escritores: stores calculadas/aliases continuam abertos.
- Interpretador: memória ausente agora falha; fixtures explícitas; PUSH/LR,
  POP/SP, MOVW/flags, ADD/shift flags corrigidos; ASR não implementado
  recusado em vez de tratado como CMP. 13 novas regressões, 78 testes DMC.
- Validação final: 544 testes NEWTIME passaram. 1494 instruções GNU,
  147 alvos relativos, 100 literais distintos e 172 operandos selecionados.
  JSON revisado reproduzido exatamente; imagens curta/longa/alterada
  recusadas exit2 sem JSON. Links dos documentos alterados conferidos.
- README, índice, roadmap e ligação DVFS atualizados. Sem aparelho/QEMU,
  sem resolver slot47/X0 ou atribuir unidades/efeitos físicos. Próxima
  frente: descritores e stores calculadas do carregador DMC.
- PR #51 ainda pendente; manter auditoria DMC em branch/PR dependente.
  Nenhum merge sem revisão automática do head exato e gates aprovados.

## 2026-10-29 — DMC comando20, store por descritor e cache h/g2

- Base `60f291a` (PR #52). Método+0 sob gate core0x37d3c==0 usa
  low16(packet.word0); entrada20 aponta para0x5fd38. Handler extrai
  bytes7/6/5/4 e word8, chama0x60148 e método da tabela0x38038+104,
  inicialmente0x64c68. A rota de recebimento e os guards vivos seguem abertos.
- A store0x64c94 usa base capturada0x3a600+offset do descritor, stride
  recarregado e endereço u32(base+4*(stride*linha+coluna)). Modo1 cobre
  linhas0..12. Aliases ao próprio stride alteram iterações posteriores.
  Fixtures alcançam0x3a660/64/68 sob offsets explícitos; nenhum valor vivo
  desses descritores foi atribuído ao firmware/aparelho.
- Cache h/g2 core0x38404 é compartilhado. Carregador0x648be instala
  0x3a600+M32[0x3a884]; helpers só usam fallback M32[0x3a664] quando cache
  zero. Origem do cabeçalho/diretório e ordem física continuam abertas.
- Novo extrator/JSON:440 instruções GNU,458 halfwords,22 alvos relativos,
  37 literais e48 operandos selecionados. 16 testes novos usam palavras
  reais, incluindo handler/wrapper/helper,80 casos aleatórios,alias de
  stride,cache,gate ocupado e orçamento host. Avaliador parcial ganhou
  MULS u32/NZ com preservação de CV. Suíte NEWTIME:560 testes passaram.
- JSON reproduzido exatamente, três recusas por tamanho/hash com exit2 sem
  JSON. Links alterados e diff conferidos. Documentação/índices/roadmap
  atualizados. Sem execução Samsung, ampliação QEMU ou resolução slot47.
- Gates remotos dos PRs51/52: baseline e findings aprovados; aprovação de
  revisor Entire ausente. Integração permanece condicionada às regras AGENTS.

## 2026-10-29 — produtor BL2 nominal das máscaras e base DMC

- Base `aab7d05`. Encontradas STR W0x2d82c/0x2d840/0x2d850 para
  AP0x02073664/60/68. Fontes: payload14 AP menos0x02039000 e palavras
  +60/+88 do payload12. Ponteiros passam pelas células S+744/S+616,
  publicadas em0x2d764/0x2d734. O call0x2d810 e sua preservação global
  continuam condições; as fatias selecionadas não o executam.
- Diretório BL2 R+0x1a0 concorda com core0x3a7a0 sob R/alias. Fonte do
  descritor12 são tabelas0x81/82/83 (1x23); descritor14 é0xa1 (2x44).
  Nas8512 construções completas:4096 pares1ff0/1fff,4352 pares1fc0/0,
  64 pares0/0. 2752 construções parciais excluídas, sem probabilidades.
- Fallback header0x3a664 e cache instalado pelo loader concordam como
  u32(0x3a600+offset14) se o mesmo descritor estiver preservado. Fonte h/g2
  ligada às segundas palavras das linhas18..30/31..43 da tabela0xa1.
  As28 variantes de offset formam34 perfis combinados com as máscaras.
- Novo extrator/JSON e13 testes:34 palavras A64/20 operandos,55 instruções
  Thumb/6 alvos/8 literais. Fatias cruas cobrem SXTW/W32,recarga de estado,
  34 perfis,80 offsets aleatórios,máscaras/cache/tabelas e memória ausente.
  573 testes NEWTIME passaram. JSON exato e três recusas exit2 sem saída.
- Índices,documentação,roadmap e worklog atualizados. Produtor nominal
  identificado, sem exclusividade,alias físico observado,aparelho ou novo
  QEMU. Ordem/alcançabilidade efetiva e slot47/X0 seguem abertos.
- PRs51/52: checks e findings sem bloqueadores; gate Entire ainda requer
  aprovação de revisor. Nenhuma integração que ignore esse gate.

## 2026-10-29 — ordem selecionada do ACK e publicação DMC

- Base `faed93b`. O ACK AP0x17a50 zera0x15900108 antes do retorno de
  0x17eb0. O chamador ainda espera0x1234abcd em0x1590010c, passa por
  outros gates/calls e só então chama0x1dc90 em0x18000. As stores de
  máscaras da cadeia selecionada são posteriores a essa entrada.
- ACPM publica0x38e00 em0xa5900108, espera zero, publica as duas bases e
  depois init7 escreve o magic0x1234abcd em0xa590010c antes de retornar.
  Loop preservado chama init9 após retorno de7. ACK inicial não certifica
  a publicação tardia do header0x3a600; área DVFS0x38e00 é distinta.
- Modelo parcial não ordena init9 e máscaras tardias. Duas ordens
  abstratas conferem as arestas e invertem o par; não são execuções nem
  prova de corrida. Correlação fresca dos sinais/alias e retornos são
  condições; clear inicial0x179a8 não foi confundido com ACK0x17a50.
- AP0x18018 zera0x15900104 após0x1dc90; consumidor ACPM dessa store não
  demonstrado. Próximo: seguir esse leitor e outras liberações de consumo.
- Novo extrator/JSON:76 palavras A64/9 alvos e115 instruções Thumb/19
  alvos,14 literais,30 operandos. 13 regressões cruas: polls,magic,ACK,
  raízes,loop de inicializadores/hooks e modelo parcial. 586 testes
  NEWTIME passaram. JSON exato; três recusas exit2 sem saída; links e diff
  conferidos. Índices/README/roadmap/documentação atualizados.
- Sem novo QEMU,aparelho,barreira física provada ou resolução slot47/X0.
  Reviews/checks dos heads anteriores51/52 sem achados bloqueantes;
  gate Entire ainda exige aprovação de revisor,sem bypass para merge.

## 2026-10-29 — canal direto3 e gate local DVFS +0

- Base `a3610ff`. Dataset canal3 em core0x7498 é tipo2, com ponteiros
  0xa5900100/0xa5900108; alocador0x398e8 pula a entrada preenchida.
  Evento128/máscara exatamente8 seleciona canal3/plugin7 no fallback do
  decoder. Dispatcher direto0x3933c passa &ponteiro_pedido para método+0,
  que a interface DVFS liga nominalmente a0x56e98.
- Callback lê0xa590010c uma vez e compara0xabcd1234. Magic de init7
  é0x1234abcd e não satisfaz essa igualdade. Diferente: pula0x5a938;
  igual: chama o helper. Se retornar, R0 é zerado em ambos os caminhos,
  sem teste do resultado do helper. Cauda isolada0x5a994 zera0x10c.
- Clear AP0x18018 em0x15900104 corresponde à palavra1 do buffer direto
  sob alias. Prefixo selecionado e corpo local do callback não a leem;
  teste deixa esses bytes sem mapeamento. Não há censo global de leitores
  nem análise transitiva completa de0x5a938 ou barreira DMC demonstrada.
  Os candidatos diretos com+0x104 usam bases0xa591/0xa596, distintas.
- Extrator/JSON:392 instruções Thumb/52 alvos,3 literais,7 palavras A64,
  25 operandos. 17 testes novos com bytes reais,memória explícita e hooks
  que alteram voláteis;603 testes NEWTIME passaram. JSON exato e três
  recusas CLI (curto,longo,alterado),exit2 sem JSON/stdout. Sem novo QEMU
  ou firmware Samsung executado. Índices/README/roadmap atualizados.
- Próxima frente: produtor do magic0xabcd1234 e efeitos transitivos do
  helper0x5a938. Ordem init9/máscaras e slot47/X0 seguem abertos.
  Heads anteriores51/52:CI/review sem achados bloqueantes,mas gate Entire
  exige aprovação de revisor;nenhum bypass de merge.

## 2026-10-30 — integração PR51/52 e helper DVFS do canal direto

- PR51: revisão automática refeita no head exato f1524a3, completed sem
  achados/threads, baseline remoto aprovado; merge b76d0fe. PR52 retargetada
  para main, revisão refeita no head f7caa3e, completed sem achados/threads
  e CI aprovado; merge 3ab54d1. Nenhuma aprovação foi substituída por revisão
  própria nem se usou bypass de merge.
- Continuação: helper0x5a938 visita1–7/11–18, testa halfword header+22,
  chama wrapper direto ou dependências, relê entry+32 e chama folha BX LR.
  Após os callees retornarem, limpa0xa590010c e retorna0 sem agregar erros.
  Interrupção por memória/callee sem retorno não alcança esse clear.
- Dependências capturam count u8 uma vez, recarregam ponteiro/ID, preservam
  duplicatas e passam valor u32 inteiro de header-alvo+24. Sem os skips
  externos; ID0 alcança callback inicial0x599ec sob preservação. Integração
  com palavras reais percorre método0→helper→dependência→wrapper→callback0.
  Os corpos0x59e34/0x5a004/0x5a2b8 continuam fronteiras, não prova de DMC8/9.
- Busca exata dos quatro bytes do magic0xabcd1234 no sboot inteiro só
  encontrou o literal comparador0x56eb0. Produtor não resolvido; valores
  calculados/externos não excluídos. Ordem init9/máscaras, alias físico,
  barreira de0x104 e slot47/X0 permanecem abertos.
- Novo extrator/JSON: GNU383 instruções/420 halfwords/68 alvos/17 literais/
  36 operandos. 20 testes novos,80 listas aleatórias,voláteis alterados,
  releituras,IDs extremos e clear condicional. Avaliador ganhou LDRH imediato
  com carga de16 bits,zero-extension e endereço u32; ausência de memória
  continua falhando. 623 testes NEWTIME aprovados; JSON exato e três recusas
  CLI exit2 sem stdout/JSON. Baseline novo aprovado nas nove etapas,
  host43/60/17,diagnóstico12,loader1+5 e leitor17. Sem ampliar QEMU Samsung.
- README/índices/roadmap reconciliados. Próximo: produtor do outro magic e
  os três callees do callback0, mantendo as fronteiras explícitas.

## 2026-10-30 — callback0, índice low8 e DMC17

- Base3d3eeaa, PR53 ainda aberta: revisão automática do head completed sem
  achados e CI success; Entire Gates falha somente por aprovação de revisor
  ausente. Continuação na mesma PR, sem ignorar esse bloqueador de merge.
- Delimitadas folhas0x59e34/0x5a004: três/cinco stores constantes e três
  RMW em cada corpo. Sem calls/polls locais; primeira preserva R0, segunda
  deixa a palavra antiga de0xa0020600 em R0. Efeitos físicos não atribuídos.
- Modo2 de0x5a2b8 usa lookup0x5acec e UXTB: count0 retorna-1, vira255 e
  calcula linha sem guard desse erro antes de ler linha+2/+5. Memória ausente
  falha; fixture de linha255 explícita confirma stores sem afirmar OOB vivo.
  Corrigida descrição antiga: lookup não vazio sem limiar satisfeito usa
  último índice; não retorna-1 por ausência de coincidência.
- Chamada0x5a43c→wrapper0x5822c publica plugin9/subcmd17 e dois u32. Sob
  gates/bindings, método12→handler0x5faac→wrapper0x60198. Este chama método96
  nominal0x647ac e depois relê método192 nominal0x65124, sem testar retorno
  anterior. Integração crua inclui dispatcher/handler/wrapper/segundo método;
  carregador é hook explícito, com voláteis alterados. Handler retorna0.
- Método0x65124 lê fonte e escreve destino por raízes distintas; atualiza
  low4 e copia palavra de ponteiro+128 para outro destino+0x504. Teste de
  alias mostra primeira store mudando o ponteiro relido posteriormente.
  Registradores físicos/unidades/retorno de sucesso não foram atribuídos.
- Novo extrator: GNU466 instruções/493 halfwords/41 alvos/47 literais/
  45 operandos. 20 testes novos, três conjuntos de80 casos. Avaliador ganhou
  UXTB/BICS/LDMIA base fora da lista, com flags/wrap/memória ausente conferidos.
  643 testes NEWTIME passaram. Dois JSONs reproduzidos exatamente; novo
  extrator recusa três imagens inválidas exit2 sem stdout/JSON. Baseline
  novo aprovado nas nove etapas:host43/60/17,diag12,loader1+5,leitor17.
- Documentação/índices/roadmap reconciliados. Restam restante de0x5a2b8,
  carregador0x647ac,produtor0xabcd1234,ordem init9/máscaras e slot47/X0.
  Sem execução Samsung ou ampliação QEMU do firmware.

## 2026-10-30 — carregador DMC17, seleção de linhas e cauda

- Base6573250, PR53 permanece sem merge: revisão do head anterior completed
  sem achados,CI success e Entire exige aprovação de revisor. Continuação
  técnica na mesma PR; aprovação não substituída por revisão própria.
- Teste de tamanho usa comparação signed de u32(3a600+M32[3a610]) com3c9ff.
  Caso maior chama0x60c6c(R0=4), uma folha BX LR, e continua. Fixtures de
  limite/wrap não interrompem as publicações. Nenhuma segurança global
  de memória ou ocorrência física foi atribuída a esse resultado local.
- Máscara0xa58609bc: indicador superior exclui bit31 e usa ASR low8(k).
  Grupo alternativo exige s32(k)>5 e bit k da metade baixa; ajusta j=k-6.
  Nos256 índices u8, alternativa só6..15; k255 usa grupo comum. Os campos
  state+1e8/+1ec selecionam linhas pelo primeiro argumento e por j,
  respectivamente. Cache e demais ponteiros são publicados antes da cauda.
- Corpo completo0x64a64 conferido: controles0xa58609a8/ac são relidos;
  descritor apontado por state+1ec pode ser editado. Serviços indiretos
  +16/+40 da tabela37fb4 continuam hooks,sem efeitos físicos fabricados.
  Retornos dos leitores viram dados; não há agregação local dos resultados.
  Loader retorna0 após a cauda retornar; interrupção mantém stores prévias.
- Integração crua wrapper→loader→cauda→segundo método usa raízes explícitas.
  Teste de alias altera stride3 antes da publicação posterior. Novo
  extrator:GNU479 instruções/499 halfwords/20 alvos/32 literais/33 operandos.
  20 testes novos;663 NEWTIME aprovados. ASR register/UXTH/STRH imediato
  implementados no avaliador,com flags,low8,zero-extension e wrap conferidos.
- JSON reproduzido exatamente;três imagens inválidas recusadas exit2 sem
  stdout/JSON. Baseline novo aprovado nas nove etapas,host43/60/17,
  diagnóstico12,loader1+5,leitor17. Sem execução Samsung ou ampliar QEMU.
- README/índices/roadmap reconciliados. Próximo: serviços0x641a4/0x641d0,
  restante do modo2 em0x5a2b8 e produtor do magic0xabcd1234. Ordem física
  init9/máscaras e slot47/X0 seguem abertos.

## 2026-10-30 — serviços da tabela e consumidor de publicação

- Base296bc4a, PR53 permanece sem merge: revisão automática e CI do head
  anterior aprovados; Entire continua exigindo aprovação de revisor.
- Serviços0x641a4/0x641d0 delimitados: registros de4 bytes,valor+0/ID+1.
  Getter captura count/ponteiro e retorna primeira coincidência ou-1;
  setter captura ponteiro,relê count,altera todas as duplicatas com low8
  e retorna o ID intacto,inclusive sem matches. Sem calls/polls locais.
  Aliases alterando count ou célula do ponteiro têm fixtures próprias.
- Cauda integrada aos serviços reais: prepara a tabela sem invocar o
  publicador. Chamada separada explícita0x63fb0 publica valores preparados.
  Essa ordem é fixture,não evento físico nem prova de aplicação automática.
- Consumidor relê count/ponteiro;ID16 é pulado,ID18 usa resultado inicial
  capturado eID21 exige low3==7 de leitor indireto0x61c70. ID30 permanece
  fronteira. R0 final depende do caminho,sem agregação de status. Chamador
  nominal0x640e8 tem publicação inicial de ID16 e BL direto0x64120.
- Método+100 aponta nominalmente0x615ec: canal4 lê entrada0 e escreve
  entrada4 distinta,configura campos e faz stores+0/+0x38/+8/+4.
  Retorna0 sem poll/leitura de confirmação local. Outros canais>4 retornam-1.
  Nenhuma função elétrica ou aceitação física foi atribuída ao protocolo.
- Novo extrator:GNU258 instruções/267 halfwords/33 alvos/12 literais/
  32 operandos.20 testes novos,80 tabelas aleatórias e integrações cruas;
  ADCS ganhou carry/overflow/carry de entrada conferidos.683 NEWTIME
  passaram. JSON exato e três recusas exit2 sem stdout/JSON. R10 não foi
  alterado; seu baseline obrigatório será conferido no CI do novo head.
- README/índices/roadmap atualizados. Restam aplicação real da tabela em
  relação à cauda,ID30/leitor0x61c70,restante0x5a2b8,produtor0xabcd1234,
  ordem física init9/máscaras e slot47/X0. Sem execução Samsung/novo QEMU.

## 2026-10-30 — correção da revisão: acumulador ID18

- Revisão automática de74a859a encontrou P2 na descrição do consumidor:
  o OR0x10 é salvo emframe+8 e persiste depois que a flag passa de1 para0.
  A fórmula anterior tratava o payload como recomputado do lookup inicial.
- Extrator/JSON/documentação corrigidos: acumulador A inicia com lookup18,
  recebe A|=0x10 quando flag==1 e publica low8(A),sem reset local no flag0.
  Duas testemunhas GNU adicionais conferem carga/store emframe+8.
- Nova regressão crua:flags1→0 geram0x31/0x31 e0→1→0 geram0x21/0x31/0x31
  para lookup0x21. Store noframe também conferida.684 testes NEWTIME passaram;
  JSON corrigido reproduzido exatamente. Sem mudança de firmware/R10.

## 2026-10-30 — leitor de símbolos independente de locale no Mint

- Main sincronizada com e5c4a0f, merge da PR #53. O usuário preparou Mint
  22.3/x86_64 e ADB autorizado; propriedades mantêm HZC2, shell/SELinux e
  bootloader travado. A nova conexão não demonstra mais privilégios.
- A saída do usuário mostra BOOT/FDT/TIMER PASS e fatal intencional no
  R10 sintético com QEMU 8.2.2, serial explícita e limite de 20 s. O script
  anterior de 8 s saiu sem esses marcadores; a causa ainda não foi isolada.
- A sonda falhou antes do QEMU: symbols() reconhecia cabeçalho pelo texto
  inglês Value e tentou converter Tamanho em hexadecimal. Regressão
  sintética reproduziu exatamente o ValueError antes da correção.
- O subprocesso readelf agora recebe LC_ALL=C sem modificar o ambiente
  principal; o parser identifica linhas por índice numérico, não cabeçalho.
  Cinco testes cobrem inglês/tradução, ambiente, valor inválido e ELF real.
  O CI os executa antes do baseline. Nenhuma alteração na Image/firmware.
- Cinco regressões passaram, assim como os 12 casos da sonda com captura
  local. Baseline completo passou com locale pt_BR.UTF-8: host 43/60/17,
  diagnóstico 12, handoff R10 1+5 e leitor de registro 17; nove etapas PASS.
  Logs locais em build/baseline-readelf-ptbr/summary.json. A validação da
  sonda no Mint do usuário continua pendente após o workaround LC_ALL=C.
- README, índices, diagnóstico e roadmap atualizados. Carregamento Samsung,
  memória/coerência e aquisição física do registro continuam pendentes.

## 2026-10-30 — canal Download/PIT observado no aparelho

- Base main 770e59d, PR #54 integrada. O usuário atualizou a cópia no Mint e
  forneceu os 12 PASS da sonda: seis entradas EL1/EL2 e seis recusas M/C.
  A correção de locale foi confirmada nesse ambiente; execução Samsung não.
- Opção OEM relatada ativa, ADB locked/1/green e tela Download OEM LOCK ON(U).
  KG COMPLETED, binário Samsung Official, Secure Download, DDR12G e Warranty
  Void1(0x0e03) são campos transcritos; FRP não foi informado e o código Knox
  não foi decodificado. A enumeração física foi 04e8:685d.
- Heimdall negociou a sessão, leu PIT com 48 entradas, encerrou sessão e liberou interface.
  Texto recebido: 15.301 bytes, SHA-256
  d418207fe970c4a6d19c7cf17f7980e3256e3dc4315e40da68fb2c144054b973.
  Versão/código de saída não aparecem; PIT binária não recebida. O comando
  solicitado foi print-pit --no-reboot, sem instruções de flash/desbloqueio.
- Novo relatório Download/PIT e JSON sanitizado conservam 576 campos de 48
  entradas, índices consecutivos e nomes/IDs únicos. BOOT ID13, VENDOR_BOOT
  ID14, RECOVERY ID15, DTBO ID11, VBMETA ID23 e VBMETA_SYSTEM ID24. Contagens
  cruas preservadas; unidade em bytes não medida. Zero em UL_KEYS/USERDATA
  não comprova tamanho nulo. File Offset(Obsolete) não foi decodificado.
- A comparação com arquivos stock 64/64/8 MiB é condicionada a unidade de 4096 bytes;
  não é limite de gravação certificado. Entry47 SSP não é slot47 NEWTIME.
- Conferência do JSON com o texto: 576 campos e cinco marcadores coincidem;
  15 linhas da tabela documental e 433 links locais conferidos. Sem mudança
  de código executável; o baseline obrigatório será conferido pelo CI.
- Matriz Samsung, coleta, roadmap e índices atualizados: consulta PIT física
  demonstrada, mas upload/aceitação de imagem, aquisição RAM e recuperação
  do registro continuam abertos. Consulta concluída; não pedir repetição das
  mesmas leituras. Próximo: contrato de carga/validação e recuperação antes
  de propor desbloqueio ou gravação. Nenhuma mudança de código executável.

## 2026-10-30 — limite do shell e pedido de wipe no handler de estado

- Base main baaa64a após a PR #55. Duas mensagens inline do usuário deram
  40 links por nome: 35 partições correspondentes à PIT e cinco dispositivos.
  BOOT/VENDOR_BOOT/RECOVERY apontam a sda13/14/15; CPEFS ID35 aponta a sdd1,
  portanto não generalizar Identifier como número de partição Linux.
- O laço inicial não deu valores. A consulta explícita mostrou symlinks
  sysfs, mas negou logical_block_size de sda e start/size de sda13/14/15.
  Sete Permission denied, sem números. Não isolada causa DAC/SELinux.
  Coleta encerrada nessas condições; não pedir aliases ou contornar via
  permissões/root ADB. JSON novo distingue relato inline de arquivo com hash.
- Análise estática HZC2: caller12f42c chama handler151c00. Getter e XOR1
  antecedem poll: retorno1 confirma,16 cancela; teclas físicas não mapeadas.
  O literal23fff8 é uma única string de64 bytes com NUL e quatro linhas:
  recovery, --wipe_data, --reason=bootloader_unlock, --locale=en_US.
- Copy1b2570 é byte a byte até NUL. Handler passa buffer frame+0x40,
  com pedido em+64 eW3=0x440, ao wrapper11b350; lookup anterior usa MISC.
  Wrapper obtém descritor por11b060 e faz BR método+176; ramo de erro é
  identificado por blk_bwrite. Binding/conclusão físicos não demonstrados.
- Retorno dessa chamada não é testado antes de outros helpers e do setter
  10b930(old XOR1). Não foi demonstrada inicialização dos demais bytes do
  buffer nem aceitação da escrita ou execução do recovery. Nenhum wipe ou
  mudança de estado foi executado no telefone ou emulado nesta entrega.
- JSON GNU: 238 palavras/62 alvos relativos/18 palavras selecionadas
  conferidos contra sboot com hash obrigatório. Relatório, coleta, matriz,
  README/índices/roadmap atualizados. Sem mudança de código executável;
  permanecem carga própria, provedor de estado e recuperação física.
- Conferência posterior dos JSONs: palavras/alvos/literais coincidem com
  o firmware; 40 links/35 nomes PIT e sete negações consistentes, além de
  447 links documentais válidos. Baseline obrigatório será conferido no CI.


## 2026-10-30 — marcador pré-cópia e pedido nominal de SHA

- Contexto confirmado pelo usuário: o S21 é aparelho de uso pessoal.
  Continuação inteiramente offline, sem desbloqueio, root, flash ou apagamento.
- Delimitado 0x151a10, chamado por v2/v3 antes das cópias: a metade alta do
  argumento empacotado escolhe o offset do marcador sobre staging 0x94000000.
  Compara 16 bytes SEANDROIDENFORCE; falha textual ainda chega ao gate de política.
- Getter por byte relativo 0xcd563c separa pedido SHA e pedido nominal de apagar
  chave pública; não foi identificado como estado OEM/FRP/KG/Knox. A SMC não
  foi executada e seus efeitos reais continuam desconhecidos.
- O pedido SHA usa fonte nominal 0x31d740, comprimento de 0x31d738 e saída
  0xcd6250. Conferidos limite unsigned 60 MiB, quatro campos de pedido,
  cache clean/invalidate e wrapper SMC. Não atribuído algoritmo ao modo1,
  digest de 64 bytes ou equivalência entre a fonte e a Image.
- Ambos os chamadores selecionados não testam o retorno antes de sobrescrever
  W0; zero local e marcador não certificam autenticação ou possibilidade de boot.
- Novo inspect_lk_precopy_measurement.py e relatório hash-bound: GNU261 palavras,
  47 alvos relativos, 41 operandos e nove literais; 11 grafos locais.
- Doze testes do verificador passaram e foram incluídos no CI. Regressões de
  grafos 14/15 passaram; baseline local completo de nove etapas passou.
  SHA-256 do resumo: 9dbe8cef80566f6bb147d912b5de24f22d9483c33cf069d18efba6ed663ab669.
- Atualizados README, índices, roadmap, cópia/layout v3 e matriz Samsung.
  Relatório/validação em docs/references; firmware privado continua fora do Git.
- Próximo: produtores de 0x31d738/0x31d740 e validadores de imagem de outra etapa.
  Carga física, propriedade/coerência e recuperação dos 128 bytes seguem pendentes.


## 2026-10-30 — origem inicial SHA identificada como chave AVB embutida

- Continuação da PR #57, base main cd7f304. Telefone de uso pessoal permanece
  fora dos ensaios: nenhuma execução de firmware, desbloqueio, root ou flash.
- ADRP/ADD e ADRP/LDR W ligam o pedido a bytes de arquivo: comprimento u32
  little-endian 0x408 em 0x31d738 e objeto [0x31d740,0x31db48).
- Identificado layout AVB RSA-4096: header big-endian, módulo ímpar de 512 bytes
  e rr de 512 bytes. n0inv=0x41f3e7a3 satisfaz n*n0inv mod2^32=0xffffffff;
  rr=2^8192 modn também passou. Expoente65537 é implícito no formato.
- Objeto de 1032 bytes, SHA-256 no host
  d185cb2fb075fdc3b128836be117bd44851aabacce2ebffd285cf4e2b3aa54e6.
  Não é digest recuperado do monitor, assinatura verificada ou confiança da chave.
- Referência AOSP/mirror AndroidBootloader fixada em b27a9aa, avb_crypto.h
  SHA-256 5aa8c148e0951a241080446456ff8ed32364918273f8b771683dcad51519c07a.
  Layout corroborado; não se atribui esse fonte ao fork Samsung.
- Novo inspect_lk_embedded_key.py: identidade do sboot antes de GNU, nove
  palavras/um alvo/nove operandos, decoders limitados e parser matemático.
  17 testes novos sem firmware passaram; 12 regressões da PR #57 passaram.
- Relatório reproduzido byte a byte e baseline de nove etapas aprovado.
  SHA-256 do resumo: c55389b75d25d2d5cda7b1a899c287d3c3e909fc09ae4beac236239fe4b99336.
  Conferidos 1274 links locais de arquivos. Testes novos incluídos no CI.
- Atualizados índices, roadmap, matriz Samsung e continuação da análise pré-cópia.
  Resolvida a origem inicial; ainda faltam preservação ao vivo, ligação ao
  consumidor de autenticação e carga/aquisição física do diagnóstico.


## 2026-10-30 — callback AVB de confiança e fornecedor imediato da chave

- Base main6ea0c37 após PR #58; aparelho de uso pessoal continua fora dos ensaios.
- Ligados nominalmente inicializador0x180de8, exportador0x180e70 e tabela
  relativa0xd05900: slot+48→callback0x180d50, chamado por0x122880; slot+72→
  read_unlocked0x17ffd0, chamado pelo wrapper em0x17f694.
- Callback pede chave ao monitor via0x180c50 com nome vbmeta e compara os
  bytes com a chave candidata. Pedido SMC0xc200101d/sub16; conteúdo ativo,
  provedor seguro e igualdade com a chave embutida0x31d740 permanecem abertos.
- Separados retorno I/O e byte de confiança. A comparação pode sobrescrever
  o byte depois de erro, mas o consumidor testa o retorno primeiro: não foi
  identificado bypass de confiança por esse byte isolado. O ramo de rejeição
  seleciona erro5, com continuação local condicionada a outro flag.
- Callback read_unlocked inicia estado local1, consulta gates/cache e retorna
  bool(estado!=1); retorno do getter não é testado. Sem nova medição OEM/KG/FRP.
- Wrapper passa o byte como flags e classifica resultados em strings
  green/yellow/orange/red. Os rótulos não foram promovidos a boot permitido.
- Novo inspect_lk_avb_trust.py: 342 palavras GNU, 58 destinos relativos,
  44 operandos, 11 literais e17grafos locais. Relatório reproduzido byte a byte.
- 13 testes novos passaram; regressões17/12 passaram; testes incluídos no CI.
  Baseline completo de nove etapas passou; resumo SHA-256
  8bb7c11d9500ae270e23d7c5ce8d61271c4a9759a15cb87cf132a93a980fbd44.
- Conferidos 1281 links locais; atualizados índices, roadmap e matriz Samsung.
  Próximo: verificador0x1262b0 e ações/retorno completos do wrapper0x17f5d0.
  Nenhum firmware, SMC, flash, desbloqueio, root ou apagamento foi executado.


## 2026-10-30 — verificador vbmeta, tabelas SHA/RSA e tradução para o slot

- Continuação da PR #59, base main fbbcd3f. Sem operações no telefone.
- Delimitado 0x1262b0: saídas da chave zeradas, verificações locais de
  cabeçalho/intervalos, resultado1 para não assinado,4 para hash e5 para
  assinatura. Sucesso0 publica chave candidata, ainda sujeito a confiança.
- Tabela0x305be0 e dispatch0x230740 conferidos: seis combinações SHA256/512
  com RSA2048/4096/8192, comprimentos e todos os prefixos PKCS#1 v1.5.
  Hash nominal cobre cabeçalho original256 + auxiliar, não autenticação.
- Helper RSA0x126b30: limites de chave/assinatura, sequência Montgomery
  correspondente a65537 e comparações separadas de padding/digest. Não
  certifica aritmética ou recusa de todas as falhas de alocação.
- Dispatch0x230708 traduz vbmeta1/4/5 em erro de verificação do slot3,
  com continuação condicionada ao frame+248; vbmeta2→slot6, vbmeta3→slot7.
  Sucesso vbmeta0 ainda exige chave não nula antes dos próximos controles.
- Novo inspect_lk_avb_signature.py: 1.147 palavras GNU,232 destinos relativos,
  74 operandos selecionados,9 grafos locais,2 dispatches signed byte×4,
  seis nomes de resultados e seis registros/prefixos de algoritmo.
- 18 testes novos passaram, incluídos no CI; regressões13/17/12 passaram.
  Relatório reproduzido byte a byte. Baseline completo de nove etapas passou;
  resumo SHA-2563cb0206e7b7e71c7cf44629252b90429610d6996a7e558319f742d50ea83207c.
- Referência de formato/algoritmos fixada em b27a9aa; hashes de quatro fontes
  primárias no relatório, sem atribuí-los como fonte correspondente Samsung.
- Conferidos 1.296 links locais de arquivos, sem destinos ausentes.
- Atualizados índices, roadmap e matriz Samsung. Próximo: wrapper0x17f5d0
  após0x17f724, origem da continuação tolerada e fornecedor seguro da chave.
  Nenhuma execução/emulação de firmware Samsung, SMC, desbloqueio ou flash.


## 2026-10-30 — wrapper AVB completo localmente e descarte no chamador

- Base main3eda261 após PR #60; telefone preservado, sem firmware executado.
- Delimitado corpo0x17f5d0..0x17fcb8: retorno normal W0=W24 (resultado do
  slot), retorno alternativo0xfdaa4002 e laço red0x17fb40 antes do epílogo.
- Dispatch por primeiro byte usa19signed bytes em0x258328; códigos nominais
  green0/yellow1/orange2/red3. Callees e estado preservado são premissas.
- Helper0x17f378 prepara informações e pede serviços0xc200101d com sub3,
  10,17,4,9,18,11. Fragmentos SMC e diagnósticos conferidos; efeitos seguros
  e conteúdo ativo não observados. Pedido3 não resolve fornecedor de leitura16.
- Erros do helper são impressos pelo wrapper, que converge para publicação
  de metadados e teste red. Resultado do pedido de bloqueio de comandos é
  sobrescrito pelo status salvo no helper. Não há prova de recusa universal.
- Busca B/BL alinhada[0xec000,0x20c630) encontra BL0xfbc68 como referência
  direta do wrapper; retorno é sobrescrito por ADRP X0 em0xfbc6c. Chamadas
  indiretas e dependências persistentes ficam fora dessa enumeração.
- Retorno ignorado não estabelece bypass: red nominal ainda não retorna,
  há processamento de partições, verificação adicional0x17deb0 e serviços
  seguros. Contratos físicos de carga/memória/captura continuam abertos.
- inspect_lk_avb_boot.py confere847palavras GNU,220destinos,86operandos,
  20literais,13grafos e sete pedidos. Relatório reproduzido byte a byte.
- 17testes novos passaram e foram incluídos no CI;48testes AVB combinados
  e14testes de grafos de retorno passaram. Baseline completo9etapas passou;
  resumo SHA-25618f9bb166956e54b21c84209a38529600c7c606ebc63db03c7eb562031dd00d1.
- Conferidos1.308links locais de arquivos, sem destinos ausentes.
- Atualizados índices, roadmap, matriz Samsung e análises AVB anteriores.
  Próximo:0x17deb0,0x17e920/0x17e828, origem do flag tolerado e chave segura.


## 2026-10-30 — Build-id de vbmeta/super e helpers de partições

- Base main e8cecfb após PR #61. Continuação offline; telefone sem operações.
- Identificado 0x17deb0 como conferência de Build-id: cache vbmeta relativo
  0xd05890 ligado ao escritor selecionado em 0x17ea54, referência super no
  cache 0xcd62a0 +16 e palavra de política u32 em 0xaaa70c.
- Teste inicial compara16 bytes a zeros e também pode falhar por alocação;
  qualquer não zero vira erro. SignerVer01/02/03 é classificado por prefixo11
  sem distinção de caixa ASCII; a comparação posterior de Build-id é
  sensível a caixa e usa strlen(vbmeta), sem igualdade integral garantida.
- Checker retorna0/−1 nos caminhos locais. Política não zero permite0
  também para divergência/Signer de super não reconhecido. Valor ativo e
  procedência da política permanecem abertos, sem bypass declarado.
- Getter de super retorna endereço do cache mesmo em falha de alocação ou
  seleção; status da leitura é ignorado. O leitor copia dados sem testar o
  retorno do backend e pode retornar1 sem prova de I/O concluído.
- Produtor selecionado copia strlen(SignInfo+16) ao cache sem incluir NUL;
  capacidade, terminação, histórico e preservação dos bytes seguem abertos.
- Incluídos corpos locais de extração, relatório e processador de partições:
  laços recovery0x17ee2c/0x17f2dc, retorno único0x17eb08 e guard UDF após assert.
  Verificadores0x1526f8/0x150aa8/0x1516b8 e políticas continuam fronteiras.
- inspect_lk_build_id.py:1.497 palavras GNU,375 destinos relativos,
  85 operandos,18 literais,16 grafos e binding produtor/consumidor conferidos.
  Relatório reproduzido byte a byte;14 testes novos incluídos no CI passaram.
- Regressões AVB48 e grafos14 passaram; baseline completo de nove etapas passou.
  Resumo SHA-256 a8bb8a86934dbbb77ba66cb166dd02033bd88e25006ae983ae3d53aedb8ca0d6.
- Conferidos 1319 links locais de arquivos, sem destinos ausentes.
- Atualizados índices, roadmap, matriz Samsung e continuação do wrapper.
  Nenhuma execução/emulação de firmware Samsung, SMC, desbloqueio ou flash.


## 2026-10-30 — pedidos Samsung, rollback e política custom delimitados

- Base main bf39300 após PR #62; nenhum firmware Samsung/SMC/aparelho executado.
- 0x1526f8 seleciona26 nomes exatos de tabela0x23e298. Miss retorna0 sem esse
  pedido; último literal é VDDCAL_FWINIT_BOOT, preservado como uma string.
- Nome correspondente passa por pré-checagem de binaryname, signed tamanho>512
  e caller0x1525f8. Ponteiro SignInfo é formado antes do guard de tamanho;
  não foi demonstrada validação completa de intervalos.
- 0x17dbc0 prepara descritor alinhado128 com três u64 em+40/+48/+56 e chama
  SMC X0=0xffffffffffffff10,modo14/16,X2=descritor,X3=0. Inicialização dos
  demais bytes e implementação/retorno vivo do monitor continuam abertos.
- Caller traduz low32 0 effffffff em0; este último imprime non-secure skip.
  Outros não zero viram−1. Mensagem não foi usada para medir segurança do chip
  ou concluir ECDSA executado, bypass ou aceitação física.
- 0x150aa8 é rollback: bytes136..138 formam revisão u32 sem guard de dígitos;
  comparação unsigned com contador. Atualização solicitada tem status ignorado.
  Fallback19 do getter para índices0..5 não é nova medição de RPMB/efuse.
- 0x1516b8 executa política/diagnósticos custom, consulta estados e prefixos
  KG, contém loop de entrada e cauda0x150330. Diagnósticos EFUSE/warranty bit
  e chamadas opacas de efeitos persistentes foram registrados sem execução.
- Novo inspect_lk_samsung_checks.py confere801 palavras GNU,211 destinos,
  75 operandos,19 literais,14 grafos e26 nomes. Relatório reproduzido byte a byte.
- 16 testes novos de tabela/descritor/recusa incluídos no CI passaram;
  regressões AVB48 e Build-id14 passaram. Baseline completo9 etapas aprovado;
  resumo SHA-25653cafceea72b076834ec72b80f9db277e3ddb521efbc3f88c17c3627ae04b4dd.
- Conferidos 1330 links locais de arquivos, sem destinos ausentes.
- Índices, roadmap, matriz Samsung e continuação de partições atualizados.
  Próximo: serviço seguro, backend/persistência de contadores, predicados vivos
  de política e fornecedor da chave AVB; contratos físicos continuam abertos.


## 2026-10-30 — backend RPMB, ordem dos resultados e pedidos seguros

- Base main c8ac96c após PR #63; continuação estática sem operação no telefone.
- Getter/setter de rollback selecionam bloco1 de256 bytes; revisão u32
  interna é distinta do contador de escrita recebido em pacote+8. Setter
  pode pular índices0..5 por bit17; não comprova readback/persistência.
- Gate relativo8a6368 dos frontends é distinto de8a6370. Leitura/escrita
  chegam ao dispatcher109ed8 e aos métodos+144/+152 do objeto scsirpmb;
  destinos vivos e sucesso dos I/Os continuam abertos.
- Switch de quatro halfwords signed×4 em226018 conferido; frames512 são
  reversão integral do pacote local. Ponteiros/índices truncados a32/16bits.
- Resultados são publicados antes dos testes de nonce; escrita inicial não
  testa resultado u16; leitura copia dados antes de conferir status/MAC.
  Erro inicial do helper MAC no comando3 registra log e prossegue ao I/O.
  Nenhuma dessas propriedades foi promovida a bypass ou aceitação física.
- Pedido MAC c2001018/sub3 usa descritor de três u64 e saída32bytes;
  busy20000 tem até20480 tentativas, esgotamento80100. Pedido nonce
  c200101c fornece X1/X2 sob status X0 inteiro zero; frontend testa low32.
- Fonte/algoritmo/chave do serviço seguro permanecem opacos. Monitor EL3
  candidato não tem plaintext validado; TZSW TEEGRIS é outra fronteira.
- inspect_lk_rpmb.py confere1156 palavras GNU,225 destinos,133 operandos,
  20 literais e12 grafos; relatório compacto reproduzido byte a byte.
- 16 testes novos incluídos no CI passaram; regressões AVB48/Samsung16/
  Build-id14 passaram. Baseline completo9 etapas aprovado, SHA-256
  0a0e7dbee1cad11a2d5022a509a74c80ed8f0c2c1af488356a1e297b19d3b497.
- Conferidos 1390 links locais de arquivos, sem destinos ausentes.
- Índices, roadmap, matriz Samsung e continuação de rollback atualizados.
  Próximo: registro/destinos dos callbacks, origem dos gates e serviço seguro.


## 2026-10-30 — referência FlopKernel e leitor offline RPMB

- Base main d60ea14 após PR #64. Repositório indicado pelo usuário consultado
  via GitHub e fixado em4553117a5014928dff55595f46627e0d77bcf133.
- Makefile declara Linux5.4.304; há fontes/overlays p3s r02/r16–r22.
  Fluxo principal usa unified_defconfig, distinto do auxiliar r9s e dos
  anexos README_Kernel/Platform, relidos sem executar scripts.
- 19 arquivos selecionados conferidos por tamanho/SHA-256/blob Git. Não é
  auditoria integral, equivalência HZC2 ou comprovação de bootabilidade.
- Probe C do host confirma sizeof512 e offsets de rpmb_packet, cruzados
  com a reversão integral já observada no LK. Arrays também invertem ordem.
- Interface kernel WSM/IRQ/workqueue com SMC82003811 separada dos pedidos
  LK c2001018/c200101c. Tipos1/2/3 do worker, seletores7/8 e comandos de
  frame/dispatcher mantidos em namespaces distintos.
- RPMB_PASSED=baba pode seguir resultado não zero apenas registrado;
  worker testa ret<0 e não calcula/compara HMAC no corpo selecionado.
- inspect_rpmb_frame.py lê um arquivo regular512 bytes, com ordem wire
  ou local-materialized explícita, limites e hashes de arrays. Nunca
  transforma resultado zero em autenticação/procedência/I/O/persistência.
- inspect_flop_reference.py valida as fontes antes de compilar somente a
  declaração C restrita; kernel, Makefiles e scripts não foram executados.
- 14 testes do leitor,12 da referência/probe e16 de regressão LK passaram.
  Relatório de fonte/probe reproduzido byte a byte; fixture sintética salva.
- Baseline completo9 etapas aprovado, resumo SHA-256
  bd347b13a51fa6cbad7b732a0e9ec571f064523fa69bf773f6efd2b2ab04d5e6.
- Conferidos 1404 links locais de arquivos, nenhum destino ausente.
  Índices, roadmap, referência Samsung e contrato físico atualizados.
- Próximo: registro/destinos scsirpmb e origem dos gates no LK, mantendo
  implementação segura e contratos físicos em aberto. Telefone sem operações.


## 2026-10-30 — registro scsirpmb e callbacks SCSI/UFS do LK

- Base main8fe014e após PR #65. Etapa estática sem firmware/SMC/I/O executados.
- Chamador selecionado passa LU68, sufixo rpmb, limite128 e transporte
  10e758 ao construtor10c3c8, que forma scsirpmb com scsi%s.
- Caminho não negativo prepara unidade512, campos/flags do objeto e
  registro18f4a8 na mesma raiz31ff78 consultada por18eb08.
- Bindings conferidos: métodos144/152→18e8a8/18e650, que para um frame
  e unidade512 chegam aos métodos192/200→10c018/10c0d0.
- CDB16 é zerado e recebe opcodes a2/b5, protocoloec, específico1 e
  comprimento u32(count<<9) big-endian. Workspace relativo8a7380,
  payload+24, comprimento+16, pai+104 e método do pai+368.
- Transporte não zero retorna diretamente; zero leva ao classificador
  do byte workspace+96. Tabela65 signed×4 conferida: só low8zero→0;
  demais valores→−43. Frescura/origem desse byte permanecem abertas.
- Entrada UFS10e758 seleciona host por índice8a7710/tabela8a7718 e
  segue10e568. Host nulo registra log e é reutilizado sem guard local.
- Corpo executor local tem preparação, publicação MMIO, espera/resposta
  e retries condicionais. Descritores/completion e estado ativo não foram
  fechados; ligação nominal não foi promovida a sucesso físico.
- Novo extrator confere992 palavras GNU,133 destinos,194 operandos,
  13 literais e16 grafos; relatório reproduzido byte a byte.
- 16 testes novos e42 regressões RPMB/leitor/probe passaram; baseline
  completo9 etapas aprovado, resumo SHA-256
  8f39fefeba76c4413dd8f9abaf4c43d549c8e60e875f8d61c3e30ce9b171004a.
- Conferidos 1419 links locais, nenhum destino ausente; índices, roadmap,
  análises de RPMB/Flop e contrato Samsung atualizados.
- Próximo: descritores/resposta/completion UFS, origem do host/índice e
  gates RPMB; implementação segura e contratos físicos permanecem abertos.


## 2026-10-30 — descritores, polling e resposta UFS do LK

- Base mainf1e6f71 após PR #66; etapa estática sem firmware/SMC/MMIO/DMA executados.
- Preparação10c7f8 liga pedido/host e confirma, para A2/B5 selecionados,
  a tradução LU68→c4. Construção10cab8 copia CDB16 e comprimento esperado.
- PRD em comando+2048: stride16, endereços avançados4096 e segmento4096,
  sem redução da última entrada para o frame512. Arredondamento W32 pode
  envolver; campo codificado trunca contagem. Sem conclusão de overrun físico.
- Espera RPMB modo1 entra no polling interno0: conclusão bit0 + doorbell
  bit0 limpo + máscara30880 limpa seleciona0; erro2, pendente3 e timeout1.
  Máscara não foi ampliada para outros bits conhecidos do header Linux.
- Orçamento é decrementado antes do teste antigo-zero e pode armazenar
  ffffffff ao expirar. Contadores10m/600m/30000/1500000 extraídos, sem
  atribuir unidades de tempo ao helper de delay ou prazo físico.
- Parser10c888 publica comando+407→pedido+96 antes de testar OCS32.
  Binding até consumidor relativo8a73e0 conferido; área é zerada antes
  de cada tentativa, sem prova de escrita física nova. OCS zero retorna0
  nesse helper sem exigir SCSI status zero; camadas superiores separadas.
- OCS não zero entra em diagnósticos e retorna−1 sob retorno normal dos
  callees; ramo21 copia sense18 antes da checagem posterior de ponteiro.
- Novo extrator confere635 palavras GNU,121 destinos,135 operandos,8
  literais e8 grafos. Relatório reproduzido byte a byte; dois headers Flop
  adicionais fixados por blob/SHA-256 para nomenclatura de referência.
- 21 testes novos e46 regressões passaram; baseline completo9 etapas
  aprovado, resumo SHA-256
  85db31778b715903129429f893e0535b0ed5a433f043f688f54d091dcd59c8ee.
- Conferidos 1432 links locais, nenhum destino ausente; índices, roadmap,
  análises RPMB e contrato físico atualizados. Próximo: origem/configuração
  do host e buffers, posse/coerência e gates; serviço seguro segue aberto.


## 2026-10-30 — origem do host/buffers UFS e referências FlopKernel

- Base main e4d6ba0 após PR #67; análise estática sem execução de firmware,
  MMIO, SMC, DMA ou operações no telefone.
- [Alocador/host UFS](docs/lk-ufs-host-memory-hzc2.md): publicação relativa
  8a7718 ligada ao inicializador e gateway, índice8a7710 zerado nas stores
  selecionadas. Publicação antes de NULL não foi promovida a host pronto.
- Host8176, metadados32 e buffers comando8192/transferência64/tarefa160
  delimitados. Três buffers pedem alinhamento4096 e conferem low12 zero.
  Objetos3072 e scratch8192 separados; retorno local de falha não desfaz
  publicações anteriores, sem inferência sobre recuperação transitiva.
- Wrappers18fd50/18fd90 seguem para backend20c098, possivelmente após
  helper18fbf0. Atributos/mapeamento do backend permanecem opacos.
- Tabelas303198/3038d8 e cinco cópias para campos do host conferidas.
  Escolha por consultas147ea8 sem pressupor estabilidade ou revisão.
- Bases tarefa/transferência programadas em low32 com high32 zero;
  comando também fornece só low32 ao descritor. Projeção sintética acima
  de4GiB não corresponde a ponteiro real nem prova mapeamento DMA válido.
- [FlopKernel ampliado](docs/flop-ufs-dma-reference.md): nove fontes
  adicionais fixadas em4553117, bytes/SHA-256/blob Git conferidos.
  Quirk Exynos PRDT_BYTE_GRAN sustenta leitura em bytes do campo16 LK;
  stride Linux depende de FMP. API DMA separa ponteiro CPU/endereço DMA;
  IOCC depende do DT. Makefile/config distinguem samsung_tty/exynos_tty,
  e reset/clock USI permanece referência, sem rota física de captura nova.
- Extrator confere432 palavras GNU,93 destinos,112 operandos,7 literais
  e5 grafos; relatório reproduzido byte a byte.
- 19 testes novos e37 regressões passaram; baseline completo9 etapas
  aprovado, resumo SHA-256
  4b607bae21ad4013c17a3102f36b356f3a268f9d5da57c1f09376a76ec842524.
- Conferidos 1458 links locais, nenhum ausente; índices, CI, roadmap e
  contrato Samsung atualizados.
- Próximo: backend/atributos do alocador, helpers de configuração e
  gates RPMB; posse/coerência, captura e persistência físicas abertas.


## 2026-10-30 — origem concreta do pool do heap UFS e execução isolada

- Base main45f4821 após PR #68. [Pool do heap](docs/lk-heap-pool-hzc2.md)
  ligado ao provedor18d918, semente18da28 e heap20c098/20c410/20bf58.
- Binding18d8e8 fornece base relativa d09000 e fim literal e9800000.
  Com delta nominal e7f14000: [e8c1d000,e9800000),3043 páginas4096,
  extensão be3000. Bitmap externo d06110 comporta3043 bytes de6144.
  Região pertence ao LK; não declarada RAM livre ou identidade física/DMA.
- Registro init29b190 nível1ffff/flags1/nome novm/func18d8e8 é elegível
  na faixa10000..1ffff antes de fa9c8→18fd30 no percurso selecionado.
  Nome novm não foi convertido em prova de estado MMU.
- Contexto do pool d07910 ligado à semente e pedidos de páginas;
  contexto d089b8 ligado ao construtor/alocador/free. Getter147ea8
  é load u32 de cd31c8; produtor e valor vivos continuam abertos.
- Cargas arredondadas, metadados de16 bytes, alinhamento e crescimento
  por páginas delimitados; modelo mantém wrap A64 e não certifica extensão.
- Extrator confere562 palavras GNU,105 destinos,111 operandos,4 literais,
  registro init e15 grafos. Relatório estático reproduzido byte a byte.
- Código original dos alocadores executado em28 casos QEMU:24 pedidos
  e4 inicializações UFS, em duas posições. Pool, contextos e lista vazia
  são fornecidos; locks/memset/printf substituídos. Não houve execução
  no telefone, acesso a hardware Samsung, MMIO ou serviço seguro.
- Pool32 páginas produz host41000010, buffers41003000/41006000/41007000
  e9 páginas marcadas. Pool4 páginas retorna−1, marca3 e mantém host e
  metadados publicados com os três buffers nulos. Host não nulo não
  estabelece prontidão. Guardas, ABI e bytes de código preservados nos casos.
- 17 testes novos e40 regressões passaram. Baseline completo9 etapas
  aprovado, resumo SHA-256
  806f8be876059fd9e8cb041c957d88559b247f8efdcb23806d0ba47486949b17.
- Conferidos 1471 links locais, nenhum ausente; índices, roadmap, CI e
  contrato Samsung atualizados.
- Próximo: atributos/tradução do pool, produtor de cd31c8 e gates RPMB.
  Captura, carregamento e persistência físicos continuam pendentes.


## 2026-10-30 — construção de tradução e atributos do pool LK

- Base main c7aa567 após PR #69. [Mapper do pool](docs/lk-pool-mmu-hzc2.md)
  ligado ao registro LK31fdc8 e à sequência ee738→18a390→18a1f0.
  No trecho selecionado, a chamada de board init precede o init do heap.
- Registro LK fornece VA/PA e8000000, fim e9800000 e flags0020000000000745.
  Mapper189f68 cria páginas4KiB na janela LK e blocos2MiB fora dela.
  Raiz322000, L2 323000 e L3 353000 ligados às publicações/instalação.
- Perfil EL1/4KiB produz identidade de estágio1 para3043 páginas do pool,
  AttrIndx1→MAIRff, SH3, AF1, AP01 e PXN1. Texto e tabelas têm tratamento
  RO/PXN distinto. UXN0 foi conservado; não se declarou XN em todo EL.
- Instalador pede MAIRff44/TCR11b51c351c/TTBR0 e TTBR1 com mesma raiz.
  O tamanho de página vem do TCR herdado antes da instalação do novo:
  o perfil4KiB foi fornecido, não adquirido do aparelho.
- Três registros de atualização posterior cobrem RAM alta sem atingir
  o pool nominal; não constituem censo de todos os escritores/aliases.
- Extrator confere292 palavras GNU,66 destinos,99 operandos,14 registros
  de mapeamento/atualização e12 grafos. Três fontes ARM64 FlopKernel
  fixadas por blob/SHA-256 conferem bits e bytes MAIR, sem copiar MT_NORMAL.
- Fragmento original de raiz e mapper executados em QEMU: seis casos em
  duas posições, com EL1/4096 fornecidos. Os quatro casos LK conferem3043
  páginas cada, inclusive controle PA alterado; dois controles fora do
  LK traduzem80001234→90001234 por bloco. Guardas/ABI/código preservados.
  Tabelas não foram instaladas; nenhum hardware Samsung foi acessado.
- Relatórios estático e QEMU reproduzidos byte a byte. 21 testes novos
  e50 regressões passaram; baseline completo9 etapas aprovado, SHA-256
  5870b87790b5d627547dd42e6837b1d1cb032a08110e9ceda21c0a6df99bf24e.
- Conferidos 1486 links locais, nenhum ausente; índices, CI, roadmap e
  contratos físicos atualizados.
- Próximo: origem do granule herdado, coerência/DMA, produtor de cd31c8
  e gates RPMB. Identidade CPU construída não prova estado vivo ou DMA.


## 2026-10-31 — reprodução independente do produtor do magic DVFS

- Base main20c472c após PR #70. Resumo externo referia basee4d6ba0 e
  artefatos não disponíveis na árvore/branches/títulos consultados. As
  contagens externas não foram adotadas; a evidência foi reconstruída.
- [Publicador local](docs/newtime-dmc-magic-hzc2.md) confirmado:369a0
  gravaabcd1234 em AP1590010c;369ac publica80000 em AP15900008,
  convenção(1<<3)<<16. Poll369b0/369b4 só sai na leitura low32zero.
- PMU15863b50 é salvo antes da publicação e relido do frame após o poll,
  antes de chamar36934. A entrada36084 e continuação36088→3624c
  foram ligadas; serviço−232 com X1/X2zero e X3bffff000 para antes doSMC.
- Corrigido o alcance do resumo:36000 fica no candidatoBL2 e consulta
  CurrentEL com caminhosEL1/2/3; não foi identificado como entradaEL3
  efetiva nem confundido com o contêiner candidato36c000.
- Um literal LE e um candidato MOVKabcd foram encontrados nos escopos
  declarados; nenhum MOVW1234 na janela Thumb. Isso não demonstra
  escritor único global nem exclui valores calculados/cópias/aliases.
- 22 testes novos usam palavras reais e limpeza externa na terceira
  leitura via timed_word. Um teste demonstra que hook deBL posterior
  não pode liberar o poll; gate/cauda Thumb conferidos com alias explícito.
- Extrator confere112 palavrasA64,27 destinos,54 operandos,4 literais;
  rota herdada tem392 instruçõesThumb/52 destinos,7 palavrasA64.
- [Referência Flop ACPM/ECT](docs/flop-acpm-reference.md): oito fontes
  fixadas4553117, tamanho/SHA256/blob conferidos. ProbeC mede plugin48,
  channel_info52 e ipc_channel72. Canal3 e INTGR0/INTSR1/INTCR1 ligados;
  TX AP usa RX firmware e vice-versa. Namespace ECT/PARA compatível,
  sem prova de mesma implementação, versão ou ausência no repo inteiro.
- 14 testes novos da referência; suítes completas706 NEWTIME e26 Flop
  passaram, incluindo os novos36 testes. Relatórios reproduzidos byte a
  byte. Baseline completo9 etapas aprovado, resumo SHA-256
  762c8d9818240516ab5415b2e92634792aa47818ab15aac440921892fe9c74e7.
- Conferidos 1511 links locais, nenhum ausente; CI, índices, roadmap e
  continuações NEWTIME/Flop atualizados.
- Slot47/X0, implementação−232, estado PMU/MMIO e entrega/visibilidade
  entre núcleos seguem abertos. Nenhuma operação no telefone ou SMC executado.


## 2026-10-31 — entrada LK e dependência do granule herdado

- Base main a3f60b0 após PR #71. A [entrada/getter TG0](docs/lk-entry-granule-hzc2.md)
  amplia a análise estática anterior de EL com execução dos bytes originais.
- Helper f9b4c preserva EL1h/EL1t ou programa EL1h ao descer de EL2h.
  Na descida, X0 recebe o SP de entrada; X1–X3 são preservados. TCR_EL1
  e SCTLR_EL1 fornecidos permanecem intactos. Ramo EL3 não executado.
- Getter189e50 chama o leitor189480 real: TG0 0/1/2 retorna4096/65536/16384.
  TG0 reservado3 e argumento EL diferente de1 param na entrada do assert,
  cujo corpo/retorno não foram executados ou presumidos.
- Censo alinhado do opcode MSR TCR_EL1 em4MiB encontra edf5c (restauração
  do contexto+280) e1894a0 (writer do instalador posterior). Não prova
  unicidade global, valor inicial, ordem de restore ou ausência em outras imagens.
- Novo TCR11b51c351c continua posterior às consultas do construtor;
  o perfil4KiB do pool permanece condicionado ao TG0 herdado. Nenhum
  registrador do telefone foi adquirido e nenhuma coerência DMA foi certificada.
- Extrator confere131 palavras GNU,17 destinos,54 operandos e11 grafos.
  QEMU:24 entradas e48 chamadas do getter em duas posições;18 tamanhos
  retornados e30 fronteiras de assert. Sem hooks no getter/transição;
  código preservado, guardas e ABI dos retornos conferidas.
- Relatórios estático e QEMU reproduzidos byte a byte. 14 testes novos;
  família completa LK353 OK (inclui os14). Baseline obrigatório9/9,
  resumo SHA-256 71c281c291b2874d899adbc1b50249e5d397a34f607a7359b0ba6f1a90341598.
- Fixture de estado separado em r8/tests, compilação acrescentada ao CI;
  índices, roadmap e contrato Samsung atualizados. Nenhum MMIO Samsung,
  serviço seguro, flash ou operação no telefone executado.
- Próximo: fonte do estado herdado, caminho IOCC/DMA do host UFS,
  produtor cd31c8 e gates RPMB; entrada/carga/captura físicas continuam abertas.
- Conferidos 1549 links locais Markdown do projeto, nenhum ausente.


## 2026-10-31 — bypass PHY e caminho candidato IOCC do UFS

- Base main ef20d23 após PR #72. O [cruzamento PHY/IOCC](docs/lk-ufs-iocc-hzc2.md)
  separa OR1 em15860728 da operação no ponteiro de tabela+48. O primeiro
  corresponde ao controle PHY da referência, não ao sysreg IOCC.
- Tabela alternativa3038d8 fornece11020700; consulta posterior=1 seleciona
  OR300000. Endereço e bits coincidem com DTS/driver Flop fixados4553117.
  Tabela primária303198 fornece13020700, sem identificação pela referência.
- Seletor consulta147ea8: primeiro0 escolhe primária; primeiro não zero
  executa segunda consulta e só segundo1 escolhe alternativa. Nova consulta
  no RMW escolhe máscara300000 se1, c00000 nos outros casos. Getter lê u32
  do global relativo cd31c8; produtor/valor/estabilidade continuam abertos.
- Stores são OR, sem limpar bits antigos. Ponteiro X4zero pula IOCC, mas
  ambos os dados fixados são não nulos. Não se atribuiu revisão EVT ao getter.
- Dois arquivos de fonte com tamanho/SHA256/blob conferidos: DTS501935
  bytes e driver79454. Parser resolve phandles numéricos, base/offset/mask/val
  e flag dma-coherent; nove testemunhas C, sem compilar/executar o kernel.
- Extrator LK confere29 palavras GNU,9 destinos,29 operandos e5 grafos.
  32 casos QEMU em duas posições executam seletor, LDP, getter e RMW
  originais; células/tabelas em RAM e leituras fornecidas pelo debugger.
  Controles mistos confirmam combinações distintas de tabela/máscara;
  código, guardas, SP e registradores não envolvidos preservados.
- Três relatórios reproduzidos byte a byte. 12 testes LK e14 de referência
  novos; famílias completas365 LK e40 Flop OK, incluindo os26 novos.
  Baseline completo9/9; resumo SHA-256 ed938fa59638cd27f0e2562f34d5e7f166ebb5edc1db3479f927b1806d1d5d15.
- CI, índices, roadmap, referências e contrato Samsung atualizados.
  Não houve MMIO Samsung, serviço seguro, pedido de armazenamento ou
  operação no telefone. Correspondência nominal não certifica DMA coerente.
- Próximo: produtor cd31c8 e estado/preservação físicos de IOCC; tradução
  de barramento/SMMU, posse e frescor dos buffers continuam pendentes.
- Conferidos 1564 links locais Markdown do projeto, nenhum ausente.


## 2026-10-31 — proposta única de carga, captura e recuperação

- Base main fbb867d após PR #73. Consolidada a [proposta](docs/marco-a-carga-captura-recuperacao.md)
  em documento único: correções de OEM/Knox, tamanho do registro, memória
  desde o Marco A e aquisição enquanto os bytes pertencem ao ensaio.
- Rota escolhida para validação futura: Image Linux de diagnóstico com
  captura primária cooperativa antes das alterações de entrada do kernel,
  continuação normal e exportador limitado somente de leitura no mesmo boot.
  Sem dependência de retenção em reset, retorno LK/RDX ou escrita UFS baremetal.
- É um produtor novo, ainda não implementado. A sonda WFE/S21ENTRY v1 e
  o Marco A standalone permanecem abertos; não se atribuiu autorização
  OEM ou física ao trecho encaminhado de outro agente.
- Cápsula proposta S21COOP1/256 com tag do ensaio e estado/argumentos;
  seção fora de BSS/init, cópias/relocações e regras de leitura precisam
  de validação. A tag associa artefato; não oferece atestação de frescor.
- Interface candidata específica, limitada e sem endereços arbitrários;
  inexistente hoje. DAC/SELinux e acesso do coletor são gates próprios,
  sem root presumido ou política permissiva. Repack e recuperação ainda
  não demonstrados. Restaurar stock não desfaz wipe ou efeitos Knox.
- READMEs anexos relidos: kernel Android11 e módulos Android15 descrevem
  build, sem comprovar equivalência HZC2 ou transporte. Referências oficiais
  AOSP/Knox/boot ARM64 conferidas; comandos genéricos não foram convertidos
  em instruções para Samsung.
- Roadmap e índices atualizados: NEWTIME/DMC/ASV, expansão XNU/SMP e
  periféricos alheios à captura pausados; LK/UFS/RPMB só por dependência
  nomeada da rota. Definidos gates A0–A5 e parada da rota física travada
  na ausência de mecanismo concreto/reproduzível de aceitação.
- Entrega somente documental. Layout proposto conferido como256 bytes
  contíguos, sem lacunas/sobreposição. Não foram escritos testes ou alterados
  fontes executáveis, nem repetidos ensaios de firmware/telefone.
  Revisão automática do head exato e CI continuam requisitos antes do merge.
- Conferidos 1576 links locais Markdown do projeto, nenhum ausente.


## 2026-10-31 — A0: fonte candidata HZC2 e round-trip stock reprovado

- Continuação da proposta cooperativa do PR #74, base `ce93eb1`.
  [A0 documentado](docs/capture-a0-hzc2.md), sem iniciar A1 nem operações
  no telefone. NEWTIME/DMC/ASV, XNU e SMP seguem pausados.
- Recuperados os quatro inputs privados por identidade/hash: boot,
  vendor_boot, dtbo e arquivo Samsung. Makefile 5.4.242 e defconfig p3s
  fixados; IKCONFIG do kernel stock difere em duas chaves de build/KMI,
  com valores privados publicados apenas como hashes. Nove membros da
  fonte, incluindo linker/entrada/whitelist, selecionados sem extração geral.
- Clang AOSP 11.0.1/r383902 build6443078 localizado em commit fixo,
  arquivo e executáveis conferidos; --version observado e smoke C produziu
  ELF AArch64. Perfil completo GNU/compat32, KMI, módulos e build p3s abertos.
  Flop 5.4.304/Clang23 permanece referência, sem rodar seus scripts.
- Entrada primária localizada em head.S: header EFI → stext113 →
  preserve_boot_args114 → el2_setup115. Não há patch ou PC final da cápsula.
  A1 exigirá teste automatizado no ELF/Image para seção PROGBITS retida,
  exclusão BSS/init, bytes carregados, relocações e branches/ordem reais.
- Runner novo usa APK Magisk v30.7 conferido contra asset oficial, ambiente
  reduzido e diretório novo. Inventário completo e hashes AVB originais
  conferidos. Unpack vendor retorna3 com sucesso. Repack sem alterações
  muda586/3474 bytes de boot/vendor_boot e invalida ambos os hash descriptors,
  embora headers/payloads/vbmeta sejam idênticos; A0 fica bloqueado.
- Controle independente conserva todos os bytes opacos e recompõe os três
  arquivos byte a byte; não aceita payload modificado nem substitui um
  packer compatível. Sem verificação RSA/confiança/aceitação física.
  [Relatório](docs/references/capture-a0-stock-hzc2.json) reproduzido byte a
  byte em segunda execução, com retorno2 esperado para gate reprovado.
- 32 testes sintéticos passaram e foram incluídos na CI; baseline local
  fresca9/9 passou. [Validação](docs/references/capture-a0-validation-20261031.json)
  registra resultados e smoke do Clang. Nenhuma coleta uid2000 negada repetida.
  Próximo: fechar build/KMI/módulos e contêiner em A0 antes de avançar a A1.
- Conferidos 1589 links locais Markdown do projeto, sem ausentes; dependências
  externas em tools não integram essa contagem. Revisão automática do head exato
  e CI continuam gates obrigatórios antes do merge.


## 2026-11-01 — A0: diferenças KMI, exports e insumos faltantes

- Continuação do PR #75, base `35f3ae9`, sem mudar de frente ou avançar A1.
  [Análise das duas chaves](docs/capture-a0-kmi-hzc2.md), fontes privadas
  recuperadas por identidade/hash e README_Kernel/README_Platform relidos.
- Censo dos 72523 membros regulares do arquivo Samsung, 1107809877 bytes,
  sem arquivos regulares pulados; 39 symlinks não seguidos. A referência
  literal KMI_SYMBOL_LISTS/CONFIG_KMI_SYMBOL_LISTS aparece só na declaração
  init/Kconfig2293. Isso não resolve consumo dinâmico/build externo.
- Whitelist ligada ao gen_autoksyms.sh23/25 e macros de export.h; não foi
  identificada mudança direta de campos C por essas strings. Retenção de
  exports com LTO e layout do binário são questões distintas dos layouts
  de tipos; não foi declarada compatibilidade do candidato.
- IKCONFIG stock conferido: 19 listas citadas, duas ausentes como arquivo
  ou symlink (galaxy_presubmit e abi_greylist). As 17 disponíveis somam 4990
  nomes distintos, todos na whitelist candidata de 5000. Dez nomes restantes
  têm origem não demonstrada; não se atribuem automaticamente às listas
  ausentes nem se classificam como símbolos faltantes do stock.
- Runner novo faz seis controles com gerador/headers originais e valores
  sintéticos inertes: relativo/absoluto iguais, string KMI isolada igual,
  redução da lista retira um export com layout de fixture preservado,
  caminho ausente recusado e mudança de tipo detectada. Host x86_64,
  ramo de export sem PREL32; sem build p3s/LTO/CFI ou cálculo de CRC.
- [Relatório](docs/references/capture-a0-kmi-hzc2.json) reproduzido byte a
  byte em segunda execução (retorno 2 esperado). 23 testes de limites/recusas
  novos e 32 anteriores passaram; incluídos na CI. Perfil/módulos reais,
  Module.symvers/CRCs, interfaces e política de carregamento seguem abertos.
- Precisão sobre o packer: headers Android/payloads mantidos, extensão opaca
  e rodapé alterados. O conteúdo do intervalo hasheado muda; não se atribuiu
  a falha à reescrita comprovada do header. O resultado se limita à versão,
  opções e imagens ensaiadas, sem aprovar outro packer.
- Próximo: resolver proveniência KMI/whitelist e fechar build/módulos e
  contêiner em A0. Nenhuma operação no telefone, coleta negada repetida,
  autorização OEM ou alegação de prova no ELF final. Revisão automática do
  head exato e CI permanecem gates antes do merge.
- Conferidos 1603 links locais Markdown do projeto, sem ausentes.

## 2026-11-01 — A0: repack repetível e limites exatos do hash

- Continuação do PR #76, base `ffc2026`, com [análise focada](docs/capture-a0-repack-extent-hzc2.md). Três processos por imagem com mtimes 1/1700000000/1790000000 produziram bytes idênticos para boot e vendor_boot, nos hashes já observados em A0.
- Fonte Magisk v30.7 fixada por commit/blob conferida: caudas reconhecidas são reconstruídas, vbmeta copiado e campos do footer atualizados. Boot preserva SEANDROIDENFORCE (16 bytes) e perde o bloco seguinte de 784 bytes; vendor perde bloco de 784 bytes e move vbmeta. Ambos os blocos originais começam com SignerVer03; formato completo/assinatura não foram decodificados.
- Contagem em coordenadas originais: boot 584 dentro + 2 fora do hash; vendor 651 dentro + 2823 fora. O rodapé AVB de 64 bytes está fora de ambos os intervalos; vbmeta vendor movido sobrepõe 784 bytes do intervalo original. Não há evidência de aleatoriedade nessa rota.
- Runner exige binário/inputs fixados antes da execução nativa, separa extents e mantém o gate reprovado. 12 controles sintéticos novos + 55 anteriores passaram; CI inclui o novo conjunto. Relatório e validação publicados sem firmware.
- Preservar bytes originais é o controle sem alterações. Kernel modificado exige metadados coerentes e rota de aceitação demonstrada; zerar o bloco coberto também invalidaria o hash original. Nenhum packer de payload modificado foi entregue, nem assinatura/compatibilidade de módulo demonstrada.
- A0 permanece aberto: build/KMI/módulos, CRCs e perfil completo, além do contêiner. A1 pendente. Nenhuma operação no telefone. Revisão automática do head exato e CI são gates antes do merge.
- Relatório reproduzido byte a byte em segunda execução; 1622 links locais Markdown conferidos, sem ausentes.

## 2026-11-01 — A0: módulos stock e requisitos de CRC extraídos

- Continuação do PR #77, base `d7938fa`, com [inventário dos módulos](docs/capture-a0-modules-hzc2.md). README_Kernel/README_Platform relidos: instruções de build não equivalem a compatibilidade. Arquivo Samsung recuperado e conferido por hash, sem executar seus scripts.
- Vendor_boot original contém 274 módulos AArch64 ET_REL. modules.load lista exatamente esse conjunto; modules.dep cobre os 274 e suas referências existem no ramdisk. São arquivos do firmware, não observação de módulos carregados no aparelho ou inventário de todas as partições.
- Extraídos 13995 registros __versions, 2763 nomes distintos, zero CRCs conflitantes entre consumidores. Todos declaram vermagic HZC2 e module_layout=0x1e5b7ab7. Conferência independente via GNU readelf 2.42 recuperou os mesmos bytes de seção nos 274 módulos. CRCs extraídos, não calculados de novo nem comparados a build candidato.
- Leitor gzip/newc/ELF limitado sem extração de caminhos; runner exige hashes exatos de vendor_boot e fonte. Fontes module.h/moduleparam.h/modpost/module.c/vermagic fixadas no relatório; não se publicam módulos, ramdisk ou fontes completas.
- Comparador opcional de Module.symvers distingue ausência, diferença e conflito; duplicatas/má formação são recusadas. Igualdade cobre apenas CRCs, sem resolver fornecedor, GPL/namespace, CFI, assinatura, relocação ou ABI. O arquivo deve representar a combinação kernel/módulos pretendida.
- 25 testes novos e 67 anteriores passaram (92 A0), com controles de truncamento, limites, caminhos/links, identidades e comparações sintéticas. CI inclui o novo conjunto. Não foi fornecido Module.symvers candidato; runner retorna 2 e mantém A0 aberto.
- Próximo: perfil de build p3s completo, insumos KMI pendentes, exports/Module.symvers e comparação real. Contêiner modificado continua bloqueio separado. A1 não iniciado; nenhuma ação física. Revisão automática do head exato e CI precedem o merge.
- Relatório reproduzido byte a byte; 1637 links locais Markdown conferidos, sem ausentes.

## 2026-11-01 — A0: perfil nativo e preparação p3s

- Continuação do PR #78, base `0b67d7b`, com [runner de build](docs/capture-a0-build-profile-hzc2.md). Fonte Samsung e árvores completas de Clang/GNU verificadas antes de executar ferramentas; pins publicados. Novo gzip Clang difere do transporte anterior, mas sua árvore Git e os três executáveis fixados coincidem. Revisões GNU são do candidato, sem prova de identidade stock.
- Quatro controles Kconfig reais: ambiente completo passa; vendor OS ausente causa erro de sintaxe; GNU ld e ausência do compilador compat32 retornam zero, mas retiram LTO/CFI e COMPAT_VDSO respectivamente. Perfil crítico preservado no candidato; KMI_SYMBOL_LISTS vazio adicionado e SEC_AUTO_INPUT descartado permanecem discrepâncias explícitas.
- Preparação/VDSOs ARM64 e ARM32 passaram. module.o gerou quatro CRCs, todos iguais aos requisitos stock, incluindo module_layout=0x1e5b7ab7 exigido pelos 274 módulos. São cálculos reais parciais, sem alegação de cobertura completa ou ABI.
- Os headers TUI existem; três includes relativos falham em O=. Patch acrescenta srctree somente nesses três caminhos, com hashes antes/depois e prova de falha/sucesso dos dois objetos. Nenhum recurso de configuração foi desativado.
- 23 testes novos e 92 anteriores passaram (115 A0). Baseline obrigatório: nove etapas aprovadas. CI inclui o conjunto novo. A tentativa vmlinux/modules chegou a LTO/MODPOST, mas falhou sem timeout na linkedição: seis exports de netfilter/mac80211 sem CRC; os dois .symversions correspondentes estavam vazios. Module.symvers intermediário não aceito para cobertura. O relatório registra a falha; próximo alvo é pré-processamento/genksyms, sem contornar MODVERSIONS/LTO/CFI.
- A0 permanece aberto para KMI/configuração, conjunto/política de módulos e contêiner. A1 não implementado; nenhuma operação no aparelho. Revisão automática do head final e CI continuam obrigatórias antes do merge.

- Diagnóstico de falha adicionado ao runner: registra os nomes avisados por MODPOST e as relocations ABS32/CRC correspondentes sem inferir compatibilidade. Os seis nomes estão na whitelist gki/abi_symbollist.raw; a causa dos dois arquivos .symversions vazios continua aberta. A tentativa longa não foi repetida para contornar a falha.
- Ensaio isolado posterior com preparação nova: os dois objetos geraram .symversions de 127 bytes, três CRCs cada; Clang CPP + genksyms quiet retorna zero e reproduz os mesmos bytes. Os arquivos vazios não foram reproduzidos. Os seis nomes não constam dos requisitos CRC dos consumidores stock, portanto não há comparação stock deles. A próxima verificação é o ciclo completo de geração/preservação/agregação LTO, sem declarar a falha resolvida.

## 2026-11-02 — A0: build completo, rastro LTO e cobertura de CRC aprovada

- Continuação do PR #79, base `af69b7e`, com [observador externo somente de leitura](docs/capture-a0-crc-trace-hzc2.md). Registra produtores e agregados por tamanho/hash/valores, sem mudar comandos de genksyms ou scripts de agregação. Fontes desses scripts conferidas contra o arquivo Samsung após o build.
- Doze controles novos passaram com os 115 anteriores (127 A0), incluindo vazio/recriação, duplicatas conflitantes, links/FIFO, leitura limitada, limite de eventos, erro do observador e recusa da opção sem --compile. CI inclui o conjunto; baseline obrigatório 9/9 aprovado.
- Instalação Clang recusada por identidade; um membro truncado foi reposto do transporte fixado. Todas as árvores e executáveis passaram antes da execução. Não se atribuiu esse incidente à falha de CRC da tentativa anterior.
- make vmlinux/modules terminou 0, com 276 módulos; perfil crítico e hash da configuração final preservados. Runner conserva retorno 2 e A0 aberto. Module.symvers final: 2763 nomes stock cobertos, zero ausentes/divergentes/conflitos. Isso é cobertura de CRC, sem aprovação de ABI ou boot.
- Os dois produtores geraram 127 bytes/três CRCs cada; valores iguais ao ensaio isolado chegaram a built-in/net, script LTO e Module.symvers final. Foram 27 eventos, sem erro/limite, maior intervalo de 0,690 s. Vazios iniciais foram observados antes das primeiras versões preenchidas; nenhum novo vazio foi observado depois. Amostras não excluem transições intermediárias. A falha anterior não foi reproduzida, sem causa alegada.
- GNU readelf 2.42 conferiu ELF64/AArch64 ET_DYN de vmlinux e cabeçalhos/metadados dos 276 módulos ET_REL. Todos os 274 nomes do vendor ramdisk estão presentes; adicionais relativos a ele: input_booster_lkm e sec_debug_sched_info. Vermagic candidato sem sufixo HZC2; não houve carregamento de módulos ou teste de entrada.
- Artefatos de referência (ELF/módulos/exports/configuração/evidências) empacotados com manifesto e 292 arquivos verificados, fora do Git; 316867773 bytes, sem cache completo de objetos ou contêiner de flash. Próximo A0: plano/política de módulos, KMI/configuração pendentes e contêiner modificado. A1 e decisão física seguem separados. Revisão automática do head exato e CI precedem o merge.

## 2026-11-02 — A0: proposta de módulos e regras da fonte

- Continuação do PR #80, base `a471e7d`, com [proposta offline](docs/capture-a0-module-policy-hzc2.md). Referência: kernel candidato + vendor_boot original/274 módulos; alternativa recompilada restrita aos mesmos nomes. Os dois adicionais input_booster_lkm/sec_debug_sched_info ficam fora dessa proposta, sem remover artefatos ou alegar dispensabilidade em outras partições. Nenhum pacote modificado.
- Leitor limitado de ELF64/AArch64 ET_REL verifica symtab, imports, __versions, exports e relocations ABS64/ABS32 das tabelas reais. Os exports dos 276 candidatos coincidem com o Module.symvers final; 550 módulos lidos no total. Seleção de 274 por conjunto: 13722 imports fortes, zero fracos, 1914 exports, 13995 registros e 569 arestas. Sem fornecedor forte ausente, conflito de exports, CRC divergente presente ou falha nas condições GPL/namespaces modeladas.
- Paridade dos 274 pares em imports/exports/versões/dependências/licenças/namespaces; não é identidade binária nem prova de ABI. modules.load/dep originais preservados por hash; ordem topológica serve à auditoria, sem teste da inicialização userspace/drivers.
- Achado adicional ao inventário de CRCs: s2mpb02_mfd tem 36 imports e 35 registros incluindo module_layout; faltam __stack_chk_fail/__stack_chk_guard em ambos os conjuntos. kernel/module.c permite com aviso quando a seção existe mas o nome não está nela. CRCs de fornecedor 0xf0fdf6cb/0x8f678b07 não foram inseridos nos consumidores. modeled_source_checks_passed=true, strict_plan_checks_passed=false com duas lacunas; os 2763 requisitos presentes cobertos no PR #80 não são invalidados.
- same_magic na fonte candidata ignora o primeiro campo de release com MODVERSIONS e seção de versões. Logo o sufixo HZC2 sozinho não reprova kernel candidato + módulos stock. A verificação é do kernel, não do contêiner vendor_boot; sentido inverso no kernel stock em execução não demonstrado.
- Precisão: genksyms percorre declarações/tipos alcançáveis incluindo structs/unions/enums/typedefs, mas não prova todo offsetof/sizeof compilado nem runtime. galaxy_presubmit e abi_greylist são duas listas ausentes referidas pela configuração; não duas chaves Kconfig inteiras ausentes. Proveniência dos dez nomes continua aberta.
- 30 testes novos e 127 anteriores passaram (157 A0); baseline obrigatório 9/9 aprovado. Relatório reproduzido byte a byte em duas execuções, retorno 2 esperado. CI inclui os novos controles. Fonte/imagens/artefatos privados verificados por hashes antes da análise; sem executar módulos.
- CFI/UH/RKP habilitados e MODULE_SIG=n no candidato não equivalem a aprovação de carga; hooks de segurança, serviços RKP, relocação de código e comportamento não foram validados. A0 aberto; A1 não iniciado. Próximo: tratar as duas lacunas e política completa, KMI/configuração pendentes e contêiner modificado, sem retomar frentes pausadas. Nenhuma ação no telefone ou autorização OEM inferida. Revisão automática do head exato e CI precedem o merge.
- Conferidos 1686 links locais Markdown do projeto, sem ausentes; documentação de dependências em tools excluída.

## 2026-11-02 — A0: helpers de pilha e modpost sobre os ELFs finais

- Continuação do PR #81, base `b900afc`, com [ensaio nativo e limites](docs/capture-a0-stack-versions-hzc2.md). Investiga os dois imports sem versão de s2mpb02_mfd, sem contornar MODVERSIONS ou mudar o conjunto proposto de módulos. README_Kernel/Platform relidos.
- Nos dois ELFs finais, cinco relocations globais indefinidas correspondem a ADRP/LDR do guard e BL de fail dentro de s2mpb02_irq_thread. Tipo/addend/opcode/intervalo de função verificados; offsets .text b6c/b70/bc4/bcc/bf0 iguais. GNU objdump sobre o candidato conferiu independentemente o percurso de canário/epílogo/chamada. Não é observação da IRQ em execução.
- modpost/file2alias/sumversion originais compilados sem patch no host; elfconfig gerado do ELF verificado e 178 offsets de devicetable gerados pelo Clang AArch64 fixado, com preâmbulo auxiliar de tipos documentado. Clang/libc++ verificados por hash antes de uso; biblioteca conferida pela cadeia de árvores/blobs Git fixados na recuperação. Não foi reconstituída a árvore inteira de toolchain ou feita preparação Kconfig.
- Reexecução sobre cópias dos módulos finais stock/candidato com o Module.symvers final: retorno 0 em ambos, 37 registros gerados contra 35 existentes, preservando todos os CRCs anteriores. Adições exatas __stack_chk_fail=0xf0fdf6cb e __stack_chk_guard=0x8f678b07; C gerado idêntico nos dois casos. Isso descarta exclusão deliberada desses helpers pelo modpost nesse ensaio, sem inserir os valores nos consumidores originais.
- Dois avisos de section mismatch no ensaio stock final, de cleanup_module.cfi_jt para exit e init_module.cfi_jt para init; candidato sem avisos. Diagnósticos normalizados publicados, sem ocultar nem atribuir esses avisos ao build original. O ensaio não compilou o C gerado ou carregou módulos.
- Fonte Makefile.modpost mostra .o -> .lto.o -> modpost -> .mod.c antes da linkedição final .o+.mod.o. Os intermediários originais não estão nos artefatos preservados recebidos. Não foi demonstrado que os imports surgem na segunda linkedição, nem uma causa de cache/CRC/otimização ou do build Samsung. Próximo ensaio dessa causa deve preservar objetos, versões e comandos em cada fronteira do mesmo build, sem repetir um kernel inteiro sem captura.
- Treze controles novos + 157 anteriores passaram (170 A0); baseline obrigatório 9/9 aprovado e CI inclui o novo conjunto. Dois relatórios nativos idênticos byte a byte em diretórios distintos; retorno 2 mantém A0 aberto. Fontes, imagens, artefatos, módulos e exports fixados por hash.
- As duas lacunas nos ELFs originais permanecem; a geração isolada não é um reparo nem aprovação de ABI, carga/CFI/RKP, KMI ou contêiner. Nenhuma ação no aparelho, avanço A1 ou decisão OEM. Revisão automática do head exato e CI continuam gates antes do merge.
- Conferidos 1697 links locais Markdown, sem ausentes; documentação de dependências em tools excluída.

## 2026-11-02 — A0: fronteira ThinLTO reproduzida e correção candidata

- Continuação do PR #82, base `2bb8d76`, com [ensaio por etapa](docs/capture-a0-module-stages-hzc2.md). Workspace restaurado e main sincronizada antes de desenvolver; README_Kernel/Platform relidos. Fonte e artefatos preservados recuperados por hash; três árvores de toolchain exatas verificadas antes de executar. Duas cópias temporárias extras na instalação Clang foram isoladas antes da aprovação da árvore.
- Alvo nativo de um único módulo, com configuração do PR #80 restaurada e inalterada: SHA 5e82e452e6a5bc008f191e971f0cc21cd97be5cad7965542403dedc67b45570a. Prepare/scripts/VDSOs passaram; não houve build de vmlinux. O modpost isolado lê explicitamente o Module.symvers final preservado, diferença declarada em relação ao build completo.
- Capturadas quatro fronteiras, após make terminar, com objetos IR/arquivo fino, scripts de CRC, .lto.o, .mod.c, .mod.o, .ko e .cmd. Cópias verificam estabilidade/tipo/tamanho e recusam links/FIFO/substituições. O leitor de ELF permite explicitamente symtab intermediária sem exigir metadados de módulo final; o padrão anterior continua exigindo ambos.
- Rota original: 34 imports relevantes no .lto.o, 35 versões geradas, 36 imports na final e os dois helpers sem versão. __this_module aparece no censo bruto e é ignorado pelo modpost. Comandos resolvidos mostram limite ThinLTO 5 na final e ausente na preliminar. A versão gerada não muda na linkedição final; a entrada que modpost recebeu não continha os helpers.
- Controle independente sobre o mesmo arquivo fino/script acrescenta somente -mllvm -import-instr-limit=5: os helpers surgem antes de modpost e o conjunto coincide com a preliminar alinhada. Isso isola o efeito do limite neste caso, sem atribuição a cache/CRC nem alegar o histórico do build Samsung.
- Patch candidato de uma linha passa KBUILD_LDFLAGS_MODULE à LTO preliminar. Conferência do Makefile antes/depois e patch publicado; sem remover LTO/CFI/stack protector/MODVERSIONS. Resultado isolado: 36 imports antes, 37 versões geradas/conservadas e zero lacunas/divergências. Os objetos IR de entrada e script de CRC não mudaram entre controles; imports/exports/dependências/licenças/namespaces/vermagic mantêm paridade com PR #80. Bytes da .text final iguais entre controles, sem prova de ELF inteiro ou runtime.
- Duas compilações novas em diretórios distintos reproduziram semanticamente os imports, contagens, CRCs e controle/patch. Não se exige identidade byte a byte de objetos/logs dependentes de caminhos. Dezesseis controles novos + 170 anteriores passaram (186 A0); baseline obrigatório 9/9 aprovado. CI inclui o novo conjunto.
- Runner completo recebeu --align-module-prelink, exige --compile, aplica somente o patch fixado e registra hashes; padrão preservado. A opção está integrada/testada, mas o build completo com o patch não foi executado nesta rodada. Próximo gate: executar esse perfil completo e comparar todos os módulos/CRCs antes de alterar a proposta de pacote.
- Intermediários preservados fora do Git: S21-HZC2-intermediarios-modpost-20261102.tar.gz, 2452332 bytes, SHA 95522de8d4c6296d7f67667dd1a0b8a6cae771077d315c585e8df78055489512, 79 payloads verificados mais manifesto. Inclui logs, snapshots, controle e referência; sem fonte/toolchains completos ou cache inteiro. Arquivos finos retêm referências de caminho, documentadas no README.
- Cobertura estrita fechada somente para o módulo isolado corrigido; conjunto stock não substituído. ABI/carga, build stock, KMI e contêiner continuam sem aprovação. A0 aberto, A1 não iniciado, nenhuma ação no aparelho ou decisão OEM. Revisão automática do head exato e CI precedem o merge.
- Conferidos 1707 links locais Markdown, sem ausentes; documentação de dependências em tools excluída.

## 2026-11-02 — A0: build completo alinhado e cobertura dos módulos recompilados

- Continuação do PR #83, base `9163742`, com [build e auditoria completos](docs/capture-a0-aligned-full-hzc2.md). README_Kernel/Platform relidos. Fonte, três árvores de toolchain e executáveis fixados conferidos antes da execução. Runner usado com --compile --trace-versions --align-module-prelink, incluindo os controles de perfil/TUI já estabelecidos.
- make vmlinux/modules terminou zero e produziu 276 módulos; configuração final inalterada no SHA 5e82e452e6a5bc008f191e971f0cc21cd97be5cad7965542403dedc67b45570a, com LTO/CFI/compat32/MODVERSIONS/stack protector preservados. Module.symvers b5aebd8e2db225b247a552f5e5a07a66042ed29e74ca3f348e94487227975139 continua byte a byte igual ao PR #80; 2763 requisitos stock cobertos, sem ausências/divergências/conflitos.
- Auditoria nova compara cada export real dos 276 com o Module.symvers final e liga .lto.o -> .mod.c -> __versions final. Zero imports acrescentados após modpost, zero imports sem versão, zero registros sem uso; todos os registros gerados foram conservados. O leitor inicialmente recusou três intermediários acima de 4096 seções (8245/6859/5199); suporte intermediário explícito agora limitado a 16384, com padrão final mantido em 4096 e os mesmos limites de arquivo/metadados.
- Conjunto selecionado de 274 recompilados: 13722 imports fortes, zero fracos, 1914 exports e 13996 versões; conjunto completo de 276: 13797 imports e 14073 versões. Ambos passam os checks modelados de fornecedores/CRCs/dependências/GPL/namespaces, sem bloqueios ou conflitos. Stock 274 preservado continua com duas versões ausentes permitidas com aviso pela fonte, sem convertê-las em cobertura estrita.
- Em comparação aos 276 do PR #80, imports, exports, dependências, licenças, namespaces e vermagic não mudaram nos campos comparados. Somente versões: s2mpb02_mfd acrescentou fail/guard com CRCs f0fdf6cb/8f678b07; dhd retirou __const_udelay=eae3dfd6 que não era usado pelo ELF final. Nenhum CRC presente alterado; nenhuma edição manual de registros.
- Nova proposta offline: kernel e 274 módulos recompilados desse mesmo build, com nomes/ordem modules.load e mapeamento source -> lib/modules registrados. input_booster_lkm/sec_debug_sched_info permanecem como dois adicionais preservados e auditados, fora da seleção. Não houve montagem/substituição de ramdisk, modules.dep ou contêiner.
- Auditoria repetida sem compilar na estrutura de artefatos preservados, com JSON idêntico byte a byte. GNU readelf 2.44 conferiu 277 cabeçalhos AArch64: vmlinux ET_DYN e 276 módulos ET_REL. vmlinux SHA 0355418bebc35257984558d234d61af4d6b71a312c8089b760fda7c1b3405eeb, entrada virtual ffffffc010080000; não executada. Doze controles novos + 186 anteriores passaram (198 A0); baseline obrigatório 9/9 e CI inclui o novo conjunto.
- Trace de CRC: 30 eventos, sem erro/limite, maior intervalo 1,8 s; os seis valores chegaram aos agregados, script LTO e exports finais. Vazios transitórios antes dos valores foram observados; a falha persistente antiga não se reproduziu e amostras podem omitir transições.
- Pacote de evidências final contém 2133 payloads verificados mais manifesto, incluindo vmlinux/276 módulos, todos os intermediários LTO/fontes de versões/metadados .mod.o e comandos/CRCs disponíveis, configuração, mapas, logs e fontes de evidência. Sem cache inteiro ou contêiner de flash. O primeiro tar foi recusado por uma cópia temporária extra de vmlinux; o final usa exclusivamente nomes do manifesto, sem alteração nos binários auditados. Identidade do pacote registrada na validação.
- Fechada a cobertura estática de versões do conjunto recompilado, sem aprovação de ABI/carga/CFI/RKP ou histórico do stock. A0 continua aberto para KMI, política runtime e contêiner; A1 não iniciado e nenhuma ação no aparelho ou decisão OEM. Revisão automática do head exato e CI precedem o merge.
- Conferidos 1716 links locais Markdown, sem ausentes; documentação de dependências em tools excluída.

## 2026-11-02 — A0: montador de geometria fixa e autenticação AVB de laboratório

- Continuação do PR #84, base ed262c4, com [montador e controles do contêiner](docs/capture-a0-container-hzc2.md). README_Kernel/Platform relidos. A conferência externa do tarball anterior permanece pendente; não foi convertida em pré-requisito ou em nova prova nesta rodada.
- Implementado substituidor de payloads inteiros de mesmo tamanho para boot/vendor_boot v3 no perfil SHA256_RSA4096 observado. Headers Android/AVB, geometria, padding, extensão opaca e rodapé permanecem iguais. Recusa crescimento, formatos/layouts/chaves não suportados, template com digest/assinatura inválida e mudanças em regiões externas aos payloads. Assinatura retornada pelo callback é verificada por RSA/PKCS#1 v1.5 antes de aceitar a saída.
- Ferramenta independente AOSP fixada em 25a14f7e3e6493a7f1a42aa9f78209d4dbe848e9 (android-15.0.0_r1), com avbtool.py e fixture upstream de chave de teste conferidos por tamanho/SHA antes de executar. Entradas raw stock conferidas pelos pins anteriores, após descompressão com verificação também dos lz4. O runner usa as mesmas cópias de bytes verificadas e exige saída nova, sem comandos de dispositivo.
- Controles sem mudanças de boot e vendor_boot são idênticos aos inputs completos. dtbo passou como referência de leitura, sem atribuir suporte de modificação ao novo montador. AOSP confirmou criptografia AVB com as chaves embutidas; isso não é confiança de chave pelo monitor Samsung.
- Uma mutação sintética de um byte no kernel/ramdisk de cada imagem separa as camadas: vbmeta original mantém sua assinatura, mas o digest diverge; atualizar somente o digest quebra a autenticação; reemitir digest/chave/autenticação com a fixture de laboratório produz hash e RSA válidos; novo tamper do payload é recusado. Onze verificações AOSP: cinco positivas, seis negativas esperadas, zero resultado inesperado. A chave de laboratório foi fornecida explicitamente nos controles assinados e difere da stock.
- Mesma chave/bytes assinados duas vezes produzem as mesmas imagens; duas execuções em diretórios distintos conservam hashes das oito variantes e resultados semânticos. Hashes dos logs podem mudar com o caminho e não são o critério de reprodução. Hashes da implementação estão no relatório. Dentro do vbmeta somente digest, chave e autenticação mudam; não se troca o algoritmo por NONE nem se habilitam flags de desativação.
- 29 controles novos com RSA real sobre fixtures sintéticas e sem rede, mais a família anterior, totalizam 227 A0 aprovados. Os 17 testes do leitor de chave reutilizado passaram; baseline obrigatório 9/9 aprovado. CI inclui o conjunto e instala OpenSSL explicitamente. Documentação/pins/relatórios publicados, sem firmware, chave ou imagens modificadas no Git.
- O payload alterado é somente controle de bytes e pode ser semanticamente inválido; não foi montada Image de boot nem vendor ramdisk real com os 274 módulos recompilados. SignerVer03 foi conservado, não regenerado/validado; vbmeta pai e política de aceitação não foram atualizados ou demonstrados. Resultado fecha somente o ensaio mecânico/criptográfico de laboratório com geometria fixa. Contêiner Samsung utilizável, KMI e política runtime mantêm A0 aberto; A1 não iniciado, sem decisão OEM ou ação no aparelho.
- Próximo trabalho em A0: dimensionar/montar os payloads reais do mesmo build e fechar a política de assinatura/aceitação da rota escolhida. Revisão automática do head exato e CI precedem o merge. Links locais conferidos sem ausentes, conforme validação.

## 2026-11-02 — A0: Image real e dois perfis de ramdisk confrontados com os slots stock

- Continuação do PR #85, base a773381, com [dimensionamento dos payloads reais](docs/capture-a0-payload-sizes-hzc2.md). README_Kernel/Platform relidos. Fonte Samsung e pacote alinhado fixados pelos hashes existentes; 275 membros selecionados (vmlinux + 274 módulos) conferidos contra a auditoria publicada. Não houve recompilação do kernel.
- Image gerada do vmlinux preservado pela receita original arch/arm64/boot/Makefile: objcopy -O binary -R .note -R .note.gnu.build-id -R .comment -S. GNU objcopy 2.44 registrado, sem atribuí-lo ao build Samsung original. Um leitor ELF independente mapeou as 29 seções alocadas/file-backed por LMA, omitiu BSS/seções removidas e produziu todos os bytes idênticos à saída nativa. LMA não foi tratado como endereço físico disponível.
- Image tem 29403648 bytes, SHA 9614f9a0ec8e83177ccb2010a585a128fd11f028cb46c417f2c1dbed2c2fd571, contra payload stock de 29469184: 65536 menor. Header declara extensão runtime 33910784, distinta do comprimento do arquivo; stock declara 33976320. Não foi alegada causa para a diferença de 64 KiB, nem implementada instrumentação/cápsula A1.
- Dois protótipos de ramdisk usam os 274 nomes/caminhos da seleção PR #84, conservando 296 entradas stock em ordem, headers newc exceto filesize e dados não substituídos (incluindo modules.load/modules.dep). Este último não foi regenerado. Os dois módulos adicionais do build ficam fora da seleção. Montagem em stream, gzip-9/mtime0/filename vazio e padding final newc512 nos candidatos, com releitura e verificação de todas as entradas por metadados/SHA. Limite de medição de 512 MiB explícito, sem relaxar o leitor normal de 128 MiB.
- Como preservados: módulos somam 404465432 bytes; CPIO 405670400 e gzip 103744124, 91726867 acima do payload stock de 12017257. O gzip sozinho excede os 67108864 bytes do arquivo vendor_boot stock; não se infere capacidade física da partição a partir desse arquivo.
- Controle INSTALL_MOD_STRIP=1 da fonte aplicado somente a cópias, usando --strip-debug. Nos 274, nome/imports/exports/CRCs/versões/dependências/licenças/namespaces/vermagic e bytes/atributos alocados permaneceram iguais. Soma dos módulos cai a 53191272; CPIO 54395904 e gzip 11774882, 242375 abaixo do payload stock. Isso não adota política de instalação nem aprova ABI/carga/CFI/RKP. Recompressão stock pelo mesmo gzip-9 dá 11882154, isolando 135103 bytes da diferença de compressor; o candidato com strip é 107272 menor que esse controle.
- Ambos os payloads do perfil com strip cabem em capacidade, mas têm comprimento diferente; o montador atual recusa também redução. Campos de comparação distinguem explicitamente not_larger_than_stock de current_fixed_size_packer_accepts. Nenhum padding, alteração de gzip para preenchimento, nova geometria ou contêiner de boot foi gerado/aprovado.
- Uma repetição foi recusada no strip-103: mali_kbase.ko local tinha 26214400 bytes/hash ffac0a4f..., contra 30998000/hash 5f9453ab... preservados. Origem da diferença não identificada; não é atribuída a compilação, cache ou kernel. Não houve relatório de sucesso dessa tentativa. Adicionada verificação da cópia antes de cada strip e de seu hash depois, com regressão para truncamento/alteração de mesmo tamanho. Execuções completas em diretórios novos repetiram Image, CPIO/gzip e hashes dos 274 módulos tratados; 275 cópias de entrada finais conferidas novamente.
- 24 controles novos + 227 anteriores = 251 A0 aprovados; baseline obrigatório 9/9 passou. CI inclui o novo conjunto. Relatórios registram implementação, receitas da fonte, versões/ferramentas, hashes por módulo e a tentativa recusada. Conferência externa dos 2133 payloads do pacote anterior não foi alegada; somente insumos desta medição na sessão do assistente.
- Próximo A0: validar adequação aos comprimentos exatos ou outra geometria e definir política de pacote/dependências; assinatura/aceitação Samsung, SignerVer03/vbmeta pai, KMI e política runtime continuam abertos. A1 não iniciado, nenhuma decisão OEM/ação no aparelho. Sem firmware, Image, módulos ou ramdisks no Git. Revisão automática do head exato e CI precedem o merge.

## 2026-11-03 — A0: prefixo truncado, destino relido e delta ARM64/PE decomposto

- Continuação do PR #86, base 0a5c9ec, com [auditoria da cópia e do delta da Image](docs/capture-a0-copy-image-delta-hzc2.md). README_Kernel/Platform relidos. O trabalho segue investigação de integridade/layout, sem decidir preenchimento, strip como política final ou geometria de boot.
- Tarball preservado d649de92...10015, 430051580 bytes, novamente conferido inteiro. Os 2133 payloads/1290269017 bytes correspondem ao manifesto, zero divergências; manifesto dc9fa041...ebcbf. Execução na sessão do assistente, sem alegar reprodução externa do usuário ou validade técnica do conteúdo.
- Módulo preservado mali_kbase.ko tem 30998000 bytes/SHA 5f9453ab...43062. O SHA dos primeiros 26214400 bytes (25 MiB) é exatamente ffac0a4f...129099, registrado na cópia recusada. A cauda ausente mede 4783600. Tabela de headers de seções em offset 30993072/tamanho 4928 fica toda fora do prefixo, explicando a recusa do parser. Um prefixo sintético declarado reproduziu file format not recognized no GNU strip 2.44; original mantido íntegro. Nenhuma recompilação foi realizada.
- A cópia defeituosa/log temporário anteriores não estavam disponíveis nesta sessão. Não há trilha de processo suficiente para atribuir o corte. Três novas cópias .ko/.bin/.copy mantiveram tamanho/hash, inclusive em checagens entre chamadas; isso não reproduz espontaneamente a falha, não identifica seu autor e não prova estabilidade futura. Nenhuma causa é atribuída ao compilador, pacote preservado, cache, ferramenta ou plataforma.
- O extrator anterior hasheava a origem durante a escrita. Agora copy_checked confere escrita/tamanho, faz flush/fsync, relê o destino por SHA e verifica identidade/tamanho/mtime/ctime. As 275 cópias selecionadas passaram. Dados voláteis e PID identificam somente o copiador atual; não são critérios de reprodução nem atribuição histórica. Testes injetam truncamento e corrupção de mesmo tamanho no destino apesar da origem correta. Checks de consumo antes/depois de strip são preservados e vmlinux é conferido antes/depois de objcopy. Releitura não impede mudanças futuras por outros agentes.
- Delta de 65536 foi decomposto por campos ARM64/PE e expressões da fonte. Headers têm 4096 em ambos. A região PE .text (composta, não a seção .text do ELF isolada) mede 27906048 no stock e 27840512 no candidato. PE .data tem os mesmos 1559040 bytes de arquivo e 6066176 virtuais, mas seu início recua de 27910144 a 27844608. Arquivo total recua de 29469184 a 29403648; runtime de 33976320 a 33910784. A cauda virtual sem bytes em arquivo permanece 4507136.
- As duas somas (arquivo e runtime) explicam os deltas separadamente. Não é simplesmente um trailer omitido: .data e os limites finais mudam de coordenada. Branch primário stext/entrada EFI recuam 65536; oito símbolos do ELF candidato conferem com os campos, fonte image.h/efi-header.S e limites. A Image mantém o SHA do PR #86 e coincide com mapeamento independente dos bytes file-backed. A origem produtora da redução pré-initdata (opção/objeto/função) continua desconhecida; nem proveniência completa stock nem execução do handoff foram demonstradas.
- 21 controles novos + 251 anteriores = 272 A0 aprovados; baseline obrigatório 9/9 passou. CI inclui o novo conjunto. A rodada verifica cópias e layout, sem recompor novamente os ramdisks ou alterar relatórios históricos. Fonte e imagens foram conferidas pelos pins; apenas código/relatórios textuais no Git.
- A0 permanece aberto para origem do corte, causa produtora do delta, política de pacote/dependências/comprimento, assinatura/aceitação Samsung/SignerVer03/vbmeta pai, KMI e política runtime. A1 não iniciado e nenhuma decisão OEM/operação no aparelho. Revisão automática do head exato e CI precedem o merge.

## 2026-11-03 — A0: hipóteses do corte e amplificação por alinhamento pré-init

- Continuação do PR #87, base b090537, conforme o handoff de duas investigações. README_Kernel/Platform relidos. Relatórios separados: [origem do corte](docs/capture-a0-copy-origin-hzc2.md) e [mecanismo da Image](docs/capture-a0-image-producer-hzc2.md). Somente investigação estática/offline; nenhuma decisão sobre preenchimento, strip como política final ou geometria.
- Busca fixa em 0a5c9ec/b090537: 311/315 scripts e workflows, zero constante/expressão de 25 MiB encontrada. Mais 42/45 documentos/registros A0 pesquisados; ocorrências são a evidência já registrada, sem log de escritor versionado. Corpo/hash dos extratores retidos. Ausência de limite nesse escopo não prova nada sobre ferramentas/condições externas não registradas.
- GNU cp 9.4 sem limite, shutil.copyfileobj e copy_checked concluíram o módulo de 30998000 bytes/hash 5f9453ab...43062. Filho com RLIMIT_FSIZE=26214400 e SIGXFSZ ignorado deixou exatamente o prefixo/hash ffac0a4f...129099 e retornou 1 com File too large. Controle sintético demonstra mecanismo compatível; não identifica ferramenta, limite ou erro do incidente histórico. RLIMIT atual ilimitado e gravações maiores excluem um teto ativo de 25 MiB somente nessas operações atuais; cota/estado histórico não medidos. Origem encerrada nesta rodada como não identificada; reabertura requer trilha/recorrência/material histórico novo.
- O novo runner verifica tarball, fonte e boot nos mesmos buffers imutáveis entregues aos parsers; quatro membros selecionados passam o manifesto. Não repete individualmente os 2133 payloads, os controles de extensão/prefixo ELF ou as coletas no aparelho. CP nativo lê memfd selado com os bytes conferidos; cada destino consumido é novamente lido/verificado como buffer. Essa disciplina não certifica os demais consumidores do pipeline nem estabilidade futura de caminhos.
- Leitor limitado do kallsyms Linux 5.4 relativo recupera 131783 símbolos stock e 131799 candidatos. Verifica os 256 tokens, ordem/alcance de offsets, todos os nomes/marcadores e limites contra ARM64/PE. Todos os 131799 registros candidatos coincidem com System.map preservado. Stock não tem ELF/mapa de link disponível: intervalos de símbolos não são sua tabela de seções, nem prova de proveniência completa do build.
- _etext/__start_rodata são iguais, 15532032. O fim anterior ao ALIGN é 26820608 no stock e 26796032 no candidato, delta -24576. Padding zero cai de 49152 a 8192, delta -40960. ALIGN(65536) produz __init_begin/stext 26869760/26804224: delta -65536. O intervalo init→initdata mantém comprimento 1040384; isso não afirma igualdade de bytes nem código principal idêntico. Fonte/config com DEBUG_ALIGN_RODATA desativado concordam com SEGMENT_ALIGN=SZ_64K em ambos, sem alegar troca da opção.
- Mecanismo de amplificação por alinhamento demonstrado; origem da diferença prévia (objeto/opção/função/ordem) não identificada. Image reproduzida pelo mapeador já validado das 29 seções file-backed do vmlinux preservado, mesmo SHA 9614f9a0...d571 do PR #86. Sem recompilar kernel ou repetir objcopy nativo/ramdisks. Não se infere trailer omitido ou seções ELF stock a partir da Image.
- 24 testes novos, 296 A0 aprovados; baseline obrigatório 9/9 passou. CI inclui o conjunto. Relatórios fixam hashes de insumos/implementação, tabelas e critérios de encerramento; espaço livre/caminhos de diagnóstico são voláteis. Índices/roadmap atualizados e links locais conferidos conforme validação. Nenhum firmware, Image, módulo ou ramdisk no Git.
- A0 segue aberto para atribuições pendentes, política de pacote/comprimento, assinatura/aceitação Samsung, SignerVer03/vbmeta pai, KMI e política runtime. A1 não iniciado; sem decisão OEM ou ação no aparelho. A ordem permanece causa do corte, causa produtora da Image e, depois, decisão de preenchimento/geometria; o encerramento limitado como não identificado não libera essa decisão. Revisão automática do head exato e CI precedem o merge.

## 2026-11-03 — A0: registro do plano de fases, gates e integridade transversal

- Registrado o [plano A0](docs/capture-a0-plano-hzc2.md) na branch codex/a0-plan-hzc2, a partir de origin/main 692f12d. Documento reconstruído a partir do conteúdo compartilhado no chat: o patch do outro ambiente não estava disponível aqui, portanto não se afirma identidade com seus bytes/hash ou aplicação daquele commit. Esta entrega documental permanece em branch/PR separado, sem integração em main, conforme o escopo informado.
- Cinco fases: atribuição dos 24576 bytes anteriores ao ALIGN; opções de empacotamento para decisão escrita do usuário; assinatura/aceitação Samsung; KMI/política runtime; revisão contínua de integridade. A Fase 5 é transversal desde a Fase 1. Preservada a diferença entre mecanismo de alinhamento demonstrado e causa produtora não identificada; os 40960 bytes de padding decorrem dos limites anteriores, não são uma segunda causa independente.
- Saída não identificada da Fase 1 é documental e preserva incerteza. O PR #88 fornece a base existente, sem exigir repetição sem alvo novo. Não autoriza adotar pacote; a Fase 2 apresenta opções e a escolha exige decisão escrita do usuário. Bloqueio de qualquer fase mantém o gate fechado, sem liberar A1. Decisão OEM e operação física também exigem decisão específica do usuário.
- Conferência externa do tarball continua pendente no ambiente do usuário; não foi convertida em reprodução independente por execução do assistente. Sem nova análise binária, compilação, política de strip, preenchimento, geometria ou coleta no aparelho. Nenhuma fase técnica foi executada por registrar o plano; A0 aberto e A1 não iniciado.
- Validação documental: diff sem erros de whitespace e links locais do novo plano/índice/worklog conferidos, sem ausentes. Nenhum código/workflow alterado; a CI existente não contém uma etapa de checagem de links. Testes/builds locais não repetidos por não haver mudança executável. Índice atualizado; roadmap e relatórios técnicos anteriores preservados.

## 2026-11-03 — A0: execução offline das fases e correção dos consumidores do dimensionamento

- Execução solicitada do [plano A0](docs/capture-a0-plano-hzc2.md), base e0aa2e1 do PR #89, em branch codex/a0-plan-execution. [Relatório por fase e opções](docs/capture-a0-execucao-hzc2.md). O PR #89 permanece aberto; esta continuação não integra main nem altera o escopo físico.
- Fase 1: adotada a modalidade de encerramento documental não identificada prevista no plano, com a evidência/hipóteses do PR #88. Não se repete a decomposição ou a busca histórica sem alvo novo. A causa dos 24576 bytes pré-ALIGN continua desconhecida; os 40960 de padding são consequência dos limites anteriores, não outra causa independente. Esse registro não aprova pacote.
- Fase 2: três opções concretas, sem adoção. A exige justificar +65536 na Image e +242375 no gzip com strip; padding semântico não demonstrado. B usa comprimentos naturais e perfil strip-debug: ramdisk boot recua 65536 e DTB vendor recua 241664, por alinhamento de 4096. O corpo vendor termina em 12173312, dentro do arquivo stock de 67108864, sem prova de capacidade física. C sem strip projeta corpo vendor de 104144896, acima desse arquivo. Extensão opaca/vbmeta/footer da geometria proposta não definidos; montador atual não suporta B/C. Recomendada somente a pesquisa de laboratório de B, sujeita à escolha escrita do usuário, sem adotar strip/geometria.
- Fase 3: boot/vendor_boot raw novamente conferidos nos mesmos buffers pelos pins; hash descriptors e RSA com a chave embutida passaram. Blob público compartilhado SHA d185cb2f...54e6. Marcadores SignerVer03 +16/+0 nas regiões opacas não constituem assinatura validada. Vbmeta pai não foi insumo desta execução; confiança/rollback/aceitação de pacote modificado continuam bloqueados, sem equiparar chave de laboratório a confiança Samsung.
- Fase 4: proposta mantém kernel e 274 módulos do mesmo build alinhado, exclui os dois adicionais e exige revisar dependências do pacote final, sem force-load/CRC manual ou relaxar CFI/RKP/namespaces. Na fonte fixa, conferidas as chamadas cfi_init/cfi_module_add e UH/RKP PXN_SET/PXN_CLEAR, com linhas/hashes no relatório. Isso é presença de hooks, sem execução runtime. Dez origens de lista e dois inputs ausentes continuam bloqueados; não atribuídos por suposição.
- Fase 5: corrigido check_capture_a0_sizes.py para processar tarball/fonte/stock dos buffers verificados; objcopy e os 274 strip recebem memfd selado, em vez de reabrir o caminho original após hash. O mapeador usa o mesmo buffer vmlinux. Cada substituição no CPIO é conferida antes de emissão; HashingWriter vincula o gzip emitido ao buffer relido/validado, usado no replay. Não se certificam outros runners ou a estabilidade futura de caminhos.
- Repetição nativa completa com GNU binutils 2.44: 275 entradas seladas, 275 cópias relidas, 274 metadados/bytes alocados preservados. Image 29403648/SHA 9614f9a0...d571; gzip sem strip 103744124/SHA 5a2adf2e...f374; gzip strip-debug 11774882/SHA 7bc62305...bcd9. Todos os hashes/metadados repetem as medições do PR #86. Sem recompilar kernel, padding, nova geometria ou contêiner. As cópias strip continuam perfis de medição, não política adotada. Não repetida a verificação individual dos 2133 payloads; conferência externa do usuário ainda pendente.
- 16 controles novos, 312 A0 aprovados e baseline obrigatório 9/9 passou. Testes cobrem troca de caminho após verificação, escrita/truncamento do descritor selado, gzip alterado com conteúdo descomprimido igual, recusa de substituição antes de emissão, snapshots do tar e saltos por alinhamento. CI inclui o conjunto; índices/roadmap/README atualizados. Links e diffs conferidos conforme validação. Somente código/relatórios textuais no Git.
- A0 aberto; Fase 2 aguarda decisão escrita do usuário, Fases 3/4 bloqueadas e Fase 5 contínua com lacunas fora do runner tratado. Bloqueio registrado não libera A1. Nenhuma decisão OEM, ação no aparelho ou merge nesta execução. Continuação entregue em PR dependente da branch do plano, sem modificar main.

- Durante a execução, duas repetições foram recusadas antes do strip em dhd.ko: a primeira cópia tinha 36700160 bytes (35 MiB), contra íntegro validado de 51582680; SHA 109a6941...dfd5 coincide exatamente com o prefixo, cauda ausente 14882520. A segunda tinha 17825792 bytes (17 MiB), também prefixo exato, SHA fcbd7c7a...fea7d. Tabela ELF de 3264 bytes em 51579416 fica fora. A cópia real e metadados foram preservados em bundle de 10303135 bytes/SHA 4916f6f8...3202, fora do Git, com identidade no JSON do incidente. /proc não mostrou escritor na consulta posterior; fanotify EPERM/capacidades zero; log inotify incompleto não identifica autor. Não se atribui causa nem se equipara ao corte histórico mali de 25 MiB.
- A solução de disponibilidade/integridade foi reforçada: criar os snapshots selados diretamente dos buffers conferidos durante extração, mantê-los para objcopy/strip e ramdisks e fechar os descritores ao concluir/recusar. Os caminhos das cópias intermediárias não voltam a ser consumidos. Regressões truncam esses caminhos depois da extração e exigem consumo do snapshot correto; isso não repara caminhos nem resolve a atribuição do escritor.

- Controle adicional delimitou uma condição de reprodução nesta sessão: duas gravações .ko, cada uma inicialmente integral, viraram prefixos de 35 MiB durante sobreposição com outra chamada exec_command cujo código só gravava uma nota não relacionada. Dois controles .ko seriados e um .bin sobreposto/um .bin seriado permaneceram integrais. Métodos/comandos/tempos/hashes preservados no JSON. A amostra não identifica escritor/mecanismo, regra universal de extensão ou causa histórica mali; também não atribui o delta da Image. A recusa de 17 MiB foi a do ensaio inotify. Snapshots selados criados na extração concluíram a execução inteira com todos os hashes anteriores e sem reconsumir os caminhos intermediários.


## 2026-11-04 — A0: variante B offline, fontes fixadas e controles pareados

- Continuação em codex/a0-b-natural-offline, base 0261215 do PR #90. O usuário delegou a escolha: "Faca do jeito que for melhor prossiga". Escolhida B para protótipo offline: payloads naturais, 274 módulos strip-debug do mesmo build e arquivos de 67108864 bytes. Instalação, OEM e A1 não autorizados. PRs #89/#90 mantidos abertos, main preservada. [Relatório](docs/capture-a0-natural-b-hzc2.md).
- Novo montador de geometria interna, separado do montador antigo de tamanho exato. Conserva bytes opacos, campos Android não relacionados ao tamanho e header VBMeta; atualiza coordenadas de footer/descriptor, digest, chave e autenticação de laboratório. Padding de páginas/contêiner é contabilizado, sem prolongar artificialmente Image ou gzip. Todo o mapa antes/depois fica em JSON.
- Repetida a preparação nativa do tarball preservado/fonte Samsung: 275 entradas seladas, Image e dois perfis gzip com hashes idênticos ao PR #86; nenhum build C novo. Conferidos os 274 módulos strip-debug e presença dos nomes de dependência declarados no pacote final. Não regenerado modules.dep, sem validar ordem/carga runtime ou ABI.
- Reconstruções stock byte a byte e dez controles independentes via API Avb.verify_image fixada passaram. Adaptador muda apenas resolução ImageHandler para memfd selado e herança do descritor da fixture em OpenSSL; não se afirma execução da CLI upstream sem adaptação. Assinatura antiga, hash-only e payload adulterado são recusados. Repetição com mesmos bytes/chave produz imagens iguais.
- boot.img: 67108864 bytes, SHA ca760185024c4492745413189c28639aa841decbc3bed3cc827c6dbe31c2daf0. vendor_boot.img: 67108864, SHA 5efffbccc3ecbe616de9e6089cfb5600963189ecf41c27723020001980df4602. Extensões completas de 4096 bytes preservadas; coberturas assinadas de 800/784. Footer fica no mesmo EOF, sem inferir capacidade física.
- avb_vbmeta_image.h e três headers correlatos foram baixados do commit AOSP 25a14f7e3e6493a7f1a42aa9f78209d4dbe848e9, android-15.0.0_r1. Tamanhos/SHA256/Git blobs/linhas testemunhas registrados. O blob f9cbac447d0941429d813ca0aadef4401e7ec8d7 confere com a referência main/master citada no chat. VERY IMPORTANT em 266, chave conhecida em 268–270 e rollback em 275–280, nas linhas brutas.
- Vbmeta pai não fornecido, não atualizado e não presumido não afetado. Hash descriptor direto requer novo digest/autenticação; delegação pode dispensar mudança somente mantendo a chave/condições esperadas. A chave de laboratório difere da stock. SignerVer03 não regenerado/validado; confiança e aceitação Samsung continuam bloqueadas.
- Segundo o relato da sessão, pré-registro commitado localmente em 07a10d3 antes do primeiro caso e execução do código local 78e4d86. Ambos existem somente no histórico local preservado: a anterioridade não é verificável no remoto, onde plano e resultados foram publicados juntos em 681f174. Os casos são resultados observados, sem confirmação prospectiva de previsões. Matriz de 30 casos, cinco condições x duas extensões x três repetições, ordem Random(210090). Mesmo diretório/nome-base, objetos novos, blocos 1 MiB/60 ms, verificação tardia após sete segundos. Trinta hashes imediatos e tardios integrais; zero fase perdida, janela inotify incompleta ou overflow. strace recusado por PTRACE_TRACEME/SETOPTIONS EPERM; controles extras condicionados ao ptrace não executados.
- Não recorrência nesta matriz, sem refutar o PR #90, identificar escritor ou atribuir Mali de 25 MiB. As chamadas exec_command sobrepostas foram orquestradas numa mesma execução functions.exec; não se recompõe todo estado histórico da sessão. Inotify não atribui PID. Eventos, identidades e tempos originais dos JSON Python retidos no relatório, sem arredondar os timestamps de stat pelo JavaScript.
- 34 testes novos, 346 A0 aprovados; baseline R10 obrigatório 9/9 aprovado. CI inclui os dois conjuntos novos. Código/relatórios textuais no Git; pacote de protótipos fora do Git, com manifesto e hashes verificados no mesmo buffer. Conferência externa do tarball preservado continua pendente; esta execução do assistente não altera essa classificação.
- A escolha de protótipo da Fase 2 foi executada no alcance offline; não aprova instalação ou fecha gates de aceitação. A0 aberto para SignerVer03, pai/confiança/aceitação Samsung, KMI e política runtime. A1 não iniciado; sem operação no aparelho, nova decisão OEM ou merge de PR nesta rodada.


## 2026-11-03 (Campo Grande) — A0: corrigir a verificabilidade do pré-registro

- A revisão do usuário identificou corretamente que 07a10d3/78e4d86 não estavam publicados. Ambos existem localmente e em sequência de pais, mas a publicação pela integração condensou a árvore em 681f174. O GitHub retorna No commit found para os dois hashes completos. Nem datas de commits locais nem uma publicação posterior provam independentemente a ordem histórica entre plano e ensaios.
- Corrigidos README/índice/roadmap, documento B e JSONs para classificar o pré-registro como não verificável no remoto. registered_before_first_trial passa a null, com o true original preservado como declaração da sessão. O plano original continua acessível em 681f174 com SHA c68b3ddf...de9a23; os hashes do registro corrigido são separados dos da entrada original. A nova evidência de proveniência fixa os IDs completos e o alcance da verificação.
- Os 30 casos permanecem resultados observados; não são classificados como confirmação prospectiva de previsões. Nenhum caso, evento, timestamp, método, resultado, imagem ou bundle foi alterado ou reexecutado. A contagem segue 30 hashes imediatos/tardios integrais, com as mesmas limitações de inotify e ptrace.
- PR #91 confirmado aberto. No head anterior 681f174, CI R10 baseline success e revisão automática completed sem achados/pendências. Esses estados não são automaticamente atribuídos ao head da correção. Main e PRs anteriores permanecem fora desta alteração.
- Validação desta correção: parsing JSON, igualdade exata dos casos e métodos contra 681f174, conferência dos hashes referenciados, links locais e diff. Sem alteração executável ou de binários, os testes locais/ensaios anteriores não foram repetidos; o novo head terá suas próprias verificações remotas. A0 aberto, A1 não iniciado, sem decisão OEM ou ação no aparelho.


## 2026-11-04 (Campo Grande) — A0: completar a comparação stock/B com o pai candidato

- Pedido do usuário: executar o teste completo, incluindo os dois controles stock que faltavam ao relato parcial, e registrar no PR #91. Continuação da branch codex/a0-b-natural-offline a partir de 443a8a6. PRs #89/#90 e main fora desta alteração, sem merge. [Relatório](docs/capture-a0-parent-hzc2.md).
- Recuperados os dois LZ4 stock e o bundle B preservado. Conferidos buffers comprimidos, raw, manifesto e quatro payloads B contra os pins já publicados. Recuperado o BL HZC2: 10936433 bytes, SHA 5b48c27798b103ec906112fc4baad1aacd8d39c970dae6c478d3bd559e2cf31f; dele selecionado vbmeta.img.lz4 de 3793 bytes. Raw: 10128 bytes, SHA cd86d91b22e4e273abb65189cadea1c6d76683822e4fefa0c5407110462917ea. Hash identifica o tar; trailer MD5 não validado como proveniência/assinatura Samsung.
- Censo completo do pai: 7 hashes diretos, 4 chains, 6 properties e 4 cmdlines. Boot e vendor_boot são hashes diretos, não delegações. Os outros cinco conteúdos e as quatro cadeias não foram verificados integralmente; properties/cmdlines apenas contabilizados, sem semântica avaliada.
- Cálculo exato SHA256(salt || image[0:image_size]) com campos do pai, por hashlib e OpenSSL. Boot: image_size 30180128, stock = esperado 49151546375204f3e857954d061f4d341bfc2a6e0cafeb392c796b2ff60f2ffd, B = f20fd9a142ea9ec7941fbaa234bccf8481698ac0cc92c602c13eb485e841603d. Vendor_boot: 12415760, stock = esperado ef3455e744fcc1ac8b53fc57bfe1751e9dd04afc02093db5960fb24fb5524526, B = a4ac34a4d7ced228a017b73118a5162bc53d7a0043b3485e6876b116934a9b9a. Stock 2/2 PASS, B 0/2 neste pai inalterado; os dois métodos concordam nas quatro operações.
- SHA256_RSA4096 do pai verificada por Python e OpenSSL, com a chave embutida. Blob público SHA d185cb2fb075fdc3b128836be117bd44851aabacce2ebffd285cf4e2b3aa54e6, byte a byte igual ao dos dois filhos stock; os filhos B usam a fixture de laboratório. Estrutura AVB de 9344 bytes e cauda opaca de 784 começando SignerVer03: apenas estrutura autenticada pela RSA AVB, cauda não validada.
- A divergência de B deixa de ser um teste sem controle positivo: o candidato é coerente com esses dois arquivos stock. Isso não prova os bytes instalados, consumo no boot ou confiança no aparelho. PIT/by-name já transcritos fornecem nomes, não essa prova. Alterar os descriptors desse pai invalidaria sua autenticação atual; chave de laboratório não demonstra aceitação Samsung. Nenhuma atualização do pai foi produzida.
- Novo parser/runner com pins, arquivos regulares sem seguir symlink, seleção de tar sem extrair no disco, recusa de duplicatas/caminhos ambíguos, LZ4 limitado e conferência da saída; processamento do mesmo buffer verificado. Digest nativo via stdin, chave pública/assinatura em memfds selados. O runner recusa falta ou divergência dos controles stock. O histórico e o bundle B original não foram alterados; a frase pai não fornecido continua como estado da montagem original, com esta continuação ligada na documentação atual.
- 32 testes novos, incluindo RSA real e integração sintética com pins; família A0 378/378 e baseline obrigatório R10 9/9 aprovados. Nova suíte incluída no CI, liblz4-1 explicitada como dependência. Relatórios/pins/validação textuais no Git; nenhum firmware ou binário acrescentado. CI/revisão do head anterior não são atribuídos ao novo head.
- A0 continua aberto para identidade/uso do pai instalado, confiança/aceitação Samsung, SignerVer03, KMI e política runtime. A1 não iniciado, sem nova decisão OEM, ação no aparelho ou repetição das coletas negadas. Conferência externa dos bytes permanece pendente; esta é execução do assistente, não verificação externa independente.


## 2026-11-04 (Campo Grande) — A0: caminho estático de leitura do vbmeta e fallback

- Continuação offline a partir de 09b1b4d no PR #91. O usuário propôs analisar callbacks/fallbacks para ligar o pai candidato ao aparelho. Mantida validação offline adicional, sem merge do PR #91 nem dos anteriores, main preservada. Conferência externa continua pendente. [Relatório](docs/lk-vbmeta-load-hzc2.md).
- BL HZC2 conferido pelos pins anteriores; sboot.bin.lz4 de 1963522 bytes, SHA 7d07b1d85b746c073c51278a5102ff4edd8fd73a4e9fcadceb1f269ede000bd1. Descompressão limitada e raw novamente conferido: 4194304 bytes, SHA a11c3da07011384415cc07f2b9c2c582ea608b286389a5fbd4bad5965fc87a91. Nenhum firmware Samsung foi executado.
- Novo extrator confere 971 palavras GNU, 184 destinos relativos, 102 operandos e 10 literais; entrada nativa é memfd selado do mesmo buffer identificado e analisado. Dois relatórios reproduzidos byte a byte. Código/relatórios textuais no Git, binários fora dele.
- Caller selecionado passa objeto de suffix em 0x28ef80, cujo byte no arquivo é NUL. Wrapper entrega esse argumento ao slot; caminho normal com bit2 limpo escolhe vbmeta e chama 0x122498. Instalador 0x180de8 vincula read +24 a 0x180448 e tamanho +88 a 0x17fcb8; cargas/BLRs e chamada direta de tamanho conferidas pelos encodings.
- Callback copia o nome, normaliza ASCII para maiúsculas e consulta 0x14a1b0. Tabela relativa 0xcd36b8: count u32+4, nomes +0x40+i*0x84 e registro retornado +0x1c+i*0x84. Conteúdo ativo da tabela não está demonstrado. Pedido raiz nominal: offset 0, 65536 bytes. Fórmulas de tamanho/endereço têm unidades de 512 neste callback, sem converter por suposição a transcrição PIT.
- No gate 0x122b10..0x122b30, status 3 da leitura, prefixo vbmeta igual, flag bit2 limpo e chain location zero selecionam o ramo 0x123030. Este escolhe boot e recursa; boot usa footer de 64 bytes em offset -64 e offset/tamanho de metadados decodificados, limitados a 65536. Não é condição de falha de RSA/header, nem prova de aceitação de imagem sem assinatura. Outros modos/entradas indiretas não são censados globalmente.
- VBMETA_SAMSUNG/SYSTEM existem no arquivo, mas os corpos selecionados de leitura/tamanho não trocam automaticamente o nome por eles. O pedido de chave ao monitor com rótulo vbmeta é operação separada, sem demonstrar qual arquivo forneceu os metadados ou a chave ativa.
- Chamadas de 0x11b258 usam dispatcher indireto em device+168. Retornos das leituras não são testados nos trechos selecionados antes das cópias e de out_num_read=comprimento solicitado/W0=0, sob retorno normal/preservação dos callees. Portanto não se transforma retorno nominal em prova de leitura física bem-sucedida. Lookup nulo retorna 3; alocação nula retorna 1.
- 25 testes novos de binding, destinos, predicado, nomes, selos/recusas e timeout; 48 regressões AVB: 73 testes de host aprovados. Baseline obrigatório 9/9 aprovado. Suíte nova incluída no CI. Os 378 testes A0 anteriores são uma contagem separada, sem apresentá-los como reexecução nesta rodada.
- Correspondência de nome/rota com VBMETA do PIT/by-name transcritos é evidência estática parcial. Faltam conteúdo ativo, bytes instalados e vínculo de consumo naquele boot; um dump de partição isolado identificaria conteúdo num instante, sem provar consumo. Sem evidência confiável existente ou medição autenticada equivalente, essa atribuição fica não demonstrada, com critério de parada; não se abre busca indefinida por strings/SMC. A0 segue aberto para identidade/uso, confiança/aceitação Samsung, SignerVer03, KMI/política runtime e causa produtora do delta da Image. A1 não iniciado; nenhuma decisão OEM ou ação no aparelho.


## 2026-11-05 — A0: dependências declaradas e arquivos de carga

Após integrar #89–#91, acrescentado verificador de ordem/fechamento do conjunto de módulos. O inventário fixado tem 274 módulos e 569 arestas declaradas, sem dependências ausentes ou ciclos. A ordem produzida é uma proposta determinística, não substitui modules.load. O modo opcional lê vendor_boot stock conferido em um buffer e compara os módulos ao inventário antes de verificar modules.dep e sequência literal. Nenhum insumo privado está disponível neste ambiente; esse modo não foi executado com stock real. Dezesseis controles novos passaram, incluindo fixture real do inventário, ciclos, nomes normalizados, targets ausentes e distinção entre ordem literal e comportamento modprobe. Nenhuma carga runtime, pacote alterado ou ação física; A0 permanece aberto.

Validação final: 394 testes A0 aprovados e baseline R10 9/9. O teste de integração novo percorre o modo vendor_boot com contêiner sintético e recusa a truncagem do arquivo antes de consumir o ramdisk; isso não é uma execução dos insumos stock privados.


## 2026-11-05 — A0: vendor_boot stock enviado e arquivos de carga reais

LZ4/raw enviados conferidos contra os pins HZC2. Metadados dos 274 módulos iguais ao inventário fixado. Duas execuções do verificador de carga produziram JSONs idênticos, exit 0: 569 dependências declaradas, 3654 arestas no arquivo modules.dep, sem ausências/ciclos; modules.load pede os 274 módulos. Existem 151 arestas fora da ordem literal, sem alegação de falha runtime. Uma travessia de resolução offline ordenou os 274 arquivos respeitando todas as arestas; modelo não atribuído ao loader real. O único rc/sh do CPIO não referencia os comandos de carga procurados; o ramdisk não contém executável init/modprobe identificado pelo nome. Loader userspace segue pendente e boot stock ainda não está neste ambiente. Dezesseis testes existentes passaram; nenhum build repetido ou operação física. Relatório textual e guia versionados, binários fora do Git.


## 2026-11-05 — A0: init stock e resolução de dependências

Boot LZ4/raw enviados coincidem com os pins HZC2. Init de 1502328 bytes identificado por hash; mini-debug XZ recupera os símbolos originais. Verificador reproduzível fornece buffers selados ao nm/GNU, confere onze calls diretos, cinco palavras e cinco literais. FirstStageMain → LoadKernelModules → LoadListedModules → LoadWithAliases → InsmodWithDeps; consulta de dependências e chamada recursiva precedem Insmod. O laço selecionado percorre strings em ordem reversa. Syscall observado com W0=273 e flags zero. Duas execuções produziram JSON idêntico. O modelo DFS anterior não é equiparado à ordem Samsung. Nove testes novos passaram; binários permanecem fora do Git. Identificação estática do loader fechada nessa rota, sem execução, ABI, CFI/RKP, aceitação Samsung ou A0 concluído.

Validação adicional desta rodada: 394 testes A0 existentes e baseline R10 9/9 aprovados, além dos nove controles novos executados separadamente.


## 2026-11-05 — A0: referência libmodprobe executada no host

Referência AOSP system/core 6072de17 fixada por revisão e hashes, sem vendoring das fontes. Resolvedor original compilado com includes/adaptadores declarados e backend sem syscalls de carga. Controles stock conferidos: 1652 aliases, 26 linhas/45 alvos de softdeps, 274 roots e 3654 arestas. Caso positivo: 274 únicos, 276 tentativas (duas equivalentes a EEXIST), todas as arestas antes dos consumidores. dss injetado falha com zero inserções; exynos_acme falha com 209 inserções/216 tentativas e resultado global recusado. Corrigida a primeira versão do backend, que contava tentativas repetidas como módulos novos: o ramo EEXIST da referência não incrementa o contador. Softdep memory_group_manager não tem chave/arquivo no conjunto, sem inferência de recurso built-in ou GPU funcional. Duas execuções finais produziram relatório idêntico; nove testes de adaptação/trace passaram. Nenhum init Samsung, módulo ou aparelho executado; equivalência binária e runtime seguem abertos.

Validação adicional local: 394 testes A0 existentes, nove controles do init
stock e baseline R10 9/9 aprovados. Os nove testes de replay são separados
dessas contagens.

## 2026-11-23 — A0: comparação HZC2 com MonsterROM Stability 1.2

[Resultados e reprodução](docs/a0-monsterrom-hzc2.md). Comparados os arquivos originais com o pacote alinhado e o protótipo B fixados. Cabeçalho difere só no tamanho do ramdisk. Dois pares de módulos têm .text idêntico e IKCONFIG coincide com .config. Baseline R10 9/9. A0 aberto.

## 2026-11-24 — A0: módulos carregados no HZC2 original

O [comparativo](docs/a0-monsterrom-hzc2.md) registra as duas linhas de
LSMOD do bugreport fixado, a atribuição das mensagens de recovery ao HZA6
e a comparação simbólica das 331 e 893 relocações dos dois pares de módulos.
Os 274 nomes de modules.load constam entre os 276 módulos listados no aparelho.
A execução do candidato continua pendente.

## 2026-11-24 — A0: origem dos dois módulos em vendor

[Análise e hashes](docs/a0-vendor-modules-hzc2.md). A imagem HZC2 XEO
contém os dois arquivos, a lista separada e os pedidos de carga em early-init
e após boot_completed. A captura ZTO lista ambos e seus quatro provedores.
Os 70 símbolos distintos têm CRC correspondente no build alinhado. Mantida
a seleção de 274 módulos do ramdisk.

## 2026-11-24 — A0: identidade do kernel na captura

[Comparação e reprodução](docs/a0-runtime-identity-hzc2.md). O banner do
bugreport real coincide com a Image stock. O leitor compara banner e
inventário no mesmo membro dumpstate. Os GNU build IDs das duas Images
foram localizados pelos símbolos das notas e o de B também no vmlinux.
A0 permanece sem captura de execução.

## 2026-11-25 — s21xnu (XNU no S21+) frente ao p3s

[Análise](docs/xnu-s21xnu-p3s.md). Avaliados o port MonsterROM A17 (prova de
kernel/vendor_boot próprios no HZC2 com bootloader desbloqueado) e o
s21xnu `a128f07` (XNU iOS 16 no S21+ t2s, tela inicial relatada em 31/10,
carga por kexec a partir de Linux 7.3). Novo verificador compila base e
overlays r17 do FlopKernel `dc17ad0` e compara os recursos fixados pelo
s21xnu: 21 iguais (touch, S2DOS05, MAX77705, teclas, GIC, Mali, UFS, MPIDR,
janela XNU sem reservas fixas) e 5 diferentes (painel 1440x3200, modos,
firmware touch, Wi-Fi BCM4389 Gen2). JSON idêntico em duas execuções.
`bootloader_fb` 0x1194000 do LK = 1440×3200×4. Patch para o s21xnu com
perfis `p3s` e `p3s-window` no shim/ADT; verificador de host 20/20, t2s
byte a byte igual ao original. XNU não compilado. Corrigido `parse_fdt.py`
(tokens trocados, versão, células). 11 testes novos, incluídos no CI;
baseline R10 9/9. Carga no p3s continua dependente do desbloqueio OEM;
nenhuma ação no aparelho.

## 2026-11-26 — s21xnu: carga direta pelo S-Boot

[Análise](docs/xnu-s21xnu-p3s.md#carga-direta-pelo-s-boot-2611). Cruzado o
contrato de entrada do shim `a128f07` com o modelo LK HZC2 deste repo
(Image em 0x80080000+KASLR, initrd vendor+boot em 0x84080000 com células
u32, X0=0x8b080000, EL1). Achado: o ramdisk vendor stock (12.017.257 bytes)
faz o ramdisk de boot começar em 0x84bf5e69; o shim exige header SWEETXNU
alinhado a 8 (`copy64` com MMU desligada), então são necessários 7 bytes de
padding. Novo `mk_sboot_bootimg.py` monta boot.img v3 (payload ou sonda) a
partir dos headers stock e recusa violações do mapa LK; 10 testes. Novo
`qemu/run_handoff.py` reproduz o salto do LK no QEMU virt com o shim p3s e
um kernel falso: 57/57 em KASLR 0/0x8000/0x1f8000, controle sem padding não
executa, boot.img idêntico em duas execuções. CI busca o s21xnu fixado e
roda perfil + handoff. Sem stock boot/vendor_boot reais neste ambiente;
nada no aparelho.

## 2026-11-26 — s21xnu: toque no p3s (patch XNU 0146)

[Análise](docs/xnu-s21xnu-p3s.md#toque-no-p3s-patch-xnu-0146-2611).
Reproduzido o laço de patches do darwin-xnu-build `663906528d1c` sobre
xnu-8796.141.3 sem executar os `*.sh` do s21xnu: 110 aplicados, 27 pulados
(variantes Redmi, 0030 escrita UFS e dependências de scripts). O
`sweet_touch.c` final é o do 0094 (sec_ts S21). Patch 0146 troca a fórmula
fixa 1080/2400 por `ts_panel_map` com boot-args `touch_panel_w/h`: S21+
idêntico em 4096×4 casos, p3s-window mapeado para a janela. Verificador
16/16, determinístico, incluído no CI. XNU não compilado (runner macOS).
Revisão automática Codex dos PRs #100/#101 falhou por limite de uso; merges
aguardam revisão.

## 2026-11-26 — s21xnu: tela cheia no p3s (patch XNU 0147) e revisão do 0146

[Análise](docs/xnu-s21xnu-p3s.md#toque-e-tela-no-p3s-patches-xnu-0146-e-0147-2611).
No painel 1440x3200, o SweetFramebuffer apresentava o tamanho nativo (sem
layout UIKit) e o HID fixava 1080x2400. 0147 centra o iPhone X 1125x2436
com bordas (offsets -157/-382) e tira a geometria do HID do console. 0146
passou a limitar o toque à vista do console em vez de 1079/2399.
Verificador 28/28 com S21+ idêntico em todos os valores, ida e volta
tela→toque→HID no p3s e duas mutações detectadas; determinístico.
Revisões Codex de #100–#102 seguem bloqueadas por limite de uso; sem merge.

## 2026-11-26 — s21xnu: rodapé AVB de laboratório para o boot.img do shim

[Análise](docs/xnu-s21xnu-p3s.md#rodapé-avb-de-laboratório-2611). O port
MonsterROM (`ba99fed`) assina o boot com chave de teste no HZC2
desbloqueado. `avb_lab.py` transplanta o vbmeta do boot stock para o corpo
do shim (vbmeta após o corpo, AVBf no fim, image_size/digest/chave/assinatura
refeitos), reaproveitando as checagens de `capture_a0_container.py`;
`mk_sboot_bootimg.py --avb-lab-key`. 6 controles com RSA real no CI. Sem
avbtool aqui (googlesource bloqueado). Tentativa de acionar `@codex review`
nos PRs foi negada pelas permissões da sessão; merges seguem pendentes.

## 2026-11-26 — s21xnu: alternância Android ↔ XNU pela BOOT

[Análise](docs/xnu-s21xnu-p3s.md#alternar-android-e-s21xnu-sem-odin-2611).
Lido o DualbootHelper `aec1ea2`: reparticiona, renomeia GPT de partições de
sistema e troca boot/recovery/dtb/dtbo por `dd`; não trata vendor_boot.
`s21xnu-switch.sh` aproveita só o `dd` na BOOT, com backup em /cache,
SHA256SUMS, verificação por releitura e recusa de conteúdo desconhecido;
volta pelo TWRP. Revisão Codex do #104: `to-android` não pode depender da
imagem do shim; corrigido (só o backup stock é exigido). 16 testes
(dash/bash) no CI. Não executado em Android/TWRP.

## 2026-11-26 — s21xnu: sonda que fotografa o handoff

[Análise](docs/xnu-s21xnu-p3s.md#sonda-que-fotografa-o-handoff-2611). Patch
0002 para o shim acrescenta ENTRY (EL, x0), IMAGE (endereço/tamanho), INITRD
(/chosen) e FB à tela do loader, mantida por ~25 s. `probe_screenshot.py`
roda a sonda no QEMU pelo handoff modelado (KASLR 0x8000) e copia o
framebuffer: el=1, x0=8B080000, Image em 80088000, initrd 84080000–84BF5E89,
FB 1440/5760; PNG idêntico em duas execuções, no CI. Tabela de leitura da
foto no aparelho. Revisão Codex do #105: a captura não conferia o commit
fixado nem a árvore limpa do s21xnu; `pinned_clone` compartilhado agora é
usado pela captura, pelo handoff e pelo perfil, e o relatório registra
commit e hashes dos patches.

## 2026-11-26 — s21xnu: kit do primeiro boot

[Análise](docs/xnu-s21xnu-p3s.md#kit-do-primeiro-boot-2611).
`prepare_first_boot.py` confere boot/vendor_boot (crus ou .lz4) contra os
pins HZC2, compila o shim p3s (0001+0002) do s21xnu fixado e entrega
boot.img com AVB de laboratório, AP .tar/.tar.md5, s21xnu-switch.sh,
ROTEIRO.md, relatório e SHA256SUMS. 6 testes com RSA real no CI; execução
completa com pins sintéticos usou o mesmo shim (3a9f8039…) da captura no
QEMU. Firmware real do usuário ausente neste ambiente.

## 2026-11-26 — s21xnu: escala para ocupar o painel (patch XNU 0148)

[Análise](docs/xnu-s21xnu-p3s.md#escala-para-ocupar-o-painel-patch-xnu-0148-2611).
`sweetfb_scale=1` escala o iPhone X para 1440x3118 no p3s: blit BGRA por
vizinho mais próximo na CPU, retângulo YUV convertido, HID com o mesmo ajuste.
Verificador 43/43 (0146–0148), determinístico; mutação de arredondamento
detectada; ~4 ms/quadro no Xeon (indicativo). Revisão Codex do #108: limites
de retângulos parciais truncados não batiam com a amostragem inversa; agora
com teto (blit e YUV), teste com 6 retângulos falhava antes (800 pixels).
XNU não compilado.

## 2026-11-26 — s21xnu: série pronta para um fork

[Análise](docs/xnu-s21xnu-p3s.md#compilar-o-xnu-num-fork-do-s21xnu-2611).
O XNU só compila no runner macOS do s21xnu (`xnu.yml`, push em
`xnu/patches/**`). `lab/s21xnu-p3s/fork/` tem 3 commits `git am` sobre
`a128f07` (upstream sem mudanças em 26/11): perfis p3s, sonda e patches
0146–0148. `check_fork_series.py` confirma 7 arquivos idênticos aos do lab;
no CI. Janela de RAM do XNU (2 GiB em 0x8c0000000) cabe nos 12 GiB do p3s
(banco alto até 0xb00000000); não alterada sem teste.

## 2026-11-26 — s21xnu: XNU compilado no fork; lk2nd avaliado

[Análise](docs/xnu-s21xnu-p3s.md#resultado-xnu-compilado-com-01460148).
Série aplicada em rguisantos/s21xnu (`60e23f1`) e handoff no `NOTES.md`
(`cc8d1cd`). Workflow `xnu`, run 45890705951: sucesso; 0146–0148 aplicados,
SweetFramebuffer/SweetHID/sweet_touch compilam, só avisos (novo
`-Wcast-align` do blit 0148). Artefato `xnu-kernel` 61.313.293 bytes;
digests em `docs/references/s21xnu-fork-build-20261126.json`; download
bloqueado aqui. [lk2nd](docs/xnu-s21xnu-p3s.md#lk2nd-o-que-aproveitar-2611):
só Qualcomm; aproveitável apenas a ideia de heimdall no lugar do Odin.
Nada executado no aparelho.

## 2026-11-26 — s21xnu: 0148 sem -Wcast-align

[Análise](docs/xnu-s21xnu-p3s.md#resultado-xnu-compilado-com-01460148).
Blit do 0148 com `__builtin_memcpy` de 4 bytes no lugar do cast para
`uint32_t *` (avisos em SweetFramebuffer.cpp:194/200 no run 45890705951).
Verificador 44/44: nova checagem com `-Wcast-align=strict -Werror`, que
falha com o código antigo. Série do fork regenerada; `check_fork_series.py`
PASS. Fork `5231fe5`, run 45893910550: sucesso, nenhum aviso em
SweetFramebuffer, `xnu-kernel` 61.313.478 bytes.

## 2026-11-26 — BCM4389 C1 do p3s no HZC2

[Identidade, hashes e teste offline](docs/s21xnu-wifi-bcm4389-hzc2.md).
O diagnóstico STA identifica o módulo SEMCO E53 ES4.0. A correção
do empacotador produz o tamanho exato descrito no token da NVRAM.
A série do fork reproduz nove arquivos e testa as quatro classes de
alinhamento e o limite da contagem. Sem teste no rádio físico.

## 2026-11-26 — s21xnu: enumeração do BCM4389 (patch XNU 0149)

[Análise](docs/s21xnu-wifi-bcm4389-hzc2.md#enumeração-no-xnu-patch-0149).
Pinos e PCIe do Wi-Fi iguais no DTS r17 de t2s e p3s (gpp12-2, gpa0-7,
canal 0); o p3s declara Gen2, o 0142 força Gen1. O 0149 aceita
14e4:4441, lê o chipid com `sweetwifi>=3` e para antes do pool DMA e do
driver do BCM4375. `verify_wifi_0149.py` (CI): 17/17, lendo o heredoc do
0142 sem executá-lo; mutação do ID detectada. Série do fork com `0005`;
`check_fork_series.py` PASS. Fork `715d738`, run 45898493855: sucesso,
`xnu-kernel` 61.319.441 bytes. Nada executado no aparelho.

## 2026-11-26 — s21xnu: firmware do BCM4389 pelo caminho ARM CA7 (patch XNU 0150)

[Análise](docs/s21xnu-wifi-bcm4389-hzc2.md#firmware-no-bcm4389-patch-0150).
Fonte Samsung `bcmdhd_101_18` (FlopKernel `dc17ad0`): o 4389 usa ARM CA7 +
SYSMEM, RAM em 0x200000 medida pelos bancos do SYSMEM, carga por
`dhdpcie_bus_download_state()`, sem `FW_SIGNATURE`. O 0150 leva isso ao
`redwood_bcm4375.c` do 0142 (z3sios fixado, SHA-256 conferido) e libera o
p3s no `sweetwifi=4`; o caminho do BCM4375 não muda. `verify_wifi_0150.py`
(CI, busca o z3sios fixado): 22/22. Série do fork com `0006`;
`check_fork_series.py` PASS. Fork `02528b7`, run 45901428006: sucesso.
Nada executado no aparelho.

## 2026-11-26 — s21xnu: arquivos do Wi-Fi e encaixe da RAM do CA7

[Análise](docs/s21xnu-wifi-bcm4389-hzc2.md#preparar-os-arquivos-do-wi-fi).
`wifi/prepare_wifi_files.py` confere os três arquivos HZC2 pelos SHA-256
fixados, grava os nomes `bcm4389-*` que o 0150 procura e lê do firmware
vetor de reset, RAM declarada e necessidade de remapear o BAR2; 8 testes
sintéticos no CI. O 0150 passou a conferir a RAM do CA7 contra o BAR2 depois
do tamanho declarado pela imagem (antes recusava no `chip()` pela RAM do
SYSMEM); verificador 24/24. O `bcmdhd_101_18` compila com
`PCIE_SHARED_VERSION` = 7 e aceita firmware de versão 5–7, a mesma faixa
do driver do 4375. Fork `b5b1377`, run 45903906003: sucesso. Nada executado
no aparelho.

## 2026-11-26 — s21xnu: simulação no host da carga do firmware (0150)

[Análise](docs/s21xnu-wifi-bcm4389-hzc2.md#simulação-no-host-do-caminho-de-carga).
`sim_wifi_0150.py` compila `bars()`/`chip()`/`firmware()` do driver real
contra um chip simulado (EROM, wrappers, SYSMEM/CR4, BAR2 com páginas
protegidas além do mapeado; o firmware simulado confere NVRAM, token e
semente antes de subir). Sete cenários, 52/52; seis mutações detectadas.
Defeito achado e corrigido no 0150: BAR2 de 8 MiB depois do BAR0 saía da
janela PCIe de 16 MiB; agora vai primeiro. Verificador
estático 25/25. No CI. Fork `fe8e2ed`, run 45913838407: sucesso.

## 2026-11-27 — s21xnu: kit do segundo boot (XNU pelo S-Boot)

[Análise](docs/xnu-s21xnu-p3s.md#kit-do-segundo-boot-o-xnu-pelo-s-boot-2711).
`prepare_xnu_boot.py`: série do fork 0001–0006 sobre o clone fixado, shim
p3s, ADT `--board=p3s --highmem` (mapa UFS opcional), payload com o kernel
do fork (marcas de 0146/0148/0149/0150 conferidas), boot.img com AVB de
laboratório, tar do Odin, roteiro. Raiz com `ufsov=1` (escritas só na RAM);
sem `ufshs`/`ufsrw`. `odin_tar` ganhou o nome do tar no trailer MD5.
`test_prepare_xnu_boot.py`: 5 testes, 2 de ponta a ponta no CI. Kernel real
de 17,5 MB pelo log do run 45913838407; não carregado aqui. Revisão do
PR #117: o roteiro volta ao stock antes do `install`, e o `s21xnu-switch.sh`
recusa trocar a imagem do shim com a anterior na BOOT (18 testes).

## 2026-11-27 — S Pen: Wacom W9020 e decodificador

[Análise](docs/s21xnu-spen-p3s.md). No FlopKernel `dc17ad0`, a S Pen
(`wacom@56`, W9020) fica desativada em r17/r18 (`hsi2c_35`) e ativa em
`hsi2c_9` (gpp4-2/gpp4-3, mesmo banco do toque) de r19 a r22; o r22 cobre
`dtbo-hw_rev` 0x16–0x20 (varejo). Interrupção gpa2-4, alimentação LDO20 do
S2MPS24 com `regulator-boot-on`. Contrato de placas refeito no r22: igual
ao r17. `spen/sweet_wacom.h` decodifica os pacotes; `test_spen_decode.py`
(CI, busca o `wacom_i2c.c` fixado) compara com as funções Samsung extraídas:
roteiro de 19 pacotes, cantos e 20 000 aleatórios iguais; quatro mutações
detectadas. Driver XNU, HID de caneta e aparelho pendentes.

## 2026-11-27 — HID: eventos de digitalizador com z e inclinação y (patch XNU 0151)

[Análise](docs/s21xnu-spen-p3s.md#evento-de-caneta-no-xnu-patch-0151). No
`IOHIDEvent.cpp` do 0058, os construtores Tilt, Polar e Quality chamam
`digitizerEvent()` sem `z` (argumentos deslocados; pressão de ponta zero com
auxiliar zero), e o Tilt grava `xTilt` nos dois eixos. O 0151 corrige os
dois. `verify_hid_0151.py` (CI) compila os construtores reais antes e
depois: o antigo reproduz o defeito, o novo entrega cada campo. Série do
fork com `0007`; `prepare_xnu_boot.py` usa 0001–0007. Fork `6a02361`, run
46022394450: sucesso.

## 2026-11-27 — 0151 com options e kernel identificado pelo hash

[Análise](docs/s21xnu-spen-p3s.md#evento-de-caneta-no-xnu-patch-0151).
`verify_hid_0151.py`: casos com `options = 0x40` (antes 0x01 com 64 em
`twist`; com 0151, 0x41), `kIOHIDEventOptionIsAbsolute` corrigido para
`1<<0` como no 0058; 20 checagens. Fork: série `0008` (workflow imprime
o SHA-256 do kernel; antes o `shasum kernel.*` parava no diretório
`.link`). Run 46028220411 em `2300193`: kernel `e0c75c10…20d4`,
17.505.040 bytes, 0146–0151. `prepare_xnu_boot.py` consulta
`docs/references/s21xnu-fork-kernels.json` e registra o build no roteiro;
6 testes.

## 2026-11-27 — tabela de kernels: build 6a02361

Sessão paralela baixou os artefatos e rodou o kit do segundo boot com o
kernel real do run 46028220411 e as imagens stock HZC2: boot.img de 64 MiB,
AVB de laboratório válido, roteiro com `2300193` até o 0151. O kernel do
`6a02361` (run 46022394450, `ba6fba6d…bed4`, 17.505.040 bytes, com 0151)
entrou em `docs/references/s21xnu-fork-kernels.json`. Boot no aparelho
pendente.

## 2026-11-27 — passo a passo no aparelho

[Guia](docs/guia-aparelho-p3s.md): preparação do PC, backup, desbloqueio
OEM, vbmeta desativado, kit e foto da sonda, volta pelo Odin e primeiro
boot do XNU com o kernel `2300193` (run 46028220411), tudo pelo Odin (TWRP
opcional, compatibilidade com o HZC2 não conferida). Novos:
`vbmeta_disabled.py` confere o vbmeta do BL HZC2 pelos pins do parent
(`.img` ou `.lz4`; outro vbmeta é recusado, achado da revisão do PR #122),
liga só os bits 0 e 1 de `flags` e gera o tar do Odin (5 testes com vbmeta
AVB sintético no CI); o kit da sonda grava também `AP_stock_boot.tar(.md5)`
para voltar sem montar tar à mão.
Guia refeito para o PC do usuário: Linux Mint com Heimdall (que já leu a
PIT do aparelho em 30/10; `BOOT`, `RECOVERY`, `VBMETA`), recovery Fox R13
(OrangeFox R12.0, testada pelo autor no bootloader HZC2) gravada junto com o
vbmeta, backup das partições stock pela Fox, sonda e XNU pela Fox com
`s21xnu-switch.sh` (caminho B: Heimdall), e a ROM MonsterROM só depois dos
testes (troca o vendor_boot). Revisão do PR #122 feita aqui, a pedido do
usuário (limite do Codex esgotado).
Achado da revisão própria: na Fox a `/cache` pode não estar montada; o
`install` gravaria o backup stock no ramdisk e o `to-android` depois do
reinício falharia. `s21xnu-switch.sh` agora recusa o diretório padrão sem
`/cache` em `/proc/mounts` (teste novo, 20 testes com dash e bash) e o guia
manda `mount /cache` antes de cada uso.

## 2026-11-27 — primeiro teste no aparelho e sonda cega

No aparelho, pelo Linux Mint, com as saídas coladas pelo usuário
([sessão](docs/references/aparelho-p3s-20261127.json)):
- O firmware ZTO HZC2 e os três pins (boot, vendor_boot e vbmeta) conferem.
  A Fox R13 confere com o `.sha256` da release (`f7db9c5e…`).
- O desbloqueio OEM foi feito. O Heimdall gravou RECOVERY e VBMETA
  (`flags 0x0 -> 0x3`) e a Fox abriu.
- Backup das partições: o vendor_boot é stock, mas o boot veio
  **recompactado pela Fox** no primeiro start (kernel e arquivos do ramdisk
  iguais; mudam só a compressão e o rodapé AVB). O boot stock foi regravado
  por dd e conferido (`28818995…`).
- O `s21xnu-switch.sh` funcionou na recovery real: install, to-xnu,
  to-android e status, com /cache em sda31 e BOOT em sda13.
- Sonda com tela: com Volume− e Power, o S-Boot leu as teclas e abriu a Fox.
  Com `adb reboot`, o logo ficou na tela por mais de 2 min, sem tela vermelha
  e sem reinício.
- O log do S-Boot no boot da Fox mostra vbmeta `HASH_MISMATCH` seguido por
  `VERIFICATION_DISABLED bit is set`, e `inform2/inform3` zerados.

Sonda cega ([doc](docs/s21xnu-sonda-cega-p3s.md)): o patch 0003 grava
INFORM2 = 0x51nn e o pedido de recovery (INFORM3 0x12345604, SYSIP_DAT0
0xff) e reinicia pelo PMU (0x3c00 = 2). Os offsets vêm do FDT p3s e do
kernel Samsung. `prepare_first_boot.py --cega entrada|etapas`;
`qemu/blind_marks.py` passa com 11 checagens e roda também no CI. O guia
ganhou: conferir e regravar o boot recompactado, `adb reboot` em vez das
teclas e o passo 5b.

Pendente no aparelho: rodar os kits cegos (entrada, depois etapas) e mandar
a linha `show_reset_reason_rawdata`. Revisão feita aqui, a pedido do usuário
(limite do Codex esgotado).
Resultado no aparelho, mesmo dia (log em `/proc/sec_log` da Fox; o
`last_kmsg` mostra só o boot anterior):
- sonda cega entrada: `PINFORM = 12345604`, `inform2: 0x5101`;
- sonda cega etapas: `inform2: 0x510F`, todas as etapas, ~29 s de ciclo.

O S-Boot desbloqueado executa o boot.img nosso, e o shim passa por
framebuffer, loader, FDT, contador, MMU, PSCI_VERSION e GIC. Também
observado: a Fox recompacta a BOOT a cada entrada (`9d405a0c…`); o reinício
é feito por `sysrq`. Nova variante `--cega relogio` (`SHIM_BLIND=3`): espera
de 30 s e reset por PSCI, com 16 checagens no QEMU. Falta saber se o reset
por PSCI funciona e qual é a taxa real do contador, as duas diferenças em
relação à sonda com tela, que não reiniciou.
Mais tarde, no mesmo dia:
- **Variante relogio:** `0x5113` e ciclo de 57 s. O PSCI `SYSTEM_RESET` volta
  sem reiniciar (o kernel Samsung também reinicia pelo PMU) e o contador é
  de 26 MHz. A sonda com tela deve ter rodado inteira e parado no `wfe`
  depois do PSCI, num framebuffer que o painel não mostra.
- **Loop do Android para a recovery:** causado pelo vbmeta desativado
  (`decryptWithKeystoreKey fail`, `fs_mgr` pede wipe). Resolvido com Format
  Data. A ROM MonsterROM não tem zip público (GitHub e XDA); o usuário fica
  no stock e vai pôr Magisk.
- **Nova variante `--cega tela` (`SHIM_BLIND=4`):** lê TRIG_CON e GLOBAL_CON
  do DECON0 (0x19F00000), desmascara o trigger por hardware, pede
  atualização das shadow e pinta vermelho e depois verde. O pedido de
  recovery agora usa só o INFORM3 (SYSIP_DAT0 removido). QEMU: 28 checagens.
- **Tela do p3s resolvida no aparelho.** A variante `--cega tela` deu
  `inform2: 0x6C5F` e o usuário viu vermelho e depois verde: o S-Boot deixa o
  DECON0 em modo comando com o trigger por hardware mascarado (TRIG_CON 0x31,
  GLOBAL_CON 0x1F). O patch 0004 (`p3s_display_on` antes do loader e reset
  pelo PMU com pedido de recovery) entra na sonda padrão e no shim do kit do
  XNU. No QEMU: 6 checagens novas; probe_screenshot e run_handoff passam com
  o 0004.
- **Magisk 31.1 no stock** (boot `6f71d7c8…`; 9 bytes de remendo no kernel).
  O `su` funciona, mas sem capacidades (CapEff 0): os testes continuam pela Fox.

## 2026-11-28 — kernel stock + KernelSU Next em AnyKernel3

Pedido do usuário: kernel AnyKernel3 para o S21 Ultra, compilado no
GitHub Actions, com a fonte oficial Samsung 5.4.242 e o KernelSU Next (SUSFS
depois). Novo [guia](docs/kernel-ksu.md), kit em `lab/kernel-ksu/` e workflow
`kernel-ksu.yml`. Fonte: OSRC G996BXXUEHYD5 (`xfwdrev@9a7841b`); o delta
HZA6 do pacote do usuário não tem cópia pública e entra como insumo opcional
(`delta_url` + `delta_sha256`). Defconfig p3s derivado do t2s pelo delta de
26 linhas tirado do par GXJE; aplicado ao t2s do HYD5 reproduz o p3s GXJE
mais as 6 diferenças HYD5/GXJE já presentes no t2s. Toolchains AOSP dos pins
do A0, mesmos argumentos de make e patch TUI para `O=`. KernelSU Next
`v3.4.0-legacy`, gancho por tabela de syscalls; saem UH/RKP/KDP/DEFEX. O
zip troca os módulos do vendor_boot pelos do build (lista e ordem stock),
faz backup de boot/vendor_boot e recusa boot com Magisk. Testes do kit
(4, dash e bash) no baseline. Nada executado no aparelho.
Primeiro build (run 46188771636): a conferência do `.config` pegou o que o
G996B não tem. Os drivers LEGO do S Pen (`input/wacom`) e do laser
(`sensors/vl53l5`) só vêm na fonte do G998B; o kit os copia da árvore GXJE
fixada. E o delta passou a levar também as linhas `# ... is not set`
(o p3s desliga RBIN, que é `default y`). `check_config.py` agora lista as
opções do defconfig que o Kconfig descartou.

## 2026-11-28 — hooks manuais do KernelSU (não-GKI) + fallback /cache

Duas pendências. (1) No 5.4 não-GKI o modo tabela de syscalls compila e
aparece no System.map, mas o caminho robusto é o modo manual do KernelSU
Next: liguei `CONFIG_KSU_MANUAL_HOOK=y` (tabela de syscalls e kprobes
desligadas) e criei `scripts/patches/p3s-vfs-hooks.patch`, gerado contra a
fonte OSRC e conferido com as assinaturas exatas do KernelSU Next
v3.4.0-legacy: `ksu_handle_execveat` (fs/exec.c), `ksu_handle_faccessat`
(fs/open.c), `ksu_handle_stat` (fs/stat.c), `ksu_handle_vfs_read`
(fs/read_write.c), `ksu_handle_input_handle_event` (drivers/input/input.c) e
`ksu_handle_sys_reboot` (kernel/reboot.c, supercall e sentinela do Kbuild).
Chamadas depois das declarações locais (sem -Wdeclaration-after-statement),
sob `#ifdef CONFIG_KSU`; o build aplica o patch antes do make (idempotente) e
o `check_config.py` passou a exigir o modo manual. (2) `preflight.sh` agora
escolhe um destino de backup gravável: `/sdcard` e, se a FBE o bloquear na
recovery, `/cache` (com aviso). Testes do kit: 10 (inclui o seletor de backup
e a conferência de que todo hook chamado tem extern). Patch aplica com git
apply e patch -p1. Build/compilação validados no CI; nada rodado no aparelho.

## 2026-11-29 — kits aceitam o vendor_boot do kernel KernelSU

Com o kernel-ksu gravado, o aparelho ficou com boot `ce204658…` e
vendor_boot `4bf908cd…` (módulos trocados pelo zip; ramdisk vendor de
11.872.232 bytes, contra 12.017.257 no stock). O backup em
`/sdcard/ksun-p3s-backup` tem só cópias do s21xnu-switch de 27/11, sem o
vendor_boot stock; ele continua no firmware e no `~/backup-stock` do PC.
`prepare_first_boot.py` e `prepare_xnu_boot.py` ganharam `--vendor-boot`, que
aceita só variantes fixadas em `docs/references/vendor-boot-variants-p3s.json`.
Testes: variante aceita, outra recusada, fim do INITRD com o ramdisk novo.
Kit da sonda montado na sessão com o boot stock e o vendor_boot enviados pelo
usuário: boot.img `8c8738b3…`, INITRD end esperado `0x84BD2808`. O antigo
`/cache/s21xnu` (boot com Magisk como "stock") foi movido para
`/sdcard/Download/s21xnu-magisk-old`.
- **`s21-troca.sh`**, menu por cima do `s21xnu-switch.sh` com tudo em
  `/cache/s21xnu`: prepara (guarda a BOOT do Android, o teste e uma cópia do
  vendor_boot), estado, teste, android e emergencia (boot do Android +
  vendor_boot guardado, conferidos por hash). Na recovery reinicia por
  `sysrq`. 16 testes (dash e bash), no CI.
- **Sonda com tela no aparelho (29/11):** primeiro boot visível do shim.
  As cinco linhas do handoff batem com o kit (`INITRD end=84BD2808` com o
  vendor_boot do KernelSU, IMAGE em 0x80270000, EL1 com FDT em x0, FB de
  1440 px). Diagnóstico: MMU com cache, grânulo de 16 KiB, 12 GiB mapeados,
  PSCI 1.1, GICv3 com timer virtual (30 IRQs) e SGI (10).
  Depois do `RESET`, voltou sozinho à Fox, e o `s21-troca.sh android`
  religou o Android. [Transcrição](docs/references/aparelho-p3s-20261129-sonda-tela.json).
- **Kit do XNU para o vendor_boot do KernelSU (29/11):** kernel
  `e0c75c10…` (fork `2300193`, run 46028220411, até o 0151), baixado pelo
  usuário no celular e enviado pelo chat; o `.link/…sweet.a` do zip veio
  corrompido e não é usado. boot.img `c29dda68…`, payload em `0x84BD27E8`
  (sem padding), sem raiz (`--filefrag` ausente), 1 CPU. Montado na sessão,
  não está no repositório.
- **XNU bootou no S21 Ultra (29/11).** Com o kit `c29dda68…` (kernel
  `e0c75c10…`, até o 0151, sem raiz, 1 CPU), o XNU do fork subiu pelo
  S-Boot até `Waiting on … IOMedia … Apple_HFS`, o fim esperado sem raiz:
  plataforma SWEET, AKS, AMFI, WDT, botões e toque, `AppleCLCD 1440x3200
  stride 5760 at 0xfa000000`, CPU 0 com SGI1, BSD e lo0/gif0/stf0.
  [Transcrição](docs/references/aparelho-p3s-20261129-xnu-sem-raiz.json).
  Próximo: a raiz. O `/data` do Android tem criptografia de metadados, então
  um `iosroot.img` nele não é legível bloco a bloco pelo `ufsroot`; é preciso
  outra partição ou outro arranjo.
- **Raiz do iOS sem apagar o Android (estudo, 29/11).** No aparelho: RAM
  visível 10,3 GB com ~4 GB livres (raiz na RAM por kexec ficaria em 2–3 GB,
  pouco para o dyld shared cache de ~2,7 GB); `/data` com 207 GB livres de
  225 GB; `super` de 11,7 GB ocupada pelo Android. Caminho em estudo:
  encolher a userdata online e criar uma partição sem criptografia para o
  iOS. O fonte do kernel em uso (Samsung HYD5 `9a7841b`) tem
  `F2FS_IOC_RESIZE_FS` (`fs/f2fs/gc.c`, `f2fs_resize_fs`: só encolhe, move
  os dados do fim, grava checkpoint). `lab/s21xnu-p3s/storage/f2fs_resize_probe.py`
  só lê e chama o ioctl com o tamanho atual, que pelo código retorna 0 sem
  mudar nada; 3 testes.
- **Resultado da sonda de resize no aparelho:** `/data` = dm-46 sobre a
  `sda34` (última partição; sobram 4 MiB no fim do disco de 238 GiB); f2fs
  1.14 de 58.933.243 blocos (224,81 GiB), seção de 512 blocos, 206 GiB
  livres, checkpoint ativo. O ioctl com o tamanho atual deu EINVAL, como o
  código prevê (o tamanho atual não é múltiplo da seção): o ioctl existe e
  passou por permissão e somente leitura. O fstab da userdata não tem
  `resize` (tem `check`, `checkpoint=fs`, `length=-20480`). Plano em
  estudo: encolher só o f2fs (~32 GiB) e gravar a raiz do iOS em claro no
  fim da `sda34`, por baixo do dm, sem mexer na GPT; o XNU leria com
  `ufsroot=userdata` e um mapa de um trecho. Nada foi gravado.
- **Passo 1 do plano da raiz (script, nada rodou):** o usuário escolheu
  32 GiB. `f2fs_shrink_userdata.py` simula por padrão; com `--confirmar
  ENCOLHER-32` leva o f2fs de 58.933.243 a 50.544.128 blocos e grava o
  trecho livre em `/cache/s21xnu/ios-tail.json`. Recusa sem userdata/dm,
  com checkpoint desativado, bateria < 50 % sem carregador, livre < 1,5 vez
  o corte ou resize anterior. 6 testes com os números do aparelho; no CI.
  [Plano](docs/s21xnu-raiz-ios-p3s.md).
- **Userdata encolhida no aparelho (29/11):** `--confirmar ENCOLHER-32`
  rodou em 4 s (bateria 12 %, carregando); `statvfs` 192,8 GiB, 174,2 GiB
  livres. Superbloco em 50.544.635 blocos: o kernel tira seções inteiras do
  tamanho antigo não alinhado. A conferência do script esperava 50.544.128 e
  recusou depois do resize já feito (falso alarme, sem efeito no aparelho);
  corrigida, com `--registrar` para gravar o trecho: bloco 50.544.640,
  8.388.608 blocos (32 GiB). Testes com a aritmética do kernel.
- **Gravador da raiz e kit com mapa de um trecho (29/11):** usuário reiniciou
  depois do encolhimento; apps e dados intactos. `storage/ios_root_write.py`
  (simula por padrão; `--confirmar GRAVAR-IOS`; `--conferir`) grava a raiz
  HFS+ (crua ou .gz) na `sda34` crua a partir do bloco do `ios-tail.json`,
  com o superbloco do f2fs relido na hora, reserva de 16 blocos no fim
  (`length=-20480`), sha256 do PC antes e releitura depois; 7 testes com um
  arquivo no lugar do dispositivo, no CI. `prepare_xnu_boot.py --ios-root`
  gera o mapa `(0, início, blocos)` e recusa `ufsrw` (o log 0047 gravaria
  fora do mapa, no f2fs); teste de ponta a ponta confere o mapa no payload.
  Falta: IPSW e `mkiosroot.sh` no PC, gravar e testar.
- **Gravador no aparelho (29/11):** `raiz-teste.img` (1 MiB, só marcas)
  gravada na `sda34` a partir do byte 207.030.845.440 e conferida; depois de
  reiniciar o Android (apps e dados normais), `--conferir` deu o mesmo hash.
  O trecho sobrevive ao boot do Android. Evidência em
  `docs/references/aparelho-p3s-20261129-raiz-teste.json`.
- **Estudo do OneiOS (29/11):** `docs/estudo-oneios-p3s.md`. XNU como processo
  no kernel do Android (sem gravar boot, sem tocar nos dados; imagem em
  arquivos no /data, montável no celular). Risco principal: o kernel.kc é
  arm64e e o Exynos 2100 não tem PAC (emulação por SIGILL nunca rodou num
  celular). GPU Mali só 2D. iOS 16.5 do iPhone X (arm64) já chegou à tela de
  bloqueio no A56 (Exynos 1580). Próximo: checagens só de leitura e
  `xnuhost --selftest` no aparelho.
- **XNU leu o trecho do iOS no aparelho (29/11):** kit `d113a093…` com o mapa
  de um trecho; `"userdata" on LUN 0: first block 0x360000, 1 MiB`, `ufsmap 1
  extents, 256 blocks`, HFS viu `HX` versão 0 (a imagem de teste) e o boot
  parou em `cannot mount root`. Volta ao Android normal. Caminho nativo
  provado até a leitura da raiz; falta a imagem do iOS (PC).
- **Raiz pelo CI (29/11):** workflow manual `ios-root.yml` + `ci_ios_root.sh`
  + `ipsw_members.py` (2 testes no CI): IPSW 20H392 fixado, apfs-fuse
  compilado, `mkiosroot.sh` e ajustes do projeto original, saída cifrada com
  o secret `IOS_ROOT_SENHA` (repo público; artefato de 3 dias). Ainda não
  rodou: precisa do merge na main e do secret.
- **Primeiro run da raiz no CI (29/11):** run `46322501350` ok em ~10 min
  (raiz 16 GiB, 12 GiB usados, fsck limpo, crua `d3829f36…`). Zip de 6,2 GB
  corrompido no download do celular (tamanho certo, hash errado). Correção:
  pedaços de 1000 MiB em artefatos separados com `PARTES.sha256`; fuso
  resolvido dentro da imagem.
- **Raiz do iOS montada no aparelho (29/11):** run `46327791575` em 6 pedaços
  (um corrompido no download do navegador, refeito pelo curl), decifrado e
  gravado (214 s, releitura e `--conferir` ok). Kit `7518bafb…`: `hfs: mounted
  iOSRoot`, `/sbin/launchd` carregado e morto com CS_KILLED (namespace 9 code
  0xe), como no boot 0029u do projeto original. `ROOT_ARGS` ganha
  `unentitled_ios_sim_launch=1`; kit 2 `7f764678…`.
- **Kit 2 no aparelho (30/11):** launchd, backboardd, SpringBoard e dezenas de
  serviços sobem; maçã na tela; toque aberto (`SweetHIDTouch`). SpringBoard
  morre em laço: `Failed to load bounding path bitmap … BoundingPathBitmap-
  1125x2436` com `IODeviceTree:/product -> none`. O projeto original copia o
  /product do DeviceTree real do D22AP (0059). Workflow `ios-devicetree.yml`
  (run 46408776928) extraiu o DeviceTree por HTTP Range (61 propriedades em
  /product), cifrado; `prepare_xnu_boot.py --d22ap-adt`. Kit 3 `1dd3ae38…`
  (DeviceTree `9e670987…`, só na sessão, fora do git).
- **Tela de bloqueio do iOS no S21 Ultra (30/11):** kit 3 (`1dd3ae38…`, com o
  /product do D22AP) subiu até a tela de bloqueio (data, hora e botão da
  câmera), relatado pelo usuário; lento com 1 núcleo, console por cima, laços
  conhecidos de `bluetoothd`/`nanotimekitcompaniond` sem hardware e o
  amostrador (`SMP --- sample N`). `prepare_xnu_boot.py --gui` (console
  mudo, 30 Hz, sem amostrador, como o boot0105.sh do original); kits 4 com
  `cpus=8` (`e3d622a5…`) e `cpus=4` (`b49ea06f…`).
- **TELA INICIAL DO iOS NO S21 ULTRA (30/11 11:57):** kit 6 (`fe34626a…`,
  `touch_ts=1` + `ufshs=1` + 4 núcleos + /product do D22AP): maçã em ~1 min,
  tela de bloqueio em ~2 min, toque funcionando, desbloqueio até a tela
  inicial (Fotos, Ajustes). Sem perder o Android. Kit 4 (8 núcleos, sem
  ufshs) levou ~25 min até a maçã e não passou dela. Próximos: kit com a
  interface sem console, escritas persistentes só dentro do trecho do iOS,
  GPU/Wi-Fi do projeto original.
- **Ajustes de desempenho (30/11):** `--mali` (mali=1: GPU Mali-G78, DVFS das
  CPUs com governador de carga, `sweetgpucomp=1`; o mkadt reserva
  `gpu_scratch`), `--gui` sem `serial=3` (o kprintf desenhava pela tela via
  console serial de framebuffer), `--extra-args`. No aparelho: kit 9 (`mali`,
  log) roda e imprime `dvfs gov2`; kit 10 com 8 núcleos reinicia sozinho
  depois do desbloqueio, com 4 núcleos fica estável e ainda lento (desenho
  pela CPU). Teclas e MAX77705 iguais ao t2s (contrato r22): volume/power já
  ligados por padrão (0125), Vol+ e Vol- por 3 s reinicia na recovery com o
  log no pmsg; kit 12 = kit 11 (60 Hz, govboost, govturbo) + bateria só
  leitura (`sweetbattery=2 sweetchg=0`). Escritas persistentes: o kernel S21
  só tem a sobreposição em RAM na estratégia UFS (EROFS sem `ufsov`); exige
  patch novo no fork.
- **Escritas pelo mapa (30/11, em build):** bateria do kit 12 lida certa
  (carregando/sem carregador, porcentagem). O kernel S21 não grava no UFS
  (só a sobreposição em RAM). Patch 0152 no fork (`rguisantos/s21xnu`,
  branch `claude/p3s-ufs-mapped-writes`, run 46466961113): WRITE(10) FUA pelo
  mapa, recusado no nível mais baixo fora de `ufsmapw_lo..hi`; teste de um
  bloco fora da imagem (`ufsmapw_test`). Kit: `--escrita teste|ligado`
  (janela 50544640..58933232, bloco de teste 54738952); gravador:
  `--ler-bloco N`. Log do XNU legível na Fox em `/sys/fs/pstore/pmsg-ramoops-0`.
- **Log do kit 12 pela Fox (30/11):** GPU e DVFS ok, mas o relógio ficou preso
  em ~1 GHz o tempo todo: o 0123 lê a temperatura da bateria do registrador do
  fuel gauge, que o Android escreve e o iOS não atualiza (53,2 C parado →
  nível 3 → `clocks capped low`). E com `sweetfb_scale=1` cada quadro é
  escalado pela CPU (`gpu 0 cpu 1`, kernel_task ~100%). Kit 13: letterbox
  (`sweetfb_scale=0`, cópia 1:1 pela Mali), 60 Hz. Testar com o aparelho frio.
  Evidência `aparelho-p3s-20261130-log-kit12.json`.
- **Kernel 0152 (30/11):** run 46466961113 do fork, 0152 aplicado, kernel
  `f70a146a…` (recebido pelo chat, hash conferido). Kit 14 de teste de
  escrita `f9591335…`: `ufsmapw_test=54738952 ufsmapw_lo=50544640
  ufsmapw_hi=58933232`, sem ufsov e sem gravar a raiz; base do kit 13.
- **Escrita no UFS provada (30/11):** kit 14 gravou o bloco 54738952 da
  userdata com o padrão completo (conferido pela Fox: 4096 bytes certos,
  vizinhos zerados). Kit 15 `--escrita ligado` (raiz gravando pelo mapa).
  Kit 13 (letterbox): quadros `gpu 1 cpu 0`; relógio ainda preso por FG TEMP
  47,8 C (bateria quente de verdade).
- **Escritas do iOS salvas no S21 Ultra (30/11):** kit 15 (0152, `ufsmapw=1`)
  em três boots sem escrita recusada nem panic; brilho e modo escuro mudados
  no 2º boot continuaram no 3º. Novo: PosterBoard cai (nil em dicionário) com
  o estado salvo. Pendentes: relógio preso pela FG TEMP velha (testar frio e
  sem carregador), letterbox → escala pela GPU, 8 núcleos, Wi-Fi.
- **Wi-Fi BCM4389 detectado no S21 Ultra (30/11):** kit 16 (`sweetwifi=3`):
  enlace PCIe L0 na 1ª tentativa, 14e4:4441, `W2b PASS: chip 4389 rev 3`. O
  firmware não pode ir para o HFS+ pelo Android: 0153 no fork (run
  46500319039) lê os três arquivos de um blob no trecho (`sweetwififw`,
  SHA-256 por arquivo, só dentro da janela ufsmapw); `wifi/wifi_fw_write.py`
  grava o blob no bloco 54738960 a partir de /vendor/firmware/wifi (hashes
  fixados), 4 testes no CI.
- **Firmware do Wi-Fi no trecho (30/11):** `wifi_fw_write.py` no aparelho:
  blob de 395 blocos no bloco 54738960 (sta.bin 1528114 B, nvram 18005 B,
  clm 57440 B), relido com SHA-256 ok. Kernel 0153 `382c27eb…` (run
  46500319039). Kit 17 `8b3b5967…`: kit 15 + `sweetwifi=4
  sweetwififw=54738960`.
- **Kit 17 no aparelho (30/11):** o blob é lido (sta.bin e nvram com SHA-256
  ok), SYSMEM rev 9 com 21 bancos de RAM: RAM 0x200000 + 0x2a0000 termina em
  0x4a0000, além dos 4 MB do BAR2 → `W4 FAIL ... not within BAR2's
  0x400000`; o Wi-Fi não liga. 0154 no fork (`8305fe7`): o BAR2 vira janela
  móvel pelo registrador de config 0x84, como o `bar1_switch` do bcmdhd; todo
  acesso à TCM passa por funções com janela (cópia do firmware/NVRAM,
  console, anéis, índices); `tcm_probe()` testa janela em 0x200000 (RAM
  inteira) e, se falhar, usa 0 e 0x400000. Build do kernel: run 46526862256.
- **Kit 18 (30/11), firmware do Wi-Fi rodando:** kernel 0154 `cfcff13c…`,
  kit `51cf597e…`. Janela em 0x200000 não funciona; janelas em 0 e
  0x400000 sim. `W4 PASS: the firmware is up`, console `RTE (PCIE-MSGBUF)
  20.80.87.4 ... BCM4389 r3`, anéis montados. O primeiro ioctl derruba o
  firmware: `Phase mismatch ... Expected:0x80 received:0x00`. 0155 no fork
  (`e72b0d5`): bit de fase H2D como o bcmdhd + `HOSTCAP_H2D_VALID_PHASE`.
  Build: run 46531444752.
- **`s21-log.sh` (30/11):** o log do kit 19 se perdeu (o pstore foi
  sobrescrito pela Fox/Android antes da cópia, e o `>` fora do `su` deu
  permissão negada). Script novo em `dualboot/`: na primeira parada da Fox,
  `sh /cache/s21xnu/s21-log.sh volta` guarda `xnu-log-N.txt` em /cache (sem
  bytes nulos), resume PASS/FAIL/trap, avisa se não for log do iOS e volta ao
  Android; no Android copia para Download. 4 testes (dash e bash) no CI.
- **Kit 19 (30/11), Wi-Fi escaneia:** kernel 0155 `f83ce61c…`, kit
  `34f324a2…`. Sem phase mismatch; ioctls respondem (versão 20.80.87.4, MAC
  lido do OTP, CLM do blob ok, `WLC_UP: 0`), en0 criado e `W5 PASS:
  escan done (0), 6 networks heard` (2,4 e 5 GHz). O wifid pede
  CARD_CAPABILITIES (respondido), 96 e 97 (recusados, igual ao S20) e para;
  falta confirmar o que Ajustes > Wi-Fi mostrou. Log via `s21-log.sh`.
- **Kits 20 (30/11):** `sweetsample=wifid,Preferences` rodou ~4 min sem
  nenhuma linha `SMP` no pmsg: o log legível do p3s é só o anel do
  `sweet_mali_log_str` (o trecho repetido no fim é o replay das linhas
  guardadas antes do reboot para a recovery). Ajustes > Wi-Fi não abre; o
  wifid para depois dos pedidos 96/97. Fork 0156 (`sampler`/`IOK` no pmsg,
  com x16 = número da syscall bloqueada). Build: run 46553400325.
- **Kit 21 (01/12), Ajustes > Wi-Fi abre e lista redes:** kernel 0156
  `e7f1c75c…`, kit `738f0e85…`. O wifid seguiu (scans periódicos, resultados
  respondidos). Join WPA2: associa (link up, eventos AUTH/LINK/ASSOC/JOIN
  status 0), mas `0 frames received; rx complete ring device w 0`: o
  firmware pegou os 256 buffers de recepção e nunca devolveu um quadro, então
  o handshake de 4 vias expira (60). No bcmdhd do BCM4389 (Pixel 6,
  GrapheneOS-Archive `9863b63`) o "host ready" é 0x12345678 no DB1 0x144
  (sem DAR); o driver escrevia 1 no mailbox DAR 0xa24. Fork 0157. Build: run
  46658289370.
- **Kit 22 (01/12):** host ready no DB1 0x144 escrito, mas continua `0
  frames received` depois de associar; o AP derruba (link down, motivo 1) e
  o iOS diz "senha incorreta". Fork 0158: buffers de recepção pós
  `rxbufpost_sz` (como `dhd_sync_with_dongle()`), alocados com 4096. Build:
  run 46665966423.
- **Kit 23 (01/12):** firmware pede `rxbufpost_sz` 1920 e recebe 256
  buffers desse tamanho, mas continua sem nenhum quadro recebido depois de
  associar. Layouts de anel, tamanhos rev7, índices DMA e host_cap conferidos
  com o bcmdhd do BCM4389. Fork 0159: diagnóstico de recepção (índices em
  TCM, 1º item de rx completion, contadores WLC) quando o handshake falha.
  Build: run 46692514847.
- **Kit 24 (01/12), causa provável:** o `link down` depois de associar é
  `WLC_E_LINK` motivo 1 = perda de beacon (bcmevent.h); o índice do próprio
  firmware para o anel de recepção fica 0. O chip dorme no power save padrão
  e perde os beacons e o EAPOL do AP. Fork 0160: `WLC_SET_PM 0` (PM_OFF) no
  BCM4389 depois do `WLC_UP` + contadores lidos como xtlv. Build: run
  46728156396.
- **Kit 25 (01/12):** `WLC_SET_PM 0` aplicado, mesma perda de beacon. Os
  contadores agora leem: `rxframe 0 rxerror 34624 rxnobuf 34624` — o rádio
  recebe, mas descarta tudo por falta de buffer, embora o firmware tenha lido
  os 256 buffers postados. A diferença que sobra em relação ao
  `dhd_prot_rxbuf_post()` é o epoch (`seqnum % 253` a partir de 254). Fork
  0161. Build: run 46736850441.
- **Organização do repositório (01/12):** README da raiz reescrito para o
  estado atual (iOS 16.7.16 no p3s: tabela por área, como funciona,
  requisitos, começo, estrutura, CI, créditos, aviso); o README antigo foi
  arquivado em `docs/archive/README-historico-ate-20261201.md`. Índice
  `docs/README.md` e `lab/s21xnu-p3s/README.md` ganharam a seção do caminho
  atual. Evidências por área em `docs/references/tracker-s21u-20261201.md`.

- 2026-12-01 — Tracker: `cli.mjs` revisado (sha256
  `3a9e6fa328df28b0227c047de01ac5c833464cf934ee26a75d7c2c6d9326cbe4`, 1586
  linhas, só builtins do Node). Rede só via `fetch` para `TRACKER_URL`; executa
  apenas `gh` (login por gist secreto, apagado em seguida) e a si mesmo
  (`flush`). Envio de arquivo só quando um arquivo é passado. Padrão é
  localhost, por isso o script fixa `TRACKER_URL`. `SKILL.md` do tracker
  adicionado em `.claude/skills/iosonand-tracker/` (`.gitignore` libera só
  esse caminho). Seção do AGENTS.md fica para quando o slug do aparelho
  estiver confirmado no tracker.

- 2026-12-01 — Kit 26 (0161, epoch H2D): sem mudança. Associa (flow ring 2
  criado), mas `rxframe 0 rxerror 22528 rxnobuf 22528 txfail 88`, o firmware
  leu os 256 buffers postados e não escreveu nenhuma conclusão de recepção;
  queda por perda de beacon (reason 1). Achado no layout `pciedev_shared_t`
  (bcmdhd, versão 6/7): os offsets 64..75 são `host_scb_addr`/`host_scb_size`,
  e o driver ainda escrevia ali o buffer de ring update da versão 5 do
  brcmfmac. Fork 0162 (`3a1fdf1`): lê e registra `flags2`/`host_scb_size`,
  não escreve mais o buffer de ring update na versão >= 6 e entrega a memória
  de host scb com HOSTCAP_HSCB quando o firmware pede (hipótese, a confirmar
  no kit 27). Build xnu run 46752941188.
- 2026-12-01 — Tracker: `conferir` falhou porque comandos colados juntos
  entraram como chave; o script agora aceita só `ion_...` sem espaços e para
  sem mostrar o valor. `registrar` usa o nome do catálogo do tracker
  ("Galaxy S21 Ultra 5G", codinome p3s).

- 2026-12-01 — Kit 27 (0162): `flags2 0x40943041`, o firmware não pede host
  scb, então 0162 corrigiu o layout mas não era a causa. Mesmo quadro: associa,
  `rxnobuf 24192`, nenhuma conclusão de recepção; as buscas funcionam (16
  redes), logo só os quadros destinados ao host se perdem. Fork 0163
  (`2b9b918`): posta 511 buffers de recepção como o bcmdhd (enche o anel até
  `max_host_rxbufs`) e acrescenta ao diagnóstico os `dump` do próprio firmware
  (pcie, pciedev, rxfill, pktpool, lbuf, dma, ampdu). Build run 46761142680.

- 2026-12-01 — Kit 28 (0163): **primeiro quadro recebido pelo host.** Com 511
  buffers postados (como o bcmdhd), depois da associação chegou a mensagem 1
  do handshake WPA2 (`rx 1: 113 bytes … type 888e`) e o driver respondeu a
  mensagem 2. Logo depois o firmware travou (`TRAP 4`, escrita no endereço 0,
  `dfsr 80f dfar 0`) e nenhum ioctl respondeu mais. Fork 0164 (`e8883da`):
  EAPOL sai com prioridade 0, a mesma do flow ring (criado com tid 0; o bcmdhd
  só põe um pacote no anel da sua prioridade) — hipótese para o trap; depois
  de um trap, ioctls falham na hora em vez de esperar 2 s; o trap é
  decodificado (trap_t e textos para onde registradores/pilha apontam).
  Build run 46778439209.

- 2026-12-01 — Kit 29 (0164): igual ao kit 28. A mensagem 1 chegou e foi
  respondida, nenhuma conclusão de envio, e o firmware travou (`TRAP 4`); a
  prioridade não era a causa. O `trap_t` decodificado tem pc = lr = r6 = r7
  num endereço de código, então o `pc` do console pode ser uma segunda falha
  do próprio tratador. Duas lacunas em relação ao bcmdhd: o flow ring era
  criado para `join_bss.bssid`, que fica zerado num join para "qualquer AP"
  se o `WLC_GET_BSSID` não responde (e a resposta nunca era registrada); e o
  driver pede dados estendidos de trap sem dar `host_trap_addr`. Fork 0166
  (`3716488`): endereço do AP pelo `WLC_GET_BSSID` ou pelo evento de link,
  registrado, sem flow ring se continuar zero; endereço do autenticador pela
  origem dos quadros EAPOL; buffer de trap de 4096 bytes; item do flow ring
  registrado em hex. Build run 46791859980.

- 2026-12-01 — Kit 30 (0166): o endereço do AP veio certo do
  `WLC_GET_BSSID`, então o destino zerado não era a causa. O item da mensagem
  2 confere com o `host_txbuf_post_v1` (fase, época, 802.3, um segmento,
  121 bytes). O buffer de trap funcionou: 173 bytes de dados estendidos com o
  mesmo `trap_t`, a pilha (endereços de código do firmware) e o código de
  trap 1. Continua sem conclusão de envio, e o trap só aparece no primeiro
  ioctl depois da espera. Fork 0167 (`28b6934`): vigia o flow ring, as
  conclusões de envio e a flag de TRAP durante a espera, com o tempo desde o
  envio. Build run 46798118291. Para desmontar os endereços da pilha falta o
  binário do firmware (só na sessão, nunca no git).

- 2026-12-02 — Firmware do Wi-Fi desmontado (binário `234e3abe…` só na
  sessão, nunca no git). O trap é uma parada proposital: a função em
  `0x2da448` (chamada de `0x2dc75c`, que está na pilha do trap) mede a folga
  à frente do pacote e, se faltar, registra um evento e cai em `0x261230`
  (`str r3,[r3]` com r3 = 0, a escrita no endereço 0 de todos os traps). A
  mesma função testa o tipo `0x888e` (EAPOL). O `cap` do firmware lista
  `host_sfhllc`, e com isso o bcmdhd 4389 (compilado com `HOST_SFH_LLC`)
  manda todo quadro já convertido no host: 802.3 + LLC/SNAP, flag `0x10` no
  item, `data_buf` no começo do quadro inteiro. Fork 0168 (`4c1d314`) faz o
  mesmo quando o firmware oferece `host_sfhllc`. Kit 31 (0167, kernel
  `6b66341a`) segue pronto para medir o tempo do trap. Build run
  46806300996.

- 2026-12-02 — Kit 32 (0168, kernel `e4a2cfea…`, boot.img `2587e476…`):
  **handshake WPA2 completo**. `host_sfhllc` detectado; as mensagens 2 e 4
  saíram com a flag `0x11` e tiveram conclusão de envio (status 0), sem
  trap; chaves instaladas (par e grupo), `W6 PASS: joined (-44 dBm,
  2462 MHz)`, en0 com link. Tráfego real em seguida: ARP, IPv6, IPv4 (um
  quadro de 328 bytes, provável resposta DHCP); cerca de 10.300 quadros
  enviados e 7.900 recebidos (≈5 MB) em poucos minutos, nenhum descartado.
  No aparelho: ícone de Wi-Fi, "conectado, sem Internet", e o Safari não
  abriu o Google. A rede é de hotel (pode ter portal de login). O log do
  kernel não mostra IP, DNS nem TCP; falta saber onde para. A tela de Wi-Fi
  dos Ajustes ainda leva cerca de 2 min para abrir.

- 2026-12-02 — O relógio do iOS começava em 1970 a cada boot (não há fonte
  de hora), e o ajuste manual se perde ao reiniciar; com a data errada, todo
  HTTPS falha. A rede do hotel não tem portal. Fork 0169 (`23d6613`): lê o
  RTC do PMIC S2MPS23 pelo ACPM (tipo 2, o mesmo canal das teclas), como o
  `rtc-s2mps23.c` da Samsung (pedido RUDR, registros 0x05-0x0B, UTC), e
  acerta o calendário no boot antes do launchd. Só leitura. Build run
  46812934368, kernel `70bd6ef8…`.

- 2026-12-02 — Kit 32 de novo (log 15), com a data e a hora acertadas à
  mão: **Wi-Fi com internet**. O Safari abriu `http://neverssl.com`,
  `https://www.google.com` e o site da Apple (páginas em branco, mas com
  algumas imagens no site da Apple). O log mostra cerca de 35.000 quadros
  recebidos (≈42 MB) e 13.800 enviados, com 454 envios descartados num pico
  de download (fila de envio cheia). Sem trap. Pendências: a senha da rede
  não fica salva entre boots, as páginas aparecem em branco, a tela de Wi-Fi
  demora a abrir e o SoC chegou a 75 °C. O 0169 (relógio) ainda não foi
  testado.

- 2026-12-02 (madrugada) — Tela de Wi-Fi lenta: nos logs 14 e 15, o wifid
  faz o primeiro contato com o en0 por volta de 40 s (CARD_CAPABILITIES e os
  pedidos 96/97, VIRTUAL_IF_ROLE/PARENT, recusados) e depois fica parado até
  cerca de 300 s (pelo relógio do `gpucomp`), em todo boot. Enquanto isso, os
  Ajustes não mostram a lista. Depois disso ele refaz o attach inteiro e os
  scans e o join são rápidos. A causa ainda não aparece no log do kernel.
  Fork `4a643d4`: 0170 põe o tempo desde o boot nas linhas do Wi-Fi; 0171
  registra aos 45/100/180/260 s em que cada thread do wifid espera (tipo,
  timer, continuação e a pilha do usuário, com os endereços da shared cache
  sem slide); 0172 deixa o scaler aceitar `w30r` (o SpringBoard tinha
  transferências recusadas). Kernel `6c1ae9a7…` (run 46819136945), nenhum
  patch novo pulado. Novo workflow `simbolizar.yml`: baixa o IPSW 20H392,
  monta o SystemOS e traduz os endereços com o `ipsw` (testado: run
  46822212331). Kit 34 depende do download do kernel pelo usuário.

- 2026-12-02 — Kit 34 (log 17): o **relógio funciona** (`rtc: … 2026-12-02
  12:48:39`, em UTC; o iOS mostra a hora local, e com "Automático" ligado
  ela continua certa depois de conectar). As transferências `w30r` do
  SpringBoard agora passam, mas as páginas do Safari continuam em branco.
  **Causa da demora do menu de Wi-Fi achada:** as pilhas do wifid,
  simbolizadas pelo `simbolizar.yml` (run 46886984268), mostram uma thread
  em `__wait_for_IOKit_to_quiesce` (SystemConfiguration, chamado por
  `_SCNetworkInterfaceCopyAllWithPreferences`) e as outras presas nela por
  `dispatch_sync`. O wifid fala com o en0 aos 16,9 s e só de novo aos
  313,4 s: ele espera o registro do IOKit ficar quieto. A raiz do registro
  fica "ocupada" até o daemon do IOKit (`driverkitd` no iOS) se apresentar,
  e o driverkitd é morto pelo jetsam no boot em todos os logs (14-17):
  `ns 1 rc 0x7`, limite de memória por processo. Fork `f62bb06`: 0173 libera
  essa espera aos 30 s se o daemon não apareceu (e registra quem ainda está
  ocupado); 0174 dá ao driverkitd quatro vezes o limite de memória.
  O AegirPoster (fundo da tela de bloqueio) entra em loop de crash
  (`NSInvalidArgumentException`, mais de 50 vezes); fica para depois.

- 2026-12-02 — GPU, com o seu aval: a pasta `tools/linux-mesa-ios` do
  port do S21+ (jimmycarles, commit `f4de1cf`, MIT) foi copiada para o fork,
  junto com um workflow `mesa-ios.yml` que só compila. O build deu verde
  (run 46897465950) e gerou 8 binários arm64: Mesa 26.2.4 com Panfrost (EGL,
  GLESv2, gallium), `libs21drm`, `libs21eagl` e `s21-gpu-test`. Cinco deles
  saíram idênticos, byte a byte, aos da versão V33 do S21+. O fork 0175 traz
  a injeção do `libs21eagl` no backboardd (o patch do PR #131, agora no lugar
  certo); ele não faz nada até o dylib existir na raiz. Falta decidir como
  levar os dylibs para a raiz do iOS no celular.

- 2026-12-02 — GPU: caminho para levar os arquivos ao celular sem uma raiz
  nova. Fork 0176 (`33edfbd`): com o boot-arg `s21drop=BLOCO`, o kernel lê
  um pacote gravado pelo Android no trecho do iOS (16 MiB depois do fim da
  imagem, depois do blob do Wi-Fi) e copia cada arquivo para `/usr/bin` da
  raiz antes do launchd, conferindo o SHA-256 antes e depois. Arquivos que
  já estão iguais ficam como estão; nada é apagado. O
  `lab/s21xnu-p3s/gpu/gpu_drop_write.py` monta e grava esse pacote só com os
  8 arquivos do artefato `mesa-ios-p3s` (hashes fixados), simulando por
  padrão e gravando com `--confirmar GRAVAR-GPU`. Kernel `073e6c75…`
  (run 46901638424) com 0173-0176. Bloco do pacote nesta raiz: 54743040.

- 2026-12-02 — Kit 35 (log 18; o começo do log se perdeu, o anel guardou
  1746 linhas): a partir de 100 s a raiz do IOKit já não está ocupada, mas o
  wifid continua parado até 314 s. O que ele espera é outra coisa: o
  InterfaceNamer do configd (código aberto, `ifnamer.c`) só avisa "IOKit
  quieto" depois de abrir um serviço `IONetworkStack`; sem ele, espera o
  tempo-limite inteiro de 300 s. Essa classe é do IONetworkingFamily, que
  este kernel não tem. Fork 0177 (`883491b`) publica um `IONetworkStack`
  mínimo. O registro do wifid agora fica só aos 30 e aos 100 s, para não
  empurrar o começo do log para fora.

- 2026-12-02 — Kit 36 (log 19): **menu de Wi-Fi resolvido.** O configd abre
  o `IONetworkStack` do 0177 (`netstack: opened by pid 35`), e o wifid fala
  com o en0 aos 22,3 s e começa a procurar redes aos 23,2 s (antes, 313 s).
  O driverkitd não morre mais: o 0174 subiu o limite dele de 6 para 32 MB.
  O loop de crash do AegirPoster também sumiu. A GPU ainda não foi testada
  (`drop: no pack`).

- 2026-12-02 — Kit 36 com o pacote da GPU (log 20): **o Mesa rodou dentro do
  iOS.** O backboardd carregou a EAGL, criou o contexto OpenGL ES 3.1 na
  Mali-G78 MC14 (Panfrost) e mandou trabalho para a GPU. Mas travou ao
  desenhar o primeiro quadro (NULL+0x30). Simbolizado (o `simbolizar.yml`
  agora aceita `Imagem+0xN`): `IOSurfaceClientGetBulkAttachments`, chamado
  pelo `wrap_buffer` do QuartzCore a partir do `GLESContext::retain_image`.
  É o mesmo travamento que o S21+ corrigiu no patch 0146 dele. Depois do
  limite de tentativas, o backboardd voltou ao modo antigo (a tela que você
  viu). Fork 0178/0179 (os 0146/0147 do S21+, sem mudanças) e 0180 (os
  limites e a recuperação de tabelas da GPU do S21+). Kernel `bb8041c3…`
  (run 46923995230).

- 2026-12-02 — Kit 37 (log 21): **a interface do iOS desenhada pela GPU.**
  Com o 0178, o backboardd não trava mais: ele desenha pela Mali-G78 com o
  Mesa, quadro após quadro (mais de 780 no log), em cerca de 22 ms por quadro
  depois de 600 quadros. Os ícones vêm das texturas certas. Você: "funcionou
  ok". Um limite apareceu: a memória das tabelas de página da GPU encheu
  (`pool exhausted: used=256 of 256`, depois `bo map failed`). O kit 38 sobe
  com `mali_pages=512`, o máximo da janela de 2 MiB, como no S21+.

- 2026-12-02 — Kit 38 (log 22): **mali_pages=512 resolveu o limite.** Nenhum
  `pool exhausted` nem `bo map failed` em mais de 3400 quadros; 18,4 ms por
  quadro em média depois de 3000 quadros, 19,4 ms depois de 3400. Você: "está
  rápido", com travadinhas ao abrir alguns aplicativos e uma área preta em
  volta do relógio no Fotos que sumiu ao reabrir. (Correção em 02/12, log 27: aqui
  estava escrito que um envio à GPU esperou 7,1 s e 16,8 s pela trava do
  driver; o contador `lock max=16779538 ns` é em nanossegundos: 16,8 ms, uma
  cópia de tela, não uma travada.) Causa provável: criar um buffer
  da GPU (11,5 MB de memória fixa zerada para uma tela cheia) e fixar as
  páginas de uma IOSurface eram feitos com essa trava segurada, e isso pode
  esperar segundos por memória livre justo quando um app abre. Fork 0181: esse
  trabalho de memória agora acontece antes de pegar a trava, e qualquer posse
  da trava acima de 100 ms vai para o log (`long hold: ...`), para o próximo
  teste mostrar se sobrou alguma e de onde vem. `sweetmalilock=0` volta ao
  comportamento antigo. Kit 39 = kit 38 + 0181.

- 2026-12-02 — Kit 39 (log 23): **o 0181 funcionou; apareceram mais duas
  causas.** Não há mais posse longa da trava da GPU ao criar ou importar
  buffers. Sobrou uma: liberar um buffer de tela cheia segurava a trava por
  ~200 ms (`long hold: destroy ... 197-226 ms`), porque a verificação "a
  tabela de páginas ficou vazia?" relia a tabela inteira a cada página
  liberada (memória lenta de dispositivo). E a sessão toda rodou com os
  clocks travados no mínimo: o registrador de temperatura da bateria guarda
  o último valor do Android (48,8 °C, de uma carga quente) e o iOS não o
  atualiza, então o nível térmico 3 ficou ligado o tempo inteiro (CPU ~1 GHz,
  GPU 130 MHz; trabalho da GPU 4x mais lento que no log 22). Você viu de novo
  a faixa preta sobre o relógio no Fotos e listras horizontais rápidas nas
  animações. Fork 0182 (uma temperatura de bateria parada por 2 min deixa de
  limitar os clocks; os limites pelos sensores do próprio SoC continuam) e
  0183 (a verificação começa ao lado da entrada liberada). Kit 40 = kit 39 +
  0182 + 0183; kit 40b = o mesmo com os 8 núcleos (`cpus=8`); hoje o iOS usa
  4 núcleos, que são os 4 Cortex-A55 (os pequenos), e 2 GB dos 12 GB de RAM.

- 2026-12-02 — Tracker: evidências da GPU em
  `docs/references/tracker-s21u-20261202-gpu.md` (`e1a7871`) e o script
  `lab/s21xnu-p3s/tracker/iosonand-gpu-20261202.sh` para rodar no Termux:
  `gles` e `gpu` → works, registro da GPU (gles, Mesa Panfrost, 18,4-19,4 ms
  de GL por quadro no log 22), três problemas de GPU abertos (travadinhas,
  faixa preta no Fotos, listras) e o detalhe do Wi-Fi atualizado (lista em
  ~23 s, relógio pelo RTC). Este ambiente não alcança o tracker (proxy
  recusa), então o envio é feito no aparelho com a chave digitada lá.
  Kits 40/41/42 (kernel `83e79d05…`): `9adfbc6a…`, `9caf70a8…`, `7b5857eb…`.

- 2026-12-02 — Tracker atualizado pelo script no Termux (19:05 UTC): `gles`
  unknown → works (histórico 1706), `gpu` in-progress → works (1707), `wifi`
  continua works com o detalhe novo (1708); registro da GPU `gles` (Mesa
  Panfrost, 51-54 fps de tempo de render, nota explícita); problemas de GPU
  abertos 16 (travadinhas, slow), 17 (faixa preta no Fotos, black-ui) e 18
  (listras, artifacts); melhor resultado do repositório atualizado. Tudo lido
  de volta pelo próprio script. Quando o kit 40 confirmar o 0183, o problema
  16 pode ir para `fixed` (`gpu-issue-set s21-ultra-5g 16`).

- 2026-12-02 — Kit 40 (log 24): **0182 e 0183 confirmados.** `chg: battery
  temp 44.8 C unchanged for 120 s ... no clock cap from it`; nenhum `long
  hold` mesmo liberando vários buffers de tela cheia. 13,1-14,0 ms de GL por
  quadro (log 22: 18,4-19,4; log 23 com clocks travados: 42-45); a cópia
  para a tela caiu para 4 ms. Você: rápido, apps abrem rápido; as listras e a
  faixa preta no relógio continuam. Os 4 núcleos em uso (os A55) ficam em
  100% enquanto os A78/X1 sobem o clock à toa: o kit 41 (8 núcleos) é o
  próximo passo natural. Listras: com a cópia em 4 ms elas ficaram, então a
  lentidão não era a causa. O painel funciona em modo comando e a DECON envia
  o framebuffer a cada TE, enquanto a cópia da GPU escreve nele em outro
  momento (timer de software) e fora de ordem de linhas: uma transferência no
  meio da cópia manda linhas de dois quadros (hipótese; próximo patch:
  segurar o gatilho TE durante a cópia ou alternar dois buffers).

- 2026-12-02 — Kit 41 (log 25): **8 núcleos estáveis.** Sem reinício depois
  do desbloqueio; a sessão passou de 7 min e terminou com Vol+/Vol-. O
  escalonador põe as threads nos 3 A78 + X1 (`recommended cores 0xf0`, os A55
  ficam parados). 11,2-13,1 ms de GL por quadro (kit 40: 13,1-14,0).
  Esquentou carregando: até 92-93 °C nos núcleos grandes, e a proteção pelos
  sensores do SoC baixou os clocks e o carregamento (500 mA) como devia.
  Vários processos de extensão/Siri foram encerrados por falta de memória:
  o kit 42 (4 GB) é o próximo teste.

- 2026-12-02 — Kit 42 (log 26): **4 GB de RAM funcionando.** Os buffers da GPU
  já vêm de acima do antigo limite de 2 GB, sem erro de memória e sem nenhum
  processo encerrado (no kit 41 eram vários). 9,8 ms de GL por quadro (41:
  11,2-13,1; 40: 13,1-14,0); o Wi-Fi sobe em 11 s (era 17 s). Fora do
  carregador, 60-75 °C e sem limitação térmica. Você: "igual a um foguete da
  NASA"; travou uma vez ao abrir o Safari e voltou. (Correção em 02/12, log 27:
  aqui estava escrito "uma espera de 16,8 s pela trava da GPU"; o contador é
  em nanossegundos, eram 16,8 ms, uma cópia de tela. A causa da travada do
  Safari não aparece nesses números.) Próximo kernel: registro com horário e
  sem limite, e o patch do gatilho TE para as listras.

- 2026-12-02 — Fork 0184 (run 46971082273, kernel `70973ba7…`): **cópia para
  a tela só entre envios do painel.** Com `sweette=1`, a cópia da GPU segura o
  gatilho TE da DECON (TRIG_CON bit 4), espera um envio em andamento acabar
  (GLOBAL_CON bit 5, no máximo 17 ms), copia e libera com o pedido de
  atualização de sombra (SHD_REG_UP_REQ bit 31), como o patch 0004 do lab faz
  no boot. Layout dos registradores igual ao da DECON do GS101 (Google
  `cal_9845/regs-decon.h`), cujos bits batem com os que o 0004 achou neste
  aparelho; o significado do bit de ocioso aqui ainda não está provado (as 8
  primeiras cópias registram os valores; sem o bit em 32 cópias, a espera é
  desligada). Também: toda posse da trava da GPU acima de 100 ms e espera
  acima de 1 s vão para o log com horário e processo, sem o limite de 32
  linhas. Kit 43 = kit 42 (8 núcleos, 4 GB) + 0184 + `sweette=1`.

- 2026-12-02 — Tracker: evidências dos kits 40-42 em
  `docs/references/tracker-s21u-20261202-perf.md` (`366da80`) e o script
  `lab/s21xnu-p3s/tracker/iosonand-perf-20261202.sh` (rodar no Termux):
  detalhe da GPU atualizado, `thermal` → in-progress, registro da GPU com
  9,8-13,1 ms por quadro, problema 16 (travadinhas) → fixed, problema novo
  para a travada rara do Safari, melhor resultado (8 núcleos, 4 GB) e uma
  atualização de progresso na página do aparelho. Merge dos PRs: o do fork
  (#4) foi recusado pelo classificador de ações deste ambiente; o #130 ainda
  espera a revisão automática do head atual (AGENTS.md).

- 2026-12-02 — Kit 43 (`10212932…`): kernel `70973ba7…` (0184, conferido pelo
  hash e pelas marcas `gpucomp te: on` e `long %s: %s` no binário), 8 núcleos,
  `--ram-mb 4096`, `sweette=1`; linha de comando com 481 bytes.

- 2026-12-02 — Tracker: `iosonand-perf-20261202.sh` rodou no Termux sem
  erro: `gpu` (histórico 1722), `thermal` → in-progress (1723), registro da
  GPU 76-102 (9,8-13,1 ms por quadro), problema 16 → fixed, problema 19 novo
  (travada rara ao abrir o Safari), melhor resultado do fork 768 (8 núcleos,
  4 GB) e atualização 44 na página do aparelho. Textos já velhos que ficam
  para o próximo script: a causa do 16 ainda diz que o 0183 não foi
  confirmado, e a do 18 diz o mesmo do 0182 (ambos confirmados nos logs
  24-26). O log copiado nesta rodada ainda era o 26 (kit 42): o kit 43 não
  tinha rodado.

- 2026-12-02 — Log 27 (kit 43, 0184 com `sweette=1`): o portão do TE funciona
  como planejado. Em 3900 cópias, o bit de ocioso apareceu antes de todas,
  sem nenhum estouro de tempo; espera média de 1,3 ms e máxima de 6,6 ms.
  Isso bate com uma transferência para o painel de ~6,6 ms em cada quadro de
  16,7 ms. A trava da GPU nunca foi segurada nem esperada por mais de 24 ms
  no boot inteiro, e nenhuma linha "long" apareceu.
  **Correção:** os valores `lock max`/`job max` do S21DRM são em
  nanossegundos. As "esperas de 7,1 s e 16,8 s" citadas desde o log 22 (aqui,
  no NOTES do fork, nos textos do 0181/0184 e no problema 19 do tracker) eram
  7,1 ms e 16,8 ms, uma cópia de tela. Corrigido nos arquivos (fork
  `136782b`); o tracker será corrigido no próximo script. A travada do Safari
  continua sem causa conhecida. GL: 13,6-14,2 ms por quadro (kit 42: 9,8);
  esta sessão esquentou carregando (4 vezes "HOT" entre 140 e 160 s) e a
  espera do TE acontece com a trava da GPU segurada. Falta saber pelo
  usuário: as listras sumiram? As animações pularam quadros (um TE que cai
  durante a cópia é pulado)? Novos: crash do identityservices (SIGBUS, ~24 s)
  e do Ajustes (SIGSEGV, 150,7 s).

- 2026-12-02 — O Ajustes fechou ao tocar em Notificações (é o SIGSEGV de
  150,7 s do log 27; a primeira queda, a que tem o backtrace, ficou na parte
  perdida do log). Fork 0185 (`7fc4461`, CI rodando): as linhas `bo
  create/map/free` (uma por buffer, enchiam o log em ~25 s) viram contagens
  no resumo da cópia de tela (`sweetbolog=1` volta ao antigo), para o log
  guardar a sessão inteira; e o portão do TE passa a contar quantas vezes o
  HW_TE_CNT anda com o gatilho mascarado, o que mede se a máscara pula
  atualizações do painel (engasgo). Kit 44 = kit 43 + 0185, mesmos
  parâmetros.

- 2026-12-02 — Tracker: página do aparelho conferida. Evidência nova em
  `docs/references/tracker-s21u-20261202-te.md` (`aabd16e`): kit 43/log 27
  e a correção ns/s. Script `lab/s21xnu-p3s/tracker/iosonand-fix-20261202.sh`
  (rodar no Termux): detalhe da GPU (0184 já rodou), problema 19 com título e
  causa corrigidos (16,8 ms, não 16,8 s), causa do 16 corrigida, causa do 18
  com o que o 0184 fez, melhor resultado do fork s21xnu e a linha de resumo do
  aparelho (`device-set --best-result`; se o tracker recusar, o script avisa e
  segue).

- 2026-12-02 — Tracker: `iosonand-fix-20261202.sh` rodou sem erro. GPU
  (histórico 1725, kits 37-43), problemas 19 (título e causa corrigidos), 16
  (causa corrigida) e 18 (o que o 0184 fez) atualizados; melhor resultado do
  fork s21xnu (id 769) e a linha de resumo do aparelho (`device-set
  --best-result`, aceito para o mantenedor). O "status: unknown" do aparelho
  não tem opção no `device-set`.

- 2026-12-02 — Kit 44 (`2b9e8f39…`): kernel `b2063039…` (0181-0185, CI
  `46983332424`, conferido pelo hash e pelas marcas `gpucomp bo: %llu
  created`, `it moved during`, `sweetbolog`), mesmos parâmetros do kit 43
  (8 núcleos, `--ram-mb 4096`, `sweette=1`); linha de comando idêntica.

- 2026-12-02 — Log 28 (kit 44): **as listras sumiram** (relato do usuário),
  com o 0184 ligado (`sweette=1`): 2700 cópias, ocioso em todas, nenhum
  estouro; espera média 1,2-1,3 ms. O `HW_TE_CNT` conta os TE do painel
  (+3286 entre 119 e 173 s, ~61 Hz) e andou durante 25% das cópias: nesses
  quadros o painel manteve o último quadro inteiro e o novo saiu no TE
  seguinte. GL 9,1-10,0 ms por quadro fora do carregador. A faixa preta no
  relógio aparece no Fotos e em outros apps depois de abrir e fechar rápido.
  O Ajustes foi fechado pelo alternador antes do SIGSEGV em Notificações, e
  por isso a queda veio sem backtrace. Fork 0186 (`a515047`, CI rodando):
  backtrace na primeira queda por sinal de cada processo mesmo depois de um
  kill; menos linhas do EAGL no log (`sweetuserlog=1`); taxa de TE em Hz; e
  uma sonda que registra com horário quando a área do relógio fica preta
  (`fb band: ...`). Tracker: evidência em
  `docs/references/tracker-s21u-20261202-stripes.md` (`d31b168`) e o script
  `lab/s21xnu-p3s/tracker/iosonand-stripes-20261202.sh` (problema 18 →
  fixed, título/causa do 17, detalhe da GPU, atualização na página).

- 2026-12-02 — Itens 1 e 2 do Jesvi-iOS (ideia e método; nenhum código
  deles): fork 0187 (`a96aae6`, CI `46997244568`). **Térmico em degraus:**
  a zona de CPU mais quente e a da GPU dão um degrau cada (78/82/86/92 C,
  soltos 4 C abaixo); cada degrau tira um nível do topo da escada daquele
  grupo no governador, e só o degrau 4 é o corte total de antes
  (`sweettsteps=0` volta ao antigo). **Temperatura real da bateria:** no
  S21 Ultra o termistor não está no ADC do processador (como no S20), e sim
  no GPADC do PMIC S2MPS23, lido pelo ACPM no canal 14 (DTS do p3s:
  `battery,thermal_source = ADC`, `adc-temp` = canal 5; driver
  `s2mps23_adc.c` do kernel da Samsung, Exy2100-LOS `1c0a146`). Cinco
  leituras, descarta a maior e a menor, tabela da DTS. Ela passa a valer
  para os níveis térmicos da bateria e para o iOS; o FG TEMP (parado) fica
  de reserva (`sweetbattadc=0` volta ao antigo). Carregador (canal 4) e
  porta USB (canal 1) vão para o log uma vez por minuto. Kit 45 = 0186 +
  0187.

- 2026-12-02 — Kit 45 (`d6a24c1c…`): kernel `49e02239…` (0181-0187, CI
  `46997244568`, conferido pelo hash e pelas marcas `dvfs tmu: step cpu`,
  `chg: battery thermistor (PMIC GPADC ch 5)`, `fb band:`, `user lines
  dropped`), mesmos parâmetros e linha de comando do kit 44.

- 2026-12-02 — Log 29 (kit 45, carregando): **o térmico em degraus
  funcionou**. Os núcleos grandes pararam em 80 C (no kit 43, no mesmo uso,
  chegaram a 86 C com quatro cortes totais em 20 s); só o degrau 1 entrou.
  GL de 7,8-8,8 ms por quadro, o melhor até agora. O GPADC responde: o
  carregador (canal 4) e a porta USB (canal 1) dão temperaturas plausíveis,
  mas o canal 5 (bateria, pela DTS) leu 3930, além do fim da tabela, e o iOS
  recebeu -20,0 C. Fork 0188 (`5d60793`, CI `47006598264`): leitura fora da
  tabela não vale e volta ao FG TEMP, e os 13 canais vão uma vez para o log.
  O TE do painel mede 60,35-60,40 Hz contra o vsync de 60,00 Hz do software.
  A queda do Ajustes agora veio com backtrace: o CoreImage chamou um ponteiro
  nulo ao desenhar um ícone (MobileIcons). A faixa preta apareceu 2 vezes,
  mas a sonda não marcou: o formato ou a posição não batem com os pontos
  medidos. O rapportd caiu no boot com SIGBUS, como o identityservices no
  log 27.

- 2026-12-02 — No Android, o mesmo aparelho lê o mesmo: `batt_temp=-200`
  (-20,0 C), `batt_temp_adc=3926`; carregador 38,8 C (adc 1382), USB 33,2 C
  (adc 1646). O GPADC cru do Android (canais 0-12: 1219 1645 1358 690 1381
  3932 2722 2758 1636 1626 2758 1552 200) bate com o que o kernel do iOS leu.
  O termistor da bateria está aberto neste aparelho (bateria sem o sensor,
  ou contato), não é erro do 0187; o 0188 volta ao FG TEMP nesse caso.

- 2026-12-02 — A faixa preta, pelo usuário: um retângulo preto só sobre o
  relógio (topo esquerdo), que fica até fechar o app ou voltar à home. A
  sonda do 0186 exigia preto em toda a faixa x 40-300 e não disparou. Fork
  0189 (`fc3203a`): 96 pontos dentro da caixa do texto do relógio (x
  120-210, y 55-85); todos pretos, com a linha abaixo da barra não toda
  preta, marcam o começo, e a linha do log traz a extensão do retângulo.
  Testado no host com barras claras e escuras (sem alarme falso) e com uma
  caixa preta. O CI do 0188 foi cancelado e substituído pelo
  `47007803585` (0188 + 0189). Kit 46 = 0188 + 0189.

- 2026-12-02 — Kit 46 (`d935ff4e…`): kernel `a10566f8…` (0181-0189, CI
  `47007803585`, conferido pelo hash e pelas marcas `fb band: black box`,
  `outside the battery table`, `gpadc raw ch0-12`), mesmos parâmetros do
  kit 45. O usuário perguntou de 120 Hz: o painel suporta; falta enviar os
  comandos de modo pelo DSI, avisar o iOS e caber em 8,3 ms por quadro (hoje
  ~8 ms de GL + ~5 ms de cópia). Ordem combinada: tela direta (DPP lendo a
  imagem do iOS, dois buffers) antes de 120 Hz.

- 2026-12-02 — Log 30 (kit 46), foto e vídeo: o 0188 funcionou (`GPADC ch 5
  reads 3926, outside the battery table ... FG TEMP 35.6 C kept`; GPADC cru
  igual ao do Android). O TE ficou em 60,34-60,42 Hz. A faixa preta
  apareceu no Fotos. Medida nos quadros do vídeo, na imagem do iOS (1125 x
  2436 px), a faixa ocupa x 73-197, y 38-89; o texto do relógio ocupa x
  79-203, y 48-84. A sonda do 0189 ia até x 210, além da borda direita da
  faixa, e não disparou. Fork 0190 (`f89eebc`, CI `47014346969`):
  - a sonda olha dentro da faixa (x 100-180, y 55-80, 102 pontos escuros) e
    exige uma caixa: a área escura precisa terminar perto nos quatro lados.
    Um fundo ou uma foto preta não contam;
  - as linhas `gl-at:` do EAGL (`gltrace_place`: textura, formato,
    programa, cor e blend de cada desenho sobre o relógio) ficam guardadas
    inteiras no kernel (as últimas 48), em vez de serem cortadas em 152
    caracteres e de encherem o log;
  - a primeira faixa congela essas linhas, e o reboot por vol+ vol- as
    imprime no fim do log.
  Testado no host. O kit 47 usa `gltrace_at=20 gltrace_frames=4000000000
  gltrace_place=100,55,180,80`.

- 2026-12-02 — Queda do Ajustes > Notificações (só leitura, nada
  importado): o backtrace (`pc 0x0`, CoreImage, chamado pelo MobileIcons)
  bate com o que o Jesvi-iOS documentou (docs/ru/metal.md, seção 7,
  `1b184e5`). No iOS 16, o CIContext padrão vai pelo caminho OpenGL ES e,
  sem EAGLContext no processo, `CI::GLContext::init()` chama um ponteiro
  nulo. Aqui o libs21eagl só entra no backboardd, então o Ajustes não tem
  EAGLContext. Não confirmado: falta o shared cache para dar nome ao
  endereço.

- 2026-12-02 — Kit 47 (`c21bef7c…`): kernel `3b2a5b48…` (0181-0190, CI
  `47014346969`, conferido pelo hash e pelas marcas `gl-at kept` e `black
  box over the clock`). Mesmos parâmetros do kit 46, mais `gltrace_at=20
  gltrace_frames=4000000000 gltrace_place=100,55,180,80` (linha de comando
  com 549 de 608 caracteres). Teste: abrir e fechar apps até a faixa
  aparecer, deixá-la uns 5 s e terminar com vol+ vol- por 3 s, que imprime
  as linhas congeladas.

- 2026-12-02 — Log 31 (kit 47): **a faixa preta foi pega.** A sonda do 0190
  disparou duas vezes (74,1 s e 82,6 s), com a caixa em x 79-198, y 55-107,
  preto puro, bordas brancas. O reboot por vol+ vol- imprimiu as linhas de
  desenho congeladas. Em cada quadro, um único desenho cobre exatamente a
  caixa: o do próprio texto do relógio (programa de tinta alfa, cor preta,
  blend pré-multiplicado). A textura usada estava vazia (0 x 0), e o
  OpenGL ES lê textura vazia como preto opaco, então o retângulo inteiro do
  texto sai preto. Meio segundo antes, essa textura era a cópia sem cópia
  da IOSurface do texto do relógio. Ainda não se sabe por que ficou vazia
  (nome apagado e reaproveitado, ou ligação perdida entre os contextos GL
  por thread).
- EAGL V34 (fork `2877fcd`, mesa-ios run `47024838673`): antes de cada
  desenho do CoreAnimation que usa a unidade 0, pergunta o tamanho da
  textura ligada de verdade nessa thread. Se a ligação se perdeu, liga de
  novo. Se a textura está vazia, não desenha: o relógio some nesses quadros
  em vez de virar caixa preta. As 14 primeiras ocorrências vão para o log
  com o histórico do nome da textura. Só o `libs21eagl.dylib` mudou
  (`46790c15…`); os outros sete arquivos do artefato são os mesmos bytes, e
  o `gpu_drop_write.py` foi atualizado com esse hash. Kit 48 (`87bbbefa…`):
  mesmo kernel do 47, sem o trace por área.

- 2026-12-03 — Log 32 (kit 48 + EAGL V34): **sem faixa preta**, mas o
  relógio some no lugar dela. O V34 pulou 256 desenhos com textura vazia
  até o quadro 1032 e não houve ligação perdida entre threads. O histórico
  mostra que, no quadro 156, o CoreAnimation pôs uma superfície de tela
  cheia (IOSurface 57) na textura 61, desenhou nela e **apagou** a 61. Do
  quadro 157 em diante, ele continua ligando a 61 para desenhar o relógio,
  e um nome apagado e ligado de novo vira uma textura vazia. Quatro
  eventos por textura não bastaram para ver o que a 61 era antes. Nesse
  teste os quadros ficaram em 32-37 ms porque o celular ligou quente do
  carregamento (FG TEMP 46 C) e os clocks ficaram limitados até ~130 s.
- EAGL V35 (fork `d68ab58`, mesa-ios `47031412168`, libs21eagl
  `051526f1…`): 10 eventos por textura, repetições contadas, e também os
  `glGenTextures` e os anexos a framebuffer; uma linha por episódio.
  `gpu_drop_write.py` atualizado com o novo hash.

- 2026-12-03 — Log 33 (kit 48 + EAGL V35): a história inteira, igual nos
  seis episódios. A textura do relógio fica ligada por minutos e o
  CoreAnimation a apaga quando a barra de status sai da tela. Ao abrir ou
  fechar um app, a "foto" da tela ganha uma textura nova, e o Mesa devolve
  na hora o número que acabou de ser liberado (ela é usada e apagada; o
  número é devolvido de novo). No quadro seguinte, o relógio é desenhado
  pedindo o número antigo, sem nada carregado nele. Quadros de 8,3-8,6 ms.
- EAGL V36 (fork `06005b9`, mesa-ios `47035890919`, libs21eagl
  `96fc7ea3…`): uma textura pequena (até 512x512) que o CoreAnimation
  apaga fica viva com o mesmo número até passar 300 quadros sem uso (no
  máximo 32). Assim o número não é reaproveitado, e o relógio encontra a
  imagem dele. `glkeep=0` desliga. `gpu_drop_write.py` atualizado.

- 2026-12-03 — Log 34 (kit 48 + EAGL V36): o relógio continua sumindo, e
  nenhuma textura guardada foi pedida de novo. Os dez episódios seguem a
  mesma sequência: o nome já tinha sido apagado de verdade antes; a "foto"
  da tela (IOSurface 73) o pega, é usada e apagada; o nome é entregue de
  novo; e no quadro seguinte um programa desenha com ele vazio. Sobram duas
  explicações: (A) referência velha a uma textura apagada há muito tempo,
  ou (B) textura nova cuja imagem nunca chega.
- EAGL V37 (fork `3e3ff59`, mesa-ios `47038749725`, libs21eagl
  `af42b0a4…`): cada programa lembra com qual textura desenhou da última
  vez que deu certo, e o log diz qual das duas é. A guarda passou para 3600
  quadros, 128 texturas e 32 MB. `gpu_drop_write.py` atualizado.
- Fork 0191 (`c9a45ff`): com o termistor da bateria aberto, a temperatura
  da bateria (o FG TEMP que o Android deixou) não limita mais os clocks
  desde o primeiro ciclo. No log 32 ela travou os clocks por 130 s ao ligar
  quente. Fork 0192 (`d65c9f7`): o log diz se cada camada da tela é um
  bloco físico contínuo, o primeiro passo para a tela sem cópia (e para
  120 Hz). CI do kernel `47039431990`.
- 2026-12-03 — CI do kernel `47039431990` passou: `5fbded6d…` (0181-0192).
  Kit 49 sai quando o arquivo chegar: mesmos parâmetros do kit 48.
- 2026-12-03 — Kit 49 (`00823ea0…`): kernel `5fbded6d…` (0181-0192,
  conferido pelo hash e pelas marcas do 0191/0192), mesmos parâmetros do kit
  48. Para testar junto com o pacote EAGL V37.
- 2026-12-03 — Log 35 (kit 49 + V37): o relógio some porque o programa
  dele desenha com uma textura recém-criada que nenhuma função que o EAGL
  troca preenche. Suspeita: o `-texImageIOSurface:` de 8 argumentos do
  `EAGLContext`, que ainda era o da Apple. Pacote EAGL V38 (fork `63afff2`,
  run `47102531600`, `libs21eagl` `863fae34…`) troca esse método também e
  lista no log os métodos do `EAGLContext`. Os outros sete arquivos são os
  mesmos bytes. Testar com o kit 49 (kernel igual).
- 2026-12-03 — Tracker: "Keyboard input" marcado `works` (teclado na tela;
  evidência em `docs/references/tracker-s21u-20261203-keyboard.md`, commit
  `b2dbc90`). Teclados USB/Bluetooth, S Pen e ditado não testados.
- 2026-12-03 — Log 36 (kit 49 + V38): o relógio voltou, mas a tela ficou
  ~50% mais lenta e o fundo da Biblioteca de Apps ficou branco. O log não
  tem nenhuma linha `hakios-gl`: o V38 nunca rodou. A função nova ficou entre
  `__attribute__((constructor))` e `install()`, então o iOS desenhou tudo na
  CPU (backboardd 113-252% de CPU contra 14-37% no log 35; cópias de 7,6-11 ms
  contra 4,4 ms; 900 de 900 com flush completo; CPUs a 92-96 °C). O relógio
  visível não prova nada sobre o método de 8 argumentos. EAGL V39 (fork
  `d1db812`, run `47108105467`) corrige e o build agora recusa esse erro.
- 2026-12-03 — Pacote EAGL V39 (run `47108105467`, `libs21eagl`
  `0e7cdc43…`; os outros sete iguais). Testar com o kit 49.
- 2026-12-03 — Log 37 (kit 49 + V39): a GPU voltou (fundo da Biblioteca
  desfocado), o relógio continua sumindo, e o backboardd caiu uma vez aos
  138 s dentro do glDrawElements do Mesa (cópia de índices a partir do
  endereço 0; `my_glDrawElements+0x390`, símbolo achado no dylib enviado).
  O método de 8 argumentos não é chamado pelo backboardd, então não é ele
  que preenche a textura do relógio. Calor: 84-90 °C, quadros de 10-14 ms,
  carregando. EAGL V40 (fork `e36ea1f`, run `47119229248`): pula esse draw
  e registra, registra as recusas silenciosas de texImageIOSurface e
  attachImage, e escreve a lista de métodos no quadro 600 (linhas gl-at).
- 2026-12-03 — Pacote EAGL V40 (run `47119229248`, `libs21eagl`
  `331740f7…`; os outros sete iguais). Testar com o kit 49, curto e sem
  carregador.
- 2026-12-03 — Log 38 (kit 49 + V40, sem carregador): ~5 min sem crash,
  quadros de 11-13 ms, 72-86 °C. A proteção da V40 não precisou agir e
  nenhuma chamada foi recusada. A lista de métodos do EAGLContext (25) não
  tem outro que preencha texturas, e o de 8 argumentos foi chamado 0 vezes.
  No vídeo, o relógio aparece, e os botões da Central de Controle têm ícone
  durante a animação e ficam brancos quando ela termina. Na V38, desenhada
  na CPU, os botões estavam certos, então o problema é o caminho da GPU. A
  barra de abas do Fotos também ficou sem ícones. EAGL V41 (fork `2f81656`,
  run `47126046247`) registra as 24 chamadas feitas logo depois do primeiro
  bind de cada textura nova.
- 2026-12-03 — Pacote EAGL V41 (run `47126046247`, `libs21eagl`
  `d2a5a6a0…`; os outros sete iguais). Testar com o kit 49.
- 2026-12-03 — Log 39 (kit 49 + V41): entre o segundo glGenTextures do
  snapshot e o desenho vazio, o iOS não faz nenhuma chamada sobre a textura
  ("40 bound new at f636, then 1 call: DrawElements"). Então o desenho é do
  nome antigo, a textura do snapshot apagada no quadro anterior, e o Mesa
  entrega esse nome de novo na hora. A V36 só guardava texturas pequenas, e
  essas são do tamanho da tela e usam a memória da IOSurface. EAGL V42 (fork
  `ad0c5c2`, run `47131808840`) guarda também essas texturas, por 120
  quadros e no máximo 8 de cada vez.
- 2026-12-03 — Pacote EAGL V42 (run `47131808840`, `libs21eagl`
  `b8afff2a…`; os outros sete iguais). Testar com o kit 49.
- 2026-12-03 — Log 40 (kit 49 + V42): o relógio não sumiu, mesmo tentando.
  O kernel não guardou nenhuma linha gl-at, nem desenho vazio nem nome
  guardado sendo usado de novo. Então o caso do snapshot pode só não ter
  acontecido, e falta confirmar que foi a V42. Os botões da Central de
  Controle continuam brancos com o painel todo aberto. Puxando devagar, os
  ícones aparecem. Como não houve desenho vazio, a causa é outra: o material
  ou a vibração. `gpu_drop_write.py --gl-args` grava /usr/bin/s21-gl.args no
  pacote, que a V43 (fork `18e0ee7`) lê. Assim dá para ligar a sonda
  gltrace_place sobre um botão sem outra imagem de boot.
- 2026-12-03 — Pacote EAGL V43 (run `47152711239`, `libs21eagl`
  `014fea30…`; os outros sete iguais). Teste com a sonda sobre o botão do
  avião: `--gl-args 'gltrace=1-99999 gltrace_place=205,448,235,478
  gltrace_look=1'`, terminando com a Central de Controle aberta.
- 2026-12-03 — Log 41 (kit 49 + V43 com a sonda): a sonda listou desenhos
  errados. Foram 10415 linhas, e as últimas 16 são redesenhos parciais da
  tela inicial no quadro 288. Elas encostam no retângulo pelos cantos, mas o
  scissor as mantém longe do botão. Não houve nenhum snapshot (0 texturas de
  IOSurface guardadas) nem desenho vazio. EAGL V44 (fork `3a16e4b`, run
  `47158859184`) tira da lista os desenhos que o scissor afasta.
- 2026-12-03 — Pacote EAGL V44 (run `47158859184`, `libs21eagl`
  `0ee6339a…`; os outros sete iguais). Mesmo teste com a sonda.
- 2026-12-03 — Log 42 (kit 49 + V44 com a sonda): o botão branco é um
  desenho sem programa. No quadro 195, dentro da Central de Controle, o
  desenho 80 (programa 106, o fundo do módulo) deixa 7,71,107. O desenho 81
  (programa 0, textura 100 171x378, scissor 126,420 162x162 em volta do
  botão, blend ONE/ONE_MINUS_SRC_ALPHA) deixa 255,255,255,255 no centro do
  botão. O desenho 82 (programa 62, o ícone) também deixa branco. Então o
  disco é uma "função" do CoreAnimation sem programa, que a EAGL substitui
  pelo programa dela, e o resultado satura em branco. A suspeita é a matriz
  de cor do vibrant (função 45), mas não está confirmada. EAGL V45 (fork
  `d54e630`, run `47171396629`) escreve, para cada desenho sem programa da
  sonda, a função, os números dela e o pixel antes do desenho.
- 2026-12-03 — Pacote EAGL V45 (run `47171396629`, `libs21eagl`
  `2174f346…`; os outros sete iguais). Mesmo teste com a sonda, terminando
  com a Central de Controle aberta.
- 2026-12-03 — Log 43 (kit 49 + V45 com a sonda): nenhum desenho sem
  programa sabe a sua função. No quadro 311, o desenho 78 (programa 0,
  textura 95 167x371, scissor 126,420 162x162) escreveu `no program:
  function 90 (not known), 0 numbers`. O pixel antes dele era 23,77,105 e
  depois ficou 255,255,255. 90 é o "ainda não conhecida" da EAGL: só
  `hakios_gl_function_values()` diz a função, e quem a chama é o
  `ca_hooks.c` do port do S7 (a parte do `inject.c` do HakiOS que vigia
  `GLESContext::function_uniform()`), que não veio para o S21. Nenhum log
  de 19 a 43 tem uma linha de função. Então todo desenho sem programa saiu
  como imagem comum: a máscara do vibrancy do botão virou um disco branco,
  e vibrancy, matrizes de cor e desfoques nunca rodaram. EAGL V46 (fork
  `cffc01d`, run `47185453033`) importa o `ca_hooks.c` (MIT, com a
  aprovação do usuário). O nosso root é o mesmo cache iPhone X 20H392 para
  o qual ele foi escrito, e ele confere as duas entradas da vtable antes de
  trocar. Ele escreve o que fez em cada resumo ("V46 CoreAnimation
  hooks:"). Também nos logs 42 e 43: `drop: /usr/bin/libs21eagl.dylib:
  write failed (err 0, 673056 bytes)`. O kernel 0176 abre com O_TRUNC, mas
  não encurta o arquivo, então os 457872 bytes novos ficam sobre o começo
  do arquivo antigo, mais comprido. A biblioteca carrega (as linhas da V45
  estão no log 43), mas a conferência de tamanho falha. Corrigir no
  próximo kernel.
- 2026-12-03 — Pacote EAGL V46 (run `47185453033`, `libs21eagl`
  `06157cb1…`; os outros sete iguais). Mesmo teste com a sonda.
- 2026-12-03 — Log 44 (kit 49 + EAGL V46 com a sonda): **os botões da
  Central de Controle estão certos.** `V46 CoreAnimation hooks: ...
  function_supported watched, function_uniform watched (slide 0x502ac000)`.
  As funções chegam com os seus números (34, 32, 17, 46, 53, 36, 33) e o
  vibrancy de grupo roda (funções 3 "cim" e 13 "cma"). No mesmo desenho do
  botão (quadro 1219, desenho 74): `no program: function 45 (vcm), 20
  numbers: 1.39 -0.106 -0.106 0 -0.358 1.14 -0.358 0 -0.0361 -0.0361 1.46 0
  0 0 0 1 0.12 0.12 0.12 0; before it 23 77 105 255`. Ele deixou 31,112,154
  (um disco tingido); antes deixava 255,255,255. O ícone branco é desenhado
  por cima. O usuário diz que ficou bonito e funcionou sem problemas. 60,3 Hz
  de TE e 16,7–17,9 ms por quadro nos resumos. Ainda faltando: a função 40
  ("sb3", sombra pequena), que o CoreAnimation pede e não tem (`hakios-ca:
  ... has no function 40: what needs it is not drawn`). O `ca_hooks.c` só a
  dá com `glsb3=1` no kern.bootargs, que o s21-gl.args não alcança.
  Evidência para o tracker em
  `docs/references/tracker-s21u-20261203-vibrancy.md`.
- 2026-12-03 — Faixa preta e relógio que sumia (problema 17 do tracker):
  no log 44 o usuário tentou e nada voltou, como já no log 40 (V42). Nos
  logs 40–44 não houve nenhum bind de nome guardado (`0 binds of kept
  names`), então o caso exato do log 39 também não se repetiu. A V42 é o
  conserto provável, não demonstrado. Evidência em
  `docs/references/tracker-s21u-20261203-clock.md`; o problema 17 vai para
  "fixed" com essa ressalva.
- 2026-12-03 — Desenvolvimento enquanto os PRs rodam:
  - EAGL V47 (fork `a675d5f`): o `ca_hooks.c` também procura `glsb3=1` na
    primeira linha do `/usr/bin/s21-gl.args`. A função 40 ("sb3", sombra
    pequena) ganha um shader e passa a ser desenhada.
  - `gpu_drop_write.py` aceita nomes de opção com dígitos
    (`gl[a-z][a-z0-9_]*`, para o `glsb3`).
  - Kernel 0193–0195 (fork `17e78a4`):
    - 0193: o drop acerta o tamanho de cada arquivo (`vnode_setsize`; o
      `vnode_open` não trunca).
    - 0194: as superfícies de tela cheia do backboardd vêm num bloco físico
      só, abaixo de 4 GB.
    - 0195: lê, sem escrever, as janelas da DECON0 e os canais DPP.
  - Plano da tela sem cópia em `docs/p3s-tela-sem-copia.md`. Kit 50 = 0193–0195.
- 2026-12-03 — Builds verdes:
  - EAGL V47: mesa-ios `47218690501`, `libs21eagl` `2341d3e1…`; os outros
    sete iguais. Pacote V47; testar com `--gl-args 'glsb3=1'`.
  - Kernel 0181–0195: xnu `47220159186` (fork `17e78a4`), `kernel.development.sweet`
    `d7447648…`. O log do build mostra 0193, 0194 e 0195 aplicados. Kit 50
    sai quando o arquivo chegar (mesmos parâmetros do kit 49).
- 2026-12-03 — Kit 50 (`a4be5ce7…`): kernel `d7447648…` (0181–0195; o arquivo
  veio do usuário e o hash confere com o log do build `47220159186`; as marcas
  `surf contig: %ux%u`, `dpu %u ch %u: rdma`, `sweetcontig` e `sweetdpudump`
  estão no binário). Mesmos parâmetros do kit 49: 8 núcleos, `--ram-mb 4096`,
  `sweette=1`, linha de comando de 481 bytes, `gpu_scratch=0x9bfe00000`. O
  `boot.img` foi enviado comprimido (`kit50-boot.img.gz`). Testar com o
  pacote da GPU que já está gravado (V46, sem sonda). No log, procurar:
  `surf contig:`, `fb layer ... (one run)`, `dpu 1 win`, `dpu 1 ch` e
  `drop: done: ... 0 failed`.
- 2026-12-03 — Log 45 (kit 49 + EAGL V47, `glsb3=1`): a função 40 ("sb3")
  ganhou o shader (`CoreAnimation's function 40 ("sb3") is given a shader of
  ours`), mas o log mostra três falhas que nenhum log de 34 a 44 tinha:
  - no quadro 170, `glUniform1fv: error 0x502 (function 40 ..., program
    100)`: o programa do sb3 não aceita os números que o CoreAnimation manda.
    Os números da função 40 chegam como ~5e-19.
  - no quadro 3998 (~274 s), vários `glDrawElements`/`glClear: error 0x505`
    (sem memória) e, logo em seguida, `crash: backboardd[309] sig 11`. O
    backboardd reiniciou e fechou todos os apps. Os logs 38 (4460 quadros) e
    40 (3760) foram mais longe sem isso, mas eram de antes da V46.
  - com o backboardd novo, `crash: SpringBoard ... pc 0x0 lr
    CoreImage+0x19c58c`: um ponteiro de função nulo dentro do CoreImage.
  Não dá para afirmar que o sb3 causou o OOM, porque nenhum teste com a V46
  passou de 1220 quadros. Próximo passo: V47 sem o `glsb3`
  (`--gl-args 'glframes=0'`) com o kit 50, usando por mais de 5 min, para
  ver se o OOM volta.
- 2026-12-03 — Log 45, depois: o usuário disse que travou ao trocar a fonte do
  relógio da tela de bloqueio e ligar o Negrito. Kernel 0196 (fork 64355ec,
  2461c4d): buffer da GPU recusado agora aparece no log (`bo refused N:
  <motivo>; tamanho, MB em uso, handles, processo`); os limites passam a 1024
  handles e 1 GiB, por causa dos 4 GiB de RAM. A primeira run (47244193372)
  falhou porque a tabela de 1024 handles passou dos 16 KiB do user client;
  a tabela agora é alocada à parte (run 47247653199 ok).
- 2026-12-03 — Log 47 (kit 50 + V47, `glframes=0`; dois boots, o log 46 não
  veio): não chegou à tela inicial. O SpringBoard caiu duas vezes, aos 55 e
  56 s, com `pc 0x0 lr CoreImage+0x19c58c < ... < CoreUI+0x7f760`, o mesmo
  crash do log 45, agora em todo início porque o Negrito ficou ligado. Sem
  Metal, o CoreImage do iOS 16 cai no OpenGL ES; fora do backboardd ele não
  existe, e `CI::GLContext::init()` chama `glDisable` por uma tabela zerada.
  O OneiOS (akshaynexus/oneios, MIT, docs/gpu.md 5.2) descreve o mesmo erro
  no 20F66, depois do Negrito. Outras linhas do log:
  - `drop: done: 0 written, 9 already there, 0 failed`: o boot anterior já
    tinha gravado tudo, então os tamanhos do 0193 conferem;
  - `surf contig: ... none at 0x0 (0 made, 1 failed)`: não havia 11 MB
    seguidos abaixo de 4 GB;
  - `dpu 1 win 2 ... channel 1`, `ch 1: ... base fa000000 ... dpp img
    c8005a0 ... ratio 100000`: o S-Boot mostra o framebuffer por uma única
    janela, no canal 1, que tem escalador, em escala 1:1.
  Correção: fork 4357d85 + 6f2e4c8. O kernel 0197 põe
  `DYLD_INSERT_LIBRARIES=/usr/bin/libs21ci.dylib` nos apps e extensões
  (caminhos com `.app/` ou `.appex/`, nunca no backboardd; `s21ci=0` desliga).
  A libs21ci troca `+[CIContext internalGLContextWithOptions:]` por uma que
  responde nil. Ela é testada no Mac contra um CIContext substituto. O
  caminho para o CoreImage carregado depois do início foi tirado (run
  47251223005: o callback do dyld chega antes de o objc conhecer a classe).
  Kernel: run 47249870560, `kernel.development.sweet` 8a6e337e…. Mesa:
  run 47252956449, libs21ci 77a27c55…, libs21eagl 888c3589… (mesma fonte da
  V47; o binário muda a cada build). O pacote da GPU fica com 10 arquivos.
- 2026-12-03 — Pacote da GPU v48 gravado pelo usuário: 10 arquivos, com
  `/usr/bin/libs21ci.dylib` (69328 bytes), `gravado e conferido`,
  `s21drop=54743040`. Kit 51 (`a01fa30e…`, `kit51-boot.img.gz` `efbf4103…`):
  kernel `8a6e337e…` (0196+0197; o arquivo veio do usuário e o hash confere
  com o log do build `47249870560`; as marcas `S21CI-kernel`,
  `libs21ci.dylib`, `bo refused` e `user client: no memory` estão no
  binário). Linha de comando idêntica à do kit 50 (481 bytes); a ADT só
  muda pelo `random-seed`. No log, procurar: `S21CI-kernel: SpringBoard`,
  `user: S21CI:`, a falta de `crash: SpringBoard ... CoreImage`, e
  `bo refused` se o travamento da fonte e do Negrito voltar.
- 2026-12-04 — Log 48 (kit 51): a tela inicial veio com o Negrito ligado
  (`user: S21CI: SpringBoard: CoreImage's OpenGL ES fallback answers nil`).
  O backboardd caiu duas vezes no editor da tela de bloqueio, ao pôr um
  widget e quando os estilos do relógio subiram:
  `crash: backboardd[313] #2 sig 11` aos 246.6 s. Não houve erro de GL nem
  `bo refused`, com uns 580 MB de 1024 em uso. O crash #2 veio sem rastro, e
  o #1 (que tinha rastro) saiu do buffer. Kernel 0198 (fork 2caebbd, run
  47256571269, `370ebaed…`): rastro nos 3 primeiros crashes de cada nome; as
  linhas `crash:` ganham um buffer próprio, repetido por último; as linhas
  `fb scaler open by` ficam reduzidas. Kit 52 (`8db47774…`, `kit52-boot.img.gz`
  `a2859e69…`), com a mesma linha de comando do kit 51.
- 2026-12-04 — Log 49 (kit 52): o 0198 trouxe o rastro. O backboardd caiu
  num `memcpy` para NULL, dentro do `st_update_array_templ` do Mesa
  (`st_prepare_draw`, `_mesa_DrawElementsBaseVertex`, `my_glDrawElements` da
  EAGL). Os endereços foram lidos nos binários v48 que o usuário mandou. O
  `u_upload_alloc` devolveu NULL porque o shim recusou um BO em silêncio: o
  kernel não registrou `bo refused`. Shim V48 (fork 452e386): 1024 slots,
  como o kernel 0196, e toda recusa vai para o log (`S21DRM: create|import
  refused`). Mesa run 47345678229; pacote da GPU v49, em que mudam
  libs21drm (`1bba1af4…`) e libs21eagl (`d8eedef6…`).
- 2026-12-04 — Log 50 (kit 52 + pacote da GPU v49): o usuário tentou fazer
  travar por uns 6 minutos (editor da tela de bloqueio, widgets, estilos do
  relógio) e não conseguiu. O backboardd não caiu (`gpucomp ok=10500
  fail=0`). Nenhuma linha `S21DRM: refused` aparece, mas o kernel descartou
  3659 linhas de usuário. Continuam caindo o PosterBoard (3 vezes, objeto
  nulo) e o AegirPoster (25 vezes, objeto nulo; provavelmente precisa de
  Metal). O Wi-Fi agora encontra redes na busca (W5 PASS).
- 2026-12-04 — Mapa de memória do Android (`p3s-memoria-display.sh`, só
  leitura): 0xfb400000–0xfc593fff fica em RAM comum (faixa f0010000–ffffffff),
  sem reserved-memory em cima; o framebuffer do S-Boot ocupa
  0xfa000000–0xfb3fffff. Kernel 0201 (fork a1baa64): segundo framebuffer em
  `sweetfbflip=` e troca de página no canal IDMA 1 / janela 2 do DECON, só
  com `sweette=1`; após 3 esperas perdidas volta ao buffer A e desliga
  (linha `fb flip: on|off`). Ainda não testado no aparelho. Pacote da GPU v50
  (mesa run 47361345757, commit 29c0322): mudam libs21drm (`edb2b6f5…`) e
  libs21eagl (`53992bd5…`), com menos linhas periódicas; 0199 no kernel reduz
  as repetições do Wi-Fi.
- 2026-12-04 — Kit 53: kernel 0199 + 0201 (fork a1baa64, run 47362488666,
  `e571e490…`), mesma linha de comando do kit 52 mais
  `sweetfbflip=0xfb400000` (boot.img `77df8585…`, `kit53-boot.img.gz`
  `0b25ee3b…`). No log, procurar `fb flip: on`, as 4 primeiras trocas e se a
  troca desligou sozinha (`fb flip: off`).
- 2026-12-04 — Kit 53: panic aos ~10 s, antes da tela de bloqueio (só a foto
  da tela): `kmem_alloc(…, 18432000, 0x100021) failed with 3`. O 0201
  mapeava os dois framebuffers inteiros com `ml_io_map`, cujo io_submap tem
  8 MiB no arm. Na Fox a `/cache` não estava montada, e o
  `sh /cache/s21xnu/s21-troca.sh android` não achou o script: o usuário
  gravou o boot stock pela Fox, e o `estado` depois mostrou BOOT stock e os
  arquivos OK. Na Fox: `mount /cache` antes. Kernel 0202 (fork ff7fca9, run
  47379559980, `898b0f12…`): a cópia usa pedaços de 1 MiB com
  `ml_io_map_unmappable` e desfaz cada um. Kit 54 (boot.img `ffb954a2…`,
  `kit54-boot.img.gz` `74b7a0ff…`), com a mesma linha do kit 53.
- 2026-12-04 — Log 51 (kit 54 + GPU v50) e vídeo de 53 s: a troca de página
  funcionou. `fb flip: second buffer primed from the first, 18000 KB in 599
  ms, 1 MiB pieces`; depois 4500 trocas em ~226 s, `0 late`, com o DPU
  lendo ora 0xfa000000, ora 0xfb400000 (`live fb400000`), e espera média de
  ~2 ms pelo DPU em ~18% das trocas. Foi o primeiro teste da GPU escrevendo e
  do DPU lendo RAM baixa fora do buffer do S-Boot. No vídeo: tela inicial,
  Biblioteca de Apps, Central de Controle, tela de bloqueio, Ajustes, sem
  rasgos visíveis. `gpucomp ok=4500 fail=0`, sem crash do backboardd. O
  widget que mostra "Nenhum conteúdo disponível" é o de Fotos. Continuam
  caindo o PosterBoard (2 vezes, nil no dicionário) e o AegirPoster
  (3 vezes). Térmica: chegou a 90 °C, `clocks capped low` por ~1 min. A
  bateria estava em 18–20%, sem carregar.
- 2026-12-04 — Log 52 (kit 54 de novo) e vídeo de 152 s: a imagem não saiu
  atravessada desta vez. Tela preta por ~10 s ao tocar no widget de Tempo de
  Uso. O log mostra o Ajustes caindo ao abrir o Tempo de Uso:
  `crash: Preferences ... STRootViewController ... 'nil is not a valid object
  ID'` (o Core Data do Tempo de Uso); depois a configuração do Tempo de Uso
  abriu. Tela: 4200 trocas, `0 late`, `gpucomp fail=0`; a troca de papel de
  parede (Unidade) e a Biblioteca de Apps funcionaram. PosterBoard caiu 3
  vezes e AegirPoster 3. Bateria em 9,9% (carregando, `chgin 1`); 91 °C com
  `clocks held low`.
- 2026-12-04 — Kit 55: kernel 0203 (fork 185a49d, run 47406030675,
  `179f0c01…`), a linha do kit 54 mais `sweetdpuprobe=2` (boot.img
  `99aa8ef9…`, `kit55-boot.img.gz` `0d7b9efd…`). O log deve trazer as
  linhas `dpu …` (DMA, DPP1, DECON0, janelas, SysMMU D0/D1) até
  `dpu probe: done`.

## GPU/Mesa v56 + Metal drop package (2026-12-05)
- Inspected the supplied `gpu-drop-v56-metal.tar.gz` and the `mesa-ios-p3s.zip` artifact from workflow run `47494647268`. The supplied writer had a stale pin for `libs21eagl.dylib`; the artifact manifest and binary SHA-256 agree on `ea52d10493918cbf5275e1f59c966316c0724d6a329502380be3108bf45112ba`.
- Confirmed kernel workflow run `47493760599` completed successfully at exact head `4179ab6ae437b2492f713c5fe59d3ca066ccfbc3`; its commit message includes patch `0210`: per-process Metal opt-in and one-level `.bundle` support in the drop installer.
- Updated `lab/s21xnu-p3s/gpu/gpu_drop_write.py` to pin the nine Mesa files and four Metal files, validate the two `RedwoodMetal.bundle` members, allow only one bundle-directory level under `/usr/bin`, and reject missing/repeated option values.
- Expanded `test_gpu_drop_write.py` for the 0210 path contract, all 13 artifact pins/modes, unique destinations, package readback, and CLI argument refusals. Local test with the real extracted Mesa artifact: 12 tests passed; all 13 files passed SHA-256 validation. In-memory package: 39,862,272 bytes (9,732 4-KiB blocks); 13 unique destinations; readback passed.
- Pull request #133 is open as draft on branch `codex/gpu-drop-v56-metal`; no merge performed. CI run `47532390650` is in progress; the storage/GPU validation step has completed successfully. Full baseline and exact-head review remain pending.
- No device storage, UFS, boot image, or phone was written. The reported 85 °C CPU temperature and battery drain while connected to the charger remain blockers to prolonged GPU/Metal hardware testing. Package integrity is not evidence of runtime Metal functionality.
- Follow-up review found a CLI parsing collision when the same extracted directory was supplied as both the Mesa source and `--metal` source (the recommended invocation). Replaced the token-filter parser with a strict positional parser; it now preserves identical path strings, rejects unknown/repeated/incomplete options, and has regression tests for same-path use and the supported option combination. CI run `47536742844` includes this correction; GPU/storage test step completed successfully, while the QEMU baseline remains in progress.
- Independent artifact inspection: the four Metal payload members match the pinned SHA-256 values. `RedwoodMetal.bundle/Info.plist` identifies `RedwoodMetal` as its executable and declares package type `BNDL`; `file` identifies the three Metal Mach-O payloads as arm64 dylib/dylib/bundle. `libredwoodair.dylib` has `LC_RPATH /usr/bin` and loads `@rpath/libs21drm.dylib`, which is included in the nine-file Mesa set. This is static packaging/linkage evidence only, not a runtime test on iOS.
- Final package review also added a hard refusal for duplicate destination paths, with a regression test, so no malformed or manually assembled list can silently overwrite one of the 13 destinations during installation.

- Independent review hardening: reject embedded NUL and non-ASCII destination paths before encoding the package. The kernel consumes the 96-byte path field as a C string, so NUL would otherwise let distinct Python paths alias the same kernel destination and bypass the duplicate-path guard. Added regression cases; no device writes.

- The previous head (`f0cab768`) passed Baseline run `47539814927`. Follow-up validation now compares the entire on-disk header against the expected header and bounds `--conferir` reads to the reserved tail. All 17 host tests passed with the supplied Mesa archive, including all 13 pinned payloads. No device I/O was performed.


## Coleta de log do ensaio GPU no OrangeFox (2026-12-05)

- O usuário confirmou que, após testar a GPU no iOS, volta ao OrangeFox e roda o coletor de `/cache/s21xnu`. O coletor deve ser executado na primeira passagem pelo recovery para salvar `xnu-log-N.txt` a partir do pstore. `sh /cache/s21xnu/s21-log.sh` salva o log e deixa o aparelho no recovery. `sh /cache/s21xnu/s21-log.sh volta` salva o log e chama o retorno ao Android. A forma `-volta`, mencionada pelo usuário, agora também é aceita no script do repositório.
- A temperatura e a variação da carga durante o teste são observações de bancada. O próximo resultado funcional depende do log do ensaio real, com o cenário exercitado e o resultado observado. Esta alteração foi validada em dash e bash, com pstore e retorno ao Android simulados.


## Consolidação Kits 56–108 no fork s21xnu (2026-12-06 a 2026-12-09)

Todo o trabalho desenvolvido nos kits 56–108 foi consolidado na `main` de `rguisantos/s21xnu` via PR #10 (`b254de78`, patches `0204`–`0234` + pilha userland Mesa/EAGL/CoreImage/RedwoodMetal), e os PRs antigos #6, #7, #8 e #9 foram encerrados com rastreabilidade.

- **Display 120 Hz + DPU scaling + brilho manual (kits 56–97, `xnu-log-103.txt` e `xnu-log-105.txt`):**
  - Escala DPU de painel inteiro `1440×3200` + toque `sec_ts` alinhado (`0204`–`0207`, `0209`).
  - Painel Samsung `s6e3had` em `1440×3200 @ 120,54 Hz` HS120 via DSIM0 (`0221`, `sweet120=1`), `AppleCLCD` `8333 us`, `CA_HEARTBEAT_RATE=120` e desbloqueio 120 fps em apps/SpringBoard (`S21FPS120`): `1500` flips com `0 late`, média `8,44 ms/quadro`.
  - Brilho manual via `AppleARMBacklight` → DSIM0 DCS `0x51` (`0208` + `0225`, `sweetbl=1`): `64 sent, 0 failed`, confirmado pelo controle deslizante da Central de Controle.
- **Metal escopado + estabilidade Mali-G78 (kits 65–97, 107–108):**
  - Pool de tabelas de página Mali ampliado para 4 MiB / 1024 páginas (`0216`), scaler com sub-retângulo (`0219`), limite de BO aumentado para `1536 MiB` (`0220`), e `libs21eagl` ampliado para `2048` slots IOSurface. `0` crashes de SpringBoard/backboardd e `0` `bo refused`.
  - `RedwoodMetal.bundle` + `libredwoodair.dylib` (AIR→NIR→Panfrost) renderizando papel de parede ao vivo Astronomia (`AegirPoster`), miniatura e os 5 cartões da galeria.
  - Em `xnu-log-116.txt` (Kit 107), `S21AIR107` compilou e rodou `ribbonVertex+ribbonFragment` e `shadowVertex+shadowFragment` do `PridePosterExtension` na Mali-G78; Kit 108 (pendente de teste no aparelho) adiciona `S21PBD108` (fix crash nil-queue do `PosterBoard`) e `S21AIR108` (retorno struct/array no `setup` + zero-pad de UBO não vinculada).
- **Passcode persistente & Wi-Fi auto-join + multi-rede (kits 98–104, `xnu-log-108`/`109`/`112`/`113`):**
  - `0222` (AKS wrap/unwrap Keychain) + `0223` (`sweetpasscode=2`): código de acesso salvo entre reboots e desbloqueio confirmado no aparelho.
  - `0224` (`APPLE80211_IOC_RSSI_BOUNDS`) + `0228` (`TKIP`/`WPA1`/`WPA` caps): conexão em AP ESP8266 WPA/TKIP, troca para roteador WPA2 e `auto-join` automático em `17,9 s` após reboot sem redigitar senha.
- **Safari / WebKit sRGB (kit 106, `xnu-log-115.txt`):**
  - `adt.bin` `artwork-display-gamut = "sRGB"` + `0230` (invalidação única de `com.apple.MobileGestalt.plist` antes do `launchd`): superfícies `'b3a8'` caíram de `258` para `0`, WebKit renderizou `572` superfícies `BGRA` e o Safari exibiu páginas normalmente.
- **Periféricos e sistema (kits 101–108):**
  - `0226` + `S21TRUST102`: fsctls HFSX `APFSIOC_SYNC_ROOT_*` (app Arquivos) e confiança de apps no FrontBoardServices.
  - `0227` + `0233`: Cirrus Logic `CS40L25A` (`0x40`, `devid=0x0040A25A`) validado vibrando no hardware (kit 103); `/dev/redwood-haptic` pronto (`sweethaptic=3`).
  - `0232` + `0234`: sonda `BCM4389` Bluetooth UART1 (`0x10840000`) + `PE_halt_restart` incondicional via `PMU_PS_HOLD_CONTROL` (`0x1586030c`) + retenção de linhas `bt:`/`haptic:`/`s21 halt:` no pstore (kit 108, pendente de teste no aparelho).
- Evidências públicas registradas em `docs/references/tracker-s21u-20261208.md` e `docs/references/tracker-s21u-20261209.md`.


## Kit 124 no s21xnu (2026-12-26)
- Código no ramo `claude/kit124` do `rguisantos/s21xnu`, a partir do PR 11. **Nada rodou no aparelho ainda.** Detalhes,
  chaves de boot, marcadores e hashes: `NOTES.md` desse ramo, seção "Kit 124".
- Kernel (`0246`, `0247`): pula o registro extra de 11 bytes do firmware de Bluetooth da Samsung (causa provável da carga
  parada; hipótese); limpa uma vez o cache do MobileGestalt quando existe `/product/haptics`; ao desligar, grava 'p' no
  INFORM2; aceita parâmetros de boot extras pela ADT (`sweet-boot-args`).
- Userland: sincronização da GPU que libera quem espera quando um envio falha, cache de shaders em disco, desfoque em meia
  escala, funções de shader do AetherMetal e envio da vibração do iOS ao motor (esta precisa de uma raiz com o
  `SweetAudio.driver`; até lá, não usar `mkadt.py --haptics`).
- Validado: testes no computador (`tools/test_kit124.py`, `air/test-air-math.sh` com 169 verificações, teste do shim) e
  compilação no GitHub Actions da `libs21ci`, do plug-in de som, do Mesa, do kernel (run 51968266719) e do Metal
  (run 52053854574, em máquina Intel).
- Pendente: o teste no aparelho, começando pelo Bluetooth. O desligamento completo (PMIC) e o sensor de luz seguem no ramo
  `claude/kit125`.

## Firmware do decodificador de vídeo no pacote do iOS (2026-12-28)
- `lab/s21xnu-p3s/video/mfc_drop_add.py` acrescenta o `/vendor/firmware/mfc_fw.bin` do próprio aparelho ao pacote do `s21drop`, como
  `/usr/bin/mfc_fw.bin`, sem mexer nos arquivos que já estão lá. Simula por padrão; grava só com `--confirmar GRAVAR-VIDEO`.
  Grava os dados novos depois do fim do pacote e o cabeçalho por último. O firmware é da Samsung e não entra no git.
- Serve às etapas `s21mfc=3` e `s21mfc=4` do kernel (`rguisantos/s21xnu`, ramo `claude/kit-video`, `docs/video-mfc.md`).
- Validado: `lab/s21xnu-p3s/video/test_mfc_drop_add.py`, 7 testes com um arquivo comum no lugar da userdata. **Nada rodou no aparelho.**

## Vídeo pelo chip: teste 1 passou, e a biblioteca do iOS entra no pacote (2026-12-28, ramo `claude/video-mfc-2`)
- Log 138 (`video-chip-1.zip`, teste 1, `s21mfc=2`): o decodificador ligou e respondeu, sem travar. O teste 2 (`s21mfc=4`) ainda falta.
- `lab/s21xnu-p3s/video/mfc_drop_add.py --biblioteca libs21mfc.dylib` põe também a biblioteca, como `/usr/bin/libs21mfc.dylib`. Rodar de
  novo troca só o que mudou. Sem a opção, faz o mesmo de antes.
- Serve à etapa `s21mfc=5` do kernel, em que o iOS usa o decodificador (`rguisantos/s21xnu`, ramo `claude/video-mfc-2`, `docs/video-mfc.md`).
- Validado: `test_mfc_drop_add.py`, 8 testes com um arquivo comum no lugar da userdata. **A etapa 5 e a opção nova não rodaram no aparelho.**
