"""Motor tático agressivo: pressão constante, defesa reativa,
finalização de torre com feitiço, e nunca vaza elixir.

Substitui o ScoringPolicy por-ação com um cérebro centralizado que
avalia o estado completo da partida antes de decidir a jogada.
"""

from collections.abc import Sequence

from loguru import logger

from clashroyalebuildabot.actions.generic.action import Action
from clashroyalebuildabot.bot.plays import Play, affordable_hand, tiles_for
from clashroyalebuildabot.game.cards import Card
from clashroyalebuildabot.game.state import State
from clashroyalebuildabot.game.units import UnitCategory

# ── Classificação de cartas por nome ────────────────────────────────
TANKS = frozenset({
    "giant", "golem", "pekka", "mega_knight", "electro_giant",
    "lava_hound", "giant_skeleton", "royal_giant", "goblin_giant",
    "rune_giant",
})
MINI_TANKS = frozenset({
    "knight", "valkyrie", "minipekka", "dark_prince", "prince",
    "bandit", "lumberjack", "battle_ram", "golden_knight",
    "mighty_miner", "ice_golem", "battle_healer", "monk",
    "skeleton_king", "bowler", "executioner", "cannon_cart",
})
WIN_CONDITIONS = frozenset({
    "hog_rider", "ram_rider", "wall_breakers", "goblin_barrel",
    "miner", "goblin_drill", "royal_hogs", "balloon",
    "skeleton_barrel", "three_musketeers",
})
RANGED_SUPPORT = frozenset({
    "archers", "musketeer", "witch", "wizard", "electro_wizard",
    "magic_archer", "firecracker", "dart_goblin", "flying_machine",
    "ice_wizard", "hunter", "mother_witch", "princess",
    "night_witch", "baby_dragon", "minions", "mega_minion",
    "inferno_dragon", "skeleton_dragons",
})
SWARM = frozenset({
    "skeleton_army", "goblin_gang", "minion_horde", "barbarians",
    "rascals", "royal_recruits", "elite_barbarians", "guards",
    "goblins", "spear_goblins", "skeletons", "bats",
})
SMALL_SPELLS = frozenset({
    "zap", "arrows", "the_log", "giant_snowball", "barbarian_barrel",
})
BIG_SPELLS = frozenset({
    "fireball", "poison", "lightning", "rocket", "earthquake",
})
BUILDINGS = frozenset({
    "cannon", "tesla", "inferno_tower", "bomb_tower", "mortar",
    "x_bow", "elixir_collector", "goblin_hut", "furnace",
    "barbarian_hut", "tombstone", "goblin_cage",
})

# ── Posições táticas (coordenadas de tile) ──────────────────────────
LEFT_BRIDGE = (3, 14)
RIGHT_BRIDGE = (14, 14)
LEFT_DEFENSE = (8, 9)
RIGHT_DEFENSE = (9, 9)
# Torre da princesa inimiga (centro)
LEFT_PRINCESS_TARGET = (3, 25)
RIGHT_PRINCESS_TARGET = (14, 25)

# Dano estimado por feitiço (nível de torneio, referência)
SPELL_DAMAGE = {
    "fireball": 572, "poison": 600, "lightning": 877, "rocket": 1232,
    "earthquake": 164, "zap": 169, "arrows": 303, "the_log": 240,
    "giant_snowball": 159, "barbarian_barrel": 198,
}


def _card_role(card: Card) -> str:
    name = card.name
    if name in TANKS:
        return "tank"
    if name in MINI_TANKS:
        return "mini_tank"
    if name in WIN_CONDITIONS:
        return "win_con"
    if name in RANGED_SUPPORT:
        return "support"
    if name in SWARM:
        return "swarm"
    if name in SMALL_SPELLS:
        return "small_spell"
    if name in BIG_SPELLS:
        return "big_spell"
    if name in BUILDINGS:
        return "building"
    if card.target_anywhere:
        return "spell"
    for unit in card.units:
        if unit.category == UnitCategory.BUILDING:
            return "building"
    return "support"


def _weaker_lane(state: State) -> str:
    left = state.towers.left_enemy_princess.hp
    right = state.towers.right_enemy_princess.hp
    if left == 0 and right == 0:
        return "left"
    if left == 0:
        return "right"
    if right == 0:
        return "left"
    return "left" if left <= right else "right"


def _threat_on_our_side(
    state: State,
) -> tuple[int, str]:
    left = sum(
        1
        for d in state.enemies
        if d.position.tile_y <= 14 and d.position.tile_x < 9
    )
    right = sum(
        1
        for d in state.enemies
        if d.position.tile_y <= 14 and d.position.tile_x >= 9
    )
    total = left + right
    side = "left" if left >= right else "right"
    return total, side


def _allies_pushing(state: State) -> tuple[bool, str]:
    left = sum(
        1 for d in state.allies if d.position.tile_y >= 15 and d.position.tile_x < 9
    )
    right = sum(
        1 for d in state.allies if d.position.tile_y >= 15 and d.position.tile_x >= 9
    )
    if left > 0 or right > 0:
        return True, "left" if left >= right else "right"
    return False, "left"


def _pick_tile(
    card: Card, state: State, tx: int, ty: int
) -> tuple[int, int] | None:
    if [tx, ty] in tiles_for(card, state):
        return (tx, ty)
    return None


def _nearest_valid(
    card: Card, state: State, tx: int, ty: int
) -> tuple[int, int] | None:
    valid = tiles_for(card, state)
    if not valid:
        return None
    best = None
    best_dist = float("inf")
    for vx, vy in valid:
        d = abs(vx - tx) + abs(vy - ty)
        if d < best_dist:
            best_dist = d
            best = (vx, vy)
    return best


def _pick_or_nearest(
    card: Card, state: State, tx: int, ty: int
) -> tuple[int, int] | None:
    return _pick_tile(card, state, tx, ty) or _nearest_valid(
        card, state, tx, ty
    )


type HandMap = dict[int, tuple[Card, str]]


class AggressivePolicy:
    """Cérebro agressivo que opera sobre o estado completo da partida.

    Prioridades (da mais alta para a mais baixa):
      1. Defesa quando há ameaça pesada no nosso lado
      2. Anti-vazamento quando elixir = 10
      3. Suporte a push aliado já em andamento
      4. Finalização de torre com feitiço
      5. Início de push com tanque pelo fundo
      6. Pressão na ponte com win conditions
      7. Defesa leve para ameaças isoladas
    """

    def __init__(self, actions: Sequence[type[Action]] | None = None) -> None:
        pass

    def choose(self, state: State) -> Play | None:
        hand = affordable_hand(state)
        if not hand:
            return None

        cards: HandMap = {i: (card, _card_role(card)) for i, card in hand}
        threat_count, threat_side = _threat_on_our_side(state)
        pushing, push_side = _allies_pushing(state)
        lane = _weaker_lane(state)

        if threat_count >= 2:
            play = self._defend(cards, state, threat_side)
            if play:
                return play

        if state.elixir >= 10:
            play = self._anti_leak(cards, state, lane)
            if play:
                return play

        if pushing:
            play = self._support_push(cards, state, push_side)
            if play:
                return play

        play = self._spell_finish(cards, state)
        if play:
            return play

        if state.elixir >= 7:
            play = self._start_push(cards, state, lane)
            if play:
                return play

        if state.elixir >= 6 and threat_count == 0:
            play = self._bridge_pressure(cards, state, lane)
            if play:
                return play

        if threat_count == 1:
            play = self._defend(cards, state, threat_side)
            if play:
                return play

        return None

    # ── Defesa ──────────────────────────────────────────────────────

    def _defend(
        self, cards: HandMap, state: State, threat_side: str
    ) -> Play | None:
        dx, dy = LEFT_DEFENSE if threat_side == "left" else RIGHT_DEFENSE

        for i, (card, role) in cards.items():
            if role == "building":
                tile = _pick_or_nearest(card, state, dx, dy)
                if tile:
                    logger.debug(f"Defesa com {card.name} em {tile}")
                    return Play(i, *tile)

        for pref in ("swarm", "mini_tank", "support"):
            for i, (card, role) in cards.items():
                if role == pref:
                    tile = _pick_or_nearest(card, state, dx, dy)
                    if tile:
                        logger.debug(f"Defesa com {card.name} em {tile}")
                        return Play(i, *tile)

        for i, (card, role) in cards.items():
            if role == "small_spell":
                for det in state.enemies:
                    if det.position.tile_y <= 14:
                        tile = _pick_tile(
                            card,
                            state,
                            det.position.tile_x,
                            det.position.tile_y,
                        )
                        if tile:
                            return Play(i, *tile)
        return None

    # ── Anti-vazamento (elixir = 10) ────────────────────────────────

    def _anti_leak(
        self, cards: HandMap, state: State, lane: str
    ) -> Play | None:
        play = self._start_push(cards, state, lane)
        if play:
            return play
        play = self._bridge_pressure(cards, state, lane)
        if play:
            return play
        cheapest_i, (cheapest_card, _) = min(
            cards.items(), key=lambda x: x[1][0].cost
        )
        bx, by = LEFT_BRIDGE if lane == "left" else RIGHT_BRIDGE
        tile = _pick_or_nearest(cheapest_card, state, bx, by)
        if tile:
            return Play(cheapest_i, *tile)
        return None

    # ── Início de push (tanque pelo fundo) ──────────────────────────

    def _start_push(
        self, cards: HandMap, state: State, lane: str
    ) -> Play | None:
        for i, (card, role) in cards.items():
            if role == "tank":
                tx = 7 if lane == "left" else 10
                ty = 5
                tile = _pick_or_nearest(card, state, tx, ty)
                if tile:
                    logger.debug(
                        f"Iniciando push com {card.name} em {tile}"
                    )
                    return Play(i, *tile)
        return None

    # ── Suporte a push aliado ───────────────────────────────────────

    def _support_push(
        self, cards: HandMap, state: State, push_side: str
    ) -> Play | None:
        bx = 4 if push_side == "left" else 13
        by = 10

        for pref in ("support", "swarm", "mini_tank"):
            for i, (card, role) in cards.items():
                if role == pref:
                    tile = _pick_or_nearest(card, state, bx, by)
                    if tile:
                        logger.debug(
                            f"Suporte de push com {card.name} em {tile}"
                        )
                        return Play(i, *tile)
        return None

    # ── Pressão na ponte ────────────────────────────────────────────

    def _bridge_pressure(
        self, cards: HandMap, state: State, lane: str
    ) -> Play | None:
        bx, by = LEFT_BRIDGE if lane == "left" else RIGHT_BRIDGE

        for i, (card, role) in cards.items():
            if role == "win_con":
                if card.target_anywhere:
                    tx = 3 if lane == "left" else 14
                    ty = 25
                    tile = _pick_or_nearest(card, state, tx, ty)
                else:
                    tile = _pick_or_nearest(card, state, bx, by)
                if tile:
                    logger.debug(
                        f"Pressão na ponte com {card.name} em {tile}"
                    )
                    return Play(i, *tile)

        for i, (card, role) in cards.items():
            if role == "mini_tank":
                tile = _pick_or_nearest(card, state, bx, by)
                if tile:
                    logger.debug(
                        f"Pressão na ponte com {card.name} em {tile}"
                    )
                    return Play(i, *tile)
        return None

    # ── Finalização de torre com feitiço ────────────────────────────

    def _spell_finish(
        self, cards: HandMap, state: State
    ) -> Play | None:
        left_hp = state.towers.left_enemy_princess.hp
        right_hp = state.towers.right_enemy_princess.hp

        for i, (card, role) in cards.items():
            if role not in ("big_spell", "small_spell"):
                continue
            dmg = SPELL_DAMAGE.get(card.name, card.cost * 80)

            if 0 < left_hp <= dmg:
                tile = _pick_or_nearest(card, state, *LEFT_PRINCESS_TARGET)
                if tile:
                    logger.debug(
                        f"Finalizando torre esquerda com {card.name}"
                    )
                    return Play(i, *tile)

            if 0 < right_hp <= dmg:
                tile = _pick_or_nearest(card, state, *RIGHT_PRINCESS_TARGET)
                if tile:
                    logger.debug(
                        f"Finalizando torre direita com {card.name}"
                    )
                    return Play(i, *tile)
        return None
