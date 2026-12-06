# Thiết kế PCAM cho histogram

## Bài toán

Đầu vào là mảng `N` byte, mỗi giá trị thuộc 0–255. Cả ba API `histogram_serial`, `histogram_atomic` và `histogram_local` dùng chung miền số bin `B` từ 1 đến 256 và cùng quy tắc: phần tử `x` thuộc bin `floor(x * B / 256)`. Kết quả gồm `B` bộ đếm 64 bit, thỏa `sum(H) = N`. Với mảng rỗng, mọi bộ đếm bằng 0. Giá trị `B` ngoài 1..256 hoặc số luồng yêu cầu không dương đều bị từ chối bằng `std::invalid_argument`. Bản tuần tự là mốc kiểm tra kết quả và thời gian.

## Partitioning — chia việc

Chia miền chỉ số `0..N-1` thành các lượt lặp cho các luồng. Mỗi phần tử được xử lý đúng một lần, kể cả khi `N` không chia hết số luồng. Các luồng chỉ đọc mảng đầu vào; phép tính bin của mỗi phần tử độc lập.

Trong bản local, ngoài việc chia chỉ số, mỗi luồng còn sở hữu một hàng bộ đếm riêng gồm `B` phần tử. Hàng của luồng `t` nằm trong một mảng phẳng chung, bắt đầu tại vị trí `t * stride`. Các hàng không chồng lên nhau nên trong pha quét không có hai luồng nào ghi cùng một bộ đếm.

## Communication — trao đổi và kết hợp

Trong `histogram_atomic`, mọi luồng cập nhật cùng mảng bộ đếm `H`. Nhiều giá trị có thể thuộc cùng bin, nên phép tăng `H[bin]` dùng `#pragma omp atomic update`. Đồng bộ ở cuối vùng `parallel` bảo đảm mọi lần tăng đã hoàn tất trước khi hàm trả kết quả.

Trong bản local, pha quét không trao đổi dữ liệu giữa các luồng. Việc kết hợp chỉ diễn ra một lần ở bước gộp: luồng chính cộng các bộ đếm tương ứng theo từng bin của `p` hàng về mảng kết quả. Bước gộp chỉ được bắt đầu sau khi mọi luồng đã quét xong (xem mục Đồng bộ trước khi gộp).

## Agglomeration — gom tác vụ

Gom nhiều chỉ số liên tiếp cho mỗi luồng bằng work sharing OpenMP, tránh tạo một tác vụ cho từng phần tử và giữ các lượt đọc đầu vào gần nhau. Bản local gom `p` hàng bộ đếm vào một vùng nhớ liên tiếp duy nhất, cấp phát một lần cho cả đội thay vì cấp phát riêng từng hàng.

## Mapping — ánh xạ lên luồng

Vùng `parallel` yêu cầu `num_threads(requested_threads)`. Vòng `omp for schedule(static)` phân phối các khối chỉ số cho đội được cấp. Chi phí tính bin mỗi phần tử gần tương đương, nên chia gần đều lượt lặp là hợp lý. Dữ liệu lệch vẫn có thể làm nhiều luồng tranh cập nhật bin 0 trong bản atomic.

Cả hàm atomic và local đều có overload trả số luồng thực tế qua tham số `int& actual_threads`. Một luồng trong chính đội đếm gọi `omp_get_num_threads()` tại khối `single`. Cả dữ liệu rỗng và trường hợp ít phần tử hơn số luồng đều báo kích thước đội đã cấp. Runtime có thể cấp ít luồng hơn yêu cầu (ví dụ khi đặt `OMP_THREAD_LIMIT`); runner cần ghi cả số luồng yêu cầu và số luồng thực tế để tính efficiency theo đội đã chạy.

## Race condition và atomic

Phép tăng thông thường gồm đọc, cộng và ghi. Có thể hình dung mất cập nhật bằng tình huống hai luồng cùng đọc `H[0] = 5`, cùng tính 6 rồi cùng ghi 6, trong khi hai lần tăng đúng phải cho 7. Việc đọc và ghi không đồng bộ ở cùng bộ đếm là data race. Atomic bảo vệ từng phép đọc–sửa–ghi để mỗi lần tăng có hiệu lực. Đồng bộ ở cuối vùng song song chỉ bảo đảm các luồng đã hoàn tất công việc.

Luồng xử lý của bản atomic:

```text
Mảng đầu vào → chia chỉ số → tính bin → atomic H[bin] += 1 → histogram cuối
```

## Bản local: histogram riêng rồi gộp

Luồng xử lý của bản local (`src/histogram_local.cpp`):

```text
Mảng đầu vào → single: ghi actual_threads, cấp phát p × stride bộ đếm = 0
             → [barrier] → mỗi luồng quét khối chỉ số của mình, tăng hàng riêng
             → [barrier cuối omp for / parallel] → luồng chính gộp p hàng theo bin
             → histogram cuối
```

### Đồng bộ trước khi gộp

- Khối `#pragma omp single` vừa ghi số luồng thực tế vừa cấp phát mảng bộ đếm riêng. Barrier ngầm cuối khối `single` bảo đảm mảng đã sẵn sàng trước khi bất kỳ luồng nào bắt đầu đếm.
- Barrier ngầm cuối `#pragma omp for` và cuối vùng `parallel` bảo đảm mọi luồng đã quét xong trước khi luồng chính đọc các hàng để gộp. Không dùng `nowait` ở vòng đếm của bản local vì bước gộp phụ thuộc vào kết quả của cả đội.

### Bộ nhớ phụ trợ và chi phí gộp

- Bộ nhớ phụ trợ: `p × stride × 8` byte, với `p` là số luồng thực tế. Bản chuẩn dùng `stride = B`, tức `O(p × B)`. Với `B = 256` và `p = 8`, phần này là 16 KB.
- Chi phí gộp: `p × B` phép cộng, thực hiện tuần tự trên luồng chính. Phần này không phụ thuộc `N`, nên khi `N` đủ lớn thì chi phí quét `O(N / p)` chiếm phần chính.
- `hist::estimate_local_memory_bytes(p, B, use_padding)` trả đúng số byte được cấp phát; test kiểm tra công thức này.

### Bản padded (mở rộng §7, tùy chọn)

Bản `compute_histogram_local_padded` làm tròn `stride` lên bội số của 8 bộ đếm (64 byte) **và** cấp phát vùng nhớ bằng `operator new` có căn chỉnh 64 byte (`std::align_val_t`). Nhờ cả địa chỉ gốc và mỗi hàng đều bắt đầu tại ranh giới 64 byte, hai hàng của hai luồng khác nhau không chung cache line. Phiên bản trước chỉ làm tròn `stride` nên chưa bảo đảm điều này vì địa chỉ gốc của `std::vector` không nhất thiết căn chỉnh 64 byte.

Giả định: kích thước cache line là 64 byte (đúng với đa số CPU x86-64 hiện nay, nhưng không phải mọi kiến trúc). `hist::verify_padded_cache_isolation(p, B)` kiểm tra bố trí địa chỉ cho từng cấu hình và được gọi trong `tests/test_histogram_local.cpp` với nhiều giá trị `p` và `B` (kể cả `B` không chia hết cho 8). Chưa có số đo hiệu năng so sánh bản padded với bản chuẩn; việc này chỉ thực hiện sau khi các phần bắt buộc đạt.

## Các nhận định hiệu năng (giả thuyết, chờ số đo chính thức)

Các ý dưới đây là giả thuyết để định hướng thí nghiệm, chưa phải kết luận. Kết luận chỉ được đưa ra sau khi có `raw`/`summary` từ runner chung của nhóm trên máy đo đã chốt.

- Trên dữ liệu skewed, bản atomic có thể chậm, thậm chí chậm hơn bản tuần tự, vì nhiều luồng cùng cập nhật bin 0. Bản local không có tranh chấp này trong pha quét.
- Khi `N` nhỏ, chi phí tạo đội luồng, cấp phát/khởi tạo `p × B` bộ đếm và bước gộp có thể làm speedup dưới 1.
- Khi `N` lớn vượt cache, bài toán có thể bị giới hạn bởi băng thông bộ nhớ, khiến speedup bão hòa trước khi đạt `p`.
- Với bản local, thay đổi `B` trong 16, 64, 256 dự kiến ảnh hưởng ít vì `p × B` nhỏ so với `N`.

Lần chạy thử nhanh `histogram_bench` khi phát triển (máy cá nhân, `N = 200003`, skewed, `B = 64`, yêu cầu 4 luồng, 3 lượt) cho thấy atomic chậm hơn serial và local nhanh hơn serial. Đây chỉ là kiểm tra khói, không thay cho thí nghiệm nhóm B.

## Kiểm chứng

- `tests/test_histogram.cpp` (CTest `histogram_correctness`): đối chiếu từng bin `serial == atomic == local` với ví dụ tính tay, dữ liệu rỗng, một phần tử (0, 128, 255), toàn cùng giá trị, ranh giới bin, `N` không chia hết số luồng (1, 2, 3, 4, 7, 8 luồng), dữ liệu uniform/skewed sinh cùng seed và nhiều mức luồng. Kiểm tra tổng bin bằng `N`, `actual_threads` nằm trong `[1, min(requested, giới hạn runtime)]` và tham số sai.
- CTest `histogram_thread_limit_4` chạy lại test trên với `OMP_THREAD_LIMIT=4` để kiểm trường hợp số luồng thực tế nhỏ hơn yêu cầu.
- CTest `histogram_bench_smoke` chạy `histogram_bench --mode all` để bảo đảm chương trình chung gọi được cả ba bản trên cùng dữ liệu và khớp từng bin.
- `tests/test_histogram_local.cpp` (CTest `TestHistogramLocal`): kiểm tra chuyên sâu bản local và padded, công thức bộ nhớ, cách ly cache line và lặp nhiều lần cùng seed.
