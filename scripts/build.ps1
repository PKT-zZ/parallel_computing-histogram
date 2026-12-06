# =============================================================================
# scripts/build.ps1 - Build va chay kiem thu tren Windows PowerShell.
#
# Thu tu uu tien:
#   1. CMake + Ninja / MinGW Makefiles / Visual Studio (generator mac dinh cua CMake).
#      -> Build toan bo target va chay CTest (tat ca bo kiem thu cua nhom).
#   2. Fallback: g++ -fopenmp truc tiep (chi khi khong co CMake).
#      -> CHI kiem thu histogram (serial/atomic/local), KHONG chay CTest day du.
#
# Script dung ngay tai buoc loi va tra ma thoat khac 0 neu configure, build,
# CTest, g++ hoac test fallback that bai. Khong bao gio chay executable cu.
#
# Tham so:
#   -BuildDir <path>   Thu muc build (mac dinh: build hoac build-<generator>).
#   -Generator <name>  Ep CMake generator (vd: "Ninja", "Visual Studio 17 2022").
#   -ForceFallback     Bo qua CMake, dung nhanh g++ (de kiem tra fallback).
# =============================================================================
[CmdletBinding()]
param(
    [string]$BuildDir = "",
    [string]$Generator = "",
    [switch]$ForceFallback
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$ProjectRoot = Split-Path -Parent $PSScriptRoot

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][scriptblock]$Command
    )
    Write-Host "=== $Name ===" -ForegroundColor Cyan
    $global:LASTEXITCODE = 0
    & $Command
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        Write-Host "[LOI] Buoc '$Name' that bai voi ma thoat $code." -ForegroundColor Red
        exit $code
    }
}

function Get-CachedGenerator {
    param([string]$Dir)
    $cache = Join-Path $Dir "CMakeCache.txt"
    if (-not (Test-Path $cache)) { return $null }
    $line = Select-String -Path $cache -Pattern '^CMAKE_GENERATOR:INTERNAL=(.*)$' | Select-Object -First 1
    if ($null -eq $line) { return $null }
    return $line.Matches[0].Groups[1].Value
}

$HasCmake = $null -ne (Get-Command cmake -ErrorAction SilentlyContinue)
$HasNinja = $null -ne (Get-Command ninja -ErrorAction SilentlyContinue)
$HasMingwMake = $null -ne (Get-Command mingw32-make -ErrorAction SilentlyContinue)
$HasGpp = $null -ne (Get-Command g++ -ErrorAction SilentlyContinue)

if ($HasCmake -and -not $ForceFallback) {
    if ($Generator -eq "") {
        if ($HasNinja) { $Generator = "Ninja" }
        elseif ($HasMingwMake) { $Generator = "MinGW Makefiles" }
    }

    if ($BuildDir -eq "") {
        if ($Generator -eq "") {
            $BuildDir = Join-Path $ProjectRoot "build"
        } else {
            $slug = ($Generator -replace '[^A-Za-z0-9]+', '-').Trim('-').ToLower()
            $BuildDir = Join-Path $ProjectRoot "build-$slug"
        }
    }

    # Khong dung lai thu muc build da cau hinh voi generator khac (CMake se bao loi).
    $cachedGen = Get-CachedGenerator -Dir $BuildDir
    if ($null -ne $cachedGen -and $Generator -ne "" -and $cachedGen -ne $Generator) {
        $slug = ($Generator -replace '[^A-Za-z0-9]+', '-').Trim('-').ToLower()
        $BuildDir = Join-Path $ProjectRoot "build-$slug"
        Write-Host "Thu muc build cu dung generator '$cachedGen'; chuyen sang thu muc moi: $BuildDir" -ForegroundColor Yellow
    }

    $configureArgs = @("-S", $ProjectRoot, "-B", $BuildDir, "-DCMAKE_BUILD_TYPE=Release")
    if ($Generator -ne "") { $configureArgs += @("-G", $Generator) }
    $genLabel = if ($Generator -ne "") { $Generator } else { "mac dinh cua CMake" }
    Write-Host "CMake generator: $genLabel | Thu muc build: $BuildDir" -ForegroundColor Green

    Invoke-Step -Name "[1/3] Cau hinh CMake (Release)" -Command { cmake @configureArgs }
    Invoke-Step -Name "[2/3] Bien dich du an" -Command { cmake --build $BuildDir --config Release }
    Invoke-Step -Name "[3/3] Chay CTest" -Command { ctest --test-dir $BuildDir -C Release --output-on-failure }

    Write-Host "Build va toan bo kiem thu CTest thanh cong." -ForegroundColor Green
    exit 0
}

if ($HasGpp) {
    Write-Host "CANH BAO: Dang dung nhanh fallback g++ (khong co CMake hoac -ForceFallback)." -ForegroundColor Yellow
    Write-Host "Fallback CHI kiem thu histogram (serial/atomic/local); KHONG chay CTest day du cua nhom." -ForegroundColor Yellow

    if ($BuildDir -eq "") { $BuildDir = Join-Path $ProjectRoot "build-gpp" }
    if (-not (Test-Path $BuildDir)) { New-Item -ItemType Directory -Path $BuildDir | Out-Null }

    $inc = Join-Path $ProjectRoot "include"
    $libSrcs = @(
        (Join-Path $ProjectRoot "src\histogram_serial.cpp"),
        (Join-Path $ProjectRoot "src\histogram_atomic.cpp"),
        (Join-Path $ProjectRoot "src\histogram_local.cpp"),
        (Join-Path $ProjectRoot "src\generate_data.cpp")
    )
    $tests = @(
        @{ Name = "test_histogram";       Src = (Join-Path $ProjectRoot "tests\test_histogram.cpp") },
        @{ Name = "test_histogram_local"; Src = (Join-Path $ProjectRoot "tests\test_histogram_local.cpp") }
    )

    $step = 1
    $total = $tests.Count * 2
    foreach ($t in $tests) {
        $exe = Join-Path $BuildDir ($t.Name + ".exe")
        # Xoa executable cu de khong bao gio chay ban cu khi bien dich that bai.
        if (Test-Path $exe) { Remove-Item -Force $exe }
        $srcs = $libSrcs + @($t.Src)
        Invoke-Step -Name "[$step/$total] g++ bien dich $($t.Name)" -Command {
            & g++ -std=c++17 -O3 -Wall -Wextra -fopenmp -I $inc @srcs -o $exe
        }
        if (-not (Test-Path $exe)) {
            Write-Host "[LOI] Khong tim thay $exe sau khi bien dich." -ForegroundColor Red
            exit 1
        }
        $step++
        Invoke-Step -Name "[$step/$total] Chay $($t.Name)" -Command { & $exe }
        $step++
    }

    Write-Host "Fallback g++: kiem thu histogram thanh cong (chua chay CTest day du)." -ForegroundColor Green
    exit 0
}

Write-Host "[LOI] Khong tim thay CMake hoac g++. Cai Visual Studio/CMake hoac MSYS2 MinGW-w64." -ForegroundColor Red
exit 1
