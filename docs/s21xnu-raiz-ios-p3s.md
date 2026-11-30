# Raiz do iOS no S21 Ultra sem apagar o Android (29/11)

O XNU do fork já sobe pelo S-Boot até `Waiting on … Apple_HFS`
([evidência](references/aparelho-p3s-20261129-xnu-sem-raiz.json)). Falta a
raiz: uma imagem HFS+ do iOS 16 que o driver UFS do fork lê bloco a bloco
(`ufsroot=<partição>` com um mapa de trechos `(lógico, físico, quantidade)`
em blocos de 4 KiB contados do início da partição; `tools/mkufsmap.py`).

## Restrições observadas no aparelho

- O `/data` tem criptografia de metadados (`keydirectory=/metadata/vold/…`):
  todo bloco da `sda34` passa pelo dm-default-key. Um arquivo dentro do
  `/data` é ilegível bloco a bloco pelo XNU.
- RAM visível 10,3 GB, ~4 GB livres com o Android ligado: uma raiz na RAM
  por `kexec` caberia em 2–3 GB, menos que o dyld shared cache (~2,7 GB).
- A `super` (11,7 GB) está ocupada pelo Android; a `cache` tem ~600 MB.
- A `userdata` (`sda34`) é a última partição; o f2fs tinha 58.933.243
  blocos (224,81 GiB) com 206 GiB livres.

## Plano: o fim da userdata, sem mexer na GPT

1. Backup do que importa.
2. Encolher só o f2fs, online, com `F2FS_IOC_RESIZE_FS` (presente no
   fonte HYD5 `9a7841b`, `fs/f2fs/gc.c`): de 58.933.243 para 50.544.128
   blocos (192,8 GiB), por
   [`f2fs_shrink_userdata.py`](../lab/s21xnu-p3s/storage/f2fs_shrink_userdata.py)
   (simula por padrão; `--confirmar ENCOLHER-32`). A partição e a GPT não
   mudam; o fstab não tem `resize`, então o Android não cresce o f2fs de volta.
3. Reiniciar e conferir (`f2fs_resize_probe.py --sem-ioctl`).
4. No PC, montar a raiz HFS+ do IPSW do iOS 16 (`tools/mkiosroot.sh` do fork).
5. Gravar a raiz em claro nos últimos 32 GiB da `sda34`, pelo dispositivo
   cru (por baixo do dm), a partir do bloco 50.544.640; conferindo antes que o
   superbloco do f2fs termina antes dali.
6. Boot do XNU com `ufsroot=userdata`, mapa de um trecho e `ufsov=1`
   (escritas só na RAM).

Sem volta pelo celular: o ioctl só encolhe. O Android fica com menos
espaço; uma formatação de fábrica devolve tudo e apaga o iOS do fim.

## Resultado do passo 2 (29/11)

`--confirmar ENCOLHER-32` levou 4 s (o fim da userdata estava vazio). O
`statvfs` passou a 192,8 GiB, com 174,2 GiB livres. O superbloco ficou com
**50.544.635** blocos, não 50.544.128: `f2fs_resize_fs` tira seções inteiras
do tamanho antigo (16.384 × 512 blocos de 58.933.243), e a sobra não
alinhada do tamanho antigo (507 blocos) continua no `block_count`. A
conferência do script esperava o valor pedido e recusou depois do resize já
feito; foi corrigida (`expected_after`) e o trecho começa na seção seguinte:
**bloco 50.544.640 da `sda34`, 8.388.608 blocos = 32 GiB exatos**.
`--registrar` grava esse trecho sem chamar o ioctl de novo.

## Passos 4 a 6: raiz, gravação e kit

Preparados em código. Gravador testado no aparelho em 29/11 com uma imagem
de 1 MiB (só marcas de texto): simulação, gravação, releitura e, depois de
um boot completo do Android, `--conferir` com o mesmo hash. O Android não
toca no trecho ([evidência](references/aparelho-p3s-20261129-raiz-teste.json)).
A trava da bateria (30 % sem carregador) recusou a primeira tentativa, a 18 %.

**No PC (Linux Mint).** Baixar o IPSW
`iPhone10,3,iPhone10,6_16.7.16_20H392_Restore.ipsw` dos servidores da Apple
(não entra no git), extrair os três DMGs e montar a raiz de 16 GiB com o
`tools/mkiosroot.sh` do fork (precisa de `hfsprogs`, `apfs-fuse` e
`rsync`). Depois:

    sha256sum iosroot.img          # anotar: vai no --sha256 do celular
    gzip -1 -k iosroot.img         # o arquivo é esparso; o .gz viaja menor

**No celular (Termux, root).** Copiar `iosroot.img.gz` para o
armazenamento e rodar
[`ios_root_write.py`](../lab/s21xnu-p3s/storage/ios_root_write.py):

    ... ios_root_write.py /sdcard/Download/iosroot.img.gz --sha256 HEX                       # simula
    ... ios_root_write.py /sdcard/Download/iosroot.img.gz --sha256 HEX --confirmar GRAVAR-IOS
    ... ios_root_write.py --conferir                                                          # relê do disco

Travas: root; `/data` f2fs num dm sobre a userdata; `ios-tail.json` com a
mesma partição e tamanho; o superbloco do f2fs, lido na hora, termina antes
do trecho e o trecho começa na seção seguinte; imagem com assinatura HFS+ ou
HFSX, múltipla de 4 KiB e menor que o trecho menos 16 blocos do fim (o fstab
reserva 20 KiB, `length=-20480`); sha256 igual ao do PC antes de gravar; cada
`pwrite` conferido contra os limites do trecho; releitura do disco depois.
Grava `/cache/s21xnu/ios-root.json`.

**Kit do XNU (no PC).** `prepare_xnu_boot.py … --ios-root ios-root.json`
monta o mapa UFS de um trecho só, `(0, 50544640, blocos)`, com
`ufsroot=userdata ufsov=1` (escritas só na RAM). O kit recusa `ufsrw`: o log
persistente do fork (0047) grava em `first_block + nblocks` sem passar pelo
mapa; com a raiz no fim da userdata, isso cairia no meio do f2fs.

## XNU lendo o trecho no aparelho (29/11)

Kit `d113a093…` (`--ios-root` com o registro da imagem de teste): o driver
UFS do fork assumiu o host, achou a `userdata` no bloco `0x360000` do LUN 0,
aplicou o mapa `(0, 50544640, 256)` e leu a imagem de teste do fim da
partição. O HFS reconheceu a assinatura `HX` e recusou a versão 0, que é o
que a imagem de teste tem; depois `cannot mount root` em laço, como
esperado. Uma falha `req 0x01 ocs 0x7` logo depois de assumir o host foi
absorvida pelas novas tentativas do TUR. A sobreposição em RAM ficou em
512 MiB (limite do driver). [Evidência](references/aparelho-p3s-20261129-xnu-raiz-teste.json).
Falta só a raiz de verdade (IPSW + `mkiosroot.sh` no PC).

## Raiz pelo CI do GitHub (sem PC)

`.github/workflows/ios-root.yml` (só disparo manual) roda
[`ci_ios_root.sh`](../lab/s21xnu-p3s/storage/ci_ios_root.sh) num runner
Ubuntu 24.04: baixa o IPSW da Apple (URL e SHA-256 fixados, lidos de
api.ipsw.me em 29/11: 6.171.035.648 bytes, `ece1194f…68fb`), extrai só os
três DMGs da identidade d22ap ([`ipsw_members.py`](../lab/s21xnu-p3s/storage/ipsw_members.py),
conferidos contra os nomes do NOTES.md do projeto original), compila o
`apfs-fuse` fixado (`66b86bd`; o Ubuntu não empacota), roda o
`tools/mkiosroot.sh` do s21xnu fixado (`a128f07`) e os ajustes que levaram o
S21+ à tela inicial (`sweet-root-tweaks.py`, `s21-setup-skip.py`,
`s21-root-fixes.py`, fuso America/Campo_Grande), `fsck`, e publica **só a
imagem comprimida e cifrada** (`gzip -1 | openssl enc -aes-256-cbc -pbkdf2
-iter 200000`, senha no secret `IOS_ROOT_SENHA`), com `iosroot.json` (hashes
da imagem crua e do arquivo cifrado). O repositório é público e a imagem tem
software da Apple: nada sai em claro, e o artefato expira em 3 dias.

Antes do primeiro disparo: o workflow precisa estar na `main` (merge do PR)
e o secret `IOS_ROOT_SENHA` (12+ caracteres) criado em Settings → Secrets and
variables → Actions. Não testado ainda; pontos a confirmar no primeiro run:
o módulo `hfsplus` no kernel do runner e o espaço em `/mnt`.

No celular (Termux, root), com o zip do artefato na pasta Download:

    su -c "LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/python3 -m zipfile -e /sdcard/Download/iosroot-20H392-cifrada.zip /sdcard/Download/iosroot"
    su -c "LD_LIBRARY_PATH=$PREFIX/lib $PREFIX/bin/openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in /sdcard/Download/iosroot/iosroot.img.gz.enc -out /sdcard/Download/iosroot/iosroot.img.gz"
    ... ios_root_write.py /sdcard/Download/iosroot/iosroot.img.gz --sha256 <image_sha256 do iosroot.json>

### Primeiro run (29/11) e pedaços

Run `46322501350` (main `8cfa675`): IPSW conferido, módulo `hfsplus` e
`apfs-fuse` ok no runner, raiz de 16 GiB com 12 GiB usados, `fsck` limpo;
imagem crua `d3829f36…a6f7`, cifrada `8413ff79…9903` (6.210.417.424 bytes).
O fuso não mudou (`/var` é link absoluto dentro da imagem; corrigido
resolvendo os links a partir da raiz montada). No celular, o zip de 6,2 GB
chegou com o tamanho certo e o sha256 errado (`808dd227…` contra o digest
do GitHub `91b6222e…`): corrupção no download. Agora o arquivo cifrado sai
em pedaços de 1000 MiB, cada um num artefato, com `PARTES.sha256` no
artefato do manifesto; refaz-se só o pedaço ruim. No celular:

    for z in /sdcard/Download/iosroot-20H392-*.zip; do python3 -m zipfile -e "$z" /sdcard/Download/iosroot; done
    cd /sdcard/Download/iosroot && sha256sum -c PARTES.sha256
    cat iosroot.part? > iosroot.img.gz.enc && sha256sum iosroot.img.gz.enc   # = encrypted_sha256 do iosroot.json

## Tela inicial do iOS 16.7.16 no S21 Ultra (30/11)

Kit 6 (`fe34626a…`): raiz no fim da userdata, `/product` do DeviceTree do
D22AP, `unentitled_ios_sim_launch=1`, `touch_ts=1`, `cpus=4`, `ufshs=1`,
console ligado. Maçã ~1 min e tela de bloqueio ~2 min depois da troca; o
toque chega (`SWEET HID: touch 0 down at …`) e deslizar para cima abre a
**tela inicial** (Fotos, Ajustes). Android intacto. Caminho de cada kit em
[aparelho-p3s-20261130-tela-inicial.json](references/aparelho-p3s-20261130-tela-inicial.json).
Cada boot ainda é um primeiro boot (escritas só na RAM).

## Escritas salvas (30/11)

Kernel com o 0152 do fork (`f70a146a…`): `ufsmapw=1` grava pelo mapa, com
WRITE(10) FUA recusado fora de `ufsmapw_lo..hi` (o trecho do iOS). Teste de um
bloco fora da imagem conferido pela Fox (kit 14); com o kit 15 o brilho e o
modo escuro sobrevivem ao reinício. A partir daqui o `--conferir` do gravador
acusa diferença (a imagem muda); para voltar ao estado de fábrica, regravar o
`iosroot.img.gz`.
