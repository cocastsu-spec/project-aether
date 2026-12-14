# Aether · Kiểm tra RC2-B

**Kết luận: các mô-đun đã được kiểm tra riêng. Không có kết luận nghiệm thu một hệ thống tích hợp.** Cài từ thư mục mới trên cùng máy Debian 13. [Kết quả phát lại](evidence/report.json) · [Định danh mã nguồn](SOURCES.json).

## Những gì chạy được

| Phần | Quan sát | Bằng chứng |
|---|---|---|
| Nền RC1 | 14/14 kiểm thử runtime, 16 mục kiểm tra giao diện cũ bằng Qt Test, hai box đã thu hồi. | [Runtime](evidence/runtime-tests.txt) · [Ảnh giao diện](evidence/ui/walkthrough/console.png) · [Các bước](evidence/ui/walkthrough/report.json) |
| Agent API | 44 lần kiểm tra qua stdio, gồm phím và chuột chồng thời gian trong hai widget, kiểm tra lỗi, thu hồi, và chặn lệnh cũ. SDK Python 1.29.0 khởi tạo giao thức 2025-11-25, nhận danh mục 11 công cụ, tạo ứng dụng, gõ, chụp và dọn. | [JSON-RPC](evidence/api/report.json) · [Giao diện thứ nhất](evidence/api/slider.png) · [Giao diện thứ hai](evidence/api/editor.png) · [SDK](evidence/sdk.json) |
| Recovery | 13/13 kiểm thử. Tiến trình điều khiển đầu dừng đột ngột; một tiến trình mới lấy lại kết quả trên đúng ứng dụng còn chạy, chỉ ghi một lần cho cùng mã lệnh. | [Kiểm thử](evidence/recovery-tests.txt) · [Nhật ký chạy](evidence/restart.json) |
| Xử lý mất xác nhận | Bản đã cài được kiểm lại trên ba kịch bản ba tiến trình và một thử nghiệm riêng có biên nhận đến muộn. Không nhận lệnh sửa mới sau khi buộc cách ly. | [Ba tiến trình](evidence/journal.json) · [Biên nhận muộn](evidence/fence.json) |
| Scheduler | 12/12 kiểm thử sổ ngân sách. Demo đọc số liệu host và mô phỏng cấp rồi thu hồi. Tệp trọng số khớp khi tính lại từ tám báo cáo có mã băm của RC1. Không có quota thật, không áp dụng cho UI hay API. | [Kiểm thử](evidence/planner-tests.txt) · [Mô phỏng](evidence/advisory.json) |
| Ba agent, dữ liệu RC1 | Chỉ kiểm lại bằng chứng đã ghi: 129 khung hình gốc, ba ứng dụng Qt, 745,204 ms giao nhau trong nhật ký. Không gọi ba agent mới. | [Nội dung](qa/dogfood/README.vi.md) · [Báo cáo gốc](qa/dogfood/runs/dogfood-01/verification.json) |

## Thay đổi quan trọng ở Recovery

Khi bộ giữ phiên không phản hồi, phiên cũ có thể nhận thêm yêu cầu ghi dù thao tác trước chưa có kết quả. [Ba trường hợp đối chứng đều không đạt](evidence/review/pre-fix-negative-control.json): đã giao lệnh, đang đợi, chưa có lệnh. Không dựa vào các kết quả của bản cũ để nghiệm thu.

Bản sửa lưu trạng thái cách ly vào nhật ký, huỷ các yêu cầu còn chờ và không tự phát lại lệnh chưa rõ kết quả. Mã SHA-256 của recovery.py là **de23bd2bd9d596dcb78c72061e73ce1af16a1293ed5698f2342cdd27d239f796**. [Đối chứng sau sửa](evidence/review/post-fix.json) qua cả ba trường hợp, mỗi trường hợp dùng các tiến trình riêng để mô phỏng, quan sát và mở lại nhật ký. Không có ứng dụng thật bị tắt trong ba đối chứng này. [Kiểm thử riêng với ứng dụng thật](evidence/review/independent.json) chạy ba lần, mỗi lần có ba bên xin lại cùng kết quả; cả ba lần chỉ thấy một lần lưu và dọn xong ứng dụng.

**Điều kiện bắt buộc:** tiến trình giữ phiên vẫn hoạt động và bên điều khiển được tin cậy vẫn giữ phiếu hợp lệ. Không khôi phục ứng dụng sau khi mất tiến trình giữ phiên, mất điện hoặc mất máy. Không có đăng nhập liên người dùng, trình duyệt tương tác hay desktop đa cửa sổ. API không dùng cơ chế này để tự nối lại. Xem [kiến trúc tích hợp dự kiến](INTEGRATION.md) để phân biệt thử nghiệm và sản phẩm.
