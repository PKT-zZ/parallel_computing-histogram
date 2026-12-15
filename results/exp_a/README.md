# Thực nghiệm A — Histogram

Nguyễn Khánh Toàn phụ trách thực nghiệm A. Dữ liệu được đo ngày 10/12/2026 từ mã nguồn tại [`6878636`](https://github.com/PKT-zZ/parallel_computing-histogram/commit/68786364ec67b647285df6b89b6e06e54723ce52), trên Intel Core i5-14400F, Windows 11, GCC 16.2.0 và OpenMP 5.2 (libgomp). Các cấu hình ghi sáu luồng đã nhận đủ sáu luồng OpenMP. Thiết lập chạy không ghim luồng vào từng lõi.

## Dữ liệu và cách kiểm chứng

Ma trận dùng N = 10⁶, 10⁷, 10⁸, B = 256, Uniform và Skewed, seed 42. Mỗi cặp N và phân phối có một cấu hình Serial. Atomic và Local chạy ở 1, 2 và 6 luồng. Có một lượt warm-up và năm lượt đo mỗi cấu hình.

| Tệp | Nội dung |
|---|---|
| [raw.csv](raw.csv) | 210 lượt đo thuật toán. `time_ms` gồm khởi tạo bộ đếm, đếm và gộp nếu có. Sinh dữ liệu, kiểm tra đầu ra và in kết quả nằm ngoài phạm vi này. |
| [summary.csv](summary.csv) | 42 cấu hình. Median và IQR tính từ năm lượt đo. Speedup bằng median Serial chia median phương án cùng đầu vào. Efficiency bằng speedup chia số luồng thực tế. |
| [wall.csv](wall.csv) | 42 khoảng đo cho các lần gọi chương trình đơn chế độ. Mỗi khoảng gồm khởi động, sinh dữ liệu, warm-up, năm lượt đo, kiểm tra, thu đầu ra và thoát. |
| [bin-checks.log](bin-checks.log) | 18 lần gọi riêng `--mode all` cho cùng tham số và executable. Cả 36 so sánh toàn bộ histogram Atomic/Local với Serial đều khớp. Trong 210 lượt đo, CLI còn kiểm tổng số phần tử và tính nhất quán giữa các lượt. |
| [environment.json](environment.json), [provenance.json](provenance.json) | Máy đo, phiên bản công cụ, lệnh biên dịch và SHA-256 của executable cùng tệp libgomp tìm thấy trong bộ MinGW. Dùng cờ trong `provenance.json` khi trích dẫn. Cột `cxx_flags` trong CSV do runner điền theo tên compiler. |
| [verify.py](verify.py), [biểu đồ](figures/hist_group_A_speedup.png) | Script kiểm ma trận, thống kê và các điểm trên biểu đồ. Biểu đồ trong thư mục này được vẽ lại từ cùng bảng summary với chú thích thời gian thuật toán. |

Đường dẫn tuyệt đối trong metadata và log đã được rút gọn. Các lệnh tái lập bên dưới dùng công cụ trên PATH và thư mục tương đối với gốc repo.

## Nhận xét

Với N = 10⁸ và Skewed, median của Serial là 136,126 ms. Khi tăng từ 1 lên 2 rồi 6 luồng, median của Atomic tăng từ 418,134 lên 872,608 rồi 1.085,934 ms. Median của Local giảm từ 150,525 xuống 73,293 rồi 29,027 ms. Local sáu luồng đạt speedup 4,69 lần và efficiency 78,16%. Thời gian cả tiến trình cho cấu hình Local này là 962,0194 ms, gồm năm lượt đo và các bước được mô tả trong bảng trên.

Ở N = 10⁸ và sáu luồng, Local đo được 14,041 ms với Uniform và 29,027 ms với Skewed. Speedup của Skewed cao hơn vì median Serial tương ứng lớn hơn, 136,126 ms so với 39,243 ms của Uniform. Atomic chậm hơn Serial ở cả 18 cấu hình đã đo. Chiều hướng quan sát được phù hợp với việc Atomic cập nhật bộ đếm chung còn Local đếm riêng rồi gộp. Dữ liệu hiện có chưa định lượng ảnh hưởng riêng của cache, xung nhịp hoặc băng thông.

Có 8/42 cấu hình với IQR lớn hơn 15% median. Ví dụ Local ở N = 10⁶, Skewed và hai luồng đạt efficiency 128,05%, trong khi IQR của baseline Serial bằng 23,26% median. Toàn bộ lượt đo được giữ trong CSV.

## Tái lập trên Windows

Dùng PowerShell ở thư mục gốc repo có bộ kết quả A. Đặt thư mục `bin` của MinGW-w64 lên đầu PATH theo [hướng dẫn chuẩn bị môi trường](../../README.md#chuẩn-bị-môi-trường) và giữ nguyên phiên PowerShell khi chạy. Cần GCC hỗ trợ OpenMP, CMake, Ninja và Python 3.10 trở lên. Kết quả tái lập phụ thuộc vào máy, compiler và tải nền.

Các lệnh dưới đây dùng mã hiện tại. Để kiểm tra số liệu đã lưu từ `6878636` mà không đo lại, chạy `python -X utf8 scripts/check_results.py results/exp_a`. Khi đo mới, dùng Python không bật `-O` để các phép kiểm tra luôn hoạt động.

```powershell
$work = "build-exp-a-$(Get-Date -Format yyyyMMdd_HHmmss_fff)"
$build = "$work/release"
$out = "$work/results"
$env:OMP_DYNAMIC = 'FALSE'

python -m venv "$work/venv"
if ($LASTEXITCODE) { throw 'Tạo môi trường Python thất bại.' }
$py = "$work/venv/Scripts/python.exe"
& $py -m pip install matplotlib
if ($LASTEXITCODE) { throw 'Cài Matplotlib thất bại.' }

cmake -S . -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
if ($LASTEXITCODE) { throw 'Cấu hình CMake thất bại.' }
cmake --build $build
if ($LASTEXITCODE) { throw 'Build thất bại' }

$exe = "$build/histogram_bench.exe"
$sizes = '1000000,10000000,100000000'
$threads = '1,2,6'
& $py -X utf8 results/exp_a/capture.py scripts/run_bench.py --group A --sizes $sizes --threads-list $threads --dists 'uniform,skewed' --seed 42 --warmup 1 --reps 5 --hist-bin $exe --output-dir $out --if-exists error
if ($LASTEXITCODE) { throw 'Runner A thất bại.' }
& $py -X utf8 results/exp_a/verify.py $out $exe scripts/plot_results.py $sizes $threads
if ($LASTEXITCODE) { throw 'Kiểm định A thất bại.' }

& $exe --info | Set-Content "$out/build-info.txt" -Encoding utf8
if (Test-Path .git) {
    git rev-parse HEAD | Add-Content "$out/build-info.txt" -Encoding utf8
    git status --porcelain -- include src scripts/run_bench.py CMakeLists.txt | Add-Content "$out/build-info.txt" -Encoding utf8
}
Get-FileHash -Path src/*.cpp,include/*.hpp,scripts/run_bench.py,CMakeLists.txt | Export-Csv "$out/source-hashes.csv" -NoTypeInformation
(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash | Add-Content "$out/build-info.txt" -Encoding utf8
Copy-Item -LiteralPath "$build/compile_commands.json" -Destination $out
```

Để chạy thử nhanh, đặt `$sizes = '100000'` và `$threads = '1,2'` ở trên, dự kiến có 10 cấu hình và 50 lượt đo. Lượt đầy đủ có 42 cấu hình, 210 lượt và cần máy cấp đủ 6 luồng. Hai script ghi dữ liệu và log vào thư mục đợt chạy mới bên dưới `$work`. `verify.py` tính lại thống kê, chạy các lệnh đối chiếu từng bin rồi vẽ và kiểm các điểm trên hình.

### Chỉ tạo lại biểu đồ từ số liệu đã lưu

Với Python đã cài Matplotlib, chạy từ thư mục gốc repo. Hình mới được lưu trong thư mục build riêng.

```powershell
$figures = "build-exp-a-figures-$(Get-Date -Format yyyyMMdd_HHmmss_fff)"
python -X utf8 scripts/plot_results.py --group A --summary results/exp_a/summary.csv --out-dir $figures
```
