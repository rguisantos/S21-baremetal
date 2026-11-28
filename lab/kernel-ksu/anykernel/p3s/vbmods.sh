# vbmods.sh - troca os módulos do ramdisk do vendor_boot pelos do build novo.
# POSIX sh (busybox ash na recovery; testado com dash no CI).
#
# replace_vendor_boot_modules <lib/modules do ramdisk> <módulos novos>
#
# <módulos novos> contém os .ko do build (nomes sem diretório), mais
# modules.dep.names ("a.ko: b.ko c.ko", sem diretórios), modules.alias e
# modules.softdep gerados pelo depmod do build.
#
# Regras:
# - a lista modules.load do stock é mantida (ordem de carga da Samsung);
# - todo módulo de modules.load, e suas dependências pelo build novo, precisa
#   existir no build; senão nada é alterado e a função retorna 1;
# - modules.dep é refeito para esse conjunto, no mesmo formato de caminho do
#   stock (com ou sem prefixo de diretório);
# - .ko do stock fora do conjunto ficam como estão (não são carregados).

_vbm_deps() { # <dep.names> <modulo> -> dependências, uma por linha
  sed -n "s|^$2:||p" "$1" | tr ' ' '\n' | sed '/^$/d'
}

replace_vendor_boot_modules() {
  md=$1; nd=$2
  for f in "$md/modules.load" "$md/modules.dep" "$nd/modules.dep.names"; do
    [ -f "$f" ] || { echo "vbmods: falta $f"; return 1; }
  done

  # Formato de caminho usado no modules.dep do stock.
  first=$(sed -n '1s/:.*//p' "$md/modules.dep")
  case $first in
    */*) prefix=${first%/*}/;;
    *) prefix=;;
  esac

  set_file=$md/.vbm_set; : > "$set_file"
  queue=$(sed -e 's|.*/||' -e '/^$/d' "$md/modules.load")
  missing=
  while [ -n "$queue" ]; do
    next=
    for n in $queue; do
      grep -qxF "$n" "$set_file" && continue
      if [ ! -f "$nd/$n" ]; then
        missing="$missing $n"
        continue
      fi
      echo "$n" >> "$set_file"
      next="$next $(_vbm_deps "$nd/modules.dep.names" "$n")"
    done
    queue=$next
  done
  if [ -n "$missing" ]; then
    rm -f "$set_file"
    echo "vbmods: módulos do stock ausentes no build:$missing"
    return 1
  fi

  : > "$md/.vbm_dep"
  for n in $(cat "$set_file"); do
    line="$prefix$n:"
    for d in $(_vbm_deps "$nd/modules.dep.names" "$n"); do
      line="$line $prefix$d"
    done
    echo "$line" >> "$md/.vbm_dep"
  done

  count=0
  for n in $(cat "$set_file"); do
    cp -f "$nd/$n" "$md/$n" || { rm -f "$set_file" "$md/.vbm_dep"; return 1; }
    chmod 644 "$md/$n"
    count=$((count + 1))
  done
  mv -f "$md/.vbm_dep" "$md/modules.dep"
  for f in modules.alias modules.softdep; do
    if [ -f "$nd/$f" ]; then
      cp -f "$nd/$f" "$md/$f"
      chmod 644 "$md/$f"
    fi
  done
  rm -f "$set_file"
  VBM_COUNT=$count
  echo "vbmods: $count módulos trocados"
  return 0
}
