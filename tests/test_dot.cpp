#include <cstddef>
#include <cstdint>
#include <functional>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>
#ifdef _OPENMP
#include <omp.h>
#endif

// Khai bao ham tu src/dot_product.cpp (khong can file header rieng)
void generate_dot_vectors(std::size_t n, uint32_t seed,
                          std::vector<uint8_t>& a,
                          std::vector<uint8_t>& b);
uint64_t dot_serial(const std::vector<uint8_t>& a,
                    const std::vector<uint8_t>& b);
uint64_t dot_omp(const std::vector<uint8_t>& a,
                 const std::vector<uint8_t>& b,
                 int num_threads,
                 int& actual_threads);

static int g_failed = 0;

static void check_eq(const std::string& name, uint64_t actual, uint64_t expected) {
    if (actual == expected) {
        std::cout << "[PASS] " << name << " (ket qua = " << actual << ")\n";
    } else {
        std::cerr << "[FAIL] " << name << " | thuc te = " << actual
                  << ", ky vong = " << expected << "\n";
        ++g_failed;
    }
}

static void check_true(const std::string& name, bool cond) {
    if (cond) {
        std::cout << "[PASS] " << name << "\n";
    } else {
        std::cerr << "[FAIL] " << name << "\n";
        ++g_failed;
    }
}

static uint64_t reference_dot(const std::vector<uint8_t>& a, const std::vector<uint8_t>& b) {
    return std::inner_product(
        a.begin(), a.end(), b.begin(), uint64_t{0},
        std::plus<uint64_t>{},
        [](uint8_t x, uint8_t y) -> uint64_t {
            return static_cast<uint64_t>(x) * static_cast<uint64_t>(y);
        });
}

int main() {
    // 1. Mau nho tinh tay: 1*4 + 2*5 + 3*6 = 32
    {
        std::vector<uint8_t> a = {1, 2, 3};
        std::vector<uint8_t> b = {4, 5, 6};
        check_eq("Mau nho tinh tay (N=3)", dot_serial(a, b), 32ULL);
    }

    // 2. Truong hop bien N = 0 (ca generate_dot_vectors lan dot_serial)
    {
        std::vector<uint8_t> a = {1, 2}, b = {3, 4};
        generate_dot_vectors(0, 42, a, b);
        check_true("generate_dot_vectors(0) cho kich thuoc a.size() == b.size() == 0",
                   a.empty() && b.empty());
        check_eq("Truong hop bien N=0", dot_serial(a, b), 0ULL);
    }

    // 3. Truong hop bien N = 1 voi gia tri lon nhat 255
    {
        std::vector<uint8_t> a = {255};
        std::vector<uint8_t> b = {255};
        check_eq("Truong hop bien N=1 (255*255)", dot_serial(a, b), 65025ULL);
    }

    // 4. Toan bo gia tri bang 0
    {
        std::vector<uint8_t> a(1000, 0);
        std::vector<uint8_t> b(1000, 255);
        check_eq("Gia tri bien toan 0", dot_serial(a, b), 0ULL);
    }

    // 5. Kiem tra khong tran 32-bit: 100000 * 255 * 255 = 6,502,500,000 (> UINT32_MAX)
    {
        const std::size_t n = 100000;
        std::vector<uint8_t> a(n, 255);
        std::vector<uint8_t> b(n, 255);
        check_eq("Kiem tra tich luy uint64_t (khong tran 32-bit)",
                 dot_serial(a, b), 6502500000ULL);
    }

    // 6. Kiem tra tinh tai lap truc tiep tren du lieu sinh cung seed (a1 == a2 && b1 == b2)
    {
        std::vector<uint8_t> a1, b1, a2, b2;
        generate_dot_vectors(1024, 12345, a1, b1);
        generate_dot_vectors(1024, 12345, a2, b2);
        check_true("Kich thuoc du lieu sinh dung (a.size() == b.size() == 1024)",
                   a1.size() == 1024 && b1.size() == 1024);
        check_true("Tai lap du lieu cung seed (a1 == a2 && b1 == b2)",
                   a1 == a2 && b1 == b2);
        check_eq("Tai lap ket qua cung seed (N=1024, seed=12345)",
                 dot_serial(a1, b1), dot_serial(a2, b2));
    }

    // 7. Golden value co dinh cho (n=1000, seed=42) - phat hien neu thay doi bo sinh du lieu
    {
        std::vector<uint8_t> a, b;
        generate_dot_vectors(1000, 42, a, b);
        check_eq("Golden value (N=1000, seed=42)", dot_serial(a, b), 16699833ULL);
    }

    // 8. Doi chieu du lieu ngau nhien voi ban tham chieu doc lap std::inner_product (uint64_t)
    // gom cac kich thuoc quanh bien do rong SIMD (16/32/64 byte) de bat loi phan duoi
    {
        const std::vector<std::size_t> test_sizes = {
            7, 15, 16, 17, 31, 32, 33, 63, 64, 65, 1009, 100003
        };
        for (std::size_t n : test_sizes) {
            std::vector<uint8_t> a, b;
            generate_dot_vectors(n, 2026, a, b);
            if (a.size() != n || b.size() != n) {
                check_true("Kich thuoc vector sau khi sinh (N=" + std::to_string(n) + ")", false);
                continue;
            }

            uint64_t ref = std::inner_product(
                a.begin(), a.end(), b.begin(), uint64_t{0},
                std::plus<uint64_t>{},
                [](uint8_t x, uint8_t y) -> uint64_t {
                    return static_cast<uint64_t>(x) * static_cast<uint64_t>(y);
                });

            check_eq("Doi chieu std::inner_product (N=" + std::to_string(n) + ")",
                     dot_serial(a, b), ref);
        }
    }

    // 9. Kiem tra bao loi khi 2 vector khac do dai
    {
        bool threw = false;
        try {
            std::vector<uint8_t> a = {1, 2};
            std::vector<uint8_t> b = {1};
            (void)dot_serial(a, b);
        } catch (const std::invalid_argument&) {
            threw = true;
        }
        check_true("Bao loi khi khac do dai vector", threw);
    }

   #ifndef _OPENMP
    std::cerr << "[FAIL] Can bien dich voi OpenMP de chay Phan 2 (Tuan 2).\n";
    return 1;
#else
    // === PHAN 2: CAC TEST TUAN 2 (OPENMP REDUCTION) ===
    // 10. Bien N=0, N=1, N=7 voi so thread lon hon N (p=4, p=8)
    {
        std::vector<uint8_t> a0, b0;
        int actual = 0;
        check_eq("OMP: Truong hop bien N=0 (p=4)", dot_omp(a0, b0, 4, actual), 0ULL);
        check_true("OMP: N=0 ghi nhan actual_threads >= 1", actual >= 1);

        std::vector<uint8_t> a1 = {255}, b1 = {255};
        check_eq("OMP: Truong hop bien N=1 (255*255, p=4)", dot_omp(a1, b1, 4, actual), 65025ULL);
        check_true("OMP: N=1 ghi nhan actual_threads >= 1", actual >= 1);

        std::vector<uint8_t> a7, b7;
        generate_dot_vectors(7, 99, a7, b7);
        check_eq("OMP: N=7 (nho hon p=8)", dot_omp(a7, b7, 8, actual), dot_serial(a7, b7));
    }

    // 11. Gia tri bien toan 0 va toan 255 (> UINT32_MAX) voi OpenMP reduction
    {
        int actual = 0;
        std::vector<uint8_t> az(10003, 0), bmax(10003, 255);
        check_eq("OMP: Gia tri bien toan 0 (N=10003, p=4)", dot_omp(az, bmax, 4, actual), 0ULL);

        const std::size_t n = 100000;
        std::vector<uint8_t> a255(n, 255), b255(n, 255);
        check_eq("OMP: Khong tran 32-bit trong reduction (N=100000, p=8)",
                 dot_omp(a255, b255, 8, actual), 6502500000ULL);
    }

    // 12. Doi chieu dot_omp vs dot_serial va std::inner_product tren nhieu kich thuoc le / khong chia het cho p
    {
        const std::vector<int> thread_counts = {1, 2, 3, 4, 5, 7, 8, 10, 16};
        const std::vector<std::size_t> sizes = {
            1, 3, 7, 13, 17, 31, 63, 65, 100, 1009, 100003
        };

        for (std::size_t n : sizes) {
            std::vector<uint8_t> a, b;
            generate_dot_vectors(n, 2026, a, b);
            const uint64_t serial_res = dot_serial(a, b);
            const uint64_t ref_res = reference_dot(a, b);
            check_eq("Doi chieu serial == inner_product (N=" + std::to_string(n) + ")",
                     serial_res, ref_res);

            for (int p : thread_counts) {
                int actual = 0;
                uint64_t omp_res = dot_omp(a, b, p, actual);
                check_eq("OMP == Serial (N=" + std::to_string(n) + ", p=" + std::to_string(p) + ")",
                         omp_res, serial_res);
                if (omp_get_dynamic() == 0) {
                    check_true("OMP actual_threads == " + std::to_string(p) +
                               " (N=" + std::to_string(n) + ")",
                               actual == p);
                } else {
                    check_true("OMP actual_threads hop le (1.." + std::to_string(p) + ")",
                               actual >= 1 && actual <= p);
                }
            }
        }
    }

    // 13. Lap lai nhieu lan cung seed voi so thread khac nhau
    {
        std::vector<uint8_t> a1, b1, a2, b2;
        generate_dot_vectors(50021, 777, a1, b1);
        generate_dot_vectors(50021, 777, a2, b2);
        const uint64_t expected = dot_serial(a1, b1);
        for (int rep = 1; rep <= 5; ++rep) {
            int actual = 0;
            uint64_t r = dot_omp(a2, b2, 7, actual);
            check_eq("OMP lap cung seed lan " + std::to_string(rep) + " (N=50021, p=7)",
                     r, expected);
        }
    }

    // 14. Kiem tra bao loi tham so sai cho dot_omp
    {
        bool threw_diff_size = false;
        try {
            std::vector<uint8_t> a = {1, 2}, b = {1};
            int actual = 0;
            (void)dot_omp(a, b, 2, actual);
        } catch (const std::invalid_argument&) {
            threw_diff_size = true;
        }
        check_true("OMP: Bao loi khi khac do dai vector", threw_diff_size);

        bool threw_bad_threads = false;
        try {
            std::vector<uint8_t> a = {1, 2}, b = {3, 4};
            int actual = 0;
            (void)dot_omp(a, b, 0, actual);
        } catch (const std::invalid_argument&) {
            threw_bad_threads = true;
        }
        check_true("OMP: Bao loi khi num_threads <= 0", threw_bad_threads);
    }

    if (g_failed == 0) {
        std::cout << "Tat ca test Tuan 1 & Tuan 2 da PASS.\n";
        return 0;
    }
    std::cerr << "Co " << g_failed << " test bi FAIL.\n";
    return 1;
#endif
}
    }
    std::cerr << "Co " << g_failed << " test bi FAIL.\n";
    return 1;
}
