# Aether · Đo trễ thao tác song song dưới 30 ms

**Đạt trong phép thử Qt ngoại tuyến này:** mốc 30 ms là p95 từ lúc client chuẩn bị ghi lệnh đã mã hóa lên ống stdio đến lúc ứng dụng nhận **đúng sự kiện đích**. Không phải thời gian hoàn tất cả động tác, phản hồi hình ảnh, tốc độ desktop thật hay cam kết cho mọi máy.

## Kết quả chính

Một broker, một Fleet, ba tiến trình client MCP độc lập, mỗi client một ứng dụng ghi chú Qt 1024 × 640 riêng. Mỗi lượt có một thao tác kéo 120 ms, một bấm nút Lưu và một phím nhập ký tự. Vai trò xoay vòng. Thời điểm bấm và gõ được lên lịch sau lệnh kéo 10 ms để kiểm chứng cả hai thực sự được nhận khi box bên kia đang giữ chuột. Ở cả hai bản, **108/108** lượt đáp ứng điều này. Các phép đo trễ đều bắt đầu ở từng client khi gửi lệnh thực, không tính thời gian chờ hẹn.

| Sự kiện Qt | Ban đầu p95 | Bản tối ưu p50 | p95 | p99 | Cao nhất |
|---|---:|---:|---:|---:|---:|
| Bấm Lưu, lúc nút nhận nhấn | 1,47 ms | 0,64 | 1,34 | 1,67 | 2,31 |
| Nhập ký tự, không tính phím End | 3,63 ms | 1,25 | 2,70 | 2,80 | 2,89 |
| Kéo, lần di chuyển đổi tọa độ khi giữ nút | 32,63 ms | 16,29 | **16,78** | 17,40 | 18,26 |

Toàn bộ 108 lần di chuyển đầu của bản cũ vượt 30 ms; **0/324** sự kiện đích bản tối ưu vượt ngưỡng. Độ trễ giảm nhờ phát điểm dịch chuyển định kỳ ở 60 Hz thay vì 30 Hz, giữ nguyên thời lượng kéo yêu cầu, giảm sao chép lịch sử ở các lượt gọi nội bộ và báo sẵn sàng khi có phản hồi. So sánh cả gói thay đổi, không tách được mức đóng góp của từng sửa đổi.

**Độ trễ từng phần không cộng trực tiếp theo p95.** Ở bản tối ưu, từ lệnh đến client nhận đủ phản hồi tương ứng là 3,94 / 4,27 / 123,90 ms (p95 bấm, gõ, kéo). Từ lệnh đến lúc nhận PNG ở lượt capture kế tiếp: 24,46 / 24,58 / 142,64 ms. Thời gian thực giữ chuột trong thao tác kéo p95 121,34 ms. Không thể dùng kết quả 16,78 ms để nói đã hoàn thành động tác kéo hay nhận ảnh trong 30 ms.

## Đối chứng: cùng thời điểm gửi theo lịch

Hai thư mục có hậu tố `_sync` không chèn độ lệch 10 ms. Độ lệch thực lúc gửi giữa ba client p95 trên bản mới là 0,072 ms. Độ lệch từ sự kiện đích đầu đến sự kiện đích cuối mỗi lượt, p95: **31,94 → 17,35 ms**. Độ trễ p95 tính riêng bấm, gõ, kéo ở bản mới là 1,24 / 2,97 / 18,67 ms; mức lớn nhất 24,80 ms. Không có sự kiện đích nào vượt 30 ms trong 324 phép đo. Ảnh PNG sau bấm và gõ vẫn có 3 và 4 lần vượt mốc này.

Gửi đồng thời **không** đồng nghĩa các thao tác ngắn nhất định rơi vào khoảng giữ chuột. Chỉ 6/108 lượt ở bản cũ và 4/108 ở bản mới có cả bấm và phím nằm trong chính khoảng giữ chuột, vì hai lệnh ngắn có thể đến trước thời điểm nhấn giữ. Đó là lý do cần cả hai cách thử. Không loại lượt ngoài khoảng giữ chuột để làm đẹp kết quả.

## Kiểm chứng và giới hạn

- Mỗi cấu hình có 6 lượt khởi động được lưu riêng và 108 lượt đo × 3 thao tác, tổng 1.296 mẫu đo. Không bỏ mẫu trễ hoặc thử lại. Tính phân vị theo hạng gần nhất, p95 là mẫu thứ 103/108 sau sắp xếp. Báo cáo có độ lệch chuẩn, tối đa và số vượt ngưỡng. Không tính lúc khởi tạo dịch vụ vào trễ thao tác. `provision_ms` ghi chi phí tạo thực tế từng box.
- Thứ tự chạy A rồi B ở thử chính, B rồi A khi cùng mốc gửi. Đây là phép thử ngắn, một máy cloud Linux dùng chung, không kiểm soát hoàn toàn lịch CPU. Không phải đo tốc độ gõ người thật, mạng hay khả năng chịu tải cao. Ba client là script MCP, không phải ba mô hình. Chưa kiểm chuột/bàn phím desktop riêng, Windows, trình duyệt hay video khi đang ghi.
- Đồng hồ `CLOCK_MONOTONIC` trên cùng máy. Từng thao tác đòi hỏi nhận đúng sự kiện trong khoảng bắt đầu/kết thúc của biên nhận, mẫu đồng hồ ứng dụng nằm giữa hai lần đọc ở broker, lời đáp đúng mã box và thế hệ. Dữ liệu được đối chiếu theo toàn chuỗi, số lần lưu, thanh trượt, cờ chưa lưu, nội dung tệp thực sau từng lượt, PNG giải mã có đúng vùng định danh, trạng thái trước/sau capture. Việc đọc lại tệp và trạng thái không chứng minh độ bền sau khởi động lại. Ở cả bốn lượt: 0 tiến trình client trả lỗi, 0 hồ sơ hoặc chỗ đặt còn lại.
- Kiểm độc lập bằng `python3 -B verify.py` tại thư mục này. Trình đọc tính lại từ dấu thời gian thô, kiểm biên nhận/định danh/thứ tự, SHA-256 của ảnh kèm và 7 đối chứng lỗi có chủ đích trên bản sao bộ nhớ. Nó không tái dựng các tệp tạm đã hủy. `recheck.txt` ghi kết quả trước khi rút gọn, khi 1.380 ảnh gốc vẫn có mặt. Gói gọn này có 48 PNG đại diện và đủ dấu vết SHA-256 cho mọi ảnh. `SHA256SUMS` không phải chữ ký của bên thứ ba.
- `events.jsonl` lưu thời điểm đầu vào/đầu ra, biên nhận, sự kiện ứng dụng, trạng thái và băm ảnh từng thao tác. `epochs.jsonl` ghi độ lệch gửi, thời lượng giữ và thời gian nhận lệnh; `summary.json` ghi dữ liệu từng cấu hình. `latency.py` là mã đo. Có thể chạy lại trên Linux đủ phụ thuộc Aether bằng `/usr/bin/python3 -I -B latency.py THU_MUC_MA_NGUON THU_MUC_MOI 108 120 10`, thay 10 bằng 0 cho lượt đối chứng. Cần Python hệ thống có Pillow và các thành phần Qt/Bubblewrap của Aether. Không chạm desktop máy chủ.
- Nguồn A: SHA-256 của SOURCE.sha256 `640aa51cd00a4ff68808189c5de709fb1565968a7f647a4d2d6c71445f0d8f6d`. Nguồn B: `42888b669768ba89971918af35ce74b0075611fffc98f681113a1dc1f32d7931`. Mã chương trình được phát riêng; kiểm `sha256sum -c SOURCE.sha256` ở đúng bản trước thử. Các bản đo dùng cùng mã thử, không sửa nguồn trong khi chạy.
