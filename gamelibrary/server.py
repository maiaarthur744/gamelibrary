import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import covers, hltb, net, store, transfer
from .grouping import group_games, hltb_view
from .providers import manual

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _clean_tags(raw: list) -> list[str]:
    """Trim, collapse whitespace and drop case-insensitive duplicates."""
    seen: dict[str, str] = {}
    for tag in raw:
        tag = " ".join(str(tag).split())[:40]
        if tag:
            seen.setdefault(tag.lower(), tag)
    return list(seen.values())[:30]


def _string_list(value) -> list[str] | None:
    """A list of strings, or None when the field was not sent."""
    if value is None:
        return None
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise TypeError("expected a list of strings")
    return value


def _hltb_search(query) -> list[dict]:
    """The only place where the server itself goes outside, and only because the user clicked "Buscar" on one game."""
    if not isinstance(query, str):
        raise TypeError("query must be a string")
    try:
        with net.session(), net.provider(hltb.PROVIDER):
            return hltb.search(query[:200])
    except net.BudgetExceeded:
        raise ValueError("O HowLongToBeat pediu mais consultas do que o limite de segurança permite. Tente de novo.") from None
    finally:
        net.print_summary()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._send(200, "text/html; charset=utf-8", (STATIC_DIR / "index.html").read_bytes())
        elif self.path == "/api/games":
            conn = store.connect()
            rows = conn.execute("SELECT * FROM games").fetchall()
            meta = store.load_meta(conn)
            self._send(200, "application/json", json.dumps(group_games(rows, meta)).encode())
        elif self.path == "/api/config":
            conn = store.connect()
            self._send(200, "application/json", json.dumps(
                {"statuses": store.status_catalog(conn), "platforms": store.platform_catalog(conn)}).encode())
        elif self.path.startswith("/covers/"):
            found = covers.read(self.path.removeprefix("/covers/"))
            if found:
                self._send(200, found[1], found[0], cache="public, max-age=31536000, immutable")
            else:
                self._send(404, "text/plain", b"not found")
        else:
            self._send(404, "text/plain", b"not found")

    def do_POST(self) -> None:
        # Requiring a JSON content type forces a CORS preflight, so other websites
        # open in your browser can't hide games through this localhost server.
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            self._send(400, "text/plain", b"bad request")
            return
        length = int(self.headers.get("Content-Length", 0))
        if length > 10 * 1024 * 1024:
            self._send(413, "text/plain", b"too large")
            return
        result: dict = {}
        try:
            data = json.loads(self.rfile.read(length))
            conn = store.connect()
            if self.path == "/api/export":
                result = transfer.export_data(
                    conn, keys=_string_list(data.get("keys")), platforms=_string_list(data.get("platforms")),
                    statuses=_string_list(data.get("statuses")), tags=_string_list(data.get("tags")),
                    include_aliases=data.get("include_aliases", True) is not False,
                )
            elif self.path == "/api/import/preview":
                result = transfer.preview_import(conn, data["data"], data.get("mode", "fill"))
            elif self.path == "/api/import/apply":
                result = transfer.apply_import(conn, data["data"], data.get("mode", "fill"))
            elif self.path == "/api/status-def":
                result = {"key": store.save_status_def(conn, data.get("key"), data["label"], data.get("color"))}
            elif self.path == "/api/status-def/delete":
                store.delete_status_def(conn, data["key"])
            elif self.path == "/api/platform-def":
                result = {"key": store.save_platform_def(conn, data.get("key"), data["label"], data.get("color"))}
            elif self.path == "/api/platform-def/delete":
                store.delete_platform_def(conn, data["key"])
            elif self.path == "/api/tags/rename":
                result = store.rename_tag(conn, data["from"], data["to"])
            elif self.path == "/api/tags":
                store.set_tags(conn, data["key"], _clean_tags(data.get("tags", [])))
            elif self.path == "/api/hltb/search":
                query = data["query"]
                results = _hltb_search(query)
                best = hltb.confident_match(results, query) if data.get("auto", True) is not False else None
                if best:
                    store.set_hltb(conn, data["key"], hltb.to_record(best))
                    result = {"saved": hltb_view(store.all_hltb(conn)[data["key"]]), "results": results}
                else:
                    result = {"saved": None, "results": results}
            elif self.path == "/api/hltb/choose":
                store.set_hltb(conn, data["key"], hltb.to_record(data["result"]))
                result = {"saved": hltb_view(store.all_hltb(conn)[data["key"]])}
            elif self.path == "/api/hltb/clear":
                store.set_hltb(conn, data["key"], None)
            elif self.path in ("/api/hide", "/api/unhide"):
                store.set_hidden(conn, data["key"], data.get("title", ""), self.path == "/api/hide")
            elif self.path == "/api/status":
                store.set_status(conn, data["key"], data.get("statuses", []))
            elif self.path == "/api/rating":
                store.set_rating(conn, data["key"], data.get("rating"))
            elif self.path == "/api/note":
                store.set_note(conn, data["key"], data.get("note", ""))
            elif self.path == "/api/developer":
                store.set_developer(conn, data["key"], data.get("developer", ""))
            elif self.path == "/api/release-year":
                store.set_release_year(conn, data["key"], data.get("year"))
            elif self.path == "/api/playtime":
                store.set_playtime(conn, data["key"], data.get("hours"))
            elif self.path == "/api/cover":
                store.set_cover(conn, data["key"], data.get("url"))
            elif self.path == "/api/cover/upload":
                store.set_cover(conn, data["key"], covers.save_data_url(data["data_url"]))
            elif self.path == "/api/dates":
                store.set_dates(conn, data["key"], data.get("started"), data.get("finished"))
            elif self.path == "/api/manual/add":
                manual.add_entry(
                    data["platform"], data["title"], data.get("cover_url"),
                    data.get("playtime_hours"), data.get("url"),
                )
                manual.sync(conn)
            elif self.path == "/api/manual/remove":
                manual.remove_entry(data["platform"], data["platform_id"])
                manual.sync(conn)
            elif self.path in ("/api/split", "/api/unsplit"):
                key = store.entry_key(data["platform"], data["platform_id"])
                store.set_split(conn, key, self.path == "/api/split")
            else:
                self._send(404, "text/plain", b"not found")
                return
        except ValueError as e:  # messages are written for the user and shown in the page
            self._send(400, "text/plain; charset=utf-8", str(e).encode())
            return
        except (KeyError, TypeError):
            self._send(400, "text/plain", b"bad request")
            return
        self._send(200, "application/json", json.dumps(result).encode())

    def _send(self, status: int, content_type: str, body: bytes, cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


def serve(port: int, open_browser: bool) -> None:
    # Bound to localhost only: this exposes your whole library.
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}"
    print(f"Serving on {url} (Ctrl+C to stop)")
    print("Este servidor só faz chamada externa quando você clica em \"Buscar\" (HowLongToBeat) em um jogo; fora isso, só o `sync` e os logins.")
    print("O navegador carrega as capas direto dos CDNs das lojas; isso não envolve a sua conta.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
