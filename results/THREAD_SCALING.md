# MI4364 · Đánh giá số luồng cho Histogram và tích vô hướng

**Kết quả thực nghiệm bổ sung D và E trên Intel Core i5-14400F, ngày 23/12/2026 theo đồng hồ máy đo.** Các đợt A, B, C và C lặp có dữ liệu riêng. Mọi so sánh với 6 luồng dưới đây đều dùng cùng đợt, trừ mục đối chiếu lịch sử.

**Với 10⁸ byte Histogram, nên thử Local 16 luồng trước nếu mục tiêu là rút ngắn thời gian thuật toán.** So với Local 6, trung vị thời gian giảm 42,56% trên dữ liệu đều và 49,33% trên dữ liệu lệch. Với tích vô hướng 10⁸ cặp, 16 luồng giảm 13,15% so với 6. Ở cả ba đầu vào lớn này, 16 luồng vẫn dẫn đầu khi đo lại. Ở kích thước 10⁷, cả ba thứ hạng đầu đều thay đổi giữa hai đợt.

**Sáu luồng là mốc so sánh của A/C.** Trong D/E, không có trường hợp nào trong chín tổ hợp đầu vào của Local và tích vô hướng có trung vị thời gian thuật toán thấp nhất ở 6 luồng. Khi tính toàn tiến trình, Local 6 lại đứng đầu trên dữ liệu đều 10⁷ byte trong D chính. Do đó, cần nêu rõ đang tối ưu phần công việc nào.

[Thiết kế, định nghĩa chỉ số và lệnh kiểm tra](THREAD_SCALING_METHOD.md) · [Kết quả D](exp_d/) · [Kết quả E](exp_e/) · [Nhật ký kiểm chứng](verification_de/)

## 1. Đọc các khuyến nghị

Đợt chính có 17 vòng cho Histogram và 9 vòng cho tích vô hướng. Mỗi cấu hình chạy trong một tiến trình mới với một lượt làm nóng và năm lượt đo. Đối với thuật toán, lấy trung vị năm lượt trong mỗi tiến trình rồi lấy trung vị qua các vòng. Ký hiệu **M** dưới đây chỉ phạm vi đo đó. Ký hiệu **W** chỉ thời gian toàn tiến trình, kể cả sinh dữ liệu, làm nóng, đo năm lượt, kiểm tra và thu đầu ra.

Mỗi hàng so tám mức **1, 2, 4, 6, 8, 10, 12, 16** trong cùng một phiên bản song song. Bản tuần tự Serial có cột riêng. **Nhanh nhất** là mức có trung vị thấp nhất. **Gợi ý 5%** là mức ít luồng nhất chậm hơn mức nhanh nhất tối đa 5% về trung vị và đạt điều kiện này trong ít nhất 2/3 số vòng ghép cặp. Đây là quy tắc đánh đổi tài nguyên với thời gian. Nó không đo độ tin cậy thống kê. Khi hai đợt không cùng thứ hạng, các mức dẫn đầu là ứng viên để thử lại trên đầu vào thực tế.

| Đầu vào | Serial (ms) | 6 luồng (ms) | Nhanh nhất (luồng) | M nhanh nhất (ms) | Giảm so với 6 | Gợi ý 5% | Nhanh nhất khi đo lại (luồng) |
|---|---:|---:|---:|---:|---:|---:|---:|
| D1 · Local đều 10⁶ | 0,4137 | 0,4073 | 8 | 0,2673 | 34,37% | 8 | 8 |
| D2 · Local đều 10⁷ | 4,1483 | 1,6710 | 12 | 1,3312 | 20,34% | 12 | 16 |
| D3 · Local đều 10⁸ | 38,9910 | 16,7036 | 16 | 9,5950 | 42,56% | 16 | 16 |
| D4 · Local lệch 10⁶ | 1,5608 | 1,1741 | 16 | 0,4093 | 65,14% | 16 | 16 |
| D5 · Local lệch 10⁷ | 14,6243 | 2,8611 | 16 | 2,1841 | 23,66% | 16 | 10 |
| D6 · Local lệch 10⁸ | 147,0246 | 28,2632 | 16 | 14,3220 | 49,33% | 16 | 16 |
| E1 · Tích vô hướng 10⁶ | 0,1512 | 0,1471 | 4 | 0,1163 | 20,94% | 2 | 4 |
| E2 · Tích vô hướng 10⁷ | 1,6233 | 0,6244 | 12 | 0,4700 | 24,73% | 12 | 4 |
| E3 · Tích vô hướng 10⁸ | 16,4109 | 5,9673 | 16 | 5,1827 | 13,15% | 16 | 16 |

N tính bằng byte với Histogram và cặp phần tử với tích vô hướng. Cột giảm so với 6 so sánh hai trung vị của cùng đợt chính. Đợt xác nhận đo lại toàn bộ tám mức và Serial trong chín vòng, không chạy xen Atomic. Kết quả xác nhận được lưu riêng và không cộng vào các trung vị chính.

![Thời gian tương đối trong từng thuật toán](exp_d/figures/de_heatmap.png)

## 2. Độ ổn định quan trọng như thế nào?

Hai cách đánh giá có thể dẫn đến nhận xét khác nhau. Trung vị thấp nhất trả lời câu hỏi về thời gian điển hình của từng cấu hình. Số vòng thắng cho biết cấu hình đó có thường vượt các đối thủ khi so theo từng vòng hay không.

| Nhóm | p nhanh | Vòng đầu nhóm | Vòng thắng 6 | p thứ hai | Mức thứ hai chậm hơn | p đo lại | M đo lại (ms) | Vòng đầu nhóm khi đo lại |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| D1 | 8 | 4/17 | 11/17 | 12 | 0,94% | 8 | 0,2605 | 4/9 |
| D2 | 12 | 5/17 | 10/17 | 8 | 14,56% | 16 | 1,4098 | 5/9 |
| D3 | 16 | 14/17 | 16/17 | 12 | 25,40% | 16 | 10,3498 | 5/9 |
| D4 | 16 | 4/17 | 12/17 | 8 | 7,74% | 16 | 0,3828 | 2/9 |
| D5 | 16 | 8/17 | 13/17 | 10 | 5,65% | 10 | 2,0893 | 3/9 |
| D6 | 16 | 12/17 | 17/17 | 12 | 14,45% | 16 | 15,0270 | 7/9 |
| E1 | 4 | 3/9 | 7/9 | 2 | 3,44% | 4 | 0,0959 | 7/9 |
| E2 | 12 | 4/9 | 6/9 | 10 | 6,04% | 4 | 0,5152 | 1/9 |
| E3 | 16 | 5/9 | 8/9 | 12 | 5,35% | 16 | 5,1809 | 5/9 |

**Sáu trong chín** trường hợp Local và tích vô hướng giữ cùng mức nhanh nhất ở hai đợt. Cả ba trường hợp đổi mức đều có N = 10⁷. Kết quả này mô tả hai đợt trên máy đo. Chưa có căn cứ để xem 10⁷ là ngưỡng chuyển tiếp chung.

- **D1, dữ liệu đều 10⁶ byte.** 8 luồng có trung vị thấp nhất ở cả hai đợt. Ở đợt chính, 12 luồng chỉ chậm hơn 0,0025 ms, cả hai đều dẫn đầu 4/17 vòng. Nên thử 8 trước. Mức chênh này chưa chứng tỏ 8 luôn nhanh hơn 12.
- **D2, dữ liệu đều 10⁷ byte.** 12 luồng đứng đầu theo trung vị ở D chính, nhưng chỉ thắng 6 luồng trong 10/17 vòng. 16 luồng có trung vị 2,5712 ms ở đợt chính rồi giảm còn 1,4098 ms khi đo lại. Tỷ lệ IQR/trung vị của 16 luồng lần lượt là 66,82% và 80,90%. Nên đối chiếu 6, 8, 12 và 16 trên tải thực tế trước khi cố định cấu hình.
- **D4, dữ liệu lệch 10⁶ byte.** 16 luồng có trung vị thấp nhất trong cả hai đợt, nhưng ở D chính, 8 luồng nhanh hơn 16 trong 12/17 vòng. Khi đo lại, mức giảm của 16 so với 6 chỉ còn 3,53% thay vì 65,14%. Đây là trường hợp không nên dùng riêng tỷ lệ giảm trong đợt chính để dự báo lợi ích.
- **D5, dữ liệu lệch 10⁷ byte.** 16 và 10 luồng lần lượt đứng đầu 8 và 7 vòng trong D chính. Khi đo lại, 10 luồng có trung vị thấp hơn 16. Nên ưu tiên thử cả 10 và 16.

### Ba trường hợp lớn nhất

Với 10⁸ byte dữ liệu đều, Local 16 thắng Local 6 trong 16/17 vòng chính và 9/9 vòng xác nhận. Với dữ liệu lệch, các tỷ lệ là 17/17 và 9/9. Ở cả hai phân phối, thời gian Local giảm qua từng mức từ 1 đến 16 luồng trong đợt chính. Vì 16 là biên trên của tập khảo sát, chỉ có thể gọi đây là mức nhanh nhất **trong tám mức đã thử**.

Với 10⁸ cặp tích vô hướng, OpenMP 16 thắng OpenMP 6 trong 8/9 vòng chính và 7/9 vòng xác nhận. 12 luồng là đối thủ gần nhất. Trung vị của 12 chậm hơn 16 khoảng 5,35% ở đợt chính và 1,18% ở đợt xác nhận. Nếu ưu tiên thời gian thuật toán, thử 16 trước. Nếu cần dành luồng cho việc khác, 12 là ứng viên hợp lý để kiểm tra trên ứng dụng.

## 3. Histogram và cách tổ chức bộ đếm

### Atomic

| Nhóm | Serial (ms) | Atomic 1 | Atomic 2 | Atomic 6 | Atomic 16 |
|---|---:|---:|---:|---:|---:|
| D1 | 0,4137 | 4,4427 | 8,4096 | 7,1382 | 5,8591 |
| D2 | 4,1483 | 40,6264 | 81,9652 | 69,3504 | 52,9042 |
| D3 | 38,9910 | 416,7227 | 853,7554 | 698,4587 | 515,4094 |
| D4 | 1,5608 | 4,4281 | 9,1787 | 10,0387 | 12,6908 |
| D5 | 14,6243 | 43,7485 | 86,8209 | 103,5170 | 125,6546 |
| D6 | 147,0246 | 425,1115 | 1101,9137 | 1222,1483 | 1211,8140 |

Atomic 1 nhanh nhất trong nhóm Atomic ở cả 102 tổ hợp đầu vào và vòng đo. Trong 816 phép so sánh theo vòng giữa một mức Atomic và Serial cùng đầu vào, **Atomic không thắng lần nào**. Với mục tiêu giảm thời gian đếm, ưu tiên Local. Nếu chỉ được chọn giữa Atomic và Serial, dùng Serial cho những đầu vào đã khảo sát.

Trên 10⁸ byte dữ liệu đều, chuyển từ 2 lên 16 luồng giúp Atomic giảm từ 853,7554 xuống 515,4094 ms. Tuy nhiên giá trị đó vẫn cao hơn 416,7227 ms của Atomic 1. Trên dữ liệu lệch cùng kích thước, các mức từ 4 đến 16 luồng đều mất hơn 1.200 ms. Nhiều lần cập nhật cùng một bộ đếm là một cơ chế có thể giải thích hiện tượng này. Phép đo toàn hàm chưa tách riêng thời gian chờ và chi phí của lệnh nguyên tử.

[Thời gian Atomic](exp_d/figures/atomic_time.png) · [Mức tăng tốc và hiệu suất Atomic](exp_d/figures/atomic_scaling.png)

### Local

![Thời gian Local theo số luồng, kèm khoảng tứ phân vị](exp_d/figures/local_time.png)

Với Local 16 ở 10⁸ byte, dữ liệu lệch cần 14,3220 ms, lâu hơn 9,5950 ms của dữ liệu đều. Tuy vậy, mức tăng tốc so với Serial của chính phân phối đó đạt 10,36 lần trên dữ liệu lệch và 4,05 lần trên dữ liệu đều. Mốc Serial của phân phối lệch cao hơn nhiều. Các hệ số này là trung vị của tỷ số theo vòng nên có thể khác phép chia trực tiếp hai số trong bảng.

Thêm luồng có thể giảm thời gian mà vẫn làm giảm hiệu suất trên mỗi luồng. Ở D6, khi tăng từ 6 lên 16 luồng, hiệu suất song song giảm từ 86,75% còn 64,75% trong khi thời gian giảm 49,33%. Ở cùng đầu vào, 12 luồng có IQR/trung vị 2,35%, còn 16 luồng có 26,34%. Nếu ưu tiên ít dao động, cần xem cả hai mức. Chỉ số hiệu suất trên không biểu thị phần trăm CPU bận.

Với 256 bin, bảng cục bộ tăng từ 12.288 byte ở 6 luồng lên 32.768 byte ở 16 luồng. Số phép cộng khi gộp tăng từ 1.536 lên 4.096. Ở hai đầu vào 10⁸ byte, lợi ích quan sát được khi tăng số luồng vẫn đủ lớn để giảm thời gian toàn hàm. Chưa thể định lượng riêng chi phí từng pha.

[Biểu đồ mức tăng tốc và hiệu suất Local](exp_d/figures/local_scaling.png)

## 4. Tích vô hướng

![Thời gian thuật toán và toàn tiến trình trên ba kích thước](exp_e/figures/omp_time.png)

**E1, 10⁶ cặp.** Ở đợt chính, 4 luồng đạt 0,1163 ms, nhanh hơn trung vị của 2 luồng đúng 0,0040 ms. Tuy nhiên, 4 luồng chỉ thắng 2 luồng ở 4/9 vòng. Q1 và Q3 của 4 luồng lần lượt là 0,1141 và 0,4730 ms, tương ứng IQR/trung vị 308,60%. Theo quy tắc 5%, 2 luồng đạt điều kiện ở 6/9 vòng và được đề xuất để tiết kiệm luồng. Đợt xác nhận cho 4 luồng đứng đầu 7/9 vòng, với trung vị 0,0959 ms. Hai mức nên thử là 2 và 4.

**E2, 10⁷ cặp.** 12 luồng nhanh nhất theo trung vị ở E chính (0,4700 ms), còn 4 luồng nhanh nhất khi đo lại (0,5152 ms). Ở đợt xác nhận, 4 luồng chỉ đứng đầu 1/9 vòng. Mức 12 luồng có IQR/trung vị tăng từ 16,85% lên 115,07%. Kết quả đủ để xác nhận các mức 4, 6, 10 và 12 đều thắng Serial trong cả chín vòng của mỗi đợt. Chưa đủ để khuyến nghị một mức duy nhất.

**E3, 10⁸ cặp.** 16 luồng có thời gian 5,1827 ms ở E chính và 5,1809 ms khi đo lại. Mức tăng tốc theo vòng tương ứng khoảng 3,14 lần ở cả hai đợt. Khi chuyển từ 6 lên 16 luồng ở E chính, hiệu suất giảm từ 43,02% xuống 19,63%. Không có bộ đếm phần cứng để kết luận nguyên nhân là bão hòa băng thông.

[Biểu đồ mức tăng tốc và hiệu suất tích vô hướng](exp_e/figures/omp_scaling.png)

## 5. Nếu người dùng phải chờ cả chương trình

| Nhóm | p nhanh theo W | Gợi ý 5% | W nhanh (ms) | W Serial (ms) | Giảm so với 6 | p nhanh đo lại | Gợi ý đo lại |
|---|---:|---:|---:|---:|---:|---:|---:|
| D1 | 8 | 8 | 12,208 | 12,848 | 41,48% | 8 | 8 |
| D2 | 6 | 6 | 37,922 | 53,026 | 0,00% | 16 | 16 |
| D3 | 16 | 16 | 266,160 | 442,861 | 12,13% | 12 | 10 |
| D4 | 4 | 4 | 16,139 | 25,609 | 32,94% | 8 | 8 |
| D5 | 10 | 10 | 57,355 | 131,134 | 6,52% | 16 | 10 |
| D6 | 16 | 10 | 937,268 | 1685,934 | 5,71% | 12 | 12 |
| E1 | 2 | 2 | 12,162 | 15,445 | 14,10% | 2 | 2 |
| E2 | 4 | 2 | 44,682 | 49,586 | 2,44% | 4 | 4 |
| E3 | 12 | 12 | 333,514 | 417,181 | 7,55% | 8 | 6 |

Khi tính toàn tiến trình, chỉ D1, E1 và E2 giữ nguyên mức dẫn đầu theo trung vị W. Trên E3, mức nhanh nhất chuyển từ 12 sang 8 luồng khi đo lại. Ở E chính, trung vị W của 16 luồng là 342,0480 ms, còn 12 luồng mất 333,5141 ms. Để tính mức tăng tốc của 16 luồng, ta chia thời gian Serial cho thời gian OpenMP 16 trong từng vòng rồi lấy trung vị của chín tỷ số. Kết quả là 1,19 lần theo W và 3,14 lần theo M.

Trên D6, Local 16 giảm 49,33% thời gian thuật toán so với Local 6, còn thời gian toàn tiến trình giảm 5,71%. Theo quy tắc 5% cho W, D chính gợi ý 10 luồng và đợt xác nhận gợi ý 12. Với E1, dù trung vị W của 2 luồng thấp nhất, phương án này chỉ nhanh hơn Serial ở 4/9 vòng chính. Phần thời gian ngoài thuật toán gồm nhiều công việc mà các tệp đo chưa tách riêng.

[Bản đồ nhiệt theo W](exp_d/figures/de_wall_heatmap.png)

## 6. Đối chiếu với A, C và C lặp

- **Histogram.** Nếu giới hạn D vào đúng các phương án của A, Local 6 dẫn đầu 5/6 đầu vào theo trung vị. Ngoại lệ D4 có Local 2 ở 0,9438 ms, thấp hơn Local 6 ở 1,1741 ms. A từng ghi 0,4824 ms cho Local 6 trên cùng loại đầu vào. Với 10⁸ byte, Local 6 chuyển từ 14,0410 sang 16,7036 ms trên dữ liệu đều và từ 29,0267 sang 28,2632 ms trên dữ liệu lệch. So sánh 16 với 6 phải dùng cùng đợt D.
- **Tích vô hướng.** Khi chỉ giữ Serial và các mức 1, 2, 6, E cho thứ tự dẫn đầu theo kích thước là 2, 6, 6. Với 10⁷ cặp, trung vị 6 luồng là 1,8815 ms ở C gốc, 0,5971 ms khi lấy trung vị qua tám vòng C lặp và 0,6244 ms ở E chính. E tiếp tục ghi nhận mức 6 thắng Serial trên đầu vào này. Khi mở rộng phạm vi, 12 luồng có trung vị thấp hơn trong E chính.
- **Độ nhạy.** Đổi ngưỡng từ 5% xuống 2% khiến gợi ý M của E1 đổi từ 2 thành 4. Nếu tăng ngưỡng lên 10%, D4 đổi từ 16 sang 8 và E3 từ 16 sang 12. Các mức nhanh nhất theo trung vị giữ nguyên vì chúng không phụ thuộc ngưỡng.

[A so với D](exp_d/comparison.csv) · [C gốc và C lặp so với E](exp_e/comparison.csv)

## 7. Phạm vi kiểm chứng

| Tập số đo | Cấu hình | Vòng | Tiến trình | Lượt đo thuật toán |
|---|---:|---:|---:|---:|
| D chính | 102 | 17 | 1.734 | 8.670 |
| E chính | 27 | 9 | 243 | 1.215 |
| D xác nhận, Serial và Local | 54 | 9 | 486 | 2.430 |
| E xác nhận | 27 | 9 | 243 | 1.215 |

Đợt chính có 9.885 lượt đo, đợt xác nhận thêm 3.645 lượt. Đã đối chiếu lịch, mã thoát, tham số, kết quả, số luồng thực tế và thời gian theo đầu ra CLI. Số luồng thực tế khớp số luồng yêu cầu ở mọi tiến trình trong cả hai đợt. Không loại bỏ lượt đo chậm. Các lượt làm nóng, chạy nhanh trên dữ liệu nhỏ, vòng thử đủ kích thước và kiểm thử giá trị được tách khỏi thống kê.

Cả 96 phép đối chiếu từng bin và 24 phép so sánh tổng với Serial ở các lần kiểm riêng đều đạt. Với lượt đo Histogram, CLI ghi bin 0 và tổng số đếm, kiểm tra tính nhất quán giữa các lượt cùng tiến trình. Bằng chứng khớp từng bin với Serial thuộc các lần chạy kiểm riêng. CTest đạt 8/8 mục, trong đó có 9 ca Python. Công cụ kiểm tra tính lại các bảng từ đầu ra gốc, đối chiếu 42 cấu hình A và 24 dòng C/C lặp.

Lần khởi động đợt xác nhận đầu tiên dừng ở bước kiểm định dạng giá trị tham chiếu trong script Python, trước khi ghi bản ghi đo xác nhận đầu tiên. Sau khi sửa bộ đọc, toàn bộ đợt xác nhận được chạy từ đầu. Hai đợt chính đã hoàn tất từ trước và được giữ nguyên.

Bản build D/E dùng mã tại `ebed8145ed790d19d04d43d7bd2dd81aa05b28a1` trên nhánh cục bộ `review/core-i5` và các script đo mới. 13 tệp thuộc mã thuật toán, giao diện, kiểm thử và CMake cùng bảy CSV A/C dùng để so sánh có mã Git blob khớp với [main tại 74e73c1](https://github.com/PKT-zZ/parallel_computing-histogram/tree/74e73c11538406a631730f32210f94211da692df). Các mốc này không xác định commit nộp. Đợt A/C cũ có hồ sơ phiên bản riêng tại [hướng dẫn kết quả gốc](README.md).

Máy i5-14400F có 10 lõi vật lý, 16 luồng logic và 31,76 GiB RAM. Dùng Windows 11 Pro 10.0.26200, GCC 16.2.0, C++17, Release với -O3 và OpenMP. Không ghim luồng. Trường mã băm DLL tự dò trong hồ sơ để trống. [Một mẫu tiến trình D](verification_de/runtime_sample_D.json) ghi nhận libgomp-1.dll và các thư viện liên quan. Mẫu này chỉ chứng minh thư viện đã nạp trong đúng tiến trình được quan sát.

Kết quả có giới hạn ở một máy, một seed, 256 bin và tập tám mức đã chọn. Chưa có bằng chứng cho các mức xen giữa, máy Ryzen, Padded hay số bin khác. Các kết luận về thứ hạng không trực tiếp chứng minh nguyên nhân phần cứng.
