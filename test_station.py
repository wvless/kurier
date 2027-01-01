"""Prueft docs/station.py ohne Browser: mehrere Stationen an einer simulierten Funkstrecke.  python3 test_station.py"""
import filecmp
import json
import os
import sys

import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HIER, os.path.join(HIER, "docs")]
import kurier as k
import station as s

# shortcut: docs/kurier.py ist eine Kopie, weil GitHub Pages nur den Ordner docs/ ausliefert; nach jeder Aenderung
# an kurier.py: cp kurier.py docs/  (bei einem Build-Schritt fuer die Website entfaellt die Kopie)
assert filecmp.cmp(os.path.join(HIER, "kurier.py"), os.path.join(HIER, "docs", "kurier.py"), False), "docs/kurier.py veraltet: cp kurier.py docs/"

# Offline-Speicher: docs/sw.js muss genau die Dateien der Website kennen, und VERSION muss sich mit jeder Aenderung
# aendern, sonst behalten installierte Geraete den alten Stand.
def offline_soll():
    import hashlib
    docs = os.path.join(HIER, "docs")
    dateien = sorted(os.path.relpath(os.path.join(d, f), docs).replace(os.sep, "/") for d, _, fs in os.walk(docs) for f in fs
                     if "__pycache__" not in d and f not in ("sw.js", ".nojekyll", "HERKUNFT.txt"))
    h = hashlib.sha256()
    for f in dateien:
        h.update(f.encode() + open(os.path.join(docs, f), "rb").read())
    return 'const VERSION = "kurier-%s";\nconst DATEIEN = %s;\n' % (h.hexdigest()[:12], json.dumps(["./"] + dateien))


if "sw" in sys.argv[1:]:                                    # python3 test_station.py sw: traegt die Werte ein
    import re
    sw = os.path.join(HIER, "docs", "sw.js")
    alt = open(sw).read()
    open(sw, "w").write(re.sub(r'const VERSION = .*\nconst DATEIEN = .*\n', lambda _: offline_soll(), alt))
assert offline_soll() in open(os.path.join(HIER, "docs", "sw.js")).read(), "docs/sw.js veraltet: python3 test_station.py sw"

FS, SCHRITT = k.FS, 2000


def luft(stationen, dauer, stoer=(), rausch=.02, aktion=None):
    """Laesst die Stationen dauer s miteinander funken. Wer sendet, hoert nichts (wie die Website).
    stoer = [(von, bis)] in s: in dieser Zeit ist die Strecke tot. -> Ereignisse als (Zeit, Station, Ereignis)."""
    rng = np.random.default_rng(5)
    aus = [np.zeros(0) for _ in stationen]
    log = []
    for i in range(int(dauer * FS / SCHRITT)):
        t = i * SCHRITT / FS
        if aktion:
            aktion(t)
        tx = [np.r_[a[:SCHRITT], np.zeros(SCHRITT)][:SCHRITT] for a in aus]
        aus = [a[SCHRITT:] for a in aus]
        if any(a <= t < b for a, b in stoer):
            tx = [0 * x for x in tx]
        for n, st in enumerate(stationen):
            x = sum(tx) - tx[n] + rausch * rng.standard_normal(SCHRITT)
            for e in st.feed(0 * x if tx[n].any() else x):
                log.append((round(t, 2), n, e))
                if e["art"] == "sende":
                    aus[n] = np.r_[aus[n], np.zeros(800), e["audio"]]   # 0,1 s Verzoegerung bis zum Lautsprecher
    return log


def arten(log, n, art):
    return [(t, e) for t, i, e in log if i == n and e["art"] == art]


# 1. Abtastrate: 48 kHz und 44,1 kHz rein, Text raus
x = np.r_[np.zeros(3000), k.transmit(b"USER1>CQ: Test der Abtastrate", "3"), np.zeros(16000)]
for rate in (48000, 44100):
    hoch = np.interp(np.arange(0, len(x), FS / rate), np.arange(len(x)), x)
    st = s.Station("USER9")
    ev = [e for i in range(0, len(hoch), 4096) for e in st.feed(hoch[i:i + 4096], rate)]
    assert [e["text"] for e in ev if e["art"] == "text"] == ["Test der Abtastrate"], (rate, ev)

# 2. Foto an USER2 mit Aussetzer: Quittung, Nachsendung, Quittung; USER3 hoert nur mit
foto = open(os.path.join(HIER, "hoerproben", "lage.avif"), "rb").read()
u = [s.Station("USER1", 1), s.Station("USER2", 2), s.Station("USER3", 3)]
u[0].sende("user2", "3", datei=("lage.avif", foto))
n, sendezeit, gesamt = u[0].dauer("USER2", "3", datei=("lage.avif", foto))
log = luft(u, 40, stoer=[(10.2, 10.9)])
for i in (1, 2):
    d = arten(log, i, "datei")
    assert len(d) == 1 and d[0][1]["daten"] == foto and d[0][1]["name"] == "lage.avif" and d[0][1]["von"] == "USER1", (i, d)
q = arten(log, 0, "quittung")
assert [e["fehlt"] for _, e in q] == [[7], None] and len(arten(log, 0, "zugestellt")) == 1, q
assert [e["text"] for _, e in arten(log, 0, "sende")] == ["Nachricht", "Nachsendung"]
assert [e["text"] for _, e in arten(log, 1, "sende")] == ["Quittung", "Quittung"]
assert not arten(log, 2, "sende"), "ein Mithoerer darf nie senden"
assert n == 14 and abs(sendezeit - arten(log, 0, "sende")[0][1]["dauer"]) < .2, (n, sendezeit)
fertig = arten(log, 0, "zugestellt")[0][0]
assert fertig < 34, fertig
print(f"Foto mit Aussetzer: zugestellt nach {fertig} s")

# 3. CQ: alle lesen es, niemand quittiert; dieselbe Meldung kurz danach noch einmal wird nicht doppelt gezeigt
u = [s.Station("USER1", 1), s.Station("USER2", 2), s.Station("USER3", 3)]
u[0].sende("", "2", text="Bochum, höre auf diesem Kanal")
log = luft(u, 9, aktion=lambda t: t == 4 and u[0].sende("CQ", "2", text="Bochum, höre auf diesem Kanal"))
for i in (1, 2):
    assert [(e["von"], e["an"], e["text"]) for _, e in arten(log, i, "text")] == [("USER1", "CQ", "Bochum, höre auf diesem Kanal")], i
    assert not arten(log, i, "sende")
assert len(arten(log, 0, "sende")) == 2

# 4. Lange Sendung in Stufe 2 (drei Abschnitte): USER3 will mittendrin senden und muss warten, bis USER2
#    "vollstaendig" quittiert hat (Kanalzugriff Regel 2). Das Sendekonto haelt 50 % ein.
u = [s.Station("USER1", 1), s.Station("USER2", 2), s.Station("USER3", 3)]
u[0].sende("USER2", "2", datei=("lage.avif", foto))
n, sendezeit, gesamt = u[0].dauer("USER2", "2", datei=("lage.avif", foto))
log = luft(u, gesamt + 25, aktion=lambda t: t == 30 and u[2].sende("USER1", "2", text="Brauche Verbandmaterial"))
assert arten(log, 1, "datei")[0][1]["daten"] == foto
tx = arten(log, 0, "sende")
assert [e["text"] for _, e in tx] == ["Nachricht", "Fortsetzung", "Fortsetzung", "Quittung"], [(t, e["text"]) for t, e in tx]
tx = tx[:3]                                                 # die Quittung am Ende gilt der Meldung von USER3
for (t1, e1), (t2, _) in zip(tx, tx[1:]):
    assert t2 - (t1 + e1["dauer"]) >= s.LUECKE - .3, "Hoerzeit zwischen zwei Abschnitten zu kurz"
ende = tx[-1][0] + tx[-1][1]["dauer"]
assert abs(ende - gesamt) < 3, (ende, gesamt)
assert sum(e["dauer"] for _, e in tx) <= k.BURST + (ende - k.BURST) * k.DUTY + 1, "Sendekonto ueberzogen"
fertig = arten(log, 0, "zugestellt")[0][0]
t3 = arten(log, 2, "sende")[0][0]
assert t3 > fertig, f"USER3 sendet bei {t3} s in die offene Nachricht (fertig erst bei {fertig} s)"
assert [e["text"] for _, e in arten(log, 0, "text")] == ["Brauche Verbandmaterial"]
assert len(arten(log, 2, "zugestellt")) == 1
print(f"Lange Sendung: {ende:.0f} s (Vorschau {gesamt:.0f} s), USER3 wartet bis {t3} s")

# 5. Stufe 1: Text wird in Stufe 1 quittiert; Datei wird abgelehnt
u = [s.Station("USER1", 1), s.Station("USER2", 2)]
u[0].sende("USER2", "1", text="Pegel 4,20 m")
log = luft(u, 20, rausch=.5)
assert [e["text"] for _, e in arten(log, 1, "text")] == ["Pegel 4,20 m"] and len(arten(log, 0, "zugestellt")) == 1
try:
    u[0].sende("USER2", "1", datei=("a.jpg", b"x"))
    raise AssertionError("Datei in Stufe 1 angenommen")
except ValueError:
    pass
print("Stationstest ok")
