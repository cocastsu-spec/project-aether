# Aether Visual20 · Kiểm ảnh rồi mới gửi lệnh tiếp

**Trong ứng dụng ghi chú Qt đã có ảnh nền và mẫu chuẩn, cả 432 lượt bấm Lưu hoặc gõ ký tự đều gửi xong lệnh phụ thuộc trong 20 ms.** Sáu lượt vượt 10 ms. Đó là kết quả đo, không phải cam kết. Ảnh đầu tiên và thao tác kéo đang diễn ra **chưa đạt** mốc này.

Ba client MCP chạy kịch bản riêng, mỗi client điều khiển một ứng dụng Qt ngoại tuyến. Đồng hồ bắt đầu trước khi lập yêu cầu và tính kỳ vọng. Sau thao tác, client phải nhận và giải mã ảnh, đối chiếu vùng liên quan với mẫu có sẵn, chọn nhánh rồi thực sự ghi lệnh tiếp theo vào ống. Lệnh tiếp theo cũng được xác nhận bằng sự kiện tại Qt.

| p95 (ms), 108 lần mỗi hàng | PNG toàn cửa sổ: gửi xong lệnh kế | Vùng ảnh: kiểm xong | Vùng ảnh: gửi xong lệnh kế | Qt nhận lệnh kế |
|---|---:|---:|---:|---:|
| Lưu, lệch +3 ms | 35,037 | 5,989 | 6,021 | 6,665 |
| Gõ, lệch +3 ms | 36,272 | 7,821 | 7,852 | 8,315 |
| Lưu, cùng lúc | 36,212 | 6,909 | 6,944 | 8,604 |
| Gõ, cùng lúc | 35,810 | 7,619 | 7,693 | 8,521 |
| Kéo 120 ms, lệch +3 ms | 156,074 | 129,726 | 129,911 | 130,407 |
| Kéo 120 ms, cùng lúc | 150,607 | 132,409 | 132,458 | 133,276 |

+3 ms là lịch gửi hai lệnh ngắn sau lúc hẹn kéo. Các phân vị được tính riêng, không cộng. Mỗi cấu hình có 6 lượt khởi động ghi riêng. Xem `timing.csv`, `events.csv`, `cold.csv`.

- **Ảnh đầu:** 26,45–32,63 ms trên sáu client của bản mới; chưa tính cấp box 462–575 ms. Bộ 192 mẫu có sẵn trước khi đo.
- **Kéo:** 6/6 yêu cầu chụp gửi giữa lúc giữ trên cùng kênh chỉ nhận ảnh sau khi thả. P95 sau thả đến gửi lệnh kế là 7,141 / 9,061 ms. Không có ảnh giữa đường.
- **Kiểm tra sai ảnh:** bộ thử độc lập với chữ gần giống và giá trị thanh trượt khác nhau xác nhận 27 lệnh kế thật. Sáu ca cuối bị chặn trực tiếp, không gửi thêm lệnh. 36 ca phát lại bị bác. Khi tiến trình tự thoát trong lúc lưu, kết quả UNKNOWN không kèm ảnh, kênh bị cách ly, không tự bấm lại.
- **Phạm vi:** vùng ảnh Qt 1024 × 640 so với mẫu đã biết. Cần kênh tin cậy và đúng font, bố cục. Một dòng báo lưu không chứng minh nội dung tệp; byte tệp được đối chiếu riêng. Băm không phải chữ ký. Không đo suy luận AI, nhận dạng giao diện lạ, màn hình vật lý, Windows, trình duyệt hay máy từ xa.

## Chạy lại

Giải nén trong thư mục riêng. Không cần cài dịch vụ hay mở kết nối mạng. Đã thử Debian 13 x86-64. Cần Python 3.11+, `/usr/bin/python3` với PyQt5, QtTest, Qt offscreen và Pillow, cùng Python gọi lệnh có Pillow và psutil. Các gói Debian: python3, python3-pyqt5, python3-pil, python3-psutil, fonts-dejavu-core, util-linux, patch, bubblewrap. Cần /proc, memfd, user namespace không đặc quyền và Bubblewrap hỗ trợ --disable-userns, --ro-bind-data. Không chạy root hoặc tắt cô lập. Không dùng Python -O.

Chạy trong thư mục chứa README này, chọn đầu ra mới bên ngoài thư mục nguồn:

```sh
python3 -I -B visual20.py check
python3 -I -B visual20.py patch-test
python3 -I -B visual20.py audit
python3 -I -B visual20.py smoke ../kiem-thu-moi
```

`check` kiểm băm, `patch-test` áp và hoàn tác trên bản sao, `audit` tính lại các bảng từ nhật ký và kiểm ca chức năng. `smoke` mở ứng dụng thử thật, chạy các nhánh thành công, sai ảnh, sự cố và 6 lượt đo mới (không kết luận p95). Xem `report.json` ở thư mục đầu ra. Chạy đủ 4 nhóm bằng `python3 -I -B visual20.py compare ../do-day-du`. Nếu mẫu không khớp, dừng và giữ nhật ký thay vì tự đo lại. Không ghi vào thư mục gốc; các ví dụ trong tài liệu thành phần chỉ dùng trên bản sao.

Để kiểm lại 1.368 ảnh thao tác, gồm khởi động, đặt ZIP bằng chứng nguyên vẹn cạnh thư mục đã giải nén rồi chạy:

```sh
python3 -I -B visual20.py evidence ../Aether-Visual20-Evidence.zip
```

`inputs.json` ghim mã băm của ZIP bằng chứng và mã nguồn. `opt/baseline` là B2, `opt/candidate` là Visual20. Kiểm `SOURCE.sha256` từng bản, không dùng tệp lịch sử BASELINE.sha256. Chi tiết mã: `opt/README.vi.md`; kiểm thử độc lập: `qa/README-VI.md`. Bài đo ở `measure/` so từng vùng hiệu ứng với mẫu; ví dụ `opt/episode.py` kiểm cả vùng trả về, là bài khác, không cộng vào p95.
