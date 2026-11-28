"""Tell which screen a frame shows from a few fixed parts of it.

A battle is recognised by its HUD, read with the models the bot reads it
with anyway: the timer shows a time, read for sure, and the elixir bar is
there (its number, or its pink fill). Both are needed. The timer stays on
screen, frozen, through the end-of-battle animation and onto the results
screen, after the card and elixir bars have gone; and menus have pink of
their own. Deciding from the frame itself means the bot plays as soon as a
battle starts and stops as soon as it ends.

Outside a battle, the bot only acts on three screens: the lobby, where it
taps Battle, and the two layouts of the results screen, where it taps Play
Again or OK. Each is recognised by its buttons, which look the same whatever
the arena, event or background behind them. Anything else is UNKNOWN, which
the bot waits through.

Each button check compares a small thumbnail of where the button should be
with its own thumbnail, in constants/screen_hashes.py. All of it costs next
to nothing, so every frame is classified as it arrives.
"""

import numpy as np
from loguru import logger

from clashroyalebuildabot.constants.screen_hashes import BUTTON_HASHES
from clashroyalebuildabot.constants.screenshot import (
    ELIXIR_NUMBER_BOX,
    LOBBY_BATTLE_BOX,
    RESULTS_CENTRE_OK_BOX,
    RESULTS_OK_BOX,
    RESULTS_PLAY_AGAIN_BOX,
    TIMER_BOX,
)
from clashroyalebuildabot.detectors import (
    digit_model,
    elixir_reader,
    timer_reader,
)
from clashroyalebuildabot.game import ScreenName
from clashroyalebuildabot.utils.image import Box, crop
from clashroyalebuildabot.utils.thumbnail import from_hex, thumbnail

THUMBNAIL_SIZE = (16, 6)
# How sure of the time the timer model must be to call it a battle. On
# battle frames it's 0.99 or more; on menus it reads nothing.
BATTLE_TIMER_CONFIDENCE = 0.95


def screen_thumbnail(
    image: np.ndarray, box: Box, size: tuple[int, int] = THUMBNAIL_SIZE
) -> np.ndarray:
    """A box of the frame as colour pixels, 16x6 unless ``size`` is given."""
    return thumbnail(crop(image, box), size)


def _differs(a: np.ndarray, reference: np.ndarray) -> float:
    """Mean difference per colour channel, out of 255."""
    return float(np.mean(np.abs(a.astype(np.float32) - reference)))


class ScreenDetector:
    def __init__(self, threshold: float = 20) -> None:
        # On real frames a button matches its thumbnail within 5, and
        # anything else differs by 38 or more.
        self.threshold = threshold
        self.references = {
            name: from_hex(value, THUMBNAIL_SIZE)
            for name, value in BUTTON_HASHES.items()
        }
        self.timer = digit_model.load(
            timer_reader.MODEL_PATH, timer_reader.CHARS
        )
        self.elixir = digit_model.load(elixir_reader.MODEL_PATH)

    def in_battle(self, image: np.ndarray) -> bool:
        """The timer shows a time, read for sure, and the elixir bar is
        there."""
        ((text, confidence),) = self.timer.read_scored(
            [crop(image, TIMER_BOX)]
        )
        parsed = timer_reader.parse(text)
        if ScreenDetector._debug_counter % 10 == 0:
            logger.debug(
                f"in_battle: timer='{text}' conf={confidence:.3f} "
                f"parsed={parsed} shape={image.shape}"
            )
        timer_ok = parsed is not None and confidence >= BATTLE_TIMER_CONFIDENCE
        (number,) = self.elixir.read([crop(image, ELIXIR_NUMBER_BOX)])
        bar = elixir_reader.bar_shows(image)
        if ScreenDetector._debug_counter % 10 == 0:
            logger.debug(
                f"in_battle: timer_ok={timer_ok} "
                f"elixir_number={number} bar_shows={bar}"
            )
        if timer_ok:
            return number is not None or bar
        # Timer layout differs on some clients; the elixir number over the
        # pink bar is specific enough to call a battle on its own.
        return number is not None and bar

    _debug_counter: int = 0

    def _shows(self, image: np.ndarray, button: str, box: Box) -> bool:
        diff = _differs(screen_thumbnail(image, box), self.references[button])
        return diff < self.threshold

    def run(self, image: np.ndarray) -> ScreenName:
        if self.in_battle(image):
            return ScreenName.IN_GAME

        battle_diff = _differs(
            screen_thumbnail(image, LOBBY_BATTLE_BOX),
            self.references["battle"],
        )
        ScreenDetector._debug_counter += 1
        if ScreenDetector._debug_counter % 10 == 1:
            ok_diff = _differs(
                screen_thumbnail(image, RESULTS_OK_BOX),
                self.references["ok"],
            )
            logger.debug(
                f"Screen diffs: battle={battle_diff:.1f} "
                f"ok={ok_diff:.1f} (threshold={self.threshold}) "
                f"frame_shape={image.shape}"
            )
            if battle_diff > self.threshold:
                from clashroyalebuildabot.utils.thumbnail import to_hex
                thumb = screen_thumbnail(image, LOBBY_BATTLE_BOX)
                logger.debug(f"Battle thumb hex: {to_hex(thumb)[:80]}...")

        if battle_diff < self.threshold:
            return ScreenName.LOBBY
        if self._shows(image, "ok", RESULTS_OK_BOX) and self._shows(
            image, "play_again", RESULTS_PLAY_AGAIN_BOX
        ):
            return ScreenName.END_OF_GAME
        if self._shows(image, "ok", RESULTS_CENTRE_OK_BOX):
            return ScreenName.BYPASS_END_OF_GAME
        if ScreenDetector._debug_counter % 20 == 1:
            self._scan_offsets(image)
        return ScreenName.UNKNOWN

    def _scan_offsets(self, image: np.ndarray) -> None:
        """Debug: find where the timer and elixir number actually are."""
        import cv2

        cv2.imwrite(
            "debug_unknown_frame.png", cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
        )
        h, w = image.shape[:2]

        def shifted(box, dx, dy):
            l, t, r, b = box
            if l + dx < 0 or t + dy < 0 or r + dx > w or b + dy > h:
                return None
            return (l + dx, t + dy, r + dx, b + dy)

        timer_hits = []
        for dy in range(-40, 41, 2):
            for dx in range(-40, 1, 4):
                box = shifted(TIMER_BOX, dx, dy)
                if box is None:
                    continue
                ((text, conf),) = self.timer.read_scored([crop(image, box)])
                if timer_reader.parse(text) is not None and conf >= 0.95:
                    timer_hits.append((conf, dx, dy, text))
        elixir_hits = []
        for dy in range(-40, 41, 2):
            for dx in range(-40, 41, 4):
                box = shifted(ELIXIR_NUMBER_BOX, dx, dy)
                if box is None:
                    continue
                ((text, conf),) = self.elixir.read_scored([crop(image, box)])
                if text and conf >= 0.95:
                    elixir_hits.append((conf, dx, dy, text))
        bar = elixir_reader.bar_shows(image)
        logger.info(
            f"SCAN timer: {len(timer_hits)} hits "
            f"dys={sorted({h[2] for h in timer_hits})} "
            f"dxs={sorted({h[1] for h in timer_hits})} "
            f"best={max(timer_hits) if timer_hits else None}"
        )
        logger.info(
            f"SCAN elixir: {len(elixir_hits)} hits "
            f"dys={sorted({h[2] for h in elixir_hits})} "
            f"dxs={sorted({h[1] for h in elixir_hits})} "
            f"best={max(elixir_hits) if elixir_hits else None} bar={bar}"
        )
