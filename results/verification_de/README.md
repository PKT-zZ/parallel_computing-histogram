# Kiểm chứng thực nghiệm D và E

- [Hướng dẫn kiểm tra D/E và hai đợt xác nhận](../THREAD_SCALING_METHOD.md) cung cấp lệnh đối chiếu lệnh chạy, đầu ra, thời gian, thống kê và thứ hạng.
- [Đầu ra lần kiểm tra trên máy đo](final_check.log) ghi kết quả đối chiếu SHA-256 với bản build gốc và kiểm tra dữ liệu D/E. Đây là log văn bản, không có dấu thời gian hoặc chữ ký độc lập. Hồ sơ provenance được rút gọn đường dẫn sau lần kiểm tra này.
- [Kết quả CTest](ctest.log) gồm tám mục. Mục Python chạy chín ca. [Thông tin máy](../exp_d/environment.json) được ghi trước khi chạy và cũng có trong hồ sơ môi trường của E.
- Xem `runs.jsonl` trong từng thư mục đo để tra từng tiến trình chính và xác nhận.
- [So sánh mã Git](source_match.json) ghi Git blob của 13 tệp dùng khi xây dựng và kiểm thử, cùng bảy CSV A/C. [Mẫu DLL](runtime_sample_D.json) chỉ áp dụng cho một tiến trình D.

## Bản lưu trên Git

Đường dẫn máy đo đã được rút gọn trong lệnh, nhật ký và bản sao lệnh biên dịch. Bảng sau ghi SHA-256 của `provenance.json` trước và sau bước này. Mã băm của chương trình, mã nguồn, script đo và tệp `compile_commands.json` gốc vẫn được giữ nguyên. Các kiểm tra byte của bản build gốc cần đúng tệp trên máy đo, kể cả kiểu xuống dòng. Để kiểm tra bản tải từ GitHub, dùng [hai lệnh không kèm --build](../THREAD_SCALING_METHOD.md).

| Đợt | Hồ sơ gốc | Hồ sơ đã rút gọn |
|---|---|---|
| D | `6944a380e182019a8ee6b3f5f132b378ecd32ac4ccddb57f5d2881bfeb4a8fa8` | `2b9f12229018b9f043453c5ff206d4d3a88a367a4a7e080ae895e3b090f20106` |
| E | `d0731cd10be2ceeec58cd6bc73ed12557d0820a7cd1c0e74f961b14f790c7648` | `37de2b80bfdbe1d7a92731e2861056c78902352934d0fdae2338e4d19bcf922d` |
