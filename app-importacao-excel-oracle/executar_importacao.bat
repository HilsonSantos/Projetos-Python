@echo off
setlocal

rem Run from this file's directory, regardless of the caller's working directory.
cd /d "%~dp0"
if errorlevel 1 (
    echo [ERRO] Nao foi possivel acessar a pasta da aplicacao.
    pause
    exit /b 1
)

set "VENV_PYTHON=%~dp0.venv31317\Scripts\python.exe"

rem Create the virtual environment and install dependencies on first run.
if not exist "%VENV_PYTHON%" (
    echo [INFO] Verificando Python 3.13.17...
    where py >nul 2>nul
    if errorlevel 1 (
        echo [ERRO] O Python Launcher nao foi encontrado. Instale Python 3.13.17 com o Launcher do Windows.
        pause
        exit /b 1
    )
    py -3.13 -c "import sys; raise SystemExit(0 if sys.version_info[:3] == (3, 13, 17) else 1)"
    if errorlevel 1 (
        echo [ERRO] Python 3.13.17 nao foi encontrado. Instale essa versao e tente novamente.
        pause
        exit /b 1
    )
    echo [INFO] Criando ambiente virtual Python 3.13.17...
    py -3.13 -m venv ".venv31317"
    if errorlevel 1 (
        echo [ERRO] Falha ao criar o ambiente virtual.
        pause
        exit /b 1
    )
    "%VENV_PYTHON%" -c "import sys; raise SystemExit(0 if sys.version_info[:3] == (3, 13, 17) else 1)"
    if errorlevel 1 (
        echo [ERRO] O ambiente virtual nao foi criado com Python 3.13.17.
        pause
        exit /b 1
    )
    echo [INFO] Instalando dependencias...
    "%VENV_PYTHON%" -m pip install --upgrade pip
    if errorlevel 1 goto :erro_dependencias
    "%VENV_PYTHON%" -m pip install -r requirements.txt
    if errorlevel 1 goto :erro_dependencias
)

"%VENV_PYTHON%" -c "import sys; raise SystemExit(0 if sys.version_info[:3] == (3, 13, 17) else 1)"
if errorlevel 1 (
    echo [ERRO] O ambiente virtual existente nao usa Python 3.13.17. Remova a pasta .venv31317 e execute novamente.
    pause
    exit /b 1
)

if not exist ".env" (
    echo [ERRO] Arquivo .env nao encontrado.
    echo Copie .env.example para .env e configure as credenciais Oracle.
    pause
    exit /b 1
)

echo [INFO] Iniciando importacao...
"%VENV_PYTHON%" main.py
set "APP_EXIT_CODE=%ERRORLEVEL%"
if not "%APP_EXIT_CODE%"=="0" (
    echo [ERRO] A importacao terminou com codigo %APP_EXIT_CODE%. Consulte a pasta logs.
) else (
    echo [INFO] Importacao concluida.
)
pause
exit /b %APP_EXIT_CODE%

:erro_dependencias
echo [ERRO] Nao foi possivel instalar as dependencias. Verifique a conexao de rede e tente novamente.
pause
exit /b 1
