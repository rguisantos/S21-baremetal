# Galaxy S21 Ultra (SM-G998B, p3s): black band / vanishing status-bar clock not seen since EAGL V42, evidence for the iOSOnAnd tracker, 2026-12-03

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted
natively from the BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu` (kit 49),
GPU through Mesa Panfrost and the EAGL bridge in backboardd, both built by that repo's CI. No
personal data, passwords, network names or vendor files are recorded here.

| GPU issue | State | Evidence |
|-----------|-------|----------|
| Black band over the status-bar clock / the clock vanishing after quick app opens and closes (tracker issue 17) | not seen since EAGL V42 | **Before** (kit 44 on 2026-12-02, then kit 49 up to EAGL V41 on 2026-12-03): the user saw the clock's area turn black or the clock go away after opening and closing apps quickly. Log 39 (EAGL V41) caught the pattern twice: CoreAnimation deletes a screen-size, IOSurface-backed snapshot texture, Mesa hands its name out again at once to the next `glGenTextures`, and CoreAnimation's next draw still uses that name (`40 bound new at f636, then (1 calls): DrawElements`). **Change**: EAGL V42 (fork commit `ad0c5c2`, libs21eagl `b8afff2a`) keeps the name of a deleted IOSurface-backed texture for 120 frames (up to 8 at a time), so it is not handed out again while CoreAnimation may still draw with it. **After**: in log 40 (V42) and log 44 (V46, which keeps V42's change) the user tried to make the clock go away and the black band come back, and neither happened (user's reports, 2026-12-03). Log 44's summaries: `V43 kept: 644 deleted textures kept so far, 516 freed, 128 kept now (8 shared); 0 binds of kept names; 0 draws with an empty texture`. |

Not proven: no bind of a kept name was counted in logs 40-44, so the exact case of log 39 did
not come up again in those runs either; V42 is the likely fix, not a demonstrated one. If the
band or the vanishing clock comes back, the issue goes back to open.

Sources: `worklog.md` of this repo (entries of 2026-12-03, logs 39-44) and `NOTES.md` of
`rguisantos/s21xnu` (EAGL V41, V42 and V46 entries).
