# Hướng tích hợp tiếp theo · chưa triển khai trong gói này

1. Chọn một chủ sở hữu duy nhất cho mỗi phiên. Cổng agent và UI cùng gửi yêu cầu vào người quản lý đó, thay vì khởi tạo hai Fleet độc lập. Kiểm tra ánh xạ danh tính và thế hệ bằng thử nghiệm chuyển quyền và thu hồi.
2. Hiệu chuẩn lại cho ứng dụng 800 × 500 đang thực sự dùng. Không thay thế bằng số liệu đo trên 1024 × 640. Ghi nhận mức dùng của cả nhóm tiến trình thay vì chỉ tiến trình giám sát.
3. Đặt chỗ tài nguyên trước khi tạo; chuyển sang trạng thái sẵn sàng chỉ sau khi nhận phản hồi và ảnh thật. Không nhả phần đã đặt khi chưa có bằng chứng đã dọn; kiểm thử lỗi ngay ở mỗi điểm chuyển trạng thái.
4. Khi bên điều khiển mất kết nối, yêu cầu xác nhận mới từ tiến trình giữ phiên. Nếu nhận lại cùng ID tác vụ, trả kết quả đã có thay vì gõ hoặc nhấp lần nữa. Nếu chưa biết kết quả, chặn tác vụ ghi mới và hiển thị trạng thái đó ở UI lẫn API.
5. Chỉ gọi là đã tích hợp khi cùng một bản cài chứng minh: tạo qua API, thấy cùng box trên giao diện, quan sát sửa đổi, mất và nối lại kết nối, ngăn thao tác trùng, tự thu hồi và chứng minh không ảnh hưởng box bên cạnh. Chạy lại độc lập trên môi trường Linux tương thích trước khi xét desktop và trình duyệt.
