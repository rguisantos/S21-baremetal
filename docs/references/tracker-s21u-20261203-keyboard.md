# Galaxy S21 Ultra (SM-G998B, p3s): keyboard input, evidence for the iOSOnAnd tracker, 2026-12-03

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted
natively from the BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu`, built by
that repo's CI. No personal data, passwords, network names or vendor files are recorded here.

| Area | State | Evidence |
|------|-------|----------|
| Keyboard input | works (on-screen keyboard) | iOS's on-screen keyboard, driven by the touchscreen, enters text in system apps. The Wi-Fi password is not kept across boots, so it is typed again in Settings > Wi-Fi on each boot; the WPA2-PSK join that follows succeeds (kit 32, 2026-12-02, log line `W6 PASS: joined (-50 dBm, 2462 MHz): en0's link is up`), which needs the password typed correctly. URLs typed in Safari's address bar load (`http://neverssl.com`, `https://www.google.com`, the Apple site), and the date and time were set by hand in Settings (user's report, 2026-12-02 and 2026-12-03). |

Not tested: hardware keyboards (USB, Bluetooth), the S Pen handwriting input, dictation and
other keyboard languages.

Sources: `docs/references/tracker-s21u-20261202-wifi.md` in this repo (Wi-Fi join and Safari),
this repo's `worklog.md` (entries of 2026-12-02) and `NOTES.md` of `rguisantos/s21xnu`
(entry for kit 32).
