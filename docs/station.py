"""KURIER-Station fuer den Live-Betrieb: laufendes Audio rein, Ereignisse und Sendeaudio raus.
Der Ablauf aus README.md (Quittung, Nachsendung, Sendekonto, Kanalzugriff) auf Basis des Referenzmodems
kurier.py. Kein Audiogeraet, keine Uhr: die Zeit ist die Zahl der gefuetterten Samples. Die Website
(app.js, worker.js) reicht nur Mikrofon-Audio herein und spielt die Sendeabschnitte ab.
Pruefung ohne Browser: python3 test_station.py"""
import random
import re

import numpy as np

import kurier as k

FS = k.FS
UM = 1.0            # Umschaltzeit: so lange nach dem letzten Block bis zur Quittung oder Nachsendung
FREI = 3.0          # Stille vor einer neuen Nachricht, dazu Zufall bis ZUFALL
ZUFALL = 4.0
LUECKE = 5.0        # Hoerzeit zwischen zwei eigenen Abschnitten mindestens: Platz fuer die Zwischenquittung
NEU = 30.0          # dieselbe Nachricht (z.B. ein wiederholtes CQ) gilt nach so langer Pause als neu


class Resampler:
    """Beliebige Abtastrate -> 8000 Hz, fortlaufend ueber Aufrufe: Tiefpass 3,4 kHz, dann lineare Interpolation."""

    def __init__(self, rate):
        self.r = rate / FS
        n = int(12 * self.r)
        t = np.arange(-n, n + 1)
        self.h = np.sinc(t * 2 * 3400 / rate) * np.hamming(len(t))
        self.h /= self.h.sum()
        self.ein, self.y, self.pos = np.zeros(len(self.h) - 1), np.zeros(0), 0.0

    def __call__(self, x):
        x = np.r_[self.ein, x]
        self.ein = x[-(len(self.h) - 1):]
        y = np.r_[self.y, np.convolve(x, self.h, "valid")]
        i = np.arange(self.pos, len(y) - 1, self.r)
        nxt = i[-1] + self.r if len(i) else self.pos
        keep = min(int(nxt), len(y))
        self.y, self.pos = y[keep:], nxt - keep
        return np.interp(i, np.arange(len(y)), y)


def abschnitte(x):
    """Sendeaudio aus kurier.transmit() -> Liste der Sendeabschnitte ohne die Hoerzeiten dazwischen."""
    nz = np.flatnonzero(x)
    return [x[r[0]:r[-1] + 1] for r in np.split(nz, np.flatnonzero(np.diff(nz) > 800) + 1)]


class Station:
    def __init__(self, ruf="", seed=None):
        self.ruf = ruf.upper()
        self.e = k.Empfang()
        self.rs, self.rate = None, FS
        self.buf, self.buf0, self.neu = np.zeros(0), 0, 0   # Audio 8 kHz, absolute Nummer von buf[0], Samples seit der Suche
        self.bis = dict.fromkeys(k.MODES, 0)                # je Stufe: bis hierhin ist nach Bloecken gesucht
        self.strom = None       # letzte gehoerte Sendung: Stufe, erwarteter Beginn des naechsten Blocks, Ablage, frei seit
        self.zuletzt = {}       # ID -> Zeit des letzten Blocks
        self.halt = {}          # ID -> [Zeit, letzter Block gehoert, Bloecke gefordert]: offene Nachrichten anderer
        self.warte = {}         # ID -> Stufe: Nachricht an mich, Quittung steht aus
        self.eigene = {}        # ID -> (Nachricht, Stufe, ist_datei, Bloecke)
        self.erwarte = None     # (ID, Frist): auf diese Quittung warte ich
        self.schlange = []      # neue Nachrichten: [Nachricht, Stufe, ist_datei, Zufallszeit]
        self.plan = []          # eigene Sendeabschnitte: [frueheste Zeit, Audio, Text, ID]
        self.konto, self.tk = k.BURST, 0.0                  # Sendekonto und Zeit seines Standes
        self.sendet_bis = 0.0
        self.rng = random.Random(seed)

    @property
    def jetzt(self):
        return (self.buf0 + len(self.buf)) / FS

    # ------------------------------------------------------------ Bedienung

    def bauen(self, an, text=None, datei=None):
        """-> (Nachricht als Bytes, ist_datei). datei = (Name, Bytes)."""
        an = an.strip().upper() or "CQ"
        for r in (self.ruf, an):
            if not re.fullmatch(r"[A-Z0-9/-]{1,16}", r):
                raise ValueError("Rufzeichen: 1 bis 16 Zeichen aus Buchstaben, Ziffern, / und -")
        if datei:
            name = re.sub(r"[^A-Za-z0-9._-]", "_", datei[0])[-40:] or "datei"
            return f"{self.ruf}>{an}:{name}\n".encode() + bytes(datei[1]), True
        return f"{self.ruf}>{an}: {text}".encode(), False

    def dauer(self, an, stufe, text=None, datei=None):
        """Vorschau: (Bloecke, Sendezeit in s, Dauer mit Hoerzeiten bei vollem Sendekonto in s)."""
        msg, d = self.bauen(an, text, datei)
        if d and stufe == "1":
            raise ValueError("Stufe 1 ist nur für Text")
        m = k.spec(stufe)
        n = len(k.frames(msg, m.K - 8, d))
        per = max(1, int((k.BURST - .3) * FS / m.blen))     # Aufteilung wie in kurier.transmit()
        per = -(-n // -(-n // per))
        teile = [min(per, n - i) for i in range(0, n, per)]
        konto, t, sende = k.BURST, 0.0, 0.0
        for i, b in enumerate(teile):
            d1 = .31 + b * m.blen / FS
            w = max(k.warten(konto, d1)[0], LUECKE if i else 0)
            konto = k.hoeren(konto, w) - d1
            t, sende = t + w + d1, sende + d1
        return n, sende, t

    def sende(self, an, stufe, text=None, datei=None):
        """Stellt eine Nachricht in die Warteschlange; gesendet wird in feed(), sobald der Kanal frei ist."""
        msg, d = self.bauen(an, text, datei)
        if d and stufe == "1":
            raise ValueError("Stufe 1 ist nur für Text")
        k.frames(msg, k.spec(stufe).K - 8, d)               # prueft die Laenge
        self.schlange.append([msg, stufe, d, self.rng.uniform(0, ZUFALL)])

    def status(self):
        j = self.jetzt
        return dict(konto=round(k.hoeren(self.konto, max(0.0, j - self.tk)), 1), sendet=j < self.sendet_bis,
                    belegt=not self._frei(j, UM) or self._halt(j), wartend=len(self.schlange) + len(self.plan))

    # ------------------------------------------------------------ Empfang

    def feed(self, x, rate=FS):
        """Audio (float, beliebige Abtastrate) -> Liste von Ereignissen (dict mit "art")."""
        x = np.asarray(x, float)
        if rate != FS:
            if rate != self.rate:
                self.rs, self.rate = Resampler(rate), rate
            x = self.rs(x)
        self.buf = np.r_[self.buf, x]
        self.neu += len(x)
        ev = []
        if self.neu >= .4 * FS:
            self.neu = 0
            ev += self._suche()
        return ev + self._takt()

    def _suche(self):
        ev, ende = [], self.buf0 + len(self.buf)
        for mode in k.MODES:
            m = k.spec(mode)
            a = max(self.bis[mode], self.buf0)
            x = self.buf[a - self.buf0:]
            if len(x) < 20 * m.N:
                continue
            n0 = None
            for t0, df, p in k.receive_blocks(x, mode):
                n0 = a + round(t0 * FS)
                ev += self._block(mode, n0, df, p)
            # Bloecke, die spaeter als ende - blen beginnen, sind noch nicht ganz da: beim naechsten Mal wieder suchen
            self.bis[mode] = max(a, ende - m.blen - m.N, 0 if n0 is None else n0 + m.blen - 2 * m.N)
        cut = min(self.bis.values()) - self.buf0
        if cut > 0:
            self.buf, self.buf0 = self.buf[cut:], self.buf0 + cut
        return ev

    def _block(self, mode, n0, df, p):
        m = k.spec(mode)
        mid, fl, nr, t = p[:2], p[2], p[3], (n0 + m.blen) / FS
        self.strom = dict(mode=mode, pos=n0 + m.blen, df=df, frei=None)
        if fl & 16:
            _, von, f = self.e.block(mode, n0 / FS, df, p)[1]
            ev = [dict(art="quittung", id=mid.hex(), von=von, eigene=mid in self.eigene,
                       fehlt=None if f is None else [int(i) for i in f[1]], bis=None if f is None else int(f[0]))]
            if mid in self.eigene:
                msg, stufe, d, n = self.eigene[mid]
                self.plan = [a for a in self.plan if a[3] != mid]   # was noch aussteht, ersetzt die Nachsendung
                self.erwarte = None
                fehl = k.fehlend(f, n)
                if fehl:
                    ev[0]["fehlt"] = sorted(fehl)
                    self._plane(msg, stufe, d, mid, t + UM, fehl, "Nachsendung" if f[1] else "Fortsetzung")
                else:
                    ev.append(dict(art="zugestellt", id=mid.hex(), an=von))
            elif f is None:
                self.halt.pop(mid, None)
            else:
                self.halt[mid] = [t, True, True]
            return ev
        if mid in self.e.done and t - self.zuletzt.get(mid, -1e9) > NEU:
            self.e.done.discard(mid)
        self.zuletzt[mid] = t
        h = self.halt.setdefault(mid, [t, False, False])
        h[0], h[1] = t, h[1] or bool(fl & 128)
        r = self.e.block(mode, n0 / FS, df, p)
        adr = self.e.st.adr.get(mid)
        if adr and adr[1] == self.ruf and self.ruf not in ("CQ", "ALLE"):
            self.warte[mid] = mode
        ev = [dict(art="block", id=mid.hex(), nr=int(nr), stufe=mode, letzter=bool(fl & 128),
                   von=adr[0] if adr else "", an=adr[1] if adr else "",
                   fehlt=next((miss for _, i, _, _, miss, _ in self.e.offen() if i == mid), []))]
        if r:
            d, msg = r[1]
            kopf, _, rest = msg.partition(b"\n") if d else (msg, b"", b"")
            g = re.match(rb"([A-Za-z0-9/-]{1,16})>([A-Za-z0-9/-]{1,16}):(.*)", kopf, re.S)
            von, an, inhalt = (x.decode(errors="replace") for x in g.groups()) if g else ("?", "?", kopf.decode(errors="replace"))
            ev.append(dict(art="datei", id=mid.hex(), von=von.upper(), an=an.upper(), name=inhalt.strip(), daten=bytes(rest), stufe=mode)
                      if d else dict(art="text", id=mid.hex(), von=von.upper(), an=an.upper(), text=inhalt.strip(), stufe=mode))
        return ev

    # ------------------------------------------------------------ Ablauf

    def _frei(self, j, ruhe):
        """Kanal seit mindestens ruhe s frei? Geurteilt wird nur nach erkannten KURIER-Bloecken, nicht nach Pegel."""
        s = self.strom
        return j >= self.sendet_bis and (s is None or (s["frei"] is not None and j >= s["frei"] + ruhe))

    def _halt(self, j):
        """Regel 2 des Kanalzugriffs: eine offene Nachricht anderer haelt den Kanal bis HALTEN s nach ihrem letzten Signal."""
        for mid in [i for i, h in self.halt.items() if j - h[0] > k.HALTEN]:
            del self.halt[mid]
        return any(not h[1] or h[2] for h in self.halt.values())

    def _plane(self, msg, stufe, d, mid, ab, only=None, text="Nachricht"):
        x = k.transmit(msg, stufe, datei=d, only=only)      # volles Konto: die Hoerzeiten bestimmt _takt() selbst
        self.plan += [[ab, a, text, mid] for a in abschnitte(x)]

    def _takt(self):
        j, ev, s = self.jetzt, [], self.strom
        # Laeuft die gehoerte Sendung weiter? Am erwarteten Beginn des naechsten Blocks muss seine Sync-Folge stehen.
        # Stufe 3 und 4: Fehlt sie, zaehlt auch die des uebernaechsten Blocks; ein Aussetzer von 0,7 s trifft dort
        # jede zweite Sync-Folge, und das Nachsehen kostet nur 0,45 s Umschaltzeit.
        # shortcut: in Stufe 1 und 2 gilt die Sendung schon nach einer fehlenden Sync-Folge als beendet; die Quittung
        # kommt dann zu frueh und die Nachsendung repariert es. Besser waere ein Signaltest auf den Datentoenen.
        def sync(pos, m):
            a = [k.amps(self.buf, pos - self.buf0 + dn, 16, s["df"], m.M, m.N) for dn in (-m.N // 8, 0, m.N // 8)]
            return max((k.sync_metric(i, m.seq) for i in a if i is not None), default=0) > m.thr

        while s and s["frei"] is None:
            m = k.spec(s["mode"])
            if s["pos"] + (m.blen if m.k else 0) + 17 * m.N > self.buf0 + len(self.buf):
                break                                       # noch nicht genug Audio: gilt als belegt
            if sync(s["pos"], m):
                s["pos"] += m.blen                          # Block laeuft, auch wenn er nachher nicht lesbar ist
            elif m.k and sync(s["pos"] + m.blen, m):
                s["pos"] += 2 * m.blen
            else:
                s["frei"] = s["pos"] / FS
        if j < self.sendet_bis:
            return ev
        # 1. Quittung: Umschaltzeit nach dem Ende des Abschnitts, nur als Adressat
        if self.warte and self._frei(j, UM):
            offen = {mid: (top, unter) for _, mid, top, unter, _, _ in self.e.offen()}
            for mid, mode in list(self.warte.items()):
                st = k.SimpleNamespace(empf={mid: offen.get(mid)}, adr=self.e.st.adr, qstufe="1" if mode == "1" else "2")
                if mid not in offen and mid not in self.e.done:
                    del self.warte[mid]                     # verworfen (Inhalt passte nicht zur ID): nichts zu quittieren
                    continue
                q = k.quittung(self.ruf, st)
                del self.warte[mid]
                if offen.get(mid) is None:
                    self.halt.pop(mid, None)                # fertig
                else:
                    self.halt[mid] = [j, True, True]        # ich habe Bloecke gefordert: die Nachsendung abwarten
                if q:
                    self.plan.insert(0, [j, k.transmit(q, st.qstufe), "Quittung", None])
        # 2. neue Nachricht: Kanal frei, keine offene Nachricht anderer, keine eigene mehr unterwegs
        if self.erwarte and j > self.erwarte[1]:
            ev.append(dict(art="keine_quittung", id=self.erwarte[0].hex()))
            self.erwarte = None
        if self.schlange and not self.plan and not self.erwarte and not self._halt(j) and self._frei(
                j, FREI + self.schlange[0][3] if self.strom else 0):
            msg, stufe, d, _ = self.schlange.pop(0)
            mid = (k.zlib.crc32(msg) & 0xFFFF).to_bytes(2, "big")
            self.eigene[mid] = (msg, stufe, d, len(k.frames(msg, k.spec(stufe).K - 8, d)))
            self._plane(msg, stufe, d, mid, j)
        # 3. senden, was ansteht und was das Sendekonto deckt
        if self.plan and j >= self.plan[0][0] and self._frei(j, UM if self.strom else 0):
            ab, x, text, mid = self.plan[0]
            d = len(x) / FS
            konto = k.hoeren(self.konto, max(0.0, j - self.tk))
            if konto >= d - 1e-6:
                self.plan.pop(0)
                self.konto, self.tk, self.sendet_bis = konto - d, j + d, j + d
                if self.plan and self.plan[0][3] == mid and mid:
                    self.plan[0][0] = j + d + LUECKE
                elif mid and k.adresse(self.eigene[mid][0][:80], False)[1] not in ("CQ", "ALLE"):
                    q = k.spec("1" if self.eigene[mid][1] == "1" else "2").blen / FS
                    self.erwarte = (mid, j + d + UM + q + 3.0)
                ev.append(dict(art="sende", audio=x.astype(np.float32), text=text, dauer=round(d, 1),
                               id=mid.hex() if mid else ""))
        return ev
