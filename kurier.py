#!/usr/bin/env python3
"""KURIER - Referenzmodem: Text und Dateien <-> Audio (WAV 8 kHz mono). Spezifikation: README.md

  kurier.py tx STUFE aus.wav "USER1>USER2: Text"         STUFE 1 nur Text, schwach; 2 robust, auch mobil;
  kurier.py tx 2 cq.wav "USER1>CQ: Bochum"                Anruf an alle; CQ und ALLE werden nie quittiert
  kurier.py txfile STUFE aus.wav VON AN datei [bloecke]   3 Foto sicher; 4 Foto schnell; bloecke z.B. 3,7 = nur diese
  kurier.py foto ein.jpg aus.avif [bytes]                 Bild auf Zielgroesse bringen (braucht Pillow >= 11.3)
  kurier.py rx ein.wav [zielordner]                       zeigt auch empfangene Quittungen
  kurier.py quittung ein.wav aus.wav VON                  Quittung fuer das, was in ein.wav an VON adressiert war
  kurier.py test                                          Selbsttest
  kurier.py sim [BLOECKE]                                 Empfindlichkeit im simulierten Kanal
"""
import os
import re
import sys
import wave
import zlib
from functools import lru_cache
from math import gcd
from types import SimpleNamespace

import numpy as np

FS = 8000                       # Abtastrate Hz
FC = 1500.0                     # Mittenfrequenz Hz
SYNC = np.array([0, 2, 8, 9, 12, 4, 14, 10, 15, 13, 7, 6, 3, 11, 1, 5])  # Welch-Costas-Folge
# Stufe: (Toene M, Samples je Ton N, Sync-Schwelle, Sync-Folge, Mehrtraeger: Bit je Traeger (0 = FSK),
#         Coderate (Zaehler, Nenner), FSK: Toene gleichzeitig; die M Toene bilden g Gruppen, je Gruppe klingt einer)
# Je hoeher die Stufe, desto schneller; je niedriger, desto robuster. Die Sync-Folge ist immer ein Ton zur Zeit.
MODES = {
    "1": (8, 144, .36, SYNC % 8, 0, (1, 2), 1),            # 8-FSK 55,6 Bd, 0,46 kHz, Code 1/2, nur Text
    "2": (16, 64, .22, SYNC, 0, (1, 2), 4),                # 4 Toene gleichzeitig (4x 4-FSK) 125 Bd, Code 1/2
    "3": (8, 32, .36, SYNC[::-1] % 8, 2, (2, 3), 1),       # 32 Traeger DQPSK, Code 2/3
    "4": (8, 32, .36, 7 - SYNC[::-1] % 8, 3, (5, 6), 1),   # 32 Traeger D8PSK, Code 5/6
}
# Mehrtraeger (OFDM): FFT-Laenge, Schutzintervall, erster Traeger, Traeger, Datensymbole, Fenstervorlauf
NF, CP, C0, NC, NS, BK = 128, 32, 8, 32, 64, 16
REF = np.pi * ((0x668A420F >> np.arange(NC)) & 1)             # Phasen des Referenzsymbols
MAXMSG = 1 << 20                # Obergrenze entpackte Nachricht (Schutz vor Deflate-Bomben)
# Schutz von Endstufe und Antenne als Sendekonto: Guthaben hoechstens BURST s (laengster Sendeabschnitt, unter
# den ueblichen 60 s Sendezeitbegrenzung). Senden zehrt 1 s je s, Hoeren fuellt DUTY / (1 - DUTY) s je s auf;
# auf Dauer bleibt der Sendeanteil so bei DUTY. Kurze Nachsendungen gehen ohne Wartezeit raus.
BURST, DUTY = 40.0, 0.5
# Kanalzugriff: Eine Nachricht, deren letzter Block noch fehlt, haelt den Kanal auch bei Stille so lange belegt:
# laengste Hoerzeit, die das Sendekonto erzeugt, plus 5 s. Umsetzen muss das die App, sie braucht Live-Audio.
HALTEN = BURST * (1 - DUTY) / DUTY + 5


@lru_cache(None)
def spec(mode):
    """Abgeleitete Groessen: L Kanalbits, kb Infobits, K Bytes samt CRC, blen Samples."""
    M, N, thr, seq, k, (rn, rd), g = MODES[mode]
    bits = k or (M // g).bit_length() - 1                 # Bit je Traeger bzw. je gleichzeitigem Ton
    nsym = 1068 // (M.bit_length() - 1)                   # FSK: Symbole je Block
    L = NS * NC * k if k else nsym * g * bits
    kb = L * rn // rd
    p = next(p for p in range(L * 618 // 1000, L) if gcd(p, L) == 1)
    blen = 16 * N + ((NS + 2) * (NF + CP) if k else nsym * N)
    return SimpleNamespace(M=M, N=N, thr=thr, seq=seq, k=k, g=g, bits=bits, Q=1 << bits,
                           L=L, kb=kb, K=kb // 8, perm=np.arange(L) * p % L, blen=blen)


@lru_cache(None)
def graph(kb, mc):
    """Fehlerschutz (Repeat-Accumulate-Code, ein LDPC-Code) als Graph aus kb Infobits, mc Paritaetsbits und
    mc Pruefgleichungen. Infobit i haengt an 8 (die ersten 15 %) bzw. 3 Gleichungen, Paritaetsbit j an
    Gleichung j und j+1. Die Gleichungen eines Infobits werden nacheinander gewaehlt: unter den erlaubten die
    am wenigsten belegten, davon die Nummer x mod Anzahl mit x = (x * 1103515245 + 12345) mod 2^31, Start 12345.
    Nicht erlaubt: eine Gleichung des Bits selbst oder ihre Nachbarin, und jede, die ein anderes Infobit mit
    einer Gleichung dieses Bits teilt (kein Kreis der Laenge 4). Ist nichts erlaubt, gelten nur die eigenen
    als verboten. Rueckgabe: Variable und Gleichung je Kante, nach Gleichung sortiert, und Anfang je Gleichung."""
    load, rows, cols, x = np.zeros(mc, int), [[] for _ in range(mc)], [], 12345
    for i in range(kb):
        mine, bad = [], np.zeros(mc, bool)
        for _ in range(8 if 20 * i < 3 * kb else 3):
            ok = ~bad
            if not ok.any():
                ok = np.ones(mc, bool)
                ok[mine] = False
            cand = np.flatnonzero(ok & (load == load[ok].min()))
            x = (x * 1103515245 + 12345) % 2 ** 31
            c = int(cand[x % len(cand)])
            mine.append(c)
            load[c] += 1
            bad[[c, (c - 1) % mc, (c + 1) % mc]] = True
            for j in rows[c]:
                bad[cols[j]] = True
        for c in mine:
            rows[c].append(i)
        cols.append(mine)
    v = np.r_[np.repeat(np.arange(kb), [len(c) for c in cols]), kb + np.arange(mc), kb + np.arange(mc - 1)]
    c = np.r_[np.concatenate(cols), np.arange(mc), np.arange(1, mc)]
    o = np.argsort(c, kind="stable")
    return v[o], c[o], np.flatnonzero(np.r_[1, np.diff(c[o])])


def ra_encode(u, mc):
    """Infobits -> Infobits + mc Paritaetsbits: p[j] = p[j-1] xor Summe der Infobits der Gleichung j."""
    v, c, _ = graph(len(u), mc)
    s = np.bincount(c[v < len(u)], weights=u[v[v < len(u)]], minlength=mc).astype(int)
    return np.r_[u, np.cumsum(s) % 2].astype(np.uint8)


def ra_decode(llr, kb, iters=60):
    """Bitmetriken (> 0 bedeutet Bit 0) -> Infobits. Normalisiertes Min-Sum: der Massstab der Metriken ist egal."""
    v, c, st = graph(kb, len(llr) - kb)
    mcv = np.zeros(len(v))
    for _ in range(iters):
        tot = llr + np.bincount(v, weights=mcv, minlength=len(llr))
        if not (np.add.reduceat((tot < 0)[v].astype(int), st) % 2).any():
            break                                         # alle Gleichungen erfuellt
        mvc = tot[v] - mcv
        a, neg = np.abs(mvc), mvc < 0
        m1 = np.minimum.reduceat(a, st)[c]
        m2 = np.minimum.reduceat(np.where(a == m1, np.inf, a), st)[c]
        m2 = np.where(np.isinf(m2), m1, m2)               # Minimum kommt doppelt vor
        mcv = .8 * (1 - 2 * ((np.add.reduceat(neg.astype(int), st)[c] + neg) % 2)) * np.where(a == m1, m2, m1)
    return (tot[:kb] < 0).astype(np.uint8)


def tones(M, N):
    return FC + (np.arange(M) - (M - 1) / 2) * FS / N


def gray(k):
    return k ^ (k >> 1)


# ---------------------------------------------------------------- Sender

def frames(msg, size, datei=False):
    """Nachricht -> Bloecke: Kopf (ID16, Flags, Blocknummer) + size Datenbytes."""
    z = zlib.compressobj(9, wbits=-15)
    comp = z.compress(msg) + z.flush()
    flag, body = (0x40, comp) if len(comp) < len(msg) else (0, msg)
    body += b"\x80"                                       # Endemarke, danach Nullen
    body += bytes(-len(body) % size)
    n = len(body) // size
    if n > 256:
        raise ValueError(f"Nachricht zu lang: {n} Bloecke, erlaubt 256")
    mid = (zlib.crc32(msg) & 0xFFFF).to_bytes(2, "big")   # gleiche Nachricht = gleiche ID
    return [mid + bytes([flag | 0x20 * datei | (i == n - 1) << 7, i]) + body[i * size:(i + 1) * size]
            for i in range(n)]


def warten(konto, dauer):
    """Sendekonto: (noetige Hoerzeit in s vor einem Abschnitt von dauer s, Guthaben danach)."""
    return max(0.0, dauer - konto) * (1 - DUTY) / DUTY, max(konto - dauer, 0.0)


def hoeren(konto, dauer):
    """Sendekonto nach dauer s Hoeren."""
    return min(BURST, konto + dauer * DUTY / (1 - DUTY))


def adresse(daten, komprimiert):
    """(Absender, Empfaenger) vom Anfang des Blocks 0, None wenn dort kein VON>AN: steht."""
    try:
        kopf = zlib.decompressobj(-15).decompress(daten, 64) if komprimiert else daten[:64]
    except zlib.error:
        return None
    m = re.match(rb"([A-Za-z0-9/-]{1,16})>([A-Za-z0-9/-]{1,16}):", kopf)
    return m and (m[1].decode().upper(), m[2].decode().upper())


def quittung(von, st):
    """Quittungsbloecke (Flag 0x10, je einer pro Nachricht) aus dem Stand von receive(), nur fuer
    Nachrichten, die an von adressiert sind: Mithoerer senden nie, CQ und ALLE quittiert niemand,
    und ohne Block 0 ist die Adresse unbekannt. Inhalt: Rufzeichen, Zeilenende, dann nichts
    (vollstaendig) oder hoechste empfangene Blocknummer und die fehlenden Nummern darunter;
    was nicht passt, meldet die naechste Quittung. Zu senden in Stufe st.qstufe."""
    size = spec(st.qstufe).K - 8
    out = []
    for mid, f in st.empf.items():
        if (st.adr.get(mid) or ("", ""))[1] != von.upper() or von.upper() in ("CQ", "ALLE"):
            continue
        body = von.encode()[:16] + b"\n" + (b"" if f is None else bytes([f[0], *f[1]]))
        out.append(mid + bytes([0x90, 0]) + (body[:size - 1] + b"\x80").ljust(size, b"\0"))
    return out


def fehlend(f, n):
    """Quittungsinhalt -> Menge der Bloecke, die von n noch einmal zu senden sind."""
    return set() if f is None else set(f[1]) | set(range(f[0] + 1, n))


def encode_block(payload, m):
    """Blockinhalt (K-4 Bytes) -> Symbolwerte."""
    raw = payload + zlib.crc32(payload).to_bytes(4, "big")
    u = np.zeros(m.kb, np.uint8)
    u[:8 * m.K] = np.unpackbits(np.frombuffer(raw, np.uint8))
    c = ra_encode(u, m.L - m.kb)[m.perm]
    return c.reshape(-1, m.bits) @ (1 << np.arange(m.bits - 1, -1, -1))


def begrenzen(x):
    """Scheitel auf etwa 6,6 dB begrenzen und wieder bandbegrenzen; Ergebnis mit Scheitel 1."""
    f = np.fft.rfftfreq(len(x), 1 / FS)
    for _ in range(4):
        X = np.fft.rfft(np.clip(x, -2 * np.sqrt(np.mean(x ** 2)), 2 * np.sqrt(np.mean(x ** 2))))
        X[(f < 400) | (f > 2540)] = 0
        x = np.fft.irfft(X, len(x))
    return x / np.abs(x).max()


def ofdm_mod(idx, Q):
    """Phasenschritte (NS, NC) -> Samples: 2 Referenzsymbole + NS Datensymbole, Scheitel 1."""
    ph = REF + 2 * np.pi / Q * np.cumsum(np.vstack([np.zeros((2, NC), int), idx]), 0)
    X = np.zeros((NS + 2, NF // 2 + 1), complex)
    X[:, C0:C0 + NC] = np.exp(1j * ph)
    x = np.fft.irfft(X, NF, axis=1)
    return begrenzen(np.hstack([x[:, -CP:], x]).ravel())


def transmit(msg, mode, lead=0.3, datei=False, only=None, burst=BURST, konto=None):
    """Nachricht (oder Liste fertiger Bloecke, z.B. Quittungen) -> Audio (float, +-1).
    lead = Vorlaufton in s (PTT/VOX/Squelch). only = Menge von Blocknummern, wenn nur fehlende
    Bloecke nachgesendet werden. Laengere Sendungen werden in gleich lange Abschnitte <= burst s
    geteilt. konto = Guthaben des Sendekontos in s (None = voll); reicht es nicht, steht vor dem
    Abschnitt so viel Stille, wie zum Auffuellen noetig ist."""
    # shortcut: das Sendekonto ueber mehrere Sendungen fuehrt der Aufrufer (warten/hoeren, siehe
    # hoerproben/beispiel.py); die Kommandozeile startet jede Datei mit vollem Konto, eine Live-App darf das nicht
    if datei and mode == "1":
        raise ValueError("Stufe 1 ist nur fuer Text: 69 bit/s, ein Foto braeuchte ueber 8 Minuten")
    konto = burst if konto is None else konto
    m = spec(mode)
    amp = 2 ** -.5 if m.k or m.g > 1 else 1.0             # gleiche mittlere Leistung wie der Mehrton-Teil
    inv = np.argsort(gray(np.arange(m.Q)))
    out, ph = [], 0.0

    def fsk(f):                                           # phasenkontinuierlich ueber alle Aufrufe
        nonlocal ph
        p = ph + 2 * np.pi * np.cumsum(f) / FS
        ph = p[-1] if len(p) else ph
        out.append(amp * np.sin(p))

    blocks = msg if isinstance(msg, list) else [
        b for i, b in enumerate(frames(msg, m.K - 8, datei)) if only is None or i in only]
    per = max(1, int((burst - lead) * FS / m.blen))       # Bloecke, die in einen Abschnitt passen
    per = -(-len(blocks) // -(-len(blocks) // per))       # gleichmaessig verteilt
    ramp = np.sin(np.linspace(0, np.pi / 2, 80)) ** 2
    parts = []
    for j in range(0, len(blocks), per):
        out, ph = [], 0.0
        fsk(np.full(int(lead * FS), FC))
        for b in blocks[j:j + per]:
            v = inv[encode_block(b, m)]
            fsk(np.repeat(tones(m.M, m.N)[m.seq if m.k or m.g > 1 else np.r_[m.seq, v]], m.N))
            if m.k:
                out.append(ofdm_mod(v.reshape(NS, NC), m.Q))
            elif m.g > 1:                                 # Gruppe j belegt die Toene j*Q bis j*Q+Q-1, je Gruppe phasenkontinuierlich
                f = np.repeat(tones(m.M, m.N)[v.reshape(-1, m.g) + m.Q * np.arange(m.g)], m.N, 0)
                out.append(begrenzen(np.sin(2 * np.pi * np.cumsum(f, 0) / FS).sum(1)))
        fsk(np.full(80, FC))
        x = np.concatenate(out)
        x[:80] *= ramp
        x[-80:] *= ramp[::-1]
        pause, konto = warten(konto, len(x) / FS)
        parts += [np.zeros(int(np.ceil(pause * FS))), x]
    return np.concatenate(parts)


# ---------------------------------------------------------------- Empfaenger

def amps(x, n0, nsym, df, M, N):
    """Tonamplituden (nsym, M) ab Sample n0 bei Frequenzablage df."""
    if n0 < 0 or n0 + nsym * N > len(x):
        return None
    e = np.exp(-2j * np.pi * np.outer(np.arange(N), tones(M, N) + df) / FS)
    return np.abs(x[n0:n0 + nsym * N].reshape(nsym, N) @ e)


def ofdm_demod(x, n0, df, Q):
    """Metriken (NS*NC, Q) je Phasenschritt ab Sample n0 (Beginn des 1. Referenzsymbols)."""
    T = NF + CP
    if n0 < 0 or n0 + (NS + 2) * T > len(x):
        return None
    seg = x[n0:n0 + (NS + 2) * T].reshape(NS + 2, T)[:, CP - BK:CP - BK + NF]

    def dem(rows, d):
        f = (C0 + np.arange(NC)) * FS / NF + d
        return rows @ np.exp(-2j * np.pi * np.outer(np.arange(NF), f) / FS)

    # Frequenzablage: Bruchteil aus der Drehung zwischen den zwei gleichen Referenzsymbolen,
    # Vielfache von FS/T = 50 Hz ueber das bekannte Vorzeichenmuster der Traeger.
    y = dem(seg[:2], df)
    frac = np.angle((y[1] * y[0].conj()).sum()) * FS / (2 * np.pi * T)
    cands = frac + FS / T * (round((df - frac) * T / FS) + np.arange(-2, 3))

    def match(d):
        z = dem(seg[0], d) * np.exp(-1j * REF)
        return abs((z[1:] * z[:-1].conj()).sum())

    df = max(cands, key=match)
    y = dem(seg, df)
    D = (y[2:] * y[1:-1].conj()).ravel() * np.exp(-2j * np.pi * df * T / FS)
    D *= np.exp(-1j * np.angle((D ** Q / (np.abs(D) ** (Q - 1) + 1e-12)).sum()) / Q)   # Restdrehung
    return (D[:, None] * np.exp(-2j * np.pi * np.arange(Q) / Q)).real


def sync_metric(a, seq):
    return (a[np.arange(16), seq] ** 2).sum() / ((a ** 2).sum() + 1e-12)


def decode_block(x, n0, df, m):
    a = (ofdm_demod(x, n0 + 16 * m.N, df, m.Q) if m.k
         else amps(x, n0 + 16 * m.N, m.L // m.bits // m.g, df, m.M, m.N))
    if a is None:
        return None
    a = a.reshape(-1, m.Q)                                # je gleichzeitigem Ton eine Zeile
    lab = gray(np.arange(m.Q))
    c = np.empty(m.L)
    c[m.perm] = np.stack([a[:, ((lab >> j) & 1) == 0].max(1) - a[:, ((lab >> j) & 1) == 1].max(1)
                          for j in range(m.bits - 1, -1, -1)], 1).ravel()
    raw = np.packbits(ra_decode(c, m.kb)[:8 * m.K]).tobytes()
    return raw[:-4] if zlib.crc32(raw[:-4]) == int.from_bytes(raw[-4:], "big") else None


def receive_blocks(x, mode):
    """Sucht Sync-Folgen (Zeit x Frequenz +-250 Hz) und dekodiert jeden Treffer."""
    # shortcut: ganze Aufnahme im RAM, fuer Live-Betrieb auf Streaming umbauen
    m = spec(mode)
    M, N = m.M, m.N
    h, d = N // 4, FS / N / 4                             # grobes Zeit-/Frequenzraster
    Q = int(250 // d)
    if len(x) < 17 * N:
        return []
    grid = tones(M, N)[0] + d * np.arange(-Q, 4 * (M - 1) + Q + 1)
    win = np.lib.stride_tricks.sliding_window_view(x, N)[::h]
    P = np.abs(win @ np.exp(-2j * np.pi * np.outer(np.arange(N), grid) / FS)) ** 2
    T, qs = len(P) - 60, np.arange(2 * Q + 1)
    tot = sum(P[:, qs + 4 * k] for k in range(M))
    met = (sum(P[4 * i:4 * i + T, qs + 4 * m.seq[i]] for i in range(16))
           / (sum(tot[4 * i:4 * i + T] for i in range(16)) + 1e-12))
    q, met = met.argmax(1), met.max(1)
    out, t = [], 0
    while t < T:
        if met[t] < m.thr:
            t += 1
            continue
        t += int(met[t:t + 8].argmax())
        cands = [(n0, df) for n0 in t * h + np.arange(-2, 3) * max(1, N // 16)
                 for df in (q[t] - Q) * d + np.arange(-2, 3) * d / 4]
        mets = [0 if (a := amps(x, n0, 16, df, M, N)) is None else sync_metric(a, m.seq)
                for n0, df in cands]
        n0, df = cands[int(np.argmax(mets))]
        p = decode_block(x, n0, df, m)
        if p:
            out.append((n0 / FS, df, p))
        t += m.blen // h - 4 if p else 8
    return out


class Empfang:
    """Setzt Bloecke zu Nachrichten zusammen: receive() fuettert damit eine Aufnahme, eine Live-Anwendung
    Block fuer Block. msgs: fertige Nachrichten als (ist_datei, bytes); log: Statuszeilen;
    st.quitt: empfangene Quittungen als (ID, Rufzeichen, None | (hoechster Block, fehlende));
    st.adr: {ID: (Absender, Empfaenger) | None}, sobald Block 0 da ist; st.empf: {ID: None} je fertiger Nachricht;
    st.qstufe: Stufe fuer die Quittung: 1, wenn etwas in Stufe 1 kam (sonst kaeme sie dort nicht an), sonst 2."""

    def __init__(self):
        self.parts, self.done, self.msgs, self.log = {}, set(), [], []
        self.st = SimpleNamespace(empf={}, quitt=[], adr={}, qstufe="2")

    def block(self, mode, t0, df, p):
        """Ein dekodierter Block. Rueckgabe: ("quittung", Eintrag aus st.quitt), ("nachricht", Eintrag aus msgs),
        wenn der Block eine Nachricht vollendet, sonst None."""
        st, log = self.st, self.log
        key, fl, nr = (mode, p[:2]), p[2], p[3]
        log.append(f"{t0:7.2f}s Stufe {mode} {df:+6.1f} Hz Block {nr}{' (letzter)' if fl & 128 else ''}")
        if fl & 16:                                       # Quittung, kein Nachrichtenteil
            von, _, f = p[4:].rstrip(b"\0")[:-1].partition(b"\n")
            st.quitt.append((p[:2], von.decode(errors="replace"), (f[0], list(f[1:])) if f else None))
            log[-1] = (f"{t0:7.2f}s Quittung von {st.quitt[-1][1]} fuer {p[:2].hex()}: " + (
                f"empfangen bis Block {f[0]}, darunter fehlen {list(f[1:]) or 'keine'}" if f else "vollstaendig"))
            return "quittung", st.quitt[-1]
        st.qstufe = min(st.qstufe, mode)
        if nr == 0:
            st.adr[p[:2]] = adresse(p[4:], fl & 64)
        if p[:2] in self.done:
            return None
        d = self.parts.setdefault(key, {})
        d[nr] = p[4:]
        if fl & 128:
            d["n"], d["fl"] = nr + 1, fl
        if "n" not in d or any(i not in d for i in range(d["n"])):
            return None
        body = b"".join(d[i] for i in range(d["n"])).rstrip(b"\0")[:-1]
        del self.parts[key]
        try:
            msg = zlib.decompressobj(-15).decompress(body, MAXMSG) if d["fl"] & 64 else body
        except zlib.error:
            msg = None
        if msg is None or (zlib.crc32(msg) & 0xFFFF).to_bytes(2, "big") != p[:2]:
            log.append(f"Nachricht {p[:2].hex()} verworfen: Inhalt passt nicht zur ID")
            return None
        self.done.add(p[:2])
        st.empf[p[:2]] = None
        self.msgs.append((bool(d["fl"] & 32), msg))
        return "nachricht", self.msgs[-1]

    def offen(self):
        """Unvollstaendige Nachrichten: [(Stufe, ID, hoechster Block, fehlende darunter, alle fehlenden, Ende bekannt)]."""
        out = []
        for (mode, mid), d in self.parts.items():
            have = sorted(k for k in d if isinstance(k, int))
            miss = [i for i in range(d.get("n", have[-1] + 2)) if i not in d]
            out.append((mode, mid, have[-1], [i for i in miss if i < have[-1]], miss, "n" in d))
        return out


def receive(x):
    """Audio -> ([(ist_datei, bytes)], Statuszeilen, Stand). Alle Stufen werden probiert.
    Stand wie in Empfang, dazu in Stand.empf je unvollstaendiger Nachricht (hoechster Block, fehlende darunter):
    die Vorlage fuer quittung()."""
    e = Empfang()
    for mode in MODES:
        for t0, df, p in receive_blocks(x, mode):
            e.block(mode, t0, df, p)
    for mode, mid, top, unter, miss, ende in e.offen():
        e.st.empf.setdefault(mid, (top, unter))
        e.log.append(f"unvollstaendig: ID {mid.hex()} Stufe {mode}, es fehlen Bloecke "
                     f"{','.join(map(str, miss))}{'' if ende else ' und folgende'}")
    return e.msgs, e.log, e.st


# ---------------------------------------------------------------- Kanalsimulation / Test

def channel(x, snr, rng, df=0.0, spread=0.0, delay=0.0, fm=False):
    """SNR in dB bezogen auf 2500 Hz und die mittlere Signalleistung. Bandpass 300-2700 Hz.
    spread = Dopplerspreizung Hz (Rayleigh), delay = Laufzeit eines zweiten, unabhaengig
    schwindenden Pfades in s. fm = FM-Sprechfunkstrecke: Preemphasis, Hubbegrenzer bei 1,5-fachem
    Tonpegel, Deemphasis; Schwund wirkt dort als schwankendes Rauschen statt als Pegelschwund."""
    n = len(x)
    p = np.mean(x[x != 0] ** 2) if x.any() else 0.5
    f = np.fft.rfftfreq(n, 1 / FS)
    noise = rng.standard_normal(n) * np.sqrt(p / 10 ** (snr / 10) * (FS / 2) / 2500)

    def fading():
        w = (rng.standard_normal(n) + 1j * rng.standard_normal(n)) * np.exp(
            -(np.fft.fftfreq(n, 1 / FS) / spread) ** 2)
        g = np.fft.ifft(w)
        return g / np.sqrt(np.mean(np.abs(g) ** 2))

    if fm:
        pre, lim = np.maximum(f, 1) / 1500, 1.5 * np.sqrt(2 * p)
        x = np.fft.irfft(np.fft.rfft(np.clip(np.fft.irfft(np.fft.rfft(x) * pre, n), -lim, lim)) / pre, n)
        if spread:
            noise /= np.maximum(np.abs(fading()), .03)
        spread = 0
    X = np.fft.fft(x)
    X[n // 2 + 1:] = 0
    X[1:n // 2] *= 2
    z0 = z = np.fft.ifft(X)                               # analytisches Signal
    if spread:
        z = z0 * fading()
        if delay:
            k = int(delay * FS)
            z = (z + np.r_[np.zeros(k), (z0 * fading())[:-k]]) / np.sqrt(2)
    Y = np.fft.rfft((z * np.exp(2j * np.pi * df * np.arange(n) / FS)).real + noise)
    Y[(f < 300) | (f > 2700)] = 0
    return np.fft.irfft(Y, n)


def selftest():
    rng = np.random.default_rng(1)
    short = "DL1ABC>ALLE: Sammelpunkt Turnhalle, 3 Verletzte, brauchen Wasser".encode()
    long = ("DL1ABC>DK2XYZ: " + "Lagebericht 14:00 Uhr. Strom seit 06:10 ausgefallen, "
            "Pegel steigt weiter. " * 12).encode()
    datei = b"USER1>USER2:lage.avif\n" + rng.bytes(2000)   # unkomprimierbar wie ein Foto, 7 Bloecke in Stufe 3
    want = [(False, short), (False, long)]
    assert len(frames(short, 58)) == 2 and frames(long, 58)[0][2] & 0x40
    u = rng.integers(0, 2, 534).astype(np.uint8)          # Fehlerschutz: alle Gleichungen erfuellt, 60 von 1068 Bit falsch
    c = ra_encode(u, 534)
    v, g, anf = graph(534, 534)
    assert not (np.add.reduceat(c[v].astype(int), anf) % 2).any() and len(set(zip(v, g))) == len(v)
    y = 1 - 2.0 * c
    y[rng.choice(1068, 60, False)] *= -1
    assert (ra_decode(y, 534) == u).all() and spec("1").K == 66 and spec("3").K == 341 and spec("4").K == 640
    for mode, snr in (("1", -6), ("2", 4), ("3", 10), ("4", 18)):
        x = np.r_[np.zeros(rng.integers(100, 3000)), transmit(short, mode), np.zeros(4000),
                  transmit(long, mode), np.zeros(2000)]
        assert receive(x)[0] == want, mode                # sauberer Kanal
        y = channel(x, snr, rng, df=rng.uniform(-200, 200))
        assert receive(y)[0] == want, mode                # Rauschen + Fehlabstimmung
        assert receive(channel(0 * x, 0, rng))[0] == []   # nur Rauschen: nichts erfinden
    for mode in "234":                                   # Datei ueber FM-Strecke mit Begrenzer
        y = channel(np.r_[transmit(datei, mode, datei=True), np.zeros(800)], 25, rng, fm=True)
        assert receive(y)[0] == [(True, datei)], mode
    try:                                                  # Stufe 1 ist nur fuer Text
        transmit(datei, "1", datei=True)
        raise AssertionError("Datei in Stufe 1 angenommen")
    except ValueError:
        pass
    x = transmit(datei, "2", datei=True)                  # 4 Toene gleichzeitig: Scheitel begrenzt, Sync nicht lauter
    assert np.abs(x).max() <= 1 and 5.5 < 20 * np.log10(1 / np.sqrt(np.mean(x[x != 0] ** 2))) < 7.5
    # Nachsendung fuellt Luecken: Block 1 fehlt zuerst und kommt als Einzelblock nach
    x = np.r_[transmit(datei, "3", datei=True, only={0, 2, 3, 4, 5, 6}), np.zeros(800)]
    msgs, log, st = receive(x)
    assert msgs == [] and "fehlen Bloecke 1" in log[-1], log[-1]
    # Quittung: die Gegenstelle meldet Block 1, der Sender liest daraus genau die Nachsendung
    assert st.qstufe == "2"
    q = receive(channel(np.r_[transmit(quittung("USER2", st), st.qstufe), np.zeros(800)], 5, rng))[2].quitt
    assert len(q) == 1 and q[0][1] == "USER2" and fehlend(q[0][2], 7) == {1}, q
    assert fehlend((3, [0, 2]), 7) == {0, 2, 4, 5, 6} and fehlend(None, 7) == set()
    y = np.r_[x, transmit(datei, "3", datei=True, only={1}), np.zeros(800)]
    msgs, _, st = receive(y)
    assert msgs == [(True, datei)]
    assert receive(transmit(quittung("user2", st), st.qstufe))[2].quitt[0][2] is None   # vollstaendig
    # Text in Stufe 1 wird in Stufe 1 quittiert: Stufe 2 kaeme bei so schwachem Signal nicht an
    s1 = receive(transmit(b"USER1>USER2: Pegel 4,20 m", "1"))[2]
    q = receive(channel(np.r_[transmit(quittung("USER2", s1), s1.qstufe), np.zeros(800)], -6, rng))[2]
    assert s1.qstufe == "1" and [f for _, _, f in q.quitt] == [None] and q.qstufe == "2"
    # Nur der Adressat quittiert: Mithoerer nicht, CQ und ALLE niemand, ohne Block 0 auch der Adressat nicht
    assert quittung("USER3", st) == [] and st.adr == {frames(datei, 333, True)[0][:2]: ("USER1", "USER2")}
    for an in ("CQ", "ALLE", "USER2"):
        msgs, _, st = receive(transmit(f"USER1>{an}: Bochum, hoere".encode(), "2"))
        assert len(msgs) == 1 and len(quittung("USER2", st)) == (an == "USER2") and len(quittung(an, st)) == (an == "USER2")
    st = receive(transmit(datei, "3", datei=True, only={1, 2}))[2]
    assert st.empf and quittung("USER2", st) == []
    assert adresse(frames(long, 58)[0][4:], True) == ("DL1ABC", "DK2XYZ")              # komprimierter Block 0
    # Sendekonto: kein Abschnitt laenger als burst, Guthaben nie ueberzogen, kurze Sendung ohne Wartezeit
    x = transmit(datei, "3", datei=True, burst=5)
    nz = np.flatnonzero(x)
    runs = np.split(nz, np.flatnonzero(np.diff(nz) > 800) + 1)
    assert len(runs) == 3 and max(map(len, runs)) <= 5 * FS, [len(r) for r in runs]
    konto, ende = 5.0, 0
    for r in runs:
        konto = min(5.0, konto + (r[0] - ende) / FS) - len(r) / FS
        ende = r[-1]
        assert konto > -0.01, konto
    assert warten(BURST - 25, 2) == (0, 13) and warten(1, 3) == (2, 0) and hoeren(39, 5) == BURST
    assert warten(0, BURST)[0] < HALTEN, "offene Nachricht wuerde vor Ende der laengsten Hoerzeit freigegeben"
    assert receive(channel(np.r_[x, np.zeros(800)], 25, rng, fm=True))[0] == [(True, datei)]
    assert receive(np.r_[x, np.zeros(800)])[0] == [(True, datei)]   # digitale Stille in den Pausen
    print("Selbsttest ok")


CHANNELS = {"AWGN": {}, "FM-Handfunk, Begrenzer": dict(fm=True),
            "FM mobil (10 Hz Schwund)": dict(fm=True, spread=10),
            "SSB mobil (Rayleigh 10 Hz)": dict(spread=10),
            "KW mittel (2 Pfade 1 ms, 0.5 Hz)": dict(spread=.5, delay=.001),
            "KW schlecht (2 Pfade 2 ms, 1 Hz)": dict(spread=1, delay=.002)}
SNRS = range(-12, 28, 3)


def rate(mode, snr, nblk, rng, **kw):
    """Anteil dekodierter Bloecke in % (je Versuch ein Block mit Zufallsinhalt)."""
    m, ok = spec(mode), 0
    for _ in range(nblk):
        p = rng.bytes(m.K - 9)                            # 1 Byte Platz fuer die Endemarke
        y = channel(np.r_[transmit(p, mode, lead=.1), np.zeros(400)], snr, rng,
                    df=rng.uniform(-100, 100), **kw)
        ok += any(b[2][4:-1] == p for b in receive_blocks(y, mode))
    return 100 * ok // nblk


def sim(nblk=50):
    rng = np.random.default_rng(2)
    print("Anteil dekodierter Bloecke [%] je SNR (dB in 2500 Hz)")
    for cname, kw in CHANNELS.items():
        print(f"\n{cname}\n      " + "".join(f"{s:4d}" for s in SNRS))
        for mode in MODES:
            print(f"  {mode}   " + "".join(f"{rate(mode, s, nblk, rng, **kw):4d}" for s in SNRS), flush=True)


def foto(src, dst, budget=4500):
    """Verkleinert ein Bild auf hoechstens budget Bytes AVIF. Kantenlaenge 320 px unter 3,5 kB,
    512 px bis 8 kB, darueber 640 px. Encoder auf Bildaehnlichkeit (SSIM) getrimmt: an fuenf
    Testfotos 0,4 bis 0,6 dB besser als die Voreinstellung."""
    import io
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    im.info.clear()                                       # EXIF/ICC wuerden vom Budget abgehen
    e = 320 if budget < 3500 else 512 if budget < 8000 else 640
    im.thumbnail((e, e))
    lo, hi, best = 1, 95, None
    while lo <= hi:                                       # hoechste Qualitaet, die ins Budget passt
        q = (lo + hi) // 2
        b = io.BytesIO()
        im.save(b, "AVIF", quality=q, speed=4, advanced={"tune": "ssim"})
        if b.tell() <= budget:
            best, lo = (b.getvalue(), q), q + 1
        else:
            hi = q - 1
    if not best:
        sys.exit("Zielgroesse nicht erreichbar")
    with open(dst, "wb") as f:
        f.write(best[0])
    return len(best[0]), im.size, best[1]


def write_wav(path, x):
    with wave.open(path, "wb") as w:
        w.setparams((1, 2, FS, 0, "NONE", "NONE"))
        w.writeframes((x * 16000).astype("<i2").tobytes())    # -6 dBFS: Luft fuer den Pegelsteller
    print(f"{np.count_nonzero(x) / FS:.1f} s Sendezeit, {len(x) / FS:.1f} s mit Hoerzeiten")


def main(a):
    if a[:1] == ["tx"] and len(a) == 4 and a[1] in MODES:
        write_wav(a[2], transmit(a[3].encode(), a[1]))
    elif a[:1] == ["txfile"] and len(a) in (6, 7) and a[1] in MODES:
        with open(a[5], "rb") as f:
            msg = f"{a[3]}>{a[4]}:{os.path.basename(a[5])}\n".encode() + f.read()
        only = {int(i) for i in a[6].split(",")} if len(a) == 7 else None
        write_wav(a[2], transmit(msg, a[1], datei=True, only=only))
    elif a[:1] == ["foto"] and len(a) in (3, 4):
        print("%d Bytes, %s Pixel, Qualitaet %d" % foto(a[1], a[2], *map(int, a[3:4])))
    elif (a[:1] == ["rx"] and len(a) in (2, 3)) or (a[:1] == ["quittung"] and len(a) == 4):
        with wave.open(a[1], "rb") as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, FS):
                sys.exit("WAV muss 8000 Hz, mono, 16 Bit sein (z.B. sox ein.wav -r 8000 -c 1 -b 16 aus.wav)")
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768
        if a[0] == "quittung":
            st = receive(x)[2]
            q = quittung(a[3], st)
            return write_wav(a[2], transmit(q, st.qstufe)) if q else sys.exit(f"nichts an {a[3]} empfangen, keine Quittung")
        msgs, log, _ = receive(x)
        print("\n".join(log), file=sys.stderr)
        for datei, msg in msgs:
            if not datei:
                print(msg.decode(errors="replace"))
                continue
            head, _, data = msg.partition(b"\n")
            head = head.decode(errors="replace")
            # Dateiname kommt von der Gegenstelle: nur harmlose Zeichen, kein Pfad
            name = re.sub(r"[^A-Za-z0-9._-]", "_", head.rsplit(":", 1)[-1])[-64:].lstrip(".") or "datei"
            path = os.path.join(a[2] if len(a) == 3 else ".", f"{zlib.crc32(msg) & 0xFFFF:04x}_{name}")
            with open(path, "wb") as f:
                f.write(data)
            print(f"{head} -> {path} ({len(data)} Bytes)")
    elif a == ["test"]:
        selftest()
    elif a[:1] == ["sim"]:
        sim(*map(int, a[1:2]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except ValueError as e:                               # z.B. Nachricht zu lang fuer die Stufe
        sys.exit(str(e))
