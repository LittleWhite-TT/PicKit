"""The PicKit main window."""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from . import selection, theme, winapi
from .settings import APP_TITLE, Settings, app_root

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD

    DND_AVAILABLE = True
except Exception:  # pragma: no cover - optional dependency
    DND_AVAILABLE = False

FORMAT_LABELS = [
    ("保持原格式", "keep"),
    ("JPG", "jpg"),
    ("PNG", "png"),
    ("WebP", "webp"),
    ("AVIF", "avif"),
    ("BMP", "bmp"),
    ("TIFF", "tiff"),
]
SIZE_MODE_LABELS = [("保持比例", "keep"), ("拉伸到指定尺寸", "stretch"), ("填充裁剪", "fill")]
CASE_LABELS = [("保持原样", "none"), ("全部小写", "lower"), ("全部大写", "upper")]

IMAGE_FILETYPES = [
    ("图片文件", "*.jpg *.jpeg *.jpe *.jfif *.png *.webp *.bmp *.gif *.tif *.tiff "
                "*.avif *.heic *.heif *.ico *.jp2 *.ppm *.tga *.psd"),
    ("所有文件", "*.*"),
]


class PicKitApp:
    def __init__(self, settings: Settings, start_minimized: bool = False):
        self.settings = settings
        self.items: list = []
        self.rows: dict[str, object] = {}
        self.events: "queue.Queue[dict]" = queue.Queue()
        self.cancel = threading.Event()
        self.running = False
        self.probe_busy = False
        self.probe_pending: list = []
        self.failures: list[tuple[str, str]] = []
        self.started_at = 0.0
        self._preview_job = None
        self._quality_value = settings.quality
        self.tray = None
        self.hotkey = None
        self.single_instance = None
        self._closing = False

        self.root = None
        if DND_AVAILABLE:
            try:
                self.root = TkinterDnD.Tk()
            except Exception:
                self.root = None
        if self.root is None:
            self.root = tk.Tk()
        self.root.title(APP_TITLE)
        self.root.configure(bg=theme.BG)
        self.root.minsize(1200, 680)
        if settings.geometry:
            try:
                self.root.geometry(settings.geometry)
            except tk.TclError:
                self.root.geometry("1120x760")
        else:
            screen_w = self.root.winfo_screenwidth()
            screen_h = self.root.winfo_screenheight()
            width, height = min(1360, screen_w - 80), min(880, screen_h - 80)
            x = max(0, (screen_w - width) // 2)
            y = max(0, (screen_h - height) // 2 - 30)
            self.root.geometry(f"{width}x{height}+{x}+{y}")
        theme.apply(self.root)
        self._set_window_icon()

        self._build_variables()
        self._build_layout()
        self._bind_shortcuts()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        try:
            self._hwnd = int(self.root.wm_frame(), 0)
        except (ValueError, tk.TclError):
            self._hwnd = 0
        self._install_hotkey()
        self.root.after(60, self._pump)
        self.root.after(150, self._refresh_preview)

        if start_minimized:
            self.root.after(80, self._start_hidden)

    # ------------------------------------------------------------- window setup
    def _set_window_icon(self) -> None:
        try:
            from .settings import resource_path

            icon = resource_path("assets", "app.ico")
            if icon.exists():
                self.root.iconbitmap(default=str(icon))
        except Exception:
            pass

    def _build_variables(self) -> None:
        s = self.settings
        self._fmt_by_label = dict(FORMAT_LABELS)
        self._fmt_label = {key: label for label, key in FORMAT_LABELS}
        self._mode_by_label = dict(SIZE_MODE_LABELS)
        self._mode_label = {key: label for label, key in SIZE_MODE_LABELS}
        self._case_by_label = dict(CASE_LABELS)
        self._case_label = {key: label for label, key in CASE_LABELS}

        self.var_format = tk.StringVar(value=self._fmt_label.get(s.out_format, "保持原格式"))
        self.var_target = tk.StringVar(value=str(s.target_kb) if s.target_kb else "")
        self.var_png_quant = tk.BooleanVar(value=s.png_quantize)
        self.var_width = tk.StringVar(value=s.width)
        self.var_height = tk.StringVar(value=s.height)
        self.var_size_mode = tk.StringVar(value=self._mode_label.get(s.size_mode, "保持比例"))
        self.var_no_upscale = tk.BooleanVar(value=s.no_upscale)
        self.var_rename = tk.BooleanVar(value=s.rename_enabled)
        self.var_template = tk.StringVar(value=s.rename_template)
        self.var_start = tk.StringVar(value=str(s.rename_start))
        self.var_padding = tk.StringVar(value=str(s.rename_padding))
        self.var_case = tk.StringVar(value=self._case_label.get(s.rename_case, "保持原样"))
        self.var_find = tk.StringVar(value=s.find_text)
        self.var_replace = tk.StringVar(value=s.replace_text)
        self.var_output_mode = tk.StringVar(value=s.output_mode)
        self.var_outdir = tk.StringVar(value=s.output_dir)
        self.var_tree = tk.BooleanVar(value=s.preserve_tree)
        self.var_exif = tk.BooleanVar(value=s.keep_exif)
        self.var_count = tk.StringVar(value="0 张图片")

        for var in (self.var_format, self.var_width, self.var_height, self.var_size_mode,
                    self.var_rename, self.var_template, self.var_start, self.var_padding,
                    self.var_case, self.var_find, self.var_replace, self.var_output_mode,
                    self.var_outdir, self.var_tree):
            var.trace_add("write", lambda *_: self._schedule_preview())
        self.var_format.trace_add("write", lambda *_: self._sync_state())
        self.var_output_mode.trace_add("write", lambda *_: self._sync_state())
        self.var_rename.trace_add("write", lambda *_: self._sync_state())

    def _build_layout(self) -> None:
        root = self.root
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        self._build_header()
        tk.Frame(root, bg=theme.BORDER, height=1).grid(row=1, column=0, sticky="ew")
        self._build_body()
        tk.Frame(root, bg=theme.BORDER, height=1).grid(row=3, column=0, sticky="ew")
        self._build_footer()
        root.bind_all("<MouseWheel>", self._on_mousewheel)

    def _build_header(self) -> None:
        header = ttk.Frame(self.root, style="Card.TFrame", padding=(18, 12))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(1, weight=1)
        left = ttk.Frame(header, style="Card.TFrame")
        left.grid(row=0, column=0, sticky="w")
        ttk.Label(left, text="PicKit", style="Title.TLabel").pack(anchor="w")
        ttk.Label(left, text="批量转格式 · 改尺寸 · 重命名 · 压缩",
                  style="Subtitle.TLabel").pack(anchor="w")

        right = ttk.Frame(header, style="Card.TFrame")
        right.grid(row=0, column=1, sticky="e")
        self.hotkey_chip = ttk.Label(
            right,
            text=f"{winapi.format_hotkey(self.settings.hotkey)}  抓取选中",
            style="Chip.TLabel",
            cursor="hand2",
        )
        self.hotkey_chip.pack(side="left", padx=(0, 10))
        self.hotkey_chip.bind("<Button-1>", lambda _e: self._show_hotkey_help())
        ttk.Button(right, text="设置", style="Secondary.TButton",
                   command=self.open_settings).pack(side="left")

    def _build_body(self) -> None:
        body = ttk.Frame(self.root, padding=(14, 12, 14, 0))
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, minsize=376)
        body.rowconfigure(0, weight=1)
        self._build_list(body)
        self._build_panel(body)

    def _build_list(self, parent: ttk.Frame) -> None:
        border = tk.Frame(parent, bg=theme.BORDER)
        border.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        border.rowconfigure(0, weight=1)
        border.columnconfigure(0, weight=1)
        card = ttk.Frame(border, style="Card.TFrame", padding=(12, 10))
        card.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        card.rowconfigure(1, weight=1)
        card.columnconfigure(0, weight=1)

        toolbar = ttk.Frame(card, style="Card.TFrame")
        toolbar.grid(row=0, column=0, sticky="ew")
        ttk.Button(toolbar, text="添加图片", style="Secondary.TButton",
                   command=self.add_files).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="添加文件夹", style="Secondary.TButton",
                   command=self.add_folder).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="粘贴", style="Secondary.TButton",
                   command=self.paste_files).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="清空", style="Secondary.TButton",
                   command=self.clear_items).pack(side="left")
        ttk.Label(toolbar, textvariable=self.var_count, style="Count.TLabel").pack(side="right")

        holder = tk.Frame(card, bg=theme.BORDER)
        holder.grid(row=1, column=0, sticky="nsew", pady=(10, 6))
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        inner = tk.Frame(holder, bg=theme.CARD)
        inner.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        inner.rowconfigure(0, weight=1)
        inner.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            inner,
            columns=("dim", "size", "out", "status", "op"),
            show="tree headings",
            selectmode="extended",
        )
        self.tree.heading("#0", text="文件名", anchor="w")
        self.tree.column("#0", width=190, minwidth=130, stretch=True)
        self.tree.heading("dim", text="尺寸")
        self.tree.column("dim", width=150, minwidth=115, anchor="center", stretch=False)
        self.tree.heading("size", text="大小")
        self.tree.column("size", width=160, minwidth=125, anchor="e", stretch=False)
        self.tree.heading("out", text="输出名")
        self.tree.column("out", width=175, minwidth=110, stretch=False)
        self.tree.heading("status", text="状态")
        self.tree.column("status", width=138, minwidth=105, anchor="w", stretch=False)
        self.tree.heading("op", text="")
        self.tree.column("op", width=34, minwidth=30, anchor="center", stretch=False)
        self.tree.bind("<Configure>", self._sync_columns)
        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<Motion>", self._on_tree_motion)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(inner, orient="vertical", command=self.tree.yview,
                               style="Vertical.TScrollbar")
        scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.tag_configure("ok", foreground=theme.SUCCESS)
        self.tree.tag_configure("fail", foreground=theme.DANGER)
        self.tree.tag_configure("muted", foreground=theme.MUTED)

        self.empty = tk.Frame(inner, bg=theme.CARD)
        tk.Label(self.empty, text="把图片拖到这里", bg=theme.CARD, fg=theme.TEXT,
                 font=(theme.FONT, 13)).pack()
        tk.Label(self.empty,
                 text=f"或在资源管理器选中图片后按 {winapi.format_hotkey(self.settings.hotkey)}",
                 bg=theme.CARD, fg=theme.MUTED, font=(theme.FONT, 9)).pack(pady=(8, 0))
        self.empty.place(relx=0.5, rely=0.46, anchor="center")

        self.tree.bind("<Delete>", lambda _e: self.remove_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._sync_remove_button())
        self.tree.bind("<Double-1>", self._open_selected)
        self.tree.bind("<Button-3>", self._show_context_menu)
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label="打开图片", command=lambda: self._open_selected(None))
        self.menu.add_command(label="打开所在文件夹", command=self._open_selected_folder)
        self.menu.add_separator()
        self.menu.add_command(label="从列表移除", command=self.remove_selected)

        ttk.Label(card, text="支持 JPG / PNG / WebP / BMP / TIFF / GIF / AVIF / ICO 等输入",
                  style="Muted.TLabel").grid(row=2, column=0, sticky="w")

        if DND_AVAILABLE:
            for widget in (holder, inner, self.tree, self.empty):
                try:
                    widget.drop_target_register(DND_FILES)
                    widget.dnd_bind("<<Drop>>", self._on_drop)
                except Exception:
                    pass

    def _build_panel(self, parent: ttk.Frame) -> None:
        border = tk.Frame(parent, bg=theme.BORDER)
        border.grid(row=0, column=1, sticky="nsew")
        border.rowconfigure(0, weight=1)
        border.columnconfigure(0, weight=1)
        shell = ttk.Frame(border, style="Card.TFrame")
        shell.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        shell.rowconfigure(0, weight=1)
        shell.columnconfigure(0, weight=1)

        self.panel_canvas = tk.Canvas(shell, bg=theme.CARD, highlightthickness=0, bd=0)
        self.panel_canvas.grid(row=0, column=0, sticky="nsew")
        self.panel_scroll = ttk.Scrollbar(shell, orient="vertical",
                                          command=self.panel_canvas.yview,
                                          style="Vertical.TScrollbar")
        self.panel_scroll.grid(row=0, column=1, sticky="ns")
        self.panel_scroll.grid_remove()
        self.panel_canvas.configure(yscrollcommand=self.panel_scroll.set)

        panel = ttk.Frame(self.panel_canvas, style="Card.TFrame", padding=(16, 14))
        self.panel_inner = panel
        self._panel_window = self.panel_canvas.create_window((0, 0), window=panel,
                                                             anchor="nw")

        def refresh(_event=None) -> None:
            self.panel_canvas.configure(scrollregion=self.panel_canvas.bbox("all"))
            needed = panel.winfo_reqheight()
            if needed > self.panel_canvas.winfo_height() + 2:
                self.panel_scroll.grid()
            else:
                self.panel_scroll.grid_remove()
                self.panel_canvas.yview_moveto(0)

        panel.bind("<Configure>", refresh)
        self.panel_canvas.bind(
            "<Configure>",
            lambda event: (self.panel_canvas.itemconfigure(self._panel_window, width=event.width),
                           refresh()),
        )

        self._build_format_section(panel)
        self._build_size_section(panel)
        self._build_rename_section(panel)
        self._build_output_section(panel)
        self._sync_state()

    def _on_mousewheel(self, event) -> None:
        if not self.panel_scroll.winfo_ismapped():
            return
        widget = self.root.winfo_containing(event.x_root, event.y_root)
        while widget is not None:
            if widget is self.panel_canvas or widget is self.panel_inner:
                break
            widget = getattr(widget, "master", None)
        else:
            return
        self.panel_canvas.yview_scroll(int(-event.delta / 120) or -1, "units")

    def _section(self, parent: ttk.Frame, title: str) -> ttk.Frame:
        box = ttk.Frame(parent, style="Card.TFrame")
        box.pack(fill="x", pady=(0, 11))
        ttk.Label(box, text=title, style="Section.TLabel").pack(anchor="w")
        body = ttk.Frame(box, style="Card.TFrame")
        body.pack(fill="x", pady=(7, 0))
        body.columnconfigure(1, weight=1)
        return body

    def _build_format_section(self, parent: ttk.Frame) -> None:
        body = self._section(parent, "格式与压缩")
        ttk.Label(body, text="输出格式", style="Card.TLabel").grid(row=0, column=0, sticky="w",
                                                                 pady=(0, 6))
        self.cmb_format = ttk.Combobox(
            body, textvariable=self.var_format, state="readonly",
            values=[label for label, _key in FORMAT_LABELS], width=14,
        )
        self.cmb_format.grid(row=0, column=1, columnspan=2, sticky="ew", pady=(0, 6))

        ttk.Label(body, text="质量", style="Card.TLabel").grid(row=1, column=0, sticky="w")
        self.scale_quality = ttk.Scale(body, from_=10, to=100, orient="horizontal",
                                       command=self._on_quality)
        self.lbl_quality = ttk.Label(body, text=str(self._quality_value), width=3,
                                     style="Muted.TLabel")
        self.lbl_quality.grid(row=1, column=2, sticky="e")
        self.scale_quality.set(self._quality_value)
        self.scale_quality.grid(row=1, column=1, sticky="ew", padx=(0, 8))

        ttk.Label(body, text="目标体积", style="Card.TLabel").grid(row=2, column=0, sticky="w",
                                                                 pady=(6, 0))
        self.ent_target = ttk.Entry(body, textvariable=self.var_target, width=8)
        self.ent_target.grid(row=2, column=1, sticky="w", pady=(6, 0))
        ttk.Label(body, text="KB（0=不限）", style="Muted.TLabel").grid(
            row=2, column=2, sticky="e", pady=(6, 0))

        self.chk_png = self._check(body, "PNG 减色压缩（体积更小，允许轻微色损）",
                                   self.var_png_quant)
        self.chk_png.grid(row=3, column=0, columnspan=3, sticky="w", pady=(8, 0))

        ttk.Label(body, text="透明区域填充", style="Card.TLabel").grid(row=4, column=0,
                                                                  sticky="w", pady=(6, 0))
        self.btn_bg = tk.Label(body, text="   ", bg=self.settings.bg_color, relief="solid",
                               bd=1, width=3, cursor="hand2")
        self.btn_bg.grid(row=4, column=1, sticky="w", pady=(6, 0))
        self.btn_bg.bind("<Button-1>", lambda _e: self._pick_bg())
        self.lbl_bg = ttk.Label(body, text=self.settings.bg_color, style="Muted.TLabel")
        self.lbl_bg.grid(row=4, column=2, sticky="e", pady=(6, 0))

    def _build_size_section(self, parent: ttk.Frame) -> None:
        body = self._section(parent, "尺寸")
        ttk.Label(body, text="宽 × 高", style="Card.TLabel").grid(row=0, column=0, sticky="w")
        row = ttk.Frame(body, style="Card.TFrame")
        row.grid(row=0, column=1, columnspan=2, sticky="w")
        self.ent_width = ttk.Entry(row, textvariable=self.var_width, width=7)
        self.ent_width.pack(side="left")
        ttk.Label(row, text=" × ", style="Card.TLabel").pack(side="left")
        self.ent_height = ttk.Entry(row, textvariable=self.var_height, width=7)
        self.ent_height.pack(side="left")
        ttk.Label(row, text=" px", style="Muted.TLabel").pack(side="left")

        ttk.Label(body, text="缩放方式", style="Card.TLabel").grid(row=1, column=0, sticky="w",
                                                                pady=(6, 0))
        self.cmb_mode = ttk.Combobox(
            body, textvariable=self.var_size_mode, state="readonly",
            values=[label for label, _key in SIZE_MODE_LABELS], width=14,
        )
        self.cmb_mode.grid(row=1, column=1, columnspan=2, sticky="ew", pady=(6, 0))
        self.chk_upscale = self._check(body, "不放大（只缩小）", self.var_no_upscale)
        self.chk_upscale.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
        ttk.Label(body, text="宽度或高度留空时，按原图比例自动计算", style="Muted.TLabel").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _build_rename_section(self, parent: ttk.Frame) -> None:
        body = self._section(parent, "重命名")
        self.chk_rename = self._check(body, "启用批量重命名", self.var_rename)
        self.chk_rename.grid(row=0, column=0, columnspan=3, sticky="w")

        ttk.Label(body, text="模板", style="Card.TLabel").grid(row=1, column=0, sticky="w",
                                                              pady=(6, 0))
        self.ent_template = ttk.Entry(body, textvariable=self.var_template)
        self.ent_template.grid(row=1, column=1, columnspan=2, sticky="ew", pady=(6, 0))

        row = ttk.Frame(body, style="Card.TFrame")
        row.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Label(row, text="起始", style="Card.TLabel").pack(side="left")
        self.ent_start = ttk.Entry(row, textvariable=self.var_start, width=5)
        self.ent_start.pack(side="left", padx=(4, 10))
        ttk.Label(row, text="位数", style="Card.TLabel").pack(side="left")
        self.ent_padding = ttk.Entry(row, textvariable=self.var_padding, width=4)
        self.ent_padding.pack(side="left", padx=(4, 10))
        self.cmb_case = ttk.Combobox(row, textvariable=self.var_case, state="readonly", width=9,
                                     values=[label for label, _key in CASE_LABELS])
        self.cmb_case.pack(side="left")

        row2 = ttk.Frame(body, style="Card.TFrame")
        row2.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(6, 0))
        ttk.Label(row2, text="查找", style="Card.TLabel").pack(side="left")
        self.ent_find = ttk.Entry(row2, textvariable=self.var_find, width=9)
        self.ent_find.pack(side="left", padx=(4, 6))
        ttk.Label(row2, text="→", style="Muted.TLabel").pack(side="left")
        self.ent_replace = ttk.Entry(row2, textvariable=self.var_replace, width=9)
        self.ent_replace.pack(side="left", padx=(6, 0))

        ttk.Label(body, text="{name} 原名 · {index} 序号 · {date} 日期 · {format} 格式",
                  style="Muted.TLabel").grid(row=4, column=0, columnspan=3, sticky="w",
                                             pady=(4, 0))

    def _build_output_section(self, parent: ttk.Frame) -> None:
        body = self._section(parent, "输出")
        row = ttk.Frame(body, style="Card.TFrame")
        row.grid(row=0, column=0, columnspan=3, sticky="w")
        self._radio(row, "覆盖原图", "overwrite", self.var_output_mode).pack(
            side="left", padx=(0, 14))
        self._radio(row, "保存到新文件夹", "folder", self.var_output_mode).pack(side="left")

        self.ent_outdir = ttk.Entry(body, textvariable=self.var_outdir)
        self.ent_outdir.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.btn_browse = ttk.Button(body, text="浏览", style="Secondary.TButton",
                                     command=self._pick_outdir)
        self.btn_browse.grid(row=1, column=2, sticky="e", padx=(6, 0), pady=(6, 0))

        row3 = ttk.Frame(body, style="Card.TFrame")
        row3.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.chk_tree = self._check(row3, "保留子文件夹", self.var_tree)
        self.chk_tree.pack(side="left", padx=(0, 14))
        self.chk_exif = self._check(row3, "保留 EXIF", self.var_exif)
        self.chk_exif.pack(side="left")

        self.lbl_warn = ttk.Label(body, text="格式改变时原文件会移到回收站", style="Muted.TLabel")
        self.lbl_warn.grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def _build_footer(self) -> None:
        footer = ttk.Frame(self.root, style="Card.TFrame", padding=(18, 12))
        footer.grid(row=4, column=0, sticky="ew")
        footer.columnconfigure(1, weight=1)
        self.progress = ttk.Progressbar(footer, style="Accent.Horizontal.TProgressbar",
                                        mode="determinate", length=180)
        self.progress.grid(row=0, column=0, sticky="w")
        self.lbl_status = ttk.Label(footer, text="就绪", style="Subtitle.TLabel")
        self.lbl_status.grid(row=0, column=1, sticky="w", padx=(14, 10))
        self.btn_cancel = ttk.Button(footer, text="取消", style="Secondary.TButton",
                                     command=self.cancel_processing)
        self.btn_start = ttk.Button(footer, text="开始处理", style="Primary.TButton",
                                    command=self.start_processing)
        self.btn_start.grid(row=0, column=2, sticky="e")
        self.btn_cancel.grid(row=0, column=3, sticky="e", padx=(8, 0))
        self.btn_cancel.grid_remove()

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-o>", lambda _e: self.add_files())
        self.root.bind("<Control-O>", lambda _e: self.add_folder())
        self.root.bind("<Control-v>", lambda _e: self.paste_files())
        self.root.bind("<Control-V>", lambda _e: self.paste_files())
        self.root.bind("<F5>", lambda _e: self.start_processing())
        self.root.bind("<Control-Return>", lambda _e: self.start_processing())

    # ------------------------------------------------------------------ helpers
    def post(self, kind: str) -> None:
        self.events.put({"type": kind})

    def _set_status(self, text: str) -> None:
        self.lbl_status.configure(text=text)

    def _on_quality(self, value) -> None:
        if not hasattr(self, "lbl_quality"):
            return
        try:
            self._quality_value = int(round(float(value)))
        except (TypeError, ValueError):
            self._quality_value = 82
        self.lbl_quality.configure(text=str(self._quality_value))
        self._schedule_preview()

    def _pick_bg(self) -> None:
        _rgb, color = colorchooser.askcolor(color=self.settings.bg_color, parent=self.root,
                                            title="选择透明区域填充色")
        if color:
            self.settings.bg_color = color
            self.btn_bg.configure(bg=color)
            self.lbl_bg.configure(text=color)

    def _pick_outdir(self) -> None:
        initial = self.var_outdir.get().strip() or self.settings.last_input_dir
        folder = filedialog.askdirectory(title="选择输出文件夹", initialdir=initial or None,
                                         parent=self.root)
        if folder:
            self.var_outdir.set(folder)

    def _on_drop(self, event) -> None:
        try:
            paths = list(self.root.tk.splitlist(event.data))
        except Exception:
            paths = [event.data]
        self.add_paths(paths)

    def _sync_state(self) -> None:
        fmt = self._fmt_by_label.get(self.var_format.get(), "keep")
        lossy = fmt in ("keep", "jpg", "webp", "avif")
        self._set_state(self.scale_quality, lossy)
        self._set_state(self.ent_target, lossy)
        self._set_state(self.chk_png, fmt in ("keep", "png"))

        folder_mode = self.var_output_mode.get() == "folder"
        for widget in (self.ent_outdir, self.btn_browse, self.chk_tree):
            self._set_state(widget, folder_mode)
        if folder_mode:
            self.lbl_warn.grid_remove()
        else:
            self.lbl_warn.grid()

        renaming = bool(self.var_rename.get())
        for widget in (self.ent_template, self.ent_start, self.ent_padding,
                       self.ent_find, self.ent_replace):
            self._set_state(widget, renaming)
        self._set_state(self.cmb_case, renaming, readonly=True)
        self._schedule_preview()

    def _schedule_preview(self) -> None:
        if self._preview_job is not None:
            try:
                self.root.after_cancel(self._preview_job)
            except Exception:
                pass
        self._preview_job = self.root.after(140, self._refresh_preview)

    def _refresh_preview(self) -> None:
        self._preview_job = None
        if not self.items:
            return
        try:
            from . import imaging
            from .naming import RenameRule

            fmt_choice = self._fmt_by_label.get(self.var_format.get(), "keep")
            rule = RenameRule(
                self.var_template.get() or "{name}",
                self._to_int(self.var_start.get(), 1),
                self._to_int(self.var_padding.get(), 3),
                self._case_by_label.get(self.var_case.get(), "none"),
                self.var_find.get(),
                self.var_replace.get(),
            )
            rename = bool(self.var_rename.get())
            for index, item in enumerate(self.items):
                if not item.iid:
                    continue
                try:
                    key = imaging.target_format(fmt_choice, item.fmt, item.alpha)
                    ext = imaging.FORMATS[key][1]
                    name = rule.render(item.path, index, ext, key) if rename else item.path.stem + ext
                except Exception:
                    name = item.path.name
                self.tree.set(item.iid, "out", name)
        except Exception:
            pass

    @staticmethod
    def _to_int(text: str, default: int) -> int:
        try:
            return int(str(text).strip())
        except (TypeError, ValueError):
            return default

    # --------------------------------------------------------------- item list
    def _sync_columns(self, event=None) -> None:
        """Hide the output-name column when the list is too narrow for it."""
        width = event.width if event is not None else self.tree.winfo_width()
        if width >= 860:
            self.tree.configure(displaycolumns=("dim", "size", "out", "status", "op"))
        else:
            self.tree.configure(displaycolumns=("dim", "size", "status", "op"))

    def _sync_remove_button(self) -> None:
        if not hasattr(self, "btn_remove"):
            return
        self.btn_remove.configure(
            state="normal" if self.tree.selection() and not self.running else "disabled"
        )

    def _update_count(self) -> None:
        count = len(self.items)
        self.var_count.set(f"{count} 张图片" if count else "0 张图片")
        if count:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.46, anchor="center")
            self.empty.lift()
        self._sync_remove_button()

    def add_files(self) -> None:
        initial = self._initial_dir()
        paths = filedialog.askopenfilenames(title="选择图片", filetypes=IMAGE_FILETYPES,
                                            initialdir=initial, parent=self.root)
        if paths:
            self.add_paths(list(paths))

    def add_folder(self) -> None:
        folder = filedialog.askdirectory(title="选择包含图片的文件夹",
                                         initialdir=self._initial_dir(), parent=self.root)
        if folder:
            self.add_paths([folder])

    def _initial_dir(self) -> str | None:
        if self.items:
            return str(self.items[-1].path.parent)
        return self.settings.last_input_dir or None

    def paste_files(self) -> None:
        paths = winapi.read_clipboard_files()
        if not paths:
            text = (winapi.read_clipboard_text() or "").strip().strip('"')
            candidates = [p.strip().strip('"') for p in text.splitlines() if p.strip()]
            paths = [p for p in candidates if Path(p).exists()]
        if not paths:
            self._set_status("剪贴板里没有文件")
            return
        self.add_paths(paths)

    def add_paths(self, paths: list[str]) -> None:
        from .selection import is_image

        if not paths:
            return
        added: list = []
        skipped = 0
        seen = {str(item.path).lower() for item in self.items}
        for raw in paths:
            try:
                path = Path(str(raw)).expanduser()
            except Exception:
                continue
            if path.is_dir():
                try:
                    for file in sorted(path.rglob("*")):
                        if len(added) >= 20000:
                            break
                        if not file.is_file() or not is_image(str(file)):
                            continue
                        key = str(file).lower()
                        if key in seen:
                            continue
                        seen.add(key)
                        rel = file.parent.relative_to(path)
                        item = self._make_item(file, "" if str(rel) == "." else str(rel))
                        added.append(item)
                        self._insert_row(item)
                except OSError:
                    continue
            elif path.is_file():
                if not is_image(str(path)):
                    skipped += 1
                    continue
                key = str(path).lower()
                if key in seen:
                    continue
                seen.add(key)
                item = self._make_item(path, "")
                added.append(item)
                self._insert_row(item)
            else:
                skipped += 1
        if not added:
            self._set_status("没有识别到图片文件" + (f"（跳过 {skipped} 个）" if skipped else ""))
            return
        self.items.extend(added)
        self._update_count()
        self._schedule_preview()
        self._set_status(f"已添加 {len(added)} 张" + (f"，跳过 {skipped} 个非图片文件" if skipped else ""))
        self._probe_items(added)

    def _make_item(self, path: Path, rel: str):
        from .worker import BatchItem

        return BatchItem(path=path, rel=rel)

    def _probe_items(self, items: list) -> None:
        self.probe_pending.extend(items)
        if self.probe_busy:
            return
        self.probe_busy = True
        threading.Thread(target=self._probe_worker, daemon=True, name="pickit-probe").start()

    def _probe_worker(self) -> None:
        from . import imaging

        while self.probe_pending:
            item = self.probe_pending.pop(0)
            try:
                info = imaging.probe(item.path)
                self.events.put({"type": "probe", "item": item, "info": info})
            except Exception as exc:
                self.events.put({"type": "probe", "item": item, "error": str(exc)})
        self.probe_busy = False

    def _check(self, parent, text: str, variable) -> tk.Checkbutton:
        return tk.Checkbutton(
            parent, text=text, variable=variable, anchor="w",
            bg=theme.CARD, fg=theme.TEXT, activebackground=theme.CARD,
            activeforeground=theme.TEXT, selectcolor=theme.CARD,
            highlightthickness=0, bd=0, padx=0, pady=0, cursor="hand2",
            font=(theme.FONT, 9), disabledforeground="#AAB1BC",
        )

    def _radio(self, parent, text: str, value: str, variable) -> tk.Radiobutton:
        return tk.Radiobutton(
            parent, text=text, value=value, variable=variable, anchor="w",
            bg=theme.CARD, fg=theme.TEXT, activebackground=theme.CARD,
            activeforeground=theme.TEXT, selectcolor=theme.CARD,
            highlightthickness=0, bd=0, padx=0, pady=0, cursor="hand2",
            font=(theme.FONT, 9), disabledforeground="#AAB1BC",
        )

    @staticmethod
    def _set_state(widget, enabled: bool, readonly: bool = False) -> None:
        try:
            widget.configure(state=("readonly" if readonly else "normal") if enabled else "disabled")
        except tk.TclError:
            pass

    def _insert_row(self, item) -> None:
        if not item.iid:
            item.iid = self.tree.insert("", "end", text=item.path.name,
                                        values=("", "", "", "读取中…", "×"))
            self.rows[item.iid] = item

    def _refresh_row(self, item) -> None:
        if not item.iid or not self.tree.exists(item.iid):
            return
        dim = "—"
        if item.width and item.height:
            dim = f"{item.width}×{item.height}"
            if item.new_width and item.new_height:
                dim += f" → {item.new_width}×{item.new_height}"
        size = "—"
        if item.size:
            size = self._human_size(item.size)
            if item.new_bytes:
                pct = (item.new_bytes - item.size) / item.size * 100
                size += f" → {self._human_size(item.new_bytes)} ({pct:+.0f}%)"
        if item.status == "完成" and item.new_fmt:
            if item.fmt and item.new_fmt.upper() != item.fmt.upper():
                status = f"完成 · {item.fmt}→{item.new_fmt}"
            else:
                status = f"完成 · {item.new_fmt}"
        elif item.status == "失败" and item.detail:
            status = "失败 · " + item.detail[:26]
        else:
            status = item.detail or item.status
        tags = ()
        if item.status == "完成":
            tags = ("ok",)
        elif item.status == "失败":
            tags = ("fail",)
        elif item.status == "读取中":
            tags = ("muted",)
        self.tree.item(item.iid, text=item.path.name,
                       values=(dim, size, item.out_name or "", status, "×"),
                       tags=tags)

    @staticmethod
    def _human_size(num: int) -> str:
        if num < 1024:
            return f"{num} B"
        if num < 1024 * 1024:
            return f"{num / 1024:.0f} KB"
        return f"{num / 1024 / 1024:.1f} MB"

    def _column_at(self, x: int, row: str) -> str | None:
        for col in ("#0", "dim", "size", "out", "status", "op"):
            box = self.tree.bbox(row, col)
            if box and box[0] <= x < box[0] + box[2]:
                return col
        return None

    def _on_tree_click(self, event) -> str | None:
        row = self.tree.identify_row(event.y)
        if not row:
            return None
        if self._column_at(event.x, row) == "op":
            item = self.rows.get(row)
            if item is not None:
                self._remove_item(item)
            return "break"
        return None

    def _on_tree_motion(self, event) -> None:
        row = self.tree.identify_row(event.y)
        over = bool(row) and self._column_at(event.x, row) == "op"
        self.tree.configure(cursor="hand2" if over else "")

    def _remove_item(self, item) -> None:
        if self.running:
            return
        iid = item.iid
        if item in self.items:
            self.items.remove(item)
        if iid:
            self.rows.pop(iid, None)
            if self.tree.exists(iid):
                self.tree.delete(iid)
        self._update_count()
        self._set_status(f"已移除 {item.path.name}")
        self._schedule_preview()

    def remove_selected(self) -> None:
        if self.running:
            return
        selected = list(self.tree.selection())
        if not selected:
            return
        items = [self.rows.get(iid) for iid in selected]
        for item in items:
            if item is not None:
                self._remove_item(item)
        self._set_status(f"已移除 {len(selected)} 张")

    def clear_items(self) -> None:
        if self.running:
            return
        if not self.items:
            return
        if len(self.items) > 5 and not messagebox.askyesno("清空列表", "确定清空全部图片？",
                                                           parent=self.root):
            return
        self.items.clear()
        self.rows.clear()
        self.tree.delete(*self.tree.get_children())
        self._update_count()
        self._set_status("列表已清空")

    def _open_selected(self, _event) -> None:
        for iid in self.tree.selection():
            item = self.rows.get(iid)
            if item:
                try:
                    os.startfile(str(item.path))
                except OSError:
                    pass

    def _open_selected_folder(self) -> None:
        for iid in self.tree.selection():
            item = self.rows.get(iid)
            if item:
                try:
                    os.startfile(str(item.path.parent))
                except OSError:
                    pass

    def _show_context_menu(self, event) -> None:
        iid = self.tree.identify_row(event.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        if self.tree.selection():
            self.menu.tk_popup(event.x_root, event.y_root)

    # --------------------------------------------------------------- processing
    def start_processing(self) -> None:
        if self.running:
            return
        if not self.items:
            self._set_status("请先添加图片")
            return
        cfg = self._collect_settings()
        if not self._validate(cfg):
            return
        if cfg.output_mode == "overwrite":
            if not messagebox.askyesno(
                "覆盖原图",
                "将直接写回原文件夹并覆盖同名文件。\n格式改变时原文件会被移到回收站。\n\n确定继续？",
                parent=self.root,
            ):
                return
        else:
            outdir = Path(cfg.output_dir).expanduser()
            if not outdir.is_absolute():
                self._set_status("输出文件夹必须是绝对路径")
                return
            try:
                outdir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                messagebox.showerror("无法创建输出文件夹", str(exc), parent=self.root)
                return
            cfg.output_dir = str(outdir)
            self.var_outdir.set(str(outdir))

        self.settings.save()
        self.failures.clear()
        self.cancel.clear()
        self.running = True
        self.started_at = time.time()
        self.btn_start.state(["disabled"])
        self.btn_cancel.grid()
        self._sync_remove_button()
        self.progress.configure(maximum=max(1, len(self.items)), value=0)
        for item in self.items:
            if item.status in ("完成", "失败"):
                item.status = "待处理"
                item.detail = ""
                item.out_name = ""
            self._refresh_row(item)

        self._refresh_preview()
        from .worker import run_batch

        threading.Thread(target=run_batch,
                         args=(self.items, cfg, self.events, self.cancel),
                         daemon=True, name="pickit-batch").start()
        self._set_status(f"处理中 0/{len(self.items)}")

    def cancel_processing(self) -> None:
        if not self.running:
            return
        self.cancel.set()
        self._set_status("正在取消…")

    def _finish_batch(self, event: dict) -> None:
        self.running = False
        self.btn_start.state(["!disabled"])
        self.btn_cancel.grid_remove()
        self._sync_remove_button()
        elapsed = max(0.0, time.time() - self.started_at)
        done = event.get("done", 0)
        failed = event.get("failed", 0)
        self.progress.configure(value=self.progress.cget("maximum"))
        if self.cancel.is_set():
            self._set_status(f"已取消（完成 {done - failed} 张，用时 {elapsed:.1f} 秒）")
        else:
            self._set_status(f"完成 {done - failed} 张，失败 {failed} 张，用时 {elapsed:.1f} 秒")
        if self.failures:
            lines = "\n".join(f"· {name}: {reason}" for name, reason in self.failures[:8])
            more = "" if len(self.failures) <= 8 else f"\n… 另有 {len(self.failures) - 8} 张失败"
            messagebox.showwarning("部分图片处理失败", lines + more, parent=self.root)

    def _collect_settings(self) -> Settings:
        s = self.settings
        s.out_format = self._fmt_by_label.get(self.var_format.get(), "keep")
        s.quality = int(round(float(self.scale_quality.get())))
        s.target_kb = max(0, self._to_int(self.var_target.get(), 0))
        s.png_quantize = bool(self.var_png_quant.get())
        s.width = self.var_width.get().strip()
        s.height = self.var_height.get().strip()
        s.size_mode = self._mode_by_label.get(self.var_size_mode.get(), "keep")
        s.no_upscale = bool(self.var_no_upscale.get())
        s.keep_exif = bool(self.var_exif.get())
        s.rename_enabled = bool(self.var_rename.get())
        s.rename_template = self.var_template.get().strip() or "{name}"
        s.rename_start = self._to_int(self.var_start.get(), 1)
        s.rename_padding = max(1, min(8, self._to_int(self.var_padding.get(), 3)))
        s.rename_case = self._case_by_label.get(self.var_case.get(), "none")
        s.find_text = self.var_find.get()
        s.replace_text = self.var_replace.get()
        s.output_mode = self.var_output_mode.get()
        s.output_dir = self.var_outdir.get().strip()
        s.preserve_tree = bool(self.var_tree.get())
        return s

    def _validate(self, cfg: Settings) -> bool:
        for label, value in (("宽度", cfg.width), ("高度", cfg.height)):
            if value and not value.isdigit():
                messagebox.showwarning("尺寸无效", f"{label}必须是整数像素值", parent=self.root)
                return False
        if cfg.output_mode == "folder" and not cfg.output_dir:
            folder = filedialog.askdirectory(title="选择输出文件夹", parent=self.root)
            if not folder:
                self._set_status("请先选择输出文件夹")
                return False
            cfg.output_dir = folder
            self.var_outdir.set(folder)
        return True

    # ---------------------------------------------------------------- hotkey/IPC
    def _install_hotkey(self) -> None:
        self.hotkey = winapi.HotkeyThread(self.settings.hotkey, self._on_hotkey)
        self.hotkey.start()
        self.hotkey.ready.wait(2.0)
        self.root.after(600, self._hotkey_state_hint)

    def _hotkey_state_hint(self) -> None:
        if self.hotkey and not self.hotkey.ok:
            self._set_status(self.hotkey.error or "快捷键注册失败，可在设置中修改")

    def _on_hotkey(self) -> None:
        """Runs on the hotkey thread."""
        try:
            own = winapi.is_foreground_window(self._hwnd)
            if not own and sys.stdout is None and winapi.foreground_pid() == os.getpid():
                own = True
            selection.log_line(
                f"hotkey: own={own} fg_pid={winapi.foreground_pid()} my_pid={os.getpid()}"
            )
            if own:
                self.events.put({"type": "hotkey_self"})
                return
            snapshot = selection.begin_grab()
            self.events.put({"type": "wake_grab"})
            files, note = selection.finish_grab(snapshot)
            self.events.put({"type": "grab_result", "files": files, "note": note})
        except Exception as exc:
            self.events.put({"type": "grab_result", "files": [], "note": str(exc)})

    def _show_hotkey_help(self) -> None:
        combo = winapi.format_hotkey(self.settings.hotkey)
        messagebox.showinfo(
            "抓取选中的图片",
            f"1. 在资源管理器里选中一张或多张图片（可以框选）。\n"
            f"2. 按 {combo}。\n"
            f"3. 图片会自动加入列表，程序窗口同时弹出。\n\n"
            f"快捷键可在「设置」里修改。",
            parent=self.root,
        )

    def handle_ipc(self, message: dict) -> None:
        self.events.put({"type": "ipc", "message": message})

    def _start_hidden(self) -> None:
        self.root.withdraw()
        from .tray import Tray

        self.tray = Tray(self)
        if not self.tray.start():
            self.root.deiconify()
            self.root.iconify()
        self._set_status("已在后台运行，按快捷键随时呼出")

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        try:
            self.root.attributes("-topmost", True)
            self.root.after(150, lambda: self.root.attributes("-topmost", False))
        except tk.TclError:
            pass
        self.root.focus_force()

    def _toggle_tray(self, enabled: bool) -> None:
        if enabled:
            if self.tray is None:
                from .tray import Tray

                self.tray = Tray(self)
            self.tray.start()
        elif self.tray is not None:
            self.tray.stop()
            self.tray = None

    def toggle_autostart(self) -> bool:
        target = not self.settings.autostart
        try:
            winapi.set_autostart(target)
        except OSError as exc:
            messagebox.showerror("设置失败", f"无法修改开机启动项：\n{exc}", parent=self.root)
            return self.settings.autostart
        self.settings.autostart = winapi.is_autostart_enabled()
        self.settings.save()
        self._set_status("已开启开机启动" if self.settings.autostart else "已关闭开机启动")
        return self.settings.autostart

    # ------------------------------------------------------------------ pumping
    def _pump(self) -> None:
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                break
            try:
                self._handle_event(event)
            except Exception:
                pass
        if not self._closing:
            self.root.after(55, self._pump)

    def _handle_event(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "probe":
            item = event["item"]
            if item not in self.items:
                return
            info = event.get("info")
            if info:
                item.width = info["width"]
                item.height = info["height"]
                item.fmt = info["format"]
                item.alpha = info["alpha"]
                try:
                    item.size = item.path.stat().st_size
                except OSError:
                    item.size = 0
                item.status = "待处理"
                item.detail = ""
                self._insert_row(item)
            else:
                item.status = "失败"
                item.detail = f"无法读取: {event.get('error', '')}"[:80]
                self._insert_row(item)
            self._refresh_row(item)
        elif kind == "item":
            index = event.get("index")
            if index is None or index >= len(self.items):
                return
            item = self.items[index]
            item.out_name = event.get("out_name", item.out_name)
            if event.get("width"):
                item.new_width = event["width"]
                item.new_height = event["height"]
            if event.get("bytes"):
                item.new_bytes = event["bytes"]
            if event.get("format"):
                item.new_fmt = event["format"]
            if event.get("status") == "处理中":
                item.status = "处理中"
                item.detail = ""
            elif event.get("status") == "完成":
                item.status = "完成"
                item.detail = event.get("detail", "")
            elif event.get("status") == "失败":
                item.status = "失败"
                item.detail = event.get("detail", "失败")[:60]
                self.failures.append((item.path.name, event.get("detail", "")))
            self._refresh_row(item)
        elif kind == "progress":
            self.progress.configure(value=event.get("done", 0),
                                    maximum=max(1, event.get("total", 1)))
            if self.running:
                self._set_status(f"处理中 {event.get('done', 0)}/{event.get('total', 0)}")
        elif kind == "done":
            if self.running:
                self._finish_batch(event)
        elif kind == "fatal":
            self._set_status(f"出错: {event.get('detail', '')[:80]}")
        elif kind == "wake_grab":
            self.show_window()
            self._set_status("正在读取选中的图片…")
        elif kind == "grab_result":
            files = event.get("files") or []
            if files:
                self.add_paths(files)
            else:
                self._set_status(event.get("note") or "没有读到选中的图片")
        elif kind == "hotkey_self":
            self.show_window()
            self._set_status("PicKit 已在前台，请在资源管理器里选中图片后再按快捷键")
        elif kind == "ipc":
            message = event.get("message") or {}
            files = message.get("files") or []
            self.show_window()
            if files:
                self.add_paths(files)
        elif kind == "tray_show":
            self.show_window()
        elif kind == "tray_process":
            self.start_processing()
        elif kind == "tray_autostart":
            self.toggle_autostart()
        elif kind == "tray_quit":
            self.quit()

    # ------------------------------------------------------------------- dialogs
    def open_settings(self) -> None:
        dialog = SettingsDialog(self)
        self.root.wait_window(dialog.window)

    def on_close(self) -> None:
        if self.running:
            if not messagebox.askyesno("正在处理", "任务还在进行，确定退出？", parent=self.root):
                return
            self.cancel.set()
        if self.settings.minimize_to_tray:
            if self.tray is None:
                from .tray import Tray

                self.tray = Tray(self)
            if self.tray.start():
                self.root.withdraw()
                self._set_status("已最小化到托盘")
                return
        self.quit()

    def quit(self) -> None:
        if self._closing:
            return
        self._closing = True
        try:
            self._collect_settings()
            self.settings.geometry = self.root.geometry()
            self.settings.save()
        except Exception:
            pass
        if self.hotkey is not None:
            self.hotkey.stop()
        if self.tray is not None:
            self.tray.stop()
        if self.single_instance is not None:
            self.single_instance.cleanup()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> int:
        self.root.mainloop()
        return 0


class SettingsDialog:
    def __init__(self, app: PicKitApp):
        self.app = app
        self.settings = app.settings
        window = tk.Toplevel(app.root)
        self.window = window
        window.title("设置")
        window.configure(bg=theme.CARD)
        window.resizable(False, False)
        window.transient(app.root)
        window.grab_set()

        pad = ttk.Frame(window, style="Card.TFrame", padding=(22, 18))
        pad.pack(fill="both", expand=True)

        ttk.Label(pad, text="启动与快捷键", style="Section.TLabel").pack(anchor="w")

        self.var_autostart = tk.BooleanVar(value=self.settings.autostart)
        self._check(pad, "开机时自动启动（最小化到托盘）", self.var_autostart,
                    self._toggle_autostart).pack(anchor="w", pady=(8, 0))

        self.var_tray = tk.BooleanVar(value=self.settings.minimize_to_tray)
        self._check(pad, "关闭窗口时最小化到托盘", self.var_tray,
                    self._toggle_tray).pack(anchor="w", pady=(4, 0))

        hotkey_row = ttk.Frame(pad, style="Card.TFrame")
        hotkey_row.pack(fill="x", pady=(10, 0))
        ttk.Label(hotkey_row, text="抓取快捷键", style="Card.TLabel").pack(side="left")
        self.lbl_hotkey = ttk.Label(
            hotkey_row, text=winapi.format_hotkey(self.settings.hotkey), style="Chip.TLabel"
        )
        self.lbl_hotkey.pack(side="left", padx=(10, 10))
        ttk.Button(hotkey_row, text="修改", style="Secondary.TButton",
                   command=self._capture_hotkey).pack(side="left")

        ttk.Label(
            pad,
            text="选中图片后按快捷键，PicKit 会自动把选中的文件加入列表。",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(10, 0))

        ttk.Separator(pad).pack(fill="x", pady=16)
        ttk.Label(pad, text="关于", style="Section.TLabel").pack(anchor="w")
        ttk.Label(pad, text="PicKit 1.0 · 轻量批量图片处理", style="Muted.TLabel").pack(
            anchor="w", pady=(6, 0))
        ttk.Label(pad, text="设置保存在 %APPDATA%\\PicKit\\settings.json",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 0))

        footer = ttk.Frame(pad, style="Card.TFrame")
        footer.pack(fill="x", pady=(18, 0))
        ttk.Button(footer, text="关闭", style="Primary.TButton",
                   command=window.destroy).pack(side="right")

        window.update_idletasks()
        app.root.update_idletasks()
        x = app.root.winfo_rootx() + (app.root.winfo_width() - window.winfo_width()) // 2
        y = app.root.winfo_rooty() + (app.root.winfo_height() - window.winfo_height()) // 3
        window.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _check(self, parent, text: str, variable, command=None) -> tk.Checkbutton:
        return tk.Checkbutton(
            parent, text=text, variable=variable, command=command, anchor="w",
            bg=theme.CARD, fg=theme.TEXT, activebackground=theme.CARD,
            activeforeground=theme.TEXT, selectcolor=theme.CARD,
            highlightthickness=0, bd=0, padx=0, pady=0, cursor="hand2",
            font=(theme.FONT, 9),
        )

    def _toggle_autostart(self) -> None:
        target = bool(self.var_autostart.get())
        try:
            winapi.set_autostart(target)
        except OSError as exc:
            messagebox.showerror("设置失败", f"无法写入启动项：\n{exc}", parent=self.window)
            self.var_autostart.set(winapi.is_autostart_enabled())
            return
        self.settings.autostart = winapi.is_autostart_enabled()
        self.var_autostart.set(self.settings.autostart)
        self.settings.save()

    def _toggle_tray(self) -> None:
        self.settings.minimize_to_tray = bool(self.var_tray.get())
        self.settings.save()
        if self.settings.minimize_to_tray:
            self.app._toggle_tray(True)
        else:
            self.app._toggle_tray(False)

    def _capture_hotkey(self) -> None:
        capture = tk.Toplevel(self.window)
        capture.title("按下新的快捷键")
        capture.configure(bg=theme.CARD)
        capture.resizable(False, False)
        capture.transient(self.window)
        capture.grab_set()
        label = tk.Label(capture, text="请按下组合键（例如 Ctrl+Alt+I）",
                         bg=theme.CARD, fg=theme.TEXT, font=(theme.FONT, 10))
        label.pack(padx=36, pady=30)

        def finish(spec: str) -> None:
            capture.destroy()
            self._apply_hotkey(spec)

        def on_key(event) -> None:
            keysym = event.keysym
            if keysym in ("Control_L", "Control_R", "Shift_L", "Shift_R",
                          "Alt_L", "Alt_R", "Win_L", "Win_R"):
                return
            mods = []
            if event.state & 0x4:
                mods.append("ctrl")
            if event.state & 0x1:
                mods.append("shift")
            if event.state & 0x20000:
                mods.append("alt")
            if keysym == "Escape" and not mods:
                capture.destroy()
                return
            if not mods:
                label.configure(text="请至少按住 Ctrl / Alt / Shift 之一", fg=theme.DANGER)
                return
            key = self._normalise_keysym(keysym)
            if key is None:
                label.configure(text=f"不支持按键 {keysym}，请换一个", fg=theme.DANGER)
                return
            finish("+".join(mods + [key]))

        capture.bind("<KeyPress>", on_key)
        capture.focus_force()

    @staticmethod
    def _normalise_keysym(keysym: str) -> str | None:
        mapping = {
            "Return": "enter", "Escape": "esc", "Prior": "pageup", "Next": "pagedown",
            "Insert": "insert", "Delete": "delete", "Home": "home", "End": "end",
            "Up": "up", "Down": "down", "Left": "left", "Right": "right",
            "space": "space", "Tab": "tab", "plus": "plus", "minus": "minus",
            "comma": ",", "period": ".", "slash": "/", "semicolon": ";",
            "apostrophe": "'", "bracketleft": "[", "bracketright": "]",
            "backslash": "\\", "grave": "`",
        }
        if keysym in mapping:
            return mapping[keysym]
        if len(keysym) == 1 and keysym.isalnum():
            return keysym.lower()
        if keysym.startswith("F") and keysym[1:].isdigit():
            return keysym.lower()
        return None

    def _apply_hotkey(self, spec: str) -> None:
        if self.app.hotkey is None:
            return
        ok, error = self.app.hotkey.change(spec)
        if not ok:
            messagebox.showerror("快捷键设置失败", error, parent=self.window)
            return
        self.settings.hotkey = spec
        self.settings.save()
        self.lbl_hotkey.configure(text=winapi.format_hotkey(spec))
        self.app.hotkey_chip.configure(text=f"{winapi.format_hotkey(spec)}  抓取选中")
        self.app._set_status(f"快捷键已改为 {winapi.format_hotkey(spec)}")
