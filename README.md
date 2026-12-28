# USSH Sniper v5 (DKHP GUI)

Công cụ hỗ trợ săn lớp học phần và chuyển lớp tự động cho sinh viên USSH (ĐHKHXH&NV - ĐHQG TP.HCM), có giao diện đồ họa (CustomTkinter), tự động tra tên môn từ cổng trường và kiểm tra trùng lịch.

![Giao diện USSH Sniper v5](assets/preview.png)

## Cấu trúc dự án

```text
dkhp-GUI/
├── sniper_gui.py               # Ứng dụng GUI desktop (đăng ký & canh chuyển lớp)
├── transfer.py                 # Module xử lý logic chuyển lớp & kiểm tra quá tải (dùng chung)
├── web/                        # Phiên bản Web (FastAPI + SSE + Dashboard HTML/JS)
│   ├── app.py                  # API server (deploy lên Render.com)
│   ├── engine.py               # Quản lý phiên & vòng lặp chạy nền theo từng user
│   └── static/                 # Giao diện web responsive
├── extension/                  # Chrome Extension lấy cookie (kể cả HttpOnly) & mã đợt
├── render.yaml                 # Cấu hình deploy 1-click lên Render.com
├── requirements-web.txt        # Thư viện Python cho bản Web
├── sniper_config.example.json  # Mẫu cấu hình (copy thành sniper_config.json nếu cần)
├── requirements.txt            # Các thư viện Python cho bản desktop
├── USSH_Sniper.spec            # Cấu hình đóng gói .exe bằng PyInstaller
├── assets/
│   ├── logo_ussh.png           # Logo hiển thị trên giao diện
│   └── preview.png             # Ảnh minh họa giao diện
└── scripts/
    └── dan_vao_console.js      # Script lấy Config ID (idDot), năm học, học kỳ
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
2. Dán nội dung file `scripts/dan_vao_console.js` vào Console rồi nhấn Enter. Script tìm mã đợt, năm học và học kỳ trong dữ liệu trang đang giữ và theo dõi yêu cầu đăng ký mới.
3. Nếu chưa thấy mã, chọn lại đợt trong cùng trang. Console không đọc lại được nội dung POST đã gửi trước khi dán. Khi cần tải lại bằng F5, có thể lưu cùng mã dưới dạng userscript chạy từ đầu trang bằng trình quản lý userscript. Nếu đã ghi Network từ trước, xem `cauHinh[id]` ở **Payload → Form Data** của `get-data`.

## Đăng ký bằng mã môn

Trong **Học phần**, nhập mã môn (ví dụ `VNH076`) rồi nhấn Enter hoặc **Thêm học phần**. Chỉ điền mã lớp học phần khi muốn chọn một lớp cụ thể. Ứng dụng tự tra tên môn từ trường và dùng lại danh mục cho các môn thêm tiếp theo. Nếu trường quá tải, danh sách vẫn được giữ. Bấm **Tải lại tên** để thử lại khi trường hoạt động bình thường.

Chỉ khi bấm **Bắt đầu đăng ký**, ứng dụng mới canh chỗ và gửi đăng ký kèm tên môn. Nếu trường chưa trả tên môn, ứng dụng giữ môn trong danh sách và kiểm tra lại ở lượt sau.

## Canh chuyển nhiều lớp

Trong **Chuyển lớp**, bấm **Tải lớp đã đăng ký**. Chọn lớp đang giữ, chọn lớp đích cùng môn rồi bấm **Thêm vào danh sách**. Lặp lại cho các môn khác và bấm **Bắt đầu canh**. Mỗi lớp đang giữ có một lớp đích. Nút **Chuyển ngay** chỉ gửi cho cặp đang chọn.

Ứng dụng kiểm tra chung sĩ số, tự chờ khi cổng trường quá tải và cập nhật lịch sau mỗi lần gửi. Mục đã xác minh chuyển thành công sẽ tự biến mất. Các mục còn lại được lưu khi đóng ứng dụng và cần bấm **Bắt đầu canh** để chạy lại.

## Đóng gói thành file `.exe`

Đóng ứng dụng trước khi cập nhật. Lệnh sau tạo hoặc cập nhật một file duy nhất `dist/USSH_Sniper.exe` cho cả đăng ký và chuyển lớp. Giữ `sniper_config.json` cạnh file này để dùng lại thiết lập và danh sách canh.

```powershell
python -m PyInstaller --noconfirm USSH_Sniper.spec
```

## Chạy bản Web cục bộ

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements-web.txt
uvicorn web.app:app --reload --port 8000
```

Mở trình duyệt tại `http://localhost:8000`.

## Deploy lên Render.com

1. Push repo lên GitHub.
2. Vào [Render Dashboard](https://dashboard.render.com) → **New → Blueprint** và chọn repo này (tự đọc [render.yaml](render.yaml)).
   - Hoặc tạo **Web Service** thủ công:
     - **Build Command:** `pip install -r requirements-web.txt`
     - **Start Command:** `uvicorn web.app:app --host 0.0.0.0 --port $PORT`
     - **Health Check Path:** `/api/health`
3. Biến môi trường tùy chọn:
   - `ACCESS_KEY`: đặt mật khẩu nếu muốn khóa web chỉ cho cá nhân/bạn bè dùng.
   - `ALLOWED_ORIGINS`: chỉ cần khi gọi API từ domain frontend khác (cách nhau bằng dấu phẩy).

> **Lưu ý:** Gói Free của Render sẽ tự sleep sau ~15 phút không có request HTTP nào tới. Khi đang săn/canh lớp, giữ mở tab trình duyệt (hoặc dùng gói Starter nếu muốn chạy nền 24/7 khi đóng tab). Cookie chỉ giữ tạm trong RAM theo từng phiên, không ghi xuống ổ cứng server.

## Lấy Cookie nhanh bằng Chrome Extension (`extension/`)

Vì trường dùng Google Workspace SSO (`mssv@hcmussh.edu.vn`), web không thể tự đăng nhập thay bạn. Dùng extension kèm theo để lấy cookie an toàn (đọc được cả cookie `HttpOnly`):

1. Mở `chrome://extensions` (hoặc `edge://extensions`), bật **Developer mode**.
2. Bấm **Load unpacked** và chọn thư mục `extension/`.
3. Đăng nhập `https://hcmussh.edu.vn` bình thường trên trình duyệt.
4. Bấm icon **USSH Sniper Helper**:
   - Đứng ở tab `hcmussh.edu.vn/user/dang-ky-hoc-phan` → bấm **Copy JSON (Cookie + Đợt)** → sang web vào tab **Thiết lập → Dán JSON**.
   - Hoặc mở tab Web Sniper → bấm **Gửi vào tab Web Sniper đang mở** để đồng bộ thẳng không qua clipboard.
