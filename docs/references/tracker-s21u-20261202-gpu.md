# Galaxy S21 Ultra (SM-G998B, p3s): GPU (Mali-G78 through Mesa), evidence for the iOSOnAnd tracker, 2026-12-02

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted natively from the
BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu` (branch `claude/p3s-ufs-mapped-writes`), built
by that repo's CI. The GPU userland (Mesa 26.2.4 Panfrost, the SweetMali IOKit shim `libs21drm` and the EAGL
bridge `libs21eagl`) is `tools/linux-mesa-ios` of the fork, imported unchanged from
`jimmycarles9991-glitch/s21xnu` (`testing-mesa-port` at `f4de1cf`) and built by the fork's `mesa-ios` workflow.
No personal data, network names or vendor files are recorded here. Logs are the kernel's own log, copied from the
phone after each session; the lines below are quoted from them.

## Areas

| Area | State | Evidence |
|------|-------|----------|
| OpenGL ES (`gles`) | works | Kit 36 with the GPU files dropped into `/usr/bin` (fork 0175/0176, 2026-12-02): backboardd's EAGL bridge logs `ES3 context created via Mesa Panfrost` and `OpenGL ES 3.1 Mesa 26.2.4; Mali-G78 MC14`, and GPU jobs complete (`ret 0`). |
| GPU compositing (`gpu`) | works | Kit 37 (fork 0178-0180, kernel `bb8041c3…`, log 21) onward: backboardd draws the iOS UI with the Mali-G78 through Mesa, frame after frame (`hakios-gl: frame N: … GL calls, … draws, … triangles`), with icons from IOSurface textures. Kit 38 (`mali_pages=512`, log 22): 3400+ frames with no `pool exhausted` or `bo map failed`; `hakios-gl: after 3000 frames: … 18411 us a frame`, `after 3400 frames: … 19415 us a frame`. User: "está rápido" (fast), with short stalls when opening some apps. |

GPU record: method `gles`; stack CoreAnimation (backboardd) -> libs21eagl (EAGL) -> Mesa 26.2.4 Panfrost ->
libs21drm -> SweetMali (XNU) -> Mali-G78 MP14. Measured: hakios-gl's average GL time per frame, 18.4-19.4 ms
after 3000-3400 frames (log 22, kit 38, 2026-12-02), i.e. about 51-54 frames' worth of rendering per second. This
is render time per frame, not a measured display rate; the panel is refreshed at 60 Hz by a Mali copy job.

## Known GPU issues (open)

- **Short stalls when opening apps** (slow). Log 22: the user felt short stalls when opening some apps.
  (Correction, 2026-12-02: this line first said a submit waited 7.1 s and 16.8 s for SweetMali's lock; the S21DRM
  counter is in nanoseconds, so `lock max=16779538 ns` is 16.8 ms, one panel copy, not a stall.) Causes found: BO allocation and IOSurface wiring done under the lock
  (fork 0181; log 23 shows no more long holds from them) and the empty-page-table scan when a BO is freed
  (`long hold: destroy held sm_lock 197-226 ms`, log 23; fork 0183, built, not yet confirmed on the phone).
- **Black band over the status-bar clock in Photos** (black-ui). Seen in logs 22 and 23 sessions after repeated
  open/close; it went away after reopening the app. Cause not proven; near it the log shows a full-screen texture
  refilled from an IOSurface (`1 textures refilled from IOSurfaces (13381 KB)`).
- **Fast horizontal stripes during animations** (artifacts). Seen in the log 23 session, which ran with the clocks
  capped (`dvfs thermal: clocks capped low`, GPU at 130 MHz) by a stale battery temperature (fork 0182, built, not
  yet confirmed). Hypothesis, not proven: the panel copy took 16.8 ms a frame (`gpucomp: … job 16797 us`), about
  one 60 Hz refresh, into the buffer being scanned out.

## Wi-Fi (update to the 2026-12-02 entry)

Settings > Wi-Fi shows the list at about 23 s after boot (kit 36, fork 0177 IONetworkStack + 0174 driverkitd
memory limit; log 19: wifid scans from 23.2 s, was 313-315 s). The iOS clock is set from the PMIC RTC at boot (fork
0169), and automatic date and time corrected it once online (log 17). Still open: the network password is not
kept across boots.

Sources: this repo's `worklog.md` (entries of 2026-12-02) and `NOTES.md` of `rguisantos/s21xnu` (entries 0169,
0174-0183 and kits 35-39).
