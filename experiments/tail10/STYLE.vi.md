# Thử thêm D: dùng chung stylesheet của QApplication

Phần bổ sung độc lập với 13 lượt trong README.vi.md. Thứ tự A6, D6, D7, A7; 202 lần mỗi thao tác cho mỗi bên. Chỉ chuyển stylesheet từ từng QWidget cấp cao sang QApplication ở D. Không dựng sẵn view và không dùng cắt ảnh ở đây. Cả hai bắt buộc SHA-256 toàn bộ ảnh 1024×640 khớp bộ chuẩn cũ ở mỗi lệnh: 2.564/2.564 frame đã so tại thời điểm chạy; 404 Save đúng cả file trước lệnh sau, 32 kiểm tra âm, đóng hết. Không lưu bản ảnh mới trong 4 lượt này; log bằng chứng lưu biên nhận và số đo, không thay cho kiểm lại từng ảnh khi chạy.

| A → D | Open | Type | Save |
|---|---|---|---|
| p50 ms | 7,393 → 7,269 | 4,982 → 5,117 | 5,977 → 6,174 |
| p95 ms | 16,725 → 13,748 | 10,607 → 11,203 | 12,346 → 13,223 |
| max ms | 47,631 → 28,509 | 27,468 → 35,846 | 34,253 → 28,225 |
| trễ >10 ms / 202 | 41 → 37 | 12 → 17 | 22 → 25 |

**Chưa đạt**. Phần từ lúc nhận yêu cầu Open đến ngay trước vẽ (gồm giải mã, khởi tạo và tạo khóa) p50 1,343 → 1,290 ms. D7 #93 riêng bước vẽ mất 16,516 ms (16,506 ms CPU tiến trình). Đỉnh RSS quan sát được của app và client 72.146.944 → 71.045.120 byte. Độ trễ cực đại khi giả lập 100 click cùng lúc là 685,212 → 699,244 ms với 198 → 197 lượt trễ trên 200. Chia sẻ stylesheet có vẻ giảm bộ nhớ nhưng không cải thiện đồng đều các thao tác. Không gộp so sánh với C vì khác chuẩn kiểm, tải và thời gian chạy.

Tổng hai phần: 17 lượt đo x 641 frame = 10.897 frame được kiểm, gồm 5 lượt C chỉ kiểm dải ở một số thao tác. 1.717 Save, 136 đối chứng âm, không tính lượt dựng chuẩn. Không phải thử nghiệm sản phẩm hoặc các desktop cách ly.

Kiểm log bổ sung:
```sh
/usr/bin/python3 -IB style_audit.py > checked-style.json
cmp checked-style.json style_summary.json
```

Để chạy mới, tại thư mục fresh đã sao chép *.py và original_hashes.json, sau build.py, chưa có style_runs:
```sh
/usr/bin/python3 -IB style_trial.py
/usr/bin/python3 -IB style_audit.py > style-result.json
```

Xem style.py so với instrumented.py, style_bench.py so với bench.py, style_runs/*/*.json, style_summary.json.
