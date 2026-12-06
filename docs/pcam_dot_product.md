# Thiết kế song song PCAM — Tích vô hướng (Dot Product)

> **Học phần:** Tính toán song song (MI4364) — Chủ đề 4 (Bài chung)  
> **Phụ trách:** Thành viên 3 (`BaDung23`)  
> **Mã nguồn liên quan:** `src/dot_product.cpp`, `tests/test_dot.cpp`

---

## 1. Phát biểu bài toán và đặc tả dữ liệu

Cho hai vector số nguyên không dấu 8-bit $a, b \in \{0, 1, \dots, 255\}^N$ (`std::vector<uint8_t>`), sinh tất định từ cùng một `seed` (`std::mt19937` trong `generate_dot_vectors`). Cần tính chính xác tổng tích vô hướng:

$$S = \sum_{i=0}^{N-1} a[i] \cdot b[i]$$

- **Kiểu dữ liệu & tránh tràn số:**
  - Tích từng phần tử `static_cast<uint32_t>(pa[i]) * static_cast<uint32_t>(pb[i])` có giá trị tối đa $255 \times 255 = 65\,025$ (nằm gọn trong `uint32_t`, thuận lợi cho auto-vectorization/SIMD).
  - Tổng tích lũy dùng `uint64_t` (`0 .. 18,446,744,073,709,551,615`), đảm bảo không tràn số nguyên 32-bit ngay cả khi $N \ge 10^8$ (với $N = 10^8$ toàn `255`, $S = 6.5025 \times 10^{12} \ll 2^{64}-1$).
- **Biến chỉ số vòng lặp:** Dùng `long long i` (có dấu) để tương thích cả OpenMP 2.0 (MSVC `/openmp`) lẫn OpenMP 3.0+ (GCC/Clang).

---

## 2. Phân tích thiết kế theo mô hình PCAM

### P — Partitioning (Phân rã bài toán)
- **Chiến lược:** Phân rã miền dữ liệu (*domain decomposition*) theo chỉ số phần tử $i \in \{0, 1, \dots, N-1\}$.
- **Tác vụ cơ sở (fine-grained task):** Mỗi chỉ số $i$ ứng với một phép tính độc lập $t_i = a[i] \cdot b[i]$.
- **Tính độc lập:** Các phép nhân $a[i] \cdot b[i]$ hoàn toàn độc lập nhau, không có phụ thuộc dữ liệu giữa các vòng lặp (*loop-carried dependency* chỉ tồn tại ở phép cộng dồn vào biến tổng `sum`, vốn có tính kết hợp và giao hoán trên số nguyên không dấu `uint64_t`).

### C — Communication (Giao tiếp giữa các tác vụ)
- **Pha tính cục bộ (Local partial sum):**
  - Không có giao tiếp hay đồng bộ giữa các luồng trong suốt vòng lặp duyệt mảng.
  - Mệnh đề OpenMP `reduction(+:sum)` cấp phát một biến tích lũy riêng (*private partial sum*, khởi tạo bằng `0`) cho từng luồng; mỗi luồng chỉ đọc mảng `a`, `b` (chỉ đọc, không ghi đè) và cộng dồn vào biến cục bộ riêng.
  - Nhờ không dùng `#pragma omp atomic` hay `#pragma omp critical` trong thân vòng lặp, chương trình tránh hoàn toàn tranh chấp khóa (*lock contention*) và tránh chia sẻ giả (*false sharing*) giữa các cache line.
- **Pha gộp kết quả (Global reduction):**
  - Sau khi hoàn tất vòng lặp `#pragma omp for`, OpenMP runtime gộp $p$ giá trị `partial_sum` thành một biến `uint64_t sum` duy nhất.
  - Chi phí giao tiếp/đồng bộ chỉ là $O(\log p)$ phép cộng scalar 64-bit tại hàng rào cuối vùng song song — không đáng kể khi $N \gg p$.

### A — Agglomeration (Gộp tác vụ)
- **Vấn đề nếu giữ tác vụ quá mịn:** Tạo $N$ tác vụ riêng lẻ sẽ gây chi phí điều phối (*scheduling overhead*) lớn gấp nhiều lần thời gian thực hiện một phép nhân-cộng.
- **Cách gộp (`#pragma omp for schedule(static)`):**
  - Gom $N$ chỉ số thành $p$ khối liên tiếp (*contiguous chunks*), mỗi khối có kích thước $\lfloor N/p \rfloor$ hoặc $\lceil N/p \rceil$.
  - **Lý do chọn `schedule(static)`:**
    1. Khối lượng tính toán ở mỗi chỉ số $i$ là đồng đều như nhau (1 phép đọc `a[i]`, 1 phép đọc `b[i]`, 1 phép nhân, 1 phép cộng), nên chia tĩnh cân bằng tải tối ưu với chi phí điều phối gần như bằng `0`.
    2. Duyệt chỉ số liên tiếp trong từng khối giúp tận dụng tối đa tính cục bộ không gian (*spatial locality*), bộ nạp trước phần cứng (*hardware prefetcher*) và tập lệnh SIMD của trình biên dịch.
  - **Trường hợp $N$ không chia hết cho $p$ hoặc $N < p$:**
    - Runtime OpenMP tự phân bổ phần dư $N \bmod p$ vào các khối đầu tiên (khi $N < p$, chỉ $N$ luồng nhận 1 phần tử và các luồng còn lại có `partial_sum = 0`). Kết quả tổng `sum` vẫn chính xác tuyệt đối với `dot_serial` ở mọi tổ hợp $(N, p)$, kể cả $N = 0, 1, 7$ hay số nguyên tố như $N = 100\,003$.

### M — Mapping (Ánh xạ lên phần cứng / luồng thực thi)
- **Ánh xạ luồng OpenMP:**
  - Mỗi khối tác vụ sau bước Agglomeration được ánh xạ trực tiếp sang 1 luồng trong đội luồng (*thread team*) tạo bởi:
    ```cpp
    #pragma omp parallel num_threads(num_threads) reduction(+:sum)
    {
        #pragma omp single
        {
            observed_threads = omp_get_num_threads();
        }
        #pragma omp for schedule(static)
        for (long long i = 0; i < n; ++i) {
            sum += static_cast<uint64_t>(
                static_cast<uint32_t>(pa[i]) * static_cast<uint32_t>(pb[i]));
        }
    }
    ```
  - **Ghi nhận số luồng thực tế (`actual_threads`):** Không giả định số luồng thực thi luôn bằng `num_threads` yêu cầu (vì runtime có thể giới hạn đội luồng theo `OMP_THREAD_LIMIT`, `OMP_DYNAMIC` hoặc giới hạn hệ điều hành). Khối `#pragma omp single` ghi nhận đúng `omp_get_num_threads()`, và `run_mode_benchmark` kiểm tra `actual_threads` phải nhất quán giữa các lượt đo trước khi tính `median` và `efficiency`.
- **Đặc tính phần cứng & kỳ vọng hiệu năng (Memory-bandwidth bound):**
  - Với mỗi chỉ số $i$, thuật toán đọc 2 byte (`a[i]`, `b[i]`) và thực hiện rất ít phép toán số học (cường độ tính toán *arithmetic intensity* thấp).
  - Do đó, khi kích thước dữ liệu vượt quá dung lượng bộ nhớ đệm L3 (ví dụ $N \ge 10^7$–$10^8$, tổng dung lượng 2 mảng $2N \approx 20\text{–}200\text{ MB}$), bài toán bị giới hạn bởi **băng thông bộ nhớ RAM (memory-bandwidth bound)**.
  - Hệ quả: `Speedup` tăng tốt ở $p$ nhỏ (1, 2, 4), sau đó có xu hướng bão hòa khi băng thông RAM đạt trần; khi vượt số lõi vật lý (dùng SMT/Hyper-Threading hoặc nhiều luồng hơn lõi hiệu năng), `Efficiency = Speedup / actual_threads` giảm dần.

---

## 3. Sơ đồ luồng thực thi `dot_omp`

```text
Input: a[0..N-1], b[0..N-1] (uint8_t, sinh trước khi bấm giờ)
       │
       ▼  #pragma omp parallel num_threads(p) reduction(+:sum)
┌────────────────────┬────────────────────┬─────┬────────────────────┐
│ Thread 0           │ Thread 1           │ ... │ Thread (actual-1)  │
│ chunk [0 .. k1-1]  │ chunk [k1 .. k2-1] │     │ chunk [.. N-1]     │
│ local_sum_0 (u64)  │ local_sum_1 (u64)  │     │ local_sum_k (u64)  │
└─────────┬──────────┴─────────┬──────────┴──┬──┴─────────┬──────────┘
          └────────────────────┴──────┬──────┴────────────┘
                                      ▼  OpenMP reduction(+:sum)  [O(log actual)]
                         Output: sum (uint64_t) + actual_threads
```

---

## 4. Tóm tắt ánh xạ sang mã nguồn & kiểm chứng

| Thành phần PCAM | Cài đặt trong `src/dot_product.cpp` | Kiểm chứng trong `tests/test_dot.cpp` |
|---|---|---|
| **Partitioning** | Duyệt độc lập `i = 0 .. n-1`, nhân `uint32_t`, cộng `uint64_t` | Đối chiếu `dot_omp` == `dot_serial` == `std::inner_product`, test không tràn 32-bit (`6,502,500,000`) |
| **Communication** | `reduction(+:sum)` (không dùng `atomic`/`critical`) | Lặp lại nhiều lần cùng seed (`N = 50021, p = 7`), kiểm kết quả nhất quán |
| **Agglomeration** | `#pragma omp for schedule(static)` với `long long i` | Kiểm biên `N = 0, 1, 7` và các kích thước lẻ/không chia hết `p` (`1, 3, 7, 13, ..., 100003`) |
| **Mapping** | `num_threads(num_threads)` + `omp_get_num_threads()` trong `#pragma omp single`; kiểm nhất quán `actual_threads` giữa các lượt benchmark | Kiểm `1 <= actual <= min(p, thread_limit)`, kèm ca test yêu cầu 8 luồng dưới `OMP_THREAD_LIMIT=4` (`dot_product_thread_limit_4`) |
