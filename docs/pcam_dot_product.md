# Thiết kế PCAM cho tích vô hướng

## Bài toán

Cho hai vector `a` và `b` cùng độ dài `N`, mỗi phần tử là một số nguyên từ 0 đến 255. Hàm `generate_dot_vectors` dùng một bộ sinh `std::mt19937` khởi tạo từ seed để sinh cả hai vector. Tích vô hướng là tổng các tích theo cặp chỉ số.

$$S = \sum_{i=0}^{N-1} a[i] \cdot b[i]$$

Mỗi tích có giá trị tối đa `65.025` và được tính bằng `uint32_t`. Hai phiên bản cộng dồn bằng `uint64_t`. Chẳng hạn, với `N = 100.000` và mọi phần tử bằng `255`, kết quả `6.502.500.000` vượt giới hạn 32 bit nhưng vẫn nằm trong miền của `uint64_t`.

## Partitioning — Phân rã bài toán

Chia công việc theo chỉ số `i`. Mỗi lượt lặp đọc `a[i]`, `b[i]` và tính một tích. Các phép nhân độc lập với nhau, còn các tích được cộng lại để tạo kết quả cuối cùng.

## Communication — Giao tiếp và kết hợp

Trong vùng `parallel`, `reduction(+:sum)` cho mỗi luồng một biến tổng riêng khởi tạo bằng 0. Mỗi luồng chỉ đọc hai vector và cộng dồn các tích được giao vào biến của mình. Nhờ vậy, vòng lặp tránh việc các luồng cùng tranh cập nhật một biến tổng trong mỗi lượt.

OpenMP kết hợp các tổng cục bộ để tạo kết quả khi vùng song song kết thúc. Chi phí kết hợp phụ thuộc vào số luồng và cách thực hiện của OpenMP runtime. [OpenMP `reduction`](https://www.openmp.org/spec-html/5.1/openmpsu117.html)

## Agglomeration — Gom nhóm tác vụ

`omp for schedule(static)` chia các lượt lặp thành các đoạn liên tiếp có kích thước gần bằng nhau, tối đa một đoạn cho mỗi luồng. Công việc trên mỗi phần tử gần như nhau, nên cách chia này thường có chi phí điều phối thấp. Duyệt tuần tự trong từng đoạn thuận lợi cho truy cập bộ nhớ đệm và nạp trước dữ liệu. Trình biên dịch có thể vector hóa vòng lặp, tùy cấu hình tối ưu và mã máy sinh ra.

Khi `N` không chia hết cho số luồng, độ dài các đoạn do runtime quyết định. Khi `N` nhỏ hơn số luồng, một số luồng có thể không nhận lượt lặp và giữ tổng riêng bằng 0. [OpenMP `schedule(static)`](https://www.openmp.org/spec-html/5.1/openmpsu48.html)

## Mapping — Ánh xạ lên luồng

`num_threads(num_threads)` đặt số luồng yêu cầu. Vòng `omp for` phân việc cho đội luồng mà runtime thực sự cấp. Trong khối `single`, một luồng gọi `omp_get_num_threads()` để ghi kích thước đội. Hàm trả giá trị đó qua `actual_threads` sau khi vùng song song kết thúc.

Runtime có thể cấp ít luồng hơn yêu cầu, chẳng hạn khi đặt `OMP_THREAD_LIMIT`. Chương trình benchmark kiểm tra `actual_threads` nhất quán giữa các lượt đo và dùng số luồng thực tế để tính efficiency.

## Luồng thực thi

```text
Hai vector đã được sinh trước khi bắt đầu đo thời gian
  → vào vùng parallel với reduction(+:sum)
  → single ghi số luồng thực tế
  → omp for schedule(static) chia đoạn chỉ số cho đội luồng
  → mỗi luồng cộng dồn các tích vào biến tổng riêng
  → OpenMP kết hợp các tổng cục bộ khi kết thúc vùng parallel
  → trả kết quả uint64_t và số luồng thực tế
```

## Giả thuyết hiệu năng

Mỗi lượt lặp đọc hai byte và thực hiện một phép nhân, một phép cộng. Khi hai vector lớn vượt dung lượng bộ nhớ đệm, băng thông bộ nhớ có thể trở thành giới hạn. Mức tăng tốc và thời điểm bão hòa, nếu xuất hiện, cần xác định từ kết quả đo theo `N` và số luồng thực tế.

## Kiểm chứng

| Nội dung | Ca kiểm thử |
| --- | --- |
| Giá trị tích vô hướng | So sánh `dot_serial` và `dot_omp` với `std::inner_product` và các kết quả tính tay. Kiểm tra tổng `6.502.500.000` vượt ngưỡng 32 bit. |
| Chia việc và kết hợp | Kiểm tra vector rỗng, `N` nhỏ hơn số luồng yêu cầu, các kích thước lẻ và nhiều lượt cùng seed. |
| Số luồng thực tế | `dot_product_thread_limit_4` yêu cầu 8 luồng khi đặt `OMP_THREAD_LIMIT=4` và kiểm tra giới hạn của giá trị trả về. |

Mã triển khai và bộ kiểm thử nằm trong [`src/dot_product.cpp`](../src/dot_product.cpp) và [`tests/test_dot.cpp`](../tests/test_dot.cpp).
