"""Startpunkt des Urlaubsplaners."""
import sys
from pathlib import Path

from PySide6.QtCore import QLocale
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from urlaubsplaner import db as dbmod
from urlaubsplaner.dialoge import passwort_pruefen
from urlaubsplaner.hauptfenster import Hauptfenster


def ressource(name: str) -> str:
    basis = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return str(basis / name)


def datenbank_oeffnen() -> dbmod.DB | None:
    cfg = dbmod.load_config()
    pfad = cfg.get("db_pfad") or str(dbmod.default_db_path())
    while True:
        try:
            if not Path(pfad).parent.exists():
                raise FileNotFoundError(f"Ordner nicht erreichbar: {Path(pfad).parent}")
            return dbmod.DB(pfad)
        except Exception as ex:
            antw = QMessageBox.critical(
                None, "Urlaubsplaner",
                f"Die Datenbank konnte nicht geöffnet werden:\n{pfad}\n\n{ex}\n\n"
                "Ist der Server/das Netzlaufwerk erreichbar? Andere Datenbank wählen?",
                QMessageBox.Retry | QMessageBox.Open | QMessageBox.Cancel)
            if antw == QMessageBox.Cancel:
                return None
            if antw == QMessageBox.Open:
                neu, _ = QFileDialog.getSaveFileName(None, "Datenbank wählen", str(dbmod.config_dir()),
                                                     "Urlaubsplaner-Datenbank (*.db)",
                                                     options=QFileDialog.DontConfirmOverwrite)
                if neu:
                    pfad = neu
                    cfg["db_pfad"] = pfad
                    dbmod.save_config(cfg)


def main():
    QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
    app = QApplication(sys.argv)
    app.setApplicationName("Urlaubsplaner")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(ressource("icon.ico")))
    db = datenbank_oeffnen()
    if db is None or not passwort_pruefen(db):
        return 0
    try:
        db.backup()
    except Exception:
        pass
    w = Hauptfenster(db)
    w.showMaximized()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
