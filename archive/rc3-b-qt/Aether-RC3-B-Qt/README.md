# Aether RC3-B · Một phiên chung cho người dùng và agent

Đây là **bản thử nghiệm riêng cho Linux**. Bảng điều khiển Qt và một máy khách MCP qua stdin/stdout dùng cùng nhóm ứng dụng, cùng lịch sử thao tác trong bộ nhớ và cùng bộ dự trù tài nguyên. Mỗi box là một ứng dụng ghi chú Qt tạm thời, không phải cả máy tính.

**Xem nhanh:** [Trước khi agent sửa](evidence/sdk/shared-panel.png) · [Sau khi agent gõ thêm “+ MCP”](evidence/sdk/after-agent.png) · [Giao diện thu nhỏ](evidence/review/06-minimum.png) · [Kết quả kiểm thử](evidence/report.json).

## Chạy trong vài bước

Đã thử trên Debian 13 x86-64, Python hệ thống 3.13, PyQt5/Qt 5.15, Bubblewrap 0.12 và util-linux 2.41. Cần Linux có `/usr` hợp nhất, `/usr/bin/python3` từ 3.11, `python3-pyqt5` kèm QtTest và plugin offscreen, `bubblewrap`, `util-linux`, `fontconfig`, `fonts-dejavu-core`, quyền tạo user namespace không đặc quyền và đủ tài nguyên cho hai ứng dụng. Không có trình cài Windows. Không cần tải mô hình hay chạy dịch vụ.

Giải nén ZIP vào thư mục riêng. Từ thư mục **Aether-RC3-B-Qt** vừa giải nén:

```sh
/usr/bin/python3 -I -B aether.py check
/usr/bin/python3 -I -B aether.py install "$HOME/Aether-RC3-B"
cd "$HOME/Aether-RC3-B"
/usr/bin/python3 -I -B aether.py doctor
/usr/bin/python3 -I -B aether.py smoke "$HOME/Aether-RC3-smoke"
```

Mỗi thư mục đích phải **chưa tồn tại** và nằm ngoài bản cài. Đổi tên nếu chạy lại. Trình cài chỉ sao chép tệp đã đối chiếu mã băm, không cài phần mềm hệ thống. `doctor` chỉ kiểm tra môi trường; `smoke` mới mở bảng điều khiển qua chương trình chính ở chế độ không cần màn hình, tạo hai box, nhập chữ, kéo thanh trượt, kiểm tra hai PNG và đóng phiên. Xem `note.png`, `progress.png` và `smoke.json` trong thư mục kết quả.

Trên máy Linux có phiên đồ họa, thử:

```sh
/usr/bin/python3 -I -B aether.py demo
```

Đợi hai box xuất hiện. Chọn **A** và nhập chữ vào ô *bên dưới* ảnh, bấm **Append**, rồi **Save note**. Chọn **B**, đổi **Target progress**, bấm **Move slider**. Ảnh ở giữa chỉ hiển thị trạng thái ứng dụng, không nhận nhấp chuột trực tiếp. Chuyển box sẽ xóa phần đang soạn chưa gửi. Đóng cửa sổ sẽ kết thúc phiên và xóa hồ sơ tạm, **kể cả ghi chú đã lưu**. Không dùng bí mật hay dữ liệu cần lưu lâu dài. Đây là máy khách mẫu có kịch bản, không tự gọi dịch vụ AI.

**Hai lỗi được kiểm tra lại trên bản này:** sau khi chỉnh sửa, nội dung có thể khác tệp đã lưu gần nhất. Đọc dòng trạng thái trong ảnh ứng dụng, không xem biên nhận OBSERVED là bằng chứng đã lưu. Với ghi chú dài, thao tác Append phải nối ở cuối, không chèn tại vị trí con trỏ. Xem [thử nghiệm nối 80 ký tự](evidence/append/report.json) và [kiểm tra tệp tạm](evidence/saved/report.json).

## Kết nối agent của bạn

Xem [giao thức và các giới hạn phiên](rc3-broker/README.md). Khi chạy lệnh kiểm thử cấp thấp trong tài liệu đó, hãy đặt đầu ra **bên ngoài** bản cài, ví dụ `../new-rc3-proof`, để không làm bẩn kho tệp.

Đặt chương trình MCP là `/usr/bin/python3`, đối số lần lượt là `-I`, `-B`, đường dẫn tuyệt đối đến `aether.py`, `serve`, `--panel`. Bỏ `--panel` nếu không có màn hình. Máy khách phải duy trì kênh stdio trong suốt phiên; chạy lại lệnh sẽ tạo **phiên mới**, không kết nối vào phiên demo. Không mở cổng mạng.

1. Sau khi khởi tạo MCP, gọi `aether_capabilities`, rồi `aether_provision` với `{"op_id":"create-a","task":"Ghi chú thử"}`.
2. Dùng đúng cặp `box_id` và `generation` trả về cho `aether_observe` hoặc `aether_capture`. Agent bấm vào `entry` bằng `aether_click` rồi gửi `aether_type`. Chỉ hỗ trợ những widget có sẵn.
3. Mỗi lệnh thay đổi cần `op_id` mới. Khi chưa biết kết quả, tra `aether_receipt` bằng ID cũ. **Không tự thử lại** thao tác chưa rõ kết quả. Dùng `aether_destroy` khi chủ động xóa một box. Mã chống trùng chỉ có ý nghĩa trong cùng phiên đang sống.

## Kiểm chứng toàn bộ

Không cần SDK cho các lệnh ở trên. Bộ kiểm thử đầy đủ dùng thêm Python riêng có **mcp==1.29.0** (Python dùng để kiểm thử SDK: 3.12). Nếu chưa có, có thể tạo môi trường ảo ngoài bản cài và cài gói từ nguồn bạn tin cậy:

```sh
python3 -m venv "$HOME/aether-qa-env"
"$HOME/aether-qa-env/bin/python" -m pip install 'mcp==1.29.0'
"$HOME/aether-qa-env/bin/python" -I -B aether.py verify "$HOME/Aether-RC3-qa"
```

Máy chạy kiểm thử phải cho phép tạo namespace. Không nới chính sách bảo mật, chạy bằng quyền root hoặc chuyển sang chế độ kém cách ly nếu cấu hình không tương thích. Trạng thái `admission_denied` nghĩa là bộ dự trù không cấp chỗ; hãy kiểm tra tải máy. Không coi việc từ chối là một lần chạy thành công.

| Phần được thử | Bằng chứng đi kèm |
|---|---|
| Vòng đời ứng dụng, dự trù, thứ tự lệnh, từ chối lệnh trùng và phản hồi bị mất giả lập | [14 kiểm thử runtime](evidence/runtime.txt), [12 kiểm thử dự trù](evidence/admission.txt), [8 kiểm thử broker](evidence/broker.txt) |
| Hai ứng dụng 1024 × 640; đối chiếu ảnh và biên nhận theo hai chiều. Việc gõ chữ diễn ra trong lúc ứng dụng khác kéo thanh trượt. | [22 bước qua SDK](evidence/sdk/report.json), [2 suất đã cấp](evidence/sdk/panel-ready.json), [thu hồi sau EOF](evidence/sdk/teardown.json) |
| Bàn phím, trạng thái đang xử lý, không chèn chuỗi trống, không áp dụng kết quả muộn nhầm box, thu nhỏ, dọn phiên | [23 mục kiểm tra độc lập](evidence/review/checks.json), [tiêu chí UI](qa/rc3-ux/RUBRIC.md), [ảnh lúc đang chờ](evidence/review/06c-moving.png) |
| Cùng lối khởi động với demo, không có bộ điều khiển thử nghiệm nhúng | [Kết quả trực tiếp](evidence/direct/smoke.json) |

### Phân biệt chữ đang hiển thị với dữ liệu đã lưu

1. [Chưa lưu lần đầu](evidence/saved/1.png): chưa có tệp ghi chú.
2. [Đã lưu từ bảng điều khiển](evidence/saved/2.png): tệp khớp nội dung ban đầu, gồm ký tự xuống dòng.
3. [Bảng điều khiển nối thêm suffix](evidence/saved/3.png) sau đúng 80 ký tự. Tệp vẫn giữ nguyên 81 byte, tính cả xuống dòng.
4. [MCP gõ thêm nhưng chưa lưu](evidence/saved/4.png): ảnh có thêm chữ và nhãn **Unsaved changes**, còn tệp vẫn giữ nguyên nội dung và mã băm ở bước 2.
5. [MCP bấm lưu](evidence/saved/5.png): tệp đổi theo nội dung mới, tổng cộng 120 byte, bao gồm tiếng Việt và mã thử ngẫu nhiên. Tệp và ảnh được kiểm tra khi ứng dụng còn sống. Không xác nhận khôi phục sau sự cố hay bảo đảm ghi bền xuống đĩa.

Một lượt [kiểm tra giao diện riêng gồm 43 mục](evidence/save-ux/report.json) dùng phím, nút và sự kiện nhập văn bản tổng hợp để ghi tiếng Việt, đối chiếu chữ, trạng thái và byte tệp qua bốn lần lưu. Xem [khi có thay đổi chưa lưu](evidence/save-ux/07-external.png) và [sau lần lưu cuối](evidence/save-ux/08-final-save.png). Đây không phải kiểm thử bộ gõ tiếng Việt của hệ điều hành.

Xem [lần chạy độc lập qua lệnh serve](evidence/stdio/report.json) để đối chiếu thêm thao tác nối chuỗi, revision và mã băm của chính tệp tạm.

Các lượt kiểm thử dùng phiên khác nhau. Không so mã box, thời gian hoặc mã ảnh giữa hai lượt. File [SOURCES.json](SOURCES.json) định danh mã nguồn và bản hiệu chuẩn RC2-B. Các thư mục `rc2-agent-api` và `rc2-scheduler` chứa mã dùng lại, không phải dịch vụ phải khởi động riêng. [SHA256SUMS](SHA256SUMS) giúp phát hiện tệp bị đổi, không phải chữ ký. Từ thư mục cài, chạy `sha256sum -c SHA256SUMS` hoặc `(cd evidence && sha256sum -c SHA256SUMS)`.

## Phạm vi chưa đạt

- Qt thật, được tự động kiểm tra bằng plugin offscreen và Qt Test. Chưa xác nhận thao tác của người dùng trên màn hình vật lý, trình quản lý cửa sổ, trình đọc màn hình, Windows, WSL hay macOS.
- Chỉ có ghi chú Qt hợp tác. Không có desktop đa ứng dụng, trình duyệt tích hợp, truy cập từ xa, điều khiển tùy ý hoặc đa người dùng không tin cậy.
- Dự trù dùng lại trọng số RC1 qua RC2-B cho đúng kích thước 1024 × 640, chưa đo lại chi phí của ứng dụng sửa đổi, không ép hạn mức vật lý, không đảm bảo sức chứa. Hồ sơ tách riêng nhưng vẫn dùng chung kernel; không chạy mã lạ.
- Không tích hợp guardian bền vững, không tiếp tục phiên sau khi broker hỏng, mất điện hoặc mất máy. Dọn sạch đã được kiểm tra khi đóng kênh bình thường, không bảo đảm trong mọi tình huống sập.
