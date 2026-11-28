@echo off
setlocal enabledelayedexpansion
title ClashRoyaleBuildABot - Setup Windows

echo ================================================================
echo   ClashRoyaleBuildABot - Setup Automatico (Windows)
echo ================================================================
echo.

:: ── 1. Verifica Python 3.12 ────────────────────────────────────────
python --version 2>nul | findstr "3.12" >nul
if errorlevel 1 (
    echo [ERRO] Python 3.12 nao encontrado. Instale de python.org
    echo   https://www.python.org/downloads/
    pause
    exit /b 1
)
echo [OK] Python 3.12 encontrado.

:: ── 2. Verifica uv ─────────────────────────────────────────────────
uv --version 2>nul >nul
if errorlevel 1 (
    echo [INFO] Instalando uv...
    pip install uv
)
echo [OK] uv disponivel.

:: ── 3. Instala dependencias base (CPU) ─────────────────────────────
echo.
echo [INFO] Instalando dependencias (CPU)...
uv sync --extra cpu 2>nul
if errorlevel 1 (
    echo [INFO] --extra cpu nao existe, usando uv sync padrao...
    uv sync
)
echo [OK] Dependencias base instaladas.

:: ── 4. Detecta GPU e instala runtime correto ───────────────────────
echo.
echo [INFO] Detectando GPU...

:: Tenta NVIDIA primeiro
nvidia-smi >nul 2>&1
if not errorlevel 1 (
    echo [GPU] NVIDIA detectada - usando onnxruntime-gpu com CUDA.
    echo [INFO] Instalando extras de GPU...
    uv sync --extra gpu
    echo [OK] onnxruntime-gpu instalado.
    goto :gpu_done
)

:: AMD/Intel no Windows -> DirectML
echo [GPU] NVIDIA nao encontrada - tentando DirectML (AMD/Intel)...
echo [INFO] Substituindo onnxruntime por onnxruntime-directml...

:: Remove onnxruntime-gpu e instala directml
.venv\Scripts\pip.exe uninstall -y onnxruntime-gpu 2>nul
.venv\Scripts\pip.exe uninstall -y onnxruntime 2>nul
.venv\Scripts\pip.exe install onnxruntime-directml
if not errorlevel 1 (
    echo [OK] onnxruntime-directml instalado.
    echo.
    echo [IMPORTANTE] Com DirectML, execute SEMPRE com:
    echo   .venv\Scripts\python.exe main.py --start
    echo   (NAO use "uv run" - ele pode sobrescrever o DirectML)
) else (
    echo [AVISO] DirectML falhou. Usando CPU puro.
)

:gpu_done
echo.

:: ── 5. Verifica ADB e conexao com emulador ─────────────────────────
echo [INFO] Verificando conexao ADB...

:: Tenta conexoes comuns de emuladores
set "FOUND_DEVICE="

:: MuMu Player
adb connect 127.0.0.1:16384 2>nul | findstr "connected" >nul
if not errorlevel 1 (
    set "FOUND_DEVICE=127.0.0.1:16384"
    echo [ADB] MuMu Player detectado em 127.0.0.1:16384
    goto :adb_done
)

:: BlueStacks
adb connect 127.0.0.1:5555 2>nul | findstr "connected" >nul
if not errorlevel 1 (
    set "FOUND_DEVICE=127.0.0.1:5555"
    echo [ADB] BlueStacks detectado em 127.0.0.1:5555
    goto :adb_done
)

:: LDPlayer
adb connect 127.0.0.1:5554 2>nul | findstr "connected" >nul
if not errorlevel 1 (
    set "FOUND_DEVICE=127.0.0.1:5554"
    echo [ADB] Emulador detectado em 127.0.0.1:5554
    goto :adb_done
)

:: Fallback: lista dispositivos
echo [INFO] Nenhum emulador comum encontrado. Dispositivos ADB:
adb devices
echo.
echo   Edite config.yaml com o serial correto do seu emulador.

:adb_done
if defined FOUND_DEVICE (
    echo.
    echo [INFO] Atualizando config.yaml com device_serial: %FOUND_DEVICE%
    powershell -Command "(Get-Content config.yaml) -replace 'device_serial:.*', 'device_serial: \"%FOUND_DEVICE%\"' | Set-Content config.yaml"
)

echo.
echo ================================================================
echo   Setup completo!
echo ================================================================
echo.
echo   Para iniciar o bot:
echo     .venv\Scripts\python.exe main.py --start
echo.
echo   Ou com uv (apenas se NAO estiver usando DirectML):
echo     uv run python main.py --start
echo.
echo   IMPORTANTE:
echo     1. Abra Clash Royale no emulador ANTES de iniciar o bot
echo     2. O emulador precisa do Android 14+ (API 34+)
echo     3. Edite as 8 cartas no main.py para o seu deck real
echo     4. Ajuste device_serial no config.yaml se necessario
echo.
pause
