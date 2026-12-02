# GPU no p3s: OpenGL ES/Panfrost agora, Metal depois

## Estado

O vídeo do p3s é 2D: o `gpucomp` copia os quadros e o `fb scaler` é um
stand-in; o `SweetMali` IOKit responde, mas o iOS não renderiza 3D por ele.
O primeiro caminho 3D é o **OpenGL ES via Mesa/Panfrost**, reaproveitando o
shim `eagl` do port do S21+ (branch `testing-mesa-port`). O objetivo final do
projeto é **Metal** (a API nativa do iOS); o caminho OpenGL é o primeiro 3D e
a base Mesa/Panfrost/IOKit é reutilizável para o futuro driver Metal.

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
USB e o HFS. A numeração do S21+ (0145–0153) colide com a nossa; o patch do
p3s é renumerado **0169** no fork.

## Patch 0169 no fork

O patch 0169 (mesmo conteúdo dos patches 0145+0148 do S21+, renumerado)
cria quatro mudanças na árvore XNU do fork:

| Arquivo | Papel |
|---|---|
| `bsd/conf/files` | Compila `bsd/dev/s21_eagl.c` |
| `bsd/dev/s21_eagl.c` | Injeção do `DYLD_INSERT_LIBRARIES` no backboardd, com `s21eagl`, limite de 4 e `vnode_lookup` do dylib |
| `bsd/kern/kern_exec.c` | Chama `s21_eagl_env()` em `exec_extract_strings()` |
| `bsd/kern/sweet_amfi.c` | Marca o backboardd injetado no log do dyld policy |

O patch **não está neste repositório**: o `xnu.yml` do fork só aplica
`xnu/patches/*`, então o arquivo precisa estar no fork. Ele ainda não foi
compilado; o build do fork é o que vai dizer se aplica na árvore atual.

## Userland: `libs21eagl.dylib`

O dylib é o lado Mesa/Panfrost e não está neste repositório. A fonte está no
S21+ em `tools/linux-mesa-ios/eagl` (bridge HakiOS, MIT) e é montada por
`tools/linux-mesa-ios/build-ios-mesa.sh` (Mesa 26.2.4, Panfrost, EGL/GLES e
EAGL; requer macOS, iOS SDK, meson/ninja, LLVM e spirv-tools). O
`mesa.yml` do fork compila só o Panfrost (bibliotecas estáticas), não esse
dylib.

O passo de workflow deve:

1. Usar um runner macOS (o script usa `xcrun`, `codesign`, IOKit/CoreFoundation);
2. Instalar meson/ninja/LLVM/spirv-tools e o iOS SDK;
3. Rodar `tools/linux-mesa-ios/build-ios-mesa.sh` (ou a versão em workflow);
4. Publicar `libs21drm.dylib`, `libEGL.dylib`, `libGLESv2.dylib`,
   `libgallium*.dylib` e `libs21eagl.dylib` como artifact;
5. O `ios-root.yml` instala os dylibs em `/usr/bin` no rootfs, com SHA-256 fixado.

Enquanto o dylib não estiver disponível, o kernel injeta e o `vnode_lookup`
recusa sem efeito colateral (o backboardd sobe stock).

O dylib é Mesa (MIT), não código da Apple. O repositório guarda o hash e o
script de build; o binário não é versionado.

## Teste no aparelho

1. Build do fork com o 0169; kit com `s21eagl=1` (o default do kernel é 1).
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

- O 0169 não foi compilado nem executado no aparelho; é um patch de kernel.
- O `libs21eagl.dylib` e a build Mesa/Panfrost não estão neste ambiente; o
  teste depende do dylib do S21+ ou de uma build nova de workflow.
- O suporte Panfrost ao Mali-G78 vem da referência do S21+; não foi
  conferido aqui.
- O objetivo Metal é futuro; não há driver Metal neste caminho.