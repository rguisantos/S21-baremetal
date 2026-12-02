# Galaxy S21 Ultra (SM-G998B, p3s): Wi-Fi with Internet, evidence for the iOSOnAnd tracker, 2026-12-02

Phone: Galaxy S21 Ultra, Exynos 2100, SM-G998B (p3s). System: iOS 16.7.16 (20H392), booted
natively from the BOOT partition with the XNU kernel of the fork `rguisantos/s21xnu` (branch
`claude/p3s-ufs-mapped-writes`), built by that repo's CI. No personal data, MAC address, network
names or vendor files are recorded here.

| Area | State | Evidence |
|------|-------|----------|
| Wi-Fi | works | Kit 32 (fork 0168, kernel `e4a2cfea…`, 2026-12-02). The BCM4389 firmware offers `host_sfhllc`; with frames sent as 802.3 + LLC/SNAP (as bcmdhd does) the WPA2-PSK four-way handshake completes with no firmware trap: `W6 PASS: joined (-50 dBm, 2462 MHz): en0's link is up`. Then real traffic: about 35,000 frames received (≈42 MB) and 13,800 sent in one session. With the date and time set by hand in Settings, Safari opened `http://neverssl.com`, `https://www.google.com` and the Apple site (user's report). |

Known gaps (observed, not fixed yet):

- The iOS clock starts in 1970 on every boot (no time source), so HTTPS fails until the date is
  set by hand; fork 0169 reads the PMIC RTC at boot (built, not yet confirmed on the phone).
- The network password is not kept across boots.
- Web pages render blank (some images show on the Apple site): drawing, not the network.
- Settings > Wi-Fi takes about 2 minutes to show the list.
- 454 transmits were dropped during a download burst (the driver's transmit queue was full).

Sources: this repo's `worklog.md` (entries of 2026-12-02) and `NOTES.md` of `rguisantos/s21xnu`
(entries 0168, kit 32 and 0169).
