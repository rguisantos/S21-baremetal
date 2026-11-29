# Estudo: OneiOS no S21 Ultra (Exynos 2100), 29/11

Fonte lida: `akshaynexus/OneiOS` no commit `d96f6b9` (30/11, clone raso),
`docs/architecture.md`, `docs/a56.md`, `docs/a64-lowering.md`,
`docs/booter.md`, `docs/hardware.md` 7h, `profiles/ios-16.5-a56.toml`,
`runtime/xnuhost/src/arm64_emu.rs` e `session/host.rs`. Nada foi rodado no
aparelho. **[L]** = lido no código ou na documentação deles; **[H]** =
hipótese nossa.

## Como o OneiOS funciona [L]

- O XNU (compilado do código aberto da Apple, fork UniXNU) roda como **um
  processo Linux comum** (`xnuhost`) no kernel do Android, com root. Não
  grava boot, não mexe no bootloader. O One UI para o zygote durante a
  sessão e volta no lugar (Volume+ e Volume− por 3 s) ou por reboot.
- Os processos do iOS são processos Linux; as chamadas de sistema vão ao XNU
  por seccomp. O código do iOS roda nativo na CPU.
- A imagem é um conjunto de arquivos em `/data/local/tmp/oneios` (APFS da
  Apple sem mudança, lido pelo próprio xnuhost). **A criptografia do
  `/data` não atrapalha**, porque quem lê é um processo do Android.
- O `kernel.kc` é o XNU hospedado + kexts do iPhone18,2 (24A446), montado no
  próprio celular pelo app ("Update the kernel", baixa o kernelcache da
  Apple). A imagem também pode ser feita no celular ("Make iOS image", sem
  PC); nenhum arquivo da Apple é redistribuído.
- Tela: `oneios-display` põe os quadros numa camada do surfaceflinger.
  Toque e botões: evdev achado por capacidades, sem grab.
- GPU 3D só com KGSL (Adreno) ou amdgpu (Xclipse). Mali: só o caminho 2D
  (desenho pela CPU), `hardware.md` 7e.
- Outro Exynos já rodou: Galaxy A56 (Exynos 1580, ARMv9) chegou à tela de
  bloqueio do **iOS 16.5 (20F66, imagem do iPhone X)** com toque (24/11).

## O que pesa no Exynos 2100

| Ponto | S21 Ultra | Situação |
|---|---|---|
| Root | KernelSU, funcionando | ok |
| Páginas 4 KiB, VA de usuário ≥ 39 bits, memfd executável, seccomp | kernel Samsung 5.4 [H: provável] | conferir com `xnuhost --selftest` |
| PAC (ARMv8.3) | **ausente** (X1/A78/A55 são ARMv8.2) | o `kernel.kc` é arm64e (kexts da Apple). O xnuhost tem emulação por `SIGILL` (`non-pac-emu`), testada só no PC (Mi A3), nunca num celular [L]. O `--selftest` exige PAC e vai dizer "lacks something" mesmo assim [L] |
| LSE, RCpc, FP16 | presentes no X1/A78/A55 | ok, sem emulação |
| DIT, SB (ARMv8.4+) | ausentes | a emulação cobre só PAC/LSE/RCpc; se os kexts usarem `msr DIT` ou `sb`, falha [H: a conferir com `oneios-tool a64 census` no kernel.kc] |
| Userland | iOS 16.5 do iPhone X é **arm64 sem PAC** | roda nativo [H: o A11 é ARMv8.2 como o X1] |
| GPU | Mali-G78 | só 2D (CPU), como o S21+ do ios-sweet no começo |
| Tela 1440x3200 | outra que a do S24 | `panel-fallback`/`--width --height` |
| App OneOS | só libera S24 Ultra e A56 | rodar à mão por `xnuhost` (linha de comando documentada em `booter.md`) ou aceitar o aviso de aparelho não testado [H] |
| RAM | 12 GB, ~4 GB livres com Android; mais com o zygote parado | o `ram=auto` calcula |

## Comparação com o nosso caminho atual

- **s21xnu (boot direto):** já provado até `Waiting on … Apple_HFS` no
  aparelho; falta a raiz (PC). Usa o hardware de verdade (DECON, UFS).
- **OneiOS (hospedado):** sem gravar boot, sem tocar nos dados, imagem
  talvez feita só no celular; mas o kernel arm64e num processador sem PAC
  é o risco principal e nunca rodou num celular sem PAC.

## Primeiro passo (só leitura, sem mudar nada)

1. `/proc/cpuinfo` (`Features`: sem `paca`/`pacg`; com `atomics`, `lrcpc`).
2. `zcat /proc/config.gz`: `ARM64_VA_BITS`, `ARM64_4K_PAGES`, `SECCOMP_FILTER`, `MEMFD_CREATE`, `UDMABUF`.
3. `bin/xnuhost --selftest` do pacote `oneios-runtime-0.1.46-arm64.tar.zst`
   (sha256 `1ba565e63a6478f0d4fb0319d6bba97e041f5f69a1a8f59f12cceb48de829c5`,
   o último com boot registrado num celular). Só testa o host; a única
   mudança é `vm.max_map_count` (volta no reboot).
