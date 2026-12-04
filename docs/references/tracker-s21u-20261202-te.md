# Galaxy S21 Ultra (SM-G998B, p3s): TE-gated panel copy (kit 43) and a correction — evidence for the iOSOnAnd tracker, 2026-12-02

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted natively from the
BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu` (kernel `70973ba7…`, fork patches up to 0184,
merged to `main` as `b0b0d25`), built by that repo's CI. The log is the kernel's own log, copied from the phone after
the session; the lines below are quoted from it. No personal data, network names or vendor files are recorded here.
Earlier evidence: `tracker-s21u-20261202-gpu.md` and `tracker-s21u-20261202-perf.md` in this folder.

## Kit 43, log 27 (8 CPUs, 4 GB, boot-arg `sweette=1`)

Fork 0184 masks the DECON's hardware (TE) trigger before each GPU panel copy, waits for a transfer to the panel in
progress to end, copies, and unmasks, so a transfer never sends rows of two frames (the suspected cause of the
horizontal stripes). The log keeps the boot (to 50 s) and the end of the session (140-165 s).

- Every summary (3300, 3600 and 3900 copies):
  `gpucomp te: 3900 masked, idle 3900, timeouts 0, wait avg 1315 us max 6562 us`. The "transfer idle" bit showed
  before every copy, after 1.3 ms on average and 6.6 ms at most: consistent with a ~6.6 ms transfer in each 16.7 ms
  frame. Panel copy job 6.4-6.7 ms on average (`gpucomp: avg flush 0 us job 6705 us`).
- GPU driver lock over the whole boot: `gpucomp: sm_lock longest hold 24 ms, longest wait 24 ms, long lines dropped 0`
  (no hold over 100 ms and no wait over 1 s was logged).
- hakios-gl: 13.6-14.2 ms of GL time a frame after 3600-4000 frames (kit 42 unplugged: 9.8 ms). This session ran hot
  while charging: `dvfs tmu: HOT: clocks held low at big 86 mid 85 little 85 g3d 79 C` four times between 140 and
  160 s, each released at 77-78 C (`cooled: clocks released`), and `chg: SoC 70 C: charge cap 500 mA` at 17 s.
- Settings closed when Notifications was tapped (user report); the log has `crash: Preferences[338] #2 sig 11 exc 1
  code 0x1` at 150.7 s.

Not yet checked: whether the stripes are gone (the user did not watch for them in this session), and how often a TE
that falls inside the masked copy is skipped. Fork 0185 (built after this log) counts the latter and stops logging
one line per GPU buffer, so the whole session fits in the log.

## Correction

The S21DRM `timing … lock max=… ns` and `job max=… ns` values are nanoseconds. Earlier evidence and tracker texts read
`lock max=16779538 ns` (log 22), `16879076 ns` (log 23), `16703884 ns` (log 24) and `16823500 ns` (log 26) as waits of
about 16.8 seconds; they are 16.7-16.9 ms, the length of one panel copy, and `job max=6020538 ns` is 6.0 ms. So:

- the freeze seen once while opening Safari (kit 42) is not shown by these counters, and its cause is not known;
  log 27 confirms the GPU driver's lock never waited more than 24 ms;
- the short stalls when opening apps (GPU issue 16) are explained by the ~200 ms holds logged when full-screen
  buffers were freed (log 23: `destroy held sm_lock 197-226 ms`), fixed by fork 0183 (none in logs 24-27); fork 0181
  also moved buffer allocation and IOSurface wiring out of the lock.

The same correction is in this repo's `worklog.md` and in `NOTES.md` of `rguisantos/s21xnu` (commit `136782b`).
