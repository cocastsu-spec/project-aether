# Aether · Kiểm tra mốc 30 ms

**Kết luận:** trong thử nghiệm Qt ngoại tuyến này, p95 từ khi client gửi lệnh đến lần đầu thanh trượt đổi tọa độ khi đang giữ nút giảm từ **32,633 xuống 16,776 ms**. Cử chỉ vẫn kéo đủ 120 ms. Mốc 30 ms **không** phải thời gian hoàn tất lệnh, nhận ảnh đã giải mã hay nhìn thấy thay đổi trên màn hình vật lý.

Đây là gói kỹ thuật riêng để kiểm tra và chạy lại, không phải trình cài desktop. Một bộ quản lý cấp ba ứng dụng ghi chú Qt 1024 × 640 cho ba tiến trình khách chạy kịch bản, qua ba kênh MCP stdio riêng. Không có ba mô hình tự suy luận, Internet trong ứng dụng, phiên Windows, trình duyệt hay điều khiển chuột máy chủ.

## Đọc kết quả đúng mốc

Phép đo chính: ba client đổi vai bấm/gõ/kéo, sáu vòng làm nóng, 108 vòng đo mỗi bản. Cử chỉ kéo được gửi trước; lịch bấm và gõ sau 10 ms để cả hai xảy ra trong lúc giữ. Mỗi độ trễ tính từ **chính lệnh đó**, ngay trước khi ghi JSON-RPC vào ống. Toàn bộ các cột dưới đây là p95 tính riêng, đơn vị ms.

| Tác vụ | Sự kiện A | Sự kiện B | Nhận trả lời B | Nhận dòng chứa PNG B | PNG đã giải mã, kiểm và ghi B |
|---|---:|---:|---:|---:|---:|
| Bấm Save, lúc ứng dụng nhận nhấn | 1,471 | 1,337 | 3,938 | 24,463 | 31,138 |
| Nhập một ký tự, bỏ phím End | 3,629 | 2,705 | 4,272 | 24,581 | 32,352 |
| Kéo, đổi tọa độ khi còn nhấn | 32,633 | 16,776 | 123,900 | 142,641 | 149,885 |

A là mã gốc, B là bản tối ưu. Ở B, 0/324 sự kiện đích vượt 30 ms trong lượt này, nhưng mốc ảnh đã giải mã và ghi vượt 30 ms ở 11/108 lượt bấm, 11/108 lượt gõ và 108/108 lượt kéo. Phép đo không bao gồm suy luận AI, khởi tạo ứng dụng, mạng hay hiển thị của hệ điều hành. Không cộng các phân vị để ước lượng tổng.

**Đối chứng cùng mốc gửi:** không chủ ý lệch 10 ms. p95 lần chuyển động đầu 33,029 → 18,669 ms. Ở B chỉ 4/108 lần cả bấm và gõ cùng lọt trong khoảng giữ nút, so với 108/108 khi lệch 10 ms; hai thao tác ngắn có thể tới trước lúc nhấn giữ. Đây là các lần chạy ngắn trên máy Linux dùng chung, không phải thử bão hòa hay cam kết tốc độ trên máy khác.

## Tự đối chiếu không cần chạy Qt

Giải nén ZIP vào thư mục riêng và mở terminal trong `Aether-30ms-Lab`. Dùng Python từ 3.11. `check` chỉ cần thư viện chuẩn. `audit` cần thêm Pillow để đọc ảnh. Mọi lệnh kiểm thử đều dùng `-B` để không tạo cache trong gói. Mã băm kiểm tra tính toàn vẹn, không phải chữ ký.

```sh
python3 -I -B aether.py check
python3 -I -B aether.py audit
python3 -I -B aether.py patch-test
```

`audit` tính lại dữ liệu từ vết thời gian, chữ và biên nhận, đối chiếu hai tệp CSV, kiểm ảnh kèm theo và thử 12 mẫu sai có chủ đích. Bảy mẫu sai liên quan phép đo; năm mẫu sai về mã thoát, hoàn trả tài nguyên, cấp trùng, đồng hồ và byte lưu được đặt vào bản sao tạm rồi tính lại mã băm để buộc bộ kiểm tra xét **nội dung**. [Kết quả đã ghi](audit.json). `patch-test` cần lệnh `patch`; lệnh áp bản vá trong thư mục tạm từ A rồi so từng tệp với B, không sửa hai cây gốc.

## Cài riêng và chạy lại trên Linux

Đã thử trên Debian 13 x86-64 đã có sẵn Python hệ thống 3.13.5, Qt 5.15/PyQt5, Pillow, Bubblewrap 0.12, util-linux và phông DejaVu. Cần `/usr/bin/python3` có PyQt5, QtTest, plugin offscreen và Pillow; `unshare`, `bwrap`, `patch`, các namespace người dùng, mạng, PID, thư mục tạm riêng và `/proc`. Không cần X11. Cần quyền tạo namespace không đặc quyền theo chính sách máy. Không hạ bảo vệ nếu môi trường từ chối.

Lệnh `python3` dùng cho bộ kiểm thử phải có Pillow và psutil. Nếu chưa có, chuẩn bị môi trường ảo bên ngoài gói từ nguồn phần mềm bạn tin cậy. Máy kiểm thử dùng riêng Python 3.12 với Pillow 13.0.0 và psutil 7.2.2; `/usr/bin/python3` dùng Pillow 11.1.0. Có thể dùng cùng một Python nếu đủ phụ thuộc. Trình cài chỉ chép tệp đã kiểm, không thay đổi hệ thống.

```sh
python3 -I -B aether.py install "$HOME/Aether-30ms"
cd "$HOME/Aether-30ms"
python3 -I -B aether.py replay "$HOME/Aether-30ms-check"
```

Mỗi thư mục đích phải **chưa tồn tại và nằm ngoài bản cài**. Lệnh trên chạy một lượt thường, một lượt lỗi, kiểm tra cử chỉ ở A và B, rồi chạy ngắn sáu mẫu mỗi thao tác sau sáu vòng làm nóng. Lượt ngắn chỉ xác nhận đường chạy, không thay cho 108 mẫu. Để chạy lại đủ bốn cấu hình:

```sh
python3 -I -B aether.py replay "$HOME/Aether-30ms-full" --full
```

Mở `report.json`, `observations.csv` và `percentiles.csv` ở thư mục mới. `REPLAY_COMPLETED_NOT_A_LATENCY_GUARANTEE` nghĩa là các bước đối chiếu hoàn tất. Hãy đọc p95 thực tế, không suy ra mọi thao tác đều dưới ngưỡng. Không ghi dữ liệu thật: vết sự kiện chứa cả chữ, ảnh và nội dung tệp thử. Lượt thử lỗi chỉ cho một ứng dụng ghi chú tự thoát sau khi ghi, trước khi xác nhận. Lệnh đó phải thành UNKNOWN, không tự gửi lại, hai ứng dụng còn lại tiếp tục làm việc. Dữ liệu hồ sơ tạm không tồn tại sau khi đóng.

## Điều gì đã thay đổi?

- Nhịp nội suy di chuyển danh định tăng từ 30 lên 60 Hz theo các mốc thời gian tuyệt đối. **Số lần di chuyển có thay đổi:** 4 → 8 khi kéo 120 ms; 53 → 106 khi kéo 1.760 ms; 60 → 120 khi kéo 2.000 ms. Ở bài quét 42 cử chỉ, lượng sự kiện di chuyển là 603 → 1.203. Không suy ra CPU hoặc băng thông giảm. Di chuyển quá ngắn có thể làm tròn về cùng tọa độ ở mẫu đầu.
- Các lượt chỉ đọc giá trị không còn sao chép toàn bộ lịch sử. Trả lời công khai vẫn có tối đa 128 sự kiện; lịch sử nội bộ tối đa 4.096. Kéo hai giây giữ đủ nhấn, 120 bước và thả. Nhập 128 ký tự giữ đủ 128 ký tự, nhưng phím End không sinh văn bản trước đó nằm ngoài cửa sổ, giống bản cũ.
- Mỗi kênh có cặp ống báo sẵn sàng, không cần chờ vòng thăm dò 10 ms mới gửi trả lời. Đây là so sánh cả gói thay đổi, không phải phép tách đóng góp của từng sửa đổi.

## Bản đồ bằng chứng

- [Mã băm, tệp đã đổi](SOURCES.json) · [bản vá áp với -p1](opt/PERF30.patch). `opt/baseline/` và `opt/candidate/` là hai cây hoàn chỉnh của thử nghiệm. Dùng `SOURCE.sha256` trong từng cây. `BASELINE.sha256` chỉ là nguồn gốc RC3-B cũ. Không cần tải lại kho mã hay áp bản vá vào gói.
- [Số liệu thô theo từng mẫu](observations.csv) · [p50, p95, p99, tối đa và số lần vượt 30 ms](percentiles.csv) · [phép đo độc lập](measure/README.vi.md). Có 1.296 mẫu tính giờ, không gộp với các lượt phát triển. Cột `event` kết thúc ở sự kiện Qt, `receipt` ở dòng trả lời, `png_after_action` ở dòng ảnh của lần capture tiếp theo, `png_decoded` sau khi đã xử lý và ghi ảnh. Dùng đồng hồ đơn điệu cùng máy, đơn vị ms trừ các cột `_ns`. p95 là hạng 103/108.
- Cả 1.380 ảnh gốc đã được kiểm tại nơi đo. Bản gọn mang 48 ảnh mẫu của phép đo, toàn bộ mã băm và nhật ký JSONL. Xem [ví dụ](measure/candidate120/frames/A-6.png), [kết quả chính](measure/candidate120/summary.json) và [đối chứng](measure/candidate120_sync/summary.json).
- [Hồi quy độc lập](qa/README-VI.md) · [phép thử lỗi và đối chứng](qa/recheck.json) · [các cử chỉ và cửa sổ lịch sử](qa/trace_check.json). Tệp thử được xác minh khi phiên còn sống, không phải bảo đảm ghi bền qua sự cố máy.
- [Các lượt phát triển bổ sung](opt/README.vi.md), [dữ liệu gộp riêng](opt/summary.json). Hướng dẫn thành phần dùng đường dẫn tương đối của từng thư mục. Nếu chạy các ví dụ cấp thấp có tạo tệp, dùng **bản sao làm việc khác**, vì `check` từ chối tệp ngoài danh mục. Các lệnh `aether.py` ở trên giữ nguyên bản cài.
