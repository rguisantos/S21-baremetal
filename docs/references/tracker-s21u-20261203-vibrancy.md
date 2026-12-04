# Galaxy S21 Ultra (SM-G998B, p3s): white Control Center toggles fixed (vibrancy), evidence for the iOSOnAnd tracker, 2026-12-03

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted
natively from the BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu` (kit 49),
GPU through Mesa Panfrost and the EAGL bridge in backboardd, both built by that repo's CI. No
personal data, passwords, network names or vendor files are recorded here.

| GPU issue | State | Evidence |
|-----------|-------|----------|
| White Control Center toggles (vibrancy drawn as a plain white mask) | fixed | **Cause** (log 43, EAGL V45, libs21eagl `2174f346`): CoreAnimation draws the toggle's disc with no program, as its "function" 45 (`vcm`, vibrant colour matrix), and hands the function's numbers to `CA::OGL::GLESContext::function_uniform()`. Nothing told EAGL which function a draw was (the S7 port's `ca_hooks.c`, which watches that call, had not been brought over), so the draw was made as a plain texture: `no program: function 90 (not known), 0 numbers; before it 23 77 105 255 at 207,501`, and it left `255 255 255 255` there. **Fix** (log 44, EAGL V46, fork commit `cffc01d`, CI run `47185453033`, libs21eagl `06157cb1`): `ca_hooks.c` imported (MIT). Log 44: `V46 CoreAnimation hooks: ... function_supported watched, function_uniform watched`; the same toggle draw is now `no program: function 45 (vcm), 20 numbers: 1.39 -0.106 -0.106 0 -0.358 1.14 -0.358 0 -0.0361 -0.0361 1.46 0 0 0 0 1 0.12 0.12 0.12 0; before it 23 77 105 255` and it left `31 112 154 255` (a tinted disc; the white glyph is drawn over it). Group vibrancy runs too (`a group that holds a vibrant layer is drawn with CoreAnimation's function 3 ("cim")`). The user reports the Control Center now looks right, with no other problems seen in that run (2026-12-03). |

Still open from the same log: CoreAnimation asks for function 40 (`sb3`, a small shadow blur)
and is told it is missing, so what needs it is not drawn
(`hakios-ca: CoreAnimation's OpenGL ES renderer has no function 40`).

Sources: `worklog.md` of this repo (entries of 2026-12-03, logs 42-44) and `NOTES.md` of
`rguisantos/s21xnu` (EAGL V45 and V46 entries).
