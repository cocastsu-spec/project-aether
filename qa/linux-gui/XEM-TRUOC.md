# Aether • Kiểm định cửa sổ Linux, 13/12/2026

**Đọc kết quả theo hai lớp.** Đường mở trên màn hình thật: **BLOCKED**, không đủ điều kiện nghiệm thu sản phẩm. Các bước dưới đây chạy được trên **cùng cửa sổ Aether thật trong chế độ kiểm thử Qt**. Một bộ điều khiển Qt Test bấm các widget, không gọi broker riêng để thay cho nút đang lỗi. Một chương trình Ghi chú Qt hợp tác chạy ở mỗi Box. Không có desktop riêng hay ba con trỏ hệ điều hành.

## Xem ngay

| Mục | Đường dẫn trong gói |
|---|---|
| Tạo Desktop bị từ chối, danh sách rỗng | `proof/desktop/trial/02-host-blocked.png` |
| Ghi chú đang quay, CPU/RAM và ảnh theo thời gian | `proof/single/trial/09-progress.png` |
| Xem video ngay trong giao diện | `proof/single/trial/11-playing.png`, `12-played.png` |
| Phân biệt ứng dụng thoát, Box đã dừng và Box đã hủy | `proof/single/trial/A-13-exited.png`, `A-14-stopped.png`, `A-17-removed.png` |
| Ba Box ghi và thư viện chung | `proof/triad/trial/T2-three-recorders.png`, `T4-library.png` |
| Video Ghi chú gốc từ Aether, không tiếng | `video/` (bản sao byte, không dựng lại) |
| Kết quả gọn / chi tiết | `proof/results.json`, `proof/{desktop,single,triad}/trial/audit.json` |
| Dữ liệu thô | `trial/operator.jsonl`, `trial/qt-inputs.jsonl`, `trial/private/XDG_STATE_HOME/aether/run-*/events.jsonl` và `evidence/<id>/` |
| Tọa độ, mã màu, thời điểm từng khung | `trial/audit-<id>.json` |

## Đã chạy gì?

Gói **Aether-Linux-GUI.tar.gz** có SHA-256 `3999249ad6aa908d96d9ba69c83e8fdb8b4b9c10ce14adc6ef7da0ff35d42425`. Tự giải nén và kiểm 32 tệp, băm danh sách theo đường dẫn: `92d9b89af18d16090e2a97eb4dcca91fabf14d328186e0e58a1fa8e3c2343f8f`. Ba lượt dùng bản sao mới và thư mục trạng thái trống. So lại mã sau mỗi lượt. Không ghép với kết quả bản trước. Hash để kiểm toàn vẹn, không phải chữ ký.

1. **Lối vào thường.** Chạy tệp thực thi `Aether` mà không có phiên đồ họa: từ chối (2). Đặt biến Qt offscreen bên ngoài không tự mở chế độ thử: vẫn từ chối (2). Trong chế độ kiểm thử riêng, bấm Tạo Box “Desktop riêng” trả EPERM, không tạo Box, không hiện hình giả, không chạy tiến trình ứng dụng. Ngoài việc bị chặn IPC, còn thiếu Xvfb tiêu chuẩn và **chưa có trình cấp desktop riêng cho Fleet ngay cả nếu host cho phép**. Không thử lách. Chưa mở biểu tượng .desktop qua trình quản lý tệp thật.
2. **Một Box, chọn Ghi chú Qt rõ ràng.** Mở, phóng to, nhấp vào hình, nhập chuỗi mới, phân biệt nội dung chưa lưu/lưu, so byte tệp gồm LF, kéo đến 77%, chụp ba ảnh, quay và phát lại 22 khung trong giao diện, xuất một PNG và một MP4 đúng byte. Thoát ứng dụng mã 0, đọc đúng “Còn giữ dự trù”, dừng, hủy thử rồi xác nhận, giữ lại thư viện. 18 ảnh cửa sổ, 13 biên nhận, 5 định danh tiến trình con đã quan sát. Không còn tiến trình đã thấy hay hồ sơ/đặt chỗ.
3. **Ba Box, cùng một cửa sổ và broker.** Một bộ Qt Test chuyển lựa chọn và gửi ba lệnh kéo liên tiếp. Ứng dụng thực hiện thao tác **sau khi người điều khiển nhả chuột**; đây là các lần kéo được chương trình phát lại, không phải ba chuột người thật. Các khoảng giữ đo tại chính ba ứng dụng giao nhau **511,444 ms**. A/B/C lần lượt giữ 820,545 / 821,250 / 820,603 ms, đạt 56 / 74 / 95%. Mỗi lần có 1 press + 50 move + 1 release. Ba video riêng 47 / 43 / 38 khung. Sau khi A thoát bình thường, dừng và hủy, B/C nhận thêm hậu tố mới và lưu phiên bản 2 khớp byte riêng. 35 ảnh cửa sổ, 43 biên nhận. 12 định danh tiến trình con đã quan sát, không còn sau đóng. RSS cộng tiến trình con cao nhất **trong các mẫu** là 263,355 MiB, có thể đếm trùng trang chung. Không phải mức trần hay phép đo năng lực tối đa.

## Bằng chứng chống nhận nhầm

- So 12 vùng hiển thị thực trên panel với PNG tương ứng đã co theo khung: 317.285 pixel mỗi vùng; lần này 0 pixel khác. Kiểm glyph tên, mã Box, chữ ghi chú sau lưu, trạng thái và phần trăm từ kỳ vọng riêng; sai số tối đa cho phép 4/255 mỗi kênh khi raster chữ. Không chỉ đọc metadata.
- Giải mã trọn **150/150 khung** MP4 H.264 1024×640, danh định 10 fps. So vùng mực chữ ID và tên tác vụ trên từng khung với ảnh đã kiểm; xác nhận hình trước gõ và sau khi lưu. Đo vị trí núm, so 32 khung khi kéo với lân cận thời gian của QEvent trong ứng dụng. Mốc lấy mẫu thật được ghi riêng; không suy thời gian từ số khung chia fps. Chuyển động đã có trước và sau, không lấy thay đổi hash làm bằng chứng.
- Bộ đọc bằng chứng đã loại 7 trường hợp sai ở một Box và 27 ở ba Box: generation, revision hoặc ảnh cũ, nội dung, ID, tiến độ, Save; thêm ảnh Box khác và ID khác ở lượt ba. Đây là **đối chứng của bộ QA**, không phải 34 lần tấn công hoặc 34 chặn của bộ phân quyền. Không chứng minh danh tính bằng mật mã, không bắt được mọi cách đổi nhãn ở nguồn không đáng tin.
- Lấy mẫu cây con ~50 ms bằng psutil theo tiến trình do bộ thử mở và thời điểm sinh, đối chiếu đã dọn, cộng với trạng thái và số tài nguyên từ ứng dụng. Có thể bỏ qua tiến trình rất ngắn. Không đo GPU, mức sử dụng toàn hệ thống hoặc cách ly theo quota.

**Chưa thử hoặc chưa đạt:** người mới mở app trên hệ điều hành thật, desktop/WM, điều khiển ứng dụng tùy chọn hoặc nhiều loại app, clipboard hệ thống, Windows, crash/restart, danh tính người vận hành, 3 model độc lập, độ trễ nhìn–kiểm–hành động 10–20 ms. Ba Box ứng dụng hợp tác không thay thế được những phép đó. Số lần kéo, số khung và bộ điều khiển này không phải benchmark tốc độ.

## Cách kiểm lại

Bản ghi từ Debian Linux x86-64; các phiên chạy cô lập dữ liệu thử. Trong thư mục đã giải nén, `sha256sum -c SHA256SUMS` kiểm bản sao. Nhật ký lệnh của bộ chạy có đường dẫn thư mục thử được rút gọn thành `<QA>`; nhật ký ứng dụng, ảnh và video giữ nguyên byte. Các bản cài lặp được lược khỏi gói này.

Chỉ đọc lại bằng chứng đã lưu, cần `/usr/bin/python3` với PyQt5, NumPy, Pillow, DejaVu Sans, ffmpeg/ffprobe cùng môi trường hiển thị Qt, chạy dưới thư mục bản sao có thể ghi. Chỉ chạy trong môi trường kiểm thử không DISPLAY/Wayland. Không cần phần mềm Aether cho bước đọc này. Bước này tạo lại các báo cáo audit, không chạy sản phẩm.

```sh
for case in desktop single triad; do
  /usr/bin/python3 -I -B qa/audit.py "proof/$case/trial" "$case"
done
```

Muốn chạy lại thật trên **cùng điều kiện**: cần tệp tar.gz đúng hash ở trên, Python 3.12+ có psutil để giám sát, hệ Python nói trên và các điều kiện trong README của Aether (quyền namespace Linux, Bubblewrap, ffmpeg có H.264, host thiếu desktop và trả đúng EPERM). Không đổi chính sách máy để ép test. Thư mục đích `new-run` phải chưa tồn tại:

```sh
python -I -B qa/verify_frozen.py Aether-Linux-GUI.tar.gz new-run
```

Đây là bộ thẩm định **giới hạn của host này**, không phải bộ cấp desktop. Nếu host cho phép IPC, điều kiện EPERM không còn đúng; phải có chiến dịch riêng cho desktop thật. Chữ, nonce, ID, timeline, số khung và mức RSS khác nhau giữa lần chạy. Chỉ nhận kết quả nào có đầy đủ các điều kiện trong `qa/audit.py`.
