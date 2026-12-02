# Jesvi-iOS (Galaxy S20, Exynos 990) — o que serve ao porte do S21 Ultra

Fonte: `github.com/jesvi-eulah/Jesvi-iOS`, commit `1b184e5` (2026-11-27), lido em 2026-12-02 (clone raso, só
leitura; nada executado). Deriva de `oosexgang/hakios-xnu-kernel` (HakiOS), a mesma linhagem "redwood"/"hakios"
de onde vêm o nosso EAGL (`libhakios.gl`) e o driver de Wi-Fi (`z3sios redwood_bcm4375`).

Licenças: kernel (`xnu/hakios.patch`, `xnu/files/`) sob APSL 2.0, a mesma do nosso fork; o resto (userland,
ferramentas, docs) sob MIT; o README pede crédito ao Jesvi iOS. Binários em `prebuilt/` não entram aqui.
Nada foi importado: cada item abaixo precisa do sim do usuário antes de qualquer código deles entrar.

O S20 usa o mesmo tipo de peças: Mali-G77 (Valhall JM, a mesma família do nosso Mali-G78), DPU/DECON da Samsung,
MAX77705, painel Samsung em command mode com TE, `sec_ts`. Os endereços e parte dos registradores do Exynos 990
diferem dos do Exynos 2100 (o DECON do 2100 se parece mais com o do GS101, que já usamos no 0184).

## Itens, do mais útil ao mais caro

| Nosso problema | O que eles têm | Onde | Observação |
|---|---|---|---|
| Térmico: no HOT o nosso 0140 joga todos os clocks no mínimo (log 27: 13,6-14,2 ms por quadro) | degraus por cluster tirados da DTS da Samsung (ex.: GPU 572/455 MHz a 82/90 C, núcleos grandes por degraus), histerese de 5 C | `xnu/files/bsd/dev/redwood_exynos_acpm.c`, `docs/devices/x1slte/power-thermal-samsung.md` | ideia e método; os números vêm da DTS do p3s |
| Temperatura da bateria parada sob iOS (0182) | o gauge não tem termistor: a Samsung lê bateria/carregador/USB no ADC do AP (`sec_thermistor`, tabelas da DTS) | `xnu/files/bsd/dev/redwood_max77705.c`, `docs/devices/x1slte/charging-samsung.md` | explica o nosso FG TEMP parado; no 2100 muda o endereço do ADC e os canais |
| Espera do TE (0184) e quadros pulados; tela em letterbox 1125x2436 no meio de 1440x3200 | `fb_te` (o mesmo que o 0184), `fb_flip` (dois buffers, troca do endereço do canal IDMA por shadow update) e `fb_scaler` (o DPP escala o quadro do iOS para a tela inteira) | `xnu/files/iokit/Kernel/MiniIOMobileFramebuffer.cpp`, `docs/devices/x1slte/display.md` | tela cheia e sem espera; registradores IDMA/DPP do 2100 a levantar (GS101 `cal_9845`) |
| Senha do Wi-Fi não fica entre boots | keybag por software persistente (`SoftwareKeybag.h`, `MiniAppleKeyStore.cpp`), `keybagd` nativo, capacidade `no-effaceable-storage` | `xnu/files/iokit/Kernel/`, `docs/devices/x1slte/passcode.md` | hipótese: o nosso keystore não guarda o keybag, e o keychain perde o que foi salvo |
| Faixa preta no relógio da barra de status | o mesmo EAGL (já temos o conserto do blur variável e o `gltrace_place`) | `userland/src/eagl.c` | usar `gltrace_place` na área da barra quando a sonda do 0186 marcar a faixa |
| Só OpenGL ES | Metal no Mali: AIR→NIR→Panfrost e o driver Metal em user space | `tools/mesa/air/`, `tools/mesa/air-panfrost.patch`, `userland/src/metal_*.m` | o maior ganho e o maior trabalho |
| Carga só de leitura | PD/AFC 9 V com a tabela de proteção da Samsung | `redwood_max77705.c` | depois da temperatura real |
| 60 Hz | 120 Hz em FHD+ (HS120, `set_scan_rate` no toque, `CA_HEARTBEAT_RATE`) | `display.md` | depois do escalonador |

Notas deles que valem para nós: o contador de TE cru pode ter bits empacotados (no nosso, as duas metades de
16 bits são iguais); `CADisplay` precisa saber a taxa real do painel.
