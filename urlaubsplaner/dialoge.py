"""Dialoge: Eintrag, Mitarbeiter, Jahreskonto, Einstellungen, Passwort."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from . import db as dbmod
from .berechnung import ARTEN, WOCHENTAGE, Rechner, fmt

LEER = QDate(2000, 1, 1)   # Platzhalter für „kein Datum“


def q2d(q: QDate) -> dt.date:
    return dt.date(q.year(), q.month(), q.day())


def d2q(d: dt.date) -> QDate:
    return QDate(d.year, d.month, d.day)


def farb_icon(farbe: str) -> QIcon:
    pm = QPixmap(14, 14)
    pm.fill(QColor(farbe))
    return QIcon(pm)


def datum_feld(optional: bool = False) -> QDateEdit:
    w = QDateEdit()
    w.setCalendarPopup(True)
    w.setDisplayFormat("dd.MM.yyyy")
    if optional:
        w.setMinimumDate(LEER)
        w.setSpecialValueText("–")
        w.setDate(LEER)
    return w


def opt_datum(w: QDateEdit) -> str | None:
    return None if w.date() == LEER else q2d(w.date()).isoformat()


def setze_opt_datum(w: QDateEdit, s: str | None):
    w.setDate(d2q(dt.date.fromisoformat(s)) if s else LEER)


# ====================================================================== Eintrag
class EintragDialog(QDialog):
    def __init__(self, parent, rechner: Rechner, mas: list[dict] | None = None,
                 von: dt.date | None = None, bis: dt.date | None = None,
                 eintrag: dict | None = None, art: str = "U"):
        super().__init__(parent)
        self.r = rechner
        self.eintrag = eintrag
        self.setWindowTitle("Eintrag bearbeiten" if eintrag else "Neuer Eintrag")
        self.alle_ma = rechner.db.mitarbeiter(nur_aktive=True)

        self.cb_ma = QComboBox()
        for m in self.alle_ma:
            self.cb_ma.addItem(m["name"], m["id"])
        self.chk_alle = QCheckBox("für alle Mitarbeiter (z. B. Praxisurlaub)")
        self.lbl_mehrere = QLabel()
        self.cb_art = QComboBox()
        for code, (name, farbe) in ARTEN.items():
            self.cb_art.addItem(farb_icon(farbe), f"{name} ({code})", code)
        self.de_von, self.de_bis = datum_feld(), datum_feld()
        self.chk_halb = QCheckBox("halber Tag")
        self.ed_bem = QLineEdit()
        self.lbl_tage = QLabel()
        self.lbl_tage.setStyleSheet("font-weight: bold;")

        self.mehrere_ids: list[int] = []
        if eintrag:
            m = rechner.db.ma_get(eintrag["mitarbeiter_id"])
            if m and m["id"] not in [x["id"] for x in self.alle_ma]:
                self.cb_ma.addItem(m["name"], m["id"])
            self.cb_ma.setCurrentIndex(self.cb_ma.findData(eintrag["mitarbeiter_id"]))
            self.chk_alle.setVisible(False)
            art, von, bis = eintrag["art"], eintrag["von"], eintrag["bis"]
            self.chk_halb.setChecked(bool(eintrag["halbtag"]))
            self.ed_bem.setText(eintrag.get("bemerkung") or "")
        elif mas:
            if len(mas) == 1:
                self.cb_ma.setCurrentIndex(self.cb_ma.findData(mas[0]["id"]))
            else:
                self.mehrere_ids = [m["id"] for m in mas]
                self.cb_ma.setEnabled(False)
                self.lbl_mehrere.setText(", ".join(m["name"] for m in mas))
        von = von or dt.date.today()
        bis = bis or von
        self.cb_art.setCurrentIndex(self.cb_art.findData(art))
        self.de_von.setDate(d2q(von))
        self.de_bis.setDate(d2q(bis))

        f = QFormLayout()
        f.addRow("Mitarbeiter:", self.cb_ma)
        if self.mehrere_ids:
            f.addRow("", self.lbl_mehrere)
        f.addRow("", self.chk_alle)
        f.addRow("Art:", self.cb_art)
        f.addRow("Von:", self.de_von)
        f.addRow("Bis:", self.de_bis)
        f.addRow("", self.chk_halb)
        f.addRow("Bemerkung:", self.ed_bem)
        f.addRow("Arbeitstage:", self.lbl_tage)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Speichern")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(f)
        lay.addWidget(bb)

        for w in (self.de_von, self.de_bis):
            w.dateChanged.connect(self._update)
        self.chk_halb.toggled.connect(self._update)
        self.cb_ma.currentIndexChanged.connect(self._update)
        self.chk_alle.toggled.connect(lambda on: self.cb_ma.setEnabled(not on and not self.mehrere_ids))
        self._update()

    def ma_ids(self) -> list[int]:
        if self.chk_alle.isChecked():
            return [m["id"] for m in self.alle_ma]
        if self.mehrere_ids:
            return self.mehrere_ids
        return [self.cb_ma.currentData()]

    def _update(self):
        von, bis = q2d(self.de_von.date()), q2d(self.de_bis.date())
        if bis < von:
            self.de_bis.setDate(self.de_von.date())
            return
        self.chk_halb.setEnabled(von == bis)
        if von != bis:
            self.chk_halb.setChecked(False)
        ma = self.r.db.ma_get(self.ma_ids()[0]) if self.ma_ids() and self.ma_ids()[0] else None
        if ma:
            n = self.r.arbeitstage(ma, von, bis, self.chk_halb.isChecked())
            self.lbl_tage.setText(f"{fmt(n)} Tag(e) für {ma['name']}")

    def _ok(self):
        if not self.ma_ids() or self.ma_ids()[0] is None:
            QMessageBox.warning(self, "Eintrag", "Bitte zuerst einen Mitarbeiter anlegen.")
            return
        self.accept()

    def werte(self) -> dict:
        return dict(ma_ids=self.ma_ids(), art=self.cb_art.currentData(),
                    von=q2d(self.de_von.date()), bis=q2d(self.de_bis.date()),
                    halbtag=self.chk_halb.isChecked(), bemerkung=self.ed_bem.text().strip())


# ====================================================================== Mitarbeiter
class MitarbeiterDialog(QDialog):
    def __init__(self, parent, db: dbmod.DB):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Mitarbeiter verwalten")
        self.resize(760, 520)
        self.aktuell: int | None = None

        self.liste = QListWidget()
        self.liste.currentRowChanged.connect(self._auswahl)
        b_neu, b_hoch, b_runter = QPushButton("Neu"), QPushButton("▲"), QPushButton("▼")
        b_neu.clicked.connect(self._neu)
        b_hoch.clicked.connect(lambda: self._schieben(-1))
        b_runter.clicked.connect(lambda: self._schieben(1))
        links = QVBoxLayout()
        links.addWidget(self.liste)
        lb = QHBoxLayout()
        lb.addWidget(b_neu)
        lb.addStretch()
        lb.addWidget(b_hoch)
        lb.addWidget(b_runter)
        links.addLayout(lb)

        self.ed_name, self.ed_kuerzel = QLineEdit(), QLineEdit()
        self.ed_kuerzel.setMaxLength(4)
        self.de_ein, self.de_aus = datum_feld(True), datum_feld(True)
        self.chk_tage = []
        tage_w = QWidget()
        tl = QHBoxLayout(tage_w)
        tl.setContentsMargins(0, 0, 0, 0)
        for i, wt in enumerate(WOCHENTAGE[:6]):
            c = QCheckBox(wt)
            self.chk_tage.append(c)
            tl.addWidget(c)
        tl.addStretch()
        self.sp_urlaub = QDoubleSpinBox()
        self.sp_urlaub.setRange(0, 60)
        self.sp_urlaub.setSingleStep(0.5)
        self.sp_urlaub.setSuffix(" Tage")
        self.sp_urlaub.setDecimals(1)
        self.sp_zusatz = QDoubleSpinBox()
        self.sp_zusatz.setRange(0, 30)
        self.sp_zusatz.setSingleStep(0.5)
        self.sp_zusatz.setSuffix(" Tage")
        self.sp_zusatz.setDecimals(1)
        self.ed_zgrund = QLineEdit()
        self.ed_zgrund.setPlaceholderText("z. B. Schwerbehinderung, Betriebszugehörigkeit")
        self.chk_aktiv = QCheckBox("aktiv (im Planer anzeigen)")
        self.ed_notiz = QPlainTextEdit()
        self.ed_notiz.setMaximumHeight(70)

        form = QFormLayout()
        form.addRow("Name:", self.ed_name)
        form.addRow("Kürzel:", self.ed_kuerzel)
        form.addRow("Eintritt:", self.de_ein)
        form.addRow("Austritt:", self.de_aus)
        form.addRow("Arbeitstage:", tage_w)
        form.addRow("Urlaubsanspruch/Jahr:", self.sp_urlaub)
        form.addRow("Zusatzurlaub/Jahr:", self.sp_zusatz)
        form.addRow("Grund Zusatzurlaub:", self.ed_zgrund)
        form.addRow("", self.chk_aktiv)
        form.addRow("Notiz:", self.ed_notiz)
        hinweis = QLabel("Urlaubsanspruch in Arbeitstagen bezogen auf die angekreuzten Arbeitstage.\n"
                         "Gesetzliches Minimum: 4 Wochen (bei 5-Tage-Woche 20 Tage).")
        hinweis.setStyleSheet("color: #666;")
        form.addRow("", hinweis)

        self.b_speichern, self.b_loeschen = QPushButton("Speichern"), QPushButton("Löschen")
        self.b_speichern.setDefault(True)
        self.b_speichern.clicked.connect(self._speichern)
        self.b_loeschen.clicked.connect(self._loeschen)
        b_schliessen = QPushButton("Schließen")
        b_schliessen.clicked.connect(self.accept)
        rb = QHBoxLayout()
        rb.addWidget(self.b_loeschen)
        rb.addStretch()
        rb.addWidget(self.b_speichern)
        rb.addWidget(b_schliessen)
        rechts = QVBoxLayout()
        rechts.addLayout(form)
        rechts.addStretch()
        rechts.addLayout(rb)

        lay = QHBoxLayout(self)
        lay.addLayout(links, 2)
        lay.addLayout(rechts, 5)
        self._laden()
        if self.liste.count():
            self.liste.setCurrentRow(0)
        else:
            self._neu()

    def _laden(self, waehle: int | None = None):
        self.liste.blockSignals(True)
        self.liste.clear()
        for m in self.db.mitarbeiter():
            it = QListWidgetItem(m["name"] + ("" if m["aktiv"] else "  (inaktiv)"))
            it.setData(Qt.UserRole, m["id"])
            if not m["aktiv"]:
                it.setForeground(QColor("#999"))
            self.liste.addItem(it)
        self.liste.blockSignals(False)
        if waehle:
            for i in range(self.liste.count()):
                if self.liste.item(i).data(Qt.UserRole) == waehle:
                    self.liste.setCurrentRow(i)

    def _auswahl(self, row: int):
        if row < 0:
            return
        m = self.db.ma_get(self.liste.item(row).data(Qt.UserRole))
        self.aktuell = m["id"]
        self.ed_name.setText(m["name"])
        self.ed_kuerzel.setText(m["kuerzel"] or "")
        setze_opt_datum(self.de_ein, m["eintritt"])
        setze_opt_datum(self.de_aus, m["austritt"])
        for i, c in enumerate(self.chk_tage):
            c.setChecked(str(i + 1) in (m["arbeitstage"] or ""))
        self.sp_urlaub.setValue(m["urlaub_jahr"] or 0)
        self.sp_zusatz.setValue(m["zusatz_jahr"] or 0)
        self.ed_zgrund.setText(m["zusatz_grund"] or "")
        self.chk_aktiv.setChecked(bool(m["aktiv"]))
        self.ed_notiz.setPlainText(m["notiz"] or "")
        self.b_loeschen.setEnabled(True)

    def _neu(self):
        self.liste.clearSelection()
        self.aktuell = None
        self.ed_name.clear()
        self.ed_kuerzel.clear()
        self.de_ein.setDate(LEER)
        self.de_aus.setDate(LEER)
        for i, c in enumerate(self.chk_tage):
            c.setChecked(i < 5)
        self.sp_urlaub.setValue(30)
        self.sp_zusatz.setValue(0)
        self.ed_zgrund.clear()
        self.chk_aktiv.setChecked(True)
        self.ed_notiz.clear()
        self.b_loeschen.setEnabled(False)
        self.ed_name.setFocus()

    def _speichern(self):
        name = self.ed_name.text().strip()
        if not name:
            QMessageBox.warning(self, "Mitarbeiter", "Bitte einen Namen eingeben.")
            return
        tage = "".join(str(i + 1) for i, c in enumerate(self.chk_tage) if c.isChecked())
        if not tage:
            QMessageBox.warning(self, "Mitarbeiter", "Bitte mindestens einen Arbeitstag ankreuzen.")
            return
        alt = self.db.ma_get(self.aktuell) if self.aktuell else {}
        d = dict(id=self.aktuell, name=name, kuerzel=self.ed_kuerzel.text().strip(),
                 eintritt=opt_datum(self.de_ein), austritt=opt_datum(self.de_aus), arbeitstage=tage,
                 urlaub_jahr=self.sp_urlaub.value(), zusatz_jahr=self.sp_zusatz.value(),
                 zusatz_grund=self.ed_zgrund.text().strip(), aktiv=int(self.chk_aktiv.isChecked()),
                 sortierung=alt.get("sortierung") if alt else None, notiz=self.ed_notiz.toPlainText())
        ma_id = self.db.ma_speichern(d)
        self._laden(ma_id)

    def _loeschen(self):
        if not self.aktuell:
            return
        m = self.db.ma_get(self.aktuell)
        n = len(self.db.abwesenheiten(ma_id=self.aktuell))
        antw = QMessageBox.question(
            self, "Mitarbeiter löschen",
            f"„{m['name']}“ mit {n} Einträgen endgültig löschen?\n\n"
            "Tipp: Ausgeschiedene Mitarbeiter besser mit Austrittsdatum versehen "
            "oder auf „inaktiv“ setzen – dann bleiben die Daten erhalten.")
        if antw == QMessageBox.Yes:
            self.db.ma_loeschen(self.aktuell)
            self._laden()
            self._neu()

    def _schieben(self, richtung: int):
        row = self.liste.currentRow()
        ziel = row + richtung
        if row < 0 or not (0 <= ziel < self.liste.count()):
            return
        a = self.liste.item(row).data(Qt.UserRole)
        b = self.liste.item(ziel).data(Qt.UserRole)
        self.db.ma_tauschen(a, b)
        self._laden(a)


# ====================================================================== Jahreskonto
class KontoDialog(QDialog):
    def __init__(self, parent, rechner: Rechner, ma: dict, jahr: int):
        super().__init__(parent)
        self.r, self.ma, self.jahr = rechner, ma, jahr
        self.setWindowTitle(f"Urlaubskonto {jahr} – {ma['name']}")
        k = rechner.konto(ma, jahr)
        m = rechner.db.konto_get(ma["id"], jahr)

        info = QLabel(self._erklaerung(k))
        info.setTextFormat(Qt.RichText)

        def opt_spin(wert, auto, max_=99):
            chk = QCheckBox("abweichend:")
            sp = QDoubleSpinBox()
            sp.setRange(-max_, max_)
            sp.setSingleStep(0.5)
            sp.setDecimals(1)
            chk.setChecked(wert is not None)
            sp.setValue(wert if wert is not None else auto)
            sp.setEnabled(wert is not None)
            chk.toggled.connect(sp.setEnabled)
            h = QHBoxLayout()
            h.addWidget(chk)
            h.addWidget(sp)
            h.addWidget(QLabel(f"(automatisch: {fmt(auto)})"))
            h.addStretch()
            return chk, sp, h

        self.r.neu_laden()
        # automatische Werte ohne manuelle Abweichungen berechnen
        auto_ansp = k.anspruch if m["anspruch"] is None else self._auto("anspruch")
        auto_zus = k.zusatz if m["zusatz"] is None else self._auto("zusatz")
        auto_ueb = k.uebertrag if m["uebertrag"] is None else self._auto("uebertrag")
        self.c_a, self.s_a, h_a = opt_spin(m["anspruch"], auto_ansp)
        self.c_z, self.s_z, h_z = opt_spin(m["zusatz"], auto_zus)
        self.c_u, self.s_u, h_u = opt_spin(m["uebertrag"], auto_ueb)
        self.sp_korr = QDoubleSpinBox()
        self.sp_korr.setRange(-99, 99)
        self.sp_korr.setSingleStep(0.5)
        self.sp_korr.setDecimals(1)
        self.sp_korr.setValue(m["korrektur"] or 0)
        self.ed_notiz = QLineEdit(m["notiz"] or "")

        g = QGroupBox("Manuelle Anpassungen für dieses Jahr")
        f = QFormLayout(g)
        f.addRow("Urlaubsanspruch:", h_a)
        f.addRow("Zusatzurlaub:", h_z)
        f.addRow("Übertrag Vorjahr:", h_u)
        f.addRow("Korrektur (+/−):", self.sp_korr)
        f.addRow("Notiz:", self.ed_notiz)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Speichern")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._speichern)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(info)
        lay.addWidget(g)
        lay.addWidget(bb)

    def _auto(self, feld: str) -> float:
        """Berechnet den automatischen Wert, indem die Abweichung kurzzeitig ignoriert wird."""
        db = self.r.db
        m = db.konto_get(self.ma["id"], self.jahr)
        alt = m[feld]
        m[feld] = None
        db.konto_set(m)
        self.r.neu_laden()
        wert = getattr(self.r.konto(self.ma, self.jahr), feld)
        m[feld] = alt
        db.konto_set(m)
        self.r.neu_laden()
        return wert

    @staticmethod
    def _erklaerung(k) -> str:
        zeilen = [
            ("Urlaubsanspruch" + ("" if k.anteil_monate == 12 else f" (anteilig {k.anteil_monate}/12)"), k.anspruch),
            ("+ Zusatzurlaub", k.zusatz),
            ("+ Übertrag aus Vorjahr", k.uebertrag),
            ("+ Korrektur", k.korrektur),
            ("− verfallen", -k.verfallen),
            ("= verfügbar", k.gesamt),
            ("− genommen (bis heute)", -k.genommen),
            ("− geplant", -k.geplant),
            ("= Resturlaub", k.rest),
        ]
        html = "<table cellspacing=4>"
        for t, w in zeilen:
            fett = t.startswith("=")
            html += (f"<tr><td>{'<b>' if fett else ''}{t}{'</b>' if fett else ''}</td>"
                     f"<td align=right>{'<b>' if fett else ''}{fmt(w)}{'</b>' if fett else ''}</td></tr>")
        html += "</table>"
        if k.verfaellt_noch > 0 and k.verfall_datum:
            html += (f"<p style='color:#C62828'>Achtung: {fmt(k.verfaellt_noch)} Tag(e) Übertrag verfallen am "
                     f"{k.verfall_datum:%d.%m.%Y}, wenn sie bis dahin nicht genommen werden.</p>")
        return html

    def _speichern(self):
        self.r.db.konto_set(dict(
            mitarbeiter_id=self.ma["id"], jahr=self.jahr,
            anspruch=self.s_a.value() if self.c_a.isChecked() else None,
            zusatz=self.s_z.value() if self.c_z.isChecked() else None,
            uebertrag=self.s_u.value() if self.c_u.isChecked() else None,
            korrektur=self.sp_korr.value(), notiz=self.ed_notiz.text().strip()))
        self.accept()


# ====================================================================== Einstellungen
class EinstellungenDialog(QDialog):
    def __init__(self, parent, db: dbmod.DB):
        super().__init__(parent)
        self.db = db
        self.neuer_db_pfad: str | None = None
        self.setWindowTitle("Einstellungen")
        self.setMinimumWidth(640)
        e = db.einstellungen()

        g1 = QGroupBox("Feiertage (Nordrhein-Westfalen)")
        l1 = QVBoxLayout(g1)
        self.c_ha = QCheckBox("Heiligabend (24.12.) Praxis geschlossen")
        self.c_si = QCheckBox("Silvester (31.12.) Praxis geschlossen")
        self.c_rm = QCheckBox("Rosenmontag Praxis geschlossen")
        for c, k in ((self.c_ha, "frei_heiligabend"), (self.c_si, "frei_silvester"), (self.c_rm, "frei_rosenmontag")):
            c.setChecked(e.get(k) == "1")
            l1.addWidget(c)

        g2 = QGroupBox("Urlaubsübertrag ins nächste Jahr")
        f2 = QFormLayout()
        self.c_ueb = QCheckBox("Resturlaub automatisch übertragen")
        self.c_ueb.setChecked(e.get("uebertrag_aktiv") == "1")
        self.sp_max = QDoubleSpinBox()
        self.sp_max.setRange(0, 60)
        self.sp_max.setSingleStep(0.5)
        self.sp_max.setSpecialValueText("unbegrenzt")
        self.sp_max.setSuffix(" Tage")
        self.sp_max.setDecimals(1)
        self.sp_max.setValue(float(e.get("uebertrag_max") or 0))
        self.sp_max.setMaximumWidth(140)
        self.c_verf = QCheckBox("Übertrag verfällt, wenn nicht genommen bis")
        self.c_verf.setChecked(e.get("verfall_aktiv") == "1")
        self.ed_verf = QLineEdit(e.get("verfall_datum") or "31.03.")
        self.ed_verf.setInputMask("99.99.")
        self.ed_verf.setMaximumWidth(70)
        hv = QHBoxLayout()
        hv.addWidget(self.c_verf)
        hv.addWidget(self.ed_verf)
        hv.addStretch()
        self.c_ant = QCheckBox("Anspruch bei Eintritt/Austritt im Jahr anteilig (volle Monate)")
        self.c_ant.setChecked(e.get("anteilig") == "1")
        f2.addRow(self.c_ueb)
        f2.addRow("max. übertragbar:", self.sp_max)
        f2.addRow(hv)
        f2.addRow(self.c_ant)
        self.sp_start = QSpinBox()
        self.sp_start.setRange(2000, 2100)
        self.sp_start.setValue(int(e.get("startjahr") or dt.date.today().year))
        self.sp_start.setMaximumWidth(140)
        f2.addRow("Erfassung im Programm ab Jahr:", self.sp_start)
        hinw = QLabel("Den Resturlaub aus der Zeit vor dem Programmstart bitte einmalig im Urlaubskonto "
                      "des ersten Jahres als „Übertrag Vorjahr“ eintragen. "
                      "Einzelfälle (z. B. Übertrag wegen Krankheit, abweichende Vereinbarung) lassen sich "
                      "im Urlaubskonto des Mitarbeiters per Doppelklick manuell anpassen.")
        hinw.setWordWrap(True)
        hinw.setStyleSheet("color:#666")
        v2 = QVBoxLayout()
        v2.addLayout(f2)
        v2.addWidget(hinw)

        g3 = QGroupBox("Planer")
        f3 = QFormLayout(g3)
        self.sp_abw = QSpinBox()
        self.sp_abw.setRange(0, 50)
        self.sp_abw.setSpecialValueText("keine Warnung")
        self.sp_abw.setValue(int(float(e.get("max_abwesend") or 0)))
        f3.addRow("Warnen, wenn mehr als … gleichzeitig fehlen:", self.sp_abw)

        g4 = QGroupBox("Datenbank und Datenschutz")
        f4 = QFormLayout()
        self.lbl_db = QLabel(db.path)
        self.lbl_db.setWordWrap(True)
        self.lbl_db.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b_db = QPushButton("Andere Datenbank wählen / neu anlegen …")
        b_db.clicked.connect(self._db_waehlen)
        self.b_pw = QPushButton("Passwort ändern …" if db.get("pw_hash", "") else "Passwortschutz einrichten …")
        self.b_pw.clicked.connect(self._pw)
        f4.addRow("Datei:", self.lbl_db)
        f4.addRow("", b_db)
        f4.addRow("Programmstart:", self.b_pw)
        hinw2 = QLabel("Die Datenbank kann später auf dem Praxisserver liegen (Netzlaufwerk). "
                       f"Tägliche Sicherungen: {dbmod.config_dir() / 'Sicherungen'}")
        hinw2.setWordWrap(True)
        hinw2.setStyleSheet("color:#666")
        g4l = QVBoxLayout(g4)
        g4l.addLayout(f4)
        g4l.addWidget(hinw2)

        g2.setLayout(v2)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Speichern")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self._speichern)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        for g in (g1, g2, g3, g4):
            lay.addWidget(g)
        lay.addWidget(bb)

    def _db_waehlen(self):
        pfad, _ = QFileDialog.getSaveFileName(
            self, "Datenbank wählen oder neu anlegen", str(Path(self.db.path).parent),
            "Urlaubsplaner-Datenbank (*.db)", options=QFileDialog.DontConfirmOverwrite)
        if pfad:
            if not pfad.lower().endswith(".db"):
                pfad += ".db"
            self.neuer_db_pfad = pfad
            self.lbl_db.setText(pfad + "  (wird nach dem Speichern geöffnet)")

    def _pw(self):
        alt = self.db.get("pw_hash", "")
        if alt:
            pw, ok = QInputDialog.getText(self, "Passwort", "Bisheriges Passwort:", QLineEdit.Password)
            if not ok:
                return
            if not dbmod.check_pw(pw, alt):
                QMessageBox.warning(self, "Passwort", "Das Passwort ist falsch.")
                return
        pw1, ok = QInputDialog.getText(self, "Passwort",
                                       "Neues Passwort (leer lassen = Passwortschutz entfernen):",
                                       QLineEdit.Password)
        if not ok:
            return
        if pw1:
            pw2, ok = QInputDialog.getText(self, "Passwort", "Passwort wiederholen:", QLineEdit.Password)
            if not ok or pw1 != pw2:
                QMessageBox.warning(self, "Passwort", "Die Passwörter stimmen nicht überein.")
                return
            self.db.set("pw_hash", dbmod.hash_pw(pw1))
            QMessageBox.information(self, "Passwort", "Passwortschutz ist eingerichtet.")
        else:
            self.db.set("pw_hash", "")
            QMessageBox.information(self, "Passwort", "Passwortschutz wurde entfernt.")
        self.b_pw.setText("Passwort ändern …" if self.db.get("pw_hash", "") else "Passwortschutz einrichten …")

    def _speichern(self):
        db = self.db
        db.set("frei_heiligabend", self.c_ha.isChecked())
        db.set("frei_silvester", self.c_si.isChecked())
        db.set("frei_rosenmontag", self.c_rm.isChecked())
        db.set("uebertrag_aktiv", self.c_ueb.isChecked())
        db.set("uebertrag_max", self.sp_max.value())
        db.set("verfall_aktiv", self.c_verf.isChecked())
        db.set("verfall_datum", self.ed_verf.text())
        db.set("anteilig", self.c_ant.isChecked())
        db.set("max_abwesend", self.sp_abw.value())
        db.set("startjahr", self.sp_start.value())
        self.accept()


# ====================================================================== Anmeldung
def passwort_pruefen(db: dbmod.DB) -> bool:
    gespeichert = db.get("pw_hash", "")
    if not gespeichert:
        return True
    for _ in range(3):
        pw, ok = QInputDialog.getText(None, "Urlaubsplaner", "Passwort:", QLineEdit.Password)
        if not ok:
            return False
        if dbmod.check_pw(pw, gespeichert):
            return True
        QMessageBox.warning(None, "Urlaubsplaner", "Falsches Passwort.")
    return False
