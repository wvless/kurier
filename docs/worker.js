// Laesst das Referenzmodem (kurier.py) und die Stationslogik (station.py) im Browser laufen, per Pyodide.
// Die Seite schickt Mikrofon-Audio herein und bekommt Ereignisse und Sendeaudio zurueck.
import { loadPyodide } from "./pyodide/pyodide.mjs";

const basis = new URL("./pyodide/", import.meta.url).href;
const BRUECKE = `
import numpy as np
from js import Object
from pyodide.ffi import to_js
import kurier as k, station

for m in k.MODES:                      # Fehlerschutz-Graphen vorab bauen, sonst stockt der erste Empfang
    k.graph(k.spec(m).kb, k.spec(m).L - k.spec(m).kb)
station.Station().feed(np.zeros(8000))
S = station.Station()

def js(o):
    return to_js(o, dict_converter=Object.fromEntries)

def _datei(name, daten):
    return (name, daten.to_py().tobytes()) if name else None

def audio(x, rate, ruf):
    S.ruf = ruf.strip().upper()
    return js(S.feed(np.asarray(x.to_py(), dtype=float), rate))

def sende(ruf, an, stufe, text, name, daten):
    S.ruf = ruf.strip().upper()
    S.sende(an, stufe, text=text, datei=_datei(name, daten))

def dauer(ruf, an, stufe, text, name, daten):
    S.ruf = ruf.strip().upper()
    return js(S.dauer(an, stufe, text=text, datei=_datei(name, daten)))

def status():
    return js(S.status())
`;

let py, f, letzterStatus = 0;

// Python-Fehler: die letzte Zeile ist "ValueError: Text"; nur den Text zeigen
const fehlertext = (e) => String(e.message || e).trim().split("\n").pop().replace(/^\w+(\.\w+)*: /, "");

async function laden() {
  py = await loadPyodide({ indexURL: basis, packageBaseUrl: basis });
  await py.loadPackage("numpy");
  for (const datei of ["kurier.py", "station.py"]) {
    const r = await fetch(new URL(datei, import.meta.url));
    if (!r.ok) throw new Error(`${datei}: HTTP ${r.status}`);
    py.FS.writeFile(`/home/pyodide/${datei}`, await r.text());
  }
  py.runPython(BRUECKE);
  f = Object.fromEntries(["audio", "sende", "dauer", "status"].map((n) => [n, py.globals.get(n)]));
  postMessage({ typ: "bereit" });
}

const bereit = laden().catch((e) => postMessage({ typ: "ladefehler", text: fehlertext(e) }));

onmessage = async ({ data: m }) => {
  await bereit;
  if (!f) return;
  try {
    if (m.typ === "audio") {
      for (const e of f.audio(m.daten, m.rate, m.ruf)) {
        postMessage({ typ: "ereignis", e }, e.audio ? [e.audio.buffer] : []);
      }
      if (performance.now() - letzterStatus > 500) {
        letzterStatus = performance.now();
        postMessage({ typ: "status", s: f.status() });
      }
    } else if (m.typ === "sende") {
      f.sende(m.ruf, m.an, m.stufe, m.text, m.name, m.daten);
      postMessage({ typ: "angenommen", nr: m.nr });
    } else if (m.typ === "dauer") {
      const [bloecke, sende, gesamt] = f.dauer(m.ruf, m.an, m.stufe, m.text, m.name, m.daten);
      postMessage({ typ: "dauer", nr: m.nr, bloecke, sende, gesamt });
    }
  } catch (e) {
    postMessage({ typ: "fehler", nr: m.nr, von: m.typ, text: fehlertext(e) });
  }
};
