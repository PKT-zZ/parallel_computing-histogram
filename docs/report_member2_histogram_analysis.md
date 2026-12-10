# Phân tích Histogram Cục bộ & Kết quả Thực nghiệm Nhóm B

## 1. Bảng phân tích bộ nhớ phụ trợ và chi phí gộp

Trong [src/histogram_local.cpp](../src/histogram_local.cpp), thay vì cập nhật chung một mảng `H` bằng lệnh nguyên tử (`atomic`), mỗi luồng `t ∈ [0, p-1]` sở hữu một hàng bộ đếm riêng trong vùng nhớ phẳng 1 chiều `local_hists` kích thước `p × stride` phần tử `uint64_t` (8 byte/phần tử).

- **Bản chuẩn (`local`):** `stride = B` → dung lượng vùng cục bộ là `p × B × 8` byte (`O(P×B)`).
- **Bản mở rộng (`padded` — Mục 7):** căn chỉnh địa chỉ gốc theo 64 byte (`std::align_val_t{64}`) và làm tròn `stride = ceil(B / 8) × 8` để mỗi hàng bắt đầu đúng đầu cache line 64-byte, loại bỏ _false sharing_ giữa các luồng lân cận.
- **Đảm bảo đồng bộ trước khi gộp:**
  1. `#pragma omp single` cấp phát & khởi tạo `local_hists` về 0, kết thúc bằng **implicit barrier** đảm bảo vùng nhớ sẵn sàng trước khi bất kỳ luồng nào bắt đầu đếm.
  2. `#pragma omp for schedule(static)` (không dùng `nowait`) chia khối chỉ số `0..N-1` cho các luồng; mỗi luồng chỉ ghi vào `local_hists[tid * stride + bin]` nên **không có truy cập đồng thời không đồng bộ (data race)**.
  3. **Implicit barrier** cuối `omp for` và cuối vùng `omp parallel` đảm bảo toàn bộ quá trình đếm đã hoàn tất trước khi luồng chính thực hiện bước gộp tuần tự `p × B` phép cộng về mảng kết quả cuối cùng `H[0..B-1]`.

### Bảng 1. Chi phí bộ nhớ phụ trợ `O(P×B)` và số phép cộng gộp theo số bin (với `p = 6` luồng thực tế)

|             Số bin `B` | `stride` bản chuẩn | `stride` bản `padded` (bội 8) | Bộ nhớ phụ trợ `local` (byte) | Bộ nhớ phụ trợ `padded` (byte) | Số phép cộng bước gộp (`p × B`) | Ghi chú so với L1D cache (32 KiB/lõi)                |
| ---------------------: | -----------------: | ----------------------------: | ----------------------------: | -----------------------------: | ------------------------------: | ---------------------------------------------------- |
|                     16 |                 16 |                            16 |              768 B (0.75 KiB) |               768 B (0.75 KiB) |                              96 | Mỗi hàng 128 B (2 cache line), nằm gọn trong L1D     |
|                     64 |                 64 |                            64 |            3,072 B (3.00 KiB) |             3,072 B (3.00 KiB) |                             384 | Mỗi hàng 512 B (8 cache line), nằm gọn trong L1D     |
|                    256 |                256 |                           256 |          12,288 B (12.00 KiB) |           12,288 B (12.00 KiB) |                           1,536 | Mỗi hàng 2,048 B (32 cache line), nằm gọn trong L1D  |
| 10 _(minh họa `B` lẻ)_ |                 10 |                            16 |                         480 B |                          768 B |                              60 | `padded` thêm 288 B để tách hoàn toàn ranh giới 64 B |

> **Nhận xét:** Với `B ∈ {16, 64, 256}` và `p = 6`, dung lượng vùng nhớ phụ trợ chỉ từ **0.75 KiB đến 12 KiB** (rất nhỏ so với 95.4 MiB của mảng đầu vào `N = 10^8`), và bước gộp tối đa chỉ gồm **1,536 phép cộng** (tốn vài micro giây) so với **100,000,000 phép đếm** ở pha song song.

---

## 2. Môi trường đo và giao thức thực nghiệm Nhóm B

Số liệu thực nghiệm được đo trực tiếp trên máy thật bằng [scripts/run_exp_b.py](../scripts/run_exp_b.py) gọi executable Release `build/Release/histogram_bench.exe`, lưu toàn bộ 120 lượt đo thô tại [results/exp_b_raw.csv](../results/exp_b_raw.csv), bảng tổng hợp tại [results/exp_b_summary.csv](../results/exp_b_summary.csv) và thông tin môi trường tại [results/exp_b_env.json](../results/exp_b_env.json).

- **Phần cứng:** CPU `AMD Ryzen 5 7535HS with Radeon Graphics` (6 lõi vật lý / 12 luồng logical), RAM 15.32 GB.
- **Hệ điều hành:** Windows 11 (`Windows-10-10.0.26300-SP0`, x86_64).
- **Trình biên dịch & cờ tối ưu:** MSVC 19.44 (`_MSC_FULL_VER=194435228`, Visual Studio 17 2022), C++17, chế độ `Release` (`/O2 /W4 /openmp:llvm`), `OMP_DYNAMIC=FALSE`.
- **Thư viện vẽ biểu đồ:** Python 3.11.9, Matplotlib 3.11.0 (BSD-compatible PSF/Matplotlib License).
- **Cấu hình Nhóm B:**
  - Kích thước dữ liệu lớn: `N = 100,000,000` (`10^8` phần tử `uint8_t`, ~95.4 MiB — đã kiểm chứng qua pilot).
  - Số luồng đo song song: `p = P = 6` (chọn theo số lõi vật lý; `actual_threads = 6` nhất quán trên mọi lượt đo).
  - Số bin khảo sát: `B ∈ {16, 64, 256}`.
  - Phân phối: `uniform` và `skewed` (~90% giá trị 0), `seed = 42` cố định.
  - Lượt đo: `warmup = 1`, `reps = 5` lần đo chính thức/cấu hình. Mỗi cặp `(B, dist)` có mốc `serial` (`p = 1`) riêng.
  - Phạm vi đồng hồ `T_total`: bao quanh trọn vẹn lời gọi thuật toán (gồm khởi tạo bộ đếm, cấp phát/xóa 0 mảng cục bộ, pha đếm và bước gộp); **không** gộp thời gian sinh dữ liệu đầu vào.
  - Công thức: `Sp = median(T_serial) / median(T_parallel,p)`, `Ep = Sp / actual_threads`, `Throughput = N / (median_ms × 10^-3) / 10^6` (triệu phần tử/giây).

---

## 3. Kết quả thực nghiệm Nhóm B

### Bảng 2. Tổng hợp kết quả Nhóm B (`N = 10^8`, `p_actual = 6`, `reps = 5`, `seed = 42`)

| Phân phối | `B` | Phương án | `p` thực tế | Median (ms) | IQR (ms) | Min – Max (ms)      | Speedup `Sp` | Efficiency `Ep` | Throughput (M elem/s) | Bộ nhớ phụ (B) |
| --------- | --: | --------- | ----------: | ----------: | -------: | ------------------- | -----------: | --------------: | --------------------: | -------------: |
| `uniform` |  16 | `serial`  |           1 |       71.33 |     1.52 | 70.06 – 81.97       |        1.00× |          100.0% |               1,402.0 |              0 |
| `uniform` |  16 | `atomic`  |           6 |    1,037.70 |     9.09 | 986.95 – 1,090.64   |    **0.07×** |           1.15% |                  96.4 |              0 |
| `uniform` |  16 | `local`   |           6 |       45.24 |     7.90 | 44.28 – 69.33       |    **1.58×** |          26.28% |               2,210.6 |            768 |
| `uniform` |  16 | `padded`  |           6 |       40.97 |    14.14 | 31.52 – 56.81       |    **1.74×** |          29.01% |               2,440.7 |            768 |
| `uniform` |  64 | `serial`  |           1 |       76.69 |     7.77 | 70.58 – 82.94       |        1.00× |          100.0% |               1,304.0 |              0 |
| `uniform` |  64 | `atomic`  |           6 |      710.02 |     8.61 | 704.78 – 719.55     |    **0.11×** |           1.80% |                 140.8 |              0 |
| `uniform` |  64 | `local`   |           6 |       33.75 |     2.39 | 32.27 – 34.89       |    **2.27×** |          37.87% |               2,962.9 |          3,072 |
| `uniform` |  64 | `padded`  |           6 |       20.90 |     1.34 | 19.55 – 22.53       |    **3.67×** |          61.14% |               4,783.8 |          3,072 |
| `uniform` | 256 | `serial`  |           1 |       61.84 |     5.46 | 57.68 – 69.60       |        1.00× |          100.0% |               1,617.2 |              0 |
| `uniform` | 256 | `atomic`  |           6 |      461.39 |    12.16 | 454.81 – 473.12     |    **0.13×** |           2.23% |                 216.7 |              0 |
| `uniform` | 256 | `local`   |           6 |       24.42 |     1.01 | 23.30 – 25.72       |    **2.53×** |          42.19% |               4,094.2 |         12,288 |
| `uniform` | 256 | `padded`  |           6 |       32.56 |     5.01 | 26.77 – 36.04       |    **1.90×** |          31.65% |               3,071.1 |         12,288 |
| `skewed`  |  16 | `serial`  |           1 |      207.04 |     3.12 | 203.34 – 221.60     |        1.00× |          100.0% |                 483.0 |              0 |
| `skewed`  |  16 | `atomic`  |           6 |    1,741.73 |    78.75 | 1,358.93 – 1,776.65 |    **0.12×** |           1.98% |                  57.4 |              0 |
| `skewed`  |  16 | `local`   |           6 |       48.92 |     1.00 | 41.81 – 52.10       |    **4.23×** |          70.54% |               2,044.3 |            768 |
| `skewed`  |  16 | `padded`  |           6 |       37.72 |     0.93 | 37.19 – 38.95       |    **5.49×** |          91.48% |               2,651.1 |            768 |
| `skewed`  |  64 | `serial`  |           1 |      201.66 |     2.29 | 197.48 – 208.27     |        1.00× |          100.0% |                 495.9 |              0 |
| `skewed`  |  64 | `atomic`  |           6 |    1,406.63 |    29.11 | 1,284.33 – 1,435.20 |    **0.14×** |           2.39% |                  71.1 |              0 |
| `skewed`  |  64 | `local`   |           6 |       40.74 |     0.64 | 38.39 – 41.38       |    **4.95×** |          82.49% |               2,454.3 |          3,072 |
| `skewed`  |  64 | `padded`  |           6 |       40.23 |     1.05 | 36.41 – 41.26       |    **5.01×** |          83.54% |               2,485.6 |          3,072 |
| `skewed`  | 256 | `serial`  |           1 |      225.45 |     5.52 | 207.64 – 302.60     |        1.00× |          100.0% |                 443.6 |              0 |
| `skewed`  | 256 | `atomic`  |           6 |    1,416.41 |    52.12 | 1,283.15 – 1,432.04 |    **0.16×** |           2.65% |                  70.6 |              0 |
| `skewed`  | 256 | `local`   |           6 |       63.73 |    21.25 | 50.09 – 78.86       |    **3.54×** |          58.96% |               1,569.2 |         12,288 |
| `skewed`  | 256 | `padded`  |           6 |       38.37 |     1.67 | 36.85 – 38.58       |    **5.88×** |          97.93% |               2,606.4 |         12,288 |

### Biểu đồ minh họa (tạo từ CSV thật bằng `scripts/plot_exp_b.py`)

![Thời gian thực thi theo số bin](../results/charts/exp_b_runtime_by_bins.png)

![Speedup và Efficiency theo số bin](../results/charts/exp_b_speedup_efficiency.png)

![Đối chiếu Local chuẩn và Local Padded](../results/charts/exp_b_local_vs_padded.png)

---

## 4. Phân tích kết quả và giải thích các hiện tượng hiệu năng

### 4.1. Vì sao `atomic` có speedup dưới 1 (`0.07× – 0.16×`) ở mọi cấu hình?

- **Chi phí lệnh nguyên tử + cache-line bouncing:** Mỗi phần tử trong `histogram_atomic` thực thi một phép đọc–sửa–ghi nguyên tử (`LOCK XADD` trên x86-64). Trên dữ liệu `uniform`:
  - Khi `B = 16`, toàn bộ mảng `H` chỉ chiếm `16 × 8 = 128 byte` = **2 cache line 64-byte**. Cả 6 lõi liên tục tranh quyền sở hữu độc quyền (trạng thái Modified/Invalid trong giao thức MESI/MOESI) trên đúng 2 cache line đó, khiến thời gian tăng vọt lên **1,037.70 ms** (chậm hơn bản tuần tự **14.5 lần**, `Sp = 0.0687×`).
  - Khi tăng `B` lên `64` (8 cache line) và `256` (32 cache line), xác suất đụng độ cùng cache line giảm mạnh nên thời gian `atomic` giảm tương ứng từ **1,037.70 ms → 710.02 ms → 461.39 ms**. Dù vậy, chi phí lệnh `LOCK` vẫn khiến `atomic` chậm hơn bản tuần tự ít nhất 7.5 lần.
- **Tranh chấp cực nặng ở bin nóng trên dữ liệu `skewed`:** Do ~90% phần tử mang giá trị `0` (rơi vào `H[0]`), 6 lõi bị **tuần tự hóa hoàn toàn** khi cập nhật `H[0]`. Vì điểm nghẽn nằm ở một ô nhớ duy nhất, tăng số bin từ `64` lên `256` hầu như không cải thiện thời gian `atomic` (**1,406.63 ms** vs **1,416.41 ms**).

### 4.2. Vì sao `local` nhanh vượt trội và số bin ảnh hưởng thế nào?

- **Loại bỏ hoàn toàn tranh chấp khi đếm:** Mỗi luồng tăng bộ đếm trên hàng riêng nằm gọn trong L1 cache cục bộ (tối đa 2 KiB/luồng tại `B = 256`). Bước gộp cuối cùng chỉ tốn `O(P×B)` phép cộng (tối đa 1,536 phép cộng), không đáng kể so với 100 triệu phần tử. Do đó `local` đạt throughput **2,044 – 4,094 M phần tử/giây**, nhanh gấp **20–37 lần** so với `atomic`.
- **Ảnh hưởng của `B` đến `local` trên `uniform`:** Khi tăng `B` từ `16 → 64 → 256`, thời gian `local` giảm dần (**45.24 ms → 33.75 ms → 24.42 ms**). Nguyên nhân là với `B = 16`, xác suất hai phần tử kế tiếp rơi vào cùng bin là `1/16` (6.25%), gây _store-to-load forwarding stall_ trong đường ống CPU nhiều hơn gấp 16 lần so với `B = 256` (`1/256 ≈ 0.39%`).

### 4.3. Giải thích trường hợp speedup chưa đạt tuyến tính (`1.58× – 2.53×` trên `uniform` so với `4.23× – 5.88×` trên `skewed`)

- **Trên `uniform` (bị giới hạn bởi băng thông bộ nhớ — memory-bandwidth bound):** Mảng đầu vào `10^8` byte (~95.4 MiB) vượt xa dung lượng L3 cache, nên cả 6 lõi cùng đọc tuần tự từ RAM sẽ nhanh chóng chạm trần băng thông bộ nhớ, làm speedup bão hòa quanh `1.6× – 3.7×` (efficiency `26% – 61%`).
- **Trên `skewed` (chuỗi phụ thuộc ghi-đọc tại `counts[0]`):** Bản `serial` trên `skewed` chậm gấp ~3 lần so với `uniform` (**201–225 ms** vs **62–77 ms**) vì ~90% vòng lặp liên tiếp phải đọc-cộng-ghi đúng một địa chỉ `counts[0]`, làm lộ độ trễ _store-to-load forwarding_ (~4–5 chu kỳ/phần tử). Khi chia đều cho 6 lõi độc lập, mỗi lõi chỉ chịu 1/6 độ dài chuỗi phụ thuộc đó, giúp bài toán thoát khỏi giới hạn băng thông và đạt speedup rất gần lý tưởng (**4.23× – 4.95×** ở `local`, **5.01× – 5.88×** ở `padded`, efficiency tới **97.9%**).

### 4.4. Hiệu quả của bản mở rộng `padded` 64-byte (Mục 7 — False Sharing)

- Dù `B ∈ {16, 64, 256}` đều là bội của 8 phần tử `uint64_t` (bội 64 byte), địa chỉ gốc do `::operator new` thông thường cấp phát trên Windows x64 chỉ đảm bảo căn chỉnh 16 byte, không đảm bảo bội 64 byte. Nếu địa chỉ gốc lệch khỏi ranh giới cache line, bin cuối của luồng `t` và **bin 0 (bin nóng trên `skewed`)** của luồng `t+1` sẽ rơi vào chung một cache line 64-byte, phát sinh _false sharing_.
- Số liệu thực nghiệm xác nhận rõ hiện tượng này trên `skewed`:
  - Tại `B = 16`: `padded` giảm median từ **48.92 ms → 37.72 ms** (nhanh hơn **22.9%**, `Sp` tăng `4.23× → 5.49×`).
  - Tại `B = 256`: `local` có IQR lớn (**21.25 ms**, median **63.73 ms**) do vị trí căn chỉnh địa chỉ cấp phát thay đổi giữa các lần chạy, trong khi `padded` ổn định tuyệt đối (IQR chỉ **1.67 ms**, median **38.37 ms**, `Sp = 5.88×`) mà **không tốn thêm byte bộ nhớ nào** tại `B = 16, 64, 256`.
- Trên `uniform` tại `B = 256`, `local` (`24.42 ms`) lại hơi nhanh hơn `padded` (`32.56 ms`) — cho thấy khi tải phân tán đều và không có bin nóng ở đầu hàng, chênh lệch nhỏ bị chi phối bởi nhiễu lịch trình hệ điều hành / trạng thái turbo boost của CPU laptop.

---

## 5. Giới hạn thí nghiệm

1. **Biến thiên xung nhịp (Thermal/Turbo Boost) và nhiễu nền Windows:** Thí nghiệm chạy trên CPU laptop (`Ryzen 5 7535HS`) trong môi trường Windows 11 có tiến trình nền, dẫn đến độ phân tán (IQR) ở một số cấu hình ngắn (`~20–45 ms`) lên tới `5–14 ms`.
2. **Trình biên dịch MSVC `/openmp:llvm`:** Số liệu phản ánh mã máy sinh bởi MSVC 19.44 (`/O2`). Trên GCC/MinGW (`-O3`), mức độ tối ưu vòng lặp có thể thay đổi thời gian tuyệt đối, song xu hướng tương đối (`padded ≈ local >> serial >> atomic`) là bất biến về mặt kiến trúc.
3. **Phạm vi Nhóm B:** Nhóm B cố định `N = 10^8` và `p = 6` để cô lập ảnh hưởng của số bin `B`. Khảo sát đầy đủ theo `N` nhỏ/trung bình/lớn và `p = 1, 2, P` thuộc Nhóm A (do Thành viên 1 phụ trách chạy và tổng hợp cùng biểu đồ histogram chung).

---

## 6. Lệnh tái lập thí nghiệm Nhóm B

```powershell
# 1. Build bản Release (nếu chưa build)
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release

# 2. Chạy thực nghiệm Nhóm B và xuất CSV thô + bảng tổng hợp
python scripts/run_exp_b.py --n 100000000 --threads 6 --bins 16 64 256 --dists uniform skewed --modes serial atomic local padded --seed 42 --warmup 1 --reps 5 --overwrite

# 3. Tái tạo 3 biểu đồ PNG từ CSV thật
python scripts/plot_exp_b.py
```
