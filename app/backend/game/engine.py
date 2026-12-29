from __future__ import annotations

import copy
import random
import secrets
from typing import Any, Literal

from .cards import CARD_DEFINITIONS, CARD_NAMES, CARDS, card_public

PLAYERS = ("player", "ai")
FACTION_PILES = {"royal": "royal_deck", "monster": "monster_deck"}
ACTION_EVENTS_KEY = "_action_events"
FIELD_LIMIT = 5
Difficulty = Literal["easy", "hard"]


class GameError(ValueError):
    def __init__(self, message: str, *, code: str = "illegal_action", details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


def _other(player: str) -> str:
    return "ai" if player == "player" else "player"


def _difficulty(state: dict) -> Difficulty:
    """旧对局没有难度字段时维持当前的困难电脑行为。"""
    return "easy" if state.get("difficulty") == "easy" else "hard"


def _rng(state: dict) -> random.Random:
    return random.Random(f"{state['seed']}:{state['version']}:{len(state['log'])}")


def _make_cards() -> list[dict]:
    cards: list[dict] = []
    for definition in CARD_DEFINITIONS:
        for copy_index in range(definition.copies):
            cards.append({"uid": f"{definition.key}-{copy_index + 1}", "key": definition.key, "tapped": False})
    return cards


def _log(state: dict, message: str, tone: str = "neutral") -> None:
    next_id = max((int(entry.get("id", 0)) for entry in state["log"]), default=0) + 1
    state["log"].append({"id": next_id, "message": message, "tone": tone})
    state["log"] = state["log"][-30:]


def _masked_card(card: dict) -> dict:
    definition = CARDS[card["key"]]
    return {"uid": card["uid"], "hidden": True, "source": definition.faction}


def _ai_remember_player_card(state: dict, card: dict) -> None:
    """记录电脑通过公开区域或卡牌效果确认过的玩家手牌。"""
    known = state["ai_memory"].setdefault("known_player_hand", [])
    if card["uid"] not in known:
        known.append(card["uid"])


def _event(
    state: dict,
    event_type: str,
    actor: str,
    message: str,
    *,
    source: str | None = None,
    card: dict | None = None,
    amount: int | None = None,
    starter: str | None = None,
    phase: str | None = None,
    field_slot: int | None = None,
    source_owner: str | None = None,
    destination: str | None = None,
    source_zone: str | None = None,
    destination_zone: str | None = None,
    destination_owner: str | None = None,
    hidden_card: dict | None = None,
    replacement_card: dict | None = None,
    revealed_cards: list[dict] | None = None,
    tapped: bool | None = None,
    title: str | None = None,
    skippable: bool = True,
) -> None:
    events = state.get(ACTION_EVENTS_KEY)
    if events is None:
        return
    event: dict[str, Any] = {
        "id": len(events) + 1,
        "type": event_type,
        "actor": actor,
        "message": message,
        "skippable": skippable,
        "action_points": state.get("action_points", 0),
        "turn_number": state.get("turn_number", 1),
        "coins": copy.deepcopy(state.get("coins", {"player": 0, "ai": 0})),
    }
    if source is not None:
        event["source"] = source
    if card is not None:
        event["card"] = card_public(card)
    if amount is not None:
        event["amount"] = amount
    if starter is not None:
        event["starter"] = starter
    if phase is not None:
        event["phase"] = phase
    if field_slot is not None:
        event["field_slot"] = field_slot
    if source_owner is not None:
        event["source_owner"] = source_owner
    if destination is not None:
        event["destination"] = destination
    if source_zone is not None:
        event["source_zone"] = source_zone
    if destination_zone is not None:
        event["destination_zone"] = destination_zone
    if destination_owner is not None:
        event["destination_owner"] = destination_owner
    if hidden_card is not None:
        event["hidden_card"] = copy.deepcopy(hidden_card)
    if replacement_card is not None:
        event["replacement_card"] = card_public(replacement_card)
    if revealed_cards is not None:
        event["revealed_cards"] = [card_public(revealed_card) for revealed_card in revealed_cards]
    if tapped is not None:
        event["tapped"] = tapped
    if title is not None:
        event["title"] = title
    events.append(event)


def _move_event(
    state: dict,
    actor: str,
    card: dict,
    message: str,
    *,
    source_zone: str,
    destination_zone: str,
    source_owner: str | None = None,
    destination_owner: str | None = None,
    field_slot: int | None = None,
) -> None:
    if (
        destination_zone == "hand"
        and destination_owner == "player"
        and (
            source_owner == "ai"
            or source_zone
            in {
                "field",
                "tavern_faceup",
                "royal_discard",
                "monster_discard",
                "resolution",
            }
        )
    ):
        _ai_remember_player_card(state, card)
    _event(
        state,
        "move",
        actor,
        message,
        card=card,
        hidden_card=_masked_card(card) if destination_zone == "hand" and destination_owner == "ai" else None,
        source_zone=source_zone,
        destination_zone=destination_zone,
        source_owner=source_owner,
        destination_owner=destination_owner,
        field_slot=field_slot,
    )


def _opponent_action_notice(state: dict, card: dict, message: str) -> None:
    _event(
        state,
        "notice",
        "ai",
        message,
        card=card,
        title="对方行动",
        skippable=False,
    )


def take_action_events(state: dict) -> list[dict]:
    return state.pop(ACTION_EVENTS_KEY, [])


def _gain_coin(
    state: dict,
    player: str,
    amount: int = 1,
    reason: str = "卡牌效果",
    *,
    source_card: dict | None = None,
) -> None:
    if state["status"] != "playing":
        return
    state["coins"][player] += amount
    who = "你" if player == "player" else "电脑"
    message = f"{who}因{reason}获得 {amount} 枚金币"
    _log(state, message, "royal" if player == "player" else "monster")
    _event(state, "coin", player, message, amount=amount, card=source_card)
    if state["coins"][player] >= 5:
        _finish(state, player, "获得第 5 枚金币")


def _finish(state: dict, winner: str | None, reason: str) -> None:
    state["status"] = "finished"
    state["winner"] = winner
    state["result_reason"] = reason
    state["pending"] = None
    text = "平局" if winner is None else ("你获胜" if winner == "player" else "电脑获胜")
    _log(state, f"对局结束：{text}（{reason}）", "gold")


def _check_decks_finished(state: dict) -> None:
    if state["status"] != "playing":
        return
    if not state["royal_deck"] and not state["monster_deck"] and not state["tavern_deck"]:
        player_coins = state["coins"]["player"]
        ai_coins = state["coins"]["ai"]
        winner = "player" if player_coins > ai_coins else "ai" if ai_coins > player_coins else None
        _finish(state, winner, "皇室、魔物与酒馆牌库均已耗尽")


def _draw_card(state: dict, player: str, source: str) -> dict:
    if source == "royal":
        pile = state["royal_deck"]
    elif source == "monster":
        pile = state["monster_deck"]
    elif source.startswith("tavern:"):
        try:
            index = int(source.split(":", 1)[1])
            card = state["tavern_faceup"].pop(index)
        except (ValueError, IndexError):
            raise GameError("这张酒馆牌已不可用")
        state["hands"][player].append(card)
        if player == "player":
            _ai_remember_player_card(state, card)
        replacement = None
        if state["tavern_deck"]:
            replacement = state["tavern_deck"].pop()
            state["tavern_faceup"].insert(index, replacement)
        message = f"{'你' if player == 'player' else '电脑'}从酒馆取得 1 张公开牌"
        _log(state, message)
        _event(
            state,
            "draw",
            player,
            message,
            source=source,
            card=card,
            hidden_card=_masked_card(card) if player == "ai" else None,
            replacement_card=replacement,
            source_zone="tavern_faceup",
            destination_zone="hand",
            destination_owner=player,
        )
        _check_decks_finished(state)
        return card
    else:
        raise GameError("未知抽牌来源")
    if not pile:
        raise GameError("该牌库已经抽空")
    card = pile.pop()
    state["hands"][player].append(card)
    message = f"{'你' if player == 'player' else '电脑'}从{'皇室' if source == 'royal' else '魔物'}牌库抽了 1 张牌"
    _log(state, message)
    _event(
        state,
        "draw",
        player,
        message,
        source=source,
        card=card if player == "player" else None,
        hidden_card=_masked_card(card) if player == "ai" else None,
        source_zone=f"{source}_deck",
        destination_zone="hand",
        destination_owner=player,
    )
    _check_decks_finished(state)
    return card


def _draw_available(state: dict, player: str, preferred: str = "royal") -> dict | None:
    sources = [preferred, "monster" if preferred == "royal" else "royal"]
    sources += [f"tavern:{i}" for i in range(len(state["tavern_faceup"]))]
    for source in sources:
        try:
            return _draw_card(state, player, source)
        except GameError:
            continue
    return None


def _discard(state: dict, card: dict) -> None:
    faction = CARDS[card["key"]].faction
    card["tapped"] = False
    state[f"{faction}_discard"].append(card)


def _place_field(state: dict, player: str, card: dict) -> None:
    if len(state["fields"][player]) >= FIELD_LIMIT:
        raise GameError("场上区已满，不能再放置卡牌", details={"field_limit": FIELD_LIMIT})
    card["tapped"] = False
    state["fields"][player].append(card)


def _has_field_space(state: dict, player: str, required: int = 1) -> bool:
    return len(state["fields"][player]) + required <= FIELD_LIMIT


def _find_and_pop(cards: list[dict], uid: str) -> dict:
    for index, card in enumerate(cards):
        if card["uid"] == uid:
            return cards.pop(index)
    raise GameError("未找到指定卡牌")


def _same_mark(cards: list[dict]) -> bool:
    if len(cards) != 2:
        return False
    left, right = (CARDS[card["key"]] for card in cards)
    return (left.level is not None and left.level == right.level) or bool(set(left.crests).intersection(right.crests))


def _has_hero_sword_option(state: dict, player: str) -> bool:
    opponent = _other(player)
    return bool(
        state["fields"][opponent]
        and any(card["key"] == "holy_sword" and not card.get("tapped") for card in state["fields"][player])
    )


def _has_legal_target(state: dict, player: str, key: str, params: dict | None = None) -> bool:
    params = params or {}
    opponent = _other(player)
    if key == "mage":
        return True
    if key in {"hero4", "hero5", "hero_crest"}:
        if params.get("use_holy_sword"):
            return _has_hero_sword_option(state, player)
        normal_target = _has_field_space(state, opponent) and any(
            CARDS[c["key"]].faction != "royal" for c in state["hands"][opponent]
        )
        return normal_target or (not params and _has_hero_sword_option(state, player))
    if key == "goblin":
        return state["coins"][opponent] > state["coins"][player]
    if key == "dragonfire":
        return bool(state["fields"][opponent])
    if key in {"bat", "witch"}:
        return bool(state["hands"][opponent] or state["fields"][opponent])
    return True


def _card_can_play(
    state: dict,
    player: str,
    card: dict,
    params: dict | None = None,
    *,
    ignore_action_points: bool = False,
) -> bool:
    definition = CARDS[card["key"]]
    if definition.kind == "trigger":
        return False
    if not _has_field_space(state, player):
        return False
    if card["key"] == "blacksmith" and (
        len(state["hands"][player]) < 3 or not _has_field_space(state, player, 2)
    ):
        return False
    if card["key"] == "skeleton" and state["monster_discard"] and not _has_field_space(state, player):
        return False
    if definition.kind == "attack" and not _has_legal_target(state, player, card["key"], params):
        return False
    return ignore_action_points or state["action_points"] > 0 or card["key"] == "princess"


def _monk_card_can_play(state: dict, player: str, monk_uid: str, card: dict) -> bool:
    """按僧侣结算时的手牌状态判断弃牌是否能免费打出。"""

    simulated = dict(state)
    simulated["hands"] = dict(state["hands"])
    simulated["hands"][player] = [
        item for item in state["hands"][player] if item["uid"] != monk_uid
    ] + [card]
    return _card_can_play(simulated, player, card, ignore_action_points=True)


def _ai_attack_damage(state: dict, attacker: str, attack_card: dict, effect: dict) -> int:
    """从电脑被攻击方视角，估算不使用卫兵的损失。"""
    defender = _other(attacker)
    key = attack_card["key"]
    params = effect.get("params", {}) if effect else {}
    if key in {"hero4", "hero5", "hero_crest"}:
        if params.get("use_holy_sword"):
            target_uid = params.get("field_target_uid")
            target = next((card for card in state["fields"][defender] if card["uid"] == target_uid), None)
            if target is None:
                return 0
            hero_level = CARDS[key].level
            target_level = CARDS[target["key"]].level
            coin_bonus = 55 if hero_level is not None and target_level is not None and hero_level > target_level else 0
            return _ai_threat_value(state, target) + coin_bonus
        target_uid = params.get("target_uid")
        target = next((card for card in state["hands"][defender] if card["uid"] == target_uid), None)
        return _ai_hero_target_value(attack_card, target) if target else 40
    if key == "mage":
        number = int(params.get("number") or 0)
        matches = [card for card in state["hands"][defender] if CARDS[card["key"]].level == number]
        return 50 if not matches else 25
    if key == "witch":
        card_name = params.get("card_name")
        for zone in (state["hands"][defender], state["fields"][defender]):
            for card in zone:
                if CARDS[card["key"]].name == card_name:
                    return _ai_threat_value(state, card) + 45
        return 0
    if key == "goblin":
        return 100 if state["coins"][defender] > state["coins"][attacker] else 0
    if key == "dragonfire":
        target_uid = params.get("target_uid")
        target = next((card for card in state["fields"][defender] if card["uid"] == target_uid), None)
        if target is None:
            return 0
        return _ai_threat_value(state, target) + (60 if CARDS[target["key"]].level is not None else 25)
    if key == "bat":
        return sum(_ai_threat_value(state, card) for card in state["fields"][defender]) // 2 + 15
    return 30


def _ai_should_use_guard(state: dict, attacker: str, attack_card: dict, effect: dict) -> bool:
    """电脑只在本次攻击的损失高于保留卫兵的价值时抵消。"""
    damage = _ai_attack_damage(state, attacker, attack_card, effect)
    reserve_value = 40
    protected = sum(
        _ai_threat_value(state, card)
        for card in state["fields"]["ai"]
        if CARDS[card["key"]].persistent
    )
    reserve_value += protected // 3
    if attacker == "player" and state["coins"]["player"] == 4:
        can_win = attack_card["key"] == "goblin" or (
            attack_card["key"] == "mage" and damage >= 45
        ) or (
            attack_card["key"] in {"hero4", "hero5", "hero_crest", "dragonfire"}
            and damage >= 100
        )
        if can_win:
            return True
    return damage >= reserve_value


def _trigger_guard(state: dict, attacker: str, attack_card: dict, effect: dict) -> bool:
    defender = _other(attacker)
    guards = [c for c in state["hands"][defender] if c["key"] == "guard"]
    if not guards or not _has_field_space(state, attacker):
        return False
    if defender == "ai":
        if _difficulty(state) == "hard" and not _ai_should_use_guard(state, attacker, attack_card, effect):
            return False
        guard = _find_and_pop(state["hands"][defender], guards[0]["uid"])
        message = "电脑使用卫兵，使你的攻击无效"
        _log(state, message, "monster")
        _event(state, "trigger", defender, message, card=guard)
        _discard(state, guard)
        guard_destination = f"{CARDS[guard['key']].faction}_discard"
        _event(
            state,
            "discard",
            defender,
            "电脑将“卫兵”置入弃牌区",
            card=guard,
            source_owner=defender,
            destination=guard_destination,
            source_zone="hand",
            destination_zone=guard_destination,
        )
        attack_card.pop("_visual_slot", None)
        field_slot = len(state["fields"][attacker])
        _place_field(state, attacker, attack_card)
        _move_event(
            state,
            defender,
            attack_card,
            f"攻击无效，‘{CARDS[attack_card['key']].name}’留在你的场上",
            source_zone="resolution",
            destination_zone="field",
            destination_owner=attacker,
            field_slot=field_slot,
        )
        _draw_available(state, defender, "royal")
        attack_card["_settled"] = True
        return True
    state["pending"] = {
        "type": "guard_trigger",
        "prompt": "电脑发动攻击，是否使用卫兵？",
        "guard_uid": guards[0]["uid"],
        "attack_card": attack_card,
        "attacker": attacker,
        "effect": effect,
        "options": [{"value": "use", "label": "使用卫兵"}, {"value": "pass", "label": "放弃"}],
    }
    return True


def _resolve_attack_effect(state: dict, player: str, card: dict, effect: dict) -> None:
    opponent = _other(player)
    key = card["key"]
    params = effect.get("params", {})
    if key == "mage":
        number = int(params.get("number", 0))
        if number not in {1, 2, 3, 4}:
            raise GameError("法师需要宣言 1 到 4", details={"required": "number"})
        matches = [c for c in state["hands"][opponent] if CARDS[c["key"]].level == number]
        if matches:
            can_place = _has_field_space(state, opponent)
            if opponent == "player" and can_place:
                state["pending"] = {
                    "type": "mage_pick",
                    "prompt": f"电脑的法师宣言 Lv.{number}，请选择放置 1 张对应等级手牌，或放弃并让电脑获得 1 枚金币。",
                    "attack_card": card,
                    "attacker": player,
                    "number": number,
                    "matches": [candidate["uid"] for candidate in matches],
                    "options": [
                        {"value": "place", "label": f"放置 1 张 Lv.{number} 手牌"},
                        {"value": "pass", "label": "放弃，电脑获得 1 枚金币"},
                    ],
                }
                return
            if not can_place:
                if player == "ai":
                    _opponent_action_notice(
                        state,
                        card,
                        f"电脑使用「法师」宣言了 Lv.{number}。你有该等级手牌，但场上已满，电脑获得 1 枚金币。",
                    )
                _gain_coin(state, player, 1, "法师（被攻击方场上已满）", source_card=card)
                return

            chosen = matches[0] if _difficulty(state) == "easy" else min(matches, key=_ai_card_value)
            if _difficulty(state) == "hard":
                pass_cost = 60 + (40 if state["coins"]["ai"] >= 3 else 0)
                if state["coins"]["ai"] == 4:
                    pass_cost = 200
                if _ai_card_value(chosen) > pass_cost:
                    _event(
                        state,
                        "notice",
                        player,
                        f"宣言 Lv.{number} 命中，但电脑选择放弃放置。",
                        card=card,
                    )
                    _gain_coin(state, player, 1, "法师（电脑放弃放置）", source_card=card)
                    return
            chosen = _find_and_pop(state["hands"][opponent], chosen["uid"])
            field_slot = len(state["fields"][opponent])
            _place_field(state, opponent, chosen)
            _move_event(
                state,
                player,
                chosen,
                f"{'你' if opponent == 'player' else '电脑'}将“{CARDS[chosen['key']].name}”从手牌放置到场上",
                source_zone="hand",
                destination_zone="field",
                source_owner=opponent,
                destination_owner=opponent,
                field_slot=field_slot,
            )
            _log(state, f"电脑放置了 1 张 Lv.{number} 手牌")
        else:
            if player == "ai":
                _opponent_action_notice(
                    state,
                    card,
                    f"电脑使用「法师」宣言了 Lv.{number}。你没有该等级手牌，电脑将获得 1 枚金币。",
                )
            _gain_coin(state, player, 1, "法师", source_card=card)
    elif key in {"hero4", "hero5", "hero_crest"}:
        sword = next((c for c in state["fields"][player] if c["key"] == "holy_sword" and not c.get("tapped")), None)
        if params.get("use_holy_sword"):
            if not sword:
                raise GameError("当前没有可发动的圣剑")
            field_target_uid = params.get("field_target_uid")
            field_targets = state["fields"][opponent]
            field_target = next((c for c in field_targets if c["uid"] == field_target_uid), None)
            if field_target is None:
                raise GameError("请选择对手场上的一张牌", details={"required": "field_target_uid"})
            sword["tapped"] = True
            _event(state, "tap", player, "圣剑横置并改变勇者效果", card=sword, tapped=True)
            field_slot = field_targets.index(field_target)
            field_target = _find_and_pop(field_targets, field_target["uid"])
            _event(
                state,
                "discard",
                player,
                f"“{CARDS[field_target['key']].name}”被置入弃牌区",
                card=field_target,
                field_slot=field_slot,
                source_owner=opponent,
                destination=f"{CARDS[field_target['key']].faction}_discard",
                source_zone="field",
                destination_zone=f"{CARDS[field_target['key']].faction}_discard",
            )
            _discard(state, field_target)
            played_level = CARDS[key].level
            target_level = CARDS[field_target["key"]].level
            if played_level is not None and target_level is not None and played_level > target_level:
                _gain_coin(state, player, 1, "圣剑", source_card=sword)
            _log(state, "圣剑改变了勇者的效果，丢弃对手场上 1 张牌", "royal")
            return
        eligible = [c for c in state["hands"][opponent] if CARDS[c["key"]].faction != "royal"]
        target_uid = params.get("target_uid")
        if not eligible:
            raise GameError("勇者没有合法目标")
        target = next((c for c in eligible if c["uid"] == target_uid), None)
        if target is None:
            if player == "ai":
                target = _rng(state).choice(eligible)
            else:
                raise GameError("请选择一张合法牌背", details={"required": "target_uid"})
        target = _find_and_pop(state["hands"][opponent], target["uid"])
        target_def = CARDS[target["key"]]
        field_slot = len(state["fields"][opponent])
        _place_field(state, opponent, target)
        _move_event(
            state,
            player,
            target,
            f"{'你' if opponent == 'player' else '电脑'}将“{target_def.name}”从手牌放置到场上",
            source_zone="hand",
            destination_zone="field",
            source_owner=opponent,
            destination_owner=opponent,
            field_slot=field_slot,
        )
        hero = CARDS[key]
        wins = (hero.level is not None and target_def.level is not None and hero.level > target_def.level) or (
            key == "hero_crest" and (target_def.level is not None or "monster" in target_def.crests)
        )
        if wins:
            _gain_coin(state, player, 1, "勇者", source_card=card)
    elif key == "bat":
        if player == "ai":
            state["ai_memory"]["known_player_hand"] = [c["uid"] for c in state["hands"]["player"]]
        else:
            _event(
                state,
                "notice",
                player,
                f"蝙蝠查看电脑当前的 {len(state['hands'][opponent])} 张手牌",
                title="查看电脑手牌",
                revealed_cards=state["hands"][opponent],
                skippable=False,
            )
        returned = state["fields"][opponent][:]
        state["fields"][opponent].clear()
        for field_slot, target in enumerate(returned):
            target["tapped"] = False
            state["hands"][opponent].append(target)
            _move_event(
                state,
                player,
                target,
                f"“{CARDS[target['key']].name}”从场上返回手牌",
                source_zone="field",
                destination_zone="hand",
                source_owner=opponent,
                destination_owner=opponent,
                field_slot=field_slot,
            )
        _log(state, f"蝙蝠查看手牌并令对手场上的 {len(returned)} 张牌回到手牌", "monster")
    elif key == "witch":
        card_name = params.get("card_name")
        if card_name not in CARD_NAMES:
            raise GameError("女巫需要宣言一个有效牌名", details={"required": "card_name", "options": CARD_NAMES})
        zones = (state["hands"][opponent], state["fields"][opponent])
        found = next(((zone, c) for zone in zones for c in zone if CARDS[c["key"]].name == card_name), None)
        if found:
            zone, target = found
            if player == "ai":
                location = "手牌" if zone is state["hands"][opponent] else "场上"
                _opponent_action_notice(
                    state,
                    card,
                    f"电脑使用「女巫」宣言了「{card_name}」。宣言命中你的{location}，电脑将取得其中 1 张。",
                )
            source_zone = "hand" if zone is state["hands"][opponent] else "field"
            field_slot = zone.index(target) if source_zone == "field" else None
            target = _find_and_pop(zone, target["uid"])
            state["hands"][player].append(target)
            _move_event(
                state,
                player,
                target,
                f"女巫取得“{CARDS[target['key']].name}”并加入手牌",
                source_zone=source_zone,
                destination_zone="hand",
                source_owner=opponent,
                destination_owner=player,
                field_slot=field_slot,
            )
            _log(state, f"女巫宣言“{card_name}”并取得 1 张牌", "monster")
        else:
            if player == "ai":
                _opponent_action_notice(
                    state,
                    card,
                    f"电脑使用「女巫」宣言了「{card_name}」。你的手牌和场上没有「{card_name}」，本次效果未命中。",
                )
            _log(state, f"女巫宣言“{card_name}”，但没有命中")
    elif key == "goblin":
        if state["coins"][opponent] <= state["coins"][player]:
            raise GameError("哥布林没有合法目标")
        state["coins"][opponent] -= 1
        _gain_coin(state, player, 1, "哥布林", source_card=card)
    elif key == "dragonfire":
        target_uid = params.get("target_uid")
        targets = state["fields"][opponent]
        target = next((c for c in targets if c["uid"] == target_uid), None)
        if target is None:
            if player == "ai" and targets:
                target = targets[0]
            else:
                raise GameError("龙炎需要选择对手场上的牌", details={"required": "target_uid"})
        field_slot = targets.index(target)
        target = _find_and_pop(targets, target["uid"])
        _event(
            state,
            "discard",
            player,
            f"“{CARDS[target['key']].name}”被置入弃牌区",
            card=target,
            field_slot=field_slot,
            source_owner=opponent,
            destination=f"{CARDS[target['key']].faction}_discard",
            source_zone="field",
            destination_zone=f"{CARDS[target['key']].faction}_discard",
        )
        _discard(state, target)
        if CARDS[target["key"]].level is not None:
            _gain_coin(state, player, 1, "龙炎", source_card=card)


def _resolve_effect(state: dict, player: str, card: dict, params: dict) -> None:
    key = card["key"]
    if key == "blacksmith":
        uids = params.get("card_uids") or []
        if len(uids) != 2 or len(set(uids)) != 2:
            raise GameError("铁匠需要选择 2 张手牌", details={"required": "card_uids", "count": 2})
        placed = [_find_and_pop(state["hands"][player], uid) for uid in uids]
        for target in placed:
            field_slot = len(state["fields"][player])
            _place_field(state, player, target)
            _move_event(
                state,
                player,
                target,
                f"铁匠将“{CARDS[target['key']].name}”从手牌放置到场上",
                source_zone="hand",
                destination_zone="field",
                source_owner=player,
                destination_owner=player,
                field_slot=field_slot,
            )
        if _same_mark(placed):
            _gain_coin(state, player, 1, "铁匠", source_card=card)
    elif key == "monk":
        options = [c for c in state["royal_discard"] if CARDS[c["key"]].level != 1]
        if options:
            uid = params.get("target_uid") or options[0]["uid"]
            target = next((c for c in options if c["uid"] == uid), None)
            if target is None:
                raise GameError("僧侣选择的弃牌无效")
            target = _find_and_pop(state["royal_discard"], target["uid"])
            state["hands"][player].append(target)
            if params.get("mode", "hand") == "play":
                _play_card(
                    state,
                    player,
                    target["uid"],
                    params.get("play_params") or {},
                    free=True,
                    source_zone="royal_discard",
                )
                _log(state, "僧侣从皇室弃牌区取回并免费打出 1 张牌", "royal")
            else:
                _move_event(
                    state,
                    player,
                    target,
                    f"僧侣将“{CARDS[target['key']].name}”从皇室弃牌区加入手牌",
                    source_zone="royal_discard",
                    destination_zone="hand",
                    destination_owner=player,
                )
                _log(state, "僧侣从皇室弃牌区取回 1 张牌", "royal")
    elif key == "skeleton":
        if state["monster_discard"]:
            uid = params.get("target_uid") or state["monster_discard"][0]["uid"]
            target = _find_and_pop(state["monster_discard"], uid)
            field_slot = len(state["fields"][player])
            _place_field(state, player, target)
            _move_event(
                state,
                player,
                target,
                f"白骨将“{CARDS[target['key']].name}”从魔物弃牌区放置到场上",
                source_zone="monster_discard",
                destination_zone="field",
                destination_owner=player,
                field_slot=field_slot,
            )
    elif key == "dragon_egg":
        source = params.get("source", "discard")
        if source == "discard":
            target = next((c for c in state["monster_discard"] if c["key"] == "dragonfire"), None)
            if target:
                target = _find_and_pop(state["monster_discard"], target["uid"])
                state["hands"][player].append(target)
                _move_event(
                    state,
                    player,
                    target,
                    "龙蛋从魔物弃牌区找到龙炎并加入手牌",
                    source_zone="monster_discard",
                    destination_zone="hand",
                    destination_owner=player,
                )
        elif source == "deck":
            target = next((c for c in state["monster_deck"] if c["key"] == "dragonfire"), None)
            if target:
                target = _find_and_pop(state["monster_deck"], target["uid"])
                state["hands"][player].append(target)
                _move_event(
                    state,
                    player,
                    target,
                    "龙蛋从魔物牌库找到龙炎并加入手牌",
                    source_zone="monster_deck",
                    destination_zone="hand",
                    destination_owner=player,
                )
                _rng(state).shuffle(state["monster_deck"])
                _log(state, "龙蛋从魔物牌库找到龙炎，并重新洗牌", "monster")
        else:
            raise GameError("龙蛋的搜索来源无效")
    elif CARDS[key].kind == "attack":
        effect = {"params": params}
        if _trigger_guard(state, player, card, effect):
            return
        _resolve_attack_effect(state, player, card, effect)


def _finish_played_card(state: dict, player: str, card: dict) -> None:
    field_slot = int(card.pop("_visual_slot", len(state["fields"][player])))
    if card.pop("_settled", False):
        return
    if state.get("pending") and state["pending"].get("attack_card", {}).get("uid") == card["uid"]:
        return
    if CARDS[card["key"]].persistent:
        _place_field(state, player, card)
    else:
        faction = CARDS[card["key"]].faction
        _event(
            state,
            "discard",
            player,
            f"{'你' if player == 'player' else '电脑'}将“{CARDS[card['key']].name}”置入弃牌区",
            card=card,
            field_slot=field_slot,
            source_owner=player,
            destination=f"{faction}_discard",
            source_zone="field",
            destination_zone=f"{faction}_discard",
        )
        _discard(state, card)


def _trigger_demon_after_play(state: dict, player: str, card: dict) -> None:
    """在卡牌及卫兵、法师等响应完成后触发魔王。"""
    demon_uid = card.pop("_demon_trigger_uid", None)
    if not demon_uid:
        return
    demon = next(
        (
            field_card
            for field_card in state["fields"][player]
            if field_card["uid"] == demon_uid and not field_card.get("tapped")
        ),
        None,
    )
    if demon:
        demon["tapped"] = True
        _event(state, "tap", player, "魔王横置并发动效果", card=demon, tapped=True)
        _gain_coin(state, player, 1, "魔王", source_card=demon)


def _play_card(
    state: dict,
    player: str,
    uid: str,
    params: dict | None = None,
    *,
    free: bool = False,
    source_zone: str = "hand",
) -> None:
    params = params or {}
    hand = state["hands"][player]
    card = next((c for c in hand if c["uid"] == uid), None)
    if card is None:
        raise GameError("这张牌不在手牌中")
    if not _card_can_play(state, player, card, params, ignore_action_points=free):
        raise GameError("当前不能打出这张牌")
    definition = CARDS[card["key"]]
    demon_at_play = next(
        (
            field_card
            for field_card in state["fields"][player]
            if field_card["key"] == "demon_king" and not field_card.get("tapped")
        ),
        None,
    )
    cost = 0 if free or card["key"] == "princess" else 1
    # 先校验需要由玩家明确提供的参数，避免失败后部分修改状态。
    if player == "player":
        if card["key"] == "blacksmith" and len(params.get("card_uids") or []) != 2:
            raise GameError("铁匠需要选择 2 张手牌", details={"required": "card_uids", "count": 2})
        if card["key"] in {"hero4", "hero5", "hero_crest"} and params.get("use_holy_sword"):
            if not params.get("field_target_uid"):
                raise GameError("请先选择圣剑的合法目标", details={"required": "field_target_uid"})
        elif card["key"] in {"hero4", "hero5", "hero_crest", "dragonfire"} and not params.get("target_uid"):
            raise GameError("请先选择合法目标", details={"required": "target_uid"})
        if card["key"] == "mage" and params.get("number") not in {1, 2, 3, 4}:
            raise GameError("请选择要宣言的等级", details={"required": "number"})
        if card["key"] == "witch" and params.get("card_name") not in CARD_NAMES:
            raise GameError("请选择要宣言的牌名", details={"required": "card_name", "options": CARD_NAMES})
    card = _find_and_pop(hand, uid)
    if (
        demon_at_play
        and definition.faction == "monster"
        and definition.level is not None
        and card["key"] != "demon_king"
    ):
        card["_demon_trigger_uid"] = demon_at_play["uid"]
    field_slot = len(state["fields"][player])
    card["_visual_slot"] = field_slot
    state["action_points"] -= cost
    message = f"{'你' if player == 'player' else '电脑'}打出“{definition.name}”"
    _log(state, message, definition.faction)
    _event(
        state,
        "play",
        player,
        message,
        card=card,
        field_slot=field_slot,
        source_owner=player if source_zone == "hand" else None,
        destination_owner=player,
        source_zone=source_zone,
        destination_zone="field",
    )
    _event(
        state,
        "effect",
        player,
        f"“{definition.name}”发动效果",
        card=card,
        field_slot=field_slot,
        source_owner=player,
    )
    _resolve_effect(state, player, card, params)
    if state["status"] == "playing":
        _finish_played_card(state, player, card)
    if state["status"] == "playing" and not state.get("pending"):
        _trigger_demon_after_play(state, player, card)


def _prepare_turn(state: dict, player: str) -> None:
    state["current_player"] = player
    state["turn_number"] += 1
    state["phase"] = "prepare"
    state["action_points"] = 0
    prepare_message = f"{'你的' if player == 'player' else '电脑的'}准备阶段"
    _event(state, "phase", player, prepare_message, phase="prepare", skippable=False)
    field = state["fields"][player]
    returning = [(index, card) for index, card in enumerate(field) if not CARDS[card["key"]].persistent]
    state["fields"][player] = [c for c in field if CARDS[c["key"]].persistent]
    for field_slot, card in returning:
        card["tapped"] = False
        state["hands"][player].append(card)
        if player == "player":
            _ai_remember_player_card(state, card)
        _move_event(
            state,
            player,
            card,
            f"“{CARDS[card['key']].name}”在准备阶段从场上返回手牌",
            source_zone="field",
            destination_zone="hand",
            source_owner=player,
            destination_owner=player,
            field_slot=field_slot,
        )
    if any(c["key"] == "holy_grail" for c in state["fields"][player]) and state["coins"][player] == 4:
        _finish(state, player, "圣杯效果获胜")
        return
    princess = next((c for c in state["fields"][player] if c["key"] == "princess"), None)
    if princess:
        _gain_coin(state, player, 1, "公主准备阶段效果", source_card=princess)
        if state["status"] != "playing":
            return
    state["phase"] = "main"
    state["action_points"] = 2
    message = f"{'你的' if player == 'player' else '电脑的'}主要阶段开始，获得 2 个行动点"
    _log(state, message, "gold")
    _event(state, "phase", player, message, phase="main", skippable=False)


def _end_turn(state: dict, player: str, *, force: bool = False) -> None:
    if state["current_player"] != player or state["phase"] != "main":
        raise GameError("当前不能结束回合")
    if player == "player" and state["action_points"] > 0 and not force:
        raise GameError("仍有行动点，请确认提前结束回合", code="confirmation_required")
    state["phase"] = "discard"
    end_message = f"{'你的' if player == 'player' else '电脑的'}结束阶段"
    _event(state, "phase", player, end_message, phase="end", skippable=False)
    if len(state["hands"][player]) > 4:
        if player == "player":
            state["pending"] = {
                "type": "discard",
                "prompt": f"请选择 {len(state['hands'][player]) - 4} 张手牌弃置。",
                "count": len(state["hands"][player]) - 4,
            }
            return
        while len(state["hands"][player]) > 4:
            card = (
                state["hands"][player][0]
                if _difficulty(state) == "easy"
                else min(state["hands"][player], key=lambda held: _ai_score(state, held))
            )
            state["hands"][player].remove(card)
            destination = f"{CARDS[card['key']].faction}_discard"
            _discard(state, card)
            _event(
                state,
                "discard",
                player,
                f"电脑在结束阶段将“{CARDS[card['key']].name}”置入弃牌区",
                card=card,
                source_owner=player,
                destination=destination,
                source_zone="hand",
                destination_zone=destination,
            )
    for card in state["fields"][player]:
        was_tapped = card.get("tapped", False)
        card["tapped"] = False
        if was_tapped:
            _event(state, "tap", player, f"“{CARDS[card['key']].name}”恢复竖置", card=card, tapped=False)
    _prepare_turn(state, _other(player))


def _activate(state: dict, player: str, uid: str, params: dict | None = None) -> None:
    params = params or {}
    card = next((c for c in state["fields"][player] if c["uid"] == uid), None)
    if card is None or not CARDS[card["key"]].persistent or card.get("tapped"):
        raise GameError("该持续牌当前不能横置")
    message = f"{'你' if player == 'player' else '电脑'}横置“{CARDS[card['key']].name}”发动效果"
    _log(state, message)
    _event(state, "activate", player, message, card=card)
    if card["key"] == "king":
        options = [c for c in state["royal_discard"] if c["key"] == "hero4"]
        target_uid = params.get("target_uid")
        target = next((c for c in options if c["uid"] == target_uid), None) if target_uid else next(iter(options), None)
        if not target:
            raise GameError("皇室弃牌区没有 Lv.4 勇者")
        target = _find_and_pop(state["royal_discard"], target["uid"])
        state["hands"][player].append(target)
        _move_event(
            state,
            player,
            target,
            "国王将 Lv.4 勇者从皇室弃牌区加入手牌",
            source_zone="royal_discard",
            destination_zone="hand",
            destination_owner=player,
        )
    elif card["key"] == "fire_dragon":
        options = [c for c in state["monster_discard"] if c["key"] == "dragonfire"]
        target_uid = params.get("target_uid")
        target = next((c for c in options if c["uid"] == target_uid), None) if target_uid else next(iter(options), None)
        if not target:
            raise GameError("魔物弃牌区没有龙炎")
        if params.get("mode") == "play":
            field_target_uid = params.get("field_target_uid")
            if not any(c["uid"] == field_target_uid for c in state["fields"][_other(player)]):
                raise GameError("请选择龙炎的合法目标", details={"required": "field_target_uid"})
        target = _find_and_pop(state["monster_discard"], target["uid"])
        state["hands"][player].append(target)
        if params.get("mode") == "play":
            _play_card(
                state,
                player,
                target["uid"],
                {"target_uid": field_target_uid},
                free=True,
                source_zone="monster_discard",
            )
        else:
            _move_event(
                state,
                player,
                target,
                "火龙将龙炎从魔物弃牌区加入手牌",
                source_zone="monster_discard",
                destination_zone="hand",
                destination_owner=player,
            )
    else:
        raise GameError("这张持续牌没有主动横置效果")
    card["tapped"] = True
    _event(state, "tap", player, f"“{CARDS[card['key']].name}”横置", card=card, tapped=True)


def _ai_params(state: dict, card: dict) -> dict:
    opponent = "player"
    key = card["key"]
    if key == "blacksmith":
        candidates = [candidate for candidate in state["hands"]["ai"] if candidate["uid"] != card["uid"]]
        pairs = [
            (left, right)
            for index, left in enumerate(candidates)
            for right in candidates[index + 1 :]
        ]
        if not pairs:
            return {"card_uids": []}
        pair = max(pairs, key=lambda selected: _ai_blacksmith_pair_value(state, selected))
        return {"card_uids": [candidate["uid"] for candidate in pair]}
    if key == "mage":
        return {"number": _ai_mage_number(state)}
    if key in {"hero4", "hero5", "hero_crest"}:
        sword = next(
            (
                field_card
                for field_card in state["fields"]["ai"]
                if field_card["key"] == "holy_sword" and not field_card.get("tapped")
            ),
            None,
        )
        if sword and state["fields"][opponent]:
            target = max(
                state["fields"][opponent],
                key=lambda candidate: _ai_hero_field_target_value(state, card, candidate),
            )
            if _ai_hero_field_target_value(state, card, target) >= 80:
                return {"use_holy_sword": True, "field_target_uid": target["uid"]}
        eligible = [c for c in state["hands"][opponent] if CARDS[c["key"]].faction != "royal"]
        if not eligible:
            return {}
        known = set(state["ai_memory"].get("known_player_hand", []))
        known_targets = [candidate for candidate in eligible if candidate["uid"] in known]
        if known_targets:
            target = max(known_targets, key=lambda candidate: _ai_hero_target_value(card, candidate))
        else:
            target = _rng(state).choice(eligible)
        return {"target_uid": target["uid"]}
    if key == "witch":
        known = set(state["ai_memory"].get("known_player_hand", []))
        targets = list(state["fields"][opponent])
        targets.extend(candidate for candidate in state["hands"][opponent] if candidate["uid"] in known)
        target = max(targets, key=lambda candidate: _ai_threat_value(state, candidate), default=None)
        return {"card_name": CARDS[target["key"]].name if target else _rng(state).choice(CARD_NAMES)}
    if key == "dragonfire":
        target = max(
            state["fields"][opponent],
            key=lambda candidate: _ai_public_target_value(state, candidate, card),
            default=None,
        )
        return {"target_uid": target["uid"]} if target else {}
    if key == "skeleton":
        target = max(state["monster_discard"], key=_ai_card_value, default=None)
        return {"target_uid": target["uid"]} if target else {}
    if key == "monk":
        options = [candidate for candidate in state["royal_discard"] if CARDS[candidate["key"]].level != 1]
        target = max(options, key=_ai_card_value, default=None)
        return {"target_uid": target["uid"], "mode": "hand"} if target else {}
    if key == "dragon_egg":
        return {"source": "discard" if any(c["key"] == "dragonfire" for c in state["monster_discard"]) else "deck"}
    return {}


def _easy_ai_params(state: dict, card: dict) -> dict:
    """加强前的基础电脑参数选择，只使用公开信息和合法记忆。"""
    opponent = "player"
    key = card["key"]
    if key == "blacksmith":
        choices = [candidate["uid"] for candidate in state["hands"]["ai"] if candidate["uid"] != card["uid"]][:2]
        return {"card_uids": choices}
    if key == "mage":
        known = set(state["ai_memory"].get("known_player_hand", []))
        levels = [CARDS[candidate["key"]].level for candidate in state["hands"][opponent] if candidate["uid"] in known]
        return {"number": next((level for level in levels if level in {1, 2, 3, 4}), _rng(state).choice([1, 2, 3, 4]))}
    if key in {"hero4", "hero5", "hero_crest"}:
        eligible = [candidate for candidate in state["hands"][opponent] if CARDS[candidate["key"]].faction != "royal"]
        return {"target_uid": _rng(state).choice(eligible)["uid"]} if eligible else {}
    if key == "witch":
        public_names = [CARDS[candidate["key"]].name for candidate in state["fields"][opponent]]
        known = set(state["ai_memory"].get("known_player_hand", []))
        public_names.extend(
            CARDS[candidate["key"]].name
            for candidate in state["hands"][opponent]
            if candidate["uid"] in known
        )
        return {"card_name": public_names[0] if public_names else _rng(state).choice(CARD_NAMES)}
    if key == "dragonfire":
        return {"target_uid": state["fields"][opponent][0]["uid"]} if state["fields"][opponent] else {}
    if key == "skeleton":
        return {"target_uid": state["monster_discard"][0]["uid"]} if state["monster_discard"] else {}
    if key == "monk":
        return {"target_uid": state["royal_discard"][0]["uid"]} if state["royal_discard"] else {}
    if key == "dragon_egg":
        return {"source": "discard" if any(candidate["key"] == "dragonfire" for candidate in state["monster_discard"]) else "deck"}
    return {}


def _ai_card_value(card: dict) -> int:
    values = {
        "princess": 92,
        "demon_king": 82,
        "fire_dragon": 68,
        "king": 58,
        "guard": 56,
        "dragonfire": 52,
        "goblin": 50,
        "hero5": 49,
        "hero_crest": 48,
        "hero4": 46,
        "witch": 43,
        "mage": 42,
        "bat": 40,
        "holy_sword": 38,
        "dragon_egg": 38,
        "blacksmith": 35,
        "skeleton": 32,
        "monk": 30,
        "holy_grail": 24,
    }
    definition = CARDS[card["key"]]
    return values.get(card["key"], 20 + (definition.level or 0))


def _ai_threat_value(state: dict, card: dict) -> int:
    value = _ai_card_value(card)
    player_coins = state["coins"]["player"]
    if card["key"] == "princess":
        value += 500 if player_coins >= 4 else max(0, 5 - player_coins) * 12
    elif card["key"] == "holy_grail":
        value += 500 if player_coins >= 4 else 70 if player_coins >= 3 else 0
    return value


def _ai_hero_target_value(hero: dict, target: dict) -> int:
    hero_definition = CARDS[hero["key"]]
    target_definition = CARDS[target["key"]]
    earns_coin = (
        hero_definition.level is not None
        and target_definition.level is not None
        and hero_definition.level > target_definition.level
    ) or (
        hero["key"] == "hero_crest"
        and (target_definition.level is not None or "monster" in target_definition.crests)
    )
    return _ai_card_value(target) + (100 if earns_coin else 0)


def _ai_public_target_value(state: dict, target: dict, source: dict) -> int:
    value = _ai_threat_value(state, target)
    if source["key"] == "dragonfire" and CARDS[target["key"]].level is not None:
        value += 100
    return value


def _ai_hero_field_target_value(state: dict, hero: dict, target: dict) -> int:
    hero_level = CARDS[hero["key"]].level
    target_level = CARDS[target["key"]].level
    earns_coin = hero_level is not None and target_level is not None and hero_level > target_level
    return _ai_threat_value(state, target) + (120 if earns_coin else 0)


def _ai_blacksmith_pair_value(state: dict, pair: tuple[dict, dict]) -> int:
    coin_value = 125 if _same_mark(list(pair)) else 0
    placement_value = 0
    for card in pair:
        definition = CARDS[card["key"]]
        if definition.persistent:
            placement_value += 55 + _ai_card_value(card)
        elif definition.kind == "trigger":
            placement_value -= 60
        else:
            placement_value += 15 - _ai_card_value(card) // 3
    return coin_value + placement_value


def _ai_mage_number(state: dict) -> int:
    """只结合已确认手牌和公开牌，选择更可能得分的等级。"""
    levels = (1, 2, 3, 4)
    known_uids = set(state["ai_memory"].get("known_player_hand", []))
    player_hand = state["hands"]["player"]
    known_hand = [card for card in player_hand if card["uid"] in known_uids]
    if len(known_hand) == len(player_hand):
        present = {CARDS[card["key"]].level for card in known_hand}
        missing = [level for level in levels if level not in present]
        if missing:
            return missing[0]
        return min(
            levels,
            key=lambda level: min(
                (_ai_card_value(card) for card in known_hand if CARDS[card["key"]].level == level),
                default=999,
            ),
        )
    total_by_level = {
        level: sum(definition.copies for definition in CARD_DEFINITIONS if definition.level == level)
        for level in levels
    }
    visible = (
        state["hands"]["ai"]
        + state["fields"]["ai"]
        + state["fields"]["player"]
        + state["royal_discard"]
        + state["monster_discard"]
        + state["tavern_faceup"]
        + known_hand
    )
    visible_by_level = {
        level: sum(1 for card in visible if CARDS[card["key"]].level == level)
        for level in levels
    }
    return min(levels, key=lambda level: (total_by_level[level] - visible_by_level[level], level))


def _ai_effect_gain(state: dict, card: dict) -> int:
    key = card["key"]
    if key == "witch":
        known = set(state["ai_memory"].get("known_player_hand", []))
        targets = list(state["fields"]["player"])
        targets.extend(candidate for candidate in state["hands"]["player"] if candidate["uid"] in known)
        return 2 * max((_ai_threat_value(state, target) for target in targets), default=0)
    if key == "dragonfire":
        return max(
            (_ai_public_target_value(state, target, card) for target in state["fields"]["player"]),
            default=0,
        )
    if key == "goblin":
        return 120 if state["coins"]["player"] > state["coins"]["ai"] else 0
    if key == "bat":
        field = state["fields"]["player"]
        known = set(state["ai_memory"].get("known_player_hand", []))
        unknown_count = sum(1 for target in state["hands"]["player"] if target["uid"] not in known)
        return sum(_ai_threat_value(state, target) for target in field) // 2 + unknown_count * 8
    if key in {"hero4", "hero5", "hero_crest"}:
        known = set(state["ai_memory"].get("known_player_hand", []))
        targets = [
            target
            for target in state["hands"]["player"]
            if target["uid"] in known and CARDS[target["key"]].faction != "royal"
        ]
        normal_gain = max((_ai_hero_target_value(card, target) for target in targets), default=0)
        sword_gain = max(
            (_ai_hero_field_target_value(state, card, target) for target in state["fields"]["player"]),
            default=0,
        ) if any(
            field_card["key"] == "holy_sword" and not field_card.get("tapped")
            for field_card in state["fields"]["ai"]
        ) else 0
        return max(normal_gain, sword_gain)
    if key == "monk":
        return max((_ai_card_value(target) for target in state["royal_discard"] if CARDS[target["key"]].level != 1), default=0)
    if key == "skeleton":
        return max((_ai_card_value(target) for target in state["monster_discard"]), default=0)
    if key == "king":
        return max((_ai_card_value(target) for target in state["royal_discard"] if target["key"] == "hero4"), default=0)
    if key == "fire_dragon":
        return 70 if any(target["key"] == "dragonfire" for target in state["monster_discard"]) else 0
    if key == "guard":
        return sum(
            _ai_card_value(target) // 2
            for target in state["fields"]["ai"]
            if CARDS[target["key"]].persistent
        )
    if key == "mage":
        declared = _ai_mage_number(state)
        known = set(state["ai_memory"].get("known_player_hand", []))
        hand = state["hands"]["player"]
        if hand and all(target["uid"] in known for target in hand) and not any(
            CARDS[target["key"]].level == declared for target in hand
        ):
            return 105
    return 0


def _ai_score(state: dict, card: dict) -> int:
    key = card["key"]
    score = _ai_card_value(card) + _ai_effect_gain(state, card)
    if key in {"goblin", "dragonfire", "hero4", "hero5", "hero_crest", "mage"}:
        score += 35
    if key in {"princess", "demon_king", "fire_dragon", "holy_grail", "holy_sword"}:
        score += 20
    if state["coins"]["ai"] == 4 and key in {"mage", "goblin", "dragonfire", "hero4", "hero5", "hero_crest"}:
        score += 100
    return score


def _easy_ai_score(state: dict, card: dict) -> int:
    key = card["key"]
    score = 10
    if key in {"goblin", "dragonfire", "hero4", "hero5", "hero_crest", "mage"}:
        score += 35
    if key in {"princess", "demon_king", "fire_dragon", "holy_grail", "holy_sword"}:
        score += 20
    if state["coins"]["ai"] == 4 and key in {"mage", "goblin", "dragonfire", "hero4", "hero5", "hero_crest"}:
        score += 100
    return score


def _ai_activate_persistent(state: dict) -> bool:
    king = next(
        (card for card in state["fields"]["ai"] if card["key"] == "king" and not card.get("tapped")),
        None,
    )
    hero = next((card for card in state["royal_discard"] if card["key"] == "hero4"), None)
    if king and hero:
        _activate(state, "ai", king["uid"], {"target_uid": hero["uid"]})
        return True
    dragon = next(
        (card for card in state["fields"]["ai"] if card["key"] == "fire_dragon" and not card.get("tapped")),
        None,
    )
    dragonfire = next((card for card in state["monster_discard"] if card["key"] == "dragonfire"), None)
    if dragon and dragonfire:
        if state["fields"]["player"] and _has_field_space(state, "ai"):
            target = max(
                state["fields"]["player"],
                key=lambda candidate: _ai_public_target_value(state, candidate, dragonfire),
            )
            _activate(
                state,
                "ai",
                dragon["uid"],
                {"target_uid": dragonfire["uid"], "mode": "play", "field_target_uid": target["uid"]},
            )
        else:
            _activate(state, "ai", dragon["uid"], {"target_uid": dragonfire["uid"], "mode": "hand"})
        return True
    return False


def _ai_draw_source(state: dict) -> str:
    deck_values = {
        "royal": 30 if state["royal_deck"] else -1,
        "monster": 30 if state["monster_deck"] else -1,
    }
    if any(card["key"] == "demon_king" for card in state["fields"]["ai"]):
        deck_values["monster"] += 120
    if state["fields"]["player"]:
        deck_values["monster"] += max(_ai_threat_value(state, card) for card in state["fields"]["player"]) // 2
    if any(CARDS[card["key"]].persistent for card in state["fields"]["ai"]):
        deck_values["royal"] += 35
    best_deck = max(deck_values, key=deck_values.get)
    if state["tavern_faceup"]:
        index, card = max(
            enumerate(state["tavern_faceup"]),
            key=lambda item: _ai_card_value(item[1]) + _ai_effect_gain(state, item[1]),
        )
        tavern_value = _ai_card_value(card) + _ai_effect_gain(state, card)
        if tavern_value >= max(46, deck_values[best_deck] + 8):
            return f"tavern:{index}"
    if deck_values[best_deck] >= 0:
        return best_deck
    return "tavern:0" if state["tavern_faceup"] else best_deck


def _ai_should_hold_card(state: dict, card: dict) -> bool:
    key = card["key"]
    if key == "witch":
        return _ai_effect_gain(state, card) == 0 and len(state["hands"]["ai"]) < 4
    if key == "monk":
        return not any(CARDS[target["key"]].level != 1 for target in state["royal_discard"])
    if key == "skeleton":
        return not state["monster_discard"]
    if key in {"hero4", "hero5", "hero_crest"}:
        return _ai_effect_gain(state, card) == 0 and len(state["hands"]["ai"]) < 4
    if key == "dragonfire":
        return not state["fields"]["player"]
    if key == "blacksmith":
        params = _ai_params(state, card)
        selected = [target for target in state["hands"]["ai"] if target["uid"] in params.get("card_uids", [])]
        return len(selected) != 2 or (
            not _same_mark(selected) and not all(CARDS[target["key"]].persistent for target in selected)
        )
    return False


def _drive_easy_ai(state: dict) -> None:
    guard = 0
    while state["status"] == "playing" and not state.get("pending") and state["current_player"] == "ai":
        guard += 1
        if guard > 12:
            raise RuntimeError("AI turn exceeded safety bound")
        if state["phase"] != "main":
            break
        if state["action_points"] <= 0:
            _end_turn(state, "ai", force=True)
            continue
        playable = [candidate for candidate in state["hands"]["ai"] if _card_can_play(state, "ai", candidate)]
        playable.sort(key=lambda candidate: _easy_ai_score(state, candidate), reverse=True)
        if playable:
            card = playable[0]
            try:
                _play_card(state, "ai", card["uid"], _easy_ai_params(state, card))
                continue
            except GameError:
                pass
        source = "monster" if len(state["monster_deck"]) >= len(state["royal_deck"]) else "royal"
        if _draw_available(state, "ai", source):
            state["action_points"] -= 1
            if state.get(ACTION_EVENTS_KEY):
                state[ACTION_EVENTS_KEY][-1]["action_points"] = state["action_points"]
        else:
            state["action_points"] = 0


def _drive_hard_ai(state: dict) -> None:
    guard = 0
    while state["status"] == "playing" and not state.get("pending") and state["current_player"] == "ai":
        guard += 1
        if guard > 12:
            raise RuntimeError("AI turn exceeded safety bound")
        if state["phase"] != "main":
            break
        if _ai_activate_persistent(state):
            continue
        if state["action_points"] <= 0:
            _end_turn(state, "ai", force=True)
            continue
        if state["action_points"] >= 2 and len(state["hands"]["ai"]) < 4:
            source = _ai_draw_source(state)
            if source.startswith("tavern:"):
                _draw_card(state, "ai", source)
                state["action_points"] -= 1
                if state.get(ACTION_EVENTS_KEY):
                    state[ACTION_EVENTS_KEY][-1]["action_points"] = state["action_points"]
                continue
        playable = [
            card
            for card in state["hands"]["ai"]
            if _card_can_play(state, "ai", card) and not _ai_should_hold_card(state, card)
        ]
        playable.sort(key=lambda card: _ai_score(state, card), reverse=True)
        if playable:
            card = playable[0]
            try:
                _play_card(state, "ai", card["uid"], _ai_params(state, card))
                continue
            except GameError:
                pass
        source = _ai_draw_source(state)
        if _draw_available(state, "ai", source):
            state["action_points"] -= 1
            if state.get(ACTION_EVENTS_KEY):
                state[ACTION_EVENTS_KEY][-1]["action_points"] = state["action_points"]
        else:
            state["action_points"] = 0


def _drive_ai(state: dict) -> None:
    if _difficulty(state) == "easy":
        _drive_easy_ai(state)
    else:
        _drive_hard_ai(state)


def _deal_opening_card(state: dict, player: str, source: str, number: int) -> None:
    pile = state[FACTION_PILES[source]]
    card = pile.pop()
    state["hands"][player].append(card)
    who = "你" if player == "player" else "电脑"
    _event(
        state,
        "deal",
        player,
        f"系统给{who}发出第 {number} 张起始手牌",
        source=source,
        card=card if player == "player" else None,
        skippable=False,
    )


def new_game(seed: str | None = None, difficulty: Difficulty = "hard") -> dict:
    if difficulty not in {"easy", "hard"}:
        raise ValueError("difficulty must be easy or hard")
    seed = seed or secrets.token_hex(12)
    cards = _make_cards()
    tavern: list[dict] = []
    royal: list[dict] = []
    monster: list[dict] = []
    for definition in CARD_DEFINITIONS:
        matching = [card for card in cards if card["key"] == definition.key]
        if definition.tavern_source:
            tavern.append(matching.pop())
        (royal if definition.faction == "royal" else monster).extend(matching)
    rng = random.Random(seed)
    rng.shuffle(tavern)
    rng.shuffle(royal)
    rng.shuffle(monster)
    starting = rng.choice(list(PLAYERS))
    deal_order = (starting, "ai" if starting == "player" else "player")
    state = {
        "schema_version": 4,
        "difficulty": difficulty,
        "seed": seed,
        "version": 0,
        "status": "playing",
        "winner": None,
        "result_reason": None,
        "starting_player": starting,
        "current_player": starting,
        "turn_number": 1,
        "phase": "main",
        "action_points": 0,
        "opening_pending": True,
        "coins": {"player": 0, "ai": 0},
        "hands": {"player": [], "ai": []},
        "fields": {"player": [], "ai": []},
        "royal_deck": royal,
        "monster_deck": monster,
        "tavern_deck": tavern,
        "tavern_faceup": [],
        "royal_discard": [],
        "monster_discard": [],
        "pending": None,
        "ai_memory": {"known_player_hand": []},
        "log": [],
        ACTION_EVENTS_KEY: [],
    }

    for player in deal_order:
        for number in range(1, 4):
            source = rng.choice(tuple(FACTION_PILES))
            _deal_opening_card(state, player, source, number)
    _log(state, "系统已为双方各发出 3 张起始手牌", "gold")

    for number in range(1, 3):
        card = state["tavern_deck"].pop()
        state["tavern_faceup"].append(card)
        _event(
            state,
            "reveal",
            "system",
            f"酒馆翻开第 {number} 张公开牌：{CARDS[card['key']].name}",
            source="tavern",
            card=card,
            skippable=False,
        )
    _log(state, "酒馆已翻开 2 张公开牌", "gold")

    _log(state, f"随机先手结果：{'你' if starting == 'player' else '电脑'}先手", "gold")
    _event(
        state,
        "starter",
        "system",
        f"随机先手结果：{'你' if starting == 'player' else '电脑'}先手",
        starter=starting,
        skippable=False,
    )
    return state


def _resolve_pending(state: dict, action: dict) -> None:
    pending = state.get("pending")
    if not pending:
        raise GameError("当前没有等待中的响应")
    if pending["type"] == "discard":
        uids = action.get("card_uids") or []
        if len(uids) != pending["count"] or len(set(uids)) != len(uids):
            raise GameError("弃牌数量不正确")
        for uid in uids:
            card = _find_and_pop(state["hands"]["player"], uid)
            destination = f"{CARDS[card['key']].faction}_discard"
            _discard(state, card)
            _event(
                state,
                "discard",
                "player",
                f"你在结束阶段将“{CARDS[card['key']].name}”置入弃牌区",
                card=card,
                source_owner="player",
                destination=destination,
                source_zone="hand",
                destination_zone=destination,
            )
        state["pending"] = None
        state["phase"] = "main"
        for card in state["fields"]["player"]:
            was_tapped = card.get("tapped", False)
            card["tapped"] = False
            if was_tapped:
                _event(state, "tap", "player", f"“{CARDS[card['key']].name}”恢复竖置", card=card, tapped=False)
        _prepare_turn(state, "ai")
    elif pending["type"] == "mage_pick":
        choice = action.get("choice")
        attack_card = pending["attack_card"]
        attacker = pending["attacker"]
        number = pending["number"]
        state["pending"] = None
        if choice == "place":
            target_uid = action.get("target_uid")
            if not target_uid or target_uid not in pending["matches"]:
                raise GameError("请选择要放置的对应等级手牌", details={"required": "target_uid"})
            target = next(
                (
                    card
                    for card in state["hands"]["player"]
                    if card["uid"] == target_uid and CARDS[card["key"]].level == number
                ),
                None,
            )
            if target is None or not _has_field_space(state, "player"):
                raise GameError("目标手牌已不可用")
            target = _find_and_pop(state["hands"]["player"], target_uid)
            field_slot = len(state["fields"]["player"])
            _place_field(state, "player", target)
            _move_event(
                state,
                attacker,
                target,
                f"你放置了“{CARDS[target['key']].name}”",
                source_zone="hand",
                destination_zone="field",
                source_owner="player",
                destination_owner="player",
                field_slot=field_slot,
            )
            _log(state, f"你放置了 1 张 Lv.{number} 手牌")
        elif choice == "pass":
            _gain_coin(state, attacker, 1, "法师（你放弃放置）", source_card=attack_card)
        else:
            raise GameError("请选择放置或放弃")
        if state["status"] == "playing":
            _finish_played_card(state, attacker, attack_card)
        if state["status"] == "playing" and not state.get("pending"):
            _trigger_demon_after_play(state, attacker, attack_card)
    elif pending["type"] == "guard_trigger":
        choice = action.get("choice")
        attack_card = pending["attack_card"]
        attacker = pending["attacker"]
        state["pending"] = None
        if choice == "use":
            guard = _find_and_pop(state["hands"]["player"], pending["guard_uid"])
            message = "你使用卫兵，使电脑的攻击无效"
            _log(state, message, "royal")
            _event(state, "trigger", "player", message, card=guard)
            _discard(state, guard)
            guard_destination = f"{CARDS[guard['key']].faction}_discard"
            _event(
                state,
                "discard",
                "player",
                "你将“卫兵”置入弃牌区",
                card=guard,
                source_owner="player",
                destination=guard_destination,
                source_zone="hand",
                destination_zone=guard_destination,
            )
            attack_card.pop("_visual_slot", None)
            field_slot = len(state["fields"][attacker])
            _place_field(state, attacker, attack_card)
            _move_event(
                state,
                "player",
                attack_card,
                f"攻击无效，“{CARDS[attack_card['key']].name}”留在电脑场上",
                source_zone="resolution",
                destination_zone="field",
                destination_owner=attacker,
                field_slot=field_slot,
            )
            _draw_available(state, "player", "royal")
        elif choice == "pass":
            _resolve_attack_effect(state, attacker, attack_card, pending["effect"])
            _finish_played_card(state, attacker, attack_card)
        else:
            raise GameError("请选择使用或放弃卫兵")
        if state["status"] == "playing" and not state.get("pending"):
            _trigger_demon_after_play(state, attacker, attack_card)
    else:
        raise GameError("未知响应类型")


def apply_action(state: dict, action: dict) -> dict:
    next_state = copy.deepcopy(state)
    next_state[ACTION_EVENTS_KEY] = []
    if next_state["status"] != "playing":
        raise GameError("对局已经结束")
    action_type = action.get("type")
    if next_state.get("opening_pending"):
        if action_type != "opening_complete":
            raise GameError("请等待开局演出完成")
        next_state["opening_pending"] = False
        next_state["phase"] = "prepare"
        next_state["action_points"] = 0
        opening_actor = next_state["starting_player"]
        prepare_message = f"{'你的' if opening_actor == 'player' else '电脑的'}准备阶段"
        _event(next_state, "phase", opening_actor, prepare_message, phase="prepare", skippable=False)
        next_state["phase"] = "main"
        next_state["action_points"] = 2
        main_message = f"{'你的' if opening_actor == 'player' else '电脑的'}主要阶段开始，获得 2 个行动点"
        _log(next_state, main_message, "gold")
        _event(next_state, "phase", opening_actor, main_message, phase="main", skippable=False)
    elif next_state.get("pending"):
        if action_type != "resolve":
            raise GameError("请先完成当前响应")
        _resolve_pending(next_state, action)
    elif next_state["current_player"] != "player":
        raise GameError("现在是电脑行动")
    elif next_state["phase"] == "main":
        if action_type == "draw":
            if next_state["action_points"] <= 0:
                raise GameError("行动点不足")
            next_state["action_points"] -= 1
            _draw_card(next_state, "player", action.get("source", ""))
        elif action_type == "play":
            _play_card(next_state, "player", action.get("card_uid", ""), action.get("params") or {})
        elif action_type == "activate":
            _activate(next_state, "player", action.get("card_uid", ""), action.get("params") or {})
        elif action_type == "end_turn":
            _end_turn(next_state, "player", force=bool(action.get("confirmed")))
        else:
            raise GameError("未知操作")
    else:
        raise GameError("当前阶段不能执行该操作")
    next_state["version"] += 1
    _drive_ai(next_state)
    return next_state


def _masked_hand(cards: list[dict]) -> list[dict]:
    return [_masked_card(card) for card in cards]


def public_state(state: dict) -> dict[str, Any]:
    result = {
        key: copy.deepcopy(value)
        for key, value in state.items()
        if key not in {"seed", "hands", "royal_deck", "monster_deck", "tavern_deck", "ai_memory", ACTION_EVENTS_KEY}
    }
    result["hands"] = {
        "player": [card_public(card) for card in state["hands"]["player"]],
        "ai": _masked_hand(state["hands"]["ai"]),
    }
    result["fields"] = {
        player: [card_public(card) for card in state["fields"][player]] for player in PLAYERS
    }
    result["tavern_faceup"] = [card_public(card) for card in state["tavern_faceup"]]
    result["royal_discard_top"] = card_public(state["royal_discard"][-1]) if state["royal_discard"] else None
    result["monster_discard_top"] = card_public(state["monster_discard"][-1]) if state["monster_discard"] else None
    result["royal_discard"] = [card_public(card) for card in state["royal_discard"]]
    result["monster_discard"] = [card_public(card) for card in state["monster_discard"]]
    result["counts"] = {
        "royal_deck": len(state["royal_deck"]),
        "monster_deck": len(state["monster_deck"]),
        "tavern_deck": len(state["tavern_deck"]),
        "royal_discard": len(state["royal_discard"]),
        "monster_discard": len(state["monster_discard"]),
    }
    if result.get("pending") and result["pending"].get("type") == "guard_trigger":
        pending = result["pending"]
        result["pending"] = {
            "type": pending["type"],
            "prompt": pending["prompt"],
            "attack_card": card_public(pending["attack_card"]),
            "options": pending["options"],
        }
    elif result.get("pending") and result["pending"].get("type") == "mage_pick":
        pending = result["pending"]
        result["pending"] = {
            "type": pending["type"],
            "prompt": pending["prompt"],
            "attack_card": card_public(pending["attack_card"]),
            "number": pending["number"],
            "matches": pending["matches"],
            "options": pending["options"],
        }
    result["card_names"] = CARD_NAMES
    playable = {
        card["uid"]: _card_can_play(state, "player", card)
        for card in state["hands"]["player"]
    }
    targets: dict[str, list[str]] = {}
    alternative_targets: dict[str, list[str]] = {}
    for card in state["hands"]["player"]:
        if card["key"] in {"hero4", "hero5", "hero_crest"}:
            targets[card["uid"]] = (
                [target["uid"] for target in state["hands"]["ai"] if CARDS[target["key"]].faction != "royal"]
                if _has_field_space(state, "ai")
                else []
            )
            alternative_targets[card["uid"]] = (
                [target["uid"] for target in state["fields"]["ai"]]
                if _has_hero_sword_option(state, "player")
                else []
            )
        elif card["key"] == "dragonfire":
            targets[card["uid"]] = [target["uid"] for target in state["fields"]["ai"]]
        elif card["key"] == "blacksmith":
            targets[card["uid"]] = [target["uid"] for target in state["hands"]["player"] if target["uid"] != card["uid"]]
    monk_playable: dict[str, bool] = {}
    monk_targets: dict[str, list[str]] = {}
    monk_alternative_targets: dict[str, list[str]] = {}
    monk = next((card for card in state["hands"]["player"] if card["key"] == "monk"), None)
    if monk:
        for card in state["royal_discard"]:
            if CARDS[card["key"]].level == 1:
                continue
            monk_playable[card["uid"]] = _monk_card_can_play(state, "player", monk["uid"], card)
            if card["key"] in {"hero4", "hero5", "hero_crest"}:
                monk_targets[card["uid"]] = (
                    [target["uid"] for target in state["hands"]["ai"] if CARDS[target["key"]].faction != "royal"]
                    if _has_field_space(state, "ai")
                    else []
                )
                monk_alternative_targets[card["uid"]] = (
                    [target["uid"] for target in state["fields"]["ai"]]
                    if _has_hero_sword_option(state, "player")
                    else []
                )
    result["legal"] = {
        "playable": playable,
        "targets": targets,
        "alternative_targets": alternative_targets,
        "monk_playable": monk_playable,
        "monk_targets": monk_targets,
        "monk_alternative_targets": monk_alternative_targets,
        "activatable": [
            card["uid"] for card in state["fields"]["player"]
            if not card.get("tapped") and (
                (card["key"] == "king" and any(c["key"] == "hero4" for c in state["royal_discard"]))
                or (card["key"] == "fire_dragon" and any(c["key"] == "dragonfire" for c in state["monster_discard"]))
            )
        ],
    }
    return result
