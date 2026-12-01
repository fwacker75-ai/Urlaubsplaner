"""Planer-Ansicht: Mitarbeiter (Zeilen) × Tage (Spalten)."""
from __future__ import annotations

import datetime as dt

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from .berechnung import ARTEN, HELLE_ARTEN, MONATE, WOCHENTAGE, Rechner

FARBE_WOCHENENDE = QColor("#E4E4E4")
FARBE_FEIERTAG = QColor("#FFE3B3")
FARBE_FREI = QColor("#F1F1F1")          # Teilzeit: kein Arbeitstag
FARBE_NICHT_BESCH = QColor("#BDBDBD")   # vor Eintritt / nach Austritt
FARBE_HEUTE = QColor("#FFF9C4")
FARBE_SUMME_WARN = QColor("#FFCDD2")


class PlanerModel(QAbstractTableModel):
    def __init__(self, rechner: Rechner):
        super().__init__()
        self.r = rechner
        self.start = dt.date.today().replace(day=1)
        self.ende = self.start
        self.tage: list[dt.date] = []
        self.mas: list[dict] = []
        self.eintraege: dict[tuple[int, dt.date], dict] = {}
        self.arbeit: dict[tuple[int, dt.date], bool] = {}
        self.jahresmodus = False

    def set_zeitraum(self, start: dt.date, ende: dt.date, jahresmodus: bool):
        self.start, self.ende, self.jahresmodus = start, ende, jahresmodus
        self.reload()

    def reload(self):
        self.beginResetModel()
        db = self.r.db
        n = (self.ende - self.start).days + 1
        self.tage = [self.start + dt.timedelta(days=i) for i in range(n)]
        self.mas = [m for m in db.mitarbeiter(nur_aktive=True)
                    if any(self.r.beschaeftigt(m, d) for d in (self.start, self.ende))
                    or self._beschaeftigt_im_zeitraum(m)]
        self.eintraege.clear()
        self.arbeit.clear()
        for e in db.abwesenheiten(self.start, self.ende):
            d = max(e["von"], self.start)
            while d <= min(e["bis"], self.ende):
                self.eintraege[(e["mitarbeiter_id"], d)] = e
                d += dt.timedelta(days=1)
        for m in self.mas:
            for d in self.tage:
                self.arbeit[(m["id"], d)] = self.r.arbeitstag(m, d)
        self.endResetModel()

    def _beschaeftigt_im_zeitraum(self, m: dict) -> bool:
        from .db import s2d
        ein, aus = s2d(m.get("eintritt")), s2d(m.get("austritt"))
        return (ein is None or ein <= self.ende) and (aus is None or aus >= self.start)

    # ---- Qt-Modell
    def rowCount(self, parent=QModelIndex()):
        return len(self.mas) + 1 if self.mas else 0

    def columnCount(self, parent=QModelIndex()):
        return len(self.tage)

    def ist_summenzeile(self, row: int) -> bool:
        return row == len(self.mas)

    def abwesend_am(self, d: dt.date) -> list[tuple[dict, dict]]:
        res = []
        for m in self.mas:
            e = self.eintraege.get((m["id"], d))
            if e and self.arbeit.get((m["id"], d)):
                res.append((m, e))
        return res

    def data(self, idx: QModelIndex, role=Qt.DisplayRole):
        if not idx.isValid():
            return None
        d = self.tage[idx.column()]
        fei = self.r.feiertag(d)
        if self.ist_summenzeile(idx.row()):
            if d.isoweekday() >= 6 or fei:
                n = 0
            else:
                n = len(self.abwesend_am(d))
            if role == Qt.DisplayRole:
                return str(n) if n else ""
            if role == Qt.BackgroundRole:
                if d.isoweekday() >= 6:
                    return QBrush(FARBE_WOCHENENDE)
                if fei:
                    return QBrush(FARBE_FEIERTAG)
                maxa = int(self.r.db.get_float("max_abwesend") or 0)
                if maxa and n > maxa:
                    return QBrush(FARBE_SUMME_WARN)
                return None
            if role == Qt.TextAlignmentRole:
                return Qt.AlignCenter
            if role == Qt.FontRole:
                f = QFont()
                f.setBold(True)
                return f
            if role == Qt.ToolTipRole and n:
                return "Abwesend:\n" + "\n".join(f"{m['name']} – {ARTEN[e['art']][0]}"
                                                 for m, e in self.abwesend_am(d))
            return None

        m = self.mas[idx.row()]
        e = self.eintraege.get((m["id"], d))
        arbeitstag = self.arbeit.get((m["id"], d), False)
        if role == Qt.DisplayRole:
            if e and arbeitstag:
                return e["art"] + ("½" if e["halbtag"] else "")
            return ""
        if role == Qt.BackgroundRole:
            if not self.r.beschaeftigt(m, d):
                return QBrush(FARBE_NICHT_BESCH)
            if e and arbeitstag:
                return QBrush(QColor(ARTEN.get(e["art"], ("", "#9E9E9E"))[1]))
            if d.isoweekday() >= 6:
                return QBrush(FARBE_WOCHENENDE)
            if fei:
                return QBrush(FARBE_FEIERTAG)
            if not arbeitstag:
                return QBrush(FARBE_FREI)
            if d == self.r.heute:
                return QBrush(FARBE_HEUTE)
            return None
        if role == Qt.ForegroundRole:
            if e and e["art"] not in HELLE_ARTEN:
                return QBrush(QColor("white"))
            return QBrush(QColor("black"))
        if role == Qt.TextAlignmentRole:
            return Qt.AlignCenter
        if role == Qt.FontRole:
            f = QFont()
            f.setPointSizeF(7.5 if self.jahresmodus else 8.5)
            f.setBold(True)
            return f
        if role == Qt.ToolTipRole:
            zeilen = [f"{m['name']}", f"{WOCHENTAGE[d.weekday()]} {d:%d.%m.%Y}"]
            if fei:
                zeilen.append(f"Feiertag: {fei}")
            elif d.isoweekday() >= 6:
                zeilen.append("Wochenende")
            elif not arbeitstag and self.r.beschaeftigt(m, d):
                zeilen.append("kein Arbeitstag")
            if e:
                txt = ARTEN.get(e["art"], (e["art"],))[0] + (" (halber Tag)" if e["halbtag"] else "")
                zeilen.append(f"{txt}: {e['von']:%d.%m.} – {e['bis']:%d.%m.%Y}")
                if e.get("bemerkung"):
                    zeilen.append(e["bemerkung"])
            return "\n".join(zeilen)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal:
            if section >= len(self.tage):
                return None
            d = self.tage[section]
            if role == Qt.DisplayRole:
                if self.jahresmodus:
                    oben = MONATE[d.month - 1][:3] if d.day == 1 else WOCHENTAGE[d.weekday()][:1]
                    return f"{oben}\n{d.day}"
                return f"{WOCHENTAGE[d.weekday()]}\n{d.day}"
            if role == Qt.ToolTipRole:
                fei = self.r.feiertag(d)
                return f"{d:%d.%m.%Y}" + (f"\n{fei}" if fei else "")
            if role == Qt.FontRole:
                f = QFont()
                f.setPointSizeF(7.5 if self.jahresmodus else 8.5)
                if d == self.r.heute or d.day == 1:
                    f.setBold(True)
                return f
            if role == Qt.ForegroundRole:
                if d == self.r.heute:
                    return QBrush(QColor("#C62828"))
                if d.isoweekday() >= 6 or self.r.feiertag(d):
                    return QBrush(QColor("#888888"))
            if role == Qt.BackgroundRole and d == self.r.heute:
                return QBrush(FARBE_HEUTE)
        else:
            if role == Qt.DisplayRole:
                if self.ist_summenzeile(section):
                    return "Abwesend gesamt"
                return self.mas[section]["name"]
            if role == Qt.FontRole and self.ist_summenzeile(section):
                f = QFont()
                f.setBold(True)
                return f
        return None


class PlanerView(QTableView):
    auswahl_geaendert = Signal()

    def __init__(self, model: PlanerModel):
        super().__init__()
        self.setModel(model)
        self.setSelectionMode(QAbstractItemView.ContiguousSelection)
        self.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setShowGrid(True)
        self.setGridStyle(Qt.SolidLine)
        self.setStyleSheet(
            "QTableView { gridline-color: #D0D0D0; selection-background-color: rgba(30,90,200,90);"
            " selection-color: black; }")
        hh = self.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Fixed)
        hh.setMinimumSectionSize(14)
        hh.setDefaultAlignment(Qt.AlignCenter)
        vh = self.verticalHeader()
        vh.setSectionResizeMode(QHeaderView.Fixed)
        vh.setDefaultSectionSize(30)
        vh.setMinimumWidth(150)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        model.modelReset.connect(self._anpassen)

    def _anpassen(self):
        m: PlanerModel = self.model()
        hh = self.horizontalHeader()
        if m.jahresmodus:
            hh.setSectionResizeMode(QHeaderView.Fixed)
            hh.setDefaultSectionSize(27)
            for i in range(m.columnCount()):
                hh.resizeSection(i, 27)
        else:
            hh.setDefaultSectionSize(34)
            hh.setSectionResizeMode(QHeaderView.Stretch)
        self.horizontalHeader().setFixedHeight(40)

    def auswahl(self) -> tuple[list[dict], dt.date, dt.date] | None:
        m: PlanerModel = self.model()
        idx = [i for i in self.selectedIndexes() if not m.ist_summenzeile(i.row())]
        if not idx:
            return None
        rows = sorted({i.row() for i in idx})
        cols = [i.column() for i in idx]
        return [m.mas[r] for r in rows], m.tage[min(cols)], m.tage[max(cols)]

    def zu_datum_scrollen(self, d: dt.date):
        m: PlanerModel = self.model()
        if m.tage and m.tage[0] <= d <= m.tage[-1]:
            col = (d - m.tage[0]).days
            self.scrollTo(m.index(0, max(0, col - 3)), QAbstractItemView.PositionAtTop)
            self.horizontalScrollBar().setValue(
                max(0, self.columnViewportPosition(col) + self.horizontalScrollBar().value() - 200))
