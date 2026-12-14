# TEST09 · Người mới dùng Aether Visual20 Linux

**Kết quả toàn ca: FAIL.** Tôi không tìm được cách tự tạo box đầu tiên từ gói phát hành bằng hướng dẫn và các lệnh công khai. Đây là lỗi hoàn thành hành trình của người mới, không phải kết luận rằng mã bên trong thiếu tính năng.

- **PASS · Chuẩn bị:** Giải nén ZIP vào thư mục riêng trên Dot Cloud Linux x86-64, không cần cài dịch vụ. Chạy `python3 -I -B visual20.py check`: xác minh toàn vẹn 329 tệp, mã thoát 0.
- **FAIL · Tìm lối vào:** README dẫn tới “Chạy lại”. `visual20.py --help` liệt kê check, patch-test, audit, evidence, smoke và compare. Lệnh gần nhất là smoke nhưng chỉ nhận thư mục đầu ra, không có bước chọn box hoặc ứng dụng. Không thấy đường dẫn mở giao diện quản lý.
- **BLOCKED · Quan sát và thao tác trực tiếp:** Không có DISPLAY, WAYLAND_DISPLAY, socket X11 hay Wayland; xdpyinfo không mở được màn hình. Không giả lập phiên người dùng hay truy cập desktop máy chủ.
- **NOT TESTED · Thao tác trên box tự tạo:** Mở ứng dụng tùy chọn, ra lệnh chụp màn hình, bắt đầu quay video, xem CPU/RAM, dừng và hủy box. Không có phiên tự tạo để thử và không thấy các điều khiển đó trong các điểm vào nêu trên.

**Kiểm tra riêng, không thay cho TEST09:** Chạy đúng một lần `python3 -I -B visual20.py smoke ../kiem-thu-moi`, mã thoát 0. Báo cáo ghi 27 thao tác phụ thuộc, 6 ca bị chặn. Hai ảnh mới từ lần này mang nhãn OFFSCREEN. Ảnh đầu là ô trống, 0%; ảnh sau có “Qt A Đã lưu”, 87%, revision 2. Đây là kết quả kịch bản Qt tự chạy, không phải ảnh chụp theo yêu cầu của người vận hành. Thanh 87% là tiến độ của ghi chú, không phải mức sử dụng tài nguyên.

**Để thử lại:** Cần một điểm vào cho người vận hành ngay ở đầu README, kèm lệnh hoặc liên kết mở trình quản lý box và môi trường xem tương tác được hỗ trợ. Bằng chứng trong cùng thư mục: thông tin môi trường, SHA-256 ZIP, trợ giúp CLI, log kiểm tra, báo cáo smoke và hai PNG vừa tạo.
