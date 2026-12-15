cmake_minimum_required(VERSION 3.16)
project(parallel_computing_histogram VERSION 1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# Mặc định chọn Release cho single-config generator (Makefile/Ninja) để đo hiệu năng
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Che do bien dich (Debug/Release)" FORCE)
endif()

find_package(OpenMP REQUIRED COMPONENTS CXX)

# Trên MSVC (VS 2019 16.9+ / VS 2022), bật /openmp:llvm (OpenMP 3.1) để hỗ trợ
# đầy đủ '#pragma omp atomic update', omp_get_thread_limit() và biến OMP_THREAD_LIMIT.
if(MSVC)
    include(CheckCXXCompilerFlag)
    check_cxx_compiler_flag("/openmp:llvm" HAVE_MSVC_OPENMP_LLVM)
    if(HAVE_MSVC_OPENMP_LLVM)
        set_property(TARGET OpenMP::OpenMP_CXX PROPERTY INTERFACE_COMPILE_OPTIONS "/openmp:llvm")
    endif()
endif()

# Hàm gắn cờ biên dịch chuẩn (include, OpenMP, tối ưu Release & cảnh báo) nhất quán cho các target
function(apply_project_flags target_name)
    target_include_directories(${target_name} PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_link_libraries(${target_name} PUBLIC OpenMP::OpenMP_CXX)

    if(MSVC)
        target_compile_options(${target_name} PRIVATE /W4 $<$<CONFIG:Release>:/O2>)
    else()
        target_compile_options(${target_name} PRIVATE -Wall -Wextra $<$<CONFIG:Release>:-O3>)
    endif()
endfunction()

# Thư viện histogram dùng chung cho toàn dự án (serial, atomic, local, generate_data)
add_library(histogram STATIC
    src/histogram_serial.cpp
    src/histogram_atomic.cpp
    src/histogram_local.cpp
    src/generate_data.cpp
)
apply_project_flags(histogram)

# Alias giữ tương thích với tên target cũ của nhánh local
add_library(histogram_local_lib ALIAS histogram)

# Chương trình CLI tích hợp đo và đối chiếu cả 3 phiên bản histogram (serial, atomic, local)
add_executable(histogram_bench src/histogram_bench.cpp)
target_link_libraries(histogram_bench PRIVATE histogram)
apply_project_flags(histogram_bench)

# Chương trình CLI tích vô hướng (Dot Product)
add_executable(dot_product src/dot_product.cpp)
apply_project_flags(dot_product)

enable_testing()

# Bộ kiểm thử histogram tích hợp (serial + atomic + local)
add_executable(test_histogram tests/test_histogram.cpp)
target_link_libraries(test_histogram PRIVATE histogram)
apply_project_flags(test_histogram)
add_test(NAME histogram_correctness COMMAND test_histogram)
add_test(NAME histogram_thread_limit_4 COMMAND test_histogram)
set_tests_properties(histogram_thread_limit_4 PROPERTIES ENVIRONMENT "OMP_DYNAMIC=FALSE;OMP_THREAD_LIMIT=4")
add_test(NAME histogram_bench_smoke COMMAND histogram_bench --mode all --bins 64 --dist skewed --n 50021 --threads 4 --warmup 1 --reps 2)

# Bộ kiểm thử tích vô hướng
# Tắt main của CLI khi biên dịch cùng main của bộ test tích vô hướng.
add_executable(test_dot tests/test_dot.cpp src/dot_product.cpp)
target_compile_definitions(test_dot PRIVATE DOT_PRODUCT_NO_MAIN)
apply_project_flags(test_dot)
add_test(NAME dot_product_correctness COMMAND test_dot)
add_test(NAME dot_product_thread_limit_4 COMMAND test_dot)
set_tests_properties(dot_product_thread_limit_4 PROPERTIES ENVIRONMENT "OMP_DYNAMIC=FALSE;OMP_THREAD_LIMIT=4")

# Bộ kiểm thử chuyên sâu cho Histogram cục bộ & gộp (bao gồm kiểm tra bộ nhớ O(p*B) và padded 64-byte)
add_executable(test_histogram_local
    tests/test_histogram_local.cpp
)
target_link_libraries(test_histogram_local PRIVATE histogram_local_lib)
apply_project_flags(test_histogram_local)
add_test(NAME TestHistogramLocal COMMAND test_histogram_local)

add_executable(test_oracle tests/test_oracle.cpp src/dot_product.cpp)
target_compile_definitions(test_oracle PRIVATE DOT_PRODUCT_NO_MAIN)
target_link_libraries(test_oracle PRIVATE histogram)
apply_project_flags(test_oracle)
add_test(NAME histogram_all_bin_counts COMMAND test_oracle)

find_package(Python3 3.10 QUIET COMPONENTS Interpreter)
if(Python3_Interpreter_FOUND)
    add_test(NAME benchmark_pipeline COMMAND "${Python3_EXECUTABLE}"
        "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_benchmark.py"
        "$<TARGET_FILE:histogram_bench>" "$<TARGET_FILE:dot_product>")
endif()
