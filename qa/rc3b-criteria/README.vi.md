# Aether · Kiểm định 12 tiêu chí nghiệm thu

**Chưa nghiệm thu sản phẩm.** Bằng chứng đủ mạnh để kết luận ba phiên ứng dụng Qt nhận thao tác chồng thời gian. Chưa có một bản cài nào chứng minh ba agent vận hành ba máy độc lập qua cùng một hệ thống. Quan trọng hơn, **RC3 trả hai biên nhận `OBSERVED` nhưng nối sai nội dung**: chuỗi mới chèn sau 56 ký tự thay vì cuối 80 ký tự. **Tạm dừng phát hành RC3** (mã nguồn 53f49b7c…).

**Mốc kiểm tra:** 13/12/2026, 08:03 UTC. Đối chiếu mục 17, dòng 712–725, bản gốc *Văn bản đã dán(3).txt*. Tôi kiểm tra mã băm, đọc trạng thái ứng dụng, tính lại khoảng giao, giải mã video và so tệp lưu. Đây là kiểm toán chứng cứ đã ghi, không phải một lượt chạy tải mới. Mã nguồn, SHA-256 và đường dẫn chính xác ở [đối chiếu dữ liệu](evidence.json).

## Cập nhật 15:05 ngày 13/12/2026 (giờ Việt Nam)
 
- [Ảnh lỗi](RC3/append-ui/panel.png) và [dữ liệu đầy đủ](RC3/append-ui/report.json): mong đợi `…7890suffix`, thực tế `…3456suffix7890…`. Cả hai chuỗi đều dài 86 ký tự.
- **Thử sức bền RC3: không đạt.** [Báo cáo](RC3/soak/result.json) và [nhật ký](RC3/soak/events.jsonl) cho thấy chỉ 9 vòng hoàn tất trong 60 vòng dự kiến. Dừng ở vòng 10 sau 92,041 giây; dọn sạch. Điều kiện `wrong-box state` kiểm tra đồng thời nội dung và số lần bấm. Không đủ căn cứ kết luận rò dữ liệu giữa hai box hay quy nguyên nhân cho lỗi Append.
- **Bản sửa RC3-B: đang kiểm tra.** [Một mẫu kiểm tra riêng](RC3-B-early/append/report.json) với mã broker `070de54d…` nối đúng ở vị trí 80. Chưa nghiệm thu bản sửa, chưa có kết quả sức bền của bản sửa tại mốc này.

## Bằng chứng có sức nặng nhất

- **Ba vai trò, cùng mẫu ứng dụng.** Trong 745,204 ms từ lần bấm đầu đến lần thứ năm, hai ứng dụng khác ghi **12 lần đổi thanh trượt và 5 thay đổi văn bản**. Tôi kiểm mã nhận diện trên cả 129 khung gốc. Tác vụ do từng agent chọn, chương trình đồng bộ rồi thi hành. Các tệp không tự xác thực danh tính mô hình. Nhật ký, ảnh và video bên RC2-B giống từng byte với lượt này, **không phải lần lặp độc lập**.
- **Một phiên RC3.** Một client MCP và một bảng Qt điều khiển cùng nhóm ứng dụng. Ở lượt kiểm UI độc lập, 6 sự kiện phím trong 0,204 ms nằm giữa các lần di chuyển kéo dài 1,857 giây ở box khác. Đây là nhập tự động, không phải thử nghiệm với người dùng.
- **Trình duyệt thật, thử riêng.** Hai Chromium nhận thao tác với hai trang HTML tự sinh, thời gian sự kiện trùng 302,6 ms; B lưu lần nữa sau khi A đóng bình thường. Không suy ra độ trễ từ bài gõ có chèn thời gian đợi. Bản thử profile trình duyệt dùng lại giao diện client RC3 nhưng có bộ điều khiển riêng. Chưa điều khiển trang trực tuyến qua Fleet.

## Đối chiếu từng yêu cầu

| # | Đánh giá | Điều đã thấy và điều không được suy ra |
|---|---|---|
| 1. Máy độc lập chạy đồng thời | Một phần | Ba tiến trình Qt, ba hồ sơ. Chưa có ba chủ thể được cấp quyền riêng cùng quản lý trong một Fleet. |
| 2. Môi trường đồ họa riêng | Một phần | Mỗi box vẽ được một ứng dụng Qt ngoài màn hình. Thử tạo socket Unix cho desktop bị từ chối trên host này. Chưa có desktop đa cửa sổ hay bằng chứng Windows. |
| 3. Nhập không phải đợi thiết bị chung | Đạt trong mẫu Qt | Có tiến triển xen kẽ ở ứng dụng đích; không chỉ đếm phiên. Chưa kiểm con trỏ, tiêu điểm và clipboard giữa desktop, hoặc ba agent qua RC3. |
| 4. Ứng dụng và website thật | Một phần | Qt và Chromium có nhận đầu vào. Firefox RC1 chỉ kết xuất trang cục bộ. Chưa thử ứng dụng bên thứ ba và website được phép trên cùng bản cài. |
| 5. Ảnh, video đúng máy | Đạt trong mẫu cũ | Mã màu theo box và tác vụ khớp video gốc. RC3 có ảnh, không có đường quay video tích hợp tương đương. |
| 6. Một box hỏng không làm hỏng box khác | Một phần | Xóa có chủ đích và dừng tiến trình thử có đối chứng. Mất xác nhận ở RC3 là lỗi giả lập. Chưa chứng minh hai box vẫn ghi đúng dữ liệu khi ứng dụng thật thứ ba sập giữa lần lưu. |
| 7. Đo và tối ưu tài nguyên | Một phần | RC1 với 3 ứng dụng: bật quay 10 hình/s làm trung vị CPU nhóm tiến trình từ 0,068 lên 0,525 lõi, PSS từ 91,0 lên 149,9 MiB. Lượt 4 ứng dụng chỉ 5,14 giây. Chưa chứng minh cải tiến, giới hạn bền, tải dài hay GPU. Dự toán không phải hạn ngạch. |
| 8. Vòng đời tin cậy | Một phần | RC3 dọn sạch khi đóng kênh bình thường. RC2-B thay client trong khi bộ giữ phiên vẫn sống; không phục hồi broker, ứng dụng hay host đã mất. Không cộng tính năng của hai bản. |
| 9. UI/UX hoàn thiện | **Không đạt** | Append nối sai vị trí. Sau khi sửa, ảnh vẫn báo Saved của lần trước. Thử riêng xác nhận tệp lần lượt 21, 21, 27 byte sau lưu, sửa, lưu lại. Chưa thử với người dùng mới, trình đọc màn hình hay phiên đồ họa thật. |
| 10. Giao diện cho agent | Đạt trong phiên cục bộ | Có tài liệu và client SDK MCP qua stdio, cùng xem và sửa với panel. Một client tin cậy không tương đương nhiều danh tính được phân quyền. |
| 11. Tái lập, đo, tài liệu và cài đặt | Một phần | Có nguồn, hướng dẫn và kết quả từ thư mục cài mới trên cùng host. Chưa tái lập toàn bộ trên máy sạch thứ hai; không ghép benchmark RC1 thành năng lực RC3. |
| 12. Công bố đúng giới hạn | Đạt trong phạm vi báo cáo đã xem | Tài liệu phân biệt Qt, trình duyệt và phục hồi. Phải giữ kết quả lỗi dưới đây cạnh báo cáo xanh, không công bố “đạt RC3” cho cả sản phẩm. |

## Đối chứng và điểm dễ kết luận sai

RC1 bác dữ liệu gõ nhầm box, thao tác tuần tự, thanh trượt đứng yên, ảnh cũ hoặc sai máy. RC2 trước sửa cho xếp lệnh mới sau mất xác nhận; RC2-B chặn cả sau khi mở lại nhật ký và nhận biên nhận muộn. RC3 từ chối thế hệ cũ. Thử trình duyệt thiếu engine không báo thành công. **Những phép thử này không chấm đúng nghĩa của nút Append.** Độ dài 86 ký tự và hai lệnh hoàn tất vẫn có thể cho ra chuỗi sai. Phải so toàn văn, trạng thái chưa lưu và nội dung tệp, kể cả khi ghi bị từ chối.

**Thí nghiệm quyết định tiếp theo:** trên một bản cài cố định, giao ba client riêng ba nhiệm vụ có giá trị ngẫu nhiên chỉ hiện sau khi mở ứng dụng. Mỗi agent phải quan sát, chọn hành động, sửa theo kết quả và tự xác minh qua giao diện công khai. Cho một ứng dụng thử tự thoát bất ngờ giữa thao tác; hai ứng dụng còn lại phải tiếp tục nhận đầu vào và lưu đúng. Đổi vai, thử chéo quyền và so tệp thật, nhật ký ứng dụng, ảnh, video cùng mã phiên, thế hệ và tác vụ. Bác cả lượt nếu chỉ thấy lệnh gửi đi, có dữ liệu lẫn, tự lặp thao tác chưa rõ kết quả, hoặc còn tài nguyên sau dọn. Đây là phép thử đề xuất, chưa phải kết quả.

## Nơi kiểm tra

Gói kiểm định chỉ chứa các trích xuất cần thiết; các tên ZIP dưới đây là nguồn gốc, không phải bản cài đính kèm. [Dữ liệu ba vai trò](dogfood/runs/dogfood-01/slider/events.jsonl), [chi phí](RC1/evidence/benchmark/summary.json) và [xử lý biên nhận muộn](RC2_B/evidence/fence.json) có thể xem ngay. `SHA256SUMS` đối chiếu từng tệp trong gói, không phải chữ ký số.

- `Aether-Linux-Preview-RC1.zip` (nguồn `6aac4895…`): trong ZIP, `evidence/{qa-n3/report,replay,benchmark/summary,host_gate}.json`.
- `Aether-Linux-RC2-B-Lab.zip` (nguồn `0b791aac…`): `evidence/{restart,journal,fence,review/pre-fix-negative-control}.json`. Ba vai trò: `Aether-3-agent-evidence.zip`, bản sao trong RC2-B: `qa/dogfood/runs/dogfood-01/<vai trò>/`.
- RC3 `53f49b7c…`: [sự kiện](RC3/evidence/review/events.json), [lỗi Append](RC3/append-ui/report.json), [ảnh trước](RC3/evidence/sdk/shared-panel.png) và [sau](RC3/evidence/sdk/after-agent.png). [Đọc lại tệp](RC3/save/report.json) là phiên khác, cùng mã thành phần.
- Chromium `adac8805…`: [nhật ký ứng dụng](Chromium/gate/report.json), [đối chiếu độc lập](Chromium/audit.json), [thử profile riêng](Chromium/profile-experiment.json). Không chuyển kết luận sang phiên bản đã thay đổi.
