import os
import re
import sqlite3
import time
import unicodedata
from datetime import date
from pathlib import Path

from .models import Game, Meta

# GAMELIBRARY_DATA_DIR lets tests run against a copy instead of the real library.
DATA_DIR = Path(os.environ.get("GAMELIBRARY_DATA_DIR") or Path(__file__).resolve().parent.parent / "data")
DB_PATH = DATA_DIR / "library.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    platform         TEXT NOT NULL,
    platform_id      TEXT NOT NULL,
    title            TEXT NOT NULL,
    playtime_minutes INTEGER,
    last_played      INTEGER,
    url              TEXT,
    cover_url        TEXT,
    developer        TEXT,
    release_year     INTEGER,  -- NULL: never looked up, 0: looked up and nothing found
    source           TEXT NOT NULL DEFAULT 'api',  -- 'api' (a store's sync) or 'manual' (added by hand)
    synced_at        INTEGER NOT NULL,
    PRIMARY KEY (platform, platform_id)
);
CREATE TABLE IF NOT EXISTS hidden (
    key   TEXT PRIMARY KEY,  -- grouping key, so it survives re-syncs
    title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tags (
    key TEXT NOT NULL,  -- grouping key, so tags survive re-syncs
    tag TEXT NOT NULL,
    PRIMARY KEY (key, tag)
);
CREATE TABLE IF NOT EXISTS status_defs (
    key   TEXT PRIMARY KEY,  -- a new status, or a built-in one whose name/color the user changed
    label TEXT NOT NULL,
    color TEXT               -- #rrggbb, or NULL for a built-in's own color
);
CREATE TABLE IF NOT EXISTS platform_defs (
    key   TEXT PRIMARY KEY,  -- the platform key games carry (lowercase); only looks and the add-game list live here
    label TEXT NOT NULL,
    color TEXT
);
CREATE TABLE IF NOT EXISTS game_status (
    key    TEXT NOT NULL,  -- grouping key; a game can have several statuses
    status TEXT NOT NULL,
    PRIMARY KEY (key, status)
);
CREATE TABLE IF NOT EXISTS ratings (
    key    TEXT PRIMARY KEY,  -- grouping key
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 10)  -- half stars: 7 = 3.5 stars
);
CREATE TABLE IF NOT EXISTS developers (
    key       TEXT PRIMARY KEY,  -- grouping key
    developer TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS release_years (
    key  TEXT PRIMARY KEY,  -- grouping key
    year INTEGER NOT NULL CHECK (year BETWEEN 1950 AND 2100)
);
CREATE TABLE IF NOT EXISTS playtimes (
    key     TEXT PRIMARY KEY,  -- grouping key
    minutes INTEGER NOT NULL CHECK (minutes >= 0)
);
CREATE TABLE IF NOT EXISTS howlongtobeat (
    key           TEXT PRIMARY KEY,  -- grouping key
    hltb_id       INTEGER NOT NULL,  -- the game's id on HowLongToBeat
    name          TEXT NOT NULL,     -- how HowLongToBeat calls it (may differ from our title)
    main_minutes  INTEGER CHECK (main_minutes  IS NULL OR main_minutes  > 0),  -- story only
    extra_minutes INTEGER CHECK (extra_minutes IS NULL OR extra_minutes > 0),  -- story + extras
    full_minutes  INTEGER CHECK (full_minutes  IS NULL OR full_minutes  > 0),  -- completionist
    checked       TEXT NOT NULL      -- ISO date of the lookup
);
CREATE TABLE IF NOT EXISTS notes (
    key  TEXT PRIMARY KEY,  -- grouping key
    note TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS covers (
    key TEXT PRIMARY KEY,  -- grouping key
    url TEXT NOT NULL      -- http(s) URL or /covers/<file> for an uploaded image
);
CREATE TABLE IF NOT EXISTS dates (
    key      TEXT PRIMARY KEY,  -- grouping key
    started  TEXT,              -- ISO dates (YYYY-MM-DD)
    finished TEXT
);
DROP TABLE IF EXISTS splits;  -- first version keyed by title, which can't tell identical titles apart
CREATE TABLE IF NOT EXISTS entry_splits (
    entry_key TEXT PRIMARY KEY  -- "platform:platform_id" of a license pulled out of its auto-group
);
CREATE INDEX IF NOT EXISTS idx_games_title ON games (title COLLATE NOCASE);
"""


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    with conn:  # first version allowed a single status per game: keep what was already set
        if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'status'").fetchone():
            conn.execute("INSERT OR IGNORE INTO game_status (key, status) SELECT key, status FROM status")
            conn.execute("DROP TABLE status")
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(games)")}
    if "cover_url" not in columns:  # database created before covers existed
        conn.execute("ALTER TABLE games ADD COLUMN cover_url TEXT")
    if "developer" not in columns:
        conn.execute("ALTER TABLE games ADD COLUMN developer TEXT")
    if "release_year" not in columns:
        conn.execute("ALTER TABLE games ADD COLUMN release_year INTEGER")
    if "source" not in columns:  # before this, nothing recorded where a row came from
        with conn:
            conn.execute("BEGIN")
            conn.execute("ALTER TABLE games ADD COLUMN source TEXT NOT NULL DEFAULT 'api'")
            # Back then only these three stores synced from an API; everything else was typed in by hand.
            conn.execute("UPDATE games SET source = 'manual' WHERE platform NOT IN ('steam', 'gog', 'epic')")
    _migrate_ratings_to_half_stars(conn)
    return conn


def _migrate_ratings_to_half_stars(conn: sqlite3.Connection) -> None:
    """Ratings used to be 1-5 whole stars; they are now 1-10 (half stars). Same grades, doubled."""
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'ratings'").fetchone()
    if not row or "BETWEEN 1 AND 5" not in row["sql"]:
        return
    with conn:
        conn.execute("BEGIN")  # DDL does not open a transaction by itself, and this must be all-or-nothing
        conn.execute("ALTER TABLE ratings RENAME TO ratings_old")
        conn.execute("CREATE TABLE ratings (key TEXT PRIMARY KEY, rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 10))")
        conn.execute("INSERT INTO ratings (key, rating) SELECT key, rating * 2 FROM ratings_old")
        conn.execute("DROP TABLE ratings_old")


def replace_platform(conn: sqlite3.Connection, platform: str, games: list[Game], source: str = "api") -> None:
    """Make the games of `platform` that came from `source` match `games` exactly.

    Rows from the other source are never touched, so a store's sync can't erase games you added by hand
    to that same store, and the other way around.
    """
    now = int(time.time())
    with conn:
        conn.execute("DELETE FROM games WHERE platform = ? AND source = ?", (platform, source))
        conn.executemany(
            # OR IGNORE: a hand-typed id that equals a real one must not break the whole sync
            "INSERT OR IGNORE INTO games (platform, platform_id, title, playtime_minutes, last_played,"
            " url, cover_url, developer, release_year, source, synced_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (g.platform, g.platform_id, g.title, g.playtime_minutes, g.last_played, g.url,
                 g.cover_url, g.developer, g.release_year, source, now)
                for g in games
            ],
        )


def hidden_keys(conn: sqlite3.Connection) -> set[str]:
    return {r["key"] for r in conn.execute("SELECT key FROM hidden")}


def set_hidden(conn: sqlite3.Connection, key: str, title: str, hidden: bool) -> None:
    with conn:
        if hidden:
            conn.execute("INSERT OR REPLACE INTO hidden (key, title) VALUES (?, ?)", (key, title))
        else:
            conn.execute("DELETE FROM hidden WHERE key = ?", (key,))


BUILTIN_STATUS_LABELS = {
    "playing": "Jogando", "played": "Jogado", "backlog": "Para jogar", "replay": "Para jogar novamente",
    "dropped": "Abandonado", "multiplayer": "Multiplayer/Co-op", "endless": "Sem fim", "unplayed": "Não jogado",
}
STATUSES = tuple(BUILTIN_STATUS_LABELS)  # the built-in ones; users can add more (status_catalog)
BUILTIN_PLATFORM_LABELS = {"steam": "Steam", "gog": "GOG", "epic": "Epic", "battlenet": "Battle.net", "amazon": "Amazon Games"}
# Spellings people naturally type, mapped to the platform keys the interface already knows.
PLATFORM_ALIASES = {"battle.net": "battlenet", "battle net": "battlenet", "amazon games": "amazon", "amazon prime gaming": "amazon"}
RESERVED_STATUS_KEYS = {"none"}  # "Sem status" in the filter
DEFAULT_COLOR = "#64748b"
MAX_LABEL = 30
MAX_CUSTOM_STATUSES = 30
MAX_PLATFORM_DEFS = 60


def platform_key(label: str) -> str:
    """The key games carry for a platform typed as `label`: lowercase, single spaces, known aliases mapped."""
    key = " ".join(str(label).lower().split())[:30]
    return PLATFORM_ALIASES.get(key, key)


def clean_label(value) -> str:
    if not isinstance(value, str):
        raise TypeError("label must be a string")
    label = " ".join(value.split())
    if not label:
        raise ValueError("Digite um nome.")
    if len(label) > MAX_LABEL:
        raise ValueError(f"O nome pode ter no máximo {MAX_LABEL} caracteres.")
    return label


def clean_color(value) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Cor inválida.")
    return value.lower()


def _defs(conn: sqlite3.Connection, table: str) -> dict[str, tuple[str, str | None]]:
    return {r["key"]: (r["label"], r["color"]) for r in conn.execute(f"SELECT key, label, color FROM {table} ORDER BY rowid")}


def status_catalog(conn: sqlite3.Connection) -> list[dict]:
    """Every status in display order: the built-in ones (with the user's changes), then the user's own."""
    defs = _defs(conn, "status_defs")
    out = [{"key": k, "label": defs.get(k, (d, None))[0], "color": defs.get(k, (d, None))[1], "builtin": True, "default_label": d}
           for k, d in BUILTIN_STATUS_LABELS.items()]
    out += [{"key": k, "label": label, "color": color, "builtin": False} for k, (label, color) in defs.items() if k not in BUILTIN_STATUS_LABELS]
    return out


def status_keys(conn: sqlite3.Connection) -> list[str]:
    return [s["key"] for s in status_catalog(conn)]


def platform_catalog(conn: sqlite3.Connection) -> list[dict]:
    """The built-in platforms (with the user's changes), then the ones the user defined."""
    defs = _defs(conn, "platform_defs")
    out = [{"key": k, "label": defs.get(k, (d, None))[0], "color": defs.get(k, (d, None))[1], "builtin": True, "default_label": d}
           for k, d in BUILTIN_PLATFORM_LABELS.items()]
    out += [{"key": k, "label": label, "color": color, "builtin": False} for k, (label, color) in defs.items() if k not in BUILTIN_PLATFORM_LABELS]
    return out


def _slug(label: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode().lower()).strip("-")[:20] or "novo"
    key, n = base, 2
    while key in taken:
        key, n = f"{base}-{n}", n + 1
    return key


def _write_def(conn: sqlite3.Connection, table: str, key: str, label: str, color: str | None, default_label: str | None) -> None:
    with conn:
        if default_label is not None and label == default_label and color is None:
            conn.execute(f"DELETE FROM {table} WHERE key = ?", (key,))  # nothing left to remember about it
        else:  # an upsert keeps the row's place in the list
            conn.execute(f"INSERT INTO {table} (key, label, color) VALUES (?, ?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET label = excluded.label, color = excluded.color", (key, label, color))


def save_status_def(conn: sqlite3.Connection, key: str | None, label, color) -> str:
    """Create a status (key None) or change the name/color of one. Returns its key."""
    label, color = clean_label(label), clean_color(color)
    catalog = status_catalog(conn)
    if label.lower() in {s["label"].lower() for s in catalog if s["key"] != key}:
        raise ValueError(f"Já existe um status chamado “{label}”.")
    if key is None:
        if sum(1 for s in catalog if not s["builtin"]) >= MAX_CUSTOM_STATUSES:
            raise ValueError("Você chegou ao limite de status próprios.")
        key = _slug(label, {s["key"] for s in catalog} | RESERVED_STATUS_KEYS)
        color = color or DEFAULT_COLOR
    else:
        current = next((s for s in catalog if s["key"] == key), None)
        if current is None:
            raise ValueError("Status não encontrado.")
        if not current["builtin"] and color is None:
            color = current["color"]  # a status of your own always has a color
    _write_def(conn, "status_defs", key, label, color, BUILTIN_STATUS_LABELS.get(key))
    return key


def delete_status_def(conn: sqlite3.Connection, key: str) -> None:
    """A built-in status goes back to its default look. One of your own can only go if no game uses it."""
    if key in BUILTIN_STATUS_LABELS:
        with conn:
            conn.execute("DELETE FROM status_defs WHERE key = ?", (key,))
        return
    if not conn.execute("SELECT 1 FROM status_defs WHERE key = ?", (key,)).fetchone():
        raise ValueError("Status não encontrado.")
    used = conn.execute("SELECT COUNT(*) FROM game_status WHERE status = ?", (key,)).fetchone()[0]
    if used:
        raise ValueError(f"Este status está em {used} jogo(s). Tire-o desses jogos antes de excluir.")
    with conn:
        conn.execute("DELETE FROM status_defs WHERE key = ?", (key,))


def save_platform_def(conn: sqlite3.Connection, key: str | None, label, color) -> str:
    """Create a platform (key None) or change how one looks. A platform's key never changes."""
    label, color = clean_label(label), clean_color(color)
    catalog = platform_catalog(conn)
    if label.lower() in {p["label"].lower() for p in catalog if p["key"] != key}:
        raise ValueError(f"Já existe uma plataforma chamada “{label}”.")
    if key is None:
        key = platform_key(label)
        if not key or key in {p["key"] for p in catalog}:
            raise ValueError(f"Já existe uma plataforma chamada “{label}”.")
        if len(catalog) - len(BUILTIN_PLATFORM_LABELS) >= MAX_PLATFORM_DEFS:
            raise ValueError("Você chegou ao limite de plataformas próprias.")
        color = color or DEFAULT_COLOR
    else:
        if not isinstance(key, str):
            raise TypeError("key must be a string")
        known = key in {p["key"] for p in catalog} or conn.execute("SELECT 1 FROM games WHERE platform = ?", (key,)).fetchone()
        if not known:
            raise ValueError("Plataforma não encontrada.")
    _write_def(conn, "platform_defs", key, label, color, BUILTIN_PLATFORM_LABELS.get(key))
    return key


def delete_platform_def(conn: sqlite3.Connection, key: str) -> None:
    """Forget the name and color you gave a platform (games keep it, with the plain look)."""
    with conn:
        conn.execute("DELETE FROM platform_defs WHERE key = ?", (key,))


def rename_tag(conn: sqlite3.Connection, old: str, new: str) -> dict:
    """Rename a tag on every game. If another tag already has that name (any capitals), they become one."""
    new = " ".join(str(new).split())[:40]
    if not new:
        raise ValueError("Digite um nome para a tag.")
    if not conn.execute("SELECT 1 FROM tags WHERE tag = ?", (old,)).fetchone():
        raise ValueError("Essa tag não existe mais.")
    merged = bool(conn.execute("SELECT 1 FROM tags WHERE lower(tag) = lower(?) AND tag != ?", (new, old)).fetchone())
    with conn:
        keys = [r[0] for r in conn.execute("SELECT DISTINCT key FROM tags WHERE tag = ? OR lower(tag) = lower(?)", (old, new))]
        for key in keys:
            conn.execute("DELETE FROM tags WHERE key = ? AND (tag = ? OR lower(tag) = lower(?))", (key, old, new))
            conn.execute("INSERT INTO tags (key, tag) VALUES (?, ?)", (key, new))
    return {"games": len(keys), "merged": merged}


def all_status(conn: sqlite3.Connection) -> dict[str, list[str]]:
    found: dict[str, set[str]] = {}
    for r in conn.execute("SELECT key, status FROM game_status"):
        found.setdefault(r["key"], set()).add(r["status"])
    order = status_keys(conn)
    return {key: [s for s in order if s in have] for key, have in found.items()}


def set_status(conn: sqlite3.Connection, key: str, statuses: list[str]) -> None:
    if not isinstance(statuses, list):
        raise TypeError("statuses must be a list")
    allowed = set(status_keys(conn))
    unknown = [s for s in statuses if s not in allowed]
    if unknown:
        raise ValueError(f"unknown status {unknown[0]!r}")
    with conn:
        conn.execute("DELETE FROM game_status WHERE key = ?", (key,))
        conn.executemany(
            "INSERT OR IGNORE INTO game_status (key, status) VALUES (?, ?)", [(key, s) for s in statuses]
        )


def all_ratings(conn: sqlite3.Connection) -> dict[str, int]:
    return {r["key"]: r["rating"] for r in conn.execute("SELECT key, rating FROM ratings")}


def set_rating(conn: sqlite3.Connection, key: str, rating: int | None) -> None:
    if rating is not None and (isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 10):
        raise ValueError("rating must be a whole number from 1 to 10 (half stars)")
    with conn:
        if rating is None:
            conn.execute("DELETE FROM ratings WHERE key = ?", (key,))
        else:
            conn.execute("INSERT OR REPLACE INTO ratings (key, rating) VALUES (?, ?)", (key, rating))


def all_developers(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["key"]: r["developer"] for r in conn.execute("SELECT key, developer FROM developers")}


def set_developer(conn: sqlite3.Connection, key: str, developer: str) -> None:
    if not isinstance(developer, str):
        raise TypeError("developer must be a string")
    developer = " ".join(developer.split())[:200]
    with conn:
        if developer:
            conn.execute("INSERT OR REPLACE INTO developers (key, developer) VALUES (?, ?)", (key, developer))
        else:  # emptying the field goes back to the automatic value
            conn.execute("DELETE FROM developers WHERE key = ?", (key,))


def all_release_years(conn: sqlite3.Connection) -> dict[str, int]:
    return {r["key"]: r["year"] for r in conn.execute("SELECT key, year FROM release_years")}


def set_release_year(conn: sqlite3.Connection, key: str, year: int | None) -> None:
    """The year typed by the user replaces the automatic one. None or "" removes it."""
    if year is not None and year != "":
        if isinstance(year, bool) or not isinstance(year, int):
            raise TypeError("year must be a whole number")
        if not 1950 <= year <= 2100:
            raise ValueError("o ano precisa estar entre 1950 e 2100")
    with conn:
        if year is None or year == "":
            conn.execute("DELETE FROM release_years WHERE key = ?", (key,))
        else:
            conn.execute("INSERT OR REPLACE INTO release_years (key, year) VALUES (?, ?)", (key, year))


def all_playtimes(conn: sqlite3.Connection) -> dict[str, int]:
    return {r["key"]: r["minutes"] for r in conn.execute("SELECT key, minutes FROM playtimes")}


def set_playtime(conn: sqlite3.Connection, key: str, hours: float | None) -> None:
    """The hours typed by the user replace the automatic total. None or "" removes them."""
    if hours is None or hours == "":
        minutes = None
    else:
        if isinstance(hours, bool) or not isinstance(hours, (int, float)):
            raise TypeError("hours must be a number")
        if not 0 <= hours <= 100000:  # also rejects NaN
            raise ValueError("as horas jogadas precisam estar entre 0 e 100000")
        minutes = round(hours * 60)
    with conn:
        if minutes is None:
            conn.execute("DELETE FROM playtimes WHERE key = ?", (key,))
        else:
            conn.execute("INSERT OR REPLACE INTO playtimes (key, minutes) VALUES (?, ?)", (key, minutes))


HLTB_FIELDS = ("hltb_id", "name", "main_minutes", "extra_minutes", "full_minutes", "checked")


def all_hltb(conn: sqlite3.Connection) -> dict[str, dict]:
    return {r["key"]: {f: r[f] for f in HLTB_FIELDS} for r in conn.execute("SELECT * FROM howlongtobeat")}


def clean_hltb(value) -> dict:
    """A HowLongToBeat result as it is stored: validated, with only the known fields. Raises like the set_* ones."""
    if not isinstance(value, dict):
        raise TypeError("hltb must be an object")
    hltb_id = value.get("hltb_id")
    if isinstance(hltb_id, bool) or not isinstance(hltb_id, int) or not 0 < hltb_id < 10**9:
        raise ValueError("id do HowLongToBeat inválido")
    name = " ".join(str(value.get("name") or "").split())[:200]
    if not name:
        raise ValueError("nome do HowLongToBeat vazio")
    record = {"hltb_id": hltb_id, "name": name}
    for field in ("main_minutes", "extra_minutes", "full_minutes"):
        minutes = value.get(field)
        if minutes is not None:
            if isinstance(minutes, bool) or not isinstance(minutes, int) or not 0 < minutes <= 100000 * 60:
                raise ValueError("tempo do HowLongToBeat inválido")
        record[field] = minutes
    checked = value.get("checked")
    try:
        record["checked"] = date.fromisoformat(checked).isoformat() if checked else date.today().isoformat()
    except (TypeError, ValueError):
        raise ValueError("data da consulta inválida") from None
    return record


def set_hltb(conn: sqlite3.Connection, key: str, value: dict | None) -> None:
    """Saves what was found on HowLongToBeat for a game. None removes it."""
    record = None if value is None else clean_hltb(value)
    with conn:
        if record is None:
            conn.execute("DELETE FROM howlongtobeat WHERE key = ?", (key,))
        else:
            conn.execute(
                "INSERT OR REPLACE INTO howlongtobeat (key, hltb_id, name, main_minutes, extra_minutes, full_minutes, checked) "
                "VALUES (:key, :hltb_id, :name, :main_minutes, :extra_minutes, :full_minutes, :checked)", {"key": key, **record})


def all_notes(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["key"]: r["note"] for r in conn.execute("SELECT key, note FROM notes")}


def set_note(conn: sqlite3.Connection, key: str, note: str) -> None:
    if not isinstance(note, str):
        raise TypeError("note must be a string")
    note = note.strip()[:20000]
    with conn:
        if note:
            conn.execute("INSERT OR REPLACE INTO notes (key, note) VALUES (?, ?)", (key, note))
        else:
            conn.execute("DELETE FROM notes WHERE key = ?", (key,))


def all_covers(conn: sqlite3.Connection) -> dict[str, str]:
    return {r["key"]: r["url"] for r in conn.execute("SELECT key, url FROM covers")}


def set_cover(conn: sqlite3.Connection, key: str, url: str | None) -> None:
    if url is not None:
        if not isinstance(url, str) or len(url) > 2000 or not url.startswith(("http://", "https://", "/covers/")):
            raise ValueError("a capa precisa ser um link http(s) ou uma imagem enviada")
    with conn:
        if url is None:
            conn.execute("DELETE FROM covers WHERE key = ?", (key,))
        else:
            conn.execute("INSERT OR REPLACE INTO covers (key, url) VALUES (?, ?)", (key, url))


def all_dates(conn: sqlite3.Connection) -> dict[str, tuple[str | None, str | None]]:
    return {r["key"]: (r["started"], r["finished"]) for r in conn.execute("SELECT key, started, finished FROM dates")}


def set_dates(conn: sqlite3.Connection, key: str, started: str | None, finished: str | None) -> None:
    def parse(value):
        if not value:
            return None
        if not isinstance(value, str):
            raise TypeError("date must be a string")
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise ValueError("data inválida") from None

    s, f = parse(started), parse(finished)
    if s and f and f < s:
        raise ValueError("a data de fim não pode ser anterior à de início")
    with conn:
        if not s and not f:
            conn.execute("DELETE FROM dates WHERE key = ?", (key,))
        else:
            conn.execute(
                "INSERT OR REPLACE INTO dates (key, started, finished) VALUES (?, ?, ?)",
                (key, s.isoformat() if s else None, f.isoformat() if f else None),
            )


def load_meta(conn: sqlite3.Connection) -> Meta:
    return Meta(
        hidden=hidden_keys(conn),
        tags=all_tags(conn),
        status=all_status(conn),
        ratings=all_ratings(conn),
        developers=all_developers(conn),
        release_years=all_release_years(conn),
        playtimes=all_playtimes(conn),
        notes=all_notes(conn),
        hltb=all_hltb(conn),
        covers=all_covers(conn),
        dates=all_dates(conn),
        splits=split_keys(conn),
    )


def entry_key(platform: str, platform_id: str) -> str:
    return f"{platform}:{platform_id}"


def split_keys(conn: sqlite3.Connection) -> set[str]:
    return {r["entry_key"] for r in conn.execute("SELECT entry_key FROM entry_splits")}


def set_split(conn: sqlite3.Connection, key: str, split: bool) -> None:
    with conn:
        if split:
            conn.execute("INSERT OR IGNORE INTO entry_splits (entry_key) VALUES (?)", (key,))
        else:
            conn.execute("DELETE FROM entry_splits WHERE entry_key = ?", (key,))


def all_tags(conn: sqlite3.Connection) -> dict[str, list[str]]:
    tags: dict[str, list[str]] = {}
    for r in conn.execute("SELECT key, tag FROM tags ORDER BY tag COLLATE NOCASE"):
        tags.setdefault(r["key"], []).append(r["tag"])
    return tags


def set_tags(conn: sqlite3.Connection, key: str, tags: list[str]) -> None:
    with conn:
        conn.execute("DELETE FROM tags WHERE key = ?", (key,))
        conn.executemany("INSERT INTO tags (key, tag) VALUES (?, ?)", [(key, t) for t in tags])


def query(conn: sqlite3.Connection, platform: str | None, search: str | None) -> list[sqlite3.Row]:
    sql = "SELECT * FROM games WHERE 1=1"
    params: list[str] = []
    if platform:
        sql += " AND platform = ?"
        params.append(platform)
    if search:
        sql += " AND title LIKE ?"
        params.append(f"%{search}%")
    sql += " ORDER BY title COLLATE NOCASE"
    return conn.execute(sql, params).fetchall()
