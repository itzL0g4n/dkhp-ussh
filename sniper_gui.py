import customtkinter as ctk
from tkinter import messagebox
import threading
import time
import requests
import urllib3
from datetime import datetime
import json
import math
from queue import SimpleQueue
import os
import sys
import tkinter as tk
from tkinter import ttk
from concurrent.futures import ThreadPoolExecutor

import transfer

# Disable warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CONFIG_FILE = (os.path.join(os.path.dirname(sys.executable), "sniper_config.json")
               if getattr(sys, "frozen", False) else "sniper_config.json")

# ── Appearance ────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("light")

PAGE = "#EFF3F4"
SURFACE = "#FFFFFF"
INK = "#19323C"
MUTED = "#516971"
LINE = "#CCD9D9"
TINT = "#E5F2F0"
TEAL = "#006A64"
TEAL_HOVER = "#005550"
NAVY = "#123842"
CONSOLE = "#173039"
SUCCESS = "#96E5B6"


def resource_path(filename):
    return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(__file__)), filename)


def label(parent, text, size=13, color=INK, bold=False, **kwargs):
    return ctk.CTkLabel(parent, text=text, text_color=color, anchor="w", height=20,
                        font=ctk.CTkFont("Segoe UI", size, "bold" if bold else "normal"), **kwargs)


def field(parent, caption, row, column, variable=None, placeholder="", **kwargs):
    cell = ctk.CTkFrame(parent, fg_color="transparent")
    cell.grid(row=row, column=column, sticky="ew", padx=(0, 12 if column == 0 else 0),
              pady=(0, 8))
    label(cell, caption, color=MUTED).pack(anchor="w", pady=(0, 3))
    entry = ctk.CTkEntry(cell, width=50, height=35, fg_color=SURFACE, text_color=INK,
                         border_color=LINE, border_width=1, corner_radius=6,
                         font=ctk.CTkFont("Segoe UI", 14), textvariable=variable,
                         placeholder_text=placeholder, placeholder_text_color=MUTED, **kwargs)
    entry.pack(fill="x")
    entry.bind("<FocusIn>", lambda _: entry.configure(border_color=TEAL), add="+")
    entry.bind("<FocusOut>", lambda _: entry.configure(border_color=LINE), add="+")
    return entry


def button(parent, text, command, primary=False, width=100):
    return ctk.CTkButton(parent, text=text, command=command, width=width, height=34,
                         corner_radius=6, border_width=0 if primary else 1, border_color=LINE,
                         fg_color=TEAL if primary else SURFACE, text_color="white" if primary else INK,
                         hover_color=TEAL_HOVER if primary else TINT, text_color_disabled="#708188",
                         font=ctk.CTkFont("Segoe UI", 13, "bold"))


class SniperApp:
    def __init__(self, root: ctk.CTk):
        self.root = root
        root.title("USSH Sniper v5 · Đăng ký học phần")
        root.geometry("1140x700")
        root.minsize(860, 570)
        root.configure(fg_color=PAGE)
        root.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.cookie_var = ctk.StringVar()
        self.config_id_var = ctk.StringVar(value="1706")
        self.nam_hoc_var = ctk.StringVar(value="2025 - 2026")
        self.hoc_ky_var = ctk.StringVar(value="2")
        self.delay_var = ctk.StringVar(value="1.0")
        self.cookie_visible = False
        self.is_running = False
        self.targets = []
        self.catalog = {}
        self.catalog_job = None
        self.catalog_status = "Chưa tải tên môn"
        self.transfer_data = None
        self.transfer_busy = False
        self.watch_stop = None
        self.load_stop = None
        self.watch_pairs = {}
        self.transfer_worker = ThreadPoolExecutor(max_workers=1)
        self.registration_thread = None
        self.script_text = ""
        self.script_error = None
        self._copy_reset_job = None

        self._setup_ttk_styles()
        self._load_script()
        self._build_header()
        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=16)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=2, uniform="workspace")
        body.columnconfigure(1, weight=1, uniform="workspace")

        self.tabs = ttk.Notebook(body, style="Workspace.TNotebook")
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        courses = ctk.CTkFrame(self.tabs, fg_color=SURFACE, corner_radius=0)
        self.transfer_tab = ctk.CTkFrame(self.tabs, fg_color=SURFACE, corner_radius=0)
        self.script_tab = ctk.CTkFrame(self.tabs, fg_color=SURFACE, corner_radius=0)
        self.settings = ctk.CTkFrame(self.tabs, fg_color=SURFACE, corner_radius=0)
        self.tabs.add(courses, text="Học phần")
        self.tabs.add(self.transfer_tab, text="Chuyển lớp")
        self.tabs.add(self.script_tab, text="Script")
        self.tabs.add(self.settings, text="Thiết lập")
        self.tabs.enable_traversal()
        self._build_targets(courses)
        self._build_transfer()
        self._build_script()
        self._build_settings(self.settings)

        journal = ctk.CTkFrame(body, fg_color=CONSOLE, corner_radius=10)
        journal.grid(row=0, column=1, sticky="nsew")
        self._build_log(journal)
        self.load_settings()
        self.tabs.bind("<<NotebookTabChanged>>", self._sync_header)
        for var in (self.cookie_var, self.config_id_var, self.nam_hoc_var, self.hoc_ky_var):
            var.trace_add("write", self._settings_changed)
        self._reset_transfer()

    def _setup_ttk_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Workspace.TNotebook", background=PAGE, borderwidth=0,
                        lightcolor=SURFACE, darkcolor=SURFACE, bordercolor=SURFACE)
        style.configure("Workspace.TNotebook.Tab", font=("Segoe UI", 10, "bold"),
                        padding=(18, 8), borderwidth=0, foreground=MUTED, background=PAGE)
        style.map("Workspace.TNotebook.Tab", padding=[("selected", (18, 8))],
                  background=[("selected", TEAL), ("active", TINT)],
                  foreground=[("selected", "white")],
                  bordercolor=[("selected", TEAL), ("!selected", PAGE)],
                  lightcolor=[("selected", TEAL), ("!selected", PAGE)])
        style.configure("Courses.Treeview", background=SURFACE, foreground=INK,
                        fieldbackground=SURFACE, font=("Segoe UI", 10), rowheight=32, borderwidth=0)
        style.layout("Courses.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure("Courses.Treeview.Heading", background="#EAF0F0", foreground=MUTED,
                        font=("Segoe UI", 9, "bold"), padding=(5, 6), relief="flat")
        style.map("Courses.Treeview", background=[("selected", TEAL)], foreground=[("selected", "white")])
        style.map("Courses.Treeview.Heading", background=[("active", TINT)])

    def _build_header(self):
        header = ctk.CTkFrame(self.root, fg_color=NAVY, corner_radius=0)
        header.pack(fill="x")
        from PIL import Image
        try:
            with Image.open(resource_path(os.path.join("assets", "logo_ussh.png"))) as source:
                logo = source.convert("RGBA")
            logo.thumbnail((140, 96))
            self.logo = ctk.CTkImage(light_image=logo, size=(53, 36))
            ctk.CTkLabel(header, text="", image=self.logo, width=62, height=48,
                         fg_color=SURFACE, corner_radius=6).pack(side="left", padx=(18, 0), pady=14)
            from PIL import ImageTk
            self.window_icon = ImageTk.PhotoImage(logo)
            self.root.iconphoto(False, self.window_icon)
        except OSError:
            pass
        titles = ctk.CTkFrame(header, fg_color="transparent")
        titles.pack(side="left", padx=14)
        label(titles, "USSH Sniper v5", 12, "#B4D5D3", True).pack(anchor="w")
        label(titles, "Đăng ký học phần", 24, "white", True).pack(anchor="w")

        self.btn_action = button(header, "Bắt đầu đăng ký", self.toggle_sniper, primary=True, width=145)
        self.btn_action.configure(fg_color="#A8EDCE", hover_color="#C1F4DF", text_color=NAVY, height=38)
        self.btn_action.pack(side="right", padx=(12, 18))
        self.status_label = label(header, "●  Đang chờ", 13, "#C5DBDF", True)
        self.status_label.pack(side="right")

    def _build_targets(self, parent):
        panel = ctk.CTkFrame(parent, fg_color="transparent")
        panel.pack(fill="both", expand=True, padx=18, pady=14)
        title_row = ctk.CTkFrame(panel, fg_color="transparent")
        title_row.pack(fill="x", pady=(0, 10))
        label(title_row, "Danh sách học phần", 21, bold=True).pack(side="left")
        self.count_label = label(title_row, "", 12, TEAL, True, fg_color=TINT, corner_radius=6)
        self.count_label.pack(side="left", padx=9)
        self.del_btn = button(title_row, "Xóa mục chọn", self.remove_target, width=106)
        self.del_btn.pack(side="right")
        self.del_btn.configure(state="disabled")
        self.reload_names_btn = button(title_row, "Tải lại tên", self._lookup_names, width=92)
        self.reload_names_btn.pack(side="right", padx=(0, 6))

        table = ctk.CTkFrame(panel, fg_color=SURFACE, border_width=1, border_color=LINE, corner_radius=0)
        table.pack(fill="both", expand=True, pady=(0, 14))
        columns = (("subject_id", "Mã môn", 105), ("full_name", "Tên môn học", 240),
                   ("class_id", "Mã lớp học phần", 155))
        self.tree = ttk.Treeview(table, columns=[col for col, _, _ in columns], height=3,
                                 show="headings", style="Courses.Treeview", selectmode="extended")
        for col, title, width in columns:
            self.tree.heading(col, text=title, anchor="w")
            self.tree.column(col, width=width, minwidth=55, anchor="w", stretch=col == "full_name")
        scroll = ctk.CTkScrollbar(table, command=self.tree.yview, width=12, height=30, fg_color=SURFACE,
                                  button_color="#CADADA", button_hover_color="#93AEAE")
        scroll.pack(side="right", fill="y", pady=1, padx=(0, 1))
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(fill="both", expand=True, padx=(1, 0), pady=1)
        self.tree.tag_configure("odd", background="#F3F7F6")
        self.tree.bind("<<TreeviewSelect>>", self._sync_delete)
        self.table_empty = label(table, "Chưa có học phần trong danh sách", 14, MUTED, fg_color=SURFACE)

        label(panel, "Thêm học phần", 17, bold=True).pack(anchor="w", pady=(0, 6))
        form = ctk.CTkFrame(panel, fg_color="transparent")
        form.pack(fill="x")
        form.columnconfigure((0, 1), weight=1, uniform="target")
        self.t_subject_id = field(form, "Mã môn (bắt buộc)", 0, 0, placeholder="VD: VNH070")
        self.t_class_id = field(form, "Mã lớp học phần (tùy chọn)", 0, 1, placeholder="Để trống để chọn lớp còn chỗ")
        for entry in (self.t_subject_id, self.t_class_id):
            entry.bind("<Return>", lambda _: self.add_target(), add="+")
        actions = ctk.CTkFrame(panel, fg_color="transparent")
        actions.pack(fill="x")
        self.add_btn = button(actions, "+  Thêm học phần", self.add_target, primary=True, width=144)
        self.add_btn.pack(side="right")
        label(actions, "Tên môn tự cập nhật khi thêm học phần.", 12, MUTED).pack(side="left")

    def _build_transfer(self):
        panel = ctk.CTkFrame(self.transfer_tab, fg_color="transparent")
        panel.pack(fill="both", expand=True, padx=16, pady=10)
        label(panel, "Lớp đã đăng ký", 18, bold=True).pack(anchor="w")
        self.term_label = label(panel, "", 13, MUTED)
        self.term_label.pack(anchor="w", pady=(0, 5))
        table = ctk.CTkFrame(panel, fg_color=SURFACE)
        table.pack(fill="both", expand=True)
        self.enrolled = ttk.Treeview(table, columns=("code", "name"), show="headings",
                                     style="Courses.Treeview", height=1, selectmode="browse")
        self.enrolled.heading("code", text="Mã lớp đang giữ", anchor="w")
        self.enrolled.heading("name", text="Tên môn học", anchor="w")
        self.enrolled.column("code", width=165, stretch=False)
        self.enrolled.column("name", width=220)
        self.enrolled.tag_configure("odd", background="#F3F7F6")
        scroll = ctk.CTkScrollbar(table, command=self.enrolled.yview, height=30, width=12,
                                  fg_color=SURFACE, button_color="#CADADA", button_hover_color="#93AEAE")
        scroll.pack(side="right", fill="y")
        self.enrolled.configure(yscrollcommand=scroll.set)
        self.enrolled.pack(fill="both", expand=True)
        self.enrolled.bind("<<TreeviewSelect>>", self._show_choices)
        self.transfer_empty = label(table, "", 14, MUTED)

        label(panel, "Lớp muốn chuyển đến", 13, bold=True).pack(anchor="w", pady=(5, 3))
        choose = ctk.CTkFrame(panel, fg_color="transparent")
        choose.pack(fill="x")
        self.add_watch_btn = button(choose, "+ Thêm vào danh sách", self._add_watch, width=157)
        self.add_watch_btn.pack(side="right")
        self.submit_btn = button(choose, "Chuyển ngay", self._confirm_transfer, width=108)
        self.submit_btn.pack(side="right", padx=6)
        self.destination = ttk.Combobox(choose, width=12, state="disabled", font=("Segoe UI", 11))
        self.destination.pack(side="left", fill="x", expand=True, ipady=4)
        self.destination.bind("<<ComboboxSelected>>", self._check_choice)
        self.transfer_note = label(panel, "", 13, MUTED, justify="left", wraplength=450)
        self.transfer_note.pack(fill="x", pady=(3, 6))
        self.watch_title = label(panel, "Danh sách canh", 17, bold=True)
        self.watch_title.pack(anchor="w", pady=(0, 4))
        watch_table = ctk.CTkFrame(panel, fg_color=SURFACE)
        watch_table.pack(fill="both", expand=True)
        self.watch_tree = ttk.Treeview(watch_table, columns=("old", "new", "status"), show="headings",
                                       style="Courses.Treeview", height=1, selectmode="extended")
        for col, caption, width in (("old", "Lớp đang giữ", 140), ("new", "Lớp muốn chuyển", 145),
                                    ("status", "Trạng thái", 175)):
            self.watch_tree.heading(col, text=caption, anchor="w")
            self.watch_tree.column(col, width=width, minwidth=95)
        bar = ctk.CTkScrollbar(watch_table, command=self.watch_tree.yview, height=30, width=12,
                               fg_color=SURFACE, button_color="#CADADA", button_hover_color="#93AEAE")
        bar.pack(side="right", fill="y")
        self.watch_tree.configure(yscrollcommand=bar.set)
        self.watch_tree.pack(fill="both", expand=True)
        self.watch_tree.bind("<<TreeviewSelect>>", self._sync_watch)
        actions = ctk.CTkFrame(panel, fg_color="transparent")
        actions.pack(fill="x", pady=(6, 0))
        self.remove_watch_btn = button(actions, "Bỏ mục đã chọn", self._remove_watch, width=135)
        self.remove_watch_btn.pack(side="left")
        self.watch_btn = button(actions, "Bắt đầu canh", self._confirm_watch, primary=True, width=158)
        self.watch_btn.pack(side="right")

    def _load_script(self):
        try:
            with open(resource_path(os.path.join("scripts", "dan_vao_console.js")),
                      "r", encoding="utf-8-sig") as source:
                self.script_text = source.read()
        except OSError as exc:
            self.script_text = ""
            self.script_error = str(exc)

    def _build_script(self):
        panel = ctk.CTkFrame(self.script_tab, fg_color="transparent")
        panel.pack(fill="both", expand=True, padx=16, pady=12)

        title_row = ctk.CTkFrame(panel, fg_color="transparent")
        title_row.pack(fill="x", pady=(0, 3))
        label(title_row, "Script lấy mã đợt", 21, bold=True).pack(side="left")
        label(title_row, "  dan_vao_console.js  ", 12, TEAL, True, fg_color=TINT,
              corner_radius=6).pack(side="left", padx=9)
        label(panel, "Dán vào Console của trang đăng ký học phần để xem mã đợt, năm học và học kỳ.",
              12, MUTED).pack(anchor="w", pady=(0, 8))

        guide = ctk.CTkFrame(panel, fg_color=TINT, corner_radius=8)
        guide.pack(fill="x", pady=(0, 10))
        label(guide, "Hướng dẫn sử dụng", 13, TEAL, True, fg_color=TINT).pack(
            anchor="w", padx=12, pady=(9, 4))
        help_text = "\n".join((
            "1. Mở trang đăng ký học phần trên trình duyệt, nhấn F12 và chọn tab Console.",
            "2. Bấm “Sao chép script”, dán toàn bộ nội dung vào Console rồi nhấn Enter.",
            "3. Xem thông báo ở góc trên bên phải trang: Mã đợt · Năm học · Học kỳ.",
            "4. Chưa thấy mã thì chọn lại đợt trong trang và giữ nguyên tab, không cần F5.",
            "5. Điền các giá trị vừa lấy vào tab “Thiết lập” của ứng dụng.",
        ))
        self.script_help = tk.Label(guide, text=help_text, bg=TINT, fg=INK,
                                    font=("Segoe UI", 11), justify="left", anchor="w",
                                    wraplength=560)
        self.script_help.pack(fill="x", padx=12, pady=(0, 9))
        guide.bind("<Configure>",
                   lambda event: self.script_help.configure(wraplength=max(220, event.width - 24)))

        controls = ctk.CTkFrame(panel, fg_color="transparent")
        controls.pack(fill="x", pady=(0, 6))
        self.copy_script_btn = button(controls, "Sao chép script", self._copy_script,
                                      primary=True, width=138)
        self.copy_script_btn.pack(side="left")
        if self.script_text:
            lines = len(self.script_text.splitlines())
            chars = f"{len(self.script_text):,}".replace(",", ".")
            self.script_summary = f"Toàn bộ {lines} dòng · {chars} ký tự"
        else:
            self.script_summary = "Chưa đọc được nội dung script"
            self.copy_script_btn.configure(state="disabled")
        self.script_status = label(controls, self.script_summary, 12, MUTED)
        self.script_status.pack(side="left", padx=10)
        label(controls, "Nội dung đầy đủ", 12, MUTED).pack(side="right")

        code = ctk.CTkFrame(panel, fg_color=CONSOLE, corner_radius=8)
        code.pack(fill="both", expand=True)
        area = tk.Frame(code, bg=CONSOLE)
        area.pack(fill="both", expand=True, padx=8, pady=8)
        self.script_box = tk.Text(area, state="normal", width=1, height=1, wrap="word",
                                  font=("Consolas", 10), bg=CONSOLE, fg="#EDF6F5",
                                  relief="flat", highlightthickness=0, padx=6, pady=6,
                                  insertbackground="white", selectbackground=TEAL,
                                  selectforeground="white")
        scroll = ctk.CTkScrollbar(area, command=self.script_box.yview, fg_color=CONSOLE,
                                  button_color="#48646B", button_hover_color="#6A858A", width=10)
        scroll.pack(side="right", fill="y")
        self.script_box.configure(yscrollcommand=scroll.set)
        self.script_box.pack(fill="both", expand=True)
        if self.script_text:
            self.script_box.insert("1.0", self.script_text)
        else:
            self.script_box.insert("1.0", f"Chưa đọc được {os.path.join('scripts', 'dan_vao_console.js')}.\n"
                                          f"{self.script_error or ''}")
        self.script_box.configure(state="disabled")

    def _copy_script(self):
        if not self.script_text:
            self.script_status.configure(text="Chưa có nội dung script để sao chép.", text_color="#A03936")
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.script_text)
            self.root.update_idletasks()
        except tk.TclError as exc:
            self.script_status.configure(text=f"Chưa sao chép được: {exc}", text_color="#A03936")
            return
        self.copy_script_btn.configure(text="Đã sao chép ✓")
        self.script_status.configure(text="Đã sao chép toàn bộ script vào bộ nhớ tạm.", text_color=TEAL)
        self.log("Đã sao chép script dan_vao_console.js.", "success")
        if self._copy_reset_job is not None:
            self.root.after_cancel(self._copy_reset_job)
        self._copy_reset_job = self.root.after(2000, self._reset_copy_script)

    def _reset_copy_script(self):
        self._copy_reset_job = None
        self.copy_script_btn.configure(text="Sao chép script")
        self.script_status.configure(text=self.script_summary, text_color=MUTED)

    def _sync_watch(self, event=None):
        self.watch_title.configure(text=f"Danh sách canh ({len(self.watch_pairs)})")
        editable = not self.transfer_busy and not self.is_running
        self.remove_watch_btn.configure(state="normal" if editable and self.watch_tree.selection() else "disabled")
        if self.watch_stop is None:
            self.watch_btn.configure(state="normal" if editable and self.watch_pairs else "disabled")

    def _queue_pair(self, source, target):
        self.watch_pairs[source.code] = (source, target)
        self.watch_tree.insert("", "end", iid=source.code, values=(source.code, target, "Chờ bắt đầu"))
        self._sync_watch()

    def _add_watch(self):
        target = self.destination.get()
        if self.transfer_busy or not self.transfer_data or not target:
            return
        if self.source.code in self.watch_pairs:
            self.transfer_note.configure(text="Lớp này đã có trong danh sách. Bỏ mục cũ để đổi lớp đích.")
            return
        self._queue_pair(self.source, target)
        self.watch_tree.see(self.source.code)
        self.add_watch_btn.configure(state="disabled")
        self.transfer_note.configure(text=f"Đã thêm {self.source.code} → {target}.")

    def _remove_watch(self):
        if self.transfer_busy:
            return
        for code in self.watch_tree.selection():
            del self.watch_pairs[code]
            self.watch_tree.delete(code)
        self._sync_watch()
        self._check_choice()

    def _watch_update(self, source, status, verified):
        code = source.code
        if code not in self.watch_pairs:
            return
        target = self.watch_pairs[code][1]
        if verified:
            self.log(f"Đã xác minh chuyển từ {code} sang {target}.", "success")
            del self.watch_pairs[code]
            self.watch_tree.delete(code)
            self._sync_watch()
        elif self.watch_tree.set(code, "status") != status:
            self.watch_tree.set(code, "status", "Xem nhật ký" if "\n" in status else status)
            if status not in ("Đang chuyển", "Đang xác minh", "Đang chờ chỗ"):
                self.log(f"{code} → {target} · {status}", "warn")

    def _sync_header(self, event=None):
        if self.is_running:
            return
        if self.load_stop is not None:
            self.btn_action.configure(text="Dừng tải", command=self._stop_load, state="normal")
            return
        if self.tabs.select() == str(self.script_tab):
            self.btn_action.configure(text="Sao chép script", command=self._copy_script,
                                      state="normal" if self.script_text else "disabled")
            return
        transfer_active = self.tabs.select() == str(self.transfer_tab)
        self.btn_action.configure(text="Tải lớp đã đăng ký" if transfer_active else "Bắt đầu đăng ký",
                                  command=self._load_transfer if transfer_active else self.toggle_sniper,
                                  state="disabled" if self.transfer_busy else "normal")

    def _settings_changed(self, *_):
        self._reset_transfer()
        if self.catalog_job is not None:
            self.catalog_job.cancel()
            self.catalog_job = None
        self.catalog.clear()
        self.catalog_status = "Chưa tải tên môn"
        for target in self.targets:
            target.pop("ten_mon_full", None)
        self._show_names()

    def _reset_transfer(self, *_):
        self.transfer_data = None
        self.enrolled.delete(*self.enrolled.get_children())
        self.term_label.configure(text=f"Năm học {self.nam_hoc_var.get()}   ·   Học kỳ {self.hoc_ky_var.get()}"
                                       f"   ·   Mã cấu hình {self.config_id_var.get()}")
        self.transfer_empty.configure(text="Bấm “Tải lớp đã đăng ký” để xem các môn đang giữ.")
        self.transfer_empty.place(relx=0.5, rely=0.55, anchor="center")
        self._show_choices()
        self._sync_watch()

    def _show_choices(self, event=None):
        if self.watch_stop is not None:
            return
        self.destination.set("")
        self.destination.configure(state="disabled", values=())
        self.submit_btn.configure(state="disabled")
        self.add_watch_btn.configure(state="disabled")
        self.transfer_note.configure(text="Chọn một học phần trong bảng để xem các lớp cùng môn."
                                     if self.transfer_data else "", text_color=MUTED)
        selected = self.enrolled.selection()
        if not selected or not self.transfer_data or self.transfer_busy:
            return
        self.source = self.sections[selected[0]]
        try:
            self.options = transfer.alternatives(self.transfer_data, self.source)
        except transfer.TransferError as exc:
            self.transfer_note.configure(text=str(exc))
            return
        if not self.options:
            self.transfer_note.configure(text="Không tìm thấy lớp khác cho môn này trong dữ liệu của trường.")
            return
        self.destination.configure(state="readonly", values=sorted(self.options))
        self.transfer_note.configure(text="Chọn mã lớp mới để kiểm tra sĩ số và trùng lịch.")

    def _check_choice(self, event=None):
        if self.watch_stop is not None:
            return
        self.submit_btn.configure(state="disabled")
        self.add_watch_btn.configure(state="disabled")
        target = self.destination.get()
        if not target or not self.transfer_data or self.transfer_busy:
            return
        row = self.options[target]
        try:
            available = transfer.validate(self.transfer_data, self.source, target, allow_full=True)
            if self.is_conflict(target, self.transfer_data, exclude=self.source.code):
                raise transfer.TransferError("Lớp mới trùng lịch với một học phần khác.")
        except (transfer.TransferError, ValueError, TypeError) as exc:
            self.transfer_note.configure(text=str(exc), text_color="#A03936")
            return
        details = f"{self.source.code} → {target}   ·   Sĩ số {row['siSo']}/{row['soLuongDuKien']}"
        if not available:
            details += "   ·   Đã đầy"
        if row.get("thu") and row.get("tiet"):
            details += f"\nThứ {row['thu']} · Tiết {row['tiet']}"
        self.transfer_note.configure(text=details, text_color=TEAL)
        if not self.is_running:
            if self.source.code not in self.watch_pairs:
                self.add_watch_btn.configure(state="normal")
            if available:
                self.submit_btn.configure(state="normal")

    def _load_transfer(self):
        if not all(v.get().strip() for v in (self.cookie_var, self.config_id_var, self.nam_hoc_var, self.hoc_ky_var)):
            self.tabs.select(self.settings)
            messagebox.showwarning("Thiếu thiết lập", "Điền cookie, mã cấu hình, năm học và học kỳ.", parent=self.root)
            return
        self._run_transfer()

    def _confirm_transfer(self):
        target = self.destination.get()
        if not target or self.transfer_busy or self.is_running or not self.transfer_data:
            return
        source = self.source
        if messagebox.askyesno("Xác nhận chuyển lớp",
                               f"{source.name}\n\nĐăng ký {target} thay cho {source.code}?",
                               parent=self.root, default="no"):
            self._run_transfer(source, target)

    def _confirm_watch(self):
        if not self.watch_pairs or self.transfer_busy or self.is_running:
            return
        if not all(v.get().strip() for v in (self.cookie_var, self.config_id_var, self.nam_hoc_var, self.hoc_ky_var)):
            self.tabs.select(self.settings)
            messagebox.showwarning("Thiếu thiết lập", "Điền cookie, mã cấu hình, năm học và học kỳ.", parent=self.root)
            return
        delay = self._read_delay()
        if delay is None:
            return
        summary = "\n".join(f"{code} → {target}" for code, (_, target) in self.watch_pairs.items())
        interval = max(1.0, delay)
        if messagebox.askyesno(
            "Canh chuyển lớp",
            f"{summary}\n\n"
            f"Kiểm tra mỗi {interval:g} giây và tự chuyển ngay khi có chỗ. "
            "Nếu cổng trường quá tải, ứng dụng sẽ đợi rồi thử lại.\n\nBắt đầu canh?",
            parent=self.root, default="no",
        ):
            self._run_transfer(interval=interval)

    def _stop_load(self):
        if self.load_stop is not None:
            self.load_stop.set()
            self.btn_action.configure(text="Đang dừng…", state="disabled")
            self.transfer_note.configure(text="Đang dừng tải danh sách…")

    def _stop_watch(self):
        if self.watch_stop is not None:
            self.watch_stop.set()
            self.watch_btn.configure(text="Đang dừng…", state="disabled")
            self.transfer_note.configure(text="Đang chờ yêu cầu hiện tại kết thúc…")

    def _run_transfer(self, source=None, target=None, interval=None):
        if self.is_running or self.transfer_busy:
            return
        if self.registration_thread and self.registration_thread.is_alive():
            self.log("Đợi phiên đăng ký trước dừng hẳn rồi tải lại.", "warn")
            return
        config = self._request_config()
        self.transfer_busy = True
        loading = self.load_stop = threading.Event() if source is None and interval is None else None
        self._reset_transfer()
        self._sync_header()
        self.tabs.tab(0, state="disabled")
        self.tabs.tab(self.settings, state="disabled")
        pair = f"{source.code} → {target}" if source else ""
        action = f"Đang kiểm tra {pair}…" if source else "Đang tải lớp đã đăng ký…"
        stop = None
        progress = SimpleQueue()
        if interval is not None:
            config["DELAY"] = interval
            stop = self.watch_stop = threading.Event()
            pairs = list(self.watch_pairs.values())
            for item, _ in pairs:
                self.watch_tree.set(item.code, "status", "Đang kiểm tra")
            action = f"Đang canh {len(pairs)} lớp"
            self.watch_btn.configure(text="Dừng canh", command=self._stop_watch, state="normal",
                                     fg_color="#A03936", hover_color="#822523")
        self.transfer_empty.configure(text=action)
        self.status_label.configure(text="●  Đang canh" if stop else "●  Đang xử lý")
        self.info_text.configure(text=action)
        self.log(action, "request")

        def report(message, delay):
            progress.put((None, message, time.monotonic() + delay))

        def update(item, status, verified):
            progress.put((item, status, verified))

        def work():
            with transfer.session_for(config) as session:
                if stop:
                    return transfer.watch_transfers(session, config, pairs, self.is_conflict, stop, report, update)
                if source:
                    return transfer.submit_transfer(session, config, source, target, self.is_conflict)
                return transfer.load_enrolled(session, config, loading, report)

        future = self.transfer_worker.submit(work)
        previous = ""
        deadline = 0
        displayed = ""

        def finish():
            nonlocal previous, deadline, displayed
            done = future.done()
            if stop or loading:
                while not progress.empty():
                    item, message, value = progress.get()
                    if item is not None:
                        self._watch_update(item, message, value)
                        continue
                    deadline = value
                    if message != previous:
                        self.log(message, "warn" if "quá tải" in message else "info")
                        previous = message
                seconds = math.ceil(deadline - time.monotonic())
                note = previous + (f" Thử lại sau {seconds} giây." if seconds > 0 else "")
                if note != displayed and not (stop or loading).is_set():
                    self.transfer_note.configure(text=note)
                    displayed = note
            if not done:
                self.root.after(80, finish)
                return
            self.transfer_busy = False
            self.load_stop = None
            if loading:
                self.transfer_note.configure(text="")
            if stop:
                self.watch_stop = None
                self.watch_btn.configure(text="Bắt đầu canh", command=self._confirm_watch, state="disabled",
                                         fg_color=TEAL, hover_color=TEAL_HOVER)
                for code in self.watch_pairs:
                    if self.watch_tree.set(code, "status") in ("Đang chuyển", "Đang xác minh", "Đang chờ chỗ",
                                                               "Đang kiểm tra", "Vừa hết chỗ"):
                        self.watch_tree.set(code, "status", "Đã dừng")
                self._reset_transfer()
            self._sync_watch()
            self.tabs.tab(0, state="normal")
            self.tabs.tab(self.settings, state="normal")
            self._sync_header()
            self.status_label.configure(text="●  Đang chờ")
            self.info_text.configure(text="Chuyển lớp · " + datetime.now().strftime("%H:%M:%S"))
            try:
                self.transfer_data = future.result()
                if self.transfer_data is None:
                    if loading:
                        self.transfer_empty.configure(text="Đã dừng tải danh sách lớp.")
                        self.log("Đã dừng tải danh sách lớp.", "info")
                        return
                    self.log("Đã dừng canh. Tải lại danh sách để xem lớp đang giữ.", "info")
                    return
                self.sections = transfer.registered(self.transfer_data)
            except Exception as exc:
                error = transfer.error_message(exc)
                self.transfer_empty.configure(text="Cổng trường đang giới hạn lượt truy cập."
                                              if isinstance(exc, transfer.Busy) else "Chưa tải được danh sách lớp.")
                note = error if len(error) <= 150 else error[:115] + "… Xem nhật ký để biết chi tiết."
                self.transfer_note.configure(text=note, text_color="#A03936")
                self.log(f"{pair} · {error}" if pair else error, "warn")
                return
            if self.sections:
                self.transfer_empty.place_forget()
            else:
                self.transfer_empty.configure(text="Chưa có lớp đã đăng ký trong đợt này.")
            self.catalog.update(transfer.course_catalog(self.transfer_data))
            self._show_names()
            for i, section in enumerate(self.sections.values()):
                self.enrolled.insert("", "end", iid=section.code, values=(section.code, section.name),
                                     tags=("odd",) if i % 2 else ())
            manual_queued = source and self.watch_pairs.get(source.code) == (source, target)
            for item, dest in list(self.watch_pairs.values()):
                if dest in self.sections and item.code not in self.sections:
                    self._watch_update(item, "Đã chuyển", True)
            if stop:
                self.log(f"Đã dừng canh. Còn {len(self.watch_pairs)} mục trong danh sách.", "info")
            elif source:
                if not manual_queued:
                    self.log(f"Đã xác minh chuyển từ {source.code} sang {target}.", "success")
                self.enrolled.selection_set(target)
                self.enrolled.see(target)
            else:
                self.log(f"Đã tải {len(self.sections)} lớp đã đăng ký.", "info")

        self.root.after(80, finish)

    def _build_settings(self, parent):
        panel = ctk.CTkFrame(parent, fg_color="transparent")
        panel.pack(fill="both", expand=True, padx=18, pady=16)
        label(panel, "Phiên đăng nhập", 21, bold=True).pack(anchor="w")
        label(panel, "Cookie phiên đăng nhập", color=MUTED).pack(anchor="w", pady=(14, 3))
        auth = ctk.CTkFrame(panel, fg_color="transparent")
        auth.pack(fill="x")
        self.cookie_entry = ctk.CTkEntry(auth, textvariable=self.cookie_var, show="*", width=80,
                                         height=35, fg_color=SURFACE, border_color=LINE,
                                         border_width=1, text_color=INK)
        self.cookie_entry.pack(side="left", fill="x", expand=True)
        self.btn_toggle_eye = button(auth, "Hiện", self._toggle_cookie_visibility, width=58)
        self.btn_toggle_eye.pack(side="left", padx=6)
        button(auth, "Sao chép", self._copy_cookie, width=76).pack(side="left")

        label(panel, "Cấu hình đăng ký", 17, bold=True).pack(anchor="w", pady=(24, 10))
        form = ctk.CTkFrame(panel, fg_color="transparent")
        form.pack(fill="x")
        form.columnconfigure((0, 1), weight=1, uniform="config")
        self.config_id_entry = field(form, "Mã cấu hình", 0, 0, self.config_id_var)
        self.nam_hoc_entry = field(form, "Năm học", 0, 1, self.nam_hoc_var)
        self.hoc_ky_entry = field(form, "Học kỳ", 1, 0, self.hoc_ky_var)
        self.delay_entry = field(form, "Khoảng nghỉ (giây)", 1, 1, self.delay_var)

    def _toggle_cookie_visibility(self):
        self.cookie_visible = not self.cookie_visible
        self.cookie_entry.configure(show="" if self.cookie_visible else "*")
        self.btn_toggle_eye.configure(text="Ẩn" if self.cookie_visible else "Hiện")

    def _copy_cookie(self):
        if self.cookie_var.get():
            self.root.clipboard_clear()
            self.root.clipboard_append(self.cookie_var.get())
            self.log("Đã sao chép cookie.", "INFO")

    def _build_log(self, parent):
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=14, pady=(14, 0))
        label(hdr, "Nhật ký hoạt động", 18, "white", True).pack(side="left")
        self.clear_btn = ctk.CTkButton(hdr, text="Xóa", command=self._clear_log, width=48, height=28,
                                       fg_color="#284750", hover_color="#375A62", text_color="white",
                                       font=ctk.CTkFont("Segoe UI", 12))
        self.clear_btn.pack(side="right")
        self.info_text = label(parent, "Chưa bắt đầu phiên đăng ký", 12, "#B6CED0")
        self.info_text.pack(fill="x", padx=14, pady=(3, 12))
        ctk.CTkFrame(parent, fg_color="#39545C", height=1).pack(fill="x", padx=14)
        area = tk.Frame(parent, bg=CONSOLE)
        area.pack(fill="both", expand=True, padx=10, pady=10)
        self.log_area = tk.Text(area, state="disabled", width=1, height=1, wrap="word",
                                font=("Segoe UI", 10), bg=CONSOLE, fg="white", relief="flat",
                                highlightthickness=0, padx=4, pady=4, selectbackground=TEAL)
        scroll = ctk.CTkScrollbar(area, command=self.log_area.yview, fg_color=CONSOLE,
                                  button_color="#48646B", button_hover_color="#6A858A", width=10)
        scroll.pack(side="right", fill="y")
        self.log_area.configure(yscrollcommand=scroll.set)
        self.log_area.pack(fill="both", expand=True)
        self.log_area.tag_configure("timestamp", foreground="#ACC4C8", font=("Consolas", 9))
        for kind, color in (("info", "#C6E1E1"), ("success", SUCCESS), ("error", "#FFB3AC"),
                            ("warn", "#FFDB94"), ("request", "#ACD3FF")):
            self.log_area.tag_configure(kind, foreground=color, font=("Segoe UI", 9, "bold"))
        self.log_area.tag_configure("body", foreground="#EDF6F5", spacing3=9)
        self.log_empty = label(area, "Chưa có hoạt động", 13, "#B6CED0", fg_color=CONSOLE)
        self.log_empty.place(x=4, y=4)

    def _sync_delete(self, event=None):
        enabled = self.tree.selection() and not self.is_running
        self.del_btn.configure(state="normal" if enabled else "disabled")
        can_load = self.targets and not self.is_running and self.catalog_job is None
        self.reload_names_btn.configure(state="normal" if can_load else "disabled")

    def _update_ui_state(self, running: bool):
        self.status_label.configure(text="●  Đang đăng ký" if running else "●  Đang chờ",
                                    text_color=SUCCESS if running else "#C5DBDF")
        self.btn_action.configure(text="Dừng đăng ký" if running else "Bắt đầu đăng ký",
                                  fg_color="#FFDAD3" if running else "#A8EDCE",
                                  hover_color="#FFE7E2" if running else "#C1F4DF")
        if not running:
            self.info_text.configure(text="Đã dừng phiên đăng ký")
            self._show_names()
        state = "disabled" if running else "normal"
        for entry in (self.config_id_entry, self.nam_hoc_entry, self.hoc_ky_entry, self.delay_entry,
                      self.cookie_entry, self.t_class_id, self.t_subject_id):
            entry.configure(state=state)
        self.add_btn.configure(state=state)
        self.tabs.tab(self.transfer_tab, state=state)
        self._sync_header()
        self._sync_watch()
        self._sync_delete()

    def log(self, msg, type="INFO"):
        labels = {"info": "Thông tin", "success": "Thành công", "error": "Lỗi",
                  "warn": "Cảnh báo", "request": "Yêu cầu"}
        tag = type.lower()
        if tag == "warning":
            tag = "warn"
        if tag not in labels:
            tag = "info"
        self.log_empty.place_forget()
        self.log_area.configure(state="normal")
        self.log_area.insert("end", datetime.now().strftime("%H:%M:%S  "), "timestamp")
        self.log_area.insert("end", labels[tag] + "\n", tag)
        self.log_area.insert("end", str(msg) + "\n", "body")
        self.log_area.see("end")
        self.log_area.configure(state="disabled")

    def _clear_log(self):
        self.log_area.configure(state="normal")
        self.log_area.delete("1.0", "end")
        self.log_area.configure(state="disabled")
        self.log_empty.place(x=4, y=4)

    def add_target(self):
        if self.is_running:
            return
        class_id = self.t_class_id.get().strip().upper()
        subject_id = self.t_subject_id.get().strip().upper()

        if not subject_id:
            messagebox.showwarning("Thiếu mã môn", "Nhập mã môn để thêm học phần.", parent=self.root)
            self.t_subject_id.focus_set()
            return

        self.targets.append({"ma_mon": subject_id, "ma_lop_hp": class_id})
        self._refresh_tree()
        for e in (self.t_class_id, self.t_subject_id):
            e.delete(0, tk.END)
        self.tree.see(self.tree.get_children()[-1])
        self.t_subject_id.focus_set()
        if subject_id in self.catalog:
            self._show_names()
        else:
            self._lookup_names()

    def _show_names(self):
        for item, target in zip(self.tree.get_children(), self.targets):
            name = self.catalog.get(target["ma_mon"])
            if name:
                target["ten_mon_full"] = name
            self.tree.set(item, "full_name", target.get("ten_mon_full") or self.catalog_status)
        self._sync_delete()

    def _lookup_names(self):
        if self.is_running or not self.targets or self.catalog_job is not None:
            return
        config = self._request_config()
        if not all(config.values()):
            self.catalog_status = "Thiếu thiết lập"
            self.log("Điền cookie và thông tin đợt đăng ký trong Thiết lập, sau đó bấm Tải lại tên.", "warn")
            self._show_names()
            return
        self.catalog_status = "Đang tải tên môn…"
        job = self.catalog_job = self.transfer_worker.submit(transfer.fetch_catalog, config)
        self._show_names()

        def finish():
            if self.catalog_job is not job:
                return
            if not job.done():
                self.root.after(80, finish)
                return
            self.catalog_job = None
            try:
                names = job.result()
            except Exception as exc:
                self.catalog_status = "Trường đang quá tải" if isinstance(exc, transfer.Busy) else "Chưa tải được tên"
                self.log(f"Tra tên môn · {transfer.error_message(exc)}", "warn")
            else:
                self.catalog.update(names)
                self.catalog_status = "Không tìm thấy trong đợt này"
            if not self.is_running:
                self._show_names()

        self.root.after(80, finish)

    def remove_target(self):
        selected = self.tree.selection()
        if self.is_running or not selected:
            return
        if not messagebox.askyesno("Xác nhận", "Xóa các môn đã chọn?"):
            return
        all_items = self.tree.get_children()
        indices = sorted([all_items.index(s) for s in selected], reverse=True)
        for idx in indices:
            if 0 <= idx < len(self.targets):
                self.targets.pop(idx)
        self._refresh_tree()

    def _refresh_tree(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i, t in enumerate(self.targets):
            tag = "odd" if i % 2 else "even"
            self.tree.insert("", "end", tags=(tag,),
                             values=(t["ma_mon"], t.get("ten_mon_full") or self.catalog_status,
                                     t["ma_lop_hp"] or "Bất kỳ"))
        self.count_label.configure(text=f"  {len(self.targets)} môn  ")
        if self.targets:
            self.table_empty.place_forget()
        else:
            self.table_empty.place(relx=0.5, rely=0.55, anchor="center")
        self._sync_delete()

    # ══════════════════════════════════════════════════════════════════════════
    # Settings persistence
    # ══════════════════════════════════════════════════════════════════════════

    def load_settings(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.cookie_var.set(data.get("cookie", ""))
                self.config_id_var.set(data.get("config_id", "1706"))
                self.nam_hoc_var.set(data.get("nam_hoc", "2025 - 2026"))
                self.hoc_ky_var.set(data.get("hoc_ky", "2"))
                self.delay_var.set(data.get("delay", 1.0))
                self.targets = [
                    {"ma_mon": item["ma_mon"].strip().upper(),
                     "ma_lop_hp": (item.get("ma_lop_hp") or "").strip().upper()}
                    for item in data.get("targets", []) if item.get("ma_mon")
                ]
                self.watch_pairs.clear()
                self.watch_tree.delete(*self.watch_tree.get_children())
                for entry in data.get("transfer_queue") or []:
                    if not isinstance(entry, dict):
                        continue
                    code, target, subject = (str(entry.get(k) or "").strip()
                                             for k in ("source", "target", "subject"))
                    name = transfer.course_name(entry.get("name"))
                    key = transfer.course_key(code)
                    if (subject and name and key and key == transfer.course_key(target)
                            and code != target and code not in self.watch_pairs):
                        self._queue_pair(transfer.Section(code, subject, name), target)
                self._sync_watch()
                self.log("Đã tải cấu hình đã lưu.", "success")
            except Exception as e:
                self.log(f"Lỗi tải cấu hình: {e}", "error")
        self._refresh_tree()

    def _read_delay(self):
        try:
            value = float(self.delay_var.get().strip().replace(",", "."))
            if math.isfinite(value) and value >= 0:
                return value
        except ValueError:
            pass
        self.tabs.select(self.settings)
        messagebox.showwarning("Khoảng nghỉ chưa hợp lệ", "Nhập số giây lớn hơn hoặc bằng 0.", parent=self.root)
        self.delay_entry.focus_set()
        return None

    def save_settings(self):
        delay = self._read_delay()
        if delay is None:
            return False
        data = {
            "cookie":    self.cookie_var.get(),
            "config_id": self.config_id_var.get(),
            "nam_hoc":   self.nam_hoc_var.get(),
            "hoc_ky":    self.hoc_ky_var.get(),
            "delay":     delay,
            "targets":   [{"ma_mon": t["ma_mon"], "ma_lop_hp": t["ma_lop_hp"]} for t in self.targets],
            "transfer_queue": [
                {"source": item.code, "target": dest, "subject": item.subject, "name": item.name}
                for item, dest in self.watch_pairs.values()
            ],
        }
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            return messagebox.askyesno("Không lưu được thiết lập", f"{e}\n\nĐóng ứng dụng mà không lưu?", parent=self.root)

    def on_closing(self):
        if self.load_stop is not None:
            self._stop_load()
            self._close_after_watch()
            return
        if self.watch_stop is not None:
            if messagebox.askokcancel("Đang canh chuyển lớp", "Dừng canh và đóng ứng dụng?", parent=self.root):
                self._stop_watch()
                self._close_after_watch()
            return
        if self.transfer_busy:
            messagebox.showinfo("Đang xử lý", "Vui lòng chờ thao tác chuyển lớp hoàn tất.", parent=self.root)
            return
        if self.is_running:
            if not messagebox.askokcancel("Đang chạy", "Tool đang chạy. Bạn có chắc muốn tắt không?"):
                return
        if self.save_settings():
            self.transfer_worker.shutdown(wait=False)
            self.root.destroy()

    def _close_after_watch(self):
        if self.transfer_busy:
            self.root.after(100, self._close_after_watch)
        else:
            self.on_closing()

    # ══════════════════════════════════════════════════════════════════════════
    # Thread control
    # ══════════════════════════════════════════════════════════════════════════

    def toggle_sniper(self):
        if self.is_running:
            self.stop_thread()
        else:
            self.start_thread()

    def start_thread(self):
        if self.is_running or self.transfer_busy:
            return
        if not self.targets:
            self.tabs.select(0)
            messagebox.showwarning("Danh sách trống", "Thêm ít nhất một học phần để bắt đầu.", parent=self.root)
            self.t_subject_id.focus_set()
            return
        if not self.cookie_var.get().strip():
            self.tabs.select(self.settings)
            messagebox.showwarning("Thiếu cookie", "Nhập cookie phiên đăng nhập để bắt đầu.", parent=self.root)
            self.cookie_entry.focus_set()
            return
        delay = self._read_delay()
        if delay is None:
            return
        self._reset_transfer()
        self.is_running = True
        self._update_ui_state(True)
        self.info_text.configure(text=f"Khoảng nghỉ {delay:g} giây")

        config = self._request_config()
        config["DELAY"] = delay
        self.registration_thread = threading.Thread(target=self.run_sniper, args=(config,), daemon=True)
        self.registration_thread.start()

    def _request_config(self):
        return {
            "COOKIE":       self.cookie_var.get().strip(),
            "CONFIG_ID":    self.config_id_var.get().strip(),
            "NAM_HOC":      self.nam_hoc_var.get().strip(),
            "HOC_KY":       self.hoc_ky_var.get().strip(),
            "URL_GET_DATA": "https://hcmussh.edu.vn/api/dkmh/hoc-phan/get-data",
            "URL_REGISTER": "https://hcmussh.edu.vn/api/dkmh/dang-ky-hoc-phan",
        }

    def stop_thread(self):
        self.is_running = False
        self._update_ui_state(False)
        self.log("Đang dừng tool...", "warn")

    # ══════════════════════════════════════════════════════════════════════════
    # Registration
    # ══════════════════════════════════════════════════════════════════════════

    def run_sniper(self, config):
        self.log("Bắt đầu chạy tool...", "INFO")

        with transfer.session_for(config) as session:
            self._registration_loop(session, config)

    def _registration_loop(self, session, config):
        missing_names = set()
        while self.is_running and self.targets:
            try:
                self.log("Đang lấy dữ liệu các lớp...", "REQUEST")
                response = transfer.fetch_data(session, config)

                if response.status_code != 200:
                    self.log(f"Lỗi lấy dữ liệu: {response.status_code}", "ERROR")
                    time.sleep(config["DELAY"])
                    continue

                self.info_text.configure(text=f"{len(self.targets)} môn · Cập nhật lúc {datetime.now().strftime('%H:%M:%S')}")

                try:
                    try:
                        json_data = response.json()
                    except Exception:
                        self.log("Không thể kết nối hoặc Session Cookie không hợp lệ. Vui lòng kiểm tra lại.", "WARNING")
                        time.sleep(config["DELAY"])
                        continue

                    for i in range(len(self.targets) - 1, -1, -1):
                        if not self.is_running:
                            break
                        target = self.targets[i]
                        subject = target["ma_mon"]
                        name, open_classes = transfer.registration_options(json_data, subject, target["ma_lop_hp"])
                        if name and name != target.get("ten_mon_full"):
                            target["ten_mon_full"] = name
                            self.root.after(0, self._refresh_tree)
                        if name:
                            missing_names.discard(subject)
                        for cls in open_classes:
                            code = transfer.section_code(cls)
                            if self.is_conflict(code, json_data):
                                self.log(f"{code} trùng lịch. Đang tìm lớp khác.", "WARNING")
                                continue
                            full_name = transfer.course_name(cls.get("tenMonHoc")) or name or target.get("ten_mon_full")
                            if not full_name:
                                if subject not in missing_names:
                                    self.log(f"{subject} còn chỗ nhưng trường chưa trả tên môn. "
                                             "Sẽ kiểm tra lại ở lượt sau.", "WARNING")
                                    missing_names.add(subject)
                                continue
                            if not self.is_running:
                                break
                            if self.fire_registration(session, config, subject, code, full_name):
                                self.targets.pop(i)
                                self.root.after(0, self._refresh_tree)
                                break

                except Exception as e:
                    self.log(f"Lỗi xử lý danh sách lớp: {e}", "ERROR")

            except Exception as e:
                self.log(transfer.error_message(e), "ERROR")

            time.sleep(config["DELAY"])

        if not self.targets:
            self.log("ĐÃ SĂN HẾT MÔN! STOP.", "SUCCESS")
            self.root.after(0, self.stop_thread)
        elif not self.is_running:
            self.log("Đã dừng theo yêu cầu.", "INFO")

    def is_conflict(self, target_class_id, json_data, exclude=None):
        registered_classes = json_data.get("hocPhanDangKy", [])
        if not registered_classes:
            return False
        all_weeks = json_data.get("listDataTuanHoc", [])
        if not all_weeks:
            return False

        registered_ids = {
            code for row in registered_classes if transfer.section_code(row) != exclude
            for code in (row.get("maHocPhan"), row.get("maLopHocPhan")) if code
        }

        if target_class_id in registered_ids:
            return True

        target_weeks = [w for w in all_weeks if transfer.section_code(w) == target_class_id and not w.get("isNgayLe")]
        registered_weeks = [w for w in all_weeks if transfer.section_code(w) in registered_ids and not w.get("isNgayLe")]

        for t_week in target_weeks:
            t_start, t_end = t_week.get("ngayBatDau", 0), t_week.get("ngayKetThuc", 0)
            for r_week in registered_weeks:
                r_start, r_end = r_week.get("ngayBatDau", 0), r_week.get("ngayKetThuc", 0)
                if t_start < r_end and t_end > r_start:
                    return True
        return False

    def fire_registration(self, session, config, subject, found_class_id, full_name):
        payload = {
            "hocPhan":                        found_class_id,
            **transfer.course_filters(config, subject, full_name),
            "filter[rotMon]":                 "5",
        }
        ts = int(time.time() * 1000)
        try:
            self.log(f"Đang đăng ký {found_class_id} · {full_name}", "REQUEST")
            res = session.post(f"{config['URL_REGISTER']}?t={ts}", data=payload, timeout=5)
            if res.status_code == 200:
                if "maLoaiDky" in res.text:
                    self.log(f"✅ ĐĂNG KÝ THÀNH CÔNG: {found_class_id}", "SUCCESS")
                    return True
                elif "message" in res.text:
                    try:
                        msg = res.json().get("message", res.text)
                        self.log(f"Server báo: {msg}", "WARNING")
                    except Exception:
                        self.log(f"Phản hồi lạ: {res.text}", "WARNING")
                else:
                    self.log(f"Phản hồi lạ: {res.text}", "WARNING")
            else:
                self.log(f"Đăng ký thất bại (HTTP {res.status_code})", "ERROR")
        except Exception as e:
            self.log(transfer.error_message(e), "ERROR")
        return False


if __name__ == "__main__":
    app = ctk.CTk()
    SniperApp(app)
    app.mainloop()
