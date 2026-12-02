# Galaxy S21 Ultra (SM-G998B, p3s): horizontal stripes fixed (kit 44) — evidence for the iOSOnAnd tracker, 2026-12-02

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted natively from the
BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu` (kernel `b2063039…`, fork patches up to 0185,
CI run 46983332424), boot-arg `sweette=1`, 8 CPUs, 4 GB. The log is the kernel's own log, copied from the phone
after the session; the lines below are quoted from it. No personal data, network names or vendor files are recorded
here. Earlier evidence: `tracker-s21u-20261202-te.md` (kit 43) in this folder.

## What changed

The panel runs in command mode with its hardware (TE) trigger on (S21-baremetal lab patch 0004): on every TE the
display controller sends the frame buffer to the panel, while the Mali copy job that puts the iOS frame there ran
at other times, so a transfer could send rows of two frames (the stripes). Fork 0184 masks the TE trigger before
each copy, waits for a transfer in progress to end, copies, and unmasks, so the panel only gets whole frames.

## Kit 44, log 28

- User: the horizontal stripes during animations are gone. The black band over the status-bar clock still shows,
  in Photos and in other apps, after opening and closing them quickly.
- `gpucomp te: 2700 masked, idle 2700, timeouts 0, wait avg 1205 us max 6563 us`.
- `gpucomp te: HW_TE_CNT 288d288d (24a224a2 at the last summary, +1003 in 16 bits over 300 copies); it moved during
  667 masked copies (+667 in all)`: the TE counter advances at the panel's rate (+3286 between 119 s and 173 s);
  a TE fell inside a copy in 25% of copies, and that refresh kept the last whole frame.
- hakios-gl: 9.1-10.0 ms of GL time a frame after 1400-2800 frames, unplugged
  (`user: hakios-gl: after 2800 frames: ... 9410 us a frame`).
- GPU driver lock: `gpucomp: sm_lock longest hold 23 ms, longest wait 18 ms, long lines dropped 0`.

Next (fork 0186, built after this log): a probe that logs when the status-bar clock area of the panel buffer turns
black, to time the black-band episodes.
