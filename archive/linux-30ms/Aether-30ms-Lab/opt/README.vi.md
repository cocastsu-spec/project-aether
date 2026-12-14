# Aether · Thử nghiệm độ trễ đầu vào 30 ms

**Phạm vi:** ba tiến trình MCP có kịch bản, một bộ quản lý cấp ba ứng dụng ghi chú Qt riêng, chạy không màn hình và không mạng trên Linux. Không thử nền desktop hệ điều hành, website trực tuyến, tốc độ phản hồi của mô hình AI hay chuột vật lý. Đây là phép đo bổ sung của bên triển khai, không phải bài xoay vai độc lập của QA.

## Cách đọc phép đo

Đồng hồ đơn điệu trên cùng host. Điểm đầu: client chuẩn bị xong JSON-RPC, ngay trước khi ghi lệnh ra ống riêng. Điểm cuối: bộ nhận sự kiện của ứng dụng thấy nút Save bị nhấn, ký tự thật đầu tiên (không tính phím End), hoặc lần di chuyển đầu tiên đổi x khi còn nhấn chuột. Thời gian hoàn thành lệnh tách riêng. Không lấy thời gian chứng thực lệnh để thay cho độ trễ hiển thị và không coi đó là tốc độ đọc ảnh hay tốc độ ghi tệp bền vững.

Mỗi đợt khởi động ba ứng dụng thật, làm nóng ba vòng, sau đó 36 vòng. Cả ba cùng làm **một loại thao tác** trong từng nhịp: gõ → bấm lưu → kéo; mỗi thao tác chờ phản hồi rồi mới gửi lệnh tiếp. Giữa các nhịp có khoảng chờ đồng bộ, không phải phép đo khi hàng đợi đã bão hòa. Đối chiếu toàn văn tệp sau mỗi lần lưu. Chạy sáu đợt A → B → B → A → A → B. Mỗi ô dưới đây gộp 324 mẫu mỗi bản, tính phân vị theo thứ tự gần trên; số liệu gốc ở `runs/{base,new}-warm{,2,3}.json`. Không cộng số mẫu vào bài QA xoay vai.

| Tác vụ | p95 đến sự kiện A → B (ms) | p99 đến sự kiện B | p95 trả lời đủ A → B (ms) |
| --- | ---: | ---: | ---: |
| Bấm lưu | 1,994 → 1,530 | 2,219 | 11,250 → 4,414 |
| Gõ một chữ | 4,204 → 3,305 | 4,596 | 11,250 → 5,407 |
| Kéo 120 ms | 32,847 → 16,718 | 20,072 | 132,916 → 125,637 |

Đợt riêng lẻ có dao động: p95 bấm lưu đợt đầu tăng từ 1,05 lên 1,68 ms; không được nói mọi lần bấm đều nhanh hơn. Ba thao tác kéo trùng nhau ít nhất 101,85 ms ở B, tính từ khi cả ba có dịch chuyển thật đến lần nhả đầu tiên. Mỗi lần kéo B giữ chuột ít nhất 120,37 ms. **30 ms là mục tiêu tới lần phản hồi đầu, không phải hoàn tất cử chỉ kéo hoặc nhận ảnh.**

## Đã thay đổi gì và phải trả giá gì?

- `graphics/_qt_worker.py`: lịch di chuyển từ danh định 30 lên 60 Hz. Mốc tuyệt đối theo đồng hồ đơn điệu thay cho nhiều lần chờ làm tròn nối tiếp; không bỏ bước và không rút ngắn thời gian giữ. Kéo 120 ms: **4 → 8** lần dịch chuyển, 1.760 ms: **53 → 106**, 2.000 ms: **60 → 120**. Kéo 120 ms ở bài cùng vai đi 0↔85; quãng đầu từ 194 xuống 97 pixel. Đây là thay đổi thật ở nhịp lấy mẫu, **không** giữ nguyên số sự kiện. Kéo quá ngắn theo khoảng cách có thể chưa đổi tọa độ ở mẫu đầu do làm tròn pixel.
- `graphics/__init__.py`, `graphics/_qt_worker.py`, `rc2-agent-api/server.py`, `rc3-broker/broker.py`: lấy thông tin hiện thời không kèm lịch sử nếu chỉ cần văn bản hoặc con trượt, hoặc lấy 128 sự kiện gần nhất đúng hợp đồng cũ. Gọi trực tiếp không truyền giới hạn vẫn lấy nhật ký gốc tối đa 4.096 sự kiện. Không bỏ ảnh được yêu cầu, không thay khung hình bằng ảnh cũ.
- `rc3-broker/control.py`: mỗi kênh dùng cặp ống báo sẵn sàng riêng để đánh thức luồng đưa phản hồi thay vì chờ lần thăm dò 10 ms. Thêm hai descriptor mỗi kênh; không có hàng đợi chuột dùng chung. Đây chủ yếu là cải thiện **thời gian trả lời**, không giải thích được cả mức giảm của mốc nhận thao tác.
- Chi phí: ghi nhận nhiều callback hơn. Hai cặp thử đổi thứ tự với 42 cử chỉ/đợt từ 100 đến 2.000 ms cho cùng kết quả: **603 → 1.203** sự kiện di chuyển; phần danh sách sự kiện của các lượt đó nếu mã hóa JSON thu gọn tăng **58.503 → 109.455 byte**. Đây là kích thước danh sách sự kiện, không phải lưu lượng thực tế toàn kênh, ảnh hay CPU toàn hệ thống. Tất cả đường kéo đúng chiều, không lùi, kết thúc đúng đích và ba bên có giao nhau. Trường CPU từ RUSAGE_CHILDREN chỉ đếm những tiến trình hệ điều hành trả về, có thể chủ yếu là tiến trình bọc; không dùng nó để suy ra chi phí CPU của toàn bộ cây.
- Giữ giới hạn 128 sự kiện công khai: ở 2.000 ms, có 120 vị trí khác nhau cùng 2 mốc nhấn/nhả, đủ chỗ. Thử cả đọc lại tệp UTF-8 và nhật ký gốc dài hơn 128 mục. Xem `runs/limits.json` và `runs/sweep-*.json`.

## Tái lập

Dùng host Debian 13 x86-64 được phép chạy user namespace, bộ công cụ Qt5, Bubblewrap, util-linux và Python hệ thống. Không dùng dữ liệu thật. `SOURCE.sha256` ghim mã hiện hành từng cây; `BASELINE.sha256` chỉ là dấu vết nguồn lịch sử RC3. A và B không thay đổi cây gốc. `PERF30.patch` chứa thay đổi mã nguồn cùng manifest, không cần áp dụng nếu đã có cây candidate.

```sh
(cd baseline && sha256sum -c SOURCE.sha256)
(cd candidate && sha256sum -c SOURCE.sha256)
/usr/bin/python3 -I -B summarize.py > replay-summary.json
cmp summary.json replay-summary.json
/usr/bin/python3 -I -B compare.py baseline re-run-baseline.json 36
/usr/bin/python3 -I -B compare.py candidate re-run-candidate.json 36
/usr/bin/python3 -I -B gesture_sweep.py candidate re-run-sweep.json
/usr/bin/python3 -I -B limits.py
(cd candidate && /usr/bin/python3 -I -B triad.py ../runs/re-run-fault --exercise-fault)
(cd candidate && /usr/bin/python3 -I -B triad.py ../runs/re-run-control)
```

Cổng ba ứng dụng có nhánh mất worker Qt thử nghiệm và nhánh bình thường; cả hai kiểm luân phiên thao tác, phạm vi quyền, kênh đọc chậm và dọn hồ sơ/tài nguyên. Trong nhánh lỗi, tiến trình thử tự thoát với mã 73 khi lưu, không dùng PID để phát tín hiệu tới tiến trình khác. Lệnh chưa biết kết quả không được tự chạy lại. Xem `runs/candidate-{fault,control}/report.json` và `SHA256SUMS`. Chỉ kết luận trong phạm vi ứng dụng thử.
