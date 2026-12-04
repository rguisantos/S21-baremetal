# S21 Ultra (p3s): tela sem cópia pela GPU (plano, 2026-12-03)

Hoje cada quadro do iOS (1125 x 2436 BGRA, 11 MB) é copiado pela GPU (Mali, `sweet_mali_blit`) para o
framebuffer de boot que o S-Boot deixou (0xfa000000, 1440 x 3200), escalado para 1440 x 3118 (0148). A DECON0
manda esse buffer para o painel a cada TE (modo comando; 0184 mascara o TE durante a cópia). A cópia custa
~4,4 ms por quadro (`gpucomp: avg ... job 4358 us`, log 44), mais a espera do TE (~1 ms). Para 120 Hz o quadro
inteiro tem 8,3 ms, então a cópia precisa sair.

## Como é no Exynos 2100 (driver dpu30/cal_2100 e exynos2100.dts, só leitura)

- DECON0: principal em 0x19f00000; janelas em 0x19f10000 + 0x1000·n (+0x4 FUNC_CON_0, +0xc início, +0x10 fim);
  liga/canal da janela em 0x19f30000 + 0x1000·n (bit 0, bits 7:4). 16 janelas; a padrão do Android é a 13.
- DPU0, canais 0–7: RDMA (IDMA) em 0x19cb0000 + 0x1000·n (+0x0 enable, +0x8 IN_CTRL_0 com o formato nos bits
  13:8, BGRA8888 = 3; +0x10 tamanho da fonte; +0x14 deslocamento; +0x18 tamanho da imagem; +0x40 endereço base;
  +0x50 stride; cópias ativas +0x400) e DPP em 0x19cd0000 + 0x1000·n (+0x3c tamanho; escalador +0x200 tamanho
  escalado, +0x204/+0x208 razões H/V).
- Só os canais 1, 3 e 7 do DPU0 têm escalador (atributo `scale` no device tree: 0x5043d, 0x50434, 0x50435).
  Os canais 8–16 ficam no DPUF1 (0x1aeb....).
- O endereço base do RDMA tem 32 bits. Sem SysMMU (o S-Boot deixa o framebuffer em 0xfa000000), a imagem tem
  que estar abaixo de 4 GB e num bloco físico só.

## Passos

1. **Kit 50 (fork 0193–0195):**
   - 0194: as superfícies de tela cheia do backboardd vêm contíguas e abaixo de 4 GB. Confere-se pelo
     `surf contig: ... one run at ...` e pelo `fb layer ... (one run)` do 0192.
   - 0195: lê (sem escrever) quais janelas da DECON0 estão ligadas, que canal cada uma lê e como os canais
     estão (`dpu N win ...`, `dpu N ch ...`).
   - 0193: o drop passa a encurtar os arquivos.
   - A tela continua sendo a cópia pela GPU.
2. **Kit 51:** com o canal e a janela do log do kit 50, apontar um canal com escalador (1, 3 ou 7) para a
   superfície do iOS: formato BGRA, fonte 1125 x 2436, escalado para 1440 x 3118 na posição 0,41. Trocar o
   endereço a cada apresentação por atualização de sombra (SHD_REG_UP_REQ) no TE, e não copiar mais. Boot-arg
   para voltar à cópia. Referência de desenho: o port Jesvi-iOS do S20 (Exynos 990) faz `fb_flip` (troca do
   endereço do IDMA por atualização de sombra) e `fb_scaler` (DPP escala o quadro), e mantém as superfícies de
   tela cheia contíguas. Os registradores do 990 são outros; só a ideia serve, e nada é importado sem pedir.
3. **Depois:** 120 Hz. É preciso mandar os comandos de modo do painel pelo DSI, publicar o `SyncRate` 120 para
   o iOS, subir a taxa de varredura do toque e caber em 8,3 ms.

## Riscos e volta

- Ler um registrador que o canal não tem pode dar falha no barramento. Por isso o escalador só é lido nos canais
  1, 3 e 7, e o DPUF1 não é lido.
- Desligam cada passo: `sweetdpudump=0` (0195) e `sweetcontig=0` (0194). O kit 51 terá a sua chave para voltar
  à cópia.
- Se a tela não vier, a volta é a de sempre: vol+ e vol− por 3 s reiniciam no recovery. O Android não é afetado.
