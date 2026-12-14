"""Automated verification suite for OS Cursor Studio."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import struct
import tempfile
import unittest
import winreg
from pathlib import Path

from cursor_studio.cur_ani_encoder import encode_ani, encode_cur
from cursor_studio.cursor_renderer import generate_all_packs
from cursor_studio.os_packs import CURSOR_ROLES, OS_PACKS, PACK_BY_ID
from cursor_studio.win32_cursors import (
    LiveCursorManager,
    apply_pack_to_windows,
    export_pack_with_inf,
    get_active_system_status,
    restore_original_cursors,
    set_system_cursor_size,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class CursorStudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = Path(tempfile.mkdtemp(prefix="os_cursor_studio_test_"))
        cls.cursors_dir = PROJECT_ROOT / "generated_cursors"
        cls.all_files = generate_all_packs(cls.cursors_dir, force=False)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.tmp_dir, ignore_errors=True)

    def test_all_packs_generated_and_win32_loadable(self) -> None:
        user32 = ctypes.windll.user32
        user32.LoadCursorFromFileW.argtypes = [ctypes.c_wchar_p]
        user32.LoadCursorFromFileW.restype = ctypes.c_void_p
        user32.DestroyCursor.argtypes = [ctypes.c_void_p]

        self.assertEqual(len(self.all_files), 12)
        for pack in OS_PACKS:
            files = self.all_files[pack.pack_id]
            self.assertEqual(len(files), 15)
            for role_spec in CURSOR_ROLES:
                fp = files[role_spec.role]
                self.assertTrue(fp.exists(), f"Missing {fp}")
                data = fp.read_bytes()
                if role_spec.animated:
                    self.assertEqual(data[:4], b"RIFF")
                    self.assertEqual(data[8:12], b"ACON")
                else:
                    res, typ, count = struct.unpack("<HHH", data[:6])
                    self.assertEqual((res, typ, count), (0, 2, 5))

                hcur = user32.LoadCursorFromFileW(str(fp.resolve()))
                self.assertTrue(bool(hcur), f"Win32 LoadCursorFromFileW failed for {fp}")
                user32.DestroyCursor(hcur)

    def test_cur_hotspot_clamping_and_multires(self) -> None:
        from PIL import Image

        img32 = Image.new("RGBA", (32, 32), (255, 0, 0, 255))
        img64 = Image.new("RGBA", (64, 64), (0, 255, 0, 255))
        cur = encode_cur([(img32, (4, 3)), (img64, (99, 99))])
        res, typ, count = struct.unpack("<HHH", cur[:6])
        self.assertEqual((res, typ, count), (0, 2, 2))
        # Largest first (64x64) with clamped hotspot (63, 63)
        w0, h0, _, _, hx0, hy0, _, _ = struct.unpack("<BBBBHHII", cur[6:22])
        self.assertEqual((w0, h0, hx0, hy0), (64, 64, 63, 63))

    def test_ani_roundtrip_structure(self) -> None:
        from PIL import Image

        f1 = [(Image.new("RGBA", (32, 32), (255, 255, 255, 255)), (16, 16))]
        f2 = [(Image.new("RGBA", (32, 32), (0, 128, 255, 255)), (16, 16))]
        ani = encode_ani([f1, f2], jiffies_per_frame=4, title="Unit Test")
        self.assertEqual(ani[:4], b"RIFF")
        self.assertEqual(ani[8:12], b"ACON")
        self.assertEqual(ani[12:16], b"anih")

    def test_isolated_registry_backup_apply_and_restore(self) -> None:
        pid = os.getpid()
        test_reg = rf"Software\OSCursorStudio_Test_{pid}\Cursors"
        test_schemes = rf"Software\OSCursorStudio_Test_{pid}\Schemes"
        backup_file = self.tmp_dir / "orig_backup.json"

        # Seed simulated original Windows cursor registry
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, test_reg, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "Windows Default")
            winreg.SetValueEx(key, "Scheme Source", 0, winreg.REG_DWORD, 2)
            winreg.SetValueEx(key, "CursorBaseSize", 0, winreg.REG_DWORD, 32)
            winreg.SetValueEx(key, "Arrow", 0, winreg.REG_SZ, r"C:\Windows\cursors\aero_arrow.cur")
            winreg.SetValueEx(key, "Wait", 0, winreg.REG_SZ, r"C:\Windows\cursors\aero_busy.ani")

        try:
            apply_pack_to_windows(
                pack_id="macos_sequoia",
                cursors_root=self.cursors_dir,
                backup_path=backup_file,
                cursor_size=48,
                reg_path=test_reg,
                schemes_reg_path=test_schemes,
                reload_system=False,
            )
            self.assertTrue(backup_file.exists())
            saved = json.loads(backup_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["Arrow"]["value"], r"C:\Windows\cursors\aero_arrow.cur")

            status = get_active_system_status(reg_path=test_reg)
            self.assertEqual(status["active_pack_id"], "macos_sequoia")
            self.assertEqual(status["base_size"], 48)

            set_system_cursor_size(64, reg_path=test_reg, reload_system=False)
            self.assertEqual(get_active_system_status(reg_path=test_reg)["base_size"], 64)

            restored = restore_original_cursors(backup_file, reg_path=test_reg, reload_system=False)
            self.assertTrue(restored)
            restored_status = get_active_system_status(reg_path=test_reg)
            self.assertIsNone(restored_status["active_pack_id"])
            self.assertEqual(restored_status["scheme_name"], "Windows Default")
            self.assertEqual(restored_status["base_size"], 32)
            self.assertEqual(restored_status["arrow_path"], r"C:\Windows\cursors\aero_arrow.cur")
        finally:
            for sub in (test_schemes, test_reg, rf"Software\OSCursorStudio_Test_{pid}"):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
                except OSError:
                    pass

    def test_export_pack_with_inf(self) -> None:
        exp = export_pack_with_inf(PACK_BY_ID["ubuntu_yaru"], self.cursors_dir, self.tmp_dir / "exports")
        inf = exp / "Install.inf"
        self.assertTrue(inf.exists())
        text = inf.read_text(encoding="utf-8")
        self.assertIn("Ubuntu Yaru", text)
        self.assertIn("Arrow.cur", text)
        self.assertIn("Wait.ani", text)
        self.assertEqual(len(list(exp.iterdir())), 16)

    def test_live_cursor_manager_cache_and_cleanup(self) -> None:
        mgr = LiveCursorManager()
        mgr.set_active_pack("win95", self.all_files["win95"])
        self.assertIsNotNone(mgr.get_hcursor("Arrow"))
        self.assertIsNotNone(mgr.get_hcursor("Wait"))
        mgr.cleanup()

    def test_gui_smoke_lifecycle(self) -> None:
        from cursor_studio.ui_app import CursorStudioApp

        app = CursorStudioApp(PROJECT_ROOT)

        def _exercise_and_close() -> None:
            if not app.pack_files_cache:
                app.root.after(50, _exercise_and_close)
                return
            self.assertEqual(len(app.pack_files_cache), 12)
            app._select_pack("ubuntu_yaru")
            app._on_category_change("لینوکس")
            app._on_tab_change("نمایش همه ۱۵ کرسر")
            app._on_tab_change("محیط تست زنده (Playground)")
            app._select_pack("haiku_os")
            app.root.update_idletasks()
            app._on_close()

        app.root.after(80, _exercise_and_close)
        app.run()


if __name__ == "__main__":
    unittest.main()
