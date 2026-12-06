# Thiết kế PCAM cho histogram

## Bài toán

Đầu vào là mảng `N` byte, mỗi giá trị thuộc 0–255. API tuần tự và atomic hỗ trợ số bin `B` từ 1 đến 256. Phần tử `x` thuộc bin `floor(x * B / 256)`. Kết quả gồm `B` bộ đếm 64 bit, thỏa `sum(H) = N`. Với mảng rỗng, mọi bộ đếm bằng 0. Bản tuần tự là mốc kiểm tra kết quả và thời gian.

## Partitioning — chia việc

Chia miền chỉ số `0..N-1` thành các lượt lặp cho các luồng. Mỗi phần tử được xử lý đúng một lần, kể cả khi `N` không chia hết số luồng. Các luồng chỉ đọc mảng đầu vào; phép tính bin của mỗi phần tử độc lập.

## Communication — trao đổi và kết hợp

Trong `histogram_atomic`, mọi luồng cập nhật cùng mảng bộ đếm `H`. Nhiều giá trị có thể thuộc cùng bin, nên phép tăng `H[bin]` dùng `#pragma omp atomic update`. Đồng bộ ở cuối vùng `parallel` bảo đảm mọi lần tăng đã hoàn tất trước khi hàm trả kết quả.

Trong bản local, mỗi luồng cập nhật bộ đếm riêng. Sau khi mọi luồng quét xong, bước gộp cộng các bộ đếm tương ứng theo từng bin. Cách này tránh tăng cùng một bộ đếm trong lúc quét và tốn thêm bộ nhớ cùng thời gian gộp.

## Agglomeration — gom tác vụ

Gom nhiều chỉ số liên tiếp cho mỗi luồng bằng work sharing OpenMP, tránh tạo một tác vụ cho từng phần tử và giữ các lượt đọc đầu vào gần nhau.

## Mapping — ánh xạ lên luồng

Vùng `parallel` yêu cầu `num_threads(requested_threads)`. Vòng `omp for schedule(static)` phân phối các khối chỉ số cho đội được cấp. Chi phí tính bin mỗi phần tử gần tương đương, nên chia gần đều lượt lặp là hợp lý. Dữ liệu lệch vẫn có thể làm nhiều luồng tranh cập nhật bin 0.

Hàm atomic có thể trả số luồng thực tế qua tham số `int& actual_threads`. Một luồng trong chính đội đếm gọi `omp_get_num_threads()` tại khối `single`. Dùng `nowait` ở khối ghi nhận số luồng và vòng đếm vì chỉ cần đọc kết quả sau khi vùng `parallel` kết thúc. Cả dữ liệu rỗng và trường hợp ít phần tử hơn số luồng đều báo kích thước đội đã cấp. Runner cần ghi số luồng yêu cầu và số luồng thực tế để tính efficiency theo đội đã chạy.

## Race condition và atomic

Phép tăng thông thường gồm đọc, cộng và ghi. Có thể hình dung mất cập nhật bằng tình huống hai luồng cùng đọc `H[0] = 5`, cùng tính 6 rồi cùng ghi 6, trong khi hai lần tăng đúng phải cho 7. Việc đọc và ghi không đồng bộ ở cùng bộ đếm là data race. Atomic bảo vệ từng phép đọc–sửa–ghi để mỗi lần tăng có hiệu lực. Đồng bộ ở cuối vùng song song chỉ bảo đảm các luồng đã hoàn tất công việc.

Luồng xử lý của bản atomic:

```text
Mảng đầu vào → chia chỉ số → tính bin → atomic H[bin] += 1 → histogram cuối
```

## Kiểm chứng

`tests/test_histogram.cpp` kiểm tra ví dụ tính tay, tổng bộ đếm, dữ liệu rỗng, ranh giới bin, kích thước không chia hết số luồng và dữ liệu toàn 0. Trên dữ liệu đều/lệch sinh cùng seed, test đối chiếu từng bin của bản atomic với bản tuần tự. So sánh từng bin giúp phát hiện cả trường hợp các sai lệch bù trừ khiến tổng vẫn đúng. Test cũng kiểm tra giá trị số luồng do API mới trả về, kể cả khi runtime giới hạn đội.
