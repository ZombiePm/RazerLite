# RazerLite

A small background controller for **Razer Basilisk V3** and **Razer Cynosa Lite** on Windows. Static lighting synchronized to the mouse profile, adjustable DPI, and a Windows-key game mode — without keeping Synapse running.

[Русская инструкция](README.ru.md) · [Download](https://github.com/ZombiePm/RazerLite/releases) · [Changelog](CHANGELOG.md)

## Features

- Press the **underside profile button** to select a color for both devices.
- Customize the RGB assigned to each onboard profile to match its indicator.
- Use the tray icon to set **100–26,000 DPI**, with a wide labeled slider and exact numeric entry. The scroll-mode button keeps its normal function.
- Block both Windows keys in configured games or fullscreen applications.
- Restore the selected color after restarting the service.
- Run as an automatic Windows service plus a small background helper at sign-in. No account, telemetry, or network listener in the RazerLite runtime.

## Supported hardware

| Device | USB ID | Support |
|---|---|---|
| Razer Basilisk V3 (wired, original 26K model) | `1532:0099` | Lighting, DPI enforcement, color button |
| Razer Cynosa Lite | `1532:023f` | Lighting |

These two devices were tested together on Windows. Other models, including Basilisk V3 Pro/35K, are **not supported by this release**. The vendored library contains more device definitions; RazerLite intentionally controls only the two IDs above.

## Install

Requirements: Windows 10/11 x64, **64-bit Python 3.10+ installed for all users**, and administrator access. Hardware testing used Python 3.14; CI also checks 3.10. Python must be accessible to the Windows service account; a per-user Microsoft Store installation is not suitable.

1. Download and extract `RazerLite-0.3.0-windows-source.zip` from [Releases](https://github.com/ZombiePm/RazerLite/releases).
2. Open PowerShell **as Administrator**, using your usual desktop account, and change to the extracted directory.
3. Check prerequisites, then install. Adjust the Python path to your installation:

```powershell
.\install.ps1 -PythonPath 'C:\Python314\python.exe' -CheckOnly
.\install.ps1 -PythonPath 'C:\Python314\python.exe'
```

If downloaded scripts are blocked, review them and use `Unblock-File .\*.ps1`. Python does not need any pip packages for this application.

The installer copies the application to `C:\Program Files\RazerLite`, creates the automatic `RazerLite` service and the `RazerLiteSession` sign-in task, and starts both. **It backs up and disables Razer/Chroma background services, matching scheduled tasks and current-user startup entries**, so they do not compete for the devices. It does not uninstall Razer software or drivers. Other Razer applications may need these services; use the restore script to return to Synapse.

This is a source release, not a self-contained executable. Do not reinstall over an existing installation: restore first so that the original backups remain available.

## Tray DPI panel

Click the RazerLite icon in the notification area to open a dark panel across the bottom of the monitor under the pointer. The nonlinear slider gives lower sensitivities more space. Drag and release to apply; clicking a labeled tick selects it directly. Enter an exact integer from 100 to 26000 and press Enter. Escape or clicking outside closes the panel.

The service remains the only HID owner. It validates each request, reads back the mouse DPI, and only then acknowledges and saves it. The panel displays actual DPI, connection failures, and save failures. The selection applies across all lighting colors and survives service/Windows restarts in `C:\ProgramData\RazerLite\dpi-setting.json`, taking priority over the initial `dpi` in `config.json`. The tray icon returns after Explorer restarts. GUI work runs separately from the keyboard-hook message loop.

Python must include Tcl/Tk (the standard Windows installer normally includes it); no pip packages are needed. Windows may initially place the icon inside the hidden-icons menu near the clock.

## Controls and settings

The button on the **bottom of the mouse**, near its profile indicator, selects the onboard profile. The service reads it every 100 ms and sets both devices to the associated RGB. Default profile IDs 1–5 map to white, red, green, blue and cyan. If your indicator differs, calibrate `profile_colors`. The top-rear button is disabled in this mode; the button immediately behind the wheel retains scroll-mode switching.

Edit `C:\Program Files\RazerLite\config.json` as administrator; it is reloaded automatically:

| Setting | Meaning |
|---|---|
| `dpi` | Target mouse DPI, capped at the device maximum; default 26000 |
| `brightness` | Lighting brightness, 0–100 |
| `profile_sync` | Follow the underside profile button; default true; takes priority over `color_button` |
| `profile_colors` | Optional RGB overrides keyed by profile ID, e.g. `{"1":[255,80,0],"5":[0,255,0]}` |
| `color_button` | Enable the legacy top-rear tap/hold selector; default false |
| `color` | Initial/fallback RGB; saved selection takes priority when the button is enabled |
| `mode` | `fullscreen`, `games` (explicit executable list), or `always` for Windows-key blocking |
| `games` | Executable names, e.g. `["game.exe"]`, including windowed games |
| `exclude` | Executable names exempt from automatic fullscreen blocking |

Browsers, common video players, Explorer, Remote Desktop and Windows Terminal are excluded by default. Fullscreen detection is a heuristic, not a game detector. Add explicit executable names for reliable windowed-game handling.

For the previous tap/hold controls, set `profile_sync` to false and `color_button` to true. A tap of the top-rear button selects the next palette color; holding for 350 ms starts blending, and releasing freezes the shade. This mode reserves **F24**, including physical F24 from other keyboards, and requires the interactive helper. Disabling both modes does not restore the hardware assignment; use the restore script for that.

Colors and original button assignments are kept under `C:\ProgramData\RazerLite`. Profile selection and lighting/DPI work before sign-in. Only Windows-key filtering and the optional tap/hold mode require the interactive helper. Start Synapse only after restoring its settings to avoid competing controllers.

## Restore Synapse / uninstall the service

Connect the mouse and run from an elevated PowerShell window under the same account used for installation:

```powershell
& 'C:\Program Files\RazerLite\restore.ps1'
```

This restores saved button assignments and Razer startup settings, then removes the RazerLite service/task. Sign out and back in to reopen Razer's user interface. Application files, logs and backups are retained for inspection; they can be removed manually afterward.

## Focus changes and keyboard input

Windows-key blocking is software-only. Keyboard firmware game mode is not switched when entering, leaving or minimizing a game. A legacy hardware game lock is cleared once when the keyboard is discovered. Each Windows/F24 press keeps its original forwarding decision through repeats and release; ordinary game keys and modifiers always pass through, with no synthesized input.

## Performance and validation

In the optional tap/hold mode, color input wakes a dedicated worker immediately; the service checks the selected RGB every 20 ms. Device discovery runs every 3 seconds and DPI checks every second; profile synchronization polls every 100 ms. Animation uses volatile device settings; the selected RGB is persisted locally. Temporary state-file write failures are retried without discarding the selection.

On the tested Windows machine, a synthetic callback-to-live-HID benchmark delivered 55 frames per device: **22.0 ms / 24.3 ms median**, **38.1 ms / 40.1 ms maximum** for mouse/keyboard. This measures software processing and device acknowledgements, **not physical switch-to-light latency**. The user confirmed the improved behavior. Approximately 50 MB combined working set was measured while idle; results vary by machine.

```powershell
python -m unittest test_color_cycle test_mouse_binding test_key_filter test_keyboard_mode test_dpi_control
```

`test_session.py` runs Windows hook-policy tests without injecting desktop input. Run it in a separate session from the active helper. `benchmark_color.py` tests the optional tap/hold mode (`profile_sync=false`, `color_button=true`) and needs the service running and the helper task stopped; it temporarily changes lighting and restores the previous color. `verify.py` needs the service stopped to avoid concurrent HID requests.

Known limits: no physical reboot/hotplug validation yet; mouse-wide brightness readback is unavailable on the tested firmware, though lighting writes succeed. Hardware support and the measurements above are limited to the listed models. No game anti-cheat compatibility claim is made.

Logs: `C:\ProgramData\RazerLite\hardware.log` and `session\session.log`. For a bug report, include device model/USB ID, Windows/Python versions, and a small sanitized error excerpt. Do not upload your entire ProgramData backup directory.

## License

GPL-3.0-or-later. Upstream code and protocol attributions are in [THIRD_PARTY.md](THIRD_PARTY.md); original notices are preserved. Independent community software, not affiliated with Razer.
