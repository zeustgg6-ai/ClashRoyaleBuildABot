"""Calibração: gera hashes de referência via JPEG server do bot.

Usa o MESMO pipeline de captura que o bot (JPEG server no device),
COM A MESMA DENSIDADE DE TELA (240 DPI) que o bot configura.

IMPORTANTE: Pare o bot antes de rodar! O JPEG server aceita 1 cliente.

Uso:
    1. Pare o bot (se tiver rodando)
    2. Abra o Clash Royale no LOBBY (botão Batalha visível)
    3. Rode: .venv\\Scripts\\python.exe calibrate.py
    4. Inicie o bot: .venv\\Scripts\\python.exe main.py --start --port 8001
"""

import os
import subprocess
import sys
import time

import cv2
import numpy as np


def _adb_path():
    try:
        from clashroyalebuildabot.constants.paths import ADB_PATH
        return ADB_PATH
    except ImportError:
        return "adb"


def adb_cmd(serial, *args):
    return subprocess.run(
        [_adb_path(), "-s", serial, *args],
        capture_output=True, text=True, timeout=10, check=False,
    )


def main():
    print()
    print("=" * 60)
    print("  Calibração do Detector de Tela")
    print("  (captura via JPEG server @ 240 DPI = mesmo que o bot)")
    print("=" * 60)
    print()

    try:
        from clashroyalebuildabot.constants.device_screen import (
            DISPLAY_DENSITY,
            DISPLAY_HEIGHT,
            DISPLAY_WIDTH,
        )
        from clashroyalebuildabot.constants.screenshot import (
            LOBBY_BATTLE_BOX,
            RESULTS_CENTRE_OK_BOX,
            RESULTS_OK_BOX,
            RESULTS_PLAY_AGAIN_BOX,
            SCREENSHOT_HEIGHT,
            SCREENSHOT_WIDTH,
        )
        from clashroyalebuildabot.utils.image import crop
        from clashroyalebuildabot.utils.thumbnail import thumbnail, to_hex
    except ImportError as e:
        print(f"[ERRO] Não conseguiu importar o bot: {e}")
        return 1

    serial = "127.0.0.1:16384"
    try:
        from clashroyalebuildabot.config import load_config
        config = load_config()
        serial = config.adb.device_serial
    except Exception:
        pass

    print(f"[INFO] Device serial: {serial}")

    # === 1. Configura display igual ao bot ===
    print(f"[INFO] Configurando display: {DISPLAY_WIDTH}x{DISPLAY_HEIGHT} @ {DISPLAY_DENSITY} DPI")

    # Salva density atual
    wm_out = adb_cmd(serial, "shell", "wm", "density")
    original_density = None
    for line in wm_out.stdout.splitlines():
        if "Override" in line:
            original_density = line.split(":")[-1].strip()
        elif "Physical" in line and original_density is None:
            original_density = line.split(":")[-1].strip()
    print(f"[INFO] Density atual: {original_density}")

    # Seta density e size do bot
    adb_cmd(serial, "shell", "wm", "size", f"{DISPLAY_WIDTH}x{DISPLAY_HEIGHT}")
    adb_cmd(serial, "shell", "wm", "density", str(DISPLAY_DENSITY))
    print(f"[OK] Display configurado: {DISPLAY_WIDTH}x{DISPLAY_HEIGHT} @ {DISPLAY_DENSITY} DPI")

    # Espera o jogo re-renderizar após a mudança de DPI
    print("[INFO] Aguardando 8s para o jogo re-renderizar após mudança de DPI...")
    time.sleep(8)

    # === 2. Inicia JPEG server ===
    print("[INFO] Iniciando JPEG server...")
    screen = None
    try:
        from clashroyalebuildabot.jpeg_screen import JpegScreen
        screen = JpegScreen(serial)
    except Exception as e:
        print(f"[ERRO] JPEG server falhou: {e}")
        adb_cmd(serial, "shell", "wm", "density", "reset")
        adb_cmd(serial, "shell", "wm", "size", "reset")
        return 1

    print(f"[OK] JPEG server conectado!")
    print(f"     Frame: {screen.client.size}")
    print(f"     Display: {screen.client.display_size}")

    # === 3. Captura frame (pula frames pretos) ===
    print("[INFO] Capturando frame (pulando frames pretos)...")
    frame_img = None
    for attempt in range(60):
        frame = screen.frame()
        if frame.image is not None:
            brightness = float(np.mean(frame.image))
            if brightness > 10:
                frame_img = frame.image
                print(f"[OK] Frame válido no attempt {attempt + 1} (brilho={brightness:.1f})")
                break
            elif attempt % 10 == 0:
                print(f"  ... frame preto (brilho={brightness:.1f}), tentando novamente...")
        time.sleep(0.3)

    if frame_img is None:
        print("[ERRO] Nenhum frame válido após 60 tentativas!")
        print("       O jogo pode não ter re-renderizado.")
        print("       Verifique se o Clash Royale tá aberto no emulador.")
        screen.close()
        adb_cmd(serial, "shell", "wm", "density", "reset")
        adb_cmd(serial, "shell", "wm", "size", "reset")
        return 1

    h, w = frame_img.shape[:2]
    print(f"[OK] Frame capturado: {w}x{h}")

    debug_path = "calibrate_frame.png"
    cv2.imwrite(debug_path, cv2.cvtColor(frame_img, cv2.COLOR_RGB2BGR))
    print(f"[OK] Frame salvo em {debug_path}")

    # === 4. Gera hashes ===
    THUMBNAIL_SIZE = (16, 6)
    boxes = {
        "battle": LOBBY_BATTLE_BOX,
        "play_again": RESULTS_PLAY_AGAIN_BOX,
        "ok": RESULTS_OK_BOX,
    }

    print()
    print("=" * 60)
    print(f"  HASHES GERADOS (via JPEG server @ {DISPLAY_DENSITY} DPI)")
    print("=" * 60)

    hashes = {}
    for name, box in boxes.items():
        region = crop(frame_img, box)
        rh, rw = region.shape[:2]
        thumb = thumbnail(region, THUMBNAIL_SIZE)
        hex_str = to_hex(thumb)
        hashes[name] = hex_str

        avg = tuple(int(x) for x in np.mean(region, axis=(0, 1)))
        print(f"  {name:12s}: box={box} region={rw}x{rh} avg_rgb={avg}")
        print(f"               hash={hex_str[:60]}...")

    # === 5. Compara com hashes atuais ===
    print()
    print("=" * 60)
    print("  COMPARAÇÃO COM HASHES ATUAIS")
    print("=" * 60)

    try:
        from clashroyalebuildabot.constants.screen_hashes import BUTTON_HASHES
        from clashroyalebuildabot.utils.thumbnail import from_hex

        for name in boxes:
            if name in BUTTON_HASHES:
                current = from_hex(BUTTON_HASHES[name], THUMBNAIL_SIZE)
                new = from_hex(hashes[name], THUMBNAIL_SIZE)
                diff = float(np.mean(np.abs(
                    current.astype(np.float32) - new.astype(np.float32)
                )))
                status = "OK" if diff < 20 else "PRECISA ATUALIZAR"
                print(f"  {name:12s}: diff={diff:.1f} (threshold=20) -> {status}")
    except Exception as e:
        print(f"  [AVISO] Não conseguiu comparar: {e}")

    # === 6. Atualiza screen_hashes.py (somente battle) ===
    print()
    print("=" * 60)

    hashes_path = os.path.join(
        "clashroyalebuildabot", "constants", "screen_hashes.py"
    )

    try:
        from clashroyalebuildabot.constants.screen_hashes import BUTTON_HASHES
        final_hashes = dict(BUTTON_HASHES)
        final_hashes["battle"] = hashes["battle"]
        print(f"  Atualizando hash 'battle' (tela atual = lobby)")
    except Exception:
        final_hashes = hashes

    content = '''"""The thumbnails the ScreenDetector compares frames with,
as RGB pixels, row by row, in hex: each button's at 16x6.

Generated by calibrate.py via JPEG server @ {dpi} DPI; don't edit.
"""

BUTTON_HASHES = {{
    "battle": (
        "{battle}"
    ),
    "play_again": (
        "{play_again}"
    ),
    "ok": (
        "{ok}"
    ),
}}
'''.format(dpi=DISPLAY_DENSITY, **final_hashes)

    with open(hashes_path, "w") as f:
        f.write(content)
    print(f"[OK] {hashes_path} atualizado!")

    # === 7. Cleanup ===
    screen.close()

    # Restaura density e size originais
    print(f"[INFO] Restaurando display...")
    adb_cmd(serial, "shell", "wm", "density", "reset")
    adb_cmd(serial, "shell", "wm", "size", "reset")
    print("[OK] Display restaurado")

    print()
    print("=" * 60)
    print("  PRONTO! Agora inicie o bot:")
    print("  .venv\\Scripts\\python.exe main.py --start --port 8001")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
