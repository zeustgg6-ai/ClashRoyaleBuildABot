"""Regenera os hashes de referência do detector de tela.

Captura um screenshot do emulador via ADB e gera novos hashes
para o botão de Batalha no lobby do Clash Royale.

Uso:
    1. Abra o Clash Royale no emulador na tela principal (lobby)
    2. Rode: .venv\Scripts\python.exe update_hashes.py
    3. Inicie o bot: .venv\Scripts\python.exe main.py --start --port 8001
"""

import subprocess
import sys
import os

import cv2
import numpy as np


SCREENSHOT_WIDTH = 368
SCREENSHOT_HEIGHT = 652

# Boxes do screenshot.py
LOBBY_BATTLE_BOX = (140, 490, 240, 518)
RESULTS_PLAY_AGAIN_BOX = (88, 578, 172, 615)
RESULTS_OK_BOX = (196, 578, 280, 615)
RESULTS_CENTRE_OK_BOX = (142, 578, 226, 615)

THUMBNAIL_SIZE = (16, 6)


def crop(image, box):
    left, top, right, bottom = (round(v) for v in box)
    return image[top:bottom, left:right]


def thumbnail(image, size=(16, 6)):
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA)


def to_hex(thumb):
    return thumb.astype(np.uint8).tobytes().hex()


def capture_screen():
    print("[INFO] Capturando screenshot via ADB...")
    try:
        result = subprocess.run(
            ["adb", "exec-out", "screencap", "-p"],
            capture_output=True, timeout=10
        )
        if result.returncode != 0:
            print(f"[ERRO] ADB retornou código {result.returncode}")
            return None

        img_array = np.frombuffer(result.stdout, np.uint8)
        img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
        if img is None:
            print("[ERRO] Não conseguiu decodificar a imagem")
            return None

        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        print(f"[OK] Screenshot capturado: {img_rgb.shape[1]}x{img_rgb.shape[0]}")
        return img_rgb
    except FileNotFoundError:
        print("[ERRO] ADB não encontrado. Adicione platform-tools ao PATH:")
        print("  set PATH=C:\\ClashRoyaleBuildABot\\platform-tools;%PATH%")
        return None
    except Exception as e:
        print(f"[ERRO] Falha ao capturar: {e}")
        return None


def resize_to_bot(img):
    resized = cv2.resize(img, (SCREENSHOT_WIDTH, SCREENSHOT_HEIGHT),
                         interpolation=cv2.INTER_AREA)
    print(f"[OK] Redimensionado para {SCREENSHOT_WIDTH}x{SCREENSHOT_HEIGHT}")
    return resized


def generate_hash(img, box, name):
    region = crop(img, box)
    h, w = region.shape[:2]
    print(f"  {name}: regiao {w}x{h} pixels")

    thumb = thumbnail(region, THUMBNAIL_SIZE)
    hex_str = to_hex(thumb)
    print(f"  {name}: hash gerado ({len(hex_str)} chars)")
    return hex_str


def save_debug_images(img, prefix="debug"):
    os.makedirs("debug_screens", exist_ok=True)
    cv2.imwrite(
        f"debug_screens/{prefix}_full.png",
        cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    )
    for name, box in [
        ("battle", LOBBY_BATTLE_BOX),
        ("play_again", RESULTS_PLAY_AGAIN_BOX),
        ("ok", RESULTS_OK_BOX),
    ]:
        region = crop(img, box)
        cv2.imwrite(
            f"debug_screens/{prefix}_{name}.png",
            cv2.cvtColor(region, cv2.COLOR_RGB2BGR)
        )
    print(f"[OK] Imagens de debug salvas em debug_screens/")


def update_hashes_file(battle_hash):
    hashes_path = os.path.join(
        "clashroyalebuildabot", "constants", "screen_hashes.py"
    )

    with open(hashes_path, "r") as f:
        content = f.read()

    # Extrai os hashes atuais de play_again e ok
    import re
    play_match = re.search(
        r'"play_again":\s*\(\s*"([^"]+)"\s*\)', content
    )
    ok_match = re.search(
        r'"ok":\s*\(\s*"([^"]+)"\s*\)', content
    )

    play_hash = play_match.group(1) if play_match else ""
    ok_hash = ok_match.group(1) if ok_match else ""

    new_content = f'''"""The thumbnails the ScreenDetector compares frames with,
as RGB pixels, row by row, in hex: each button's at 16x6.

Generated from reference screenshots by update_hashes.py; don't edit.
"""

BUTTON_HASHES = {{
    "battle": (
        "{battle_hash}"
    ),
    "play_again": (
        "{play_hash}"
    ),
    "ok": (
        "{ok_hash}"
    ),
}}
'''

    with open(hashes_path, "w") as f:
        f.write(new_content)

    print(f"[OK] {hashes_path} atualizado com novo hash do botão Battle")


def main():
    print()
    print("=" * 60)
    print("  Atualização de Hashes do Detector de Tela")
    print("=" * 60)
    print()
    print("IMPORTANTE: O Clash Royale deve estar aberto na tela")
    print("principal (lobby, com o botão Batalha visível).")
    print()

    img = capture_screen()
    if img is None:
        print()
        print("Alternativa: passe um screenshot como argumento:")
        print("  .venv\\Scripts\\python.exe update_hashes.py screenshot.png")
        if len(sys.argv) > 1:
            path = sys.argv[1]
            raw = cv2.imread(path)
            if raw is None:
                print(f"[ERRO] Não conseguiu ler {path}")
                return 1
            img = cv2.cvtColor(raw, cv2.COLOR_BGR2RGB)
            print(f"[OK] Usando screenshot de arquivo: {path}")
        else:
            return 1

    if len(sys.argv) > 1 and img is None:
        path = sys.argv[1]
        raw = cv2.imread(path)
        if raw is None:
            print(f"[ERRO] Não conseguiu ler {path}")
            return 1
        img = cv2.cvtColor(raw, cv2.COLOR_BGR2RGB)

    img = resize_to_bot(img)

    save_debug_images(img)

    print()
    print("Gerando hashes...")
    battle_hash = generate_hash(img, LOBBY_BATTLE_BOX, "battle")

    print()
    print(f"Novo hash do botão Battle:")
    print(f"  {battle_hash[:80]}...")
    print()

    update_hashes_file(battle_hash)

    print()
    print("=" * 60)
    print("  Pronto! Agora inicie o bot:")
    print("  .venv\\Scripts\\python.exe main.py --start --port 8001")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
