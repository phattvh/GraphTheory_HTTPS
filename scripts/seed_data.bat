@echo off
:: SPDX-License-Identifier: Apache-2.0
chcp 65001 >nul
setlocal EnableDelayedExpansion

cd /d "%~dp0.."

echo ======================================================================
echo   GraphTheory_HTTPS - KHOI TAO DU LIEU MAU (SEED DATA)
echo ======================================================================
echo.

:: Kiem tra Docker da cai dat va dang chay chua
docker info >nul 2>&1
if errorlevel 1 (
    echo [LOI] Docker chua chay hoac chua duoc cai dat!
    echo Vui long mo Docker Desktop truoc roi chay lai file nay.
    echo.
    pause
    exit /b 1
)

echo Chon che do khoi tao du lieu mau:
echo   [1] Nap du lieu mau co ban (1 ky thi KTHK1_2026: 9 mon, 14 canh, 42 SV, 10 phong)
echo   [2] Nap du lieu mau + Xep lich DSatur + Cong bo (Khuyen dung de Demo)
echo   [3] Reset sach CSDL (xoa volume) + Nap lai du lieu mau day du (--demo)
echo   [0] Thoat
echo.
set /p CHOICE="Nhap lua chon cua ban [1/2/3/0] (Mac dinh 2): "
if "%CHOICE%"=="" set CHOICE=2

if "%CHOICE%"=="0" (
    echo Da huy thao tac.
    exit /b 0
)

if "%CHOICE%"=="3" (
    echo.
    echo [CANH BAO] Thao tac nay se XOA TOAN BO du lieu hien tai trong PostgreSQL!
    set /p CONFIRM="Ban chac chan muon reset CSDL? (Y/N): "
    if /i not "!CONFIRM!"=="Y" (
        echo Da huy thao tac reset.
        pause
        exit /b 0
    )
    echo.
    echo [1/3] Dang xoa volume va khoi dong lai 3 container Docker...
    docker compose down -v
    if errorlevel 1 goto :ERROR
    docker compose up -d
    if errorlevel 1 goto :ERROR
    echo [2/3] Dang cho PostgreSQL va FastAPI san sang...
    call :WAIT_POSTGRES
    if errorlevel 1 goto :ERROR
    echo [3/3] Dang nap du lieu mau + xep lich DSatur + cong bo...
    docker compose exec -T fastapi python scripts/seed.py --demo
    if errorlevel 1 goto :ERROR
    goto :SUCCESS
)

:: Dam bao 3 container dang chay
echo.
echo [1/2] Kiem tra va khoi dong cac container Docker (neu chua chay)...
docker compose up -d
if errorlevel 1 goto :ERROR
call :WAIT_POSTGRES
if errorlevel 1 goto :ERROR

if "%CHOICE%"=="1" (
    echo [2/2] Dang nap du lieu mau co ban...
    docker compose exec -T fastapi python scripts/seed.py
    if errorlevel 1 goto :ERROR
    goto :SUCCESS
)

if "%CHOICE%"=="2" (
    echo [2/2] Dang nap du lieu mau + Xep lich DSatur + Cong bo (--demo)...
    docker compose exec -T fastapi python scripts/seed.py --demo
    if errorlevel 1 goto :ERROR
    goto :SUCCESS
)

echo [LOI] Lua chon khong hop le: %CHOICE%
pause
exit /b 1

:WAIT_POSTGRES
set /a RETRIES=0
:WAIT_LOOP
docker compose exec -T postgres pg_isready -U exam_user -d graphtheory_db >nul 2>&1
if not errorlevel 1 exit /b 0
set /a RETRIES+=1
if !RETRIES! GEQ 20 (
    echo [LOI] Het thoi gian cho PostgreSQL san sang.
    exit /b 1
)
timeout /t 2 /nobreak >nul
goto :WAIT_LOOP

:SUCCESS
echo.
echo ======================================================================
echo   HOAN TAT KHOI TAO DU LIEU MAU!
echo ======================================================================
echo   - Trang Quan tri:  https://localhost          (hoac http://localhost:8080)
echo   - Trang Dang nhap: https://localhost/login.html
echo   - Cong Sinh vien:  https://localhost/student.html
echo   - Swagger API:     https://localhost/docs
echo.
echo   Tai khoan mac dinh:
echo     * Admin:     admin / admin123
echo     * Sinh vien: sv01  / student123  (MSSV: 51.01.104.001)
echo ======================================================================
echo.
pause
exit /b 0

:ERROR
echo.
echo [LOI] Qua trinh khoi tao du lieu mau that bai! Vui long kiem tra log o tren.
echo.
pause
exit /b 1
