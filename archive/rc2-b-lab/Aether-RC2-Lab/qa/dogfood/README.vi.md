# Aether · Ba agent cùng thao tác trong ứng dụng Qt

**Xem trước:** mở `Aether-3-agent.mp4`. Bản ghép đặt ba video gốc cạnh nhau theo số khung hình. Mỗi video gốc có 43 khung hình, tốc độ danh nghĩa 10 hình/giây. Thời gian dưới đây lấy từ nhật ký sự kiện trong từng ứng dụng, không suy ra từ video.

## Điều gì đã xảy ra?

Ba agent riêng nhận ba phiên làm việc trên cloud. Mỗi agent mở một bản ứng dụng Qt bằng chế độ `offline`, quan sát giao diện ban đầu và tự chọn giá trị cần thao tác. Sau khi cả ba sẵn sàng, chương trình thực hiện thao tác đã chọn qua giao diện điều khiển của Aether.

| Vai trò | Thao tác và kết quả quan sát được |
|---|---|
| slider | Kéo thanh trượt từ 20 đến 84. Không thêm ký tự hay bấm nút. |
| editor | Nhập `seaglass` cùng mã thử `2e1f23` thành `seaglass2e1f23`. Số lần bấm nút vẫn bằng 0, thanh trượt ở 20. |
| clicker | Bấm nút 5 lần. Ô nhập vẫn trống và thanh trượt ở 20. |

Từ lần bấm nút đầu tiên đến lần thứ năm là **745,204 ms**. Chính trong khoảng đó, ứng dụng thứ nhất ghi nhận **12 lần thay đổi giá trị thanh trượt**, ứng dụng thứ hai ghi nhận **5 ký tự mới**. Như vậy ba ứng dụng có tiến triển đồng thời, không chỉ khởi chạy cùng lúc. Các phiên được dọn sau khi hoàn thành.

Các mốc thời gian dưới đây tính từ lần nhấn chuột đầu tiên, làm tròn tới 0,001 ms:

| Sự kiện quan sát | Mốc đầu (ms) | Mốc cuối (ms) |
|---|---:|---:|
| Thanh trượt thay đổi | 34,515 | 4.114,385 |
| Ô nhập thay đổi | 40,995 | 2.015,548 |
| Nút nhận lượt bấm | 166,935 | 912,140 |

## Phạm vi thử nghiệm

Đây là **ba phiên bản riêng của cùng một ứng dụng thử nghiệm Qt**, sử dụng chế độ kết xuất ngoài màn hình và nhận sự kiện qua Qt. Kết quả chưa chứng minh ba desktop đầy đủ, khả năng điều khiển ứng dụng tùy ý, trình duyệt hay mức cách ly trước mã độc. Ba agent đã chọn thao tác độc lập; thời điểm thực hiện được đồng bộ bằng một điểm chờ chung. Đây không phải bằng chứng ba mô hình suy luận cùng lúc.

## Tự kiểm tra

- Trong `runs/dogfood-01/`, xem `verification.json` để biết mã máy, nhiệm vụ, kết quả và các mã SHA-256 đối chiếu từ ba phản hồi riêng. Tên agent trong tệp không tự xác thực danh tính mô hình.
- Trong ba thư mục `slider`, `editor` và `clicker`, có ảnh trước/sau, bản ghi `interaction.mp4`, thời điểm lấy mẫu và nhật ký `events.jsonl`. Hai ô màu trên cùng biểu thị mã phiên và trạng thái điều khiển. Đã giải mã 129 khung hình gốc và đối chiếu màu nhận diện.
- `SHA256SUMS` chứa mã băm của các tệp đi kèm. Tại thư mục đã giải nén, có thể chạy `sha256sum -c SHA256SUMS` trên Linux.
- `runs/dogfood-01/pinned/` chứa phần mã nguồn cố định đã dùng. Để kiểm tra lại trên Linux có Python 3.11+, Pillow, psutil và FFmpeg, chạy `python3 -B check_evidence.py`. Lệnh dùng bản sao tạm, không khởi động máy mới, không sửa bằng chứng gốc. Mã băm xác nhận tệp khớp nhau nhưng không thay thế chữ ký số của bên thứ ba.

