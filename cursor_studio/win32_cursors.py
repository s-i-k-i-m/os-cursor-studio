"""Win32 cursor management: registry backup/restore, system-wide apply, INF export, and WM_SETCURSOR live preview hook."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import json
import os
import shutil
import winreg
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from .cursor_renderer import generate_pack_files
from .os_packs import CURSOR_ROLES, OSPackSpec, PACK_BY_ID

CURSORS_REG_PATH = r"Control Panel\Cursors"
SCHEMES_REG_PATH = r"Control Panel\Cursors\Schemes"

SPI_SETCURSORS = 0x0057
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

WM_SETCURSOR = 0x0020
WM_NCDESTROY = 0x0082
HTCLIENT = 1
GWLP_WNDPROC = -4

# Windows 11 stock default cursor mapping (relative to %SystemRoot%\cursors)
STOCK_WINDOWS_AERO_CURSORS: Dict[str, str] = {
    "Arrow": r"%SystemRoot%\cursors\aero_arrow.cur",
    "Help": r"%SystemRoot%\cursors\aero_helpsel.cur",
    "AppStarting": r"%SystemRoot%\cursors\aero_working.ani",
    "Wait": r"%SystemRoot%\cursors\aero_busy.ani",
    "Crosshair": "",
    "IBeam": "",
    "NWPen": r"%SystemRoot%\cursors\aero_pen.cur",
    "No": r"%SystemRoot%\cursors\aero_unavail.cur",
    "SizeNS": r"%SystemRoot%\cursors\aero_ns.cur",
    "SizeWE": r"%SystemRoot%\cursors\aero_ew.cur",
    "SizeNWSE": r"%SystemRoot%\cursors\aero_nwse.cur",
    "SizeNESW": r"%SystemRoot%\cursors\aero_nesw.cur",
    "SizeAll": r"%SystemRoot%\cursors\aero_move.cur",
    "UpArrow": r"%SystemRoot%\cursors\aero_up.cur",
    "Hand": r"%SystemRoot%\cursors\aero_link.cur",
    "Pin": r"%SystemRoot%\cursors\aero_pin.cur",
    "Person": r"%SystemRoot%\cursors\aero_person.cur",
}

_user32 = ctypes.WinDLL("user32", use_last_error=True)

_user32.LoadCursorFromFileW.argtypes = [wintypes.LPCWSTR]
_user32.LoadCursorFromFileW.restype = wintypes.HANDLE

_user32.DestroyCursor.argtypes = [wintypes.HANDLE]
_user32.DestroyCursor.restype = wintypes.BOOL

_user32.SetCursor.argtypes = [wintypes.HANDLE]
_user32.SetCursor.restype = wintypes.HANDLE

_user32.SystemParametersInfoW.argtypes = [
    wintypes.UINT,
    wintypes.UINT,
    ctypes.c_void_p,
    wintypes.UINT,
]
_user32.SystemParametersInfoW.restype = wintypes.BOOL

WNDPROC_TYPE = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    wintypes.HWND,
    wintypes.UINT,
    ctypes.c_size_t,
    ctypes.c_ssize_t,
)

if ctypes.sizeof(ctypes.c_void_p) == 8:
    _SetWindowLongPtr = _user32.SetWindowLongPtrW
else:
    _SetWindowLongPtr = _user32.SetWindowLongW

_SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
_SetWindowLongPtr.restype = ctypes.c_void_p

_user32.CallWindowProcW.argtypes = [
    ctypes.c_void_p,
    wintypes.HWND,
    wintypes.UINT,
    ctypes.c_size_t,
    ctypes.c_ssize_t,
]
_user32.CallWindowProcW.restype = ctypes.c_ssize_t


def set_process_dpi_aware() -> None:
    """Enable per-monitor DPI awareness so Windows UI & cursor previews stay sharp."""
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            _user32.SetProcessDPIAware()
        except Exception:
            pass


def read_current_cursor_registry(reg_path: str = CURSORS_REG_PATH) -> Dict[str, Any]:
    """Read all values in HKCU\\Control Panel\\Cursors with their registry types."""
    snapshot: Dict[str, Any] = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_READ) as key:
        idx = 0
        while True:
            try:
                name, value, reg_type = winreg.EnumValue(key, idx)
                snapshot[name] = {"value": value, "type": reg_type}
                idx += 1
            except OSError:
                break
    return snapshot


def ensure_original_backup(backup_path: Path, reg_path: str = CURSORS_REG_PATH) -> Path:
    """
    Save the user's pre-app Windows cursor registry configuration once.
    Never overwrites an existing backup file so original settings stay safe.
    """
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    if not backup_path.exists():
        snapshot = read_current_cursor_registry(reg_path=reg_path)
        backup_path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")
    return backup_path


def broadcast_cursor_reload() -> bool:
    """Notify Windows & all running apps to reload cursors from registry."""
    ok = bool(
        _user32.SystemParametersInfoW(
            SPI_SETCURSORS,
            0,
            None,
            SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
        )
    )
    return ok


def get_active_system_status(reg_path: str = CURSORS_REG_PATH) -> Dict[str, Any]:
    """Inspect current Windows registry to detect which scheme & cursor size are active."""
    snap = read_current_cursor_registry(reg_path=reg_path)
    scheme_name = str(snap.get("", {}).get("value") or "Windows Default")
    base_size = int(snap.get("CursorBaseSize", {}).get("value") or 32)
    arrow_path = str(snap.get("Arrow", {}).get("value") or "")

    active_pack_id: Optional[str] = None
    for pack_id, pack in PACK_BY_ID.items():
        if scheme_name == f"OS Cursor Studio - {pack.name}" or f"\\{pack_id}\\Arrow.cur" in arrow_path:
            active_pack_id = pack_id
            break

    return {
        "scheme_name": scheme_name,
        "base_size": base_size,
        "arrow_path": arrow_path,
        "active_pack_id": active_pack_id,
    }


def apply_pack_to_windows(
    pack_id: str,
    cursors_root: Path,
    backup_path: Path,
    cursor_size: int = 32,
    reg_path: str = CURSORS_REG_PATH,
    schemes_reg_path: str = SCHEMES_REG_PATH,
    reload_system: bool = True,
) -> Dict[str, Path]:
    """
    Backup original cursors (if not yet backed up), ensure pack files exist,
    write HKCU\\Control Panel\\Cursors entries, and reload Windows cursors.
    """
    if pack_id not in PACK_BY_ID:
        raise KeyError(f"Unknown OS cursor pack: {pack_id}")

    ensure_original_backup(backup_path, reg_path=reg_path)
    pack = PACK_BY_ID[pack_id]
    files = generate_pack_files(pack, cursors_root, force=False)

    # Copy active pack into stable %LOCALAPPDATA% mirror if cursors_root is writable/present,
    # or point directly to generated files when inside user workspace.
    for fp in files.values():
        if not fp.exists():
            raise FileNotFoundError(f"Missing generated cursor file: {fp}")

    scheme_label = f"OS Cursor Studio - {pack.name}"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, scheme_label)
        winreg.SetValueEx(key, "Scheme Source", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "CursorBaseSize", 0, winreg.REG_DWORD, int(cursor_size))

        for role_spec in CURSOR_ROLES:
            path_str = str(files[role_spec.role].resolve())
            winreg.SetValueEx(key, role_spec.registry_key, 0, winreg.REG_SZ, path_str)

        # Keep Pin/Person consistent with Hand
        hand_str = str(files["Hand"].resolve())
        winreg.SetValueEx(key, "Pin", 0, winreg.REG_SZ, hand_str)
        winreg.SetValueEx(key, "Person", 0, winreg.REG_SZ, hand_str)

    # Register scheme in classic Windows Mouse Pointers list (13 standard slots)
    scheme_order = [
        "Arrow", "Help", "AppStarting", "Wait", "Crosshair", "IBeam", "NWPen",
        "No", "SizeNS", "SizeWE", "SizeNWSE", "SizeNESW", "SizeAll", "UpArrow", "Hand",
    ]
    scheme_value = ",".join(str(files[r].resolve()) for r in scheme_order)
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, schemes_reg_path, 0, winreg.KEY_SET_VALUE) as skey:
            winreg.SetValueEx(skey, scheme_label, 0, winreg.REG_SZ, scheme_value)
    except OSError:
        pass

    if reload_system:
        if not broadcast_cursor_reload():
            raise ctypes.WinError(ctypes.get_last_error())

    return files


def set_system_cursor_size(
    cursor_size: int,
    reg_path: str = CURSORS_REG_PATH,
    reload_system: bool = True,
) -> None:
    """Update CursorBaseSize in registry and notify Windows."""
    clamped = max(32, min(128, int(cursor_size)))
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "CursorBaseSize", 0, winreg.REG_DWORD, clamped)
    if reload_system:
        broadcast_cursor_reload()


def restore_original_cursors(
    backup_path: Path,
    reg_path: str = CURSORS_REG_PATH,
    reload_system: bool = True,
) -> bool:
    """
    Restore the user's exact pre-app cursor settings from backup_path.
    Falls back to stock Windows Aero defaults if no backup exists.
    """
    if backup_path.exists():
        snapshot = json.loads(backup_path.read_text(encoding="utf-8"))
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
            for name, entry in snapshot.items():
                val = entry["value"]
                rtype = int(entry["type"])
                winreg.SetValueEx(key, name, 0, rtype, val)
        if reload_system:
            broadcast_cursor_reload()
        return True

    reset_to_windows_aero_default(reg_path=reg_path, reload_system=reload_system)
    return False


def reset_to_windows_aero_default(
    reg_path: str = CURSORS_REG_PATH,
    reload_system: bool = True,
) -> None:
    """Reset Windows cursors to stock Windows 10/11 Aero default scheme."""
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "Windows Default")
        winreg.SetValueEx(key, "Scheme Source", 0, winreg.REG_DWORD, 2)
        winreg.SetValueEx(key, "CursorBaseSize", 0, winreg.REG_DWORD, 32)
        for reg_key, val in STOCK_WINDOWS_AERO_CURSORS.items():
            expanded = os.path.expandvars(val) if val else ""
            winreg.SetValueEx(key, reg_key, 0, winreg.REG_SZ, expanded)
    if reload_system:
        broadcast_cursor_reload()


def export_pack_with_inf(pack: OSPackSpec, cursors_root: Path, export_dir: Path) -> Path:
    """
    Export all 15 cursor files plus a right-click-installable Windows Install.inf
    into `export_dir / pack.pack_id`.
    """
    files = generate_pack_files(pack, cursors_root, force=False)
    target_dir = export_dir / pack.pack_id
    target_dir.mkdir(parents=True, exist_ok=True)

    for role_spec in CURSOR_ROLES:
        src = files[role_spec.role]
        shutil.copy2(src, target_dir / src.name)

    scheme_order = [
        ("pointer", "Arrow.cur"),
        ("help", "Help.cur"),
        ("work", "AppStarting.ani"),
        ("busy", "Wait.ani"),
        ("cross", "Crosshair.cur"),
        ("text", "IBeam.cur"),
        ("hand", "NWPen.cur"),
        ("unavailiable", "No.cur"),
        ("vert", "SizeNS.cur"),
        ("horz", "SizeWE.cur"),
        ("dgn1", "SizeNWSE.cur"),
        ("dgn2", "SizeNESW.cur"),
        ("move", "SizeAll.cur"),
        ("alternate", "UpArrow.cur"),
        ("link", "Hand.cur"),
    ]
    scheme_reg_csv = ",".join(f'"%10%\\%CUR_DIR%\\%{var}%"' for var, _ in scheme_order)
    cur_list = "\n".join(fn for _, fn in scheme_order)
    strings_list = "\n".join(f'{var} = "{fn}"' for var, fn in scheme_order)

    inf_content = f"""; {pack.name} Cursor Pack - Generated by OS Cursor Studio
[Version]
signature="$CHICAGO$"

[DefaultInstall]
CopyFiles = Scheme.Cur
AddReg    = Scheme.Reg

[DestinationDirs]
Scheme.Cur = 10,"%CUR_DIR%"

[Scheme.Reg]
HKCU,"Control Panel\\Cursors\\Schemes","%SCHEME_NAME%",,"{scheme_reg_csv}"

[Scheme.Cur]
{cur_list}

[Strings]
CUR_DIR     = "Cursors\\OSCursorStudio_{pack.pack_id}"
SCHEME_NAME = "{pack.name} (OS Cursor Studio)"
{strings_list}
"""
    (target_dir / "Install.inf").write_text(inf_content, encoding="utf-8")
    return target_dir


# ---------------------------------------------------------------------------
# Live In-App Win32 WM_SETCURSOR Subclassing Hook
# ---------------------------------------------------------------------------

class LiveCursorManager:
    """
    Loads real .cur/.ani HCURSOR handles via LoadCursorFromFileW and overrides
    WM_SETCURSOR on hooked child HWNDs so hovering shows true OS cursors live.
    """

    def __init__(self) -> None:
        self._handle_cache: Dict[str, Dict[str, int]] = {}
        self._active_pack_id: Optional[str] = None
        self._hwnd_roles: Dict[int, str] = {}
        self._orig_procs: Dict[int, int] = {}
        self._proc_refs: Dict[int, Any] = {}

    def preload_pack(self, pack_id: str, files: Dict[str, Path]) -> None:
        """Load HCURSOR handles for all 15 roles of `pack_id` (cached)."""
        if pack_id in self._handle_cache:
            return
        handles: Dict[str, int] = {}
        for role, fp in files.items():
            h = _user32.LoadCursorFromFileW(str(fp.resolve()))
            if h:
                handles[role] = int(h)
        self._handle_cache[pack_id] = handles

    def set_active_pack(self, pack_id: str, files: Dict[str, Path]) -> None:
        self.preload_pack(pack_id, files)
        self._active_pack_id = pack_id

    def get_hcursor(self, role: str) -> Optional[int]:
        if not self._active_pack_id:
            return None
        return self._handle_cache.get(self._active_pack_id, {}).get(role)

    def hook_hwnd(self, hwnd: int, default_role: str = "Arrow") -> None:
        """Subclass a Win32 HWND (e.g. a Tk Canvas) to apply custom HCURSOR on WM_SETCURSOR."""
        if not hwnd or hwnd in self._orig_procs:
            self._hwnd_roles[hwnd] = default_role
            return

        self._hwnd_roles[hwnd] = default_role

        def _wnd_proc(h: int, msg: int, w_param: int, l_param: int) -> int:
            if msg == WM_SETCURSOR and (l_param & 0xFFFF) == HTCLIENT:
                role = self._hwnd_roles.get(h)
                if role:
                    hcur = self.get_hcursor(role)
                    if hcur:
                        _user32.SetCursor(wintypes.HANDLE(hcur))
                        return 1
            elif msg == WM_NCDESTROY:
                orig = self._orig_procs.pop(h, None)
                self._hwnd_roles.pop(h, None)
                self._proc_refs.pop(h, None)
                if orig:
                    _SetWindowLongPtr(h, GWLP_WNDPROC, ctypes.c_void_p(orig))
                    return _user32.CallWindowProcW(ctypes.c_void_p(orig), h, msg, w_param, l_param)

            orig_ptr = self._orig_procs.get(h)
            if orig_ptr:
                return _user32.CallWindowProcW(ctypes.c_void_p(orig_ptr), h, msg, w_param, l_param)
            return 0

        cb = WNDPROC_TYPE(_wnd_proc)
        fn_ptr = ctypes.cast(cb, ctypes.c_void_p).value
        orig_ptr = _SetWindowLongPtr(hwnd, GWLP_WNDPROC, ctypes.c_void_p(fn_ptr))
        if orig_ptr:
            self._proc_refs[hwnd] = cb
            self._orig_procs[hwnd] = int(orig_ptr)

    def set_hwnd_role(self, hwnd: int, role: Optional[str], apply_now: bool = True) -> None:
        """Update the cursor role for a hooked HWND and optionally apply immediately."""
        if role is None:
            self._hwnd_roles.pop(hwnd, None)
            return
        self._hwnd_roles[hwnd] = role
        if apply_now:
            hcur = self.get_hcursor(role)
            if hcur:
                _user32.SetCursor(wintypes.HANDLE(hcur))

    def cleanup(self) -> None:
        """Unhook all subclassed windows and release loaded HCURSOR handles."""
        for hwnd, orig in list(self._orig_procs.items()):
            try:
                _SetWindowLongPtr(hwnd, GWLP_WNDPROC, ctypes.c_void_p(orig))
            except Exception:
                pass
        self._orig_procs.clear()
        self._proc_refs.clear()
        self._hwnd_roles.clear()

        for handles in self._handle_cache.values():
            for hcur in handles.values():
                try:
                    _user32.DestroyCursor(wintypes.HANDLE(hcur))
                except Exception:
                    pass
        self._handle_cache.clear()
