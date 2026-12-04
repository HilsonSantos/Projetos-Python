@echo off
setlocal

cd /d "%~dp0"

set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
set "LOG_DIR=%~dp0logs"
set "LOG_FILE=%LOG_DIR%\carga_api_oracle.log"

if not exist "%PYTHON_EXE%" (
    echo Python do ambiente virtual nao encontrado: "%PYTHON_EXE%"
    exit /b 1
)

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

>>"%LOG_FILE%" echo [%date% %time%] Inicio da carga
"%PYTHON_EXE%" "%~dp0main.py" >>"%LOG_FILE%" 2>&1
set "EXIT_CODE=%ERRORLEVEL%"
>>"%LOG_FILE%" echo [%date% %time%] Codigo de saida: %EXIT_CODE%

exit /b %EXIT_CODE%
