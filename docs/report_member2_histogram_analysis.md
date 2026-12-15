# Histogram cục bộ và kết quả thí nghiệm B trên Ryzen

## 1. Bộ nhớ phụ và chi phí gộp

Trong [histogram_local.cpp](../src/histogram_local.cpp), mỗi luồng có một hàng gồm `B` bộ đếm 64 bit trong mảng `local_hists`. Khoảng cách giữa hai đầu hàng liên tiếp, tính theo số phần tử, là `stride`.

- **Local** dùng `stride = B`. Với `p` luồng, các hàng chiếm `p × B × 8` byte.
- **Padded** căn địa chỉ đầu mảng theo 64 byte và dùng `stride = ceil(B / 8) × 8`. Trên máy có dòng cache 64 byte, hai hàng liền nhau không dùng chung dòng cache.

Một luồng cấp phát và đặt các bộ đếm về 0 trong khối `omp single`. Điểm đồng bộ cuối khối bảo đảm các luồng chỉ bắt đầu đếm khi mảng đã sẵn sàng. Vòng lặp `omp for schedule(static)` chia các phần tử cho từng luồng. Mỗi luồng chỉ ghi vào hàng của mình. Khi tất cả đã đếm xong và ra khỏi vùng song song, luồng chính cộng các hàng theo từng bin, tổng cộng `p × B` phép cộng.

### Bảng 1. Bộ nhớ dành cho các hàng đếm và số phép cộng khi gộp với 6 luồng

|             Số bin `B` | `stride` bản chuẩn | `stride` bản `padded` (bội 8) | Bộ nhớ phụ trợ `local` (byte) | Bộ nhớ phụ trợ `padded` (byte) | Số phép cộng bước gộp (`p × B`) | Kích thước mỗi hàng                |
| ---------------------: | -----------------: | ----------------------------: | ----------------------------: | -----------------------------: | ------------------------------: | ---------------------------------------------------- |
|                     16 |                 16 |                            16 |              768 B (0.75 KiB) |               768 B (0.75 KiB) |                              96 | Mỗi hàng 128 B     |
|                     64 |                 64 |                            64 |            3,072 B (3.00 KiB) |             3,072 B (3.00 KiB) |                             384 | Mỗi hàng 512 B     |
|                    256 |                256 |                           256 |          12,288 B (12.00 KiB) |           12,288 B (12.00 KiB) |                           1,536 | Mỗi hàng 2,048 B  |
| 10 _(minh họa `B` không chia hết cho 8)_ |                 10 |                            16 |                         480 B |                          768 B |                              60 | Local 80 B, Padded 128 B |

Với 16, 64 và 256 bin, hai bản dùng cùng dung lượng bộ nhớ cho các hàng đếm, từ 0,75 đến 12 KiB với 6 luồng. Padded còn căn địa chỉ đầu mảng theo 64 byte. Khi có 256 bin, bước gộp cần 1.536 phép cộng sau khi đếm 100 triệu phần tử.

---

## 2. Môi trường đo và giao thức thực nghiệm Nhóm B

Nhóm dùng [run_exp_b.py](../scripts/run_exp_b.py) để chạy bản Release trên Ryzen 5 7535HS. Có thể đối chiếu [120 lượt đo](../results/exp_b_raw.csv) với [bảng tổng hợp](../results/exp_b_summary.csv) và [cấu hình máy](../results/exp_b_env.json).

- **Phần cứng:** CPU `AMD Ryzen 5 7535HS with Radeon Graphics` (6 lõi vật lý / 12 luồng logic), RAM 15.32 GB.
- **Hệ điều hành:** Windows 11 (`Windows-10-10.0.26300-SP0`, x86_64).
- **Môi trường biên dịch:** MSVC 19.44 (`_MSC_FULL_VER=194435228`, Visual Studio 17 2022), C++17, chế độ `Release`, `_OPENMP=200203`, `OMP_DYNAMIC=FALSE`. [CMakeLists.txt](../CMakeLists.txt) đặt cờ `/O2` cho MSVC Release. Đợt Ryzen không lưu lệnh biên dịch, commit đo, SHA-256 của executable hay phiên bản DLL OpenMP.
- **Thư viện vẽ biểu đồ:** Python 3.11.9, Matplotlib 3.11.0 (BSD-compatible PSF/Matplotlib License).
- **Cấu hình Nhóm B:**
  - Kích thước dữ liệu lớn: `N = 100,000,000` (`10^8` phần tử `uint8_t`, ~95.4 MiB).
  - Số luồng đo song song: `p = P = 6` (bằng số lõi vật lý, mọi lượt song song đều dùng đủ 6 luồng).
  - Số bin khảo sát: `B ∈ {16, 64, 256}`.
  - Phân phối: `uniform` và `skewed` (~90% giá trị 0), `seed = 42` cố định.
  - Lượt đo: `warmup = 1`, `reps = 5` lần đo chính thức/cấu hình. Mỗi cặp `(B, dist)` có mốc `serial` (`p = 1`) riêng.
  - `T_total` trong bảng Ryzen là thời gian thuật toán, gồm khởi tạo bộ đếm, cấp phát và đặt các hàng cục bộ về 0 nếu có, đếm và gộp. Thời gian sinh đầu vào nằm ngoài khoảng đo.
  - CSV thô cho phép đối chiếu tổng số phần tử và bin 0 với Serial. Chỉ các đợt A và B trên i5 có log so sánh từng bin và bảng thời gian toàn tiến trình cho histogram.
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

### Biểu đồ từ `exp_b_summary.csv`

![Thời gian thực thi theo số bin](../results/charts/exp_b_runtime_by_bins.png)

![Speedup và Efficiency theo số bin](../results/charts/exp_b_speedup_efficiency.png)

![Đối chiếu Local chuẩn và Local Padded](../results/charts/exp_b_local_vs_padded.png)

---

## 4. Phân tích kết quả trên Ryzen

Ở sáu cặp phân phối và số bin, thời gian trung vị của Atomic bằng **18,89–35,61 lần** Local. Atomic chậm hơn Serial trong cả sáu trường hợp. Tranh chấp khi cập nhật bộ đếm chung là một cách giải thích phù hợp. Thí nghiệm không ghi lệnh máy, bộ đếm phần cứng hay xung nhịp để định lượng từng nguyên nhân.

Với Skewed, speedup Local theo thứ tự 16, 64 và 256 bin là **4,23×, 4,95× và 3,54×**. Serial cũng chậm hơn đáng kể khi chuyển từ Uniform sang Skewed. Cần đọc cả thời gian tuyệt đối khi so sánh hai phân phối.

Padded nhanh hơn Local theo median ở 5/6 cấu hình. Ngoại lệ là Uniform 256 bin, với 32,56 ms so với 24,42 ms. Ở Skewed 64 bin, khoảng cách 0,51 ms nhỏ hơn IQR của từng phương án. Mỗi cấu hình chỉ có năm lượt cùng seed. Các phép đo này chưa tách riêng tác động của false sharing.

## 5. Kiểm tra và đo lại

Chạy từ gốc repo bằng PowerShell với Python 3.10+ và Matplotlib. Lệnh đầu kiểm 120 lượt Ryzen đã lưu. Các lệnh sau dùng bản Release MSVC đã build và thư mục mới. Nếu dùng Ninja, thay đường dẫn executable bằng `build/histogram_bench.exe`. Tách kết quả khác máy hoặc compiler khi phân tích.

```powershell
python -X utf8 scripts/check_results.py results --ryzen
if ($LASTEXITCODE) { throw 'CSV Ryzen không khớp' }
$out = "build-ryzen-$(Get-Date -Format yyyyMMdd_HHmmss_fff)"
$env:OMP_DYNAMIC = 'FALSE'
python -X utf8 scripts/run_exp_b.py --bin build/Release/histogram_bench.exe --out-dir $out
if ($LASTEXITCODE) { throw 'Đo B thất bại' }
python -X utf8 scripts/check_results.py $out --ryzen
if ($LASTEXITCODE) { throw 'Kiểm tra B thất bại' }
python -X utf8 scripts/plot_exp_b.py --summary "$out/exp_b_summary.csv" --out-dir "$out/charts"
```
