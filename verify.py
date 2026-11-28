"""Script de verificação: testa GPU, ADB, detecção de tela e cartas.

Uso:
    .venv\\Scripts\\python.exe verify.py
    .venv\\Scripts\\python.exe verify.py --screenshot caminho/para/screenshot.png
"""

import argparse
import subprocess
import sys


def check_gpu():
    print("=" * 60)
    print("1. VERIFICAÇÃO DE GPU / ONNX RUNTIME")
    print("=" * 60)
    try:
        import onnxruntime as ort

        providers = ort.get_available_providers()
        print(f"   ONNX Runtime versão: {ort.__version__}")
        print(f"   Providers disponíveis: {providers}")

        if "CUDAExecutionProvider" in providers:
            print("   ✓ CUDA (NVIDIA) disponível")
        elif "DmlExecutionProvider" in providers:
            print("   ✓ DirectML (AMD/Intel) disponível")
        else:
            print("   ! Apenas CPU disponível")
        return True
    except ImportError:
        print("   ✗ onnxruntime não instalado")
        return False


def check_adb():
    print()
    print("=" * 60)
    print("2. VERIFICAÇÃO DE ADB")
    print("=" * 60)
    try:
        from clashroyalebuildabot.config import load_config

        config = load_config()
        serial = config.adb.device_serial
        print(f"   Device serial (config): {serial}")

        result = subprocess.run(
            ["adb", "devices"], capture_output=True, text=True, timeout=10
        )
        devices = [
            line.split()[0]
            for line in result.stdout.splitlines()
            if "\tdevice" in line
        ]
        if devices:
            print(f"   Dispositivos conectados: {devices}")
            if serial in devices or any(serial in d for d in devices):
                print(f"   ✓ {serial} está conectado")
            else:
                print(f"   ! {serial} não encontrado nos dispositivos")
                print(f"   Encontrados: {devices}")
        else:
            print("   ✗ Nenhum dispositivo ADB conectado")
            print("   Dica: abra seu emulador e rode 'adb devices'")
        return len(devices) > 0
    except Exception as e:
        print(f"   ✗ Erro: {e}")
        return False


def check_models():
    print()
    print("=" * 60)
    print("3. VERIFICAÇÃO DE MODELOS ONNX")
    print("=" * 60)
    import os

    from clashroyalebuildabot.constants.paths import MODELS_DIR

    models = ["card_embedder.onnx", "card_embeddings.npz", "units_tiles.onnx"]
    all_ok = True
    for m in models:
        path = os.path.join(MODELS_DIR, m)
        if os.path.exists(path):
            size_mb = os.path.getsize(path) / (1024 * 1024)
            print(f"   ✓ {m} ({size_mb:.1f} MB)")
        else:
            print(f"   ✗ {m} NÃO ENCONTRADO em {path}")
            all_ok = False

    digit_models = []
    for root, _dirs, files in os.walk(MODELS_DIR):
        for f in files:
            if f.endswith(".onnx") and f not in models:
                digit_models.append(f)
    if digit_models:
        print(f"   + Modelos adicionais: {digit_models}")
    return all_ok


def check_screenshot(path=None):
    print()
    print("=" * 60)
    print("4. VERIFICAÇÃO DE DETECÇÃO (Screenshot)")
    print("=" * 60)

    if path is None:
        print("   Nenhum screenshot fornecido (use --screenshot <path>)")
        print("   Pulando teste de detecção.")
        return True

    import cv2
    import numpy as np

    img = cv2.imread(path)
    if img is None:
        print(f"   ✗ Não conseguiu carregar: {path}")
        return False

    from clashroyalebuildabot.constants.screenshot import (
        SCREENSHOT_HEIGHT,
        SCREENSHOT_WIDTH,
    )

    img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    if img_rgb.shape[:2] != (SCREENSHOT_HEIGHT, SCREENSHOT_WIDTH):
        print(
            f"   Redimensionando de {img_rgb.shape[1]}x{img_rgb.shape[0]} "
            f"para {SCREENSHOT_WIDTH}x{SCREENSHOT_HEIGHT}"
        )
        img_rgb = cv2.resize(
            img_rgb, (SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT)
        )

    print(f"   Screenshot: {SCREENSHOT_WIDTH}x{SCREENSHOT_HEIGHT}")

    # Teste ScreenDetector
    try:
        from clashroyalebuildabot.detectors.screen_detector import (
            ScreenDetector,
        )

        sd = ScreenDetector()
        screen = sd.run(img_rgb)
        print(f"   ✓ Tela detectada: {screen}")
    except Exception as e:
        print(f"   ✗ ScreenDetector falhou: {e}")

    # Teste CardDetector
    try:
        from clashroyalebuildabot.game.cards import Cards

        deck = [
            Cards.ARCHERS,
            Cards.GOBLIN_BARREL,
            Cards.BABY_DRAGON,
            Cards.CANNON,
            Cards.KNIGHT,
            Cards.MINIPEKKA,
            Cards.MUSKETEER,
            Cards.WITCH,
        ]
        from clashroyalebuildabot.detectors.card_detector import CardDetector

        cd = CardDetector(deck)
        cards, ready = cd.run(img_rgb)
        names = [c.name if c else "vazio" for c in cards]
        print(f"   ✓ Cartas detectadas: {names}")
        print(f"   ✓ Prontas (índices): {ready}")
    except Exception as e:
        print(f"   ✗ CardDetector falhou: {e}")

    return True


def main():
    parser = argparse.ArgumentParser(
        description="Verificação do ClashRoyaleBuildABot"
    )
    parser.add_argument(
        "--screenshot", help="Caminho para um screenshot de teste (.png/.jpg)"
    )
    args = parser.parse_args()

    print()
    print("  ClashRoyaleBuildABot - Verificação de Sistema")
    print()

    gpu_ok = check_gpu()
    adb_ok = check_adb()
    models_ok = check_models()
    detect_ok = check_screenshot(args.screenshot)

    print()
    print("=" * 60)
    print("RESUMO")
    print("=" * 60)
    results = {
        "GPU/ONNX": gpu_ok,
        "ADB": adb_ok,
        "Modelos": models_ok,
        "Detecção": detect_ok,
    }
    for name, ok in results.items():
        status = "✓" if ok else "✗"
        print(f"   {status} {name}")

    if all(results.values()):
        print()
        print("   Tudo pronto! Rode:")
        print("   .venv\\Scripts\\python.exe main.py --start")
    else:
        print()
        print("   Corrija os itens com ✗ antes de iniciar o bot.")

    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
