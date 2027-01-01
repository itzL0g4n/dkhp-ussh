# USSH Sniper v5 (DKHP GUI)

Công cụ hỗ trợ săn lớp học phần và chuyển lớp tự động cho sinh viên USSH (ĐHKHXH&NV - ĐHQG TP.HCM), có giao diện đồ họa (CustomTkinter), tự động tra tên môn từ cổng trường và kiểm tra trùng lịch.

![Giao diện USSH Sniper v5](assets/preview.png)

## Cấu trúc dự án

```text
dkhp-GUI/
├── sniper_gui.py               # Ứng dụng GUI chính (đăng ký & canh chuyển lớp)
├── transfer.py                 # Module xử lý logic chuyển lớp & kiểm tra quá tải
├── sniper_config.example.json  # Mẫu cấu hình (copy thành sniper_config.json nếu cần)
├── requirements.txt            # Các thư viện Python cần thiết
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

## Video hướng dẫn sử dụng USSH Sniper

>
> [![YouTube](https://img.shields.io/badge/YouTube-USSH%20Sniper%20Tutorial-red?style=for-the-badge&logo=youtube&logoColor=white)](https://youtu.be/U34uShcdHCA) &nbsp; [![Link](https://img.shields.io/badge/Watch%20Now-HD%20Video-181717?style=for-the-badge&logo=googlevideo&logoColor=white)](https://youtu.be/U34uShcdHCA)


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
