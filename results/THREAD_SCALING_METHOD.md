# MI4364 · Quy trình đo và kiểm tra D/E

D đo Histogram Atomic và Local ở 256 bin. E đo tích vô hướng bằng OpenMP reduction. Hai đợt dùng cùng tám mức 1, 2, 4, 6, 8, 10, 12, 16 luồng. Serial là một bản cài đặt riêng. OpenMP một luồng vẫn thực thi các chỉ thị OpenMP.

## Đọc bộ dữ liệu

Các đường dẫn cục bộ trong bản lưu trên Git được rút gọn thành `<BUILD>`, `<REPO>`, `<MINGW>`, `<VENV>` và `<TEMP>`. Các tham số, thời điểm, kết quả CLI và số đo được giữ nguyên. Trong từng thư mục `confirmation`, trường `source_provenance` trỏ tới SHA-256 của bản hồ sơ đã rút gọn. [Nhật ký kiểm chứng](verification_de/) ghi cả mã băm hồ sơ ban đầu.

- [Phân tích kết quả](THREAD_SCALING.md)
- [Thư mục D](exp_d/) và [thư mục E](exp_e/)
- [Mã đo](../scripts/run_thread_scaling.py), [phân tích](../scripts/analyze_thread_scaling.py), [kiểm tra độc lập](../scripts/check_thread_scaling.py), [xác nhận](../scripts/confirm_thread_scaling.py), [vẽ hình](../scripts/plot_thread_scaling.py)

| Tệp | Đơn vị của một dòng hoặc nội dung |
|---|---|
| `environment.json`, `provenance.json` | Máy, OpenMP, công cụ, Git, lệnh biên dịch, SHA-256 của mã nguồn, script đo và chương trình |
| `schedule.csv` | Một cấu hình tại một vị trí trong một vòng. Thứ tự dòng là thứ tự chạy. |
| `smoke.jsonl` | Kiểm tra nhanh với N = 50 021 cho tám mức luồng |
| `checks.jsonl`, `bin-checks.log` hoặc `result-checks.log` | Lệnh đối chiếu riêng trên đầu vào thật, không làm nóng, một lượt. Thông tin ở hai định dạng mô tả cùng các lần kiểm tra. |
| `pilot.jsonl` | Vòng chạy thử đủ kích thước. Tách khỏi dữ liệu phân tích. |
| `runs.jsonl` | Bằng chứng gốc của một tiến trình chính thức, có lệnh, thời điểm, đầu ra, mã thoát và thời gian bao ngoài |
| `raw.csv` | Một lượt gọi thuật toán được đo, thời gian ms |
| `wall.csv` | Một lần gọi chương trình từ tiến trình cha, thời gian ms |
| `blocks.csv` | Năm thời gian, trung vị M và thời gian toàn tiến trình W trong cùng một lần chạy |
| `summary.csv` | Một cấu hình tổng hợp qua các vòng |
| `recommendations.csv` | Một cặp đầu vào và thuật toán song song. Cần so với Serial trước khi quyết định dùng song song. |
| `comparison.csv` | Ghép 1, 2, 6 luồng và Serial với A hoặc C. Mỗi nguồn cũ tách riêng, số dương ở change_pct nghĩa là thời gian mới dài hơn. |
| `confirmation/` | Phép đo riêng để đánh giá mức thay đổi thứ hạng khi chạy lại. Sử dụng Serial và Local hoặc Serial và OpenMP reduction. |
| `figures/` | Hình từ dữ liệu chính. Hai bản đồ nhiệt D/E đặt ở exp_d. |

Cột `group` quy định đầu vào. D1, D2, D3 lần lượt có 10⁶, 10⁷, 10⁸ byte với phân phối đều. D4, D5, D6 dùng các kích thước đó với phân phối lệch. E1, E2, E3 lần lượt có 10⁶, 10⁷, 10⁸ cặp byte. `NA` chỉ đại lượng không áp dụng. `threads_req` là số luồng yêu cầu, `threads_actual` là số luồng được chương trình ghi nhận.

## Thiết kế và giới hạn

1. Giữ seed dữ liệu 42. Trong mỗi nhóm, xáo thứ tự ban đầu và lần lượt dùng đủ các độ dịch vòng, với thứ tự các độ dịch cũng được xáo trộn. Đổi thứ tự nhóm giữa các vòng. Seed lập lịch là 4365 cho D và 4364 cho E. Mỗi phương án xuất hiện đúng một lần ở mỗi vị trí trong nhóm. Việc này cân bằng vị trí, chưa cân bằng mọi cặp chạy liền kề. Mỗi thời điểm chỉ chạy một tiến trình đo của bộ thực nghiệm.
2. Với một cấu hình và một vòng, khởi động một tiến trình mới, sinh dữ liệu, làm nóng một lượt và đo năm lượt trên cùng đầu vào. M lấy từ trung vị năm trường `time_ms` mà CLI trả về. W đo bằng `perf_counter_ns` quanh `subprocess.run`, gồm chi phí khởi động, sinh dữ liệu, làm nóng, năm lượt, kiểm tra, thu đầu ra và kết thúc. W không bao gồm phân tích CSV trong Python và không đại diện thời gian người dùng gọi một phép tính đơn lẻ.
3. Tính trung vị, Q1, Q3 và IQR trên dãy M của các vòng. Với 17 vòng lấy giá trị thứ 5, 9, 13 trong dãy tăng dần. Với 9 vòng lấy giá trị thứ 3, 5, 7. Thực hiện riêng với dãy W. Đơn vị lấy mẫu là tiến trình. Năm lượt cùng tiến trình dùng chung dữ liệu. Các vòng cũng có thể chịu ảnh hưởng của trạng thái máy.
4. Từng vòng dùng Serial cùng đầu vào làm mốc. `speedup` là trung vị các tỷ số M_Serial/M_p theo vòng và `efficiency` là giá trị đó chia p, dưới dạng tỷ lệ. `wall_speedup` tính tương tự cho W. Không dùng tỷ số hai trung vị để thay cho trung vị của tỷ số. `gain_prev_pct` dùng hai trung vị thời gian của hai mức liền nhau trong danh sách. `gain_vs_6_pct` bằng 100 × (1 − T_nhanh/T_6). Giá trị dương biểu thị thời gian giảm.
5. Trong từng thuật toán song song, `p_fast` cho trung vị thời gian thấp nhất, nếu bằng nhau lấy mức ít luồng hơn. `p_rec` chọn mức ít luồng nhất có trung vị không vượt 1,05 lần trung vị nhanh nhất và có thời gian trong vòng không vượt 1,05 lần thời gian của chính p_fast ở ít nhất 12/17 hoặc 6/9 vòng. Đây là quy ước lựa chọn, không phải kiểm định ý nghĩa thống kê. Kiểm tra độ nhạy ở 2% và 10%. p_fast luôn thỏa điều kiện khi so với chính nó, nên không dùng `rec_near_rounds` để khẳng định một p_rec trùng p_fast có thứ hạng ổn định.
6. `mode_fastest_rounds` đếm số vòng dẫn đầu trong cùng phiên bản. `fastest_rounds` xét cả Serial và mọi phiên bản cùng đầu vào trong đợt đó. Đồng hạng được tính cho tất cả các mức cùng nhanh nhất. `vs_serial_wins`, `vs_6_wins` chỉ đếm khi nhanh hơn nghiêm ngặt. Đọc thêm `p_second`, `second_gap_pct` và `fast_vs_second_wins` để xét khả năng đảo hạng.
7. Tám mức khảo sát không bao phủ mọi số luồng. Không điều khiển từng lõi, không suy ra vị trí luồng hoặc nguyên nhân phần cứng từ thời gian. Tất cả số đo dựa trên một seed ở một môi trường. Mức nhanh nhất theo trung vị không nhất thiết đứng đầu nhiều vòng nhất.
8. Đợt xác nhận dùng lịch riêng với seed 14365 cho Local và 14364 cho tích vô hướng. Trong mỗi nhóm có một Serial và tám mức luồng, đo chín vòng. Vẫn lấy seed dữ liệu 42. Giữ nguyên các bảng chính, không gộp hai đợt. Khi kết quả đổi thứ hạng cần nêu cả hai. Với Histogram, thành phần các cấu hình chạy xen kẽ cũng thay đổi vì không chạy Atomic trong đợt xác nhận.

## Kiểm tra và tái lập

Từ thư mục gốc của dự án với Python 3.10 trở lên, hai lệnh sau kiểm tra dữ liệu có sẵn. Chúng không tạo lượt đo mới.

```powershell
python -B scripts/check_thread_scaling.py --root results --with-confirmation
python -B scripts/confirm_thread_scaling.py --root results
```

Lệnh đầu đọc lại đầu ra CLI để kiểm tra kết quả và thời gian, tính lại thứ hạng, số vòng dẫn đầu, khuyến nghị và đối chiếu với dữ liệu thô A/C. Thêm `--build <thư_mục_build_gốc>` khi còn đúng bản build để so sánh mã băm. Bản build lại có thể có mã băm khác. Script xác nhận đọc lại các tệp đo riêng và đối chiếu với các phép kiểm tra giá trị của D/E.

Để dựng lại bảng thống kê và hình trên **bản sao** của dữ liệu, chạy các lệnh dưới đây. Thư mục gốc của dữ liệu cần có exp_a và exp_c để ghép các cấu hình cũ. Chỉ bước vẽ hình cần thêm phông Arial hoặc DejaVu Sans và ba thư viện Python. Có thể cài các phiên bản đã dùng để kiểm tra hình bằng `python -m pip install reportlab==4.4.9 pypdfium2==5.13.0 Pillow==13.0.0` trong môi trường Python 3.12.

Kho lưu hình PNG để xem trực tiếp. Script vẽ tạo lại cả PNG và PDF.

```powershell
python -B scripts/analyze_thread_scaling.py --root results
python -B scripts/plot_thread_scaling.py --root results
```

### Tạo đợt đo mới trên Windows

Dùng thư mục hoàn toàn mới cho bản build và kết quả. Đặt đường dẫn đến GCC, Ninja và CMake trong PATH. Chạy từ gốc kho. Ví dụ dưới đây tạo thư mục riêng bên ngoài kho, ghi thông tin máy thật và sao chép A/C để đối chiếu. Nên kiểm tra tình trạng máy và tải nền trước khi đo. Không chạy đồng thời các lệnh benchmark khác.

```powershell
$work = Join-Path (Split-Path (Get-Location).Path -Parent) ("MI4364_repeat_" + (Get-Date -Format yyyyMMdd_HHmmss))
New-Item -ItemType Directory -Path "$work/results" | Out-Null
$cpu = Get-CimInstance Win32_Processor
$os = Get-CimInstance Win32_OperatingSystem
[pscustomobject]@{
    cpu=$cpu.Name
    cores=$cpu.NumberOfCores
    logical=$cpu.NumberOfLogicalProcessors
    ramGiB=[math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
    os=$os.Caption
    version=$os.Version
    date=(Get-Date -Format o)
} | ConvertTo-Json | Set-Content "$work/machine.json" -Encoding utf8
Copy-Item -LiteralPath results/exp_a,results/exp_c -Destination "$work/results" -Recurse
$env:OMP_DYNAMIC='FALSE'
cmake -S . -B "$work/build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
cmake --build "$work/build"
ctest --test-dir "$work/build" -V
python -B scripts/run_thread_scaling.py --dry-run
python -B -u scripts/run_thread_scaling.py --build "$work/build" --machine "$work/machine.json" --root "$work/results"
python -B scripts/analyze_thread_scaling.py --root "$work/results"
python -B scripts/check_thread_scaling.py --root "$work/results" --build "$work/build"
python -B -u scripts/confirm_thread_scaling.py --root "$work/results" --build "$work/build" --run
python -B scripts/confirm_thread_scaling.py --root "$work/results" --build "$work/build"
python -B scripts/check_thread_scaling.py --root "$work/results" --build "$work/build" --with-confirmation
python -B scripts/plot_thread_scaling.py --root "$work/results"
```

Kiểm tra mã thoát từng lệnh trước khi dùng kết quả tiếp theo. Khi tiếp tục một đợt bị gián đoạn, chỉ dùng `--resume` với cùng bản build, cùng tệp máy và môi trường. Nếu còn dòng JSON dang dở, lưu nguyên bản trước khi xử lý. Các phép đo cũ không được dùng làm mốc Serial cho một vòng mới.
