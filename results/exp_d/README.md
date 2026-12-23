# D · Histogram với tám mức luồng

[Phân tích D/E](../THREAD_SCALING.md) · [Phương pháp và lệnh kiểm tra](../THREAD_SCALING_METHOD.md) · [Hồ sơ kiểm chứng](../verification_de/)

Đo trên i5-14400F với 256 bin, ba kích thước và hai phân phối. Mỗi đầu vào có Serial, Atomic và Local, gồm 17 cấu hình qua 17 vòng. Tổng cộng 1.734 tiến trình chính và 8.670 lượt đo thuật toán.

- [Thời gian, mức tăng tốc và hiệu suất](summary.csv) · [Lựa chọn số luồng](recommendations.csv) · [So với A](comparison.csv)
- [Dữ liệu thô](raw.csv) · [Theo tiến trình](blocks.csv) · [Lịch chạy](schedule.csv) · [Kiểm tra từng bin](bin-checks.log)
- [Chín vòng xác nhận riêng cho Local và Serial](confirmation/recommendations.csv) dùng 486 tiến trình, thêm 2.430 lượt thuật toán. Đợt này không chạy Atomic.
- [Hình từ bộ chính](figures/) gồm cả hai bản đồ nhiệt D/E. Các cột p_fast và p_rec luôn xét từng thuật toán song song riêng. Với Atomic, một luồng là mức nhanh nhất trong chính phiên bản này nhưng vẫn chậm hơn Serial trên toàn bộ sáu đầu vào.
