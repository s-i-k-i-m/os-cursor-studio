[English](README.md) · [فارسی](README.fa.md)

# OS Cursor Studio

Experience and apply cursors from 12 operating systems on Windows — with an
interactive live playground, real multi-resolution `.cur` files and animated
`.ani` cursors, and an automatic backup so you can safely restore your
original Windows cursors at any time.

## Features

- **12 complete cursor packs × 15 cursor roles** (arrow, help, working,
  busy, precision, text, handwriting, unavailable, resize directions, move,
  alternate, link, …)
- **Live Playground** — try a pack interactively before applying it
- **Showcase cards** — hover over the 15 role cards to see the selected
  system's real cursor on your own pointer
- **Apply to all of Windows** in one click, at 32, 48, 64, or 96 px
- **Safe restore** — your original cursors are backed up automatically
  (`backups/original_cursors.json`) before anything changes
- **Export a pack** as an installable `.INF` bundle
- **Command-line mode** to generate, apply, or restore without the GUI

## Cursor packs

| Category | Packs |
| --- | --- |
| Modern | macOS Sequoia (rainbow beachball), Windows 11 Fluent Dark, ChromeOS (4-color spinner) |
| Linux | Ubuntu Yaru, KDE Plasma Breeze, GNOME Adwaita |
| Classic & retro | Windows 7 Aero, Windows XP Luna, Windows 95 / 98, Classic Mac OS 9 (wristwatch), Haiku OS (BeOS), Amiga Workbench 3.1 (sleeping Zzz cloud) |

## Requirements

- Windows (the app changes Windows system cursors via the Win32 API)
- Python 3 with Tkinter (included in the standard python.org installer)
- Python packages: `customtkinter`, `Pillow`, `numpy` (see
  [`requirements.txt`](requirements.txt))

## Installation

```powershell
git clone https://github.com/s-i-k-i-m/os-cursor-studio.git
cd os-cursor-studio
pip install -r requirements.txt
```

No Git? Download the repository as a ZIP from GitHub (**Code → Download
ZIP**), extract it, then run the `pip install` command inside the folder.

## Tutorial

### 1. Launch the app

Any of these works:

- Double-click **`Launch OS Cursor Studio.bat`**, or
- Double-click **`OS Cursor Studio.pyw`**, or
- Run in a terminal:

  ```powershell
  python run_app.py
  ```

### 2. Preview a pack

Pick a system from the sidebar (filter by category if you like). Use the
**Live Playground** and the 15 showcase cards to see every cursor role —
including the animated *Wait* cursor — before changing anything.

### 3. Choose a size and apply

Select a cursor size (32 / 48 / 64 / 96 px), then click
**«اعمال روی کل ویندوز»** (*Apply to all of Windows*). Your current cursors
are backed up first, then the pack is applied system-wide. The sidebar badge
**«فعال در ویندوز»** marks the pack that is currently active.

### 4. Export a pack (optional)

Click **«خروجی بسته (.INF)»** (*Export pack (.INF)*) to save the selected pack
as a standard Windows cursor-scheme bundle you can install or share.

### 5. Restore your original cursors

Click **«بازگردانی کرسر اصلی ویندوز»** (*Restore original Windows cursors*),
or run:

```powershell
python run_app.py --restore
```

If no backup exists, this resets cursors to the Windows Aero default.

## Command-line usage

```powershell
# Pre-generate all 12 cursor packs into generated_cursors\
python run_app.py --generate-only

# Regenerate even if cached files already exist
python run_app.py --force-regen

# Apply a pack directly (size is optional, default 32)
python run_app.py --apply macos_sequoia --size 48

# Restore the original Windows cursors from backup
python run_app.py --restore

# Show all options and valid pack IDs
python run_app.py --help
```

Valid pack IDs for `--apply`:
`macos_sequoia`, `win11_fluent`, `chromeos`, `ubuntu_yaru`, `kde_breeze`,
`gnome_adwaita`, `win7_aero`, `winxp`, `win95`, `macos_classic`, `haiku_os`,
`amiga_workbench`.

## Project structure

```text
os-cursor-studio/
├── run_app.py                    # Entry point (GUI + CLI)
├── Launch OS Cursor Studio.bat   # Double-click launcher
├── OS Cursor Studio.pyw          # Windowless launcher
├── requirements.txt              # Python dependencies
├── cursor_studio/
│   ├── ui_app.py                 # CustomTkinter GUI, playground, showcase
│   ├── os_packs.py               # The 12 packs and 15 cursor roles
│   ├── cursor_renderer.py        # Renders cursor artwork (Pillow + NumPy)
│   ├── cur_ani_encoder.py        # Writes .cur / .ani files
│   └── win32_cursors.py          # Applies/restores Windows cursors, backup
├── generated_cursors/            # Generated .cur / .ani files
├── backups/                      # Your original-cursor backup (git-ignored)
└── tests/
    └── test_cursor_studio.py     # Automated verification suite
```

## Running the tests

On Windows, from the repository root:

```powershell
python -m unittest discover -s tests -v
```

Note: the suite generates the cursor packs into `generated_cursors\` as part
of its checks.

## Troubleshooting

- **`python` is not recognized** — reinstall Python from python.org and tick
  *Add python.exe to PATH*, or use the `py` launcher: `py run_app.py`.
- **`ModuleNotFoundError: No module named 'customtkinter'`** (or `PIL` /
  `numpy`) — install the dependencies: `pip install -r requirements.txt`.
- **Cursors look unchanged after applying** — apply the pack again, or run
  `python run_app.py --restore` and then re-apply. Some already-open apps
  only pick up the new cursors after they are restarted.
- **Generated files look stale or corrupted** — force a rebuild with
  `python run_app.py --force-regen`.
- **You want your old cursors back but deleted the backup** —
  `python run_app.py --restore` falls back to the Windows Aero default; you
  can also pick any scheme in Windows Settings → Bluetooth & devices →
  Mouse → Additional mouse settings → Pointers.

## License

No license file has been added to this repository yet.
