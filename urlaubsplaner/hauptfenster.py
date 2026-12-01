"""Hauptfenster des Urlaubsplaners."""
from __future__ import annotations

import calendar
import csv
import datetime as dt
import html

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QColor, QKeySequence, QPageLayout, QTextDocument
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QMainWindow, QMenu, QMessageBox, QPushButton, QRadioButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)

from . import __version__
from .berechnung import ARTEN, HELLE_ARTEN, MONATE, WOCHENTAGE, Rechner, fmt
from .db import DB
from .dialoge import EinstellungenDialog, EintragDialog, KontoDialog, MitarbeiterDialog, farb_icon
from .planer import PlanerModel, PlanerView


def zahl_item(x: float, fett: bool = False, farbe: str | None = None) -> QTableWidgetItem:
    it = QTableWidgetItem(fmt(x) if x else "–")
    it.setTextAlignment(Qt.AlignCenter)
    it.setData(Qt.UserRole, x)
    if fett:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    if farbe:
        it.setForeground(QColor(farbe))
    return it


class Hauptfenster(QMainWindow):
    def __init__(self, db: DB):
        super().__init__()
        self.db = db
        self.r = Rechner(db)
        self.setWindowTitle(f"Urlaubsplaner {__version__} – HNO-Praxis")
        self.resize(1400, 820)
        heute = dt.date.today()
        self.jahr, self.monat = heute.year, heute.month

        self._toolbar()
        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_planer(), "Planer")
        self.tabs.addTab(self._tab_konten(), "Urlaubskonten")
        self.tabs.addTab(self._tab_eintraege(), "Einträge")
        self.tabs.currentChanged.connect(lambda _: self.aktualisieren())
        self.setCentralWidget(self.tabs)
        self.statusBar().showMessage(f"Datenbank: {db.path}")
        self.aktualisieren()
        self.view.zu_datum_scrollen(heute)

    # ================================================================ Toolbar
    def _toolbar(self):
        tb = QToolBar("Hauptleiste")
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)

        a = QAction("＋ Neuer Eintrag", self)
        a.setShortcut(QKeySequence("Ctrl+N"))
        a.triggered.connect(lambda: self.eintrag_neu())
        tb.addAction(a)
        a = QAction("Mitarbeiter", self)
        a.triggered.connect(self.mitarbeiter)
        tb.addAction(a)
        tb.addSeparator()
        a = QAction("Drucken / PDF", self)
        a.setShortcut(QKeySequence.Print)
        a.triggered.connect(self.drucken)
        tb.addAction(a)
        a = QAction("Export CSV", self)
        a.triggered.connect(self.export_csv)
        tb.addAction(a)
        tb.addSeparator()
        a = QAction("Einstellungen", self)
        a.triggered.connect(self.einstellungen)
        tb.addAction(a)
        a = QAction("Info", self)
        a.triggered.connect(lambda: QMessageBox.about(
            self, "Urlaubsplaner",
            f"<b>Urlaubsplaner {__version__}</b><br>Urlaubs- und Abwesenheitsverwaltung für die Praxis.<br><br>"
            "Feiertage: Nordrhein-Westfalen<br>Daten werden lokal gespeichert (SQLite)."))
        tb.addAction(a)

    # ================================================================ Planer
    def _tab_planer(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)

        nav = QHBoxLayout()
        b_zur, b_heute, b_vor = QPushButton("◀"), QPushButton("Heute"), QPushButton("▶")
        for b in (b_zur, b_vor):
            b.setFixedWidth(36)
        b_zur.clicked.connect(lambda: self._blaettern(-1))
        b_vor.clicked.connect(lambda: self._blaettern(1))
        b_heute.clicked.connect(self._heute)
        self.lbl_zeitraum = QLabel()
        self.lbl_zeitraum.setStyleSheet("font-size: 16px; font-weight: bold; padding: 0 12px;")
        self.rb_monat, self.rb_jahr = QRadioButton("Monat"), QRadioButton("Jahr")
        self.rb_monat.setChecked(True)
        grp = QButtonGroup(w)
        grp.addButton(self.rb_monat)
        grp.addButton(self.rb_jahr)
        self.rb_monat.toggled.connect(lambda _: self.aktualisieren())
        nav.addWidget(b_zur)
        nav.addWidget(b_heute)
        nav.addWidget(b_vor)
        nav.addWidget(self.lbl_zeitraum)
        nav.addStretch()
        nav.addWidget(QLabel("Ansicht:"))
        nav.addWidget(self.rb_monat)
        nav.addWidget(self.rb_jahr)
        lay.addLayout(nav)

        self.model = PlanerModel(self.r)
        self.view = PlanerView(self.model)
        self.view.customContextMenuRequested.connect(self._kontextmenue)
        self.view.doubleClicked.connect(self._doppelklick)
        self.view.installEventFilter(self)

        # Seitenleiste „Heute“
        self.lbl_heute = QLabel()
        self.lbl_heute.setTextFormat(Qt.RichText)
        self.lbl_heute.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.lbl_heute.setWordWrap(True)
        self.lbl_heute.setMinimumWidth(230)
        rahmen = QFrame()
        rahmen.setFrameShape(QFrame.StyledPanel)
        rl = QVBoxLayout(rahmen)
        rl.addWidget(self.lbl_heute)
        rl.addStretch()

        split = QSplitter()
        split.addWidget(self.view)
        split.addWidget(rahmen)
        split.setStretchFactor(0, 1)
        split.setSizes([1100, 250])
        lay.addWidget(split, 1)

        # Legende
        leg = QHBoxLayout()
        for code, (name, farbe) in ARTEN.items():
            l = QLabel(f" {code} ")
            fg = "black" if code in HELLE_ARTEN else "white"
            l.setStyleSheet(f"background:{farbe}; color:{fg}; font-weight:bold; border-radius:3px;")
            leg.addWidget(l)
            leg.addWidget(QLabel(name + "   "))
        for txt, farbe in (("Wochenende", "#E4E4E4"), ("Feiertag", "#FFE3B3"), ("kein Arbeitstag", "#F1F1F1")):
            l = QLabel("    ")
            l.setStyleSheet(f"background:{farbe}; border:1px solid #ccc;")
            leg.addWidget(l)
            leg.addWidget(QLabel(txt + "   "))
        leg.addStretch()
        lay.addLayout(leg)
        tipp = QLabel("Tipp: Tage mit der Maus markieren (auch über mehrere Mitarbeiter), dann Rechtsklick "
                      "oder Taste U = Urlaub, K = Krank, F = Fortbildung, S = Sonderurlaub, Entf = löschen.")
        tipp.setStyleSheet("color:#666")
        lay.addWidget(tipp)
        return w

    def _zeitraum(self) -> tuple[dt.date, dt.date]:
        if self.rb_jahr.isChecked():
            return dt.date(self.jahr, 1, 1), dt.date(self.jahr, 12, 31)
        letzter = calendar.monthrange(self.jahr, self.monat)[1]
        return dt.date(self.jahr, self.monat, 1), dt.date(self.jahr, self.monat, letzter)

    def _blaettern(self, n: int):
        if self.rb_jahr.isChecked():
            self.jahr += n
        else:
            m = self.monat - 1 + n
            self.jahr += m // 12
            self.monat = m % 12 + 1
        self.aktualisieren()

    def _heute(self):
        h = dt.date.today()
        self.jahr, self.monat = h.year, h.month
        self.aktualisieren()
        self.view.zu_datum_scrollen(h)

    def eventFilter(self, obj, ev):
        if obj is self.view and ev.type() == ev.Type.KeyPress:
            tasten = {Qt.Key_U: "U", Qt.Key_K: "K", Qt.Key_F: "FB", Qt.Key_S: "SU", Qt.Key_B: "BS"}
            if ev.key() in tasten and not ev.modifiers():
                self._auswahl_eintragen(tasten[ev.key()])
                return True
            if ev.key() in (Qt.Key_Delete, Qt.Key_Backspace):
                self._auswahl_loeschen()
                return True
            if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
                self._auswahl_dialog()
                return True
        return super().eventFilter(obj, ev)

    def _kontextmenue(self, pos):
        aus = self.view.auswahl()
        if not aus:
            return
        mas, von, bis = aus
        menu = QMenu(self)
        einzel = self.model.eintraege.get((mas[0]["id"], von)) if len(mas) == 1 else None
        if einzel:
            menu.addAction("Eintrag bearbeiten …", lambda: self.eintrag_bearbeiten(einzel))
            menu.addSeparator()
        for code, (name, farbe) in ARTEN.items():
            menu.addAction(farb_icon(farbe), f"{name} eintragen", lambda c=code: self._auswahl_eintragen(c))
        if von == bis:
            menu.addAction(farb_icon(ARTEN["U"][1]), "Halber Tag Urlaub",
                           lambda: self._auswahl_eintragen("U", halbtag=True))
        menu.addSeparator()
        menu.addAction("Mit Bemerkung eintragen …", self._auswahl_dialog)
        menu.addAction("Auswahl löschen", self._auswahl_loeschen)
        if len(mas) == 1:
            menu.addSeparator()
            menu.addAction(f"Urlaubskonto {von.year} – {mas[0]['name']} …",
                           lambda: self._konto_dialog(mas[0], von.year))
        menu.exec(self.view.viewport().mapToGlobal(pos))

    def _doppelklick(self, idx):
        if self.model.ist_summenzeile(idx.row()):
            return
        ma = self.model.mas[idx.row()]
        d = self.model.tage[idx.column()]
        e = self.model.eintraege.get((ma["id"], d))
        if e:
            self.eintrag_bearbeiten(e)
        else:
            self.eintrag_neu([ma], d, d)

    def _auswahl_eintragen(self, art: str, halbtag: bool = False):
        aus = self.view.auswahl()
        if aus:
            mas, von, bis = aus
            self.speichern([m["id"] for m in mas], art, von, bis, halbtag, "")

    def _auswahl_dialog(self):
        aus = self.view.auswahl()
        if aus:
            self.eintrag_neu(*aus)

    def _auswahl_loeschen(self):
        aus = self.view.auswahl()
        if not aus:
            return
        mas, von, bis = aus
        if not any(self.model.eintraege.get((m["id"], von + dt.timedelta(days=i)))
                   for m in mas for i in range((bis - von).days + 1)):
            return
        if (bis - von).days >= 1 or len(mas) > 1:
            if QMessageBox.question(self, "Löschen",
                                    f"Einträge vom {von:%d.%m.} bis {bis:%d.%m.%Y} für "
                                    f"{', '.join(m['name'] for m in mas)} löschen?") != QMessageBox.Yes:
                return
        for m in mas:
            self.db.tage_freimachen(m["id"], von, bis)
        self.aktualisieren()

    # ================================================================ Einträge anlegen
    def eintrag_neu(self, mas=None, von=None, bis=None):
        if not self.db.mitarbeiter(nur_aktive=True):
            QMessageBox.information(self, "Urlaubsplaner", "Bitte zuerst Mitarbeiter anlegen.")
            self.mitarbeiter()
            return
        dlg = EintragDialog(self, self.r, mas, von, bis)
        if dlg.exec():
            w = dlg.werte()
            self.speichern(w["ma_ids"], w["art"], w["von"], w["bis"], w["halbtag"], w["bemerkung"])

    def eintrag_bearbeiten(self, e: dict):
        dlg = EintragDialog(self, self.r, eintrag=e)
        if dlg.exec():
            w = dlg.werte()
            ma_id = w["ma_ids"][0]
            konflikt = [x for x in self.db.abwesenheiten(w["von"], w["bis"], ma_id) if x["id"] != e["id"]]
            if konflikt and QMessageBox.question(
                    self, "Überschneidung",
                    "Im gewählten Zeitraum gibt es bereits andere Einträge. Diese überschreiben?") != QMessageBox.Yes:
                return
            self.db.tage_freimachen(ma_id, w["von"], w["bis"], ausser_id=e["id"])
            self.db.abw_update(e["id"], w["art"], w["von"], w["bis"], w["halbtag"], w["bemerkung"], ma_id)
            self.aktualisieren()

    def speichern(self, ma_ids, art, von, bis, halbtag, bemerkung):
        mas = [self.db.ma_get(i) for i in ma_ids]
        # 1) Überschneidungen
        konflikt = [m for m in mas if self.db.abwesenheiten(von, bis, m["id"])]
        if konflikt:
            if QMessageBox.question(
                    self, "Überschneidung",
                    f"Für {', '.join(m['name'] for m in konflikt)} gibt es im Zeitraum schon Einträge.\n"
                    "Überschreiben?") != QMessageBox.Yes:
                return
        # 2) Resturlaub prüfen
        if art == "U":
            self.r.neu_laden()
            warnungen = []
            for m in mas:
                for j in range(von.year, bis.year + 1):
                    a = max(von, dt.date(j, 1, 1))
                    b = min(bis, dt.date(j, 12, 31))
                    bedarf = self.r.arbeitstage(m, a, b, halbtag)
                    # bereits vorhandene Urlaubstage im Zeitraum werden ersetzt
                    vorhanden = sum(self.r.arbeitstage(m, max(a, e["von"]), min(b, e["bis"]), bool(e["halbtag"]))
                                    for e in self.db.abwesenheiten(a, b, m["id"]) if e["art"] == "U")
                    rest = self.r.konto(m, j).rest + vorhanden
                    if bedarf > rest:
                        warnungen.append(f"{m['name']} {j}: benötigt {fmt(bedarf)} Tage, Rest nur {fmt(rest)}")
            if warnungen and QMessageBox.question(
                    self, "Resturlaub reicht nicht",
                    "\n".join(warnungen) + "\n\nTrotzdem eintragen?") != QMessageBox.Yes:
                return
        # 3) zu viele gleichzeitig abwesend?
        maxa = int(self.db.get_float("max_abwesend") or 0)
        if maxa and art not in ("K", "KK", "UE"):
            ids = set(ma_ids)
            kritisch = []
            d = von
            alle = self.db.mitarbeiter(nur_aktive=True)
            while d <= bis and len(kritisch) < 5:
                if d.isoweekday() < 6 and not self.r.feiertag(d):
                    weg = {e["mitarbeiter_id"] for e in self.db.abwesenheiten(d, d)
                           if self.r.arbeitstag(self.db.ma_get(e["mitarbeiter_id"]) or {}, d)}
                    weg |= {m["id"] for m in alle if m["id"] in ids and self.r.arbeitstag(m, d)}
                    if len(weg) > maxa:
                        kritisch.append(f"{WOCHENTAGE[d.weekday()]} {d:%d.%m.%Y}: {len(weg)} abwesend")
                d += dt.timedelta(days=1)
            if kritisch and len(ma_ids) < len(alle) and QMessageBox.question(
                    self, "Viele gleichzeitig abwesend",
                    "\n".join(kritisch) + f"\n\n(Grenze: {maxa}) Trotzdem eintragen?") != QMessageBox.Yes:
                return
        for m in mas:
            self.db.tage_freimachen(m["id"], von, bis, commit=False)
            self.db.abw_add(m["id"], art, von, bis, halbtag, bemerkung, commit=False)
        self.db.commit()
        self.aktualisieren()

    # ================================================================ Urlaubskonten
    def _tab_konten(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        h = QHBoxLayout()
        h.addWidget(QLabel("Jahr:"))
        self.sp_kjahr = QSpinBox()
        self.sp_kjahr.setRange(2000, 2100)
        self.sp_kjahr.setValue(self.jahr)
        self.sp_kjahr.valueChanged.connect(lambda _: self._konten_laden())
        h.addWidget(self.sp_kjahr)
        h.addStretch()
        h.addWidget(QLabel("Doppelklick auf einen Mitarbeiter: Konto anpassen (Übertrag, Korrektur …)"))
        lay.addLayout(h)
        self.tbl_konten = QTableWidget()
        self.tbl_konten.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_konten.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_konten.setAlternatingRowColors(True)
        self.tbl_konten.doubleClicked.connect(
            lambda i: self._konto_dialog(self._konten_mas[i.row()], self.sp_kjahr.value()))
        lay.addWidget(self.tbl_konten)
        self.lbl_konten_hinweis = QLabel()
        self.lbl_konten_hinweis.setStyleSheet("color:#C62828")
        self.lbl_konten_hinweis.setWordWrap(True)
        lay.addWidget(self.lbl_konten_hinweis)
        return w

    KONTO_SPALTEN = ["Anspruch", "Zusatz", "Übertrag", "Verfallen", "Korrektur", "Verfügbar",
                     "Genommen", "Geplant", "Rest", "Sonderurl.", "Krank", "Kind krank",
                     "Unentsch.", "Fortbildung", "Berufssch.", "Überst.-Ausgl."]

    def _konto_zeile(self, k) -> list[tuple[float, bool, str | None]]:
        t = k.tage
        return [
            (k.anspruch, False, None), (k.zusatz, False, None), (k.uebertrag, False, None),
            (k.verfallen, False, "#C62828" if k.verfallen else None), (k.korrektur, False, None),
            (k.gesamt, True, None), (k.genommen, False, None), (k.geplant, False, None),
            (k.rest, True, "#C62828" if k.rest < 0 else "#2E7D32"),
            (t.get("SU", 0), False, None), (t.get("K", 0), False, "#C62828" if t.get("K") else None),
            (t.get("KK", 0), False, None), (t.get("UE", 0), False, "#6A1B9A" if t.get("UE") else None),
            (t.get("FB", 0), False, None), (t.get("BS", 0), False, None), (t.get("UA", 0), False, None),
        ]

    def _konten_laden(self):
        self.r.neu_laden()
        jahr = self.sp_kjahr.value()
        self._konten_mas = [m for m in self.db.mitarbeiter() if self.r.anteil_monate(m, jahr) > 0
                            or self.db.abwesenheiten(dt.date(jahr, 1, 1), dt.date(jahr, 12, 31), m["id"])]
        t = self.tbl_konten
        t.clear()
        t.setColumnCount(len(self.KONTO_SPALTEN))
        t.setHorizontalHeaderLabels(self.KONTO_SPALTEN)
        t.setRowCount(len(self._konten_mas))
        t.setVerticalHeaderLabels([m["name"] for m in self._konten_mas])
        hinweise = []
        for r, m in enumerate(self._konten_mas):
            k = self.r.konto(m, jahr)
            for c, (wert, fett, farbe) in enumerate(self._konto_zeile(k)):
                t.setItem(r, c, zahl_item(wert, fett, farbe))
            if k.verfaellt_noch > 0:
                hinweise.append(f"{m['name']}: {fmt(k.verfaellt_noch)} Tag(e) Übertrag verfallen am "
                                f"{k.verfall_datum:%d.%m.%Y}, wenn nicht genommen.")
            if k.rest < 0:
                hinweise.append(f"{m['name']}: Urlaubskonto überzogen ({fmt(k.rest)}).")
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.lbl_konten_hinweis.setText("\n".join(hinweise))

    def _konto_dialog(self, ma: dict, jahr: int):
        if KontoDialog(self, self.r, ma, jahr).exec():
            self.aktualisieren()

    # ================================================================ Einträge (Liste)
    def _tab_eintraege(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        h = QHBoxLayout()
        h.addWidget(QLabel("Jahr:"))
        self.sp_ejahr = QSpinBox()
        self.sp_ejahr.setRange(2000, 2100)
        self.sp_ejahr.setValue(self.jahr)
        h.addWidget(self.sp_ejahr)
        h.addWidget(QLabel("Mitarbeiter:"))
        self.cb_ema = QComboBox()
        h.addWidget(self.cb_ema)
        h.addWidget(QLabel("Art:"))
        self.cb_eart = QComboBox()
        self.cb_eart.addItem("alle", None)
        for code, (name, farbe) in ARTEN.items():
            self.cb_eart.addItem(farb_icon(farbe), name, code)
        h.addWidget(self.cb_eart)
        h.addStretch()
        b_bear, b_del = QPushButton("Bearbeiten …"), QPushButton("Löschen")
        b_bear.clicked.connect(self._liste_bearbeiten)
        b_del.clicked.connect(self._liste_loeschen)
        h.addWidget(b_bear)
        h.addWidget(b_del)
        lay.addLayout(h)
        self.tbl_e = QTableWidget()
        self.tbl_e.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_e.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_e.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl_e.setAlternatingRowColors(True)
        self.tbl_e.verticalHeader().setVisible(False)
        self.tbl_e.doubleClicked.connect(lambda _: self._liste_bearbeiten())
        lay.addWidget(self.tbl_e)
        self.sp_ejahr.valueChanged.connect(lambda _: self._liste_laden())
        self.cb_ema.currentIndexChanged.connect(lambda _: self._liste_laden())
        self.cb_eart.currentIndexChanged.connect(lambda _: self._liste_laden())
        return w

    def _liste_laden(self):
        aktuell = self.cb_ema.currentData()
        self.cb_ema.blockSignals(True)
        self.cb_ema.clear()
        self.cb_ema.addItem("alle", None)
        for m in self.db.mitarbeiter():
            self.cb_ema.addItem(m["name"], m["id"])
        i = self.cb_ema.findData(aktuell)
        self.cb_ema.setCurrentIndex(max(0, i))
        self.cb_ema.blockSignals(False)

        jahr = self.sp_ejahr.value()
        art = self.cb_eart.currentData()
        namen = {m["id"]: m for m in self.db.mitarbeiter()}
        eintr = [e for e in self.db.abwesenheiten(dt.date(jahr, 1, 1), dt.date(jahr, 12, 31),
                                                   self.cb_ema.currentData())
                 if art is None or e["art"] == art]
        self._liste = eintr
        spalten = ["Mitarbeiter", "Art", "Von", "Bis", "Tage", "Bemerkung", "Erfasst"]
        t = self.tbl_e
        t.clear()
        t.setColumnCount(len(spalten))
        t.setHorizontalHeaderLabels(spalten)
        t.setRowCount(len(eintr))
        for r, e in enumerate(eintr):
            m = namen.get(e["mitarbeiter_id"], {"name": "?"})
            name, farbe = ARTEN.get(e["art"], (e["art"], "#999"))
            tage = self.r.arbeitstage(m, e["von"], e["bis"], bool(e["halbtag"])) if "id" in m else 0
            werte = [m["name"], name + (" (½)" if e["halbtag"] else ""),
                     f"{WOCHENTAGE[e['von'].weekday()]} {e['von']:%d.%m.%Y}",
                     f"{WOCHENTAGE[e['bis'].weekday()]} {e['bis']:%d.%m.%Y}",
                     fmt(tage), e.get("bemerkung") or "",
                     (e.get("erstellt") or "")[:16].replace("T", " ")]
            for c, v in enumerate(werte):
                it = QTableWidgetItem(v)
                if c == 1:
                    it.setIcon(farb_icon(farbe))
                if c == 4:
                    it.setTextAlignment(Qt.AlignCenter)
                t.setItem(r, c, it)
        t.resizeColumnsToContents()
        t.horizontalHeader().setStretchLastSection(True)

    def _liste_auswahl(self) -> dict | None:
        r = self.tbl_e.currentRow()
        return self._liste[r] if 0 <= r < len(self._liste) else None

    def _liste_bearbeiten(self):
        e = self._liste_auswahl()
        if e:
            self.eintrag_bearbeiten(e)

    def _liste_loeschen(self):
        e = self._liste_auswahl()
        if e and QMessageBox.question(self, "Löschen", "Diesen Eintrag löschen?") == QMessageBox.Yes:
            self.db.abw_delete(e["id"])
            self.aktualisieren()

    # ================================================================ Allgemein
    def aktualisieren(self):
        self.r.neu_laden()
        self.r.heute = dt.date.today()
        start, ende = self._zeitraum()
        jahresmodus = self.rb_jahr.isChecked()
        self.lbl_zeitraum.setText(str(self.jahr) if jahresmodus else f"{MONATE[self.monat - 1]} {self.jahr}")
        war_modus = self.model.jahresmodus
        self.model.set_zeitraum(start, ende, jahresmodus)
        if jahresmodus and not war_modus:
            self.view.zu_datum_scrollen(dt.date.today())
        self._heute_panel()
        idx = self.tabs.currentIndex() if hasattr(self, "tabs") else 0
        if idx == 1:
            self._konten_laden()
        elif idx == 2:
            self._liste_laden()

    def _heute_panel(self):
        h = dt.date.today()
        mas = self.db.mitarbeiter(nur_aktive=True)
        da, weg, frei = [], [], []
        for m in mas:
            if not self.r.beschaeftigt(m, h):
                continue
            e = self.r.eintrag_am(m["id"], h)
            if not self.r.arbeitstag(m, h):
                frei.append(m["name"])
            elif e:
                name, farbe = ARTEN.get(e["art"], (e["art"], "#999"))
                zus = " (½ Tag)" if e["halbtag"] else f" bis {e['bis']:%d.%m.}" if e["bis"] > h else ""
                weg.append(f"<span style='color:{farbe}'>■</span> {html.escape(m['name'])} – {name}{zus}")
            else:
                da.append(html.escape(m["name"]))
        fei = self.r.feiertag(h)
        t = f"<h3>Heute, {WOCHENTAGE[h.weekday()]} {h:%d.%m.%Y}</h3>"
        if fei:
            t += f"<p><b>{html.escape(fei)}</b></p>"
        t += f"<p><b style='color:#2E7D32'>Anwesend ({len(da)})</b><br>" + ("<br>".join(da) or "–") + "</p>"
        t += f"<p><b style='color:#C62828'>Abwesend ({len(weg)})</b><br>" + ("<br>".join(weg) or "–") + "</p>"
        if frei:
            t += "<p><b style='color:#777'>Heute kein Arbeitstag</b><br>" + "<br>".join(map(html.escape, frei)) + "</p>"
        # nächste 14 Tage
        kommend = []
        for e in self.db.abwesenheiten(h + dt.timedelta(days=1), h + dt.timedelta(days=14)):
            if e["von"] > h and e["art"] in ("U", "SU", "FB", "UA", "BS"):
                m = self.db.ma_get(e["mitarbeiter_id"])
                if m and m["aktiv"]:
                    kommend.append(f"{e['von']:%d.%m.} {html.escape(m['name'])} – {ARTEN[e['art']][0]}")
        if kommend:
            t += "<p><b>Demnächst (14 Tage)</b><br>" + "<br>".join(kommend[:12]) + "</p>"
        self.lbl_heute.setText(t)

    def mitarbeiter(self):
        MitarbeiterDialog(self, self.db).exec()
        self.aktualisieren()

    def einstellungen(self):
        dlg = EinstellungenDialog(self, self.db)
        if dlg.exec():
            if dlg.neuer_db_pfad:
                from .db import load_config, save_config
                cfg = load_config()
                cfg["db_pfad"] = dlg.neuer_db_pfad
                save_config(cfg)
                try:
                    neu = DB(dlg.neuer_db_pfad)
                except Exception as ex:
                    QMessageBox.critical(self, "Datenbank", f"Datenbank konnte nicht geöffnet werden:\n{ex}")
                    return
                self.db.close()
                self.db = neu
                self.r = Rechner(neu)
                self.model.r = self.r
                self.statusBar().showMessage(f"Datenbank: {neu.path}")
            self.aktualisieren()

    # ================================================================ Drucken / Export
    def _monat_html(self, j: int, mo: int) -> str:
        letzter = calendar.monthrange(j, mo)[1]
        tage = [dt.date(j, mo, d) for d in range(1, letzter + 1)]
        mas = [m for m in self.db.mitarbeiter(nur_aktive=True)
               if any(self.r.beschaeftigt(m, d) for d in tage)]
        eintr = {}
        for e in self.db.abwesenheiten(tage[0], tage[-1]):
            d = max(e["von"], tage[0])
            while d <= min(e["bis"], tage[-1]):
                eintr[(e["mitarbeiter_id"], d)] = e
                d += dt.timedelta(days=1)
        s = (f"<h3>{MONATE[mo - 1]} {j}</h3><table border=1 cellspacing=0 cellpadding=2 "
             "style='border-collapse:collapse; font-size:7pt'><tr><th></th>")
        for d in tage:
            s += f"<th>{WOCHENTAGE[d.weekday()][:2]}<br>{d.day}</th>"
        s += "</tr>"
        for m in mas:
            s += f"<tr><td><b>{html.escape(m['name'])}</b></td>"
            for d in tage:
                e = eintr.get((m["id"], d))
                bg, txt, fg = "", "", "black"
                if not self.r.beschaeftigt(m, d):
                    bg = "#BDBDBD"
                elif e and self.r.arbeitstag(m, d):
                    bg = ARTEN[e["art"]][1]
                    txt = e["art"] + ("½" if e["halbtag"] else "")
                    fg = "black" if e["art"] in HELLE_ARTEN else "white"
                elif d.isoweekday() >= 6:
                    bg = "#E4E4E4"
                elif self.r.feiertag(d):
                    bg = "#FFE3B3"
                elif not self.r.arbeitstag(m, d):
                    bg = "#F1F1F1"
                s += f"<td align=center bgcolor='{bg or '#FFFFFF'}' style='color:{fg}'>{txt}</td>"
            s += "</tr>"
        s += "</table>"
        return s

    def _legende_html(self) -> str:
        return "<p style='font-size:7pt'>" + " &nbsp; ".join(
            f"<span style='background:{f}; color:{'black' if c in HELLE_ARTEN else 'white'}'>&nbsp;{c}&nbsp;</span> {n}"
            for c, (n, f) in ARTEN.items()) + "</p>"

    def drucken(self):
        tab = self.tabs.currentIndex()
        if tab == 1:
            jahr = self.sp_kjahr.value()
            s = f"<h2>Urlaubskonten {jahr}</h2><table border=1 cellspacing=0 cellpadding=3 " \
                "style='border-collapse:collapse; font-size:8pt'><tr><th>Mitarbeiter</th>"
            s += "".join(f"<th>{c}</th>" for c in self.KONTO_SPALTEN) + "</tr>"
            for m in self._konten_mas:
                k = self.r.konto(m, jahr)
                s += f"<tr><td>{html.escape(m['name'])}</td>" + "".join(
                    f"<td align=center>{'<b>' if f else ''}{fmt(w) if w else '–'}{'</b>' if f else ''}</td>"
                    for w, f, _ in self._konto_zeile(k)) + "</tr>"
            s += f"</table><p style='font-size:7pt'>Stand: {dt.date.today():%d.%m.%Y}</p>"
        elif tab == 2:
            s = f"<h2>Abwesenheiten {self.sp_ejahr.value()}</h2><table border=1 cellspacing=0 cellpadding=3 " \
                "style='border-collapse:collapse; font-size:8pt'>"
            t = self.tbl_e
            s += "<tr>" + "".join(f"<th>{t.horizontalHeaderItem(c).text()}</th>" for c in range(t.columnCount())) + "</tr>"
            for r in range(t.rowCount()):
                s += "<tr>" + "".join(f"<td>{html.escape(t.item(r, c).text())}</td>" for c in range(t.columnCount())) + "</tr>"
            s += "</table>"
        else:
            if self.rb_jahr.isChecked():
                s = "".join(self._monat_html(self.jahr, mo) +
                            ("<div style='page-break-after:always'></div>" if mo % 2 == 0 and mo < 12 else "")
                            for mo in range(1, 13))
            else:
                s = self._monat_html(self.jahr, self.monat)
            s = "<h2>Urlaubsplaner</h2>" + s + self._legende_html()
        doc = QTextDocument()
        doc.setHtml(s)
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageOrientation(QPageLayout.Landscape)
        vorschau = QPrintPreviewDialog(printer, self)
        vorschau.setWindowTitle("Druckvorschau")
        vorschau.resize(1100, 800)
        vorschau.paintRequested.connect(doc.print_)
        vorschau.exec()

    def export_csv(self):
        pfad, _ = QFileDialog.getSaveFileName(self, "Export", f"Abwesenheiten_{self.jahr}.csv", "CSV (*.csv)")
        if not pfad:
            return
        namen = {m["id"]: m for m in self.db.mitarbeiter()}
        self.r.neu_laden()
        with open(pfad, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Mitarbeiter", "Art", "Von", "Bis", "Halber Tag", "Arbeitstage", "Bemerkung"])
            for e in self.db.abwesenheiten(dt.date(self.jahr, 1, 1), dt.date(self.jahr, 12, 31)):
                m = namen.get(e["mitarbeiter_id"])
                if not m:
                    continue
                w.writerow([m["name"], ARTEN.get(e["art"], (e["art"],))[0], f"{e['von']:%d.%m.%Y}",
                            f"{e['bis']:%d.%m.%Y}", "ja" if e["halbtag"] else "",
                            fmt(self.r.arbeitstage(m, e["von"], e["bis"], bool(e["halbtag"]))), e["bemerkung"]])
            w.writerow([])
            w.writerow(["Urlaubskonten", self.jahr])
            w.writerow(["Mitarbeiter"] + self.KONTO_SPALTEN)
            for m in self.db.mitarbeiter():
                if self.r.anteil_monate(m, self.jahr) == 0:
                    continue
                k = self.r.konto(m, self.jahr)
                w.writerow([m["name"]] + [fmt(x[0]) for x in self._konto_zeile(k)])
        QMessageBox.information(self, "Export", f"Gespeichert:\n{pfad}")
