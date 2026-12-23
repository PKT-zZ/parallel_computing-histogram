# E · Tích vô hướng với tám mức luồng

[Phân tích D/E](../THREAD_SCALING.md) · [Phương pháp và lệnh kiểm tra](../THREAD_SCALING_METHOD.md) · [Hồ sơ kiểm chứng](../verification_de/)

Đo trên i5-14400F ở 10⁶, 10⁷ và 10⁸ cặp phần tử. Mỗi đầu vào có Serial và tám mức OpenMP qua chín vòng. Tổng cộng 243 tiến trình chính và 1.215 lượt đo thuật toán.

- [Thời gian, mức tăng tốc và hiệu suất](summary.csv) · [Lựa chọn số luồng](recommendations.csv) · [So với C và C lặp](comparison.csv)
- [Dữ liệu thô](raw.csv) · [Theo tiến trình](blocks.csv) · [Lịch chạy](schedule.csv) · [Kiểm tra tổng](result-checks.log)
- [Đợt xác nhận](confirmation/recommendations.csv) dùng lịch mới với cùng quy mô và seed dữ liệu. Hai đợt cùng dẫn đầu ở 4 luồng cho 10⁶ cặp và 16 luồng cho 10⁸ cặp theo trung vị thời gian thuật toán. Thứ hạng thay đổi ở 10⁷ cặp.
- [Hình từ bộ chính](figures/) · [Bản đồ nhiệt D/E](../exp_d/figures/de_heatmap.png)
