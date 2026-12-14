# Aether console · Bảng điều khiển cục bộ

Chạy từ thư mục chứa `ui/`, `graphics/`, `runtime/`. Dùng Python hệ thống trên Linux có PyQt5, Bubblewrap, util-linux với user namespace được phép, FFmpeg hỗ trợ H.264 và bộ phông chữ Unicode. Cần phiên đồ họa cho cửa sổ điều khiển tương tác. Bài kiểm tra tự động không cần màn hình.

```sh
/usr/bin/python3 -m ui
/usr/bin/python3 -m ui --verify ./ui-check
```

- **Tạo box** (Ctrl+N) nhận tên agent và nhiệm vụ. Đây là nhãn điều phối, không phải thông tin đăng nhập. Mỗi box mở ứng dụng ghi chú Qt 800 × 500 riêng, không dùng desktop máy chủ để điều khiển ứng dụng. Chỉ khởi tạo hồ sơ offline. Khi hệ thống thiếu điều kiện cần thiết, ứng dụng báo lỗi thay vì tự chuyển sang môi trường ít cách ly hơn.
- Chọn box bên trái. Nhấp hoặc kéo trực tiếp trên khung ứng dụng. Ô dưới khung gửi ghi chú tiếng Việt vào đúng ứng dụng rồi đọc lại tệp để xác nhận. **Enter** để lưu. Không nhập bí mật.
- **Ctrl+P** tạm dừng, tiếp tục hoặc khởi động lại box đã dừng. **Dừng** kết thúc tiến trình; **Xoá box** yêu cầu xác nhận và xoá hồ sơ tạm. Khi khởi động lại, nội dung đã ghi vẫn trên đĩa nhưng giao diện ghi chú không tự nạp vào ô nhập.
- **Ctrl+S** lưu ảnh PNG. **Quay video** chỉ ghi ứng dụng đang chọn. Bấm **Dừng quay** để hoàn tất MP4 trước khi tạm dừng, dừng hay xoá box. Nội dung hiển thị có thể xuất hiện trong cả ảnh và video. Không ghi âm.
- Chọn một mục nhật ký và bấm **Enter** để xem dữ liệu thao tác, mã box, thế hệ, thời điểm UTC, mã kiểm tra tệp và ảnh đã chụp nếu có. **Thư mục bằng chứng** cho phép sao chép đường dẫn. Bằng chứng còn sau khi xoá box.
- Cửa sổ điều khiển chỉ liệt kê box tạo trong phiên này. Đóng cửa sổ sẽ dừng các tiến trình, không tự xoá hồ sơ. Mỗi phiên ghi vào thư mục riêng `$XDG_STATE_HOME/aether/run-*/` (mặc định `~/.local/state/aether/run-*/`). Không có cơ chế tự xóa bằng chứng hay khôi phục phiên cũ. Kiểm tra dung lượng khi ghi video dài.

## Verification scope

The headless `--verify` walkthrough exercises the same console widgets with Qt Test, actual box processes and real Qt capture. It requires no executable selected by a user, no remote connection and no personal browser session. Each run creates a fresh output directory printed to stdout. Inspect `report.json`, `empty.png`, `console.png`, `evidence/<box-id>/actions.jsonl`, PNG, MP4 and sampling metadata. Failed checks return nonzero. Run the verifier without Python's assertion-disabling optimization flags.

**Not a general desktop.** The prototype uses one approved cooperative Qt application per box. It is not a browser or VM manager, nor a hostile-tenant boundary. There is no arbitrary shell launcher, mount UI, cross-restart recovery, or recording playback in the console. Output screenshots verify programmatic Qt rendering, not a live human test on a window manager. Independent cross-application event overlap must be established by the separate QA gate, not by two thumbnails or a successful walkthrough.
