# Changelog

## 0.3.0 — 2026-12-30

- Add a native tray icon and a monitor-width DPI panel with a nonlinear labeled slider, tick shortcuts, exact entry, Escape/outside-click dismissal, and lighting-color accent.
- Apply on slider release through the existing HID service, acknowledge device readback, and persist the global DPI independently of lighting selection. Show unavailable-device/service and save errors.
- Write DPI to live storage slot 0, bypassing the pinned library helper that hardcodes slot 1; confirm the actual active DPI before saving.
- Keep GUI work off the keyboard-hook thread and restore the tray icon after Explorer restarts.

## 0.2.0 — 2026-12-14

- Use the underside profile button by default: poll the onboard profile every 100 ms and apply its configured RGB to both devices. Support per-profile color calibration through `profile_colors`; retain the last color on read errors.
- Disable the former top-rear color button in profile mode without changing the scroll-mode button. Keep DPI enforcement and software Windows-key filtering. The previous tap/hold mode remains optional.
- Renew the keyboard hook every two seconds so a silent Windows hook removal does not disable the color button until the next login. Preserve held-key decisions during renewal and keep the previous hook if replacement fails.
- Test recovery after removing a real Windows hook, timer retries, cleanup, and Windows-key release pairing across recovery.

## 0.1.1 — 2026-11-09

- Stop synchronizing keyboard firmware game mode with foreground-window changes. Windows-key blocking stays in the software helper; the old hardware lock is cleared only once when a keyboard is discovered.
- Keep each filtered key press and its release paired across Alt+Tab, fullscreen changes, stale detection and color-button setting changes. Ordinary keys always pass through; injected events do not alter physical press tracking.
- Remove the shared game-state file and its write-error path, which could spuriously clear the helper's game state.
- Add regression tests for focus transitions and stable keyboard firmware state.

## 0.1.0 — 2026-11-04

First public release for the Razer Basilisk V3 and Cynosa Lite.

- Automatic Windows service for static lighting and fixed maximum DPI.
- Lower mouse button: tap for the next color; hold to blend colors; release to keep the selected shade.
- Windows-key blocking in configured games or fullscreen applications.
- Saved colors, per-profile button backups, and an uninstall/restore script.
- Responsive color worker and 20 ms service polling, with retries for temporary state-file write failures.
- Python source distribution, vendored HID protocol, Windows/Linux unit checks.
