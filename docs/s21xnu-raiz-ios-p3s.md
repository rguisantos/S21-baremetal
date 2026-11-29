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
