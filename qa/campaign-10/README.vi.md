# Aether · 10 bài kiểm chứng lúc 16:07, ngày 13/12/2026
**1 PASS, 2 FAIL, 4 BLOCKED, 3 NOT TESTED. Chưa nghiệm thu sản phẩm.** Thay sổ 15:58 và 16:00, không sửa bằng chứng cũ. Mỗi bài kết luận trên bản và phạm vi nêu tại dòng đó. Không suy ra một bản duy nhất đã có tất cả tính năng.

| Bài | Trạng thái | Căn cứ và giới hạn |
|---|---|---|
| 01 · Môi trường | BLOCKED | RC3-B cài mới có ba ứng dụng Qt thật, 11 ảnh và ba tệp khớp. Chưa có ba desktop độc lập: máy từ chối tạo socket X11. |
| 02 · Ba agent | BLOCKED | Bản cài không cấp được cùng lúc trình duyệt, ứng dụng kéo-thả/resize và ứng dụng có menu/cuộn. Không thay bằng ba luồng kịch bản. |
| 03 · Nhiễu chéo | NOT TESTED | Chưa chạy đủ với nhiều agent trực tiếp. Ba ứng dụng Qt thử bằng kịch bản, gõ giao 231,95 ms, kéo giao 450,71 ms; không thấy lẫn dữ liệu kể cả QClipboard cục bộ. Không phải clipboard desktop. |
| 04 · Tauri | BLOCKED | Đã biên dịch Rust + Tauri thật. X11 bị EPERM, chạy đối chứng trong Box Qt thoát 101 khi mở GTK, chưa thấy webview. Cả ba lượt đều đã dọn. |
| 05 · Web | BLOCKED | RC3-B báo browser=false. Hai Chromium ngoại tuyến tách riêng đã thử nhập, kéo-thả, điều hướng và đổi bố cục; chưa được sản phẩm cấp, chưa xác nhận cookie qua HTTP. |
| 06 · Ảnh và phim | PASS | Visual20, API điều khiển cục bộ, ba ứng dụng Qt đi kèm. Kiểm 12 PNG, 84 khung từ ba MP4 và 21 đối chứng sai. Thời gian quay giao 2,674 giây, mỗi ảnh cách khung khớp gần nhất tối đa 66,411 ms. Không thấy lẫn mã. Không chứng minh quay desktop, MCP hoặc UI. |
| 07 · Sự cố | FAIL | Visual20 gốc báo running sau khi ứng dụng đã thoát mã 73, tái hiện bốn lần, một lần qua MCP. Hai lần kiểm độc lập bản sửa 46d97e82… đã phân biệt ứng dụng chết và Box còn giữ tài nguyên. Hai Box kia lưu tiếp, tạo lại sạch. Chưa chứng minh phục hồi toàn Box hoặc có bản sửa đã phát hành. |
| 08 · Tài nguyên | NOT TESTED | Chưa xác định sức bền hoặc số desktop ổn định. Đã đo tải Qt ngắn ở 1, 2, 4, 8, 10, 11 Box, đo bổ sung CPU cả vòng ghi đến 10 Box, kiểm 61 phim/1.159 khung. Không thấy GPU khả dụng. 11 là mốc đã thử, không phải sức chứa. |
| 09 · Người mới | FAIL | Chạy được kịch bản từ README Visual20 nhưng không tìm được cách tạo Box đầu tiên. Thiếu phiên đồ họa còn chặn thao tác trực tiếp. |
| 10 · Dùng thật | NOT TESTED | Chưa kiểm phần mềm khác qua môi trường Aether do nhiều agent trực tiếp điều khiển. Không tính thử nghiệm chuyển tiếp thao tác trên app mẫu. |

**Kiểm lại:** giải nén, chạy `python3 -I -B check.py` với Python 3.11+, Pillow, FFmpeg và FFprobe. Lệnh kiểm mã băm, đối chiếu các bản tóm tắt và giải mã lại toàn bộ bằng chứng bài 06. Xem ba video gốc cùng hướng dẫn trong `Aether-Test06-3Box.zip`. Không chạy lại ứng dụng của các bài còn lại. `ledger.json` ghi tệp dùng cho từng kết luận và điều kiện còn thiếu.

**Phiên bản:** ZIP RC3-B beccc42c…, ZIP Visual20 e9ab4f36… với danh mục nguồn 48d3f6fb…, bản thử Tauri dùng 580fa093…, bản sửa 07 dùng 46d97e82…. Các mã đầy đủ trong support/05-public.json, 04-boot.json và 07-controls.json. Bản lưu không có lịch sử Git, không gán commit giả.
