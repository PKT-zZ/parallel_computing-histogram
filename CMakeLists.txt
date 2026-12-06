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

# Hàm gắn cờ biên dịch chuẩn (include, OpenMP, tối ưu & cảnh báo) cho các target của Thành viên 2
function(apply_project_flags target_name)
    target_include_directories(${target_name} PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_link_libraries(${target_name} PUBLIC OpenMP::OpenMP_CXX)

    if(MSVC)
        target_compile_options(${target_name} PRIVATE /W4 $<$<CONFIG:Release>:/O2>)
    else()
        target_compile_options(${target_name} PRIVATE -Wall -Wextra $<$<CONFIG:Release>:-O3>)
    endif()
endfunction()

# Thư viện histogram chung từ origin/main (tuần tự, atomic, sinh dữ liệu)
add_library(histogram
    src/histogram_serial.cpp
    src/histogram_atomic.cpp
    src/generate_data.cpp
)
target_include_directories(histogram PUBLIC include)
target_link_libraries(histogram PUBLIC OpenMP::OpenMP_CXX)

# Thư viện Histogram cục bộ của Thành viên 2
add_library(histogram_local_lib STATIC
    src/histogram_local.cpp
)
apply_project_flags(histogram_local_lib)

# Chương trình CLI tích vô hướng (Dot Product)
add_executable(dot_product src/dot_product.cpp)
target_link_libraries(dot_product PRIVATE OpenMP::OpenMP_CXX)

enable_testing()

# Bộ kiểm thử histogram chung (origin/main)
add_executable(test_histogram tests/test_histogram.cpp)
target_link_libraries(test_histogram PRIVATE histogram)
add_test(NAME histogram_correctness COMMAND test_histogram)

# Bộ kiểm thử tích vô hướng (origin/main)
# Tắt main của CLI khi biên dịch cùng main của bộ test tích vô hướng.
add_executable(test_dot tests/test_dot.cpp src/dot_product.cpp)
target_compile_definitions(test_dot PRIVATE DOT_PRODUCT_NO_MAIN)
target_link_libraries(test_dot PRIVATE OpenMP::OpenMP_CXX)
add_test(NAME dot_product_correctness COMMAND test_dot)
add_test(NAME dot_product_thread_limit_4 COMMAND test_dot)
set_tests_properties(dot_product_thread_limit_4 PROPERTIES ENVIRONMENT "OMP_DYNAMIC=FALSE;OMP_THREAD_LIMIT=4")

# Bộ kiểm thử Histogram cục bộ & gộp của Thành viên 2
add_executable(test_histogram_local
    tests/test_histogram_local.cpp
)
target_link_libraries(test_histogram_local PRIVATE histogram_local_lib)
apply_project_flags(test_histogram_local)
add_test(NAME TestHistogramLocal COMMAND test_histogram_local)
