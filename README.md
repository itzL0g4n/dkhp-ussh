# USSH Sniper v5 (DKHP GUI)

Công cụ hỗ trợ săn lớp học phần tự động cho sinh viên USSH (ĐHKHXH&NV - ĐHQG TP.HCM), có giao diện đồ họa (CustomTkinter) và cơ chế tự động kiểm tra trùng lịch.

## Cấu trúc dự án

```text
dkhp-GUI/
├── sniper_gui.py               # Ứng dụng GUI chính (logic V5)
├── sniper_config.example.json  # Mẫu cấu hình (copy thành sniper_config.json nếu cần)
├── requirements.txt            # Các thư viện Python cần thiết
├── USSH_Sniper.spec            # Cấu hình đóng gói .exe bằng PyInstaller
├── assets/
│   └── logo_ussh.png           # Logo hiển thị trên giao diện
└── scripts/
    └── dan_vao_console.js      # Script dán vào DevTools Console để lấy Config ID (idDot)
```

## Cài đặt & Chạy từ mã nguồn

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python sniper_gui.py
```

## Lấy Config ID đợt đăng ký

1. Mở trang đăng ký học phần trên trình duyệt và mở DevTools (`F12` -> tab **Console**).
2. Dán nội dung file `scripts/dan_vao_console.js` vào Console rồi nhấn Enter để tự động bắt `idDot` (`config_id`), năm học và học kỳ.

## Đóng gói thành file `.exe`

```powershell
pyinstaller USSH_Sniper.spec
```

> **Lưu ý bảo mật:** File `sniper_config.json` (chứa cookie cá nhân) đã được thêm vào `.gitignore` để không bị đẩy lên GitHub.
