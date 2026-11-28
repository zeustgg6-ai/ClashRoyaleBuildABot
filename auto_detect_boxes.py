"""Auto-detecção de coordenadas do Clash Royale.

Captura a tela via ADB e analisa onde os elementos da UI realmente
estão, comparando com as coordenadas atuais do bot.

Roda com o Clash Royale no LOBBY (botão Batalha visível):
    .venv\\Scripts\\python.exe auto_detect_boxes.py

Roda com o Clash Royale EM BATALHA:
    .venv\\Scripts\\python.exe auto_detect_boxes.py --battle
"""

import subprocess
import sys

import cv2
import numpy as np

SCREENSHOT_WIDTH = 368
SCREENSHOT_HEIGHT = 652

# Coordenadas atuais do bot
CURRENT_BOXES = {
    "LOBBY_BATTLE_BOX": (140, 490, 240, 518),
    "TIMER_BOX": (304, 31, 368, 68),
    "ELIXIR_NUMBER_BOX": (100, 618, 132, 646),
    "ELIXIR_BAR": (100, 630, 360, 641),
    "NEXT_CARD_BOX": (27, 610, 55, 645),
    "CARD_1": (87, 546, 148, 622),
    "CARD_2": (153, 546, 214, 622),
    "CARD_3": (219, 546, 280, 622),
    "CARD_4": (285, 546, 346, 622),
}


def capture():
    print("[INFO] Capturando via ADB (-s 127.0.0.1:16384)...")
    try:
        subprocess.run(
            ["adb", "-s", "127.0.0.1:16384", "shell",
             "screencap", "-p", "/sdcard/diag.png"],
            timeout=10, check=True,
        )
        subprocess.run(
            ["adb", "-s", "127.0.0.1:16384", "pull",
             "/sdcard/diag.png", "diag_raw.png"],
            timeout=10, check=True,
        )
        raw = cv2.imread("diag_raw.png")
        if raw is None:
            return None
        return cv2.cvtColor(raw, cv2.COLOR_BGR2RGB)
    except Exception as e:
        print(f"[ERRO] ADB falhou: {e}")
        return None


def avg_color(img, box):
    l, t, r, b = box
    region = img[t:b, l:r]
    if region.size == 0:
        return (0, 0, 0)
    return tuple(int(x) for x in np.mean(region, axis=(0, 1)))


def color_name(r, g, b):
    if r > 200 and g > 150 and b < 100:
        return "LARANJA/AMARELO (pode ser botão Batalha)"
    if r > 200 and g < 100 and b < 100:
        return "VERMELHO"
    if r < 100 and g > 150 and b < 100:
        return "VERDE"
    if r < 100 and g < 100 and b > 150:
        return "AZUL"
    if r > 200 and g > 200 and b > 200:
        return "BRANCO"
    if r < 50 and g < 50 and b < 50:
        return "PRETO"
    if r > 150 and g < 100 and b > 150:
        return "ROXO/ROSA (pode ser elixir)"
    if r > 100 and g > 100 and b < 80:
        return "MARROM/DOURADO"
    return "MISTO"


def find_orange_button(img):
    """Procura região laranja/amarela grande (botão Batalha)."""
    h, w = img.shape[:2]
    # Converte pra HSV pra detectar laranja
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    # Laranja: H=10-25, S>100, V>150
    lower = np.array([8, 100, 150])
    upper = np.array([30, 255, 255])
    mask = cv2.inRange(hsv, lower, upper)

    # Procura contornos
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    best_area = 0
    for c in contours:
        area = cv2.contourArea(c)
        if area > best_area:
            best_area = area
            best = c

    if best is not None and best_area > 500:
        x, y, bw, bh = cv2.boundingRect(best)
        return (x, y, x + bw, y + bh), best_area
    return None, 0


def find_elixir_bar(img):
    """Procura barra rosa/roxa (elixir) na parte inferior."""
    h, w = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
    # Rosa/roxo do elixir: H=140-170, S>50, V>100
    lower = np.array([140, 50, 100])
    upper = np.array([170, 255, 255])
    mask = cv2.inRange(hsv, lower, upper)

    # Foca na metade inferior
    mask[:h // 2] = 0

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best = None
    best_area = 0
    for c in contours:
        area = cv2.contourArea(c)
        if area > best_area:
            best_area = area
            best = c

    if best is not None and best_area > 100:
        x, y, bw, bh = cv2.boundingRect(best)
        return (x, y, x + bw, y + bh), best_area
    return None, 0


def find_timer_region(img):
    """Procura texto branco/claro no topo (timer)."""
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    # Timer é texto branco no topo
    top_region = gray[:h // 4]
    # Procura pixels muito claros (>200)
    bright = (top_region > 200).astype(np.uint8) * 255

    contours, _ = cv2.findContours(bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    # Agrupa contornos próximos na região do timer
    if not contours:
        return None

    all_points = np.vstack(contours)
    x, y, bw, bh = cv2.boundingRect(all_points)
    if bw > 20 and bh > 10:
        return (x, y, x + bw, y + bh)
    return None


def scan_horizontal_bands(img):
    """Analisa faixas horizontais pra mapear a tela."""
    h, w = img.shape[:2]
    print("\n=== MAPA DE CORES POR FAIXA ===")
    band_height = h // 20
    for i in range(20):
        y1 = i * band_height
        y2 = min((i + 1) * band_height, h)
        band = img[y1:y2, :]
        r, g, b = [int(x) for x in np.mean(band, axis=(0, 1))]
        cn = color_name(r, g, b)
        bar = "#" * max(1, (r + g + b) // 30)
        print(f"  y={y1:3d}-{y2:3d}: RGB({r:3d},{g:3d},{b:3d}) {cn} {bar}")


def main():
    battle_mode = "--battle" in sys.argv

    img = capture()
    if img is None:
        print("[ERRO] Não conseguiu capturar")
        return 1

    h, w = img.shape[:2]
    print(f"[OK] Imagem original: {w}x{h}")

    resized = cv2.resize(
        img, (SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT),
        interpolation=cv2.INTER_AREA,
    )
    print(f"[OK] Redimensionado: {SCREENSHOT_WIDTH}x{SCREENSHOT_HEIGHT}")

    # 1. Cor média em cada box atual
    print("\n" + "=" * 60)
    print("1. COR MÉDIA NAS COORDENADAS ATUAIS DO BOT")
    print("=" * 60)
    for name, box in CURRENT_BOXES.items():
        r, g, b = avg_color(resized, box)
        cn = color_name(r, g, b)
        print(f"  {name:20s} {box} -> RGB({r:3d},{g:3d},{b:3d}) {cn}")

    # 2. Mapa horizontal
    print("\n" + "=" * 60)
    print("2. MAPA HORIZONTAL DA TELA (faixas de 32px)")
    print("=" * 60)
    scan_horizontal_bands(resized)

    # 3. Auto-detecção do botão Batalha
    print("\n" + "=" * 60)
    print("3. AUTO-DETECÇÃO DE ELEMENTOS")
    print("=" * 60)

    btn_box, btn_area = find_orange_button(resized)
    if btn_box:
        print(f"  Botão laranja encontrado: {btn_box} (area={btn_area:.0f})")
        print(f"  Coordenada atual do bot:  {CURRENT_BOXES['LOBBY_BATTLE_BOX']}")
        cl, ct, cr, cb = CURRENT_BOXES["LOBBY_BATTLE_BOX"]
        nl, nt, nr, nb = btn_box
        print(f"  DESLOCAMENTO: dx={nl-cl}, dy={nt-ct}")
    else:
        print("  Botão laranja NÃO encontrado (normal se não tá no lobby)")

    elixir_box, elixir_area = find_elixir_bar(resized)
    if elixir_box:
        print(f"  Barra de elixir encontrada: {elixir_box} (area={elixir_area:.0f})")
        print(f"  Coordenada atual do bot:    {CURRENT_BOXES['ELIXIR_BAR']}")
    else:
        print("  Barra de elixir NÃO encontrada (normal se não tá em batalha)")

    timer_box = find_timer_region(resized)
    if timer_box:
        print(f"  Região de timer encontrada: {timer_box}")
        print(f"  Coordenada atual do bot:    {CURRENT_BOXES['TIMER_BOX']}")
    else:
        print("  Timer NÃO encontrado")

    # 4. Análise detalhada das bordas
    print("\n" + "=" * 60)
    print("4. PIXELS NAS BORDAS DO FRAME")
    print("=" * 60)
    # Verifica se tem barra preta nas bordas (indicando aspect ratio diferente)
    top_row = resized[0, :]
    bot_row = resized[-1, :]
    left_col = resized[:, 0]
    right_col = resized[:, -1]
    print(f"  Topo:     RGB médio = {tuple(int(x) for x in np.mean(top_row, axis=0))}")
    print(f"  Base:     RGB médio = {tuple(int(x) for x in np.mean(bot_row, axis=0))}")
    print(f"  Esquerda: RGB médio = {tuple(int(x) for x in np.mean(left_col, axis=0))}")
    print(f"  Direita:  RGB médio = {tuple(int(x) for x in np.mean(right_col, axis=0))}")

    # Verifica barras pretas no topo/base
    for y in range(SCREENSHOT_HEIGHT):
        row_avg = np.mean(resized[y, :])
        if row_avg > 20:
            if y > 0:
                print(f"  Barra preta no TOPO: {y} pixels")
            break

    for y in range(SCREENSHOT_HEIGHT - 1, -1, -1):
        row_avg = np.mean(resized[y, :])
        if row_avg > 20:
            if y < SCREENSHOT_HEIGHT - 1:
                print(f"  Barra preta na BASE: {SCREENSHOT_HEIGHT - 1 - y} pixels")
            break

    print("\n" + "=" * 60)
    print("COPIE TODO O TEXTO ACIMA E COLE NO CHAT")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
