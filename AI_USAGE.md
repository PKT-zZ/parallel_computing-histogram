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
