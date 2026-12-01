"""Datenhaltung (SQLite) für den Urlaubsplaner."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import secrets
import sqlite3
from pathlib import Path

APP_NAME = "Urlaubsplaner"

SCHEMA = """
CREATE TABLE IF NOT EXISTS mitarbeiter (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kuerzel TEXT DEFAULT '',
    eintritt TEXT,
    austritt TEXT,
    arbeitstage TEXT DEFAULT '12345',
    urlaub_jahr REAL DEFAULT 30,
    zusatz_jahr REAL DEFAULT 0,
    zusatz_grund TEXT DEFAULT '',
    aktiv INTEGER DEFAULT 1,
    sortierung INTEGER DEFAULT 0,
    notiz TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS abwesenheit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mitarbeiter_id INTEGER NOT NULL REFERENCES mitarbeiter(id) ON DELETE CASCADE,
    art TEXT NOT NULL,
    von TEXT NOT NULL,
    bis TEXT NOT NULL,
    halbtag INTEGER DEFAULT 0,
    bemerkung TEXT DEFAULT '',
    erstellt TEXT
);
CREATE INDEX IF NOT EXISTS ix_abw_zeit ON abwesenheit(von, bis);
CREATE TABLE IF NOT EXISTS jahreskonto (
    mitarbeiter_id INTEGER NOT NULL REFERENCES mitarbeiter(id) ON DELETE CASCADE,
    jahr INTEGER NOT NULL,
    anspruch REAL,
    zusatz REAL,
    uebertrag REAL,
    korrektur REAL DEFAULT 0,
    notiz TEXT DEFAULT '',
    PRIMARY KEY (mitarbeiter_id, jahr)
);
CREATE TABLE IF NOT EXISTS einstellungen (
    schluessel TEXT PRIMARY KEY,
    wert TEXT
);
"""

DEFAULTS = {
    "frei_heiligabend": "1",
    "frei_silvester": "1",
    "frei_rosenmontag": "0",
    "uebertrag_aktiv": "1",
    "uebertrag_max": "0",          # 0 = unbegrenzt
    "verfall_aktiv": "1",
    "verfall_datum": "31.03.",
    "anteilig": "1",
    "max_abwesend": "2",
}


# ---------------------------------------------------------------- Konfiguration
def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    p = Path(base) / APP_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p


def load_config() -> dict:
    f = config_dir() / "config.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_config(cfg: dict) -> None:
    (config_dir() / "config.json").write_text(
        json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def default_db_path() -> Path:
    return config_dir() / "urlaubsplaner.db"


# ---------------------------------------------------------------- Hilfen
def d2s(d: dt.date | None) -> str | None:
    return d.isoformat() if d else None


def s2d(s: str | None) -> dt.date | None:
    if not s:
        return None
    return dt.date.fromisoformat(s)


def hash_pw(pw: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}${h.hex()}"


def check_pw(pw: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return secrets.compare_digest(hash_pw(pw, salt), stored)


# ---------------------------------------------------------------- Datenbank
class DB:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self.con = sqlite3.connect(self.path, timeout=15)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys=ON")
        # DELETE-Journal funktioniert auch auf Netzwerkfreigaben zuverlässig
        self.con.execute("PRAGMA journal_mode=DELETE")
        self.con.executescript(SCHEMA)
        self.con.execute("INSERT OR IGNORE INTO einstellungen(schluessel, wert) VALUES('startjahr', ?)",
                         (str(dt.date.today().year),))
        self.con.commit()

    def close(self):
        self.con.close()

    # ---- Sicherung
    def backup(self, keep: int = 30) -> None:
        bdir = config_dir() / "Sicherungen"
        bdir.mkdir(exist_ok=True)
        target = bdir / f"urlaubsplaner_{dt.date.today().isoformat()}.db"
        if not target.exists():
            dst = sqlite3.connect(str(target))
            with dst:
                self.con.backup(dst)
            dst.close()
        files = sorted(bdir.glob("urlaubsplaner_*.db"))
        for f in files[:-keep]:
            try:
                f.unlink()
            except OSError:
                pass

    # ---- Einstellungen
    def get(self, key: str, default: str | None = None) -> str | None:
        r = self.con.execute("SELECT wert FROM einstellungen WHERE schluessel=?", (key,)).fetchone()
        if r is not None:
            return r[0]
        return DEFAULTS.get(key, default) if default is None else default

    def get_bool(self, key: str) -> bool:
        return (self.get(key) or "0") == "1"

    def get_float(self, key: str) -> float:
        try:
            return float((self.get(key) or "0").replace(",", "."))
        except ValueError:
            return 0.0

    def set(self, key: str, value) -> None:
        if isinstance(value, bool):
            value = "1" if value else "0"
        self.con.execute(
            "INSERT INTO einstellungen(schluessel, wert) VALUES(?,?) "
            "ON CONFLICT(schluessel) DO UPDATE SET wert=excluded.wert", (key, None if value is None else str(value)))
        self.con.commit()

    def einstellungen(self) -> dict:
        d = dict(DEFAULTS)
        for r in self.con.execute("SELECT schluessel, wert FROM einstellungen"):
            d[r[0]] = r[1]
        return d

    # ---- Mitarbeiter
    def mitarbeiter(self, nur_aktive: bool = False) -> list[dict]:
        sql = "SELECT * FROM mitarbeiter"
        if nur_aktive:
            sql += " WHERE aktiv=1"
        sql += " ORDER BY sortierung, name"
        return [dict(r) for r in self.con.execute(sql)]

    def ma_get(self, ma_id: int) -> dict | None:
        r = self.con.execute("SELECT * FROM mitarbeiter WHERE id=?", (ma_id,)).fetchone()
        return dict(r) if r else None

    def ma_speichern(self, d: dict) -> int:
        felder = ["name", "kuerzel", "eintritt", "austritt", "arbeitstage", "urlaub_jahr",
                  "zusatz_jahr", "zusatz_grund", "aktiv", "sortierung", "notiz"]
        if d.get("id"):
            self.con.execute(
                f"UPDATE mitarbeiter SET {', '.join(f + '=?' for f in felder)} WHERE id=?",
                [d.get(f) for f in felder] + [d["id"]])
            ma_id = d["id"]
        else:
            if d.get("sortierung") is None:
                r = self.con.execute("SELECT COALESCE(MAX(sortierung),0)+1 FROM mitarbeiter").fetchone()
                d["sortierung"] = r[0]
            cur = self.con.execute(
                f"INSERT INTO mitarbeiter({', '.join(felder)}) VALUES({', '.join('?' * len(felder))})",
                [d.get(f) for f in felder])
            ma_id = cur.lastrowid
        self.con.commit()
        return ma_id

    def ma_loeschen(self, ma_id: int) -> None:
        self.con.execute("DELETE FROM mitarbeiter WHERE id=?", (ma_id,))
        self.con.commit()

    def ma_tauschen(self, id1: int, id2: int) -> None:
        a, b = self.ma_get(id1), self.ma_get(id2)
        self.con.execute("UPDATE mitarbeiter SET sortierung=? WHERE id=?", (b["sortierung"], id1))
        self.con.execute("UPDATE mitarbeiter SET sortierung=? WHERE id=?", (a["sortierung"], id2))
        self.con.commit()

    # ---- Abwesenheiten
    def abwesenheiten(self, von: dt.date | None = None, bis: dt.date | None = None,
                      ma_id: int | None = None) -> list[dict]:
        sql, p = "SELECT * FROM abwesenheit WHERE 1=1", []
        if von:
            sql += " AND bis >= ?"
            p.append(d2s(von))
        if bis:
            sql += " AND von <= ?"
            p.append(d2s(bis))
        if ma_id:
            sql += " AND mitarbeiter_id=?"
            p.append(ma_id)
        sql += " ORDER BY von"
        res = []
        for r in self.con.execute(sql, p):
            d = dict(r)
            d["von"], d["bis"] = s2d(d["von"]), s2d(d["bis"])
            res.append(d)
        return res

    def abw_get(self, abw_id: int) -> dict | None:
        r = self.con.execute("SELECT * FROM abwesenheit WHERE id=?", (abw_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["von"], d["bis"] = s2d(d["von"]), s2d(d["bis"])
        return d

    def abw_add(self, ma_id: int, art: str, von: dt.date, bis: dt.date,
                halbtag: bool = False, bemerkung: str = "", commit: bool = True) -> int:
        cur = self.con.execute(
            "INSERT INTO abwesenheit(mitarbeiter_id, art, von, bis, halbtag, bemerkung, erstellt) "
            "VALUES(?,?,?,?,?,?,?)",
            (ma_id, art, d2s(von), d2s(bis), int(halbtag), bemerkung,
             dt.datetime.now().isoformat(timespec="seconds")))
        if commit:
            self.con.commit()
        return cur.lastrowid

    def abw_update(self, abw_id: int, art: str, von: dt.date, bis: dt.date,
                   halbtag: bool, bemerkung: str, ma_id: int | None = None) -> None:
        if ma_id:
            self.con.execute("UPDATE abwesenheit SET mitarbeiter_id=? WHERE id=?", (ma_id, abw_id))
        self.con.execute(
            "UPDATE abwesenheit SET art=?, von=?, bis=?, halbtag=?, bemerkung=? WHERE id=?",
            (art, d2s(von), d2s(bis), int(halbtag), bemerkung, abw_id))
        self.con.commit()

    def abw_delete(self, abw_id: int) -> None:
        self.con.execute("DELETE FROM abwesenheit WHERE id=?", (abw_id,))
        self.con.commit()

    def tage_freimachen(self, ma_id: int, von: dt.date, bis: dt.date,
                        ausser_id: int | None = None, commit: bool = True) -> int:
        """Entfernt alle Einträge des Mitarbeiters im Zeitraum; überlappende Einträge werden gekürzt/geteilt."""
        n = 0
        for e in self.abwesenheiten(von, bis, ma_id):
            if e["id"] == ausser_id:
                continue
            n += 1
            self.con.execute("DELETE FROM abwesenheit WHERE id=?", (e["id"],))
            if e["von"] < von:
                self.abw_add(ma_id, e["art"], e["von"], von - dt.timedelta(days=1),
                             False, e["bemerkung"], commit=False)
            if e["bis"] > bis:
                self.abw_add(ma_id, e["art"], bis + dt.timedelta(days=1), e["bis"],
                             False, e["bemerkung"], commit=False)
        if commit:
            self.con.commit()
        return n

    def commit(self):
        self.con.commit()

    # ---- Jahreskonto (manuelle Abweichungen)
    def konto_get(self, ma_id: int, jahr: int) -> dict:
        r = self.con.execute("SELECT * FROM jahreskonto WHERE mitarbeiter_id=? AND jahr=?",
                             (ma_id, jahr)).fetchone()
        return dict(r) if r else {"mitarbeiter_id": ma_id, "jahr": jahr, "anspruch": None,
                                  "zusatz": None, "uebertrag": None, "korrektur": 0, "notiz": ""}

    def konto_set(self, d: dict) -> None:
        self.con.execute(
            "INSERT INTO jahreskonto(mitarbeiter_id, jahr, anspruch, zusatz, uebertrag, korrektur, notiz) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(mitarbeiter_id, jahr) DO UPDATE SET "
            "anspruch=excluded.anspruch, zusatz=excluded.zusatz, uebertrag=excluded.uebertrag, "
            "korrektur=excluded.korrektur, notiz=excluded.notiz",
            (d["mitarbeiter_id"], d["jahr"], d.get("anspruch"), d.get("zusatz"), d.get("uebertrag"),
             d.get("korrektur") or 0, d.get("notiz") or ""))
        self.con.commit()
