"""Entry point for OS Cursor Studio."""

from __future__ import annotations

import argparse
from pathlib import Path

from cursor_studio.cursor_renderer import generate_all_packs
from cursor_studio.os_packs import PACK_BY_ID
from cursor_studio.win32_cursors import (
    apply_pack_to_windows,
    restore_original_cursors,
    set_process_dpi_aware,
)


def main() -> int:
    app_root = Path(__file__).resolve().parent

    parser = argparse.ArgumentParser(description="OS Cursor Studio — Experience OS cursors on Windows")
    parser.add_argument("--generate-only", action="store_true", help="Pre-generate all 12 OS cursor packs and exit")
    parser.add_argument("--force-regen", action="store_true", help="Regenerate cursor files even if cached")
    parser.add_argument("--apply", choices=list(PACK_BY_ID.keys()), help="Apply an OS cursor pack to Windows and exit")
    parser.add_argument("--size", type=int, default=32, help="Cursor base size (32, 48, 64, 96)")
    parser.add_argument("--restore", action="store_true", help="Restore original Windows cursors from backup and exit")
    args = parser.parse_args()

    cursors_dir = app_root / "generated_cursors"
    backup_path = app_root / "backups" / "original_cursors.json"

    if args.generate_only or args.force_regen:
        generate_all_packs(
            cursors_dir,
            force=args.force_regen,
            progress_cb=lambda i, n, name: print(f"[{i}/{n}] Generated {name}"),
        )
        if args.generate_only and not args.apply and not args.restore:
            return 0

    if args.restore:
        restored = restore_original_cursors(backup_path, reload_system=True)
        print("Restored original cursors from backup." if restored else "Reset to Windows Aero default.")
        return 0

    if args.apply:
        apply_pack_to_windows(
            pack_id=args.apply,
            cursors_root=cursors_dir,
            backup_path=backup_path,
            cursor_size=args.size,
            reload_system=True,
        )
        print(f"Applied OS cursor pack: {args.apply} ({args.size}px)")
        return 0

    set_process_dpi_aware()
    from cursor_studio.ui_app import CursorStudioApp

    app = CursorStudioApp(app_root)
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
