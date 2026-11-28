"""Calibração: gera hashes de referência via JPEG server do bot.

Usa o MESMO pipeline de captura que o bot (JPEG server no device),
garantindo que os hashes batem exatamente com o que o bot vê.

IMPORTANTE: Pare o bot antes de rodar! O JPEG server aceita 1 cliente.

Uso:
    1. Pare o bot (se tiver rodando)
    2. Abra o Clash Royale no LOBBY (botão Batalha visível)
    3. Rode: .venv\\Scripts\\python.exe calibrate.py
    4. Inicie o bot: .venv\\Scripts\\python.exe main.py --start --port 8001
"""

import os
import sys
import time

import cv2
import numpy as np


def main():
    print()
    print("=" * 60)
    print("  Calibração do Detector de Tela")
    print("  (captura via JPEG server = mesmo que o bot usa)")
    print("=" * 60)
    print()

    # Importa do bot
    try:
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
        print("Rode de dentro da pasta do projeto com o venv ativado.")
        return 1

    # Lê o serial do config
    serial = "127.0.0.1:16384"
    try:
        from clashroyalebuildabot.config import load_config
        config = load_config()
        serial = config.adb.device_serial
    except Exception:
        pass

    print(f"[INFO] Device serial: {serial}")
    print("[INFO] Iniciando JPEG server no device...")
    print("       (pode demorar alguns segundos)")
    print()

    try:
        from clashroyalebuildabot.jpeg_screen import JpegScreen
        screen = JpegScreen(serial)
    except Exception as e:
        print(f"[ERRO] Não conseguiu iniciar o JPEG server: {e}")
        print()
        print("Verifique:")
        print("  - O emulador tá aberto e conectado via ADB")
        print("  - O bot NÃO tá rodando (o server aceita 1 cliente)")
        print("  - Rode: adb -s 127.0.0.1:16384 devices")
        return 1

    print(f"[OK] JPEG server conectado!")
    print(f"     Frame: {screen.client.size}")
    print(f"     Display: {screen.client.display_size}")
    print()

    # Espera um frame válido
    print("[INFO] Capturando frame...")
    frame_img = None
    for attempt in range(20):
        frame = screen.frame()
        if frame.image is not None:
            frame_img = frame.image
            break
        time.sleep(0.2)

    if frame_img is None:
        print("[ERRO] Nenhum frame recebido! A tela do device tá ligada?")
        screen.close()
        return 1

    h, w = frame_img.shape[:2]
    print(f"[OK] Frame capturado: {w}x{h}")

    # Salva o frame pra debug
    debug_path = "calibrate_frame.png"
    cv2.imwrite(debug_path, cv2.cvtColor(frame_img, cv2.COLOR_RGB2BGR))
    print(f"[OK] Frame salvo em {debug_path}")

    # Gera os hashes
    THUMBNAIL_SIZE = (16, 6)
    boxes = {
        "battle": LOBBY_BATTLE_BOX,
        "play_again": RESULTS_PLAY_AGAIN_BOX,
        "ok": RESULTS_OK_BOX,
    }

    print()
    print("=" * 60)
    print("  HASHES GERADOS (via JPEG server)")
    print("=" * 60)

    hashes = {}
    for name, box in boxes.items():
        region = crop(frame_img, box)
        rh, rw = region.shape[:2]
        thumb = thumbnail(region, THUMBNAIL_SIZE)
        hex_str = to_hex(thumb)
        hashes[name] = hex_str

        # Cor média da região
        avg = tuple(int(x) for x in np.mean(region, axis=(0, 1)))
        print(f"  {name:12s}: box={box} region={rw}x{rh} avg_rgb={avg}")
        print(f"               hash={hex_str[:60]}...")

    # Compara com hashes atuais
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

    # Pergunta se quer atualizar
    print()
    print("=" * 60)

    # Atualiza apenas o hash de battle (que é o que tá errado no lobby)
    hashes_path = os.path.join(
        "clashroyalebuildabot", "constants", "screen_hashes.py"
    )

    # Preserva play_again e ok originais se a tela não é a certa pra eles
    try:
        from clashroyalebuildabot.constants.screen_hashes import BUTTON_HASHES
        # Se tamos no lobby, play_again e ok vão dar errado — mantém os originais
        final_hashes = dict(BUTTON_HASHES)
        final_hashes["battle"] = hashes["battle"]
        print(f"  Atualizando apenas o hash 'battle' (tela atual = lobby)")
    except Exception:
        final_hashes = hashes

    content = '''"""The thumbnails the ScreenDetector compares frames with,
as RGB pixels, row by row, in hex: each button's at 16x6.

Generated by calibrate.py via JPEG server; don't edit.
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
'''.format(**final_hashes)

    with open(hashes_path, "w") as f:
        f.write(content)

    print(f"[OK] {hashes_path} atualizado!")

    # Fecha o JPEG server
    screen.close()
    print()
    print("=" * 60)
    print("  PRONTO! Agora inicie o bot:")
    print("  .venv\\Scripts\\python.exe main.py --start --port 8001")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
