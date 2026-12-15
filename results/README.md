# Kết quả trên Intel Core i5-14400F

Máy đo chạy Windows 11 với 10 lõi, 16 luồng logic, RAM 31,76 GB, GCC 16.2.0 và libgomp. Cả ba đợt dùng seed 42, một lượt làm nóng rồi năm lượt đo trong mỗi tiến trình. A đo ngày 10/12/2026, B và C đều đo ngày 14/12/2026. Cả ba đợt dùng mã thuật toán và runner chung tại `6878636`. B và C dùng thêm script ghi thời gian trong `scripts/measure_bc.py`.

Sau đợt đo, nhóm đã bổ sung kiểm tra dữ liệu và bỏ thao tác sao chép vector khi CLI trả kết quả Padded. Các bảng ở đây giữ số liệu gốc. A và B trên i5 không đo Padded.

| Đợt | Cấu hình | Lượt đo | Kiểm tra | Biểu đồ |
|---|---:|---:|---|---|
| [A](exp_a/README.md) | 42 | 210 | [36 so sánh từng bin](exp_a/bin-checks.log) | [Speedup](exp_a/figures/hist_group_A_speedup.png) |
| [B](exp_b/summary.csv) | 18 | 90 | [12 so sánh từng bin](exp_b/bin-checks.log) | [Thời gian theo số bin](exp_b/figures/hist_group_B_bins.png) |
| [C](exp_c/summary.csv) | 12 | 60 | [9 cấu hình OpenMP khớp Serial](exp_c/raw.csv) | [Thời gian](exp_c/figures/dot_time_vs_threads.png) · [Speedup và efficiency](exp_c/figures/dot_speedup_efficiency.png) |

Ba thư mục `exp_a`, `exp_b` và `exp_c` tương ứng với ba thí nghiệm trong kế hoạch nhóm. Trong `provenance.json`, các tham số dòng lệnh vẫn giữ tên thư mục tại thời điểm đo. Đường dẫn CSV hiện tại nằm trong `environment.json`.

Ba đợt trên i5 có 360 lượt đo thuật toán. Cộng thêm 120 lượt [B trên Ryzen/MSVC của Quân](../docs/report_member2_histogram_analysis.md) là 480 lượt. Mỗi speedup dùng mốc Serial của chính đợt đó với cùng N, seed, số bin và phân phối nếu có. [Tám vòng C bổ sung](#đọc-kết-quả-đo-lặp) được thống kê riêng theo 96 tiến trình.

## Đọc số liệu

- Trong mỗi thư mục, `raw.csv` ghi `time_ms` cho từng lượt thuật toán. Với năm thời gian đã sắp tăng, median là số thứ ba và IQR bằng số thứ tư trừ số thứ hai. Trong `summary.csv`, speedup bằng median Serial chia median phương án, efficiency bằng speedup chia số luồng thực tế.
- `wall.csv` ghi một khoảng cho cả tiến trình, gồm khởi động, sinh dữ liệu, làm nóng, đo, kiểm tra, thu đầu ra và thoát. Ví dụ C ở N = 10⁸ với sáu luồng có median 5,4079 ms và cả tiến trình mất 331,2543 ms. Các lệnh histogram đối chiếu toàn bộ bin chạy riêng sau khi đo. Trong đợt đo, runner kiểm bin 0 và tổng với Serial.
- `environment.json` ghi cấu hình máy. Dùng lệnh biên dịch trong `provenance.json` để trích cờ thực tế vì cột `cxx_flags` trong CSV chỉ tóm tắt theo compiler. Đường dẫn máy đo được rút gọn. SHA trong metadata chỉ phiên bản đo gốc trên máy nhóm. B và C dùng Release với `-O3 -DNDEBUG -std=c++17 -Wall -Wextra -O3 -fopenmp`. Tất cả cấu hình nhận đủ số luồng yêu cầu.
- IQR vượt 15% median ở 8/42 cấu hình A và 1/18 cấu hình B (Local, Skewed, 16 bin). Cả 12 cấu hình C đều dưới ngưỡng. Các bảng giữ đủ mọi lượt đo. Năm lượt trong cùng tiến trình có chung dữ liệu và trạng thái máy.

## Histogram ở N = 10⁸

Ở B, khi số bin tăng từ 16 lên 64 rồi 256, median Local sáu luồng với Uniform giảm từ 57,1251 xuống 29,9646 rồi 15,5745 ms. Speedup tương ứng là 0,68, 1,21 và 2,58 lần. Với Skewed và 256 bin, Local mất 27,5139 ms, speedup đạt 4,97 lần vì Serial mất tới 136,8687 ms. A ở cùng cấu hình đạt 4,69 lần. Atomic chậm hơn Serial ở cả sáu cặp số bin và phân phối trong B.

## Tích vô hướng trong đợt gốc

| N | Serial (ms) | OpenMP 2 luồng (ms) | OpenMP 6 luồng (ms) | Speedup tốt nhất |
|---:|---:|---:|---:|---:|
| 10⁶ | 0,1502 | 0,1155 | 0,1178 | 1,30 lần ở 2 luồng |
| 10⁷ | 1,4434 | 0,8984 | 1,8815 | 1,61 lần ở 2 luồng |
| 10⁸ | 13,6420 | 8,6321 | 5,4079 | 2,52 lần ở 6 luồng |

Trong đợt gốc với 10⁷ phần tử, sáu luồng chậm hơn Serial. **Kết luận này thay đổi khi đo lặp.** Sáu luồng nhanh nhất trong cả tám vòng cân bằng ở 10⁷ và 10⁸ phần tử. Xem [số liệu từng vòng](exp_c/blocks.csv) trước khi kết luận. Trong đợt gốc ở 10⁸ phần tử, sáu luồng đạt efficiency 42,04%. Đợt đo này chưa tách riêng ảnh hưởng của lịch chạy luồng, bộ nhớ và chi phí reduction.

## Tái lập từ checkout sạch

Chạy PowerShell tại gốc repo. Đặt thư mục `bin` của MinGW-w64 lên đầu PATH trong [phiên PowerShell dùng để build và chạy](../README.md#chuẩn-bị-môi-trường). Cần GCC có OpenMP và libgomp, Ninja, CMake/CTest 3.20+ và Python 3.10+. Các lệnh sau dùng thư mục mới để bảo toàn dữ liệu cũ.

```powershell
$work = "build-check-$(Get-Date -Format yyyyMMdd_HHmmss_fff)"
$env:OMP_DYNAMIC = 'FALSE'
python -m venv "$work/venv"
if ($LASTEXITCODE) { throw 'Tạo venv thất bại' }
$py = (Resolve-Path -LiteralPath "$work/venv/Scripts/python.exe").Path
& $py -m pip install matplotlib
if ($LASTEXITCODE) { throw 'Cài Matplotlib thất bại' }
cmake -S . -B $work -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON "-DPython3_EXECUTABLE:FILEPATH=$py"
if ($LASTEXITCODE) { throw 'CMake thất bại' }
cmake --build $work
if ($LASTEXITCODE) { throw 'Build thất bại' }
ctest --test-dir $work -C Release -V
if ($LASTEXITCODE) { throw 'CTest thất bại' }
foreach ($dir in 'exp_a','exp_b','exp_c') {
    & $py -X utf8 scripts/check_results.py "results/$dir"
    if ($LASTEXITCODE) { throw $dir }
    & $py -X utf8 scripts/plot_results.py --summary "results/$dir/summary.csv" --out-dir "$work/figures"
    if ($LASTEXITCODE) { throw $dir }
}
```

CMake dùng Python của môi trường vừa tạo. Trong đầu ra chi tiết của CTest, kiểm tra cả 8 ca đều đạt và `benchmark_pipeline` báo `Ran 9 tests` cùng `OK`. Nếu Python thiếu Matplotlib, bộ kiểm thử bỏ qua hai ca kiểm tra hình và báo `skipped=2`.

Để đo lại B và C, tiếp tục trong cùng cửa sổ. Đợi từng đợt kết thúc trước khi bắt đầu đợt tiếp theo. Xem [quy trình A](exp_a/README.md) để đo lại A.

```powershell
foreach ($g in 'B','C') {
    & $py -B -X utf8 scripts/measure_bc.py $g $work "$work/pilot-$g" --pilot
    if ($LASTEXITCODE) { throw $g }
    & $py scripts/check_results.py "$work/pilot-$g" --pilot
    if ($LASTEXITCODE) { throw $g }
    & $py -B -X utf8 scripts/measure_bc.py $g $work "$work/full-$g"
    if ($LASTEXITCODE) { throw $g }
    & $py scripts/check_results.py "$work/full-$g"
    if ($LASTEXITCODE) { throw $g }
    & $py -X utf8 scripts/plot_results.py --summary "$work/full-$g/summary.csv" --out-dir "$work/full-$g/figures"
    if ($LASTEXITCODE) { throw $g }
}
```

Đợt thử giảm N đi 1.000 lần. Script ghi thêm các CSV tách theo cấu hình trong `configs` khi chạy lại. Bản lưu trong Git dùng `raw.csv` cho toàn bộ cấu hình.

Mặc định `scripts/run_bench.py` dùng 1, 2, 10 luồng và hai lượt làm nóng cho lần chạy thử. Các lệnh tái lập ở đây dùng 1, 2, 6 luồng cho A và C, 6 luồng cho các phương án song song của B và một lượt làm nóng cho mỗi cấu hình.

Khi dùng riêng `scripts/run_bench.py`, tùy chọn `--if-exists append` nối các cấu hình mới và lưu từng đợt trong `environment.json` ở trường `batches`. Với thư mục có log đo riêng như `wall.csv`, hãy dùng thư mục mới để giữ các log khớp với CSV. Nếu CSV chứa nhiều đợt, dùng `--group`, `--tag` hoặc `--n` trong `scripts/plot_results.py` để chọn dữ liệu. Ví dụ, `--group B --n 100000000 --prefix B100M_` chọn B ở 100 triệu phần tử và đặt tiền tố riêng cho ảnh.

## Đọc kết quả đo lặp

Với C, mỗi vòng đổi vị trí Serial và OpenMP 1, 2, 6 luồng. Mỗi cấu hình lấy median năm lượt sau một warm-up. Trung vị của tám tỷ số Serial/OpenMP sáu luồng là 0,74×, 2,46× và 2,66× ở N = 10⁶, 10⁷ và 10⁸. Hai hình ở trên mô tả đợt gốc. Xem [đồ thị tám vòng](exp_c/figures/balanced.png) để đánh giá biến động.

[balanced.csv](exp_c/balanced.csv) lưu mỗi tiến trình một dòng, gồm thời gian toàn tiến trình và năm thời gian thuật toán tính bằng ms. Đã đối chiếu 96 lệnh, mã thoát và SHA-256 executable với log gốc. Các số 201–208 dùng để đổi thứ tự chạy, seed dữ liệu luôn là 42. Mỗi cấu hình xuất hiện hai lần ở từng vị trí cho mỗi N. Trong [bảng kết quả từng vòng](exp_c/blocks.csv), sáu luồng nhanh nhất ở 1/8 vòng với N = 10⁶ và 8/8 vòng ở cả N = 10⁷ lẫn N = 10⁸. Các tỷ lệ này chỉ mô tả tám vòng đã lưu trên máy i5.

## Nguồn và kiểm tra bổ sung

`original_commit` trong B/C là mã commit nội bộ của bản đo, không cần checkout commit này. Đã so sánh `src`, `include`, `CMakeLists.txt` và `scripts/run_bench.py` tại commit đó với `6878636` và không thấy khác biệt. Script bao ngoài lúc đo có SHA-256 ghi theo LF. Bản hiện tại bổ sung kiểm tra đầu vào và metadata. SHA của DLL chỉ xác định tệp tìm được, không chứng minh DLL thực tế được nạp. Khi chạy từ ZIP, các trường Git để trống. Hash nguồn ghi trạng thái lúc đo, nên build mới sau mỗi lần sửa mã.

Các lệnh sau kiểm tra dữ liệu đã lưu, không cần build hoặc Matplotlib. Dùng Python thông thường, không bật `-O`.

```powershell
python -X utf8 scripts/check_results.py results --ryzen
python -X utf8 scripts/balanced_c.py
```

### Vẽ lại hình từ dữ liệu đã lưu

Sau khi tạo môi trường Python ở trên, dùng `--plot` để vẽ lại [blocks.csv](exp_c/blocks.csv). Tùy chọn này luôn đọc dữ liệu trong repo.

```powershell
& $py -X utf8 scripts/balanced_c.py --plot "$work/balanced.png"
if ($LASTEXITCODE) { throw 'Không vẽ được biểu đồ C' }
```

### Đo lại tám vòng C

Dùng thư mục mới cho mỗi lần chạy. Đọc `balanced.csv` và `blocks.csv` trong thư mục vừa tạo để phân tích đợt mới. Lệnh này chỉ xuất bảng số liệu.

```powershell
& $py -X utf8 scripts/balanced_c.py "$work/dot_product.exe" "$work/balanced"
if ($LASTEXITCODE) { throw 'Đo lại tám vòng C thất bại' }
```
