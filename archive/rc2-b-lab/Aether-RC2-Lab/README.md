# Aether · RC2 Lab

Ba thử nghiệm độc lập dùng chung bộ mã nền RC1: một cổng cho agent, một cơ chế nối lại quyền điều khiển, và một bộ tính ngân sách. **Chưa ghép ba cơ chế vào cùng một phiên làm việc.** Bảng điều khiển vẫn là phiên bản Qt thử nghiệm với ứng dụng ghi chú. Gói này không thay thế desktop thật, không chạy ứng dụng tùy ý và không phải bản cài Windows.

## Mở nhanh

- [Bảng kiểm tra và phạm vi kết quả](VERIFICATION.md)
- [Hướng dẫn sử dụng bảng điều khiển](ui/README.md)
- [Cấu hình cổng MCP dùng stdio](rc2-agent-api/README.md)
- [Bằng chứng ba agent từ lần thử trước](qa/dogfood/README.vi.md) · [video ghép](qa/dogfood/Aether-3-agent.mp4)

## Cài riêng trên Linux

Chạy bằng tài khoản thường, từ thư mục đã giải nén. Máy thử: Debian 13 x86-64, /usr/bin/python3 phiên bản 3.13 có PyQt5, Qt Test, SQLite và plugin offscreen. Cần Python 3.11+, /proc, /usr theo bố cục Debian, Fontconfig và bộ phông Unicode, util-linux, Bubblewrap hỗ trợ --disable-userns và --ro-bind-data, cùng quyền tạo namespace user và mạng. Không gỡ bỏ cơ chế cách ly khi gặp lỗi.

Dùng FFmpeg hỗ trợ H.264/libx264 và ffprobe cho video. Trình Python dùng để gọi replay.py cần psutil và Pillow. Những thư viện này có thể nằm trong môi trường riêng, ngoài Python hệ thống. Gói không tải hoặc cài phụ thuộc, không đặt dịch vụ khởi động nền và không cấp quyền mới.

~~~sh
python3 -B aether.py check
python3 -B aether.py install "$HOME/Aether-RC2-Lab"
cd "$HOME/Aether-RC2-Lab"
python3 -B aether.py doctor
python3 -B replay.py ../aether-lab-run
~~~

Chọn thư mục nếu chưa tồn tại, cả cho bản cài lẫn dữ liệu chạy thử. Muốn kiểm thêm bằng SDK MCP Python, gọi **python3 -B replay.py ../aether-lab-sdk --sdk** với môi trường đã có gói mcp tương thích. Gói được thử với mcp 1.29.0; SDK không cần thiết cho chính máy chủ stdio hoặc bài kiểm tra bằng JSON-RPC. Không chạy với tùy chọn -O.

Kết quả nằm ở report.json bên trong thư mục đầu ra. Nếu thiếu tính năng của Linux hoặc sai mã băm, lệnh trả về lỗi; xem bước cuối trong báo cáo và thông báo trên terminal. Không có chuyển đổi ngầm sang loại box kém cô lập hơn. Để mở bảng điều khiển bằng phiên đồ hoạ của bạn, gọi **python3 -B aether.py ui**. Để kiểm thử riêng phần giao diện khi không có màn hình, gọi **python3 -B aether.py verify-ui ../aether-panel**.

## Ranh giới của các thử nghiệm

| Thành phần | Hoạt động và phụ thuộc | Giới hạn |
|---|---|---|
| [Ứng dụng nền](runtime/README.md) | Qt offscreen trong tiến trình có namespace riêng, điều khiển và ghi hình qua [graphics](graphics/README.md). | Chỉ dành cho tải thử nghiệm tin cậy. Không có desktop đa cửa sổ hoặc bảo đảm chống mã độc. |
| [Agent API](rc2-agent-api/README.md) | Công cụ MCP qua stdin/stdout, một Fleet tạm thời trên mỗi kết nối; dùng ứng dụng 800 × 500. | Không kết nối lại vào box của UI hoặc guardian. Tắt thao tác nhập hay chụp ảnh không loại bỏ quyền quản lý vòng đời hoặc đọc trạng thái. Không nhập dữ liệu bí mật. |
| [Recovery](rc2-recovery/README.md) | Guardian giữ tiến trình Qt 800 × 500, nhật ký SQLite riêng, bộ điều khiển mới phải có đúng phiếu. | Không phục hồi máy chủ đã tắt, không tự nhận lại PID cũ, không đảm bảo mọi hiệu ứng chỉ xảy ra một lần. |
| [Scheduler](rc2-scheduler/README.md) | Dùng mẫu đo RC1 từ bài thử 1024 × 640. Sổ dự toán độc lập của một tiến trình, kiểm tra ngân sách giả lập. | Chưa cấp tài nguyên cho Fleet nào. Không dùng kết quả thay quota hoặc dự báo số box tối đa. Không áp trọng số này cho app 800 × 500. |
| [Lần thử trước](qa/dogfood/README.vi.md) | Phát lại trên bản sao tạm của ảnh, video, sự kiện và biên nhận của ba vai trò. | Không chạy lại ba agent. Dữ liệu trong tệp không tự xác minh danh tính mô hình. |

Bản phát hành riêng để thử nghiệm. SHA256SUMS kiểm tra tính nhất quán, không phải chữ ký số. SOURCES.json ghi từng mã nguồn đã dùng. Bằng chứng từ các lần chạy khác được phân biệt theo thư mục và mã nguồn. Không phát hành lại tệp nhị phân phụ thuộc hay gói ZIP RC1. Các hướng dẫn cho từng thành phần mô tả các điều kiện riêng; đọc phần giới hạn trước khi giao bất kỳ tác vụ nào.
