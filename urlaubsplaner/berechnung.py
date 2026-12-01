"""Feiertage NRW, Arbeitstage und Urlaubskonten."""
from __future__ import annotations

import calendar
import datetime as dt
import math
from dataclasses import dataclass, field

from .db import DB, s2d

# Abwesenheitsarten: Kürzel -> (Bezeichnung, Farbe)
ARTEN: dict[str, tuple[str, str]] = {
    "U":  ("Urlaub", "#43A047"),
    "SU": ("Sonderurlaub", "#00897B"),
    "UA": ("Überstundenausgleich", "#FDD835"),
    "FB": ("Fortbildung", "#1E88E5"),
    "BS": ("Berufsschule", "#90CAF9"),
    "K":  ("Krank", "#E53935"),
    "KK": ("Kind krank", "#FB8C00"),
    "UE": ("Unentschuldigt", "#6A1B9A"),
    "S":  ("Sonstiges", "#9E9E9E"),
}
HELLE_ARTEN = {"UA", "BS"}  # schwarze Schrift

WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]


def ostersonntag(j: int) -> dt.date:
    a, b, c = j % 19, j // 100, j % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    monat = (h + l - 7 * m + 114) // 31
    tag = ((h + l - 7 * m + 114) % 31) + 1
    return dt.date(j, monat, tag)


def feiertage_nrw(j: int, einst: dict | None = None) -> dict[dt.date, str]:
    einst = einst or {}
    o = ostersonntag(j)
    t = dt.timedelta
    f = {
        dt.date(j, 1, 1): "Neujahr",
        o - t(2): "Karfreitag",
        o + t(1): "Ostermontag",
        dt.date(j, 5, 1): "Tag der Arbeit",
        o + t(39): "Christi Himmelfahrt",
        o + t(50): "Pfingstmontag",
        o + t(60): "Fronleichnam",
        dt.date(j, 10, 3): "Tag der Deutschen Einheit",
        dt.date(j, 11, 1): "Allerheiligen",
        dt.date(j, 12, 25): "1. Weihnachtstag",
        dt.date(j, 12, 26): "2. Weihnachtstag",
    }
    if einst.get("frei_heiligabend") == "1":
        f[dt.date(j, 12, 24)] = "Heiligabend (Praxis geschlossen)"
    if einst.get("frei_silvester") == "1":
        f[dt.date(j, 12, 31)] = "Silvester (Praxis geschlossen)"
    if einst.get("frei_rosenmontag") == "1":
        f[o - t(48)] = "Rosenmontag (Praxis geschlossen)"
    return f


def halbe_aufrunden(x: float) -> float:
    return math.ceil(round(x * 2, 6)) / 2


def fmt(x: float) -> str:
    """Zahl deutsch, ohne unnötige Nachkommastellen."""
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f"{x:.1f}".replace(".", ",")


@dataclass
class Konto:
    jahr: int
    anspruch: float = 0
    zusatz: float = 0
    uebertrag: float = 0
    korrektur: float = 0
    verfallen: float = 0
    verfaellt_noch: float = 0       # Übertrag, der zum Stichtag noch verfällt, wenn nicht genommen
    verfall_datum: dt.date | None = None
    genommen: float = 0             # Urlaub bis heute
    geplant: float = 0              # Urlaub nach heute
    tage: dict = field(default_factory=dict)   # Arbeitstage je Art im Jahr
    anteil_monate: int = 12

    @property
    def gesamt(self) -> float:
        return self.anspruch + self.zusatz + self.uebertrag + self.korrektur - self.verfallen

    @property
    def rest(self) -> float:
        return self.gesamt - self.genommen - self.geplant


class Rechner:
    def __init__(self, db: DB, heute: dt.date | None = None):
        self.db = db
        self.heute = heute or dt.date.today()
        self.neu_laden()

    def neu_laden(self):
        self.einst = self.db.einstellungen()
        self._fei: dict[int, dict] = {}
        self._konten: dict[tuple, Konto] = {}

    # ---- Kalender
    def feiertage(self, j: int) -> dict[dt.date, str]:
        if j not in self._fei:
            self._fei[j] = feiertage_nrw(j, self.einst)
        return self._fei[j]

    def feiertag(self, d: dt.date) -> str | None:
        return self.feiertage(d.year).get(d)

    @staticmethod
    def beschaeftigt(ma: dict, d: dt.date) -> bool:
        ein, aus = s2d(ma.get("eintritt")), s2d(ma.get("austritt"))
        return (ein is None or d >= ein) and (aus is None or d <= aus)

    def arbeitstag(self, ma: dict, d: dt.date) -> bool:
        return (str(d.isoweekday()) in (ma.get("arbeitstage") or "12345")
                and d not in self.feiertage(d.year)
                and self.beschaeftigt(ma, d))

    def arbeitstage(self, ma: dict, von: dt.date, bis: dt.date, halbtag: bool = False) -> float:
        n, d = 0, von
        while d <= bis:
            if self.arbeitstag(ma, d):
                n += 1
            d += dt.timedelta(days=1)
        return n * 0.5 if halbtag else float(n)

    # ---- Anspruch
    @staticmethod
    def anteil_monate(ma: dict, j: int) -> int:
        ein, aus = s2d(ma.get("eintritt")), s2d(ma.get("austritt"))
        if (ein and ein.year > j) or (aus and aus.year < j):
            return 0
        if (ein is None or ein.year < j) and (aus is None or aus.year > j):
            return 12
        n = 0
        for m in range(1, 13):
            erster = dt.date(j, m, 1)
            letzter = dt.date(j, m, calendar.monthrange(j, m)[1])
            if (ein is None or ein <= erster) and (aus is None or aus >= letzter):
                n += 1
        return n

    def verfall_stichtag(self, j: int) -> dt.date | None:
        if self.einst.get("verfall_aktiv") != "1":
            return None
        try:
            tag, monat = [int(x) for x in self.einst.get("verfall_datum", "31.03.").strip(". ").split(".")[:2]]
            return dt.date(j, monat, tag)
        except (ValueError, TypeError):
            return dt.date(j, 3, 31)

    def _startjahr(self, ma: dict) -> int:
        """Erstes Jahr, für das Daten im Programm erfasst werden. Übertrag in dieses Jahr wird manuell gesetzt."""
        try:
            start = int(self.einst.get("startjahr") or self.heute.year)
        except ValueError:
            start = self.heute.year
        ein = s2d(ma.get("eintritt"))
        return max(start, ein.year) if ein else start

    def _auto_uebertrag(self, ma: dict, j: int) -> float:
        if self.einst.get("uebertrag_aktiv") != "1":
            return 0.0
        if j - 1 < self._startjahr(ma) or j - 1 < self.heute.year - 15:
            return 0.0
        rest = max(0.0, self.konto(ma, j - 1).rest)
        try:
            cap = float(str(self.einst.get("uebertrag_max", "0")).replace(",", "."))
        except ValueError:
            cap = 0
        return min(rest, cap) if cap > 0 else rest

    def konto(self, ma: dict, j: int) -> Konto:
        key = (ma["id"], j)
        if key in self._konten:
            return self._konten[key]
        k = Konto(jahr=j)
        manuell = self.db.konto_get(ma["id"], j)
        monate = self.anteil_monate(ma, j)
        k.anteil_monate = monate
        faktor = monate / 12 if self.einst.get("anteilig") == "1" else (1 if monate else 0)
        if manuell.get("anspruch") is not None:
            k.anspruch = manuell["anspruch"]
        else:
            k.anspruch = halbe_aufrunden((ma.get("urlaub_jahr") or 0) * faktor)
        if manuell.get("zusatz") is not None:
            k.zusatz = manuell["zusatz"]
        else:
            k.zusatz = halbe_aufrunden((ma.get("zusatz_jahr") or 0) * faktor)
        k.korrektur = manuell.get("korrektur") or 0
        # Platzhalter gegen Rekursionsschleifen
        self._konten[key] = k
        k.uebertrag = (manuell["uebertrag"] if manuell.get("uebertrag") is not None
                       else self._auto_uebertrag(ma, j))

        jan1, dez31 = dt.date(j, 1, 1), dt.date(j, 12, 31)
        stichtag = self.verfall_stichtag(j)
        k.verfall_datum = stichtag
        bis_stichtag = 0.0
        for e in self.db.abwesenheiten(jan1, dez31, ma["id"]):
            d = max(e["von"], jan1)
            ende = min(e["bis"], dez31)
            wert = 0.5 if e["halbtag"] else 1.0
            while d <= ende:
                if self.arbeitstag(ma, d):
                    k.tage[e["art"]] = k.tage.get(e["art"], 0) + wert
                    if e["art"] == "U":
                        if d <= self.heute:
                            k.genommen += wert
                        else:
                            k.geplant += wert
                        if stichtag and d <= stichtag:
                            bis_stichtag += wert
                d += dt.timedelta(days=1)
        if stichtag and k.uebertrag > 0:
            offen = max(0.0, k.uebertrag - bis_stichtag)
            if self.heute > stichtag:
                k.verfallen = offen
            else:
                k.verfaellt_noch = offen
        return k

    # ---- Heute / Tagesstatus
    def eintrag_am(self, ma_id: int, d: dt.date) -> dict | None:
        for e in self.db.abwesenheiten(d, d, ma_id):
            return e
        return None
