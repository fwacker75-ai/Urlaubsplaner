# Urlaubsplaner

Einfache Urlaubs- und Abwesenheitsverwaltung für eine kleine Praxis (Windows).

## Funktionen
- **Planer** im Monats- oder Jahresraster: Mitarbeiter × Tage, farbig, Wochenenden und Feiertage (NRW) grau/orange
- Zeile **„Abwesend gesamt“** pro Tag, Warnung bei zu vielen gleichzeitig Abwesenden
- Seitenleiste **„Heute“**: wer ist da, wer fehlt (bis wann), was steht in den nächsten 14 Tagen an
- Abwesenheitsarten: Urlaub (auch ½ Tag), Sonderurlaub, Überstundenausgleich, Fortbildung, Berufsschule, Krank, Kind krank, Unentschuldigt, Sonstiges
- **Urlaubskonten** je Jahr: Anspruch, Zusatzurlaub, Übertrag, Verfall, Korrektur, genommen, geplant, Rest sowie Krank-/Fehltage
- **Übertrag** automatisch, optional begrenzt und mit Verfallsdatum (Standard 31.03.); Einzelfälle manuell anpassbar
- Teilzeit über Arbeitstage je Mitarbeiter, anteiliger Anspruch bei Ein-/Austritt
- Drucken/PDF, CSV-Export, tägliche Sicherung (30 Tage), optionaler Passwortschutz

## Bedienung im Planer
Tage mit der Maus markieren (auch über mehrere Mitarbeiter), dann Rechtsklick oder Taste:
`U` Urlaub · `K` Krank · `F` Fortbildung · `S` Sonderurlaub · `B` Berufsschule · `Entf` löschen · `Enter` mit Bemerkung.
Doppelklick auf einen Eintrag öffnet ihn zum Bearbeiten.

## Daten
Standard: `%APPDATA%\Urlaubsplaner\urlaubsplaner.db`. Unter *Einstellungen* kann eine andere Datei gewählt werden,
z. B. auf dem Praxisserver (`\\SERVER\Freigabe\urlaubsplaner.db`). Sicherungen: `%APPDATA%\Urlaubsplaner\Sicherungen`.

## Setup bauen
Jeder Push auf `main` baut über GitHub Actions eine `Urlaubsplaner-Setup-x.y.z.exe` (Reiter *Actions* → Artefakt).
Ein Tag `v1.0.0` erzeugt zusätzlich ein Release.

Lokal: `pip install -r requirements.txt` und `python main.py`.
