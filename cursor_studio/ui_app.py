"""OS Cursor Studio Desktop UI (CustomTkinter + Live Win32 Cursor Playground + System Tray)."""

from __future__ import annotations

import os
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

try:
    import pystray
    HAS_PYSTRAY = True
except Exception:
    pystray = None
    HAS_PYSTRAY = False

from .cursor_renderer import generate_all_packs, generate_pack_files, render_preview_image
from .os_packs import CURSOR_ROLES, OS_PACKS, OSPackSpec, PACK_BY_ID, ROLE_BY_NAME
from .win32_cursors import (
    LiveCursorManager,
    apply_pack_to_windows,
    ensure_original_backup,
    export_pack_with_inf,
    get_active_system_status,
    reset_to_windows_aero_default,
    restore_original_cursors,
    set_system_cursor_size,
)


class CursorStudioApp:
    """Main desktop application window for experiencing and applying OS cursor packs."""

    BG_DARK = "#0E1218"
    PANEL_BG = "#161C26"
    CARD_BG = "#1D2533"
    CARD_HOVER = "#253042"
    BORDER_COL = "#2B364A"
    TEXT_MAIN = "#F1F5F9"
    TEXT_MUTED = "#94A3B8"

    def __init__(self, app_root: Path) -> None:
        self.app_root = app_root
        self.cursors_dir = app_root / "generated_cursors"
        self.backup_path = app_root / "backups" / "original_cursors.json"
        self.exports_dir = app_root / "exports"

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.root = ctk.CTk()
        self.root.title("OS Cursor Studio — تجربه کرسر سیستم‌عامل‌ها روی ویندوز")
        self.root.geometry("1180x730")
        self.root.minsize(1000, 640)
        self.root.configure(fg_color=self.BG_DARK)

        self.live_mgr = LiveCursorManager()
        self.pack_files_cache: Dict[str, Dict[str, Path]] = {}
        self._ui_queue: queue.Queue[Callable[[], None]] = queue.Queue()
        self._photo_refs: Dict[str, ImageTk.PhotoImage] = {}
        self._frame_photo_cache: Dict[Tuple[str, str, int, int], ImageTk.PhotoImage] = {}
        self._ctk_img_refs: Dict[str, ctk.CTkImage] = {}
        self._sidebar_cards: Dict[str, ctk.CTkFrame] = {}
        self._sidebar_badges: Dict[str, ctk.CTkLabel] = {}
        self._sc_cur_sz: int = 52

        self.selected_pack_id: str = "macos_sequoia"
        self.current_category: str = "all"
        self.current_tab: str = "playground"
        self.cursor_size_var = ctk.StringVar(value="32px")
        self.anim_tick: int = 0
        self._toast_after_id: Optional[str] = None
        self._tray_icon = None
        self._is_closing = False

        # Playground interactive state
        self._win_rect = [28, 24, 590, 368]  # x1, y1, x2, y2 inside playground canvas
        self._drag_mode: Optional[str] = None
        self._drag_start = (0, 0)
        self._drag_orig_rect = list(self._win_rect)
        self._editor_text = "اینجا کلیک و تایپ کنید"
        self._editor_focused = False
        self._pen_strokes: List[List[Tuple[int, int]]] = []
        self._current_stroke: Optional[List[Tuple[int, int]]] = None
        self._crosshair_pos: Optional[Tuple[int, int]] = None
        self._pg_feedback_msg = "ماوس را روی بخش‌های مختلف دسکتاپ شبیه‌سازی‌شده حرکت دهید"
        self._pg_hover_role = "Arrow"
        self._pg_zones: List[Tuple[Tuple[int, int, int, int], str]] = []
        self._showcase_cards: List[Tuple[Tuple[int, int, int, int], str]] = []
        self._showcase_hover_role: Optional[str] = None
        self._pg_hwnd: Optional[int] = None
        self._sc_hwnd: Optional[int] = None

        self._set_window_icon()
        self._build_layout()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Ensure initial cursor backup exists without altering anything, generate packs cleanly
        ensure_original_backup(self.backup_path)
        self._bootstrap_packs()
        self.root.after(30, self._poll_ui_queue)

    def _poll_ui_queue(self) -> None:
        if self._is_closing:
            return
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception:
                pass
        if not self._is_closing:
            self.root.after(40, self._poll_ui_queue)

    def _set_window_icon(self) -> None:
        try:
            ico_img = render_preview_image(PACK_BY_ID["macos_sequoia"], "Arrow", size=64)
            icon_path = self.app_root / "generated_cursors" / "_app_icon.ico"
            icon_path.parent.mkdir(parents=True, exist_ok=True)
            ico_img.save(icon_path, format="ICO", sizes=[(64, 64), (32, 32)])
            self.root.iconbitmap(str(icon_path))
        except Exception:
            pass

    def _bootstrap_packs(self) -> None:
        self._set_status_banner("در حال آماده‌سازی بسته‌های کرسر...")

        def _worker() -> None:
            all_files = generate_all_packs(self.cursors_dir, force=False)
            def _finish() -> None:
                self.pack_files_cache = all_files
                self._on_packs_ready()
            self._ui_queue.put(_finish)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_packs_ready(self) -> None:
        self.root.update_idletasks()
        self._pg_hwnd = self.playground_canvas.winfo_id()
        self._sc_hwnd = self.showcase_canvas.winfo_id()
        self.live_mgr.hook_hwnd(self._pg_hwnd, default_role="Arrow")
        self.live_mgr.hook_hwnd(self._sc_hwnd, default_role="Arrow")

        # Detect if user already has one of our packs applied on Windows
        sys_status = get_active_system_status()
        if sys_status.get("active_pack_id") in PACK_BY_ID:
            self.selected_pack_id = sys_status["active_pack_id"]
        sz = sys_status.get("base_size", 32)
        if f"{sz}px" in ("32px", "48px", "64px", "96px"):
            self.cursor_size_var.set(f"{sz}px")

        self._populate_sidebar()
        self._select_pack(self.selected_pack_id)
        self._refresh_system_status_ui()
        self._start_animation_loop()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_layout(self) -> None:
        # Top Header Bar
        header = ctk.CTkFrame(self.root, fg_color=self.PANEL_BG, corner_radius=0, height=74)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left", padx=20, pady=10)

        ctk.CTkLabel(
            title_box,
            text="OS Cursor Studio",
            font=ctk.CTkFont("Segoe UI", 20, "bold"),
            text_color=self.TEXT_MAIN,
        ).pack(anchor="w")

        self.system_status_lbl = ctk.CTkLabel(
            title_box,
            text="وضعیت ویندوز: در حال بررسی...",
            font=ctk.CTkFont("Segoe UI", 12),
            text_color="#38BDF8",
        )
        self.system_status_lbl.pack(anchor="w")

        # Right Header Action Controls
        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.pack(side="right", padx=18, pady=12)

        size_box = ctk.CTkFrame(actions, fg_color="transparent")
        size_box.pack(side="left", padx=(0, 12))
        ctk.CTkLabel(
            size_box,
            text="اندازه کرسر",
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=self.TEXT_MUTED,
        ).pack(side="left", padx=(0, 6))

        self.size_seg = ctk.CTkSegmentedButton(
            size_box,
            values=["32px", "48px", "64px", "96px"],
            variable=self.cursor_size_var,
            command=self._on_size_changed,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            height=32,
        )
        self.size_seg.pack(side="left")

        if HAS_PYSTRAY:
            ctk.CTkButton(
                actions,
                text="Tray",
                width=64,
                height=34,
                fg_color="#232C3B",
                hover_color="#2F3B4F",
                font=ctk.CTkFont("Segoe UI", 12, "bold"),
                command=self._minimize_to_tray,
            ).pack(side="left", padx=4)

        ctk.CTkButton(
            actions,
            text="خروجی بسته (.INF)",
            width=126,
            height=34,
            fg_color="#232C3B",
            hover_color="#2F3B4F",
            font=ctk.CTkFont("Segoe UI", 12),
            command=self._on_export_pack,
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            actions,
            text="بازگردانی کرسر اصلی ویندوز",
            width=165,
            height=34,
            fg_color="#33261A",
            hover_color="#4B3623",
            border_width=1,
            border_color="#D97706",
            text_color="#FCD34D",
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self._on_restore_windows,
        ).pack(side="left", padx=6)

        self.apply_btn = ctk.CTkButton(
            actions,
            text="اعمال روی کل ویندوز",
            width=155,
            height=34,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            command=self._on_apply_windows,
        )
        self.apply_btn.pack(side="left", padx=(4, 0))

        # Subtle bottom divider under header
        ctk.CTkFrame(self.root, height=1, fg_color=self.BORDER_COL).pack(fill="x")

        # Main Body Split (Left Sidebar + Right Workspace)
        body = ctk.CTkFrame(self.root, fg_color=self.BG_DARK, corner_radius=0)
        body.pack(fill="both", expand=True)

        # Left Sidebar
        sidebar = ctk.CTkFrame(body, width=305, fg_color=self.PANEL_BG, corner_radius=0)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        cat_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        cat_frame.pack(fill="x", padx=12, pady=(12, 8))

        self.cat_seg = ctk.CTkSegmentedButton(
            cat_frame,
            values=["همه", "مدرن", "لینوکس", "کلاسیک"],
            command=self._on_category_change,
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            height=30,
        )
        self.cat_seg.set("همه")
        self.cat_seg.pack(fill="x")

        self.sidebar_scroll = ctk.CTkScrollableFrame(
            sidebar,
            fg_color="transparent",
            scrollbar_button_color="#2B364A",
            scrollbar_button_hover_color="#3B4963",
        )
        self.sidebar_scroll.pack(fill="both", expand=True, padx=8, pady=(0, 10))

        # Divider between sidebar and main workspace
        ctk.CTkFrame(body, width=1, fg_color=self.BORDER_COL).pack(side="left", fill="y")

        # Right Workspace
        workspace = ctk.CTkFrame(body, fg_color=self.BG_DARK, corner_radius=0)
        workspace.pack(side="left", fill="both", expand=True, padx=14, pady=10)

        # Hero Pack Info Card
        hero = ctk.CTkFrame(
            workspace,
            fg_color=self.PANEL_BG,
            border_width=1,
            border_color=self.BORDER_COL,
            corner_radius=12,
        )
        hero.pack(fill="x", pady=(0, 10))

        hero_left = ctk.CTkFrame(hero, fg_color="transparent")
        hero_left.pack(side="left", fill="both", expand=True, padx=16, pady=12)

        title_row = ctk.CTkFrame(hero_left, fg_color="transparent")
        title_row.pack(anchor="w", fill="x")

        self.hero_name_lbl = ctk.CTkLabel(
            title_row,
            text="macOS Sequoia",
            font=ctk.CTkFont("Segoe UI", 21, "bold"),
            text_color=self.TEXT_MAIN,
        )
        self.hero_name_lbl.pack(side="left")

        self.hero_badge_lbl = ctk.CTkLabel(
            title_row,
            text="Apple • 2024",
            font=ctk.CTkFont("Segoe UI", 11, "bold"),
            fg_color="#1E3A5F",
            text_color="#93C5FD",
            corner_radius=6,
            padx=8,
            pady=2,
        )
        self.hero_badge_lbl.pack(side="left", padx=10)

        self.hero_desc_lbl = ctk.CTkLabel(
            hero_left,
            text="",
            font=ctk.CTkFont("Segoe UI", 12),
            text_color=self.TEXT_MUTED,
            justify="right",
            anchor="w",
            wraplength=560,
        )
        self.hero_desc_lbl.pack(anchor="w", fill="x", pady=(4, 0))

        # Hero Right: Live Animated Trio Preview (Arrow, Hand, Wait)
        hero_right = ctk.CTkFrame(hero, fg_color="#11161F", corner_radius=10, border_width=1, border_color=self.BORDER_COL)
        hero_right.pack(side="right", padx=14, pady=10)

        self.hero_preview_canvas = tk.Canvas(
            hero_right,
            width=192,
            height=64,
            bg="#11161F",
            highlightthickness=0,
        )
        self.hero_preview_canvas.pack(padx=6, pady=4)

        # Workspace Mode Bar + Toast Notification
        mode_row = ctk.CTkFrame(workspace, fg_color="transparent")
        mode_row.pack(fill="x", pady=(0, 8))

        self.tab_seg = ctk.CTkSegmentedButton(
            mode_row,
            values=["محیط تست زنده (Playground)", "نمایش همه ۱۵ کرسر"],
            command=self._on_tab_change,
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            height=34,
        )
        self.tab_seg.set("محیط تست زنده (Playground)")
        self.tab_seg.pack(side="left")

        self.toast_lbl = ctk.CTkLabel(
            mode_row,
            text="",
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            text_color="#34D399",
        )
        self.toast_lbl.pack(side="right", padx=8)

        # Container for Tab Views
        self.tab_container = ctk.CTkFrame(
            workspace,
            fg_color=self.PANEL_BG,
            border_width=1,
            border_color=self.BORDER_COL,
            corner_radius=12,
        )
        self.tab_container.pack(fill="both", expand=True)

        # Tab 1: Playground Canvas + Live Role Footer
        self.playground_frame = ctk.CTkFrame(self.tab_container, fg_color="transparent")
        self.playground_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.playground_canvas = tk.Canvas(
            self.playground_frame,
            bg="#10151E",
            highlightthickness=0,
        )
        self.playground_canvas.pack(fill="both", expand=True)

        # Bind interactive Playground events
        self.playground_canvas.bind("<Configure>", lambda _e: self._draw_playground())
        self.playground_canvas.bind("<Motion>", self._on_pg_motion)
        self.playground_canvas.bind("<ButtonPress-1>", self._on_pg_press)
        self.playground_canvas.bind("<B1-Motion>", self._on_pg_drag)
        self.playground_canvas.bind("<ButtonRelease-1>", self._on_pg_release)
        self.playground_canvas.bind("<Key>", self._on_pg_key)

        pg_footer = ctk.CTkFrame(self.playground_frame, fg_color="#11161F", height=36, corner_radius=8)
        pg_footer.pack(fill="x", pady=(8, 0))
        pg_footer.pack_propagate(False)

        self.pg_role_lbl = ctk.CTkLabel(
            pg_footer,
            text="نقش فعال  •  Arrow  •  نشانگر عادی",
            font=ctk.CTkFont("Segoe UI", 12, "bold"),
            text_color="#60A5FA",
        )
        self.pg_role_lbl.pack(side="left", padx=12)

        self.pg_hint_lbl = ctk.CTkLabel(
            pg_footer,
            text=self._pg_feedback_msg,
            font=ctk.CTkFont("Segoe UI", 11),
            text_color=self.TEXT_MUTED,
        )
        self.pg_hint_lbl.pack(side="right", padx=12)

        # Tab 2: All 15 Cursors Showcase Canvas
        self.showcase_frame = ctk.CTkFrame(self.tab_container, fg_color="transparent")

        self.showcase_canvas = tk.Canvas(
            self.showcase_frame,
            bg="#10151E",
            highlightthickness=0,
        )
        self.showcase_canvas.pack(fill="both", expand=True)
        self.showcase_canvas.bind("<Configure>", lambda _e: self._draw_showcase())
        self.showcase_canvas.bind("<Motion>", self._on_sc_motion)

        sc_footer = ctk.CTkFrame(self.showcase_frame, fg_color="#11161F", height=36, corner_radius=8)
        sc_footer.pack(fill="x", pady=(8, 0))
        sc_footer.pack_propagate(False)

        self.sc_info_lbl = ctk.CTkLabel(
            sc_footer,
            text="ماوس را روی هر کدام از ۱۵ کارت ببرید تا کرسر واقعی سیستم‌عامل انتخاب‌شده را روی نشانگر خود ببینید",
            font=ctk.CTkFont("Segoe UI", 12),
            text_color="#93C5FD",
        )
        self.sc_info_lbl.pack(side="left", padx=12)

    # ------------------------------------------------------------------
    # Sidebar & Pack Selection
    # ------------------------------------------------------------------

    def _populate_sidebar(self) -> None:
        for child in self.sidebar_scroll.winfo_children():
            child.destroy()
        self._sidebar_cards.clear()
        self._sidebar_badges.clear()

        cat_map = {
            "همه": "all",
            "مدرن": "modern",
            "لینوکس": "linux",
            "کلاسیک": "retro",
        }
        active_cat = cat_map.get(self.current_category, "all")

        for pack in OS_PACKS:
            if active_cat != "all" and pack.category != active_cat:
                continue

            card = ctk.CTkFrame(
                self.sidebar_scroll,
                fg_color=self.CARD_BG,
                border_width=1,
                border_color=self.BORDER_COL,
                corner_radius=10,
                cursor="hand2",
            )
            card.pack(fill="x", pady=4, padx=2)

            # Mini Arrow icon preview
            thumb_key = f"thumb_{pack.pack_id}"
            if thumb_key not in self._ctk_img_refs:
                arrow_img = render_preview_image(pack, "Arrow", size=38)
                self._ctk_img_refs[thumb_key] = ctk.CTkImage(
                    light_image=arrow_img,
                    dark_image=arrow_img,
                    size=(34, 34),
                )

            icon_wrap = ctk.CTkFrame(card, fg_color="#11161F", width=42, height=42, corner_radius=8)
            icon_wrap.pack(side="left", padx=(8, 10), pady=8)
            icon_wrap.pack_propagate(False)
            icon_lbl = ctk.CTkLabel(icon_wrap, text="", image=self._ctk_img_refs[thumb_key])
            icon_lbl.pack(expand=True)

            text_col = ctk.CTkFrame(card, fg_color="transparent")
            text_col.pack(side="left", fill="both", expand=True, pady=7)

            top_line = ctk.CTkFrame(text_col, fg_color="transparent")
            top_line.pack(fill="x", padx=(0, 8))

            name_lbl = ctk.CTkLabel(
                top_line,
                text=pack.name,
                font=ctk.CTkFont("Segoe UI", 13, "bold"),
                text_color=self.TEXT_MAIN,
                anchor="w",
            )
            name_lbl.pack(side="left")

            badge_lbl = ctk.CTkLabel(
                top_line,
                text="",
                font=ctk.CTkFont("Segoe UI", 10, "bold"),
                text_color="#34D399",
            )
            badge_lbl.pack(side="right")

            sub_lbl = ctk.CTkLabel(
                text_col,
                text=pack.subtitle_fa,
                font=ctk.CTkFont("Segoe UI", 10),
                text_color=self.TEXT_MUTED,
                anchor="w",
                wraplength=205,
                justify="right",
            )
            sub_lbl.pack(anchor="w", fill="x", padx=(0, 6))

            # Bind click across card and children
            for widget in (card, icon_wrap, icon_lbl, text_col, top_line, name_lbl, badge_lbl, sub_lbl):
                widget.bind("<Button-1>", lambda _e, pid=pack.pack_id: self._select_pack(pid))

            self._sidebar_cards[pack.pack_id] = card
            self._sidebar_badges[pack.pack_id] = badge_lbl

        self._refresh_sidebar_highlights()

    def _refresh_sidebar_highlights(self) -> None:
        sys_status = get_active_system_status()
        active_win_id = sys_status.get("active_pack_id")

        for pid, card in self._sidebar_cards.items():
            pack = PACK_BY_ID[pid]
            if pid == self.selected_pack_id:
                card.configure(fg_color="#233046", border_color=pack.accent_color, border_width=2)
            else:
                card.configure(fg_color=self.CARD_BG, border_color=self.BORDER_COL, border_width=1)

            badge = self._sidebar_badges.get(pid)
            if badge:
                badge.configure(text="فعال در ویندوز" if pid == active_win_id else "")

    def _select_pack(self, pack_id: str) -> None:
        if pack_id not in PACK_BY_ID:
            return
        self.selected_pack_id = pack_id
        pack = PACK_BY_ID[pack_id]

        # Ensure generated files & preload Win32 HCURSOR handles
        files = self.pack_files_cache.get(pack_id)
        if not files:
            files = generate_pack_files(pack, self.cursors_dir, force=False)
            self.pack_files_cache[pack_id] = files
        self.live_mgr.set_active_pack(pack_id, files)

        self.hero_name_lbl.configure(text=pack.name)
        self.hero_badge_lbl.configure(text=f"{pack.vendor} • {pack.era} • {pack.category_fa}")
        self.hero_desc_lbl.configure(text=pack.description_fa)
        btn_fg = "#111827" if pack.pack_id == "haiku_os" else "#FFFFFF"
        self.apply_btn.configure(fg_color=pack.accent_color, text_color=btn_fg)

        # Keep photo cache bounded to active packs
        if len(self._frame_photo_cache) > 180:
            self._frame_photo_cache.clear()

        self._refresh_sidebar_highlights()
        self._draw_hero_trio()
        self._draw_playground()
        self._draw_showcase()

        if self._pg_hwnd:
            self.live_mgr.set_hwnd_role(self._pg_hwnd, self._pg_hover_role, apply_now=False)

    def _on_category_change(self, val: str) -> None:
        self.current_category = val
        self._populate_sidebar()

    def _on_tab_change(self, val: str) -> None:
        if "Playground" in val:
            self.current_tab = "playground"
            self.showcase_frame.pack_forget()
            self.playground_frame.pack(fill="both", expand=True, padx=10, pady=10)
            self._draw_playground()
        else:
            self.current_tab = "showcase"
            self.playground_frame.pack_forget()
            self.showcase_frame.pack(fill="both", expand=True, padx=10, pady=10)
            self._draw_showcase()

    # ------------------------------------------------------------------
    # Windows System Actions
    # ------------------------------------------------------------------

    def _parse_cursor_size(self) -> int:
        raw = self.cursor_size_var.get().replace("px", "").strip()
        return int(raw) if raw.isdigit() else 32

    def _on_size_changed(self, _val: str) -> None:
        size = self._parse_cursor_size()
        sys_status = get_active_system_status()
        if sys_status.get("active_pack_id"):
            try:
                set_system_cursor_size(size, reload_system=True)
                self._refresh_system_status_ui()
                self._show_toast(f"اندازه کرسر سیستم به {size}px تغییر یافت")
            except Exception as exc:
                self._show_toast(f"خطا در تغییر اندازه: {exc}", error=True)
        else:
            self._show_toast(f"اندازه پیش‌فرض برای اعمال انتخاب شد: {size}px")

    def _on_apply_windows(self) -> None:
        pack = PACK_BY_ID[self.selected_pack_id]
        size = self._parse_cursor_size()
        try:
            apply_pack_to_windows(
                pack_id=pack.pack_id,
                cursors_root=self.cursors_dir,
                backup_path=self.backup_path,
                cursor_size=size,
                reload_system=True,
            )
            self._refresh_system_status_ui()
            self._refresh_sidebar_highlights()
            self._refresh_tray_menu()
            self._show_toast(f"کرسرهای {pack.name} روی کل ویندوز فعال شد!")
        except Exception as exc:
            self._show_toast(f"خطا در اعمال کرسر: {exc}", error=True)

    def _on_restore_windows(self) -> None:
        try:
            restored_from_backup = restore_original_cursors(self.backup_path, reload_system=True)
            sys_status = get_active_system_status()
            sz = sys_status.get("base_size", 32)
            if f"{sz}px" in ("32px", "48px", "64px", "96px"):
                self.cursor_size_var.set(f"{sz}px")
            self._refresh_system_status_ui()
            self._refresh_sidebar_highlights()
            self._refresh_tray_menu()
            msg = (
                "کرسر اصلی ویندوز از نسخه پشتیبان بازگردانی شد"
                if restored_from_backup
                else "کرسر به پیش‌فرض استاندارد ویندوز بازگشت"
            )
            self._show_toast(msg)
        except Exception as exc:
            self._show_toast(f"خطا در بازگردانی: {exc}", error=True)

    def _on_export_pack(self) -> None:
        pack = PACK_BY_ID[self.selected_pack_id]
        try:
            out_dir = export_pack_with_inf(pack, self.cursors_dir, self.exports_dir)
            self._show_toast(f"بسته و فایل Install.inf در exports/{pack.pack_id} ذخیره شد")
            subprocess.Popen(["explorer", str(out_dir.resolve())])
        except Exception as exc:
            self._show_toast(f"خطا در خروجی گرفتن: {exc}", error=True)

    def _refresh_system_status_ui(self) -> None:
        status = get_active_system_status()
        active_id = status.get("active_pack_id")
        size = status.get("base_size", 32)
        if active_id and active_id in PACK_BY_ID:
            pack = PACK_BY_ID[active_id]
            self._set_status_banner(f"فعال روی ویندوز  •  {pack.name} ({size}px)  •  پشتیبان ذخیره شده", color="#34D399")
        else:
            scheme = status.get("scheme_name", "Windows Default")
            self._set_status_banner(f"وضعیت فعلی ویندوز  •  {scheme} ({size}px)", color="#38BDF8")

    def _set_status_banner(self, text: str, color: str = "#38BDF8") -> None:
        self.system_status_lbl.configure(text=text, text_color=color)

    def _show_toast(self, message: str, error: bool = False) -> None:
        self.toast_lbl.configure(text=message, text_color="#F87171" if error else "#34D399")
        if self._toast_after_id:
            self.root.after_cancel(self._toast_after_id)
        self._toast_after_id = self.root.after(4200, lambda: self.toast_lbl.configure(text=""))

    # ------------------------------------------------------------------
    # Animated Previews Loop
    # ------------------------------------------------------------------

    def _start_animation_loop(self) -> None:
        if self._is_closing:
            return
        self.anim_tick += 1
        self._update_hero_wait_frame()
        if self.current_tab == "showcase":
            self._update_showcase_animations()
        elif self._editor_focused and (self.anim_tick % 5 == 0):
            self._draw_playground()
        self.root.after(70, self._start_animation_loop)

    def _get_cached_cursor_photo(self, pack: OSPackSpec, role: str, size: int, frame_idx: int) -> ImageTk.PhotoImage:
        key = (pack.pack_id, role, size, frame_idx)
        cached = self._frame_photo_cache.get(key)
        if cached is not None:
            return cached
        img = render_preview_image(pack, role, size=size, frame_idx=frame_idx)
        photo = ImageTk.PhotoImage(img)
        self._frame_photo_cache[key] = photo
        return photo

    def _draw_hero_trio(self) -> None:
        pack = PACK_BY_ID[self.selected_pack_id]
        c = self.hero_preview_canvas
        c.delete("all")

        roles = [("Arrow", 0), ("Hand", 0), ("Wait", self.anim_tick % pack.wait_frames)]
        for i, (role, frame_idx) in enumerate(roles):
            x0 = i * 64 + 4
            bg = "#1D2432" if i % 2 == 0 else "#E2E8F0"
            c.create_rectangle(x0, 4, x0 + 56, 60, fill=bg, outline="#334155", width=1)
            ph = self._get_cached_cursor_photo(pack, role, size=44, frame_idx=frame_idx)
            c.create_image(x0 + 28, 32, image=ph, tags=(f"hero_{role}",))

    def _update_hero_wait_frame(self) -> None:
        pack = PACK_BY_ID[self.selected_pack_id]
        c = self.hero_preview_canvas
        items = c.find_withtag("hero_Wait")
        if not items:
            return
        ph = self._get_cached_cursor_photo(pack, "Wait", size=44, frame_idx=self.anim_tick % pack.wait_frames)
        c.itemconfigure(items[0], image=ph)

    # ------------------------------------------------------------------
    # Tab 1: Interactive Live OS Playground
    # ------------------------------------------------------------------

    def _draw_playground(self) -> None:
        c = self.playground_canvas
        w = max(720, c.winfo_width())
        h = max(420, c.winfo_height())
        c.delete("all")
        self._pg_zones.clear()

        pack = PACK_BY_ID[self.selected_pack_id]
        accent = pack.accent_color

        # Subtle OS-tinted grid backdrop
        c.create_rectangle(0, 0, w, h, fill="#0D1119", outline="")
        for gx in range(0, w, 32):
            c.create_line(gx, 0, gx, h, fill="#141B26")
        for gy in range(0, h, 32):
            c.create_line(0, gy, w, gy, fill="#141B26")

        # Clamp mock window inside canvas bounds
        wx1, wy1, wx2, wy2 = self._win_rect
        right_panel_w = 276
        win_w = max(380, min(w - right_panel_w - 36, wx2 - wx1))
        win_h = max(260, min(h - 36, wy2 - wy1))
        wx1 = max(18, min(w - win_w - right_panel_w - 18, wx1))
        wy1 = max(18, min(h - win_h - 18, wy1))
        wx2, wy2 = wx1 + win_w, wy1 + win_h
        self._win_rect = [wx1, wy1, wx2, wy2]

        # Right-side Desktop Sandbox Cards (Wait, AppStarting, Crosshair, NWPen)
        right_x1 = max(wx2 + 20, w - right_panel_w)
        right_x2 = w - 18
        card_w = right_x2 - right_x1

        # 1. Wait (Busy) Zone
        z1 = (right_x1, 18, right_x2, 102)
        c.create_rectangle(*z1, fill="#1A2230", outline=accent, width=2)
        c.create_text(right_x1 + card_w // 2, 44, text="Wait (.ani)", fill="#F8FAFC", font=("Segoe UI", 12, "bold"))
        c.create_text(right_x1 + card_w // 2, 72, text="حالت انتظار و اسپینر", fill="#94A3B8", font=("Segoe UI", 10), width=card_w - 18)
        self._pg_zones.append((z1, "Wait"))

        # 2. AppStarting Zone
        z2 = (right_x1, 114, right_x2, 198)
        c.create_rectangle(*z2, fill="#1A2230", outline="#38BDF8", width=1)
        c.create_text(right_x1 + card_w // 2, 140, text="AppStarting (.ani)", fill="#F8FAFC", font=("Segoe UI", 12, "bold"))
        c.create_text(right_x1 + card_w // 2, 168, text="اجرا در پس‌زمینه", fill="#94A3B8", font=("Segoe UI", 10), width=card_w - 18)
        self._pg_zones.append((z2, "AppStarting"))

        # 3. Crosshair Precision Pad
        z3 = (right_x1, 210, right_x2, 316)
        c.create_rectangle(*z3, fill="#121822", outline="#475569", width=1)
        cx_mid, cy_mid = (z3[0] + z3[2]) // 2, (z3[1] + z3[3]) // 2
        c.create_line(z3[0] + 12, cy_mid, z3[2] - 12, cy_mid, fill="#1E293B", dash=(3, 3))
        c.create_line(cx_mid, z3[1] + 12, cx_mid, z3[3] - 12, fill="#1E293B", dash=(3, 3))
        coord_txt = f"({self._crosshair_pos[0]}, {self._crosshair_pos[1]})" if self._crosshair_pos else "نشانگر دقیق"
        c.create_text(cx_mid, z3[1] + 22, text="Crosshair", fill="#E2E8F0", font=("Segoe UI", 11, "bold"))
        c.create_text(cx_mid, z3[3] - 20, text=coord_txt, fill="#38BDF8", font=("Consolas", 10))
        self._pg_zones.append((z3, "Crosshair"))

        # 4. NWPen Drawing Pad
        pad_y2 = max(340, h - 18)
        z4 = (right_x1, 328, right_x2, pad_y2)
        c.create_rectangle(*z4, fill="#141A24", outline="#475569", width=1)
        c.create_text(right_x1 + 14, 344, anchor="w", text="NWPen (بکشید)", fill="#CBD5E1", font=("Segoe UI", 10, "bold"))
        for stroke in self._pen_strokes:
            if len(stroke) >= 2:
                c.create_line(*[v for pt in stroke for v in pt], fill=accent, width=2, smooth=True)
        # Clear button inside Pen pad
        clr_rect = (right_x2 - 58, 333, right_x2 - 8, 355)
        c.create_rectangle(*clr_rect, fill="#263144", outline="#475569")
        c.create_text((clr_rect[0] + clr_rect[2]) // 2, 344, text="پاک", fill="#F1F5F9", font=("Segoe UI", 9, "bold"))
        self._pg_zones.append((z4, "NWPen"))
        self._pg_zones.append((clr_rect, "Hand"))

        # Mock OS Window (OS-styled frame!)
        is_retro_light = pack.pack_id in ("win95", "winxp", "macos_classic", "amiga_workbench")
        win_bg = "#E5E7EB" if is_retro_light else "#18202C"
        win_fg = "#111827" if is_retro_light else "#F1F5F9"
        win_sub = "#4B5563" if is_retro_light else "#94A3B8"
        title_bg = "#000080" if pack.pack_id == "win95" else (
            "#FFB703" if pack.pack_id == "haiku_os" else (
                "#2563EB" if pack.pack_id == "winxp" else "#212A3A"
            )
        )
        title_fg = "#111827" if pack.pack_id == "haiku_os" else "#FFFFFF"

        # Drop shadow under mock window
        c.create_rectangle(wx1 + 6, wy1 + 6, wx2 + 6, wy2 + 6, fill="#06090E", outline="")
        c.create_rectangle(wx1, wy1, wx2, wy2, fill=win_bg, outline=accent, width=2)

        # Titlebar (SizeAll drag zone!)
        tb_h = 36
        tb_rect = (wx1 + 6, wy1 + 6, wx2 - 6, wy1 + tb_h)
        c.create_rectangle(wx1 + 2, wy1 + 2, wx2 - 2, wy1 + tb_h, fill=title_bg, outline="")

        if pack.pack_id in ("macos_sequoia", "macos_classic", "ubuntu_yaru"):
            for i, dot_col in enumerate(("#FF5F56", "#FFBD2E", "#27C93F")):
                dx = wx1 + 18 + i * 18
                dy = wy1 + 18
                c.create_oval(dx - 5, dy - 5, dx + 5, dy + 5, fill=dot_col, outline="")
            c.create_text(wx1 + 74, wy1 + 19, anchor="w", text=f"{pack.name}  •  SizeAll", fill=title_fg, font=("Segoe UI", 11, "bold"))
        else:
            c.create_text(wx1 + 16, wy1 + 19, anchor="w", text=f"{pack.name}  •  SizeAll", fill=title_fg, font=("Segoe UI", 11, "bold"))

        # Mock Window Interior Controls
        in_x1, in_y1 = wx1 + 18, wy1 + tb_h + 14
        in_x2 = wx2 - 18

        # Column Header / UpArrow bar
        hdr_rect = (in_x1, in_y1, in_x2, in_y1 + 28)
        c.create_rectangle(*hdr_rect, fill="#CBD5E1" if is_retro_light else "#232D3E", outline="#64748B")
        c.create_text((in_x1 + in_x2) // 2, in_y1 + 14, text="UpArrow  •  انتخاب ردیف و ستون", fill=win_fg, font=("Segoe UI", 10, "bold"))

        # Text Editor Box (IBeam)
        ed_y1 = in_y1 + 38
        ed_y2 = ed_y1 + 68
        ed_rect = (in_x1, ed_y1, in_x2, ed_y2)
        ed_border = accent if self._editor_focused else "#64748B"
        c.create_rectangle(*ed_rect, fill="#FFFFFF" if is_retro_light else "#0F141D", outline=ed_border, width=2 if self._editor_focused else 1)
        c.create_text(in_x1 + 10, ed_y1 + 15, anchor="w", text="IBeam  •  ویرایشگر متن", fill=win_sub, font=("Segoe UI", 9, "bold"))
        caret = "|" if self._editor_focused and (self.anim_tick % 10 < 5) else ""
        c.create_text(in_x1 + 10, ed_y1 + 44, anchor="w", text=self._editor_text + caret, fill=win_fg, font=("Segoe UI", 11))

        # Action Buttons Row (Hand, Help, No)
        btn_y1 = ed_y2 + 16
        btn_y2 = btn_y1 + 40
        btn_w = max(90, (in_x2 - in_x1 - 24) // 3)

        b_hand = (in_x1, btn_y1, in_x1 + btn_w, btn_y2)
        c.create_rectangle(*b_hand, fill=accent, outline="")
        hand_fg = "#111827" if pack.pack_id == "haiku_os" else "#FFFFFF"
        c.create_text((b_hand[0] + b_hand[2]) // 2, (btn_y1 + btn_y2) // 2, text="Hand • لینک", fill=hand_fg, font=("Segoe UI", 10, "bold"))

        b_help = (in_x1 + btn_w + 12, btn_y1, in_x1 + btn_w * 2 + 12, btn_y2)
        c.create_rectangle(*b_help, fill="#0EA5E9", outline="")
        c.create_text((b_help[0] + b_help[2]) // 2, (btn_y1 + btn_y2) // 2, text="Help • راهنما", fill="#FFFFFF", font=("Segoe UI", 10, "bold"))

        b_no = (in_x1 + btn_w * 2 + 24, btn_y1, in_x2, btn_y2)
        c.create_rectangle(*b_no, fill="#475569", outline="#EF4444", width=1)
        c.create_text((b_no[0] + b_no[2]) // 2, (btn_y1 + btn_y2) // 2, text="No • غیرمجاز", fill="#FCA5A5", font=("Segoe UI", 10, "bold"))

        # Hint label at bottom of mock window (wrapped cleanly inside window width)
        c.create_text(
            (wx1 + wx2) // 2,
            wy2 - 26,
            text="لبه‌ها و گوشه‌های پنجره را برای تغییر اندازه بکشید",
            fill=win_sub,
            font=("Segoe UI", 10),
            width=win_w - 32,
            justify="center",
        )

        # Register mock window internal hover zones (higher priority added later)
        self._pg_zones.append(((wx1, wy1, wx2, wy2), "Arrow"))
        self._pg_zones.append((tb_rect, "SizeAll"))
        self._pg_zones.append((hdr_rect, "UpArrow"))
        self._pg_zones.append((ed_rect, "IBeam"))
        self._pg_zones.append((b_hand, "Hand"))
        self._pg_zones.append((b_help, "Help"))
        self._pg_zones.append((b_no, "No"))

        # Resize edges & corners (highest priority!)
        pad = 9
        self._pg_zones.append(((wx1, wy1 + pad, wx1 + pad, wy2 - pad), "SizeWE"))
        self._pg_zones.append(((wx2 - pad, wy1 + pad, wx2, wy2 - pad), "SizeWE"))
        self._pg_zones.append(((wx1 + pad, wy1, wx2 - pad, wy1 + pad), "SizeNS"))
        self._pg_zones.append(((wx1 + pad, wy2 - pad, wx2 - pad, wy2), "SizeNS"))
        self._pg_zones.append(((wx1 - 2, wy1 - 2, wx1 + pad + 2, wy1 + pad + 2), "SizeNWSE"))
        self._pg_zones.append(((wx2 - pad - 2, wy2 - pad - 2, wx2 + 2, wy2 + 2), "SizeNWSE"))
        self._pg_zones.append(((wx2 - pad - 2, wy1 - 2, wx2 + 2, wy1 + pad + 2), "SizeNESW"))
        self._pg_zones.append(((wx1 - 2, wy2 - pad - 2, wx1 + pad + 2, wy2 + 2), "SizeNESW"))

        # Store special interactive rects for clicks
        self._pg_btn_rects = {
            "editor": ed_rect,
            "hand": b_hand,
            "help": b_help,
            "no": b_no,
            "clear_pen": clr_rect,
            "pen_pad": z4,
            "titlebar": tb_rect,
            "crosshair": z3,
        }

    def _hit_test_playground(self, x: int, y: int) -> str:
        role = "Arrow"
        for (x1, y1, x2, y2), zone_role in self._pg_zones:
            if x1 <= x <= x2 and y1 <= y <= y2:
                role = zone_role
        return role

    def _on_pg_motion(self, event: tk.Event) -> None:
        role = self._hit_test_playground(event.x, event.y)
        self._pg_hover_role = role

        # Update crosshair readout dynamically
        ch_rect = getattr(self, "_pg_btn_rects", {}).get("crosshair")
        if ch_rect and ch_rect[0] <= event.x <= ch_rect[2] and ch_rect[1] <= event.y <= ch_rect[3]:
            self._crosshair_pos = (event.x - ch_rect[0], event.y - ch_rect[1])
            self._draw_playground()
        elif self._crosshair_pos is not None:
            self._crosshair_pos = None
            self._draw_playground()

        if self._pg_hwnd:
            self.live_mgr.set_hwnd_role(self._pg_hwnd, role, apply_now=True)

        spec = ROLE_BY_NAME.get(role)
        if spec:
            kind = "متحرک" if spec.animated else "ثابت"
            self.pg_role_lbl.configure(text=f"نقش فعال  •  {spec.role} ({kind})  •  {spec.title_fa}")

    def _on_pg_press(self, event: tk.Event) -> None:
        rects = getattr(self, "_pg_btn_rects", {})
        x, y = event.x, event.y

        def _in(r) -> bool:
            return bool(r and r[0] <= x <= r[2] and r[1] <= y <= r[3])

        self._editor_focused = _in(rects.get("editor"))
        if self._editor_focused:
            self.playground_canvas.focus_set()
            self.pg_hint_lbl.configure(text="کادر متن فعال شد — با کیبورد تایپ کنید!")
            self._draw_playground()
            return

        if _in(rects.get("clear_pen")):
            self._pen_strokes.clear()
            self.pg_hint_lbl.configure(text="صفحه ترسیم قلم پاک شد")
            self._draw_playground()
            return

        if _in(rects.get("hand")):
            self.pg_hint_lbl.configure(text="کلیک لینک (Hand) با موفقیت ثبت شد!")
            return

        if _in(rects.get("help")):
            self.pg_hint_lbl.configure(text="راهنما (Help): برای اعمال روی سیستم، دکمه آبی بالا را بزنید")
            return

        if _in(rects.get("no")):
            self.pg_hint_lbl.configure(text="این دکمه قفل است (وضعیت Unavailable / No)")
            return

        if _in(rects.get("pen_pad")):
            self._current_stroke = [(x, y)]
            self._pen_strokes.append(self._current_stroke)
            self._drag_mode = "draw"
            return

        role = self._hit_test_playground(x, y)
        if role in ("SizeAll", "SizeNS", "SizeWE", "SizeNWSE", "SizeNESW"):
            self._drag_mode = role
            self._drag_start = (x, y)
            self._drag_orig_rect = list(self._win_rect)
            return

        self._draw_playground()

    def _on_pg_drag(self, event: tk.Event) -> None:
        if self._drag_mode == "draw" and self._current_stroke is not None:
            rects = getattr(self, "_pg_btn_rects", {})
            pad = rects.get("pen_pad")
            if pad and pad[0] <= event.x <= pad[2] and pad[1] <= event.y <= pad[3]:
                self._current_stroke.append((event.x, event.y))
                self._draw_playground()
            return

        if self._drag_mode in ("SizeAll", "SizeNS", "SizeWE", "SizeNWSE", "SizeNESW"):
            dx = event.x - self._drag_start[0]
            dy = event.y - self._drag_start[1]
            ox1, oy1, ox2, oy2 = self._drag_orig_rect
            if self._drag_mode == "SizeAll":
                self._win_rect = [ox1 + dx, oy1 + dy, ox2 + dx, oy2 + dy]
            else:
                nx1, ny1, nx2, ny2 = ox1, oy1, ox2, oy2
                cx, cy = self._drag_start
                if abs(cx - ox1) < 16:
                    nx1 = min(ox2 - 340, ox1 + dx)
                elif abs(cx - ox2) < 16:
                    nx2 = max(ox1 + 340, ox2 + dx)
                if abs(cy - oy1) < 16:
                    ny1 = min(oy2 - 240, oy1 + dy)
                elif abs(cy - oy2) < 16:
                    ny2 = max(oy1 + 240, oy2 + dy)
                self._win_rect = [nx1, ny1, nx2, ny2]
            self._draw_playground()

    def _on_pg_release(self, _event: tk.Event) -> None:
        self._drag_mode = None
        self._current_stroke = None

    def _on_pg_key(self, event: tk.Event) -> None:
        if not self._editor_focused:
            return
        if event.keysym == "BackSpace":
            self._editor_text = self._editor_text[:-1]
        elif event.char and event.char.isprintable():
            if len(self._editor_text) < 42:
                self._editor_text += event.char
        self._draw_playground()

    # ------------------------------------------------------------------
    # Tab 2: All 15 Cursors Grid Showcase
    # ------------------------------------------------------------------

    def _draw_showcase(self) -> None:
        c = self.showcase_canvas
        w = max(720, c.winfo_width())
        h = max(420, c.winfo_height())
        c.delete("all")
        self._showcase_cards.clear()

        pack = PACK_BY_ID[self.selected_pack_id]
        cols, rows = 5, 3
        pad_x, pad_y = 12, 12
        card_w = (w - pad_x * (cols + 1)) // cols
        card_h = (h - pad_y * (rows + 1)) // rows

        for idx, role_spec in enumerate(CURSOR_ROLES):
            r = idx // cols
            col = idx % cols
            x1 = pad_x + col * (card_w + pad_x)
            y1 = pad_y + r * (card_h + pad_y)
            x2, y2 = x1 + card_w, y1 + card_h

            is_hover = (self._showcase_hover_role == role_spec.role)
            border = pack.accent_color if is_hover else self.BORDER_COL
            c.create_rectangle(x1, y1, x2, y2, fill="#19212E", outline=border, width=2 if is_hover else 1)

            # Split Dark / Light checkerboard inside card so white & dark cursors pop equally
            pv_size = min(card_w - 28, card_h - 54, 84)
            px1 = x1 + (card_w - pv_size) // 2
            py1 = y1 + 10
            mid_x = px1 + pv_size // 2
            c.create_rectangle(px1, py1, mid_x, py1 + pv_size, fill="#222938", outline="")
            c.create_rectangle(mid_x, py1, px1 + pv_size, py1 + pv_size, fill="#E2E8F0", outline="")
            c.create_rectangle(px1, py1, px1 + pv_size, py1 + pv_size, outline="#334155")

            frame_idx = (self.anim_tick % pack.wait_frames) if role_spec.animated else 0
            cur_sz = max(36, min(56, pv_size - 12))
            self._sc_cur_sz = cur_sz
            ph = self._get_cached_cursor_photo(pack, role_spec.role, size=cur_sz, frame_idx=frame_idx)
            img_tag = f"sc_img_{role_spec.role}"
            c.create_image(px1 + pv_size // 2, py1 + pv_size // 2, image=ph, tags=(img_tag,))

            c.create_text(
                x1 + card_w // 2,
                y2 - 28,
                text=role_spec.role + (" • .ani" if role_spec.animated else ""),
                fill="#F8FAFC",
                font=("Segoe UI", 11, "bold"),
            )
            c.create_text(
                x1 + card_w // 2,
                y2 - 12,
                text=role_spec.title_fa,
                fill="#94A3B8",
                font=("Segoe UI", 9),
            )
            self._showcase_cards.append(((x1, y1, x2, y2), role_spec.role))

    def _update_showcase_animations(self) -> None:
        pack = PACK_BY_ID[self.selected_pack_id]
        c = self.showcase_canvas
        frame_idx = self.anim_tick % pack.wait_frames
        for role in ("Wait", "AppStarting"):
            items = c.find_withtag(f"sc_img_{role}")
            if not items:
                continue
            ph = self._get_cached_cursor_photo(pack, role, size=self._sc_cur_sz, frame_idx=frame_idx)
            c.itemconfigure(items[0], image=ph)

    def _on_sc_motion(self, event: tk.Event) -> None:
        found: Optional[str] = None
        for (x1, y1, x2, y2), role in self._showcase_cards:
            if x1 <= event.x <= x2 and y1 <= event.y <= y2:
                found = role
                break

        if found != self._showcase_hover_role:
            self._showcase_hover_role = found
            self._draw_showcase()

        target_role = found or "Arrow"
        if self._sc_hwnd:
            self.live_mgr.set_hwnd_role(self._sc_hwnd, target_role, apply_now=True)

        if found and found in ROLE_BY_NAME:
            spec = ROLE_BY_NAME[found]
            self.sc_info_lbl.configure(
                text=f"تست زنده روی ماوس: {spec.role} ({spec.title_en}) — {spec.title_fa}"
            )

    # ------------------------------------------------------------------
    # Windows System Tray Support (pystray)
    # ------------------------------------------------------------------

    def _build_tray_menu(self):
        if not HAS_PYSTRAY:
            return None
        sys_status = get_active_system_status()
        active_id = sys_status.get("active_pack_id")

        def _make_apply_cb(pid: str):
            return lambda _icon, _item: self._ui_queue.put(lambda p=pid: self._apply_from_tray(p))

        pack_items = [
            pystray.MenuItem(
                pack.name,
                _make_apply_cb(pack.pack_id),
                checked=lambda _item, pid=pack.pack_id: get_active_system_status().get("active_pack_id") == pid,
                radio=True,
            )
            for pack in OS_PACKS
        ]

        return pystray.Menu(
            pystray.MenuItem("باز کردن OS Cursor Studio", lambda _i, _it: self._ui_queue.put(self._restore_from_tray), default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("انتخاب سریع سیستم‌عامل", pystray.Menu(*pack_items)),
            pystray.MenuItem("بازگردانی کرسر اصلی ویندوز", lambda _i, _it: self._ui_queue.put(self._on_restore_windows)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("خروج کامل", lambda _i, _it: self._ui_queue.put(self._on_close)),
        )

    def _apply_from_tray(self, pack_id: str) -> None:
        self._select_pack(pack_id)
        self._on_apply_windows()

    def _refresh_tray_menu(self) -> None:
        if self._tray_icon is not None:
            try:
                self._tray_icon.menu = self._build_tray_menu()
                self._tray_icon.update_menu()
            except Exception:
                pass

    def _minimize_to_tray(self) -> None:
        if not HAS_PYSTRAY:
            return
        self.root.withdraw()
        if self._tray_icon is None:
            icon_img = render_preview_image(PACK_BY_ID[self.selected_pack_id], "Arrow", size=64)
            self._tray_icon = pystray.Icon(
                "os_cursor_studio",
                icon_img,
                "OS Cursor Studio",
                menu=self._build_tray_menu(),
            )
            threading.Thread(target=self._tray_icon.run, daemon=True).start()

    def _restore_from_tray(self) -> None:
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def _on_close(self) -> None:
        self._is_closing = True
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None
        self.live_mgr.cleanup()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()
