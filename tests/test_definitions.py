"""Statuses and platforms you can add and edit, tag renaming, and the config endpoint. Temporary data only.

Run from the project root:  python -m unittest discover tests -v
"""
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

os.environ.setdefault("GAMELIBRARY_DATA_DIR", tempfile.mkdtemp(prefix="gamelibrary-test-"))

from gamelibrary import grouping, server, store, transfer  # noqa: E402
from gamelibrary.models import Game  # noqa: E402
from gamelibrary.providers import manual  # noqa: E402


class World(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="gamelibrary-defs-"))
        for target, name, value in ((store, "DB_PATH", self.dir / "library.db"), (store, "DATA_DIR", self.dir),
                                    (manual, "MANUAL_PATH", self.dir / "manual.json"),
                                    (grouping, "ALIASES_PATH", self.dir / "aliases.json")):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.conn = store.connect()
        store.replace_platform(self.conn, "steam", [Game("steam", "1", "Portal 2"), Game("steam", "2", "Hades")])
        store.replace_platform(self.conn, "pirata", [Game("pirata", "x", "Old Game")], source="manual")


class Statuses(World):
    def labels(self):
        return [(s["key"], s["label"]) for s in store.status_catalog(self.conn)]

    def test_the_built_in_statuses_come_first_with_their_default_names(self):
        catalog = store.status_catalog(self.conn)
        self.assertEqual([s["key"] for s in catalog], list(store.STATUSES))
        self.assertTrue(all(s["builtin"] and s["color"] is None and s["label"] == s["default_label"] for s in catalog))

    def test_a_new_status_is_added_after_the_built_in_ones_with_a_key_made_from_its_name(self):
        key = store.save_status_def(self.conn, None, "  Platinado  ", "#10B981")
        self.assertEqual(key, "platinado")
        last = store.status_catalog(self.conn)[-1]
        self.assertEqual((last["key"], last["label"], last["color"], last["builtin"]), ("platinado", "Platinado", "#10b981", False))
        self.assertEqual(store.save_status_def(self.conn, None, "Zerado 100%", None), "zerado-100", "accents and symbols are cleaned")
        self.assertEqual(store.status_catalog(self.conn)[-1]["color"], store.DEFAULT_COLOR, "a color is picked when none is given")
        self.assertEqual(store.save_status_def(self.conn, None, "Pausado", "#3b82f6"), "pausado")
        self.assertEqual([s["key"] for s in store.status_catalog(self.conn)][-3:], ["platinado", "zerado-100", "pausado"], "in creation order")

    def test_two_names_that_make_the_same_key_still_get_different_keys(self):
        a = store.save_status_def(self.conn, None, "Café!", None)
        b = store.save_status_def(self.conn, None, "Cafe?", None)
        self.assertEqual((a, b), ("cafe", "cafe-2"))

    def test_the_name_none_cannot_clash_with_the_no_status_filter(self):
        self.assertNotEqual(store.save_status_def(self.conn, None, "none", None), "none")

    def test_names_must_be_unique_ignoring_capitals_and_built_in_names_count(self):
        store.save_status_def(self.conn, None, "Platinado", None)
        for label in ("platinado", "PLATINADO", "jogado", "Para Jogar"):
            with self.assertRaises(ValueError, msg=label):
                store.save_status_def(self.conn, None, label, None)
        store.save_status_def(self.conn, "platinado", "Platinado", "#ef4444")  # keeping its own name is fine

    def test_bad_input_is_refused_with_a_readable_message(self):
        for label in ("", "   ", "x" * 31):
            with self.assertRaises(ValueError, msg=repr(label)):
                store.save_status_def(self.conn, None, label, None)
        for color in ("red", "#12345", "#gggggg", "123456", "#1234567"):
            with self.assertRaises(ValueError, msg=color):
                store.save_status_def(self.conn, None, "Ok", color)
        with self.assertRaises(TypeError):
            store.save_status_def(self.conn, None, 5, None)
        with self.assertRaises(ValueError):
            store.save_status_def(self.conn, "does-not-exist", "Name", None)

    def test_a_built_in_status_can_be_renamed_and_recolored_and_restored(self):
        store.save_status_def(self.conn, "played", "Zerado", "#ef4444")
        played = next(s for s in store.status_catalog(self.conn) if s["key"] == "played")
        self.assertEqual((played["label"], played["color"], played["builtin"], played["default_label"]), ("Zerado", "#ef4444", True, "Jogado"))
        self.assertEqual([s["key"] for s in store.status_catalog(self.conn)][:2], ["playing", "played"], "it keeps its place")
        store.delete_status_def(self.conn, "played")
        played = next(s for s in store.status_catalog(self.conn) if s["key"] == "played")
        self.assertEqual((played["label"], played["color"]), ("Jogado", None))

    def test_changing_nothing_from_the_default_leaves_no_trace(self):
        store.save_status_def(self.conn, "played", "Jogado", None)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM status_defs").fetchone()[0], 0)

    def test_renaming_a_status_keeps_it_on_the_games_that_have_it(self):
        store.set_status(self.conn, "portal2", ["played"])
        store.save_status_def(self.conn, "played", "Zerado", None)
        self.assertEqual(store.all_status(self.conn), {"portal2": ["played"]})

    def test_a_new_status_can_be_put_on_games_and_comes_back_in_display_order(self):
        key = store.save_status_def(self.conn, None, "Platinado", "#10b981")
        store.set_status(self.conn, "portal2", [key, "played"])
        self.assertEqual(store.all_status(self.conn), {"portal2": ["played", key]}, "built-in first, yours after")
        with self.assertRaises(ValueError):
            store.set_status(self.conn, "portal2", ["made-up"])

    def test_deleting_one_of_your_statuses(self):
        key = store.save_status_def(self.conn, None, "Platinado", None)
        store.set_status(self.conn, "portal2", [key])
        store.set_status(self.conn, "hades", [key])
        with self.assertRaises(ValueError) as cm:
            store.delete_status_def(self.conn, key)
        self.assertIn("2 jogo(s)", str(cm.exception))
        self.assertIn(key, store.status_keys(self.conn), "refused: nothing was deleted")
        store.set_status(self.conn, "portal2", [])
        store.set_status(self.conn, "hades", [])
        store.delete_status_def(self.conn, key)
        self.assertNotIn(key, store.status_keys(self.conn))
        with self.assertRaises(ValueError):
            store.delete_status_def(self.conn, key)

    def test_there_is_a_limit_on_how_many_you_can_add(self):
        for i in range(store.MAX_CUSTOM_STATUSES):
            store.save_status_def(self.conn, None, f"Status {i}", None)
        with self.assertRaises(ValueError):
            store.save_status_def(self.conn, None, "One too many", None)


class Platforms(World):
    def test_the_built_in_platforms_and_their_names(self):
        catalog = store.platform_catalog(self.conn)
        self.assertEqual([(p["key"], p["label"]) for p in catalog],
                         [("steam", "Steam"), ("gog", "GOG"), ("epic", "Epic"), ("battlenet", "Battle.net"), ("amazon", "Amazon Games")])

    def test_a_new_platform_gets_the_key_games_would_carry_for_that_name(self):
        key = store.save_platform_def(self.conn, None, "  Nintendo   Switch ", "#ef4444")
        self.assertEqual(key, "nintendo switch")
        self.assertEqual(key, manual.add_entry("Nintendo Switch", "Zelda")["platform"], "the add-game form would use the very same key")
        last = store.platform_catalog(self.conn)[-1]
        self.assertEqual((last["label"], last["color"], last["builtin"]), ("Nintendo Switch", "#ef4444", False))

    def test_names_that_mean_an_existing_platform_are_refused(self):
        store.save_platform_def(self.conn, None, "Xbox", None)
        for label in ("xbox", "XBOX", "Steam", "Amazon Games"):
            with self.assertRaises(ValueError, msg=label):
                store.save_platform_def(self.conn, None, label, None)
        with self.assertRaises(ValueError):
            store.save_platform_def(self.conn, None, "Battle Net", None)  # an alias of battlenet

    def test_a_platform_that_only_exists_through_its_games_can_be_given_a_name_and_color(self):
        store.save_platform_def(self.conn, "pirata", "Pirata", "#8b5cf6")
        self.assertEqual(store.platform_catalog(self.conn)[-1]["key"], "pirata")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM games WHERE platform = 'pirata'").fetchone()[0], 1, "its games are untouched")

    def test_unknown_platforms_cannot_be_edited_out_of_thin_air(self):
        with self.assertRaises(ValueError):
            store.save_platform_def(self.conn, "nothing-here", "Name", None)

    def test_editing_a_built_in_and_restoring_it(self):
        store.save_platform_def(self.conn, "steam", "Steam (PC)", "#1d4ed8")
        steam = store.platform_catalog(self.conn)[0]
        self.assertEqual((steam["label"], steam["color"], steam["default_label"]), ("Steam (PC)", "#1d4ed8", "Steam"))
        store.delete_platform_def(self.conn, "steam")
        self.assertEqual(store.platform_catalog(self.conn)[0]["label"], "Steam")

    def test_removing_the_definition_of_a_platform_in_use_never_touches_its_games(self):
        store.save_platform_def(self.conn, "pirata", "Pirata", "#8b5cf6")
        store.delete_platform_def(self.conn, "pirata")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM games WHERE platform = 'pirata'").fetchone()[0], 1)

    def test_validation(self):
        for bad in ("", "x" * 31):
            with self.assertRaises(ValueError):
                store.save_platform_def(self.conn, None, bad, None)
        with self.assertRaises(ValueError):
            store.save_platform_def(self.conn, None, "Ok", "blue")
        with self.assertRaises(TypeError):
            store.save_platform_def(self.conn, 5, "Ok", None)


class RenamingTags(World):
    def setUp(self):
        super().setUp()
        store.set_tags(self.conn, "portal2", ["coop", "puzzle"])
        store.set_tags(self.conn, "hades", ["Coop", "roguelike"])
        store.set_tags(self.conn, "oldgame", ["retro"])

    def tags(self):
        return store.all_tags(self.conn)

    def test_a_tag_is_renamed_on_every_game_that_has_it(self):
        result = store.rename_tag(self.conn, "puzzle", "quebra-cabeça")
        self.assertEqual(result, {"games": 1, "merged": False})
        self.assertEqual(self.tags()["portal2"], ["coop", "quebra-cabeça"])
        self.assertEqual(self.tags()["hades"], ["Coop", "roguelike"], "other games are untouched")

    def test_a_name_that_already_exists_makes_the_two_one_tag_with_the_spelling_you_typed(self):
        result = store.rename_tag(self.conn, "retro", "Coop")
        self.assertEqual(result, {"games": 3, "merged": True}, "retro, plus the two games that already had Coop in some capitals")
        self.assertEqual(self.tags(), {"portal2": ["Coop", "puzzle"], "hades": ["Coop", "roguelike"], "oldgame": ["Coop"]})

    def test_a_game_that_had_both_ends_up_with_the_tag_once(self):
        store.set_tags(self.conn, "portal2", ["coop", "puzzle", "multi"])
        store.rename_tag(self.conn, "multi", "puzzle")
        self.assertEqual(self.tags()["portal2"], ["coop", "puzzle"])

    def test_changing_only_the_capitals(self):
        store.rename_tag(self.conn, "coop", "Coop")
        self.assertEqual(self.tags()["portal2"], ["Coop", "puzzle"])
        self.assertEqual(self.tags()["hades"], ["Coop", "roguelike"])

    def test_the_new_name_is_cleaned_like_any_tag(self):
        store.rename_tag(self.conn, "puzzle", "  muito    bom  ")
        self.assertIn("muito bom", self.tags()["portal2"])
        store.rename_tag(self.conn, "muito bom", "x" * 60)
        self.assertIn("x" * 40, self.tags()["portal2"])

    def test_refusals(self):
        for new in ("", "   "):
            with self.assertRaises(ValueError):
                store.rename_tag(self.conn, "puzzle", new)
        with self.assertRaises(ValueError):
            store.rename_tag(self.conn, "does not exist", "x")
        self.assertEqual(self.tags()["portal2"], ["coop", "puzzle"])

    def test_renaming_to_itself_changes_nothing(self):
        before = self.tags()
        store.rename_tag(self.conn, "puzzle", "puzzle")
        self.assertEqual(self.tags(), before)


class Endpoints(World):
    def setUp(self):
        super().setUp()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.shutdown)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def call(self, path, body=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"} if body is not None else {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def test_config_lists_every_status_and_platform_with_how_they_look(self):
        status, config = self.call("/api/config")
        self.assertEqual(status, 200)
        self.assertEqual([s["key"] for s in config["statuses"]], list(store.STATUSES))
        self.assertEqual([p["key"] for p in config["platforms"]], ["steam", "gog", "epic", "battlenet", "amazon"])
        self.call("/api/status-def", {"label": "Platinado", "color": "#10b981"})
        self.assertEqual(self.call("/api/config")[1]["statuses"][-1]["label"], "Platinado")

    def test_a_status_created_over_http_can_be_used_right_away(self):
        status, created = self.call("/api/status-def", {"label": "Platinado", "color": "#10b981"})
        self.assertEqual((status, created), (200, {"key": "platinado"}))
        self.assertEqual(self.call("/api/status", {"key": "portal2", "statuses": ["platinado", "played"]})[0], 200)
        self.assertEqual(store.all_status(self.conn), {"portal2": ["played", "platinado"]})
        status, text = self.call("/api/status-def/delete", {"key": "platinado"})
        self.assertEqual((status, text), (400, "Este status está em 1 jogo(s). Tire-o desses jogos antes de excluir."))

    def test_messages_reach_the_page_in_portuguese(self):
        self.call("/api/status-def", {"label": "Platinado"})
        self.assertEqual(self.call("/api/status-def", {"label": "platinado"}), (400, "Já existe um status chamado “platinado”."))
        self.assertEqual(self.call("/api/status-def", {"label": ""}), (400, "Digite um nome."))
        self.assertEqual(self.call("/api/status-def", {"label": "Ok", "color": "azul"}), (400, "Cor inválida."))
        self.assertEqual(self.call("/api/platform-def", {"label": "Steam"}), (400, "Já existe uma plataforma chamada “Steam”."))
        self.assertEqual(self.call("/api/status-def", {})[0], 400, "a missing label")

    def test_platforms_over_http(self):
        self.assertEqual(self.call("/api/platform-def", {"label": "Xbox", "color": "#10b981"}), (200, {"key": "xbox"}))
        self.assertEqual(self.call("/api/platform-def", {"key": "xbox", "label": "Xbox Series", "color": "#10b981"}), (200, {"key": "xbox"}))
        self.assertEqual(self.call("/api/config")[1]["platforms"][-1]["label"], "Xbox Series")
        self.assertEqual(self.call("/api/platform-def/delete", {"key": "xbox"})[0], 200)
        self.assertEqual(len(self.call("/api/config")[1]["platforms"]), 5)

    def test_renaming_a_tag_over_http(self):
        store.set_tags(self.conn, "portal2", ["coop"])
        self.assertEqual(self.call("/api/tags/rename", {"from": "coop", "to": "cooperativo"}), (200, {"games": 1, "merged": False}))
        self.assertEqual(store.all_tags(self.conn), {"portal2": ["cooperativo"]})
        self.assertEqual(self.call("/api/tags/rename", {"from": "nope", "to": "x"}), (400, "Essa tag não existe mais."))
        self.assertEqual(self.call("/api/tags/rename", {"from": "cooperativo"})[0], 400)


class ExportAndImport(World):
    def test_a_status_you_created_survives_a_trip_to_another_computer(self):
        key = store.save_status_def(self.conn, None, "Platinado", "#10b981")
        store.save_status_def(self.conn, "played", "Zerado", "#ef4444")
        store.save_platform_def(self.conn, None, "Xbox", "#22c55e")
        store.set_status(self.conn, "portal2", ["played", key])
        data = transfer.export_data(self.conn)
        self.assertEqual({d["key"] for d in data["status_defs"]}, {"platinado", "played"})
        self.assertEqual([d["key"] for d in data["platform_defs"]], ["xbox"])
        self.assertEqual(data["summary"]["definitions"], 3)

        # the other computer: same games, nothing else
        for table in ("game_status", "status_defs", "platform_defs"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()
        report = transfer.apply_import(self.conn, data, "fill")
        self.assertEqual(report["definitions"], {"added": 3, "already_there": 0, "updated": 0, "invalid": 0})
        self.assertEqual(store.all_status(self.conn), {"portal2": ["played", "platinado"]}, "the group could use the new status")
        names = {s["key"]: (s["label"], s["color"]) for s in store.status_catalog(self.conn)}
        self.assertEqual((names["platinado"], names["played"]), (("Platinado", "#10b981"), ("Zerado", "#ef4444")))
        self.assertEqual(store.platform_catalog(self.conn)[-1]["label"], "Xbox")

    def test_without_the_definition_a_custom_status_is_skipped_with_a_warning_instead_of_failing(self):
        key = store.save_status_def(self.conn, None, "Platinado", None)
        store.set_status(self.conn, "portal2", [key])
        data = transfer.export_data(self.conn)
        data["status_defs"] = []  # a file from somewhere that lost them
        self.conn.execute("DELETE FROM game_status")
        self.conn.execute("DELETE FROM status_defs")
        self.conn.commit()
        report = transfer.apply_import(self.conn, data, "fill")
        self.assertEqual(store.all_status(self.conn), {})
        self.assertEqual(report["fields"]["skipped_invalid"], 1)

    def test_names_that_exist_here_are_kept_unless_the_mode_is_overwrite(self):
        store.save_status_def(self.conn, "played", "Zerado", "#ef4444")
        data = transfer.export_data(self.conn)
        store.save_status_def(self.conn, "played", "Terminado", "#3b82f6")  # this computer's own choice
        fill = transfer.preview_import(self.conn, data, "fill")
        self.assertEqual((fill["definitions"]["already_there"], fill["definitions"]["updated"]), (1, 0))
        report = transfer.apply_import(self.conn, data, "fill")
        self.assertEqual(next(s for s in store.status_catalog(self.conn) if s["key"] == "played")["label"], "Terminado")
        report = transfer.apply_import(self.conn, data, "overwrite")
        self.assertEqual(report["definitions"]["updated"], 1)
        self.assertEqual(next(s for s in store.status_catalog(self.conn) if s["key"] == "played")["label"], "Zerado")

    def test_importing_the_same_definitions_twice_changes_nothing(self):
        store.save_status_def(self.conn, None, "Platinado", "#10b981")
        data = transfer.export_data(self.conn)
        before = [s["label"] for s in store.status_catalog(self.conn)]
        report = transfer.apply_import(self.conn, data, "overwrite")
        self.assertEqual(report["definitions"], {"added": 0, "already_there": 1, "updated": 0, "invalid": 0})
        self.assertEqual([s["label"] for s in store.status_catalog(self.conn)], before)

    def test_bad_definitions_in_a_file_are_ignored_not_trusted(self):
        data = transfer.export_data(self.conn)
        data["status_defs"] = [{"key": "ok-one", "label": "Fine", "color": "#10b981"}, {"key": "Bad Key!", "label": "x"},
                               {"key": "none", "label": "Sem status"}, {"key": "z", "label": "<script>" + "x" * 40}, {"key": "c", "label": "Cor", "color": "red"},
                               "junk", {"label": "no key"}, {"key": "played", "label": "Jogando"}]  # a name that belongs to another key
        data["platform_defs"] = [{"key": "Xbox One", "label": "Xbox One", "color": "#22c55e"}, {"key": "", "label": "x"}, {"key": "steam", "label": "Epic"}]
        report = transfer.apply_import(self.conn, data, "fill")
        self.assertEqual(report["definitions"]["added"], 2)
        self.assertEqual(report["definitions"]["invalid"], 9, "7 bad statuses (key, reserved, long label, color, junk, no key, duplicate name) + 2 bad platforms")
        self.assertIn("ok-one", store.status_keys(self.conn))
        self.assertNotIn("none", store.status_keys(self.conn))
        self.assertEqual(store.platform_catalog(self.conn)[-1]["key"], "xbox one")


if __name__ == "__main__":
    unittest.main()
