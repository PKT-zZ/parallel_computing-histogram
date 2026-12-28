# Ghi nhận sử dụng AI

## Phạm vi sử dụng

Trong quá trình làm bài tập lớn MI4364, Nguyễn Khánh Toàn sử dụng Codex và ChatGPT của OpenAI để hỗ trợ tìm hiểu kiến thức, xây dựng và rà soát một số phần mã, kiểm thử, xử lý số liệu và chuẩn bị tài liệu. Nội dung dưới đây ghi nhận phần sử dụng AI của Toàn.

## Cách sử dụng trong dự án

Cung cấp cho AI yêu cầu của bài toán, cấu trúc dự án và các ràng buộc kỹ thuật, sau đó yêu cầu giải thích, đề xuất hoặc triển khai từng phần phù hợp với phạm vi công việc. Khi trao đổi, làm rõ đầu vào, đầu ra, cách chia việc, các trường hợp biên và cách kiểm tra kết quả. Đặt câu hỏi hoặc điều chỉnh yêu cầu khi nội dung trả về chưa phù hợp.

Một số nội dung trao đổi và kiểm tra tiêu biểu gồm:

- **Histogram.** Cách ánh xạ byte vào bin, kiểm tra tổng số phần tử và so sánh từng bin giữa các phương án Serial, Atomic và Local. Xem xét lại sự khác nhau giữa cập nhật chung bằng `atomic` và đếm cục bộ rồi gộp.
- **Tổ chức dự án.** Vai trò của mã C++, kiểm thử, CMake và các script Python. Đối chiếu cách triển khai với thiết kế PCAM và phạm vi công việc của các thành viên.
- **Kiểm thử và thực nghiệm.** Xem xét mã và kết quả kiểm thử với sự hỗ trợ của AI, cùng chạy build và kiểm thử, đối chiếu số luồng thực tế và kết quả giữa các phương án. Với benchmark, xem dữ liệu CSV, mốc Serial, median, speedup và biểu đồ để hiểu kết quả trước khi sử dụng. Codex cũng hỗ trợ lập kế hoạch, viết script, chạy và phân tích thực nghiệm bổ sung D/E.
- **Tài liệu và chuẩn bị trình bày.** AI hỗ trợ rà soát cách diễn đạt và giải thích kết quả. Đối chiếu nội dung với mã nguồn và dữ liệu thực nghiệm của dự án.

AI có thể tạo ra câu trả lời hoặc mã chưa phù hợp. Vì vậy xem xét kết quả, kiểm tra bằng chương trình và dữ liệu dự án, rồi quyết định nội dung được sử dụng.

---

## Nguyễn Bá Dũng (Thành viên 3)

### Phạm vi sử dụng

Trong quá trình làm bài tập lớn MI4364, Nguyễn Bá Dũng sử dụng trợ lý AI (Antigravity) để hỗ trợ tra cứu, rà soát kỹ thuật gồm phân tích bài toán tích vô hướng, xác định tiêu chí kiểm thử tính đúng/giới hạn luồng.

### Cách sử dụng trong dự án

Chủ yếu dùng AI để tra cứu vấn đề kỹ thuật, rà soát đoạn mã hoặc bản thảo và giải thích những điểm dễ nhầm lẫn. Khi trao đổi, đưa các ràng buộc cụ thể cần kiểm tra rồi tự xem xét lại đề xuất của AI trước khi giữ hay loại bỏ; không giao cho AI tự thiết kế thuật toán hay quyết định kết luận thực nghiệm.

Một số nội dung trao đổi và kiểm tra tiêu biểu gồm:

- **Tích vô hướng và thiết kế song song.** Tra cứu khác biệt về hành vi OpenMP (như `OMP_THREAD_LIMIT`, `omp_get_thread_limit()` và cờ biên dịch) giữa MSVC và GCC/MinGW để bảo đảm bản cài đặt chạy nhất quán trên nhiều môi trường; đối chiếu lại cách xử lý tràn số 32-bit, phần dư khi `N` không chia hết cho `p` và ghi nhận `actual_threads`.
- **Tổ chức và tích hợp công cụ.** Rà soát tính tương thích tham số dòng lệnh và định dạng đầu ra giữa `dot_product` với `histogram_bench` của nhóm; gợi ý cấu trúc để hoàn thiện phần tiện ích Python phụ trợ gồm `scripts/run_bench.py` (tổ chức ghi CSV, chống ghi đè, tổng hợp `median`/`IQR`/`speedup`/`efficiency`) và `scripts/plot_results.py` (định dạng biểu đồ PNG).
- **Kiểm thử và thực nghiệm.** Nhờ AI rà soát sót ca biên trong bộ kiểm thử (như `N = 0, 1`, `N` lẻ, trường hợp `actual_threads` thay đổi giữa các lượt đo và giới hạn luồng) và kiểm tra lại cách hiểu một số hiện tượng hiệu năng thực tế (băng thông bộ nhớ, tranh chấp bộ đếm ở `atomic`, chuỗi phụ thuộc đọc–ghi trên dữ liệu lệch).
