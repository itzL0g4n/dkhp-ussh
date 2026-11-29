import customtkinter as ctk
from tkinter import messagebox
import threading
import time
import requests
import urllib3
from datetime import datetime
import json
import math
import os
import sys
import tkinter as tk
from tkinter import ttk

# Disable warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

CONFIG_FILE = "sniper_config.json"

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

        self._setup_ttk_styles()
        self._build_header()
        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=16)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=2, uniform="workspace")
        body.columnconfigure(1, weight=1, uniform="workspace")

        self.tabs = ttk.Notebook(body, style="Workspace.TNotebook")
        self.tabs.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        courses = ctk.CTkFrame(self.tabs, fg_color=SURFACE, corner_radius=0)
        self.settings = ctk.CTkFrame(self.tabs, fg_color=SURFACE, corner_radius=0)
        self.tabs.add(courses, text="Học phần")
        self.tabs.add(self.settings, text="Thiết lập")
        self.tabs.enable_traversal()
        self._build_targets(courses)
        self._build_settings(self.settings)

        journal = ctk.CTkFrame(body, fg_color=CONSOLE, corner_radius=10)
        journal.grid(row=0, column=1, sticky="nsew")
        self._build_log(journal)
        self.load_settings()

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

        table = ctk.CTkFrame(panel, fg_color=SURFACE, border_width=1, border_color=LINE, corner_radius=0)
        table.pack(fill="both", expand=True, pady=(0, 14))
        columns = (("subject_id", "Mã môn", 90), ("name", "Tên gợi nhớ", 125),
                   ("class_id", "Mã lớp HP", 130), ("full_name", "Tên môn đầy đủ", 165))
        self.tree = ttk.Treeview(table, columns=[col for col, _, _ in columns], height=3,
                                 show="headings", style="Courses.Treeview", selectmode="extended")
        for col, title, width in columns:
            self.tree.heading(col, text=title, anchor="w")
            self.tree.column(col, width=width, minwidth=55, anchor="w")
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
        self.t_class_id = field(form, "Mã lớp học phần", 0, 1, placeholder="Để trống để chọn bất kỳ lớp nào")
        self.t_name = field(form, "Tên gợi nhớ", 1, 0, placeholder="VD: Văn học VN")
        self.t_full_name = field(form, "Tên môn đầy đủ", 1, 1, placeholder="VD: Tổng quan văn học VN")
        for entry in (self.t_subject_id, self.t_class_id, self.t_name, self.t_full_name):
            entry.bind("<Return>", lambda _: self.add_target(), add="+")
        self.add_btn = button(panel, "+  Thêm học phần", self.add_target, primary=True, width=144)
        self.add_btn.pack(anchor="e")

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

    def _update_ui_state(self, running: bool):
        self.status_label.configure(text="●  Đang đăng ký" if running else "●  Đang chờ",
                                    text_color=SUCCESS if running else "#C5DBDF")
        self.btn_action.configure(text="Dừng đăng ký" if running else "Bắt đầu đăng ký",
                                  fg_color="#FFDAD3" if running else "#A8EDCE",
                                  hover_color="#FFE7E2" if running else "#C1F4DF")
        if not running:
            self.info_text.configure(text="Đã dừng phiên đăng ký")
        state = "disabled" if running else "normal"
        for entry in (self.config_id_entry, self.nam_hoc_entry, self.hoc_ky_entry, self.delay_entry,
                      self.cookie_entry, self.t_name, self.t_class_id, self.t_subject_id, self.t_full_name):
            entry.configure(state=state)
        self.add_btn.configure(state=state)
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
        name       = self.t_name.get().strip()
        class_id   = self.t_class_id.get().strip()
        subject_id = self.t_subject_id.get().strip()
        full_name  = self.t_full_name.get().strip()

        if not subject_id:
            messagebox.showwarning("Thiếu mã môn", "Nhập mã môn để thêm học phần.", parent=self.root)
            self.t_subject_id.focus_set()
            return

        self.targets.append({
            "ten_goi_nho": name,
            "ma_lop_hp":   class_id,
            "ma_mon":      subject_id,
            "ten_mon_full": full_name
        })
        self._refresh_tree()
        for e in (self.t_name, self.t_class_id, self.t_subject_id, self.t_full_name):
            e.delete(0, tk.END)
        self.tree.see(self.tree.get_children()[-1])
        self.t_subject_id.focus_set()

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
                             values=(t["ma_mon"], t["ten_goi_nho"] or "—",
                                     t["ma_lop_hp"] or "Bất kỳ", t["ten_mon_full"] or "—"))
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
                self.targets = data.get("targets", [])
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
            "targets":   self.targets,
        }
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            return messagebox.askyesno("Không lưu được thiết lập", f"{e}\n\nĐóng ứng dụng mà không lưu?", parent=self.root)

    def on_closing(self):
        if self.is_running:
            if not messagebox.askokcancel("Đang chạy", "Tool đang chạy. Bạn có chắc muốn tắt không?"):
                return
        if self.save_settings():
            self.root.destroy()

    # ══════════════════════════════════════════════════════════════════════════
    # Thread control
    # ══════════════════════════════════════════════════════════════════════════

    def toggle_sniper(self):
        if self.is_running:
            self.stop_thread()
        else:
            self.start_thread()

    def start_thread(self):
        if self.is_running:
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
        self.is_running = True
        self._update_ui_state(True)
        self.info_text.configure(text=f"Khoảng nghỉ {delay:g} giây")

        config = {
            "COOKIE":       self.cookie_var.get(),
            "CONFIG_ID":    self.config_id_var.get(),
            "NAM_HOC":      self.nam_hoc_var.get(),
            "HOC_KY":       self.hoc_ky_var.get(),
            "DELAY":        delay,
            "URL_GET_DATA": "https://hcmussh.edu.vn/api/dkmh/hoc-phan/get-data",
            "URL_REGISTER": "https://hcmussh.edu.vn/api/dkmh/dang-ky-hoc-phan",
        }
        t = threading.Thread(target=self.run_sniper, args=(config,), daemon=True)
        t.start()

    def stop_thread(self):
        self.is_running = False
        self._update_ui_state(False)
        self.log("Đang dừng tool...", "warn")

    # ══════════════════════════════════════════════════════════════════════════
    # Core sniper logic (untouched)
    # ══════════════════════════════════════════════════════════════════════════

    def run_sniper(self, config):
        self.log("Bắt đầu chạy tool...", "INFO")

        session = requests.Session()
        headers = {
            "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Content-Type":    "application/x-www-form-urlencoded; charset=UTF-8",
            "Cookie":          config["COOKIE"],
            "Origin":          "https://hcmussh.edu.vn",
            "Referer":         "https://hcmussh.edu.vn/user/dang-ky-hoc-phan",
            "X-Requested-With":"XMLHttpRequest",
        }
        session.headers.update(headers)

        while self.is_running and self.targets:
            try:
                data_lobby = {
                    "cauHinh[theoKeHoach]":     "1",
                    "cauHinh[ngoaiKeHoach]":    "1",
                    "cauHinh[ngoaiCtdt]":       "1",
                    "cauHinh[chuyenLop]":       "1",
                    "cauHinh[ghepLop]":         "0",
                    "cauHinh[ngoaiNgu]":        "1",
                    "cauHinh[heGhep]":          "",
                    "cauHinh[isChanHocVuot]":   "0",
                    "cauHinh[namHoc]":          config["NAM_HOC"],
                    "cauHinh[hocKy]":           config["HOC_KY"],
                    "cauHinh[id]":              config["CONFIG_ID"],
                }

                ts = int(time.time() * 1000)

                self.log("Đang lấy dữ liệu các lớp...", "REQUEST")
                response = session.post(
                    f"{config['URL_GET_DATA']}?t={ts}",
                    data=data_lobby, timeout=10
                )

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
                        target = self.targets[i]
                        open_classes = self.find_all_open_classes(
                            json_data, target["ma_mon"], target["ma_lop_hp"]
                        )

                        if open_classes:
                            shot_fired = False
                            for cls in open_classes:
                                real_class_id = cls.get("maLopHocPhan") or cls.get("maHocPhan")
                                si_so    = int(cls.get("siSo", 0))
                                max_slot = int(cls.get("soLuongDuKien", 100))

                                if self.is_conflict(real_class_id, json_data):
                                    self.log(f"⚠️ {real_class_id} ({si_so}/{max_slot}): Bị TRÙNG LỊCH! Tìm lớp khác...", "WARNING")
                                    continue

                                self.log(f"🔥 CÓ SLOT TẠI {real_class_id} (LỊCH SẠCH)! BẮN NGAY...", "SUCCESS")
                                if self.fire_registration(session, config, target, real_class_id):
                                    self.log(f"Xóa {target['ten_goi_nho']} khỏi danh sách", "SUCCESS")
                                    self.targets.pop(i)
                                    self.root.after(0, self._refresh_tree)
                                    shot_fired = True
                                    break

                            if not shot_fired:
                                self.log(f"Môn {target['ten_goi_nho']}: Các lớp đều trùng lịch.", "ERROR")

                except Exception as e:
                    self.log(f"Lỗi xử lý danh sách lớp: {e}", "ERROR")

            except Exception as e:
                self.log(f"Lỗi mạng: {e}", "ERROR")

            time.sleep(config["DELAY"])

        if not self.targets:
            self.log("ĐÃ SĂN HẾT MÔN! STOP.", "SUCCESS")
            self.root.after(0, self.stop_thread)
        elif not self.is_running:
            self.log("Đã dừng theo yêu cầu.", "INFO")

    def is_conflict(self, target_class_id, json_data):
        registered_classes = json_data.get("hocPhanDangKy", [])
        if not registered_classes:
            return False
        all_weeks = json_data.get("listDataTuanHoc", [])
        if not all_weeks:
            return False

        registered_ids = [c.get("maHocPhan") for c in registered_classes if c.get("maHocPhan")]

        if target_class_id in registered_ids:
            return True

        target_weeks     = [w for w in all_weeks if w.get("maHocPhan") == target_class_id and not w.get("isNgayLe")]
        registered_weeks = [w for w in all_weeks if w.get("maHocPhan") in registered_ids    and not w.get("isNgayLe")]

        for t_week in target_weeks:
            t_start, t_end = t_week.get("ngayBatDau", 0), t_week.get("ngayKetThuc", 0)
            for r_week in registered_weeks:
                r_start, r_end = r_week.get("ngayBatDau", 0), r_week.get("ngayKetThuc", 0)
                if t_start < r_end and t_end > r_start:
                    return True
        return False

    def find_all_open_classes(self, obj, subject_id, specific_class_id=""):
        results = []

        def _search(node):
            if isinstance(node, dict):
                if specific_class_id and len(specific_class_id) > 5:
                    match = (node.get("maHocPhan") == specific_class_id or
                             node.get("maLopHocPhan") == specific_class_id)
                else:
                    match = node.get("maMonHoc") == subject_id
                if match:
                    cid = node.get("maLopHocPhan") or node.get("maHocPhan")
                    if cid:
                        si_so     = int(node.get("siSo", 9999))
                        max_slot  = int(node.get("soLuongDuKien", 100))
                        tinh_trang= int(node.get("tinhTrang", 2))
                        if si_so < max_slot and tinh_trang != 3:
                            results.append(node)

                for v in node.values():
                    _search(v)
            elif isinstance(node, list):
                for item in node:
                    _search(item)

        _search(obj)

        # Deduplicate
        seen, unique = set(), []
        for cls in results:
            cid = cls.get("maLopHocPhan") or cls.get("maHocPhan")
            if cid not in seen:
                seen.add(cid)
                unique.append(cls)
        return unique

    def fire_registration(self, session, config, target, found_class_id):
        payload = {
            "hocPhan":                        found_class_id,
            "filter[cauHinh][id]":            config["CONFIG_ID"],
            "filter[cauHinh][namHoc]":        config["NAM_HOC"],
            "filter[cauHinh][hocKy]":         config["HOC_KY"],
            "filter[maMonHoc]":               target["ma_mon"],
            "filter[isHocVuot]":              "false",
            "filter[loaiMonHoc]":             "0",
            "filter[tkbSoLuongDuKienMax]":    "200",
            "filter[tenMonHoc]":              target["ten_mon_full"],
            "filter[theoKeHoach]":            "true",
            "filter[rotMon]":                 "5",
        }
        ts = int(time.time() * 1000)
        try:
            self.log(f"Sending registration request to {found_class_id}", "REQUEST")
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
            self.log(f"Lỗi kết nối khi bắn: {e}", "ERROR")
        return False


if __name__ == "__main__":
    app = ctk.CTk()
    SniperApp(app)
    app.mainloop()
