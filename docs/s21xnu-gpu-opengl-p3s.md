# GPU no p3s: OpenGL ES/Panfrost agora, Metal depois

## Estado

O vídeo do p3s é 2D: o `gpucomp` copia os quadros da GPU e o `fb scaler` é
um stand-in; o `SweetMali` IOKit responde, mas o iOS não renderiza 3D por
ele. O primeiro caminho 3D é o **OpenGL ES via Mesa/Panfrost**, reaproveitando
o shim `eagl` do port do S21+ (`jimmycarles9991-glitch/s21xnu`, branch
`testing-mesa-port`). O objetivo final do projeto é **Metal** (a API nativa
do iOS); o caminho OpenGL é o primeiro 3D e a base Mesa/Panfrost/IOKit é
reutilizável para o futuro driver Metal.

## Referência do S21+

O S21+ tem o mesmo Exynos 2100 e o mesmo Mali-G78. Os patches
`0145-s21-eagl-backboardd-env.patch` e `0148-s21-eagl-launch-limit.patch`
injetam `DYLD_INSERT_LIBRARIES=/usr/bin/libs21eagl.dylib` no
`/usr/libexec/backboardd` (o render server do iOS) nos primeiros quatro
lançamentos de cada boot. O `libs21eagl.dylib` é o shim Mesa: o
CoreAnimation do iOS 16 cai para OpenGL ES quando Metal não está disponível,
e o Panfrost renderiza no Mali-G78. O boot-arg `s21eagl=0` desliga a
injeção; o limite de quatro lançamentos evita que um dylib quebrado trave o
boot para sempre.

Os patches são `.patch` (não `.sh`); os `.sh` do S21+ são o scaler, a rede
USB e o HFS. A numeração do S21+ (0145–0153) colide com a nossa, então o
patch do p3s é renumerado **0168**.

## Patch 0168 no fork

O [0168](../lab/s21xnu-p3s/xnu/0168-s21-p3s-eagl-backboardd-env.patch)
cria quatro mudanças na árvore XNU do fork:

| Arquivo | Papel |
|---|---|
| `bsd/conf/files` | Compila `bsd/dev/s21_eagl.c` |
| `bsd/dev/s21_eagl.c` | Injeção do `DYLD_INSERT_LIBRARIES` no backboardd, com `s21eagl`, limite de 4 e `vnode_lookup` do dylib |
| `bsd/kern/kern_exec.c` | Chama `s21_eagl_env()` em `exec_extract_strings()` |
| `bsd/kern/sweet_amfi.c` | Marca o backboardd injetado no log do dyld policy |

O verificador
[`verify_eagl_0168.py`](../lab/s21xnu-p3s/xnu/verify_eagl_0168.py) lê o
patch como texto (a árvore de build não está neste repositório) e confere os
quatro arquivos, o limite final de quatro, o boot-arg `s21eagl`, o
`vnode_lookup` e os pontos de injeção. O build do fork aplica o patch na
árvore real; o CI do repositório roda o verificador.

## Userland: `libs21eagl.dylib`

O dylib é o lado Mesa/Panfrost e não está neste repositório. Ele é um
artefato do rootfs do S21+ (mesmo SoC); o `ios-root.yml` pode instalá-lo em
`/usr/bin/libs21eagl.dylib` numa etapa nova, com SHA-256 fixado. Enquanto o
dylib não estiver disponível, o kernel injeta e o `vnode_lookup` recusa sem
efeito colateral (o backboardd sobe stock).

O dylib é Mesa (MIT), não código da Apple. O repositório guarda o hash e o
script de build; o binário não é versionado.

## Teste no aparelho

1. Build do fork com o 0168; kit com `s21eagl=1` (o default do kernel é 1).
2. Boot; o log deve mostrar
   `S21EAGL-kernel: backboardd launch 1 ... injected /usr/bin/libs21eagl.dylib`.
3. Se o dylib quebrar, o limite de 4 lançamentos deixa o backboardd subir
   stock; `s21eagl=0` desliga a injeção.
4. Conferir se o SpringBoard/UI renderiza via Panfrost (o `gpucomp` e o
   `fb scaler` devem mudar; a UI deve ficar mais lisa que o 2D atual).

## Metal (futuro)

O `libs21eagl.dylib` é um paliativo para o iOS 16 cair em OpenGL ES. O
objetivo do projeto é Metal: um driver/translator Metal no XNU, com o
`SweetMali` IOKit e a base Mesa/Panfrost como pontos de partida. O caminho
OpenGL não substitui o Metal; ele é a primeira etapa 3D e a base que o
futuro driver Metal pode reutilizar.

## Limites

- O 0168 não foi executado no aparelho; é um patch de kernel + verificador.
- O `libs21eagl.dylib` e a build Mesa/Panfrost não estão neste ambiente; o
  teste depende do dylib do S21+ ou de uma build nova.
- O suporte Panfrost ao Mali-G78 vem da referência do S21+; não foi
  conferido aqui.
- O objetivo Metal é futuro; não há driver Metal neste caminho.