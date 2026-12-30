"""Erzeugt die Hoerproben neu und prueft sie mit dem Referenzempfaenger: python3 beispiel.py (in diesem Ordner).
User 1 sendet User 2 ein Foto, User 2 quittiert sofort, User 1 sendet nur das Fehlende nach.
Alle anderen in Reichweite hoeren nur mit und senden nie."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import kurier as k

FS, UM, STUFE = k.FS, 1.0, "3"                 # UM = Umschaltzeit zwischen Senden und Hoeren in s
z = lambda s: np.zeros(int(s * FS))
luft = lambda x: k.channel(x, 15, np.random.default_rng(21), df=20, fm=True)   # FM-Strecke, 15 dB

msg = b"USER1>USER2:lage.avif\n" + open("lage.avif", "rb").read()
n = len(k.frames(msg, k.spec(STUFE).K - 8, True))
band, marken, konto = [z(1)], [], k.BURST       # konto = Sendekonto von User 1


def dazu(name, x):
    t = sum(map(len, band)) / FS
    marken.append((name, round(t, 2), round(t + len(x) / FS, 2)))
    band.extend([x, z(UM)])


# 1. User 1 sendet alle Bloecke; ein eingebauter Aussetzer von 0,7 s trifft Block 7
tx = k.transmit(msg, STUFE, datei=True, konto=konto)
a = int((0.3 + 7 * k.spec(STUFE).blen / FS + 0.35) * FS)
tx[a:a + int(0.7 * FS)] = 0
konto = k.warten(konto, len(tx) / FS)[1]
dazu("User 1 sendet", tx)
# 2. User 2 hoert das Ende der Sendung und quittiert sofort
st = k.receive(luft(np.concatenate(band)))[2]
q = k.transmit(k.quittung("USER2", st), st.qstufe)
dazu("User 2 quittiert", q)
konto = k.hoeren(konto, 2 * UM + len(q) / FS)
# 3. User 1 liest die Quittung und sendet nur das Fehlende; das Konto reicht, also ohne Wartezeit
only = k.fehlend(k.receive(luft(np.concatenate(band)))[2].quitt[-1][2], n)
assert only == {7}, only
tx = k.transmit(msg, STUFE, datei=True, only=only, konto=konto)
assert len(tx) / FS < 2 and tx[1] != 0, "Nachsendung muesste ohne Wartezeit starten"
dazu("User 1 sendet nach", tx)
# 4. User 2 hat jetzt alles und quittiert "vollstaendig"
msgs, _, st = k.receive(luft(np.concatenate(band)))
assert msgs == [(True, msg)], "Foto bei User 2 nicht bitgleich"
dazu("User 2 quittiert", k.transmit(k.quittung("USER2", st), st.qstufe))
# 5. Ein Mithoerer nimmt alles auf: Er bekommt das Foto auch, sendet aber nichts
aufnahme = luft(np.concatenate(band))
msgs, log, st = k.receive(aufnahme)
assert msgs == [(True, msg)] and [f for _, _, f in st.quitt] == [(n - 1, [7]), None], st.quitt
assert k.quittung("USER3", st) == [], "ein Mithoerer darf nichts quittieren"
k.write_wav("kurier_hoerprobe_beispiel.wav", aufnahme / np.abs(aufnahme).max() * .9)
print("\n".join(sorted(log)))
print("MARKEN", json.dumps({"marken": marken, "dauer": len(aufnahme) / FS, "bloecke": n, "id": "%04x" % (k.zlib.crc32(msg) & 0xFFFF)}))

# Lange Sendung: das Modem teilt selbst und wartet nur, bis das Sendekonto den naechsten Abschnitt deckt.
# Dasselbe Foto in Stufe 2 (schwaches Signal oder in Bewegung): 80 s Sendezeit in drei Abschnitten
x = k.transmit(msg, "2", datei=True)
k.write_wav("kurier_hoerprobe_sendepause.wav", np.r_[z(.5), x, z(.5)])
nz = np.flatnonzero(x)
runs = np.split(nz, np.flatnonzero(np.diff(nz) > 800) + 1)
print("Abschnitte s:", [round(len(r) / FS, 1) for r in runs], "Hoerzeit dazwischen s:", [round(float(b[0] - a[-1]) / FS, 1) for a, b in zip(runs, runs[1:])])
assert k.receive(x)[0] == [(True, msg)], "Foto aus der geteilten Sendung nicht bitgleich"
