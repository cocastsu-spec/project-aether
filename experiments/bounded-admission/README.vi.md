# Aether: xếp lượt mở hai view, tính cả thời gian chờ

**Chưa đạt 10 ms. Không nên bật mặc định độ lệch cố định 2 ms.** Mỗi lượt thử dùng một app Notes Qt offscreen, hai tiến trình C riêng và một bộ điều phối trên Linux. Việc luân phiên view được mở trước phân chia lượt đều hơn, nhưng số lượt Save → click kế quá hạn **tăng**. Chưa sửa sản phẩm. Đây không phải hai desktop độc lập, thử Windows, phép đo thị giác/suy luận của AI hay chứng minh giới hạn cứng tài nguyên.

## Phép so sánh

Cùng mã app, ảnh chuẩn và khách, chạy A1 → B1 → B2 → A2. Mỗi lần có 12 vòng khách 1 giữ ảnh, tiếp theo 24 vòng hai khách tranh lượt, cuối cùng một vòng mỗi khách mất xác nhận Save có chủ ý. **Chỉ thay lịch mở ở 24 vòng tranh lượt**. A: cho cả hai gửi từ cùng mốc hẹn. B: từ cùng mốc, giữ lại quyền gửi của khách thứ hai 2 ms, đổi thứ tự ở vòng sau. Chi phí từ mốc hẹn đến khi thật sự gửi vẫn bị tính. Giới hạn một ảnh chưa được ACK trên mỗi kênh; không gộp, bỏ hay thử lại thao tác ghi, cũng không cắt bỏ lượt trễ tự nhiên. Độ lệch là cơ chế xếp lượt ở phía khách của bài thử, không phải thuật toán lập lịch cưỡng chế trong app.

| Chỉ số ở vòng tranh lượt | A: đồng thời | B: lệch 2 ms |
|---|---:|---:|
| Hai chuỗi giao nhau | 48/48 | 48/48 |
| Số lần app đọc lệnh mở khách 1 / khách 2 trước | 45 / 3 | 23 / 25 |
| Cả hai mở đúng trong 10 ms | 29/48 | 37/48 |
| Mở quá 10 ms / 96, từ mốc chung | 27 | 16 |
| Mở p50 / p95 / max, ms | 5,755 / 28,585 / 53,611 | 5,233 / 17,088 / 23,555 |
| Hành động quá 10 ms / 288 | 70 | 63 |
| Hành động p50 / p95 / max, ms | 5,998 / 20,036 / 120,368 | 5,078 / 18,544 / 46,824 |
| Click vào ô → Qt nhận nhập, quá 10 ms / 96 | 33 | 15 |
| Nhập → Qt nhận Save, quá 10 ms / 96 | 17 | 19 |
| Save → Qt nhận click tiếp, quá 10 ms / 96 | 20 | 29 |
| Sau khi đã xác minh Save → Qt nhận click, quá 10 ms / 96, max | 3; 91,152 ms | 2; 11,274 ms |

Mở là từ mốc chung tới ảnh đã xác minh của view trên một app ấm có sẵn hai cây widget. B: nếu tính từ lúc khách tự bắt đầu gửi thì chỉ thấy 11 lượt trễ, bỏ sót 5. Trong B, khách đi trước có 6/48 lượt mở trễ, khách chờ thêm có 10/48; thứ tự dự kiến khớp 47/48 lần. Tạo app nguội đến ảnh đầu trước khi tạo pool và khởi chạy khách mất 683,106 / 203,447 / 349,493 / 137,002 ms theo thứ tự chạy.

Hành động là từ đầu yêu cầu hiện tại, qua ảnh đúng (và byte đúng khi Save), tới sự kiện cuối của thao tác tiếp ở Qt eventFilter, không phải lúc thao tác tiếp đã vẽ xong. Một cặp có 2 × 3 hành động. Không tính mở → click đầu vào nhóm 288. P95 lấy hạng ceil(0,95 × n). Đây là 4 lần chạy quan sát trên máy dùng chung, không có đối chứng tải máy: ngay hai lần cùng B cũng có 43 và 20 lượt hành động trễ / 144. Không kết luận chênh lệch là do duy nhất cách xếp lượt.

**Tách đuôi trễ.** Ở B, 36/63 hành động trễ có đoạn dài nhất là từ lúc khách bắt đầu gửi đến lúc app đọc lệnh hiện tại hoặc lệnh kế. 22/63 có đoạn dài nhất ở khâu app xử lý → vẽ xong. Trong lượt B1, vòng 14, khách 2, tổng 46,824 ms gồm 13,089 ms xử lý/vẽ và 24,629 ms chờ app đọc lệnh kế. Đây là thời gian tường, gồm cả khả năng tiến trình không được CPU; chưa quy được cho riêng Qt. Giảm tranh lượt mở không chặn được các đuôi này. Nên xử lý chi phí vẽ và độ trễ hàng đợi thay vì gộp các lệnh làm thay đổi trạng thái.

## Kiểm chứng công việc, không đánh đồng lỗi và thành công

- Trên cả 4 lần: 48/48 ảnh nhập của khách 1 vẫn đúng sau khi giữ ít nhất 50 ms. Tính từ lúc bắt đầu giữ đến **hạn cố định 50 ms**, khách 2 đã xác minh cả Save và byte 46/48 lần, Qt nhận click kế 46/48, xác minh luôn ảnh click kế 43/48. Nếu dùng lúc khách 1 thực sự đọc ảnh thay vì hạn cố định, số cuối thành 44/48. Lịch hai nhóm ở vòng giữ như nhau, không phải lợi ích của lệch 2 ms.
- Tổng 288 Save có xác nhận và đúng byte (48 vòng giữ + 96 vòng tranh lượt, mỗi vòng 2 tài liệu). Thêm 8 lần ghi đúng nhưng chủ ý mất phản hồi sau ghi, trạng thái UNKNOWN; thử lại cùng số lệnh bị DUPLICATE 8/8, không ghi lần hai. Không tính 8 lần này là thành công có xác nhận. 56 BUSY (48 thử ghi đè lúc giữ và 8 ACK sai), 8 STALE và 8 WRONG đều là đối chứng âm, không coi là thành công. Không có từ chối tự nhiên. Mỗi lần kết thúc có 37 + 37 lượt ghi, đóng hết view, tệp tạm được dọn, ba tiến trình con đã trả mã 0. Không thử fsync hay khôi phục qua sự cố máy.
- Mỗi khách có một vùng chỉ đọc riêng 1024 × 640 × 4. App vẽ toàn khung; xác minh SHA-256 của ba dải y [104,168), [204,274), [490,554), gồm nhãn, generation, nội dung và trạng thái, không kiểm từng pixel ngoài ba dải ở mọi lượt. Chuẩn dựng từ một phiên riêng cùng app đã thoát trước đo, không thay thế oracle chức năng độc lập. Mỗi tệp peer-*.saved ghép byte thật khách đọc lần đầu sau ghi. Bộ điều phối kiểm lại file và kiểm B không đổi sau đóng A. Các client hợp tác dùng chung UID, không biên an ninh OS.
- RAM thập phân, lấy mẫu sau từng pha và khi cả hai view còn sống, gồm app, bộ điều phối, cả hai khách. Đỉnh tổng RSS/PSS qua các lần: **67,719 / 52,387 MB**. Mức tăng tối đa trên app + bộ điều phối đã có ảnh đầu: **13,492 / 4,831 MB cho cả hai**; không suy ra trần 10 MB mỗi view. RSS có thể đếm trùng, PSS chia trang chung, không đo toàn bộ kernel/page cache hay đỉnh giữa các mốc lấy mẫu. Không áp hạn mức cgroup.

## Nguồn và cách chạy lại

Cơ sở: Aether-Two-Client-Gate.zip SHA-256 cce01006e4ce501c6d42b44807611e682d6265a1bd72a5b21a5c3755e878fcf5, nhánh ROI. dual.py và audit.py không đổi. patch.py ghi lại đúng biến đổi run.py và peer.c trên bản gốc; không chạy patch.py trên bản đã sửa ở đây. Mã ứng dụng dual.py SHA-256 edcb4c9b7e4de2e4a6548d058b7b4a2e6a65412592030e8320f0c99a0e730bc1. Cần Linux, GCC, libcrypto cùng header, Python hệ thống với PyQt5/Pillow, font DejaVu Sans. Xem env.txt. Không dùng -O của Python hoặc -DNDEBUG của C.

Kiểm tra ngoại tuyến trong thư mục đã giải nén (không cần chạy app):
```sh
set -eu
sha256sum -c SHA256SUMS
/usr/bin/python3 -IB audit.py runA1 runA2 | cmp - runA.json
/usr/bin/python3 -IB audit.py runB1 runB2 | cmp - runB.json
/usr/bin/python3 -IB deadlines.py run | cmp - deadlines.json
/usr/bin/python3 -IB tails.py run deadlines.json | cmp - tails.json
```

Đo mới với tên chưa tồn tại:
```sh
set -eu
sh replay.sh fresh
/usr/bin/python3 -IB deadlines.py fresh > fresh-deadlines.json
/usr/bin/python3 -IB tails.py fresh fresh-deadlines.json > fresh-tails.json
```

Mỗi trace: generation, khách, lệnh, trạng thái, số ảnh, tổng ghi, đầu yêu cầu, đã gửi, app đọc, sự kiện Qt, vẽ xong, khách nhận, bắt đầu đọc ảnh, xác minh xong, SHA vùng ảnh. Mốc ns CLOCK_MONOTONIC; 0 khi không có mốc. trial.json ghi mốc hẹn, giữ, PID, mẫu RAM và SHA nguồn. runA/B.json là kiểm toán gốc (paired.open_verified tính từ phía khách, paired.wake_to_verified tính từ mốc chung). deadlines.json tách riêng mốc chung và hạn cố định; tails.json phân kỳ trễ tự nhiên. PNG là bản nén không mất dữ liệu từ ba ảnh BGRA minh họa mỗi lần; ảnh thô tạm và binary biên dịch không đưa vào ZIP.
