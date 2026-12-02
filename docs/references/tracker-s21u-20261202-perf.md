# Galaxy S21 Ultra (SM-G998B, p3s): 8 CPUs, 4 GB of RAM, GPU stalls, thermals — evidence for the iOSOnAnd tracker, 2026-12-02

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted natively from the
BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu` (branch `claude/p3s-ufs-mapped-writes`), built
by that repo's CI. Logs are the kernel's own log, copied from the phone after each session; the lines below are
quoted from them. No personal data, network names or vendor files are recorded here. Earlier GPU evidence:
`tracker-s21u-20261202-gpu.md` in this folder.

## Kits and what each log showed

| Kit | Kernel (fork patches) | CPUs / RAM | Log | Observed |
|-----|----------------------|------------|-----|----------|
| 40 | `83e79d05` (0181-0183) | 4 (A55) / 2 GB | 24 | `chg: battery temp 44.8 C unchanged for 120 s (FG TEMP is not live under iOS): no clock cap from it` (0182); no `long hold` line although many full-screen GPU buffers were freed (0183); hakios-gl 13.1-14.0 ms a frame after 1200-2000 frames; panel copy 4.0-4.2 ms. User: fast, apps open fast. |
| 41 | same | 8 / 2 GB | 25 | `dvfs sched: recommended cores 0xf0 of 0xff`: user threads on the three Cortex-A78 and the X1; no reboot after unlock; session past 433 s. 11.2-13.1 ms a frame. While charging: `dvfs tmu: HOT: clocks held low at big 85 ...`, later `big 92 mid 93`, `dvfs thermal: clocks capped low (sources 2)`, `cooled: clocks released at big 78 ...`, `chg: SoC 70 C: charge cap 500 mA`. Several Siri/TTS/extension processes killed (sig 9). |
| 42 | same, `--ram-mb 4096` | 8 / 4 GB | 26 | GPU buffers at physical addresses above the old 2 GB window (up to `pa=9be7cc000`); no `crash:` line; 9.8 ms a frame after 1200-1800 frames; Wi-Fi up at 11.0 s (was 17.4 s). Unplugged: cores 60-75 C, no cap. User: "fast as a NASA rocket"; one freeze while opening Safari, then normal. (Correction, 2026-12-02: this row first said a submit waited 16.8 s for the GPU driver's lock; the counter is in nanoseconds, so it was 16.8 ms, one panel copy, and does not show the freeze.) |

## What this supports

- **GPU stalls when opening apps (tracker GPU issue 16):** the ~200 ms lock holds at every buffer free (log 23) are
  gone in logs 24-26 (fork 0183; fork 0181 also moved buffer allocation out of the lock). A different freeze, seen
  once while opening Safari, remains; its cause is not known (first written here as a 16.8 s lock wait: that counter
  is in nanoseconds, 16.8 ms). Fork 0184 logs every hold over 100 ms and wait over 1 s with time and process.
- **Thermals:** the clock and charge caps from the SoC's own sensors work (log 25). The battery temperature register
  is not updated under iOS; fork 0182 stops it from capping the clocks (log 24).
- **CPU and memory:** 8 CPUs are stable (log 25) and 4 GB of RAM work (log 26).

Still open: horizontal stripes during animations (fork 0184, built, not yet booted), a black band over the
status-bar clock in Photos, the Wi-Fi password not kept across boots.

Sources: this repo's `worklog.md` (entries of 2026-12-02) and `NOTES.md` of `rguisantos/s21xnu` (kits 40-42,
0181-0184).
