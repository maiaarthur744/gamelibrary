"""A stand-in for the HowLongToBeat website, for tests: the home page, one script that names the search address,
the token endpoint and the search. It answers like the real site did when this was written, and records
every request so tests can count them."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

H = 3600  # the site sends seconds


def game(game_id, name, main=0, plus=0, full=0, kind="game", year=2011, dev=None):
    return {"game_id": game_id, "game_name": name, "game_alias": "", "game_type": kind, "comp_main": main,
            "comp_plus": plus, "comp_100": full, "release_world": year, **({"profile_dev": dev} if dev is not None else {})}


CATALOG = {
    "portal 2": [game(7231, "Portal 2", 30900, 49560, 82800, dev=1234), game(7232, "Portal 2: Peer Review", 11760, 11940, 12000, "dlc")],
    "alan wake 2 deluxe edition": [game(1, "Alan Wake 2", 17 * H, 20 * H, 29 * H, year=2023)],
    "prey": [game(10, "Prey", 11 * H, 14 * H, 25 * H, year=2017), game(11, "Prey", 9 * H, 11 * H, 19 * H, year=2006)],
    "online only": [game(20, "Online Only", 0, 0, 0, year=2020)],
    "diablo": [game(30, "Diablo", 4 * H, 5 * H, 9 * H, year=1996), game(31, "Diablo: Hellfire", 3 * H, 0, 0, "dlc", 1997)],
    "nothing here": [],
}


class FakeHltb:
    def __init__(self):
        self.requests = []          # (method, path)
        self.search_path = "/api/search/site"
        self.fail_init = False      # token endpoint answers 500
        self.garbage = False        # search answers something that is not JSON
        self.always_404 = False     # the search address never works (the site changed)
        self.extra_scripts = 1      # how many script files the home page lists (the right one is the last)
        self.token_seen = None
        self.last_payload = None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self, status, body, kind="application/json"):
                data = body if isinstance(body, bytes) else body.encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                path = self.path.split("?")[0]
                outer.requests.append(("GET", path))
                if path == "/":
                    tags = "".join(f'<script src="/_next/static/chunks/s{i}.js"></script>' for i in range(outer.extra_scripts))
                    self._send(200, f"<html><head>{tags}</head><body>hi</body></html>", "text/html")
                elif path.startswith("/_next/static/chunks/s"):
                    last = path == f"/_next/static/chunks/s{outer.extra_scripts - 1}.js"
                    code = ("var x=1;" if not last else
                            f'var go=()=>fetch("{outer.search_path}",{{method:"POST",headers:{{"content-type":"application/json"}}}});')
                    self._send(200, code, "application/javascript")
                elif path == outer.search_path + "/init":
                    if outer.fail_init:
                        self._send(500, "boom", "text/plain")
                    else:
                        self._send(200, json.dumps({"token": "tok123", "hpKey": "ign_abc", "hpVal": "val456"}))
                else:
                    self._send(404, "nope", "text/plain")

            def do_POST(self):
                path = self.path.split("?")[0]
                outer.requests.append(("POST", path))
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                outer.last_payload = body
                outer.token_seen = (self.headers.get("x-auth-token"), self.headers.get("x-hp-key"), self.headers.get("x-hp-val"))
                if outer.always_404 or path != outer.search_path:
                    return self._send(404, "nope", "text/plain")
                if outer.garbage:
                    return self._send(200, "<html>not json</html>", "text/html")
                if body.get("ign_abc") != "val456" or self.headers.get("x-auth-token") != "tok123":
                    return self._send(403, "no token", "text/plain")
                terms = " ".join(body.get("searchTerms", [])).lower()
                self._send(200, json.dumps({"data": CATALOG.get(terms, [])}))

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def count(self, method=None):
        return len([r for r in self.requests if method in (None, r[0])])
