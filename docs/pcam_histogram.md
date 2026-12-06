# Thiết kế PCAM cho histogram

## Bài toán

Đầu vào là mảng `N` byte, mỗi giá trị thuộc 0–255, và số bin `B` trong `1..256`. Phần tử `x` thuộc bin `floor(x * B / 256)`. Đầu ra `H[0..B-1]` đếm số phần tử trong từng bin, thỏa `sum(H) = N`.

## Partitioning — chia việc

Chia miền chỉ số `0..N-1` thành các lượt lặp cho các luồng. Mỗi phần tử được xử lý đúng một lần, kể cả khi `N` không chia hết số luồng. Các luồng chỉ đọc mảng đầu vào; phép tính bin của mỗi phần tử độc lập.

## Communication — trao đổi và kết hợp

Trong `histogram_atomic`, mọi luồng cập nhật cùng mảng bộ đếm `H`. Nhiều giá trị có thể thuộc cùng bin, nên phép tăng `H[bin]` được bảo vệ bằng `#pragma omp atomic`. Cuối vùng `parallel for` có đồng bộ ngầm; hàm trả về sau khi các cập nhật hoàn tất.

Phương án histogram riêng theo luồng rồi gộp là hướng tích hợp tiếp. Khi đó mỗi luồng cập nhật bộ đếm riêng và kết hợp bằng phép cộng theo bin sau khi quét. Cách này cần thêm bộ nhớ và chi phí gộp; hiệu năng phải được đánh giá bằng số đo.

## Agglomeration — gom tác vụ

Mỗi luồng xử lý nhiều chỉ số liên tiếp, tránh tạo tác vụ cho từng phần tử và giữ việc duyệt đầu vào gần tuần tự. Bước gộp histogram riêng thuộc quan hệ kết hợp kết quả ở Communication.

## Mapping — ánh xạ lên luồng

Vòng lặp sử dụng `schedule(static)` và `num_threads(requested_threads)`. Công việc tính bin trên mỗi phần tử gần tương đương nên chia đều số lượt lặp là lựa chọn ban đầu. Dữ liệu lệch vẫn có thể làm nhiều luồng tranh cập nhật bin 0. Số luồng thực tế khi đo phụ thuộc môi trường OpenMP.

## Race condition và atomic

Giả sử `H[0] = 5`. Nếu hai luồng cùng đọc 5, cùng tính 6 rồi cùng ghi 6 thì mất một lần tăng; kết quả đúng phải là 7. Atomic bảo vệ từng phép tăng để tránh mất cập nhật. Chỉ đồng bộ ở cuối vòng lặp không khôi phục được cập nhật đã mất.

Luồng xử lý của bản atomic:

```text
Mảng đầu vào → chia chỉ số → tính bin → atomic H[bin] += 1 → histogram cuối
```

## Kiểm chứng

`tests/test_histogram.cpp` kiểm tra ví dụ tính tay, tổng bộ đếm, dữ liệu rỗng, ranh giới bin, kích thước không chia hết số luồng và dữ liệu toàn 0. Trên dữ liệu đều/lệch sinh cùng seed, test đối chiếu từng bin của bản atomic với bản tuần tự. So sánh từng bin giúp phát hiện cả trường hợp các sai lệch bù trừ khiến tổng vẫn đúng.
