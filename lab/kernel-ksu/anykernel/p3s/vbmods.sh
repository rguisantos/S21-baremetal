# vbmods.sh - troca os módulos do ramdisk do vendor_boot pelos do build novo.
# POSIX sh (busybox ash na recovery; testado com dash e bash no CI).
#
# replace_vendor_boot_modules <lib/modules do ramdisk> <módulos novos>
#
# <módulos novos> contém os .ko do build (nomes sem diretório), mais
# modules.dep.names ("a.ko: b.ko c.ko", sem diretórios), modules.alias e
# modules.softdep gerados pelo depmod do build.
#
# Regras:
# - calcula o fecho das dependências (pelo grafo do build) dos módulos da
#   modules.load stock; todos precisam existir no build, senão nada é alterado
#   e a função retorna 1;
# - modules.dep é refeito para esse fecho, no mesmo formato de caminho do stock;
# - modules.load é reescrita em ORDEM TOPOLÓGICA (dependência antes de quem
#   depende), partindo da ordem stock: se o kernel novo deu a um módulo da
#   modules.load uma dependência que não estava lá, ela entra na lista, antes do
#   dependente. Assim tanto o modprobe com resolução de deps (o que o init de
#   primeiro estágio da Samsung usa) quanto um insmod sequencial estrito
#   carregam na ordem certa. (Achado da revisão do PR #124.)
# - .ko do stock fora do fecho ficam como estão (não são carregados).

_vbm_deps() { # <dep.names> <modulo> -> dependências, uma por linha
  sed -n "s|^$2:||p" "$1" | tr ' ' '\n' | sed '/^$/d'
}

# Emissão em pós-ordem (DFS): visita as dependências e só então o módulo, de
# modo que o $VBM_SET final já fica em ordem topológica. Marcas em arquivo:
#   $VBM_SET  - módulos já emitidos (ordem final da modules.load)
#   $VBM_STK  - módulos na pilha de recursão (guarda contra ciclo)
#   $VBM_MISS - módulos ausentes do build
_vbm_emit() { # <modulo>
  grep -qxF "$1" "$VBM_SET" && return 0
  grep -qxF "$1" "$VBM_STK" && return 0
  if [ ! -f "$VBM_ND/$1" ]; then
    grep -qxF "$1" "$VBM_MISS" || echo "$1" >> "$VBM_MISS"
    return 0
  fi
  echo "$1" >> "$VBM_STK"
  for d in $(_vbm_deps "$VBM_ND/modules.dep.names" "$1"); do
    _vbm_emit "$d"
  done
  echo "$1" >> "$VBM_SET"
}

replace_vendor_boot_modules() {
  md=$1; VBM_ND=$2
  for f in "$md/modules.load" "$md/modules.dep" "$VBM_ND/modules.dep.names"; do
    [ -f "$f" ] || { echo "vbmods: falta $f"; return 1; }
  done

  # Formato de caminho usado no modules.dep e na modules.load do stock.
  first=$(sed -n '1s/:.*//p' "$md/modules.dep")
  case $first in */*) prefix=${first%/*}/;; *) prefix=;; esac
  lfirst=$(sed -n '1{s/[[:space:]]*$//p;q}' "$md/modules.load")
  case $lfirst in */*) lprefix=${lfirst%/*}/;; *) lprefix=;; esac

  VBM_SET=$md/.vbm_set; VBM_STK=$md/.vbm_stk; VBM_MISS=$md/.vbm_miss
  : > "$VBM_SET"; : > "$VBM_STK"; : > "$VBM_MISS"

  stock=$(sed -e 's|.*/||' -e '/^[[:space:]]*$/d' "$md/modules.load")
  stock_n=$(printf '%s\n' "$stock" | grep -c .)
  for n in $stock; do _vbm_emit "$n"; done

  if [ -s "$VBM_MISS" ]; then
    echo "vbmods: módulos do stock ausentes no build:$(tr '\n' ' ' < "$VBM_MISS")"
    rm -f "$VBM_SET" "$VBM_STK" "$VBM_MISS"
    return 1
  fi

  : > "$md/.vbm_dep"
  for n in $(cat "$VBM_SET"); do
    line="$prefix$n:"
    for d in $(_vbm_deps "$VBM_ND/modules.dep.names" "$n"); do
      line="$line $prefix$d"
    done
    echo "$line" >> "$md/.vbm_dep"
  done

  count=0
  for n in $(cat "$VBM_SET"); do
    cp -f "$VBM_ND/$n" "$md/$n" || { rm -f "$VBM_SET" "$VBM_STK" "$VBM_MISS" "$md/.vbm_dep"; return 1; }
    chmod 644 "$md/$n"
    count=$((count + 1))
  done
  mv -f "$md/.vbm_dep" "$md/modules.dep"

  # modules.load nova, em ordem topológica, no formato de caminho do stock.
  : > "$md/.vbm_load"
  while IFS= read -r n; do
    [ -n "$n" ] && echo "$lprefix$n" >> "$md/.vbm_load"
  done < "$VBM_SET"
  mv -f "$md/.vbm_load" "$md/modules.load"

  for f in modules.alias modules.softdep; do
    if [ -f "$VBM_ND/$f" ]; then
      cp -f "$VBM_ND/$f" "$md/$f"
      chmod 644 "$md/$f"
    fi
  done

  added=$((count - stock_n))
  [ "$added" -lt 0 ] && added=0
  rm -f "$VBM_SET" "$VBM_STK" "$VBM_MISS"
  VBM_COUNT=$count
  echo "vbmods: $count módulos trocados; modules.load com $added dep(s) inserida(s)"
  return 0
}
