from __future__ import annotations

import copy
import unittest

from game.cards import CARD_DEFINITIONS, CARDS, card_catalog, card_public
from game.engine import FIELD_LIMIT, GameError, _activate, _ai_params, _check_decks_finished, _draw_card, _drive_ai, _gain_coin, _log, _make_cards, _place_field, _play_card, _prepare_turn, _resolve_pending, _same_mark, apply_action, new_game, public_state, take_action_events


def interaction_state() -> dict:
    state = new_game("interaction")
    state.update({"phase": "main", "current_player": "player", "action_points": 2, "pending": None, "opening_pending": False})
    state["hands"] = {"player": [], "ai": []}
    state["fields"] = {"player": [], "ai": []}
    state["royal_discard"] = []
    state["monster_discard"] = []
    return state


def card(key: str) -> dict:
    return next(item for item in _make_cards() if item["key"] == key)


class EngineContractTests(unittest.TestCase):
    def test_new_game_records_difficulty_and_defaults_old_calls_to_hard(self):
        hard = new_game("hard-default")
        easy = new_game("easy-explicit", difficulty="easy")

        self.assertEqual(hard["difficulty"], "hard")
        self.assertEqual(easy["difficulty"], "easy")
        self.assertEqual(public_state(easy)["difficulty"], "easy")
        with self.assertRaisesRegex(ValueError, "difficulty"):
            new_game("invalid", difficulty="normal")

    def test_card_catalog_uses_the_authoritative_card_definitions(self):
        catalog = card_catalog()

        self.assertEqual(len(catalog), len(CARD_DEFINITIONS))
        self.assertEqual([item["key"] for item in catalog], [definition.key for definition in CARD_DEFINITIONS])
        self.assertEqual(catalog[0]["effect"], CARDS["blacksmith"].effect)
        self.assertEqual(catalog[-1]["effect"], CARDS["demon_king"].effect)
        self.assertTrue(all(item["uid"].startswith("catalog-") and item["tapped"] is False for item in catalog))

    def test_log_ids_remain_unique_after_history_is_trimmed(self):
        state = {"log": []}
        for index in range(45):
            _log(state, f"日志 {index}")
        self.assertEqual(len(state["log"]), 30)
        self.assertEqual(len({entry["id"] for entry in state["log"]}), 30)
        self.assertEqual([state["log"][0]["id"], state["log"][-1]["id"]], [16, 45])

    def test_exact_first_version_card_counts(self):
        self.assertEqual(sum(card.copies for card in CARD_DEFINITIONS), 49)
        self.assertEqual(len(CARD_DEFINITIONS), 19)
        state = new_game("counts")
        all_cards = (
            state["royal_deck"] + state["monster_deck"] + state["tavern_deck"] + state["tavern_faceup"]
            + state["hands"]["player"] + state["hands"]["ai"]
        )
        self.assertEqual(len(all_cards), 49)
        self.assertEqual(len({card["uid"] for card in all_cards}), 49)
        tavern_cards = state["tavern_deck"] + state["tavern_faceup"]
        self.assertEqual(len(tavern_cards), 10)
        self.assertTrue(all(CARDS[card["key"]].tavern_source for card in tavern_cards))

    def test_new_game_deals_starter_first_then_waits_for_opening_animation(self):
        state = next(candidate for index in range(100) if (candidate := new_game(f"opening-{index}"))["starting_player"] == "player")
        events = take_action_events(state)

        self.assertEqual(len(state["hands"]["player"]), 3)
        self.assertEqual(len(state["hands"]["ai"]), 3)
        self.assertEqual(state["phase"], "main")
        self.assertEqual(state["turn_number"], 1)
        self.assertEqual(state["current_player"], "player")
        self.assertEqual(state["action_points"], 0)
        self.assertTrue(state["opening_pending"])
        self.assertEqual(len(state["tavern_faceup"]), 2)
        self.assertEqual(len(state["tavern_deck"]), 8)

        self.assertEqual([event["type"] for event in events], ["deal"] * 6 + ["reveal", "reveal", "starter"])
        self.assertEqual([event["actor"] for event in events[:6]], ["player"] * 3 + ["ai"] * 3)
        self.assertEqual([event["message"] for event in events[:3]], [
            "系统给你发出第 1 张起始手牌",
            "系统给你发出第 2 张起始手牌",
            "系统给你发出第 3 张起始手牌",
        ])
        self.assertTrue(all(event["source"] in {"royal", "monster"} for event in events[:6]))
        self.assertTrue(all(event["skippable"] is False for event in events))
        self.assertTrue(all(("card" in event) == (event["actor"] == "player") for event in events[:6]))
        self.assertTrue(all("card" in event for event in events[6:8]))
        self.assertEqual(events[-1]["starter"], "player")

        ready = apply_action(state, {"type": "opening_complete"})
        self.assertFalse(ready["opening_pending"])
        self.assertEqual(ready["action_points"], 2)
        phase_events = take_action_events(ready)
        self.assertEqual([event["type"] for event in phase_events], ["phase", "phase"])
        self.assertEqual([event["phase"] for event in phase_events], ["prepare", "main"])
        self.assertTrue(all(event["skippable"] is False for event in phase_events))

    def test_prepare_phase_animates_princess_before_coin_and_main_phase(self):
        state = interaction_state()
        princess = card("princess")
        state["fields"]["player"] = [princess]
        state["coins"]["player"] = 1
        state["_action_events"] = []

        _prepare_turn(state, "player")
        events = take_action_events(state)

        self.assertEqual([event["type"] for event in events], ["phase", "coin", "phase"])
        self.assertEqual(events[0]["phase"], "prepare")
        self.assertEqual(events[1]["card"]["key"], "princess")
        self.assertEqual(events[1]["coins"]["player"], 2)
        self.assertEqual(events[2]["phase"], "main")
        self.assertEqual(events[2]["action_points"], 2)

    def test_prepare_phase_emits_each_temporary_field_return(self):
        state = interaction_state()
        temporary = [card("mage"), card("skeleton")]
        state["fields"]["ai"] = temporary[:]
        state["_action_events"] = []

        _prepare_turn(state, "ai")
        moves = [event for event in take_action_events(state) if event["type"] == "move"]

        self.assertEqual([event["card"]["uid"] for event in moves], [item["uid"] for item in temporary])
        self.assertTrue(all(event["source_zone"] == "field" and event["destination_zone"] == "hand" for event in moves))
        self.assertFalse(state["fields"]["ai"])
        self.assertEqual([item["uid"] for item in state["hands"]["ai"]], [item["uid"] for item in temporary])

    def test_ai_starter_receives_all_cards_before_player(self):
        state = next(candidate for index in range(100) if (candidate := new_game(f"ai-opening-{index}"))["starting_player"] == "ai")
        events = take_action_events(state)
        self.assertEqual([event["actor"] for event in events[:6]], ["ai"] * 3 + ["player"] * 3)
        self.assertEqual(events[-1]["starter"], "ai")
        self.assertTrue(state["opening_pending"])

    def test_actions_are_blocked_until_opening_animation_completes(self):
        state = next(candidate for index in range(100) if (candidate := new_game(f"blocked-opening-{index}"))["starting_player"] == "player")
        with self.assertRaisesRegex(GameError, "请等待开局演出完成"):
            apply_action(state, {"type": "draw", "source": "royal"})

    def test_opening_deal_randomly_uses_both_main_decks(self):
        sources = set()
        for index in range(24):
            state = new_game(f"random-opening-{index}")
            sources.update(event["source"] for event in take_action_events(state)[:6])
        self.assertEqual(sources, {"royal", "monster"})

    def test_public_state_never_reveals_ai_hand_or_decks(self):
        state = new_game("privacy")
        state["ai_memory"]["known_player_hand"] = [card["uid"] for card in state["hands"]["player"]]
        view = public_state(state)
        self.assertNotIn("seed", view)
        self.assertNotIn("royal_deck", view)
        self.assertNotIn("monster_deck", view)
        self.assertNotIn("ai_memory", view)
        self.assertTrue(all(set(card) == {"uid", "hidden", "source"} for card in view["hands"]["ai"]))
        self.assertTrue(all(card["source"] in {"royal", "monster"} for card in view["hands"]["ai"]))
        self.assertNotIn("_action_events", view)

    def test_masked_ai_hand_uses_each_cards_faction_back(self):
        state = interaction_state()
        witch_copies = [item for item in _make_cards() if item["key"] == "witch"]
        state["hands"]["ai"] = [card("king"), witch_copies[0], witch_copies[-1]]
        hidden = public_state(state)["hands"]["ai"]
        self.assertEqual([item["source"] for item in hidden], ["royal", "monster", "monster"])
        self.assertTrue(all(set(item) == {"uid", "hidden", "source"} for item in hidden))

    def test_player_draw_event_includes_the_revealed_card(self):
        state = interaction_state()
        state["royal_deck"] = [card("king")]
        state = apply_action(state, {"type": "draw", "source": "royal"})
        events = take_action_events(state)
        self.assertEqual(events[0]["type"], "draw")
        self.assertEqual(events[0]["actor"], "player")
        self.assertEqual(events[0]["card"]["key"], "king")

    def test_ai_hidden_draw_event_never_reveals_the_card(self):
        state = interaction_state()
        state["_action_events"] = []
        state["royal_deck"] = [card("king")]
        _draw_card(state, "ai", "royal")
        events = take_action_events(state)
        self.assertEqual(events[0]["type"], "draw")
        self.assertEqual(events[0]["actor"], "ai")
        self.assertNotIn("card", events[0])
        self.assertEqual(set(events[0]["hidden_card"]), {"uid", "hidden", "source"})
        self.assertEqual(events[0]["destination_zone"], "hand")
        self.assertEqual(events[0]["destination_owner"], "ai")

    def test_tavern_draw_event_includes_the_public_replacement(self):
        state = interaction_state()
        chosen, other, replacement = card("guard"), card("mage"), card("witch")
        state["tavern_faceup"] = [chosen, other]
        state["tavern_deck"] = [replacement]
        state["_action_events"] = []

        _draw_card(state, "player", "tavern:0")
        event = take_action_events(state)[0]

        self.assertEqual(event["card"]["uid"], chosen["uid"])
        self.assertEqual(event["replacement_card"]["uid"], replacement["uid"])
        self.assertEqual((event["source_zone"], event["destination_zone"]), ("tavern_faceup", "hand"))
        self.assertEqual([item["uid"] for item in state["tavern_faceup"]], [replacement["uid"], other["uid"]])

    def test_ai_tavern_draw_uses_the_cards_faction_back(self):
        tavern_cards = {
            faction: next(
                item for item in reversed(_make_cards())
                if CARDS[item["key"]].tavern_source and CARDS[item["key"]].faction == faction
            )
            for faction in ("royal", "monster")
        }

        for faction, chosen in tavern_cards.items():
            with self.subTest(faction=faction):
                state = interaction_state()
                state["tavern_faceup"] = [chosen]
                state["tavern_deck"] = []
                state["_action_events"] = []

                _draw_card(state, "ai", "tavern:0")
                event = take_action_events(state)[0]

                self.assertEqual(event["source"], "tavern:0")
                self.assertEqual(event["hidden_card"]["source"], faction)
                self.assertEqual(public_state(state)["hands"]["ai"][0]["source"], faction)

    def test_play_event_contains_public_card_identity(self):
        state = interaction_state()
        played = card("princess")
        state["hands"]["player"] = [played]
        state = apply_action(state, {"type": "play", "card_uid": played["uid"], "params": {}})
        events = take_action_events(state)
        play_event = next(event for event in events if event["type"] == "play")
        self.assertEqual(play_event["actor"], "player")
        self.assertEqual(play_event["card"]["key"], "princess")
        self.assertEqual((play_event["source_zone"], play_event["destination_zone"]), ("hand", "field"))

    def test_guard_trigger_public_state_includes_only_public_attack_context(self):
        state = interaction_state()
        attack, guard = card("witch"), card("guard")
        state["current_player"] = "ai"
        state["hands"] = {"player": [guard], "ai": [attack]}

        _play_card(state, "ai", attack["uid"], {"card_name": "公主"})
        view = public_state(state)
        pending = view["pending"]

        self.assertEqual(set(pending), {"type", "prompt", "attack_card", "options"})
        self.assertEqual(pending["attack_card"]["key"], "witch")
        self.assertEqual(pending["attack_card"]["effect"], CARDS["witch"].effect)
        self.assertNotIn("effect", pending)
        self.assertNotIn("attacker", pending)
        self.assertNotIn("guard_uid", pending)

    def test_field_limit_is_enforced_by_the_engine(self):
        state = interaction_state()
        state["fields"]["player"] = _make_cards()[:FIELD_LIMIT]

        with self.assertRaisesRegex(GameError, "场上区已满"):
            _place_field(state, "player", card("princess"))

        self.assertEqual(len(state["fields"]["player"]), FIELD_LIMIT)

    def test_all_cards_are_not_playable_when_field_is_full(self):
        state = interaction_state()
        princess = card("princess")
        dragon_egg = card("dragon_egg")
        blacksmith = card("blacksmith")
        blacksmith_targets = [item for item in _make_cards() if item["key"] in {"mage", "goblin"}][:2]
        state["hands"]["player"] = [princess, dragon_egg, blacksmith, *blacksmith_targets]
        state["fields"]["player"] = _make_cards()[:FIELD_LIMIT]

        playable = public_state(state)["legal"]["playable"]

        self.assertFalse(playable[princess["uid"]])
        self.assertFalse(playable[dragon_egg["uid"]])
        self.assertFalse(playable[blacksmith["uid"]])
        with self.assertRaisesRegex(GameError, "当前不能打出这张牌"):
            _play_card(state, "player", dragon_egg["uid"], {"source": "discard"})

        state["fields"]["player"] = _make_cards()[: FIELD_LIMIT - 1]
        playable = public_state(state)["legal"]["playable"]

        self.assertTrue(playable[princess["uid"]])
        self.assertTrue(playable[dragon_egg["uid"]])
        self.assertFalse(playable[blacksmith["uid"]])

    def test_play_events_move_card_to_field_trigger_effect_and_then_discard(self):
        state = interaction_state()
        played = card("dragon_egg")
        state["hands"]["player"] = [played]
        state["fields"]["player"] = [card("princess")]
        state["_action_events"] = []

        _play_card(state, "player", played["uid"], {"source": "discard"})
        events = take_action_events(state)

        self.assertEqual([event["type"] for event in events], ["play", "effect", "discard"])
        self.assertTrue(all(event["card"]["uid"] == played["uid"] for event in events))
        self.assertTrue(all(event["field_slot"] == 1 for event in events))
        self.assertEqual(events[0]["source_owner"], "player")
        self.assertEqual(events[-1]["destination"], "monster_discard")
        self.assertEqual((events[-1]["source_zone"], events[-1]["destination_zone"]), ("field", "monster_discard"))

    def test_blacksmith_emits_one_visible_move_for_each_placed_card(self):
        state = interaction_state()
        blacksmith, princess, mage = card("blacksmith"), card("princess"), card("mage")
        state["hands"]["ai"] = [blacksmith, princess, mage]
        state["current_player"] = "ai"
        state["_action_events"] = []

        _play_card(state, "ai", blacksmith["uid"], {"card_uids": [princess["uid"], mage["uid"]]})
        events = take_action_events(state)
        moves = [event for event in events if event["type"] == "move"]

        self.assertEqual([event["card"]["key"] for event in moves], ["princess", "mage"])
        self.assertEqual([event["field_slot"] for event in moves], [0, 1])
        self.assertTrue(all(event["source_zone"] == "hand" and event["destination_zone"] == "field" for event in moves))
        self.assertEqual([item["key"] for item in state["fields"]["ai"]], ["princess", "mage"])

    def test_blacksmith_matches_each_crest_and_rejects_different_crests(self):
        matching_pairs = (
            ("holy_sword", "holy_grail"),
            ("dragon_egg", "dragonfire"),
            ("fire_dragon", "demon_king"),
            ("fire_dragon", "dragon_egg"),
        )
        for left_key, right_key in matching_pairs:
            with self.subTest(left=left_key, right=right_key):
                self.assertTrue(_same_mark([card(left_key), card(right_key)]))

        self.assertFalse(_same_mark([card("holy_sword"), card("dragon_egg")]))

        state = interaction_state()
        blacksmith, sword, grail = card("blacksmith"), card("holy_sword"), card("holy_grail")
        state["hands"]["player"] = [blacksmith, sword, grail]
        _play_card(state, "player", blacksmith["uid"], {"card_uids": [sword["uid"], grail["uid"]]})
        self.assertEqual(state["coins"]["player"], 1)

    def test_public_card_contract_supports_dual_crests(self):
        public = card_public(card("fire_dragon"))

        self.assertEqual(public["crests"], ["monster", "flame"])
        self.assertEqual(public["crest"], "monster")

    def test_crest_hero_rewards_targeting_monster_crest(self):
        state = interaction_state()
        hero, fire_dragon = card("hero_crest"), card("fire_dragon")
        state["hands"] = {"player": [hero], "ai": [fire_dragon]}

        _play_card(state, "player", hero["uid"], {"target_uid": fire_dragon["uid"]})

        self.assertEqual(state["coins"]["player"], 1)

    def test_player_bat_reveals_current_ai_hand_before_field_cards_return(self):
        state = interaction_state()
        bat, king, witch, princess = card("bat"), card("king"), card("witch"), card("princess")
        state["hands"] = {"player": [bat], "ai": [king, witch]}
        state["fields"]["ai"] = [princess]
        state["_action_events"] = []

        _play_card(state, "player", bat["uid"], {})
        events = take_action_events(state)

        self.assertEqual([event["type"] for event in events], ["play", "effect", "notice", "move", "discard"])
        reveal = events[2]
        self.assertEqual(reveal["title"], "查看电脑手牌")
        self.assertFalse(reveal["skippable"])
        self.assertEqual([item["key"] for item in reveal["revealed_cards"]], ["king", "witch"])
        self.assertNotIn("princess", [item["key"] for item in reveal["revealed_cards"]])
        self.assertEqual([item["key"] for item in state["hands"]["ai"]], ["king", "witch", "princess"])
        self.assertTrue(all(item["hidden"] for item in public_state(state)["hands"]["ai"]))

    def test_ai_bat_remembers_player_hand_without_revealing_it_in_events(self):
        state = interaction_state()
        bat, king, princess = card("bat"), card("king"), card("princess")
        state["current_player"] = "ai"
        state["hands"] = {"player": [king], "ai": [bat]}
        state["fields"]["player"] = [princess]
        state["_action_events"] = []

        _play_card(state, "ai", bat["uid"], {})
        events = take_action_events(state)

        self.assertEqual(state["ai_memory"]["known_player_hand"], [king["uid"], princess["uid"]])
        self.assertFalse(any("revealed_cards" in event for event in events))
        self.assertFalse(any(event["type"] == "notice" for event in events))

    def test_ai_preserves_guard_against_low_value_bat(self):
        state = interaction_state()
        bat, guard = card("bat"), card("guard")
        state["hands"] = {"player": [bat], "ai": [guard]}
        state["_action_events"] = []

        _play_card(state, "player", bat["uid"], {})
        events = take_action_events(state)

        self.assertEqual([event["type"] for event in events], ["play", "effect", "notice", "discard"])
        self.assertIn(guard, state["hands"]["ai"])
        self.assertTrue(any("revealed_cards" in event for event in events))

    def test_ai_uses_guard_against_lethal_attack_and_keeps_action_point_spent(self):
        state = interaction_state()
        dragonfire, guard, princess = card("dragonfire"), card("guard"), card("princess")
        state["hands"] = {"player": [dragonfire], "ai": [guard]}
        state["fields"]["ai"] = [princess]
        state["coins"]["player"] = 4
        state["_action_events"] = []

        _play_card(state, "player", dragonfire["uid"], {"target_uid": princess["uid"]})
        events = take_action_events(state)

        self.assertEqual(state["action_points"], 1)
        self.assertIn(dragonfire, state["fields"]["player"])
        self.assertIn(princess, state["fields"]["ai"])
        self.assertIn(guard, state["royal_discard"])
        self.assertTrue(any(event["type"] == "trigger" and event["card"]["key"] == "guard" for event in events))
        self.assertFalse(any("返还" in event["message"] for event in events))

    def test_demon_king_waits_until_guard_response_finishes(self):
        state = interaction_state()
        witch, guard, demon = card("witch"), card("guard"), card("demon_king")
        state["current_player"] = "ai"
        state["hands"] = {"player": [guard], "ai": [witch]}
        state["fields"]["ai"] = [demon]
        state["_action_events"] = []

        _play_card(state, "ai", witch["uid"], {"card_name": "公主"})

        self.assertEqual(state["pending"]["type"], "guard_trigger")
        self.assertFalse(demon["tapped"])
        self.assertEqual(state["coins"]["ai"], 0)

        _resolve_pending(state, {"choice": "pass"})

        self.assertTrue(demon["tapped"])
        self.assertEqual(state["coins"]["ai"], 1)

    def test_player_guard_reveals_before_its_effect_resolves(self):
        state = interaction_state()
        attack, guard = card("witch"), card("guard")
        state["current_player"] = "ai"
        state["hands"] = {"player": [guard], "ai": [attack]}
        state["_action_events"] = []

        _play_card(state, "ai", attack["uid"], {"card_name": "公主"})
        take_action_events(state)
        resolved = apply_action(state, {"type": "resolve", "choice": "use"})
        events = take_action_events(resolved)

        self.assertEqual([event["type"] for event in events[:4]], ["trigger", "discard", "move", "draw"])
        self.assertFalse(any("返还" in event["message"] for event in events))
        self.assertEqual(events[0]["card"]["key"], "guard")
        self.assertEqual(events[1]["card"]["key"], "guard")
        self.assertEqual(events[2]["card"]["key"], "witch")

    def test_ai_witch_miss_waits_for_player_acknowledgement_before_discard(self):
        state = interaction_state()
        witch = card("witch")
        state["current_player"] = "ai"
        state["hands"] = {"player": [card("blacksmith")], "ai": [witch]}
        state["_action_events"] = []

        _play_card(state, "ai", witch["uid"], {"card_name": "国王"})
        events = take_action_events(state)

        self.assertEqual([event["type"] for event in events], ["play", "effect", "notice", "discard"])
        notice = events[2]
        self.assertEqual(notice["title"], "对方行动")
        self.assertEqual(notice["card"]["key"], "witch")
        self.assertFalse(notice["skippable"])
        self.assertEqual(
            notice["message"],
            "电脑使用「女巫」宣言了「国王」。你的手牌和场上没有「国王」，本次效果未命中。",
        )

    def test_ai_witch_hit_emits_player_hand_to_ai_hand_move(self):
        state = interaction_state()
        witch, blacksmith = card("witch"), card("blacksmith")
        state["current_player"] = "ai"
        state["hands"] = {"player": [blacksmith], "ai": [witch]}
        state["_action_events"] = []

        _play_card(state, "ai", witch["uid"], {"card_name": "铁匠"})
        events = take_action_events(state)

        self.assertEqual([event["type"] for event in events], ["play", "effect", "notice", "move", "discard"])
        move = events[3]
        self.assertEqual(move["card"]["uid"], blacksmith["uid"])
        self.assertEqual((move["source_zone"], move["source_owner"]), ("hand", "player"))
        self.assertEqual((move["destination_zone"], move["destination_owner"]), ("hand", "ai"))
        self.assertEqual(move["hidden_card"]["uid"], blacksmith["uid"])
        self.assertFalse(state["hands"]["player"])
        self.assertEqual(state["hands"]["ai"], [blacksmith])

    def test_ai_mage_waits_for_player_choice_when_declared_level_matches(self):
        state = interaction_state()
        mage = card("mage")
        state["current_player"] = "ai"
        state["hands"] = {"player": [card("witch")], "ai": [mage]}
        state["_action_events"] = []

        _play_card(state, "ai", mage["uid"], {"number": 3})
        events = take_action_events(state)

        self.assertEqual([event["type"] for event in events], ["play", "effect"])
        self.assertEqual(state["pending"]["type"], "mage_pick")
        self.assertEqual(state["pending"]["number"], 3)
        self.assertEqual(state["pending"]["matches"], [state["hands"]["player"][0]["uid"]])
        self.assertFalse(state["fields"]["player"])
        self.assertEqual(
            set(public_state(state)["pending"]),
            {"type", "prompt", "attack_card", "number", "matches", "options"},
        )

        state["_action_events"] = []
        _resolve_pending(state, {"choice": "place", "target_uid": state["pending"]["matches"][0]})
        resolved_events = take_action_events(state)
        self.assertEqual(state["fields"]["player"][0]["key"], "witch")
        self.assertTrue(any(event["type"] == "move" and event["card"]["key"] == "witch" for event in resolved_events))
        self.assertIn(mage, state["royal_discard"])

    def test_ai_mage_allows_player_to_pass_and_gain_coin_for_ai(self):
        state = interaction_state()
        mage, witch = card("mage"), card("witch")
        state["current_player"] = "ai"
        state["hands"] = {"player": [witch], "ai": [mage]}
        state["_action_events"] = []

        _play_card(state, "ai", mage["uid"], {"number": 3})
        _resolve_pending(state, {"choice": "pass"})

        self.assertEqual(state["coins"]["ai"], 1)
        self.assertEqual(state["hands"]["player"], [witch])
        self.assertIn(mage, state["royal_discard"])

    def test_ai_mage_skips_choice_when_no_match_or_player_field_is_full(self):
        state = interaction_state()
        mage, king = card("mage"), card("king")
        state["current_player"] = "ai"
        state["hands"] = {"player": [king], "ai": [mage]}

        _play_card(state, "ai", mage["uid"], {"number": 3})

        self.assertIsNone(state["pending"])
        self.assertEqual(state["coins"]["ai"], 1)

        state = interaction_state()
        mage, witch = card("mage"), card("witch")
        state["current_player"] = "ai"
        state["hands"] = {"player": [witch], "ai": [mage]}
        state["fields"]["player"] = [
            card("princess"), card("king"), card("holy_sword"), card("holy_grail"), card("fire_dragon")
        ]

        _play_card(state, "ai", mage["uid"], {"number": 3})

        self.assertIsNone(state["pending"])
        self.assertEqual(state["coins"]["ai"], 1)
        self.assertEqual(state["hands"]["player"], [witch])

    def test_ai_targets_the_most_dangerous_public_card(self):
        state = interaction_state()
        dragonfire, princess, blacksmith = card("dragonfire"), card("princess"), card("blacksmith")
        state["hands"]["ai"] = [dragonfire]
        state["fields"]["player"] = [blacksmith, princess]
        state["coins"]["player"] = 4

        params = _ai_params(state, dragonfire)

        self.assertEqual(params["target_uid"], princess["uid"])

    def test_difficulty_switches_between_basic_and_strengthened_targeting(self):
        base = interaction_state()
        base.update({"current_player": "ai", "action_points": 1})
        dragonfire, blacksmith, princess = card("dragonfire"), card("blacksmith"), card("princess")
        base["hands"]["ai"] = [dragonfire]
        base["fields"]["player"] = [blacksmith, princess]

        easy = copy.deepcopy(base)
        easy["difficulty"] = "easy"
        _drive_ai(easy)

        hard = copy.deepcopy(base)
        hard["difficulty"] = "hard"
        _drive_ai(hard)

        legacy = copy.deepcopy(base)
        legacy.pop("difficulty")
        _drive_ai(legacy)

        self.assertIn(blacksmith["uid"], {item["uid"] for item in easy["royal_discard"]})
        self.assertIn(princess["uid"], {item["uid"] for item in hard["royal_discard"]})
        self.assertIn(princess["uid"], {item["uid"] for item in legacy["royal_discard"]})

    def test_easy_ai_uses_guard_automatically_while_hard_ai_can_save_it(self):
        base = interaction_state()
        bat, guard = card("bat"), card("guard")
        base["hands"] = {"player": [bat], "ai": [guard]}

        easy = copy.deepcopy(base)
        easy["difficulty"] = "easy"
        _play_card(easy, "player", bat["uid"], {})

        hard = copy.deepcopy(base)
        hard["difficulty"] = "hard"
        _play_card(hard, "player", bat["uid"], {})

        self.assertNotIn(guard["uid"], {item["uid"] for item in easy["hands"]["ai"]})
        self.assertEqual(len(easy["hands"]["ai"]), 1)
        self.assertIn(guard["uid"], {item["uid"] for item in easy["royal_discard"]})
        self.assertEqual([item["uid"] for item in hard["hands"]["ai"]], [guard["uid"]])

    def test_player_mage_is_playable_against_empty_hand_and_gains_coin(self):
        state = interaction_state()
        mage = card("mage")
        state["hands"]["player"] = [mage]
        state["fields"]["ai"] = _make_cards()[:FIELD_LIMIT]
        coins_before = state["coins"]["player"]

        self.assertTrue(public_state(state)["legal"]["playable"][mage["uid"]])

        _play_card(state, "player", mage["uid"], {"number": 1})

        self.assertEqual(state["coins"]["player"], coins_before + 1)
        self.assertNotIn(mage, state["hands"]["player"])
        self.assertIn(mage, state["royal_discard"])

    def test_persistent_play_stops_after_field_effect_animation(self):
        state = interaction_state()
        princess = card("princess")
        state["hands"]["player"] = [princess]
        state["_action_events"] = []

        _play_card(state, "player", princess["uid"], {})
        events = take_action_events(state)

        self.assertEqual([event["type"] for event in events], ["play", "effect"])
        self.assertEqual([event["field_slot"] for event in events], [0, 0])
        self.assertIn(princess, state["fields"]["player"])

    def test_dragonfire_animates_target_to_its_faction_discard_before_source_card(self):
        state = interaction_state()
        dragonfire, target = card("dragonfire"), card("princess")
        state["hands"]["player"] = [dragonfire]
        state["fields"]["ai"] = [card("king"), target]
        state["_action_events"] = []

        _play_card(state, "player", dragonfire["uid"], {"target_uid": target["uid"]})
        events = take_action_events(state)
        discard_events = [event for event in events if event["type"] == "discard"]

        self.assertEqual([event["card"]["uid"] for event in discard_events], [target["uid"], dragonfire["uid"]])
        self.assertEqual(discard_events[0]["source_owner"], "ai")
        self.assertEqual(discard_events[0]["field_slot"], 1)
        self.assertEqual(discard_events[0]["destination"], "royal_discard")
        self.assertEqual(discard_events[1]["source_owner"], "player")
        self.assertEqual(discard_events[1]["destination"], "monster_discard")

    def test_hero_can_use_holy_sword_when_opponent_field_is_full(self):
        state = interaction_state()
        hero, sword, hidden_target = card("hero4"), card("holy_sword"), card("skeleton")
        state["hands"]["player"] = [hero]
        state["hands"]["ai"] = [hidden_target]
        state["fields"]["player"] = [sword]
        state["fields"]["ai"] = _make_cards()[:FIELD_LIMIT]
        field_target = state["fields"]["ai"][0]

        legal = public_state(state)["legal"]
        self.assertTrue(legal["playable"][hero["uid"]])
        self.assertEqual(legal["targets"][hero["uid"]], [])
        self.assertEqual(len(legal["alternative_targets"][hero["uid"]]), FIELD_LIMIT)

        _play_card(state, "player", hero["uid"], {"use_holy_sword": True, "field_target_uid": field_target["uid"]})
        self.assertTrue(sword["tapped"])
        self.assertEqual(len(state["fields"]["ai"]), FIELD_LIMIT - 1)

    def test_attack_cannot_be_played_when_attacker_field_is_full(self):
        state = interaction_state()
        attack, guard, named_target = card("witch"), card("guard"), card("princess")
        state["current_player"] = "ai"
        state["hands"] = {"player": [guard, named_target], "ai": [attack]}
        state["fields"]["ai"] = _make_cards()[:FIELD_LIMIT]
        original = copy.deepcopy(state)

        with self.assertRaisesRegex(GameError, "当前不能打出这张牌"):
            _play_card(state, "ai", attack["uid"], {"card_name": "公主"})

        self.assertEqual(state, original)

    def test_monk_free_play_is_transactionally_blocked_when_field_is_full(self):
        state = interaction_state()
        monk, princess = card("monk"), card("princess")
        state["hands"]["player"] = [monk]
        state["fields"]["player"] = _make_cards()[:FIELD_LIMIT]
        state["royal_discard"] = [princess]
        original = copy.deepcopy(state)

        with self.assertRaisesRegex(GameError, "当前不能打出这张牌"):
            apply_action(state, {"type": "play", "card_uid": monk["uid"], "params": {"target_uid": princess["uid"], "mode": "play"}})

        self.assertEqual(state, original)

    def test_illegal_action_is_transactional(self):
        state = new_game("transaction")
        original = copy.deepcopy(state)
        with self.assertRaises(GameError):
            apply_action(state, {"type": "play", "card_uid": "missing", "params": {}})
        self.assertEqual(state, original)

    def test_fifth_coin_ends_immediately(self):
        state = new_game("victory")
        state["coins"]["player"] = 4
        _gain_coin(state, "player", 1, "测试效果")
        self.assertEqual(state["status"], "finished")
        self.assertEqual(state["winner"], "player")
        self.assertEqual(state["result_reason"], "获得第 5 枚金币")

    def test_standard_ai_and_player_can_exhaust_both_main_decks(self):
        state = new_game("autoplay")
        state = apply_action(state, {"type": "opening_complete"})
        steps = 0
        while state["status"] == "playing" and steps < 180:
            steps += 1
            if state.get("pending"):
                pending = state["pending"]
                if pending["type"] == "guard_trigger":
                    state = apply_action(state, {"type": "resolve", "choice": "pass"})
                elif pending["type"] == "mage_pick":
                    state = apply_action(state, {"type": "resolve", "choice": "pass"})
                elif pending["type"] == "discard":
                    state = apply_action(state, {"type": "resolve", "card_uids": [c["uid"] for c in state["hands"]["player"][: pending["count"]]]})
                continue
            if state["current_player"] != "player":
                self.fail("AI driver left an unresolved AI turn")
            if state["phase"] == "main" and state["action_points"] > 0:
                source = "royal" if state["royal_deck"] else "monster" if state["monster_deck"] else None
                if source:
                    state = apply_action(state, {"type": "draw", "source": source})
                else:
                    state = apply_action(state, {"type": "end_turn", "confirmed": True})
            elif state["phase"] == "main":
                state = apply_action(state, {"type": "end_turn", "confirmed": True})
        self.assertLess(steps, 180)
        self.assertEqual(state["status"], "finished")
        self.assertIn(state["result_reason"], {"获得第 5 枚金币", "皇室、魔物与酒馆牌库均已耗尽", "圣杯效果获胜"})

    def test_game_ends_only_after_all_three_draw_decks_are_empty(self):
        state = new_game("decks")
        state["royal_deck"] = []
        state["monster_deck"] = []
        self.assertGreater(len(state["tavern_deck"]) + len(state["tavern_faceup"]), 0)
        state["coins"] = {"player": 2, "ai": 1}
        _check_decks_finished(state)
        self.assertEqual(state["status"], "playing")

        state["tavern_deck"] = []
        _check_decks_finished(state)
        self.assertEqual(state["winner"], "player")
        self.assertEqual(state["result_reason"], "皇室、魔物与酒馆牌库均已耗尽")

    def test_holy_sword_is_an_explicit_alternative_to_hero_effect(self):
        state = interaction_state()
        hero, sword, hidden_target, field_target = card("hero4"), card("holy_sword"), card("skeleton"), card("bat")
        state["hands"]["player"] = [hero]
        state["hands"]["ai"] = [hidden_target]
        state["fields"]["player"] = [sword]
        state["fields"]["ai"] = [field_target]
        _play_card(state, "player", hero["uid"], {"target_uid": hidden_target["uid"]})
        self.assertFalse(sword["tapped"])
        self.assertIn(hidden_target, state["fields"]["ai"])
        self.assertIn(field_target, state["fields"]["ai"])

        state = interaction_state()
        hero, sword, hidden_target, field_target = card("hero4"), card("holy_sword"), card("skeleton"), card("bat")
        state["hands"]["player"] = [hero]
        state["hands"]["ai"] = [hidden_target]
        state["fields"]["player"] = [sword]
        state["fields"]["ai"] = [field_target]
        _play_card(state, "player", hero["uid"], {"use_holy_sword": True, "field_target_uid": field_target["uid"]})
        self.assertTrue(sword["tapped"])
        self.assertEqual(state["hands"]["ai"], [hidden_target])
        self.assertIn(field_target, state["monster_discard"])

    def test_monk_can_recover_or_free_play_a_public_discard(self):
        state = interaction_state()
        monk, princess = card("monk"), card("princess")
        state["hands"]["player"] = [monk]
        state["royal_discard"] = [princess]
        state["_action_events"] = []
        _play_card(state, "player", monk["uid"], {"target_uid": princess["uid"], "mode": "play"})
        events = take_action_events(state)
        princess_play = next(
            event for event in events
            if event["type"] == "play" and event["card"]["uid"] == princess["uid"]
        )
        self.assertIn(princess, state["fields"]["player"])
        self.assertEqual(state["action_points"], 1)
        self.assertEqual(
            (princess_play["source_zone"], princess_play["destination_zone"]),
            ("royal_discard", "field"),
        )
        self.assertFalse(any(
            event.get("card", {}).get("uid") == princess["uid"]
            and event.get("destination_zone") == "hand"
            for event in events
        ))

        state = interaction_state()
        monk, princess = card("monk"), card("princess")
        state["hands"]["player"] = [monk]
        state["royal_discard"] = [princess]
        state["_action_events"] = []
        _play_card(state, "player", monk["uid"], {"target_uid": princess["uid"], "mode": "hand"})
        events = take_action_events(state)
        princess_move = next(
            event for event in events
            if event["type"] == "move" and event["card"]["uid"] == princess["uid"]
        )
        self.assertIn(princess, state["hands"]["player"])
        self.assertEqual(
            (princess_move["source_zone"], princess_move["destination_zone"]),
            ("royal_discard", "hand"),
        )

    def test_public_state_exposes_all_legal_monk_free_play_options(self):
        state = interaction_state()
        monk, first, second = card("monk"), card("bat"), card("skeleton")
        blacksmith, mage, guard, hero, king = (
            card("blacksmith"), card("mage"), card("guard"), card("hero4"), card("king")
        )
        hidden_target = card("dragonfire")
        state["hands"]["player"] = [monk, first, second]
        state["hands"]["ai"] = [hidden_target]
        state["royal_discard"] = [blacksmith, mage, guard, hero, king]

        legal = public_state(state)["legal"]

        self.assertTrue(legal["monk_playable"][blacksmith["uid"]])
        self.assertTrue(legal["monk_playable"][mage["uid"]])
        self.assertFalse(legal["monk_playable"][guard["uid"]])
        self.assertTrue(legal["monk_playable"][hero["uid"]])
        self.assertTrue(legal["monk_playable"][king["uid"]])
        self.assertEqual(legal["monk_targets"][hero["uid"]], [hidden_target["uid"]])

    def test_monk_can_free_play_cards_that_require_additional_choices(self):
        state = interaction_state()
        monk, mage = card("monk"), card("mage")
        state["hands"]["player"] = [monk]
        state["royal_discard"] = [mage]
        resolved = apply_action(state, {
            "type": "play",
            "card_uid": monk["uid"],
            "params": {"target_uid": mage["uid"], "mode": "play", "play_params": {"number": 2}},
        })
        self.assertEqual(resolved["action_points"], 1)
        self.assertEqual({item["uid"] for item in resolved["royal_discard"]}, {monk["uid"], mage["uid"]})

        state = interaction_state()
        monk, blacksmith = card("monk"), card("blacksmith")
        first, second = card("bat"), card("skeleton")
        state["hands"]["player"] = [monk, first, second]
        state["royal_discard"] = [blacksmith]
        resolved = apply_action(state, {
            "type": "play",
            "card_uid": monk["uid"],
            "params": {
                "target_uid": blacksmith["uid"],
                "mode": "play",
                "play_params": {"card_uids": [first["uid"], second["uid"]]},
            },
        })
        self.assertEqual(resolved["action_points"], 1)
        self.assertEqual({item["uid"] for item in resolved["fields"]["player"]}, {first["uid"], second["uid"]})

        state = interaction_state()
        monk, hero, hidden_target = card("monk"), card("hero4"), card("dragonfire")
        state["hands"]["player"] = [monk]
        state["hands"]["ai"] = [hidden_target]
        state["royal_discard"] = [hero]
        resolved = apply_action(state, {
            "type": "play",
            "card_uid": monk["uid"],
            "params": {
                "target_uid": hero["uid"],
                "mode": "play",
                "play_params": {"target_uid": hidden_target["uid"]},
            },
        })
        self.assertEqual(resolved["action_points"], 1)
        self.assertIn(hidden_target["uid"], {item["uid"] for item in resolved["fields"]["ai"]})

    def test_fire_dragon_can_free_play_dragonfire_against_selected_field_card(self):
        state = interaction_state()
        fire_dragon, dragonfire, target = card("fire_dragon"), card("dragonfire"), card("skeleton")
        state["fields"]["player"] = [fire_dragon]
        state["fields"]["ai"] = [target]
        state["monster_discard"] = [dragonfire]
        state["_action_events"] = []
        _activate(state, "player", fire_dragon["uid"], {"mode": "play", "field_target_uid": target["uid"]})
        events = take_action_events(state)
        dragonfire_play = next(
            event for event in events
            if event["type"] == "play" and event["card"]["uid"] == dragonfire["uid"]
        )
        self.assertTrue(fire_dragon["tapped"])
        self.assertFalse(state["fields"]["ai"])
        self.assertEqual({item["key"] for item in state["monster_discard"]}, {"skeleton", "dragonfire"})
        self.assertEqual(
            (dragonfire_play["source_zone"], dragonfire_play["destination_zone"]),
            ("monster_discard", "field"),
        )
        self.assertFalse(any(
            event.get("card", {}).get("uid") == dragonfire["uid"]
            and event.get("destination_zone") == "hand"
            for event in events
        ))

        state = interaction_state()
        fire_dragon, dragonfire = card("fire_dragon"), card("dragonfire")
        state["fields"]["player"] = [fire_dragon]
        state["monster_discard"] = [dragonfire]
        state["_action_events"] = []
        _activate(state, "player", fire_dragon["uid"], {"mode": "hand"})
        events = take_action_events(state)
        dragonfire_move = next(
            event for event in events
            if event["type"] == "move" and event["card"]["uid"] == dragonfire["uid"]
        )
        self.assertIn(dragonfire, state["hands"]["player"])
        self.assertEqual(
            (dragonfire_move["source_zone"], dragonfire_move["destination_zone"]),
            ("monster_discard", "hand"),
        )

    def test_public_discard_lists_are_visible_without_leaking_decks(self):
        state = interaction_state()
        state["royal_discard"] = [card("king")]
        state["monster_discard"] = [card("dragonfire")]
        view = public_state(state)
        self.assertEqual(view["royal_discard"][0]["key"], "king")
        self.assertEqual(view["monster_discard"][0]["key"], "dragonfire")
        self.assertNotIn("royal_deck", view)


if __name__ == "__main__":
    unittest.main()
