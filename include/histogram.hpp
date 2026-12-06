#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

// ============================================================================
// Giao diện dùng chung của nhóm (namespace mi4364)
// Quy ước thống nhất cho cả 3 phiên bản (serial, atomic, local):
//   - Đầu vào : std::vector<std::uint8_t> (giá trị 0..255); rỗng hợp lệ (N = 0).
//   - Số bin B: 1..256; quy tắc ánh xạ bin = floor(x * B / 256).
//   - Đầu ra  : Counts gồm đúng B bộ đếm 64-bit, tổng các bin bằng N.
//   - Đa luồng: requested_threads >= 1; actual_threads ghi nhận kích thước đội
//               OpenMP thực tế bên trong vùng song song (kể cả khi N = 0).
// ============================================================================
namespace mi4364 {

using Counts = std::vector<std::uint64_t>;

enum class Distribution {
    Uniform,
    Skewed,
};

// Số bin hợp lệ từ 1 đến 256. Ánh xạ bằng floor(x * bins / 256).
// Đầu vào rỗng trả đúng bins bộ đếm 64 bit bằng 0.
Counts histogram_serial(const std::vector<std::uint8_t>& data,
                        std::size_t bins);

// Dùng cùng quy tắc bin với bản tuần tự. requested_threads phải dương.
Counts histogram_atomic(const std::vector<std::uint8_t>& data,
                        std::size_t bins,
                        int requested_threads);

// Khi thành công, ghi kích thước đội OpenMP thực sự xử lý vòng đếm vào
// actual_threads, kể cả khi đầu vào rỗng. Runtime có thể cấp ít luồng hơn yêu cầu.
Counts histogram_atomic(const std::vector<std::uint8_t>& data,
                        std::size_t bins,
                        int requested_threads,
                        int& actual_threads);

// Phiên bản histogram cục bộ theo từng luồng rồi gộp tuần tự theo bin.
// Dùng cùng miền bins (1..256) và quy tắc ánh xạ với bản tuần tự/atomic.
Counts histogram_local(const std::vector<std::uint8_t>& data,
                       std::size_t bins,
                       int requested_threads);

// Khi thành công, ghi kích thước đội OpenMP thực sự xử lý vòng đếm vào
// actual_threads, kể cả khi đầu vào rỗng. Runtime có thể cấp ít luồng hơn yêu cầu.
Counts histogram_local(const std::vector<std::uint8_t>& data,
                       std::size_t bins,
                       int requested_threads,
                       int& actual_threads);

// Skewed: ít nhất floor(0,9*n) số 0; phần còn lại sinh đều, sau đó xáo trộn.
std::vector<std::uint8_t> generate_data(std::size_t n,
                                       Distribution distribution,
                                       std::uint64_t seed);

}  // namespace mi4364

// ============================================================================
// Giao diện chi tiết cho Histogram Cục bộ & Gộp (namespace hist — Thành viên 2)
// Phục vụ kiểm thử chuyên sâu (thời gian nội bộ, bộ nhớ O(p*B) và bản mở rộng
// căn chỉnh cache line 64-byte chống false sharing theo Mục 7 kế hoạch).
// ============================================================================
namespace hist {

inline constexpr std::size_t CACHE_LINE_BYTES = 64;
inline constexpr std::size_t U64_PER_CACHE_LINE = CACHE_LINE_BYTES / sizeof(std::uint64_t);

struct HistogramResult {
    std::vector<std::uint64_t> bins;
    int actual_threads = 1;
    // Thời gian thực thi nội bộ (giây): bắt đầu ngay trước khởi tạo bộ đếm/mảng
    // cục bộ và kết thúc sau khi hoàn tất gộp về mảng kết quả cuối cùng.
    double elapsed_seconds = 0.0;
};

// Công thức ánh xạ chuẩn: bin = floor(x * B / 256) với x thuộc [0, 255], B thuộc [1, 256].
inline std::size_t map_value_to_bin(std::uint8_t x, std::size_t num_bins) noexcept {
    return (static_cast<std::size_t>(x) * num_bins) >> 8;
}

// Phiên bản Histogram Cục bộ tiêu chuẩn: bộ nhớ phụ trợ phẳng O(p * B),
// đồng bộ đầy đủ trước khi gộp tuần tự theo bin; num_bins thuộc 1..256.
HistogramResult compute_histogram_local(
    const std::vector<std::uint8_t>& data,
    std::size_t num_bins,
    int requested_threads
);

// [Mở rộng Mục 7] Phiên bản Histogram Cục bộ cách ly cache line 64-byte:
// Căn chỉnh cả địa chỉ gốc (64-byte aligned) lẫn bước nhảy hàng (bội số 8 uint64_t)
// để mọi hàng cục bộ của các luồng khác nhau luôn nằm trên các cache line rời nhau.
HistogramResult compute_histogram_local_padded(
    const std::vector<std::uint8_t>& data,
    std::size_t num_bins,
    int requested_threads
);

// Tính chính xác lượng bộ nhớ phụ trợ (byte) cấp phát cho mảng histogram cục bộ
// với p = num_threads luồng thực tế và B = num_bins.
std::size_t estimate_local_memory_bytes(
    int num_threads,
    std::size_t num_bins,
    bool use_padding = false
) noexcept;

// Kiểm chứng bố trí bộ nhớ của chế độ padded cho cấu hình (num_threads, num_bins):
// trả về true nếu địa chỉ gốc căn chỉnh 64-byte và không có 2 luồng nào chạm chung cache line.
bool verify_padded_cache_isolation(
    int num_threads,
    std::size_t num_bins
);

}  // namespace hist
