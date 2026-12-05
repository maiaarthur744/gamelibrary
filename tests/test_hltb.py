"""HowLongToBeat: the lookup (against a fake copy of the site), saving what it finds, the server endpoints and
export/import. Never touches the real site or the real library.

Run from the project root:  python -m unittest discover tests -v
"""
import contextlib
import io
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

from gamelibrary import grouping, hltb, net, server, store, transfer  # noqa: E402
from gamelibrary.models import Game  # noqa: E402
from gamelibrary.providers import manual  # noqa: E402
from tests.fake_hltb import FakeHltb  # noqa: E402


class World(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="gamelibrary-hltb-"))
        for target, name, value in ((store, "DB_PATH", self.dir / "library.db"), (store, "DATA_DIR", self.dir),
                                    (manual, "MANUAL_PATH", self.dir / "manual.json"),
                                    (grouping, "ALIASES_PATH", self.dir / "aliases.json"),
                                    (net, "MIN_INTERVAL", 0)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.fake = FakeHltb()
        self.addCleanup(self.fake.stop)
        patcher = mock.patch.object(hltb, "BASE_URL", self.fake.base)
        patcher.start()
        self.addCleanup(patcher.stop)
        hltb.clear_cached_endpoint()
        self.addCleanup(hltb.clear_cached_endpoint)
        self.conn = store.connect()
        store.replace_platform(self.conn, "steam", [Game("steam", "1", "Portal 2"), Game("steam", "2", "Alan Wake 2"),
                                                    Game("steam", "3", "Prey"), Game("steam", "4", "Online Only")])

    def lookup(self, terms):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), net.session(), net.provider(hltb.PROVIDER):
            return hltb.search(terms)


class Lookup(World):
    def test_it_finds_the_search_address_gets_a_token_and_returns_the_times_in_minutes(self):
        results = self.lookup("Portal 2")
        self.assertEqual(results[0]["name"], "Portal 2")
        self.assertEqual((results[0]["main"], results[0]["extra"], results[0]["full"]), (515, 826, 1380))
        self.assertEqual(self.fake.token_seen, ("tok123", "ign_abc", "val456"), "the token the site handed out is sent back")
        self.assertEqual(self.fake.last_payload["searchTerms"], ["Portal", "2"])

    def test_dlc_and_mods_come_after_the_game_and_keep_their_type(self):
        results = self.lookup("Portal 2")
        self.assertEqual([r["type"] for r in results], ["game", "dlc"])
        self.assertGreater(results[0]["similarity"], results[1]["similarity"])

    def test_zero_means_nobody_reported_it(self):
        only = self.lookup("Online Only")[0]
        self.assertEqual((only["main"], only["extra"], only["full"]), (None, None, None))

    def test_a_developer_that_is_not_text_is_ignored(self):
        self.assertEqual(self.lookup("Portal 2")[0]["developer"], "", "the site sometimes sends a number here")

    def test_a_search_with_no_results_is_an_empty_list(self):
        self.assertEqual(self.lookup("nothing here"), [])

    def test_the_search_address_is_remembered_so_the_next_lookup_is_two_requests(self):
        self.lookup("Portal 2")
        first = self.fake.count()
        self.assertGreaterEqual(first, 4, "home page, the script, token, search")
        self.lookup("Prey")
        self.assertEqual(self.fake.count() - first, 2, "token + search only")

    def test_if_the_site_moves_its_search_it_looks_again_once(self):
        self.lookup("Portal 2")
        self.fake.search_path = "/api/finder/v2"
        results = self.lookup("Portal 2")
        self.assertEqual(results[0]["name"], "Portal 2")
        self.assertEqual(self.fake.requests[-1], ("POST", "/api/finder/v2"))

    def test_a_site_that_stays_broken_gives_a_clear_message_and_a_bounded_number_of_requests(self):
        self.fake.always_404 = True
        self.fake.extra_scripts = 30
        with self.assertRaises((hltb.HltbError, net.BudgetExceeded)) as caught:
            self.lookup("Portal 2")
        self.assertLessEqual(self.fake.count(), net.BUDGETS["hltb"], "the safety ceiling holds")
        if isinstance(caught.exception, hltb.HltbError):
            self.assertIn("recusou", str(caught.exception))

    def test_a_refused_token_is_explained(self):
        self.fake.fail_init = True
        with self.assertRaisesRegex(hltb.HltbError, "recusou"):
            self.lookup("Portal 2")

    def test_an_answer_that_is_not_what_it_used_to_be_is_explained(self):
        self.fake.garbage = True
        with self.assertRaisesRegex(hltb.HltbError, "não entendi"):
            self.lookup("Portal 2")

    def test_no_internet_is_explained(self):
        self.fake.stop()
        with self.assertRaisesRegex(hltb.HltbError, "internet"):
            self.lookup("Portal 2")

    def test_an_empty_name_is_refused_before_any_request(self):
        with self.assertRaisesRegex(hltb.HltbError, "Digite"):
            self.lookup("   ™ ")
        self.assertEqual(self.fake.count(), 0)

    def test_outside_a_session_nothing_is_sent(self):
        with self.assertRaises(net.NetworkNotAllowed):
            hltb.search("Portal 2")
        self.assertEqual(self.fake.count(), 0)


class Confidence(World):
    def test_an_exact_name_is_saved_without_asking(self):
        results = self.lookup("Portal 2")
        self.assertEqual(hltb.confident_match(results, "Portal 2")["id"], 7231)

    def test_an_edition_suffix_does_not_get_in_the_way(self):
        results = self.lookup("Alan Wake 2 Deluxe Edition")
        self.assertEqual(hltb.confident_match(results, "Alan Wake 2 Deluxe Edition")["id"], 1)

    def test_two_games_with_the_same_name_are_not_guessed(self):
        results = self.lookup("Prey")
        self.assertEqual(len(results), 2)
        self.assertIsNone(hltb.confident_match(results, "Prey"))

    def test_a_close_but_different_name_is_not_guessed(self):
        results = self.lookup("Diablo")
        self.assertEqual(hltb.confident_match(results, "Diablo")["id"], 30, "the game itself, not the expansion")
        self.assertIsNone(hltb.confident_match(results[1:], "Diablo"), "the expansion alone is not a match for the base game")

    def test_no_results_is_no_match(self):
        self.assertIsNone(hltb.confident_match([], "x"))


class Saving(World):
    def test_what_is_saved_comes_back_in_the_games_list(self):
        store.set_hltb(self.conn, "portal2", {"hltb_id": 7231, "name": "Portal 2", "main_minutes": 515, "extra_minutes": 826,
                                              "full_minutes": None, "checked": "2026-03-02"})
        game = next(g for g in grouping.group_games(self.conn.execute("SELECT * FROM games").fetchall(), store.load_meta(self.conn))
                    if g["key"] == "portal2")
        self.assertEqual(game["hltb"], {"id": 7231, "name": "Portal 2", "main": 515, "extra": 826, "full": None, "checked": "2026-03-02",
                                        "url": "https://howlongtobeat.com/game/7231"})
        other = next(g for g in grouping.group_games(self.conn.execute("SELECT * FROM games").fetchall(), store.load_meta(self.conn))
                     if g["key"] == "hades" or g["key"] == "prey")
        self.assertIsNone(other["hltb"])

    def test_saving_again_replaces_and_none_removes(self):
        record = {"hltb_id": 1, "name": "A", "main_minutes": 60}
        store.set_hltb(self.conn, "portal2", record)
        store.set_hltb(self.conn, "portal2", {**record, "hltb_id": 2, "name": "B"})
        self.assertEqual(store.all_hltb(self.conn)["portal2"]["name"], "B")
        store.set_hltb(self.conn, "portal2", None)
        self.assertEqual(store.all_hltb(self.conn), {})

    def test_the_date_of_the_lookup_defaults_to_today(self):
        store.set_hltb(self.conn, "portal2", {"hltb_id": 1, "name": "A"})
        from datetime import date
        self.assertEqual(store.all_hltb(self.conn)["portal2"]["checked"], date.today().isoformat())

    def test_bad_values_are_refused_and_nothing_is_written(self):
        good = {"hltb_id": 1, "name": "A", "main_minutes": 60}
        for bad, error in (({**good, "hltb_id": 0}, ValueError), ({**good, "hltb_id": "7"}, ValueError), ({**good, "hltb_id": True}, ValueError),
                           ({**good, "name": "  "}, ValueError), ({**good, "main_minutes": 0}, ValueError),
                           ({**good, "main_minutes": -5}, ValueError), ({**good, "full_minutes": 1.5}, ValueError),
                           ({**good, "main_minutes": 10**9}, ValueError), ({**good, "checked": "yesterday"}, ValueError),
                           ("text", TypeError), ([], TypeError)):
            with self.assertRaises(error, msg=repr(bad)):
                store.set_hltb(self.conn, "portal2", bad)
        self.assertEqual(store.all_hltb(self.conn), {})

    def test_unknown_fields_are_dropped(self):
        store.set_hltb(self.conn, "portal2", {"hltb_id": 1, "name": "A", "evil": "x", "similarity": 1})
        self.assertEqual(set(store.all_hltb(self.conn)["portal2"]), set(store.HLTB_FIELDS))


class Endpoints(World):
    def setUp(self):
        super().setUp()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def call(self, path, body):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                response = urllib.request.urlopen(req)
            return response.status, json.loads(response.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def saved(self):
        return store.all_hltb(store.connect())

    def test_a_clear_match_is_saved_straight_away(self):
        status, body = self.call("/api/hltb/search", {"key": "portal2", "query": "Portal 2"})
        self.assertEqual(status, 200)
        self.assertEqual(body["saved"]["main"], 515)
        self.assertEqual(self.saved()["portal2"]["hltb_id"], 7231)
        self.assertFalse(net._active, "the network is closed again")

    def test_an_unclear_match_asks_and_saves_nothing_until_chosen(self):
        status, body = self.call("/api/hltb/search", {"key": "prey", "query": "Prey"})
        self.assertEqual((status, body["saved"], len(body["results"])), (200, None, 2))
        self.assertEqual(self.saved(), {})
        status, body = self.call("/api/hltb/choose", {"key": "prey", "result": body["results"][1]})
        self.assertEqual((status, body["saved"]["id"], body["saved"]["main"]), (200, 11, 540))
        self.assertEqual(self.saved()["prey"]["hltb_id"], 11)

    def test_searching_again_on_purpose_asks_even_when_it_is_clear(self):
        status, body = self.call("/api/hltb/search", {"key": "portal2", "query": "Portal 2", "auto": False})
        self.assertEqual((status, body["saved"]), (200, None))
        self.assertEqual(self.saved(), {})
        self.assertEqual(body["results"][0]["id"], 7231)

    def test_remove(self):
        self.call("/api/hltb/search", {"key": "portal2", "query": "Portal 2"})
        self.assertEqual(self.call("/api/hltb/clear", {"key": "portal2"})[0], 200)
        self.assertEqual(self.saved(), {})

    def test_a_lookup_that_fails_says_why_and_changes_nothing(self):
        self.fake.fail_init = True
        status, message = self.call("/api/hltb/search", {"key": "portal2", "query": "Portal 2"})
        self.assertEqual(status, 400)
        self.assertIn("HowLongToBeat", message)
        self.assertEqual(self.saved(), {})
        self.assertFalse(net._active)

    def test_a_site_that_keeps_failing_is_cut_off_by_the_safety_limit_with_a_clear_message(self):
        self.fake.always_404 = True
        self.fake.extra_scripts = 30
        status, message = self.call("/api/hltb/search", {"key": "portal2", "query": "Portal 2"})
        self.assertEqual(status, 400)
        self.assertIn("limite", message)
        self.assertLessEqual(self.fake.count(), net.BUDGETS["hltb"])
        self.assertFalse(net._active)

    def test_a_choice_with_nonsense_is_refused(self):
        for result in ({"id": "x", "name": "A"}, {"id": 5, "name": ""}, {"id": 5, "name": "A", "main": -1}, "text", None):
            status, _ = self.call("/api/hltb/choose", {"key": "portal2", "result": result})
            self.assertEqual(status, 400, repr(result))
        self.assertEqual(self.saved(), {})

    def test_a_missing_name_to_search_is_refused(self):
        self.assertEqual(self.call("/api/hltb/search", {"key": "portal2"})[0], 400)
        self.assertEqual(self.call("/api/hltb/search", {"key": "portal2", "query": 5})[0], 400)

    def test_choosing_and_removing_never_go_outside(self):
        boom = AssertionError("outside request")
        with mock.patch("httpx.get", side_effect=boom), mock.patch("httpx.post", side_effect=boom):
            result = {"id": 5, "name": "A", "main": 60, "extra": None, "full": None}
            self.assertEqual(self.call("/api/hltb/choose", {"key": "portal2", "result": result})[0], 200)
            self.assertEqual(self.call("/api/hltb/clear", {"key": "portal2"})[0], 200)

    def test_the_game_list_does_not_go_outside_either(self):
        boom = AssertionError("outside request")
        with mock.patch("httpx.get", side_effect=boom), mock.patch("httpx.post", side_effect=boom):
            self.assertEqual(urllib.request.urlopen(self.base + "/api/games").status, 200)


class ExportImport(World):
    def setUp(self):
        super().setUp()
        self.record = {"hltb_id": 7231, "name": "Portal 2", "main_minutes": 515, "extra_minutes": 826, "full_minutes": 1380, "checked": "2026-03-02"}

    def group(self, data, key="portal2"):
        return next(g for g in data["groups"] if g["key"] == key)

    def second_computer(self):
        other = Path(tempfile.mkdtemp(prefix="gamelibrary-hltb-other-"))
        patchers = [mock.patch.object(store, "DB_PATH", other / "library.db"), mock.patch.object(store, "DATA_DIR", other),
                    mock.patch.object(manual, "MANUAL_PATH", other / "manual.json"),
                    mock.patch.object(grouping, "ALIASES_PATH", other / "aliases.json")]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)
        conn = store.connect()
        store.replace_platform(conn, "steam", [Game("steam", "1", "Portal 2")])
        return conn

    def test_the_times_are_exported(self):
        store.set_hltb(self.conn, "portal2", self.record)
        data = transfer.export_data(self.conn)
        self.assertEqual(self.group(data)["hltb"], self.record)

    def test_a_game_with_only_times_is_still_exported(self):
        store.set_hltb(self.conn, "ghostgame", self.record)
        self.assertIn("ghostgame", [g["key"] for g in transfer.export_data(self.conn)["groups"]])

    def test_they_arrive_on_another_computer(self):
        store.set_hltb(self.conn, "portal2", self.record)
        data = json.loads(json.dumps(transfer.export_data(self.conn)))
        other = self.second_computer()
        report = transfer.apply_import(other, data, "fill")
        self.assertEqual(store.all_hltb(other)["portal2"], self.record)
        self.assertEqual(report["fields"]["written"], 1)

    def test_fill_keeps_what_is_here_and_overwrite_replaces_it(self):
        store.set_hltb(self.conn, "portal2", self.record)
        data = json.loads(json.dumps(transfer.export_data(self.conn)))
        other = self.second_computer()
        local = {**self.record, "hltb_id": 99, "name": "Portal 2 (other)", "main_minutes": 1}
        store.set_hltb(other, "portal2", local)
        report = transfer.apply_import(other, data, "fill")
        self.assertEqual(store.all_hltb(other)["portal2"]["hltb_id"], 99)
        self.assertEqual((report["fields"]["kept_local"], report["conflicts"][0]["field"]), (1, "hltb"))
        transfer.apply_import(other, data, "overwrite")
        self.assertEqual(store.all_hltb(other)["portal2"]["hltb_id"], 7231)

    def test_the_same_game_looked_up_on_another_day_counts_as_unchanged(self):
        store.set_hltb(self.conn, "portal2", self.record)
        data = json.loads(json.dumps(transfer.export_data(self.conn)))
        other = self.second_computer()
        store.set_hltb(other, "portal2", {**self.record, "checked": "2025-01-01"})
        report = transfer.apply_import(other, data, "overwrite")
        self.assertEqual((report["fields"]["unchanged"], report["fields"]["overwritten"]), (1, 0))
        self.assertEqual(store.all_hltb(other)["portal2"]["checked"], "2025-01-01")

    def test_an_invalid_block_is_skipped_with_a_warning_and_the_rest_still_imports(self):
        data = {"format": transfer.FORMAT, "version": transfer.VERSION,
                "groups": [{"key": "portal2", "title": "Portal 2", "hltb": {"hltb_id": "x", "name": "A"}, "rating": 8}]}
        other = self.second_computer()
        report = transfer.apply_import(other, data, "fill")
        self.assertEqual(store.all_hltb(other), {})
        self.assertEqual(store.all_ratings(other)["portal2"], 8)
        self.assertEqual(report["fields"]["skipped_invalid"], 1)
        self.assertTrue(any("hltb" in w for w in report["warnings"]))

    def test_the_preview_writes_nothing(self):
        store.set_hltb(self.conn, "portal2", self.record)
        data = json.loads(json.dumps(transfer.export_data(self.conn)))
        other = self.second_computer()
        report = transfer.preview_import(other, data, "fill")
        self.assertEqual(report["fields"]["written"], 1)
        self.assertEqual(store.all_hltb(other), {})


if __name__ == "__main__":
    unittest.main()
