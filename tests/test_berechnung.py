import datetime as dt, os, tempfile, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["APPDATA"] = tempfile.mkdtemp()
from urlaubsplaner.db import DB
from urlaubsplaner.berechnung import Rechner, ostersonntag, feiertage_nrw

D = dt.date
def neu():
    return DB(os.path.join(tempfile.mkdtemp(), "t.db"))

def test_ostern():
    assert ostersonntag(2026) == D(2026,4,5)
    assert ostersonntag(2027) == D(2027,3,28)
    f = feiertage_nrw(2026, {"frei_heiligabend":"1"})
    assert D(2026,6,4) in f  # Fronleichnam
    assert D(2026,12,24) in f and D(2026,12,31) not in f

def test_konto_uebertrag_verfall():
    db = neu()
    a = db.ma_speichern(dict(name="Anna", arbeitstage="12345", urlaub_jahr=30, zusatz_jahr=5, aktiv=1, eintritt="2020-01-01"))
    db.set("startjahr", 2025)
    ma = db.ma_get(a)
    # 2025: 20 Tage Urlaub genommen -> Rest 15
    db.abw_add(a, "U", D(2025,7,7), D(2025,8,1))   # 4 Wochen = 20 Tage
    r = Rechner(db, heute=D(2026,2,1))
    k25 = r.konto(ma, 2025)
    assert k25.anspruch == 30 and k25.zusatz == 5 and k25.genommen == 20 and k25.rest == 15, k25
    k26 = r.konto(ma, 2026)
    assert k26.uebertrag == 15 and k26.verfaellt_noch == 15 and k26.verfallen == 0
    # 5 Tage im März nehmen, nach Stichtag: 10 verfallen
    db.abw_add(a, "U", D(2026,3,2), D(2026,3,6))
    r = Rechner(db, heute=D(2026,5,1))
    k26 = r.konto(ma, 2026)
    assert k26.verfallen == 10 and k26.rest == 35+15-10-5, k26
    # Max-Übertrag 5
    db.set("uebertrag_max", 5)
    r = Rechner(db, heute=D(2026,5,1))
    assert r.konto(ma, 2026).uebertrag == 5

def test_teilzeit_feiertag_halbtag_anteilig():
    db = neu()
    b = db.ma_speichern(dict(name="Bea", arbeitstage="135", urlaub_jahr=18, zusatz_jahr=0, aktiv=1, eintritt="2026-07-01"))
    ma = db.ma_get(b)
    r = Rechner(db, heute=D(2026,1,1))
    # Woche 30.3.–3.4.2026: Mo, Mi, Fr(Karfreitag) -> 2 Tage
    assert r.arbeitstage(ma, D(2026,3,30), D(2026,4,3)) == 0  # vor Eintritt
    assert r.konto(ma, 2026).anspruch == 9  # 6/12 von 18
    ma["eintritt"] = None
    assert r.arbeitstage(ma, D(2026,3,30), D(2026,4,3)) == 2
    assert r.arbeitstage(ma, D(2026,4,1), D(2026,4,1), halbtag=True) == 0.5

def test_tage_freimachen_split():
    db = neu()
    a = db.ma_speichern(dict(name="C", arbeitstage="12345", urlaub_jahr=30, aktiv=1))
    db.abw_add(a, "U", D(2026,8,3), D(2026,8,21))
    db.tage_freimachen(a, D(2026,8,10), D(2026,8,12))
    e = [(x["von"], x["bis"]) for x in db.abwesenheiten(ma_id=a)]
    assert e == [(D(2026,8,3), D(2026,8,9)), (D(2026,8,13), D(2026,8,21))], e

def test_manuell():
    db = neu()
    a = db.ma_speichern(dict(name="D", arbeitstage="12345", urlaub_jahr=30, aktiv=1, eintritt="2020-01-01"))
    db.set("startjahr", 2026)
    db.konto_set(dict(mitarbeiter_id=a, jahr=2026, anspruch=None, zusatz=None, uebertrag=7, korrektur=-1))
    r = Rechner(db, heute=D(2026,1,10))
    k = r.konto(db.ma_get(a), 2026)
    assert k.uebertrag == 7 and k.gesamt == 36

def test_kein_phantom_uebertrag():
    db = neu()
    db.set("startjahr", 2026); db.set("verfall_aktiv", 0)
    a = db.ma_speichern(dict(name="E", arbeitstage="12345", urlaub_jahr=30, aktiv=1, eintritt="2015-01-01"))
    r = Rechner(db, heute=D(2026,6,1))
    assert r.konto(db.ma_get(a), 2026).uebertrag == 0
    assert r.konto(db.ma_get(a), 2027).uebertrag == 30
