"""Diagnóstico visual: desenha as caixas do detector na captura real.

Captura a tela via ADB e marca onde o bot olha pra cada elemento:
- VERMELHO: LOBBY_BATTLE_BOX (botão Batalha)
- VERDE: TIMER_BOX (timer de batalha)
- AZUL: ELIXIR_NUMBER_BOX (número de elixir)
- AMARELO: CARD_BOXES (cartas na mão)

Salva como diagnose_output.png — envie esse arquivo pro diagnóstico.

Uso:
    .venv\\Scripts\\python.exe diagnose_boxes.py
    .venv\\Scripts\\python.exe diagnose_boxes.py screenshot.png
"""

import subprocess
import sys

import cv2
import numpy as np

SCREENSHOT_WIDTH = 368
SCREENSHOT_HEIGHT = 652

BOXES = {
    "LOBBY_BATTLE (vermelho)": ((140, 490, 240, 518), (0, 0, 255)),
    "TIMER (verde)": ((304, 31, 368, 68), (0, 255, 0)),
    "ELIXIR_NUMBER (azul)": ((100, 618, 132, 646), (255, 0, 0)),
    "ELIXIR_BAR (ciano)": ((100, 630, 360, 641), (255, 255, 0)),
    "CARD_NEXT (magenta)": ((27, 610, 55, 645), (255, 0, 255)),
    "CARD_1 (branco)": ((87, 546, 148, 622), (255, 255, 255)),
    "CARD_2 (branco)": ((153, 546, 214, 622), (255, 255, 255)),
    "CARD_3 (branco)": ((219, 546, 280, 622), (255, 255, 255)),
    "CARD_4 (branco)": ((285, 546, 346, 622), (255, 255, 255)),
    "LEFT_PRINCESS_HP": ((65, 104, 130, 132), (0, 165, 255)),
    "RIGHT_PRINCESS_HP": ((245, 104, 310, 132), (0, 165, 255)),
    "ENEMY_KING_HP": ((147, 37, 221, 64), (0, 165, 255)),
    "ALLY_KING_HP": ((147, 488, 221, 515), (0, 165, 255)),
}


def capture_or_load():
    if len(sys.argv) > 1:
        path = sys.argv[1]
        raw = cv2.imread(path)
        if raw is None:
            print(f"[ERRO] Não conseguiu ler {path}")
            return None
        return cv2.cvtColor(raw, cv2.COLOR_BGR2RGB)

    print("[INFO] Capturando via ADB (-s 127.0.0.1:16384)...")
    try:
        subprocess.run(
            ["adb", "-s", "127.0.0.1:16384", "shell",
             "screencap", "-p", "/sdcard/diag.png"],
            timeout=10, check=True
        )
        subprocess.run(
            ["adb", "-s", "127.0.0.1:16384", "pull",
             "/sdcard/diag.png", "diag_raw.png"],
            timeout=10, check=True
        )
        raw = cv2.imread("diag_raw.png")
        if raw is None:
            print("[ERRO] Não conseguiu ler a captura")
            return None
        return cv2.cvtColor(raw, cv2.COLOR_BGR2RGB)
    except Exception as e:
        print(f"[ERRO] ADB falhou: {e}")
        return None


def main():
    img = capture_or_load()
    if img is None:
        return 1

    h, w = img.shape[:2]
    print(f"[OK] Imagem original: {w}x{h}")

    resized = cv2.resize(
        img, (SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT),
        interpolation=cv2.INTER_AREA
    )
    print(f"[OK] Redimensionado: {SCREENSHOT_WIDTH}x{SCREENSHOT_HEIGHT}")

    bgr = cv2.cvtColor(resized, cv2.COLOR_RGB2BGR)

    for name, (box, color) in BOXES.items():
        left, top, right, bottom = box
        bgr_color = (color[2], color[1], color[0])
        cv2.rectangle(bgr, (left, top), (right, bottom), bgr_color, 2)
        cv2.putText(
            bgr, name.split(" (")[0],
            (left, top - 4),
            cv2.FONT_HERSHEY_SIMPLEX, 0.3, bgr_color, 1
        )

    out = "diagnose_output.png"
    cv2.imwrite(out, bgr)
    print(f"[OK] Salvo em {out}")
    print()
    print("Envie esse arquivo para diagnóstico.")
    print(f"Tamanho final: {SCREENSHOT_WIDTH}x{SCREENSHOT_HEIGHT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
