# Đối chiếu Aether Live01

Xem Aether-Live01-QA.pdf trước. Hình nguyên bản ở live01/. Các tệp live1-X.txt, live2-X.txt, probe-X.txt ghi lại kết quả từng bước, gồm cả phần khuất khi ô nhập cuộn ngang.

- independent.jsonl: sáu quyết định và ba nhận xét được mỗi tác nhân gửi trực tiếp cho bên kiểm tra sau khi đã giao quyết định cho bên trung chuyển. Giữ nguyên nội dung JSON để đối chiếu. Đây không phải chữ ký xác thực người đưa quyết định.
- result.json: kết quả tính lại từ nội dung trên, 149 bản ghi thao tác, 18 ảnh và 9 bản chụp tệp. Vai trò và mã thẻ được đối chiếu riêng. Cả 6 hướng gọi nhầm box đều bị từ chối. Sau khi đóng kênh, số khoản tài nguyên còn dự trù giảm 3 → 2 → 1 → 0. Kết luận dọn dẹp dựa trên mã nguồn và biên bản đã chốt, không phải một phiên quan sát hệ điều hành thứ hai.
- live01/review-A.json: trên ảnh cuối trước khi lưu, A mới có 4 lần lưu. Lần thử thứ 5 đã thay đổi tệp rồi ứng dụng chủ động thoát với mã 73 trước phản hồi. Kết quả qua kênh điều khiển vẫn là UNKNOWN. Không tự bấm lại. B và C thực hiện thao tác mới sau khi xác nhận A đã thoát. Ảnh chụp sau lưu của B và C ghi đúng phiên bản 6 và 3.
- candidate/ và LIVE.vi.md: mã thử và hướng dẫn gốc. Các tác nhân không trực tiếp sở hữu ba kênh. Một bên trung chuyển nhập nội dung vào terminal của họ rồi chương trình chuyển lịch thực hiện sang ba client MCP riêng biệt. Không dùng bằng chứng này để suy ra khả năng tự dùng desktop, kết quả thời gian phản hồi, hoặc các mô hình suy luận cùng lúc.

Chỉ để đọc kết quả, không cần khởi chạy phiên mới. Chạy ở thư mục đã giải nén với Python 3.11+ có Pillow:

    python3 -I -B verify_live.py .

Trên Windows có thể thay python3 bằng py -3. Chương trình chỉ đọc tệp, không mở thiết bị đầu cuối, gọi mạng hoặc khởi động ứng dụng. Kết quả phải khớp result.json. verify_live.py được viết riêng cho các giá trị băm, ảnh và bản ghi của Live01; nó không phải chương trình kiểm tra cho một phiên bất kỳ.
