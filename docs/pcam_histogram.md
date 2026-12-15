# Thiết kế PCAM cho histogram

## Bài toán

Đầu vào là mảng `N` byte, mỗi giá trị thuộc 0–255. Cả ba API `histogram_serial`, `histogram_atomic` và `histogram_local` dùng chung miền số bin `B` từ 1 đến 256. Phần tử `x` thuộc bin `floor(x * B / 256)`. Kết quả gồm `B` bộ đếm 64 bit, thỏa `sum(H) = N`. Với mảng rỗng, mọi bộ đếm bằng 0. Giá trị `B` ngoài miền hợp lệ hoặc số luồng yêu cầu không dương đều bị từ chối bằng `std::invalid_argument`. Bản tuần tự là mốc đối chiếu tính đúng và so sánh thời gian chạy.

## Partitioning — Phân rã bài toán

Chia miền chỉ số `0..N-1` thành các lượt lặp cho các luồng. Mỗi phần tử được xử lý đúng một lần, kể cả khi `N` không chia hết cho số luồng. Các luồng chỉ đọc mảng đầu vào và tính bin độc lập cho mỗi phần tử.

Trong bản local, ngoài việc chia chỉ số, mỗi luồng còn sở hữu một hàng bộ đếm riêng gồm `B` phần tử. Hàng của luồng `t` nằm trong một mảng phẳng chung, bắt đầu tại vị trí `t * stride`. Các hàng không chồng lên nhau nên trong quá trình đếm không có hai luồng nào ghi cùng một bộ đếm.

## Communication — Giao tiếp và kết hợp

Trong `histogram_atomic`, mọi luồng cập nhật cùng mảng bộ đếm `H`. Nhiều giá trị có thể thuộc cùng bin, nên phép tăng `H[bin]` dùng `#pragma omp atomic update`. Đồng bộ ở cuối vùng `parallel` bảo đảm mọi lần tăng đã hoàn tất trước khi hàm trả kết quả.

Trong bản local, mỗi luồng chỉ cập nhật hàng của mình trong quá trình đếm. Sau khi đội luồng hoàn tất vòng đếm, luồng chính cộng các bộ đếm cùng bin của `p` hàng vào mảng kết quả.

## Agglomeration — Gom nhóm tác vụ

Gom nhiều chỉ số liên tiếp cho mỗi luồng bằng work sharing OpenMP, tránh tạo một tác vụ cho từng phần tử và giữ các lượt đọc đầu vào gần nhau. Bản local gom `p` hàng bộ đếm vào một vùng nhớ liên tiếp duy nhất, cấp phát một lần cho cả đội thay vì cấp phát riêng từng hàng.

## Mapping — Ánh xạ lên luồng

Vùng `parallel` yêu cầu `num_threads(requested_threads)`. Vòng `omp for schedule(static)` phân phối các khối chỉ số cho các luồng thực tế trong đội. Chi phí tính bin mỗi phần tử gần tương đương, nên chia gần đều lượt lặp là hợp lý. Dữ liệu lệch vẫn có thể làm nhiều luồng tranh cập nhật bin 0 trong bản atomic.

Cả hàm atomic và local đều có overload trả số luồng thực tế qua tham số `int& actual_threads`. Một luồng trong đội gọi `omp_get_num_threads()` tại khối `single`. Hàm vẫn báo kích thước đội khi dữ liệu rỗng hoặc có ít phần tử hơn số luồng. Runtime có thể cấp ít luồng hơn yêu cầu, chẳng hạn khi đặt `OMP_THREAD_LIMIT`. Khi đo, ghi cả hai giá trị và dùng số luồng thực tế để tính efficiency.

## Race condition và atomic

Phép tăng thông thường gồm đọc, cộng và ghi. Có thể hình dung mất cập nhật bằng tình huống hai luồng cùng đọc `H[0] = 5`, cùng tính 6 rồi cùng ghi 6, trong khi hai lần tăng đúng phải cho 7. Việc đọc và ghi không đồng bộ ở cùng bộ đếm là data race. Atomic bảo vệ từng phép đọc–sửa–ghi để mỗi lần tăng có hiệu lực. Đồng bộ ở cuối vùng song song chỉ bảo đảm các luồng đã hoàn tất công việc.

Luồng xử lý của bản atomic

```text
Mảng đầu vào → chia chỉ số → tính bin → atomic H[bin] += 1 → histogram cuối
```

## Bản local: histogram riêng rồi gộp

Luồng xử lý với đầu vào có phần tử trong [`src/histogram_local.cpp`](../src/histogram_local.cpp)

```text
Mảng đầu vào → single ghi actual_threads và khởi tạo p × stride bộ đếm
             → barrier cuối single → mỗi luồng đếm vào hàng riêng
             → barrier cuối omp for → barrier cuối parallel
             → luồng chính gộp p hàng theo bin
             → histogram cuối
```

### Đồng bộ trước khi gộp

- Barrier ngầm cuối `single` bảo đảm vùng bộ đếm cục bộ đã được cấp phát và khởi tạo về 0 trước khi các luồng truy cập hàng của mình. [OpenMP `single`](https://www.openmp.org/spec-html/5.1/openmpsu43.html)
- Vòng `omp for` hiện không dùng `nowait`, nên đội luồng gặp một barrier ngầm khi đếm xong. [OpenMP `for`](https://www.openmp.org/spec-html/5.1/openmpsu48.html)
- Vùng `parallel` có barrier ngầm riêng. Bước gộp nằm sau vùng này, nên đồng bộ cuối `parallel` đủ để luồng chính đọc các hàng đã hoàn tất, kể cả nếu dùng `nowait` ở vòng đếm. [OpenMP `parallel`](https://www.openmp.org/spec-html/5.1/openmpse14.html)

### Bộ nhớ phụ trợ và chi phí gộp

Với `N > 0`, vùng bộ đếm cục bộ chiếm `p × stride × 8` byte, với `p` là số luồng thực tế và `stride` là khoảng cách giữa hai hàng tính theo số bộ đếm. `hist::estimate_local_memory_bytes(p, B, use_padding)` tính riêng dung lượng vùng này. Bản chuẩn dùng `stride = B`, nên với `B = 256` và `p = 8`, vùng cục bộ chiếm 16 KiB. Mảng đầu vào và `B` bộ đếm kết quả chiếm bộ nhớ riêng.

Khi `N = 0`, hàm vẫn ghi nhận số luồng thực tế và trả `B` bộ đếm kết quả bằng 0. Nhánh này bỏ qua cấp phát vùng bộ đếm cục bộ và bước gộp.

Với đầu vào có phần tử, luồng chính thực hiện `p × B` phép cộng để gộp. Chi phí gộp phụ thuộc vào `p` và `B`. Khi tăng `N` ở cùng cấu hình, khối lượng công việc tăng chủ yếu ở quá trình đếm.

### Bản padded (tùy chọn)

Bản `compute_histogram_local_padded` làm tròn `stride` lên bội số của 8 bộ đếm 64 bit và căn chỉnh địa chỉ gốc theo 64 byte bằng `operator new` với `std::align_val_t`. Khi cache line dài 64 byte, hai hàng khác nhau nằm trên các cache line riêng. Cách bố trí này hạn chế false sharing (chia sẻ giả) giữa các hàng. False sharing xảy ra khi các luồng cập nhật những biến khác nhau nhưng các biến đó nằm trên cùng một cache line, khiến việc đồng bộ bộ nhớ đệm giữa các lõi làm giảm hiệu năng.

`hist::verify_padded_cache_isolation(p, B)` kiểm tra bố trí theo ranh giới 64 byte. `tests/test_histogram_local.cpp` dùng hàm này với nhiều giá trị `p` và `B`, kể cả `B` không chia hết cho 8. Phép kiểm xác nhận cách bố trí bộ nhớ. Ảnh hưởng đến thời gian chạy cần được đo thực nghiệm.

## Giả thuyết hiệu năng

Các giả thuyết sau dùng để đối chiếu với kết quả đo chính thức.

- Trên dữ liệu skewed, bản atomic có thể chậm, thậm chí chậm hơn bản tuần tự, vì nhiều luồng cùng cập nhật bin 0. Bản local không có tranh chấp này trong quá trình đếm.
- Khi `N` nhỏ, chi phí tạo đội luồng, cấp phát/khởi tạo `p × B` bộ đếm và bước gộp có thể làm speedup dưới 1.
- Khi `N` lớn vượt cache, bài toán có thể bị giới hạn bởi băng thông bộ nhớ, khiến speedup bão hòa trước khi đạt `p`.
- Với bản local, tăng `B` làm tăng bộ nhớ vùng đếm và số phép cộng khi gộp. Mức ảnh hưởng phụ thuộc vào tỷ trọng hai chi phí này so với quá trình đếm.

## Kiểm chứng

- `tests/test_histogram.cpp` (CTest `histogram_correctness`): đối chiếu từng bin `serial == atomic == local` với ví dụ tính tay, dữ liệu rỗng, một phần tử (0, 128, 255), toàn cùng giá trị, ranh giới bin, dữ liệu uniform/skewed sinh cùng seed và nhiều mức luồng. Với `N = 7, 13, 1009` và 1, 2, 3, 4, 7, 8 luồng yêu cầu, bộ kiểm thử bao gồm cả trường hợp chia đều, chia có dư và số phần tử ít hơn số luồng. Kiểm tra tổng bin bằng `N`, `actual_threads` nằm trong `[1, min(requested, giới hạn runtime)]` và tham số sai.
- CTest `histogram_all_bin_counts` đối chiếu Serial, Atomic, Local và Padded với bảng tần suất tính độc lập cho từng giá trị `B` từ 1 đến 256.
- CTest `histogram_thread_limit_4` chạy lại `test_histogram` với `OMP_THREAD_LIMIT=4` để kiểm trường hợp số luồng thực tế nhỏ hơn yêu cầu.
- CTest `histogram_bench_smoke` chạy `histogram_bench --mode all` để bảo đảm chương trình chung gọi được cả ba bản trên cùng dữ liệu và khớp từng bin.
- `tests/test_histogram_local.cpp` (CTest `TestHistogramLocal`): kiểm tra chuyên sâu bản local và padded, công thức bộ nhớ, cách ly cache line và lặp nhiều lần cùng seed.
