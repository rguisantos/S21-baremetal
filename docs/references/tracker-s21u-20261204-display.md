# Galaxy S21 Ultra (SM-G998B, p3s): Bold Text and Lock Screen editor crashes fixed, page flips on the panel, evidence for the iOSOnAnd tracker, 2026-12-04

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted
natively from the BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu`, GPU through
Mesa Panfrost and the EAGL bridge in backboardd, both built by that repo's CI. No personal data,
passwords, network names or vendor files are recorded here.

| GPU issue | State | Evidence |
|-----------|-------|----------|
| SpringBoard crashes at every start with Bold Text on (CoreImage) | fixed | **Cause** (logs 45 and 47, kits 49/50): with no Metal device, iOS 16's CoreImage falls back to OpenGL ES and `CI::GLContext::init()` calls `glDisable` through a zeroed table: `pc 0x0 lr CoreImage+0x19c58c ... < CoreUI+0x7f760`, twice at 55-56 s, the Home Screen never came. **Fix** (kernel 0197 + `libs21ci`, fork commits `4357d85`/`6f2e4c8`, mesa-ios CI run 47252956449, libs21ci `77a27c55`): the kernel injects `libs21ci.dylib` into apps, whose constructor makes `+[CIContext internalGLContextWithOptions:]` answer nil, so CoreImage never builds its GL context. Log 48 (kit 51, 2026-12-04): `user: S21CI: SpringBoard: CoreImage's OpenGL ES fallback answers nil`, the Home Screen with Bold Text, no SpringBoard crash. |
| backboardd crashes in the Lock Screen editor (adding a widget, clock styles) | fixed | **Cause** (logs 48/49, kits 51/52): `crash: backboardd ... sig 11`; kernel 0198 kept the backtrace: a `memcpy` to NULL in Mesa's `st_update_array_templ` (`st_prepare_draw`, `_mesa_DrawElementsBaseVertex`, EAGL `my_glDrawElements`): `u_upload_alloc` got no buffer because the DRM shim refused a buffer object silently (512 slots, the kernel allows 1024). **Fix** (shim V48, fork commit `452e386`, mesa-ios CI run 47345678229, libs21drm `1bba1af4`; kernel 0196): 1024 slots like the kernel and every refusal logged. Log 50 (kit 52 + GPU pack v49, 2026-12-04): the user tried for about 6 minutes to make the editor crash (widgets, clock styles) and could not; `gpucomp ok=10500 fail=0`, no `S21DRM: refused`. |

## Display: page flips (progress, not a GPU issue)

Kernel 0201 + 0202 (fork commits `a1baa64`, `ff7fca9`; xnu CI run 47379559980, kernel
`898b0f12`), kit 54 with `sweetfbflip=0xfb400000`: a second 1440x3200 buffer in low RAM
outside S-Boot's, and the DPU's DMA channel 1 is pointed at the buffer the GPU just finished
(no more masking the panel's TE trigger around each copy). Log 51 (2026-12-04):
`fb flip: second buffer primed from the first, 18000 KB in 599 ms`, then 4500 flips in about
226 s with `0 late`, the DPU reading `fa000000` and `fb400000` in turn; TE at 60.3 Hz; no
tearing seen in the user's video. Log 52: 4200 flips, 0 late. Kit 53 (0201 alone) had
panicked at boot (`kmem_alloc(..., 18432000, 0x100021) failed with 3`: the 8 MiB io_submap);
0202 fixed it. The GPU still copies iOS's 1125x2436 layer into the panel buffer each frame;
the DPU reading that layer itself is the next step.

Still open from the same logs: PosterBoard (`attempt to insert nil object`) and AegirPoster
(`object cannot be nil`) abort in the wallpaper editor; Settings aborts opening Screen Time
(`STRootViewController ... nil is not a valid object ID`); 90-92 °C with clocks held low.

Sources: `worklog.md` of this repo (entries of 2026-12-04, logs 47-52) and `NOTES.md` of
`rguisantos/s21xnu` (0196-0203, shim V48).
