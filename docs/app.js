// KURIER im Browser: Bedienung, Mikrofon und Lautsprecher. Modem und Ablauf laufen in worker.js (Python).
const $ = (id) => document.getElementById(id);
const worker = new Worker("worker.js", { type: "module" });
const FOTO_BUDGET = 4500;                 // Bytes, Standardfoto laut README
const BILDTYPEN = { avif: "image/avif", webp: "image/webp", jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png" };

let ctx, laut, bereit = false, stummBis = 0, nr = 0, foto = null;
const offen = new Map();                  // Auftragsnummer -> was nach der Antwort des Workers geschieht
const zeilen = new Map();                 // Nachrichten-ID -> Zeile im Verlauf (eigene: "e" + ID)
const wartend = [];                       // eigene Nachrichten, die noch nicht auf Sendung waren

// ---------------------------------------------------------------- Einstellungen merken
for (const id of ["ruf", "an", "stufe", "laut"]) {
  try {
    $(id).value = localStorage.getItem("kurier." + id) ?? $(id).value;
  } catch { /* privater Modus: dann eben nicht */ }
  $(id).addEventListener("change", () => {
    try { localStorage.setItem("kurier." + id, $(id).value); } catch { /* s.o. */ }
  });
}

// ---------------------------------------------------------------- Programm: Offline-Speicher und Installation
if ("serviceWorker" in navigator) {
  const schonDa = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.register("sw.js").catch((e) => { $("offline").textContent = "Kein Offline-Speicher: " + e.message; });
  navigator.serviceWorker.ready.then(() => { $("offline").textContent = "Offline bereit: Das Programm startet auch ohne Netz."; });
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    // nicht von selbst neu laden: es koennte gerade eine Sendung laufen
    if (schonDa) $("offline").textContent = "Neue Version geladen. Bitte das Programm schließen und neu öffnen.";
  });
} else {
  $("offline").textContent = "Dieser Browser hat keinen Offline-Speicher (oder die Seite läuft nicht über HTTPS).";
}
let installFrage;
addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); installFrage = e; $("install").hidden = false; });
$("install").addEventListener("click", () => { installFrage.prompt(); $("install").hidden = true; });

// ---------------------------------------------------------------- Anzeige
function stand(text, gut = false) {
  $("stand").textContent = text;
  $("stand").classList.toggle("gut", gut);
}

function fehler(text) {
  $("fehler").textContent = text;
}

const uhr = () => new Date().toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
const sek = (s) => (s < 10 ? s.toFixed(1).replace(".", ",") : Math.round(s)) + " s";

/** Neue Zeile im Verlauf; alles Empfangene geht als Text hinein, nie als HTML. */
function zeile(kopf, inhalt, klasse = "") {
  const li = document.createElement("li");
  li.className = klasse;
  for (const [k, t] of [["kopf", kopf], ["inhalt", inhalt], ["zustand", ""]]) {
    const p = document.createElement("p");
    p.className = k;
    p.textContent = t;
    li.append(p);
  }
  $("verlauf").prepend(li);
  $("leer").hidden = true;
  return li;
}

const zustand = (li, text) => { if (li) li.querySelector(".zustand").textContent = text; };

function zeigeDatei(li, name, daten) {
  name = name.replace(/[^A-Za-z0-9._-]/g, "_").slice(-64) || "datei";      // der Name kommt von der Gegenstelle
  const typ = BILDTYPEN[name.split(".").pop().toLowerCase()];
  const url = URL.createObjectURL(new Blob([daten], { type: typ || "application/octet-stream" }));
  if (typ) {
    const img = document.createElement("img");
    img.alt = "Empfangenes Foto " + name;
    img.src = url;
    img.onerror = () => img.replaceWith("Dieses Gerät kann das Bildformat nicht anzeigen. ");
    li.append(img);
  }
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.textContent = `${name} speichern (${daten.length} Bytes)`;
  li.append(a);
}

// ---------------------------------------------------------------- Worker
function auftrag(m, dann) {
  m.nr = ++nr;
  offen.set(m.nr, dann);
  worker.postMessage(m);
}

worker.onmessage = ({ data: m }) => {
  if (m.typ === "bereit") {
    bereit = true;
    $("start").disabled = false;
    stand("Bereit");
    vorschauDauer();
  } else if (m.typ === "ladefehler") {
    stand("Modem konnte nicht geladen werden: " + m.text);
  } else if (m.typ === "status") {
    $("konto").textContent = `Sendekonto ${sek(m.s.konto)} · Kanal ${m.s.belegt ? "belegt" : "frei"}` +
      (m.s.wartend ? ` · ${m.s.wartend} in der Warteschlange` : "");
    if (performance.now() > stummBis) stand(m.s.belegt ? "Empfängt …" : "Empfangsbereit", true);
  } else if (m.typ === "ereignis") {
    ereignis(m.e);
  } else {                                // angenommen, dauer, fehler: Antwort auf einen Auftrag
    const dann = offen.get(m.nr);
    offen.delete(m.nr);
    if (dann) dann(m);
  }
};

function ereignis(e) {
  if (e.art === "sende") {
    spiele(e.audio);
    stand(`Sendet: ${e.text} (${sek(e.dauer)})`);
    let li = null;
    if (e.id) {                           // eigene Nachricht: ihre Zeile ist die aelteste wartende oder schon bekannt
      li = zeilen.get("e" + e.id) ?? wartend[0];
      if (wartend.includes(li)) wartend.splice(wartend.indexOf(li), 1);
      zeilen.set("e" + e.id, li);
    }
    zustand(li, `${e.text} läuft, ${sek(e.dauer)}`);
  } else if (e.art === "block") {
    let li = zeilen.get(e.id);
    if (!li || li.dataset.fertig) {
      li = zeile(`${uhr()} · Stufe ${e.stufe}`, "", "");
      zeilen.set(e.id, li);
    }
    li.querySelector(".kopf").textContent = `${uhr()} · ${e.von || "?"} → ${e.an || "?"} · Stufe ${e.stufe}`;
    zustand(li, `Empfange: Block ${e.nr} da` + (e.fehlt.length ? `, es fehlen ${e.fehlt.join(", ")}` : ""));
  } else if (e.art === "text" || e.art === "datei") {
    const li = zeilen.get(e.id) ?? zeile("", "");
    li.dataset.fertig = "1";
    li.querySelector(".kopf").textContent = `${uhr()} · ${e.von} → ${e.an} · Stufe ${e.stufe}`;
    zustand(li, "vollständig empfangen");
    if (e.art === "text") li.querySelector(".inhalt").textContent = e.text;
    else zeigeDatei(li, e.name, e.daten);
  } else if (e.art === "quittung") {
    if (e.eigene) {
      zustand(zeilen.get("e" + e.id), e.fehlt ? `${e.von} fehlen Blöcke ${e.fehlt.join(", ")}: werden gesendet` : `zugestellt an ${e.von}`);
    } else {
      zeile(`${uhr()} · ${e.von} quittiert ${e.id}: ` + (e.fehlt ? `bis Block ${e.bis} da, es fehlen ${e.fehlt.join(", ") || "keine darunter"}` : "vollständig"), "", "neben");
    }
  } else if (e.art === "keine_quittung") {
    const li = zeilen.get("e" + e.id);
    zustand(li, "Keine Quittung. Stufe prüfen oder eine Stufe niedriger noch einmal senden. ");
    if (li && li.wieder && !li.querySelector("button")) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = "Noch einmal senden";
      b.onclick = () => { b.remove(); abschicken(li.wieder, li); };
      li.querySelector(".zustand").append(b);
    }
  }
}

// ---------------------------------------------------------------- Audio
function spiele(f32) {
  const b = ctx.createBuffer(1, f32.length, 8000);
  b.copyToChannel(f32, 0);
  const q = ctx.createBufferSource();
  q.buffer = b;
  q.connect(laut);
  q.start();
  stummBis = performance.now() + f32.length / 8 + 400;      // eigenes Signal nicht mithoeren
  window.kurierTest?.push(f32);
}

function pegel(x) {
  let s = 0, max = 0;
  for (const v of x) { s += v * v; max = Math.max(max, Math.abs(v)); }
  const db = Math.max(-60, 10 * Math.log10(s / x.length + 1e-9));
  $("pegel").style.width = `${(db + 60) / 0.6}%`;
  $("pegel").classList.toggle("voll", max > 0.98);
  $("pegelrahmen").setAttribute("aria-valuenow", Math.round(db));
}

function audioRein(x, rate) {
  if (performance.now() < stummBis) x.fill(0); else pegel(x);
  worker.postMessage({ typ: "audio", daten: x, rate, ruf: $("ruf").value }, [x.buffer]);
}

async function start() {
  $("start").disabled = true;
  ctx = new AudioContext();
  await ctx.resume();
  laut = ctx.createGain();
  laut.gain.value = +$("laut").value;
  laut.connect(ctx.destination);
  $("laut").addEventListener("input", () => { laut.gain.value = +$("laut").value; });
  try {
    const mikro = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 } });
    await ctx.audioWorklet.addModule("aufnahme.js");
    const knoten = new AudioWorkletNode(ctx, "aufnahme");
    knoten.port.onmessage = ({ data }) => audioRein(data, ctx.sampleRate);
    const still = ctx.createGain();
    still.gain.value = 0;                 // der Knoten laeuft nur, wenn er am Ausgang haengt; zu hoeren ist er nicht
    ctx.createMediaStreamSource(mikro).connect(knoten).connect(still).connect(ctx.destination);
    $("startinfo").textContent = "Mikrofon läuft. Die Seite muss offen und im Vordergrund bleiben.";
  } catch (e) {
    // ohne Mikrofon laeuft die Uhr des Modems mit Stille weiter: Senden geht, Empfangen nicht
    setInterval(() => audioRein(new Float32Array(2000), 8000), 250);
    $("startinfo").textContent = "Kein Mikrofon (" + e.message + "): Es wird nur gesendet, nichts empfangen.";
  }
  navigator.wakeLock?.request("screen").catch(() => {});
  $("start").hidden = true;
  $("betrieb").hidden = false;
  $("senden").disabled = $("fotowahl").disabled = false;
}

$("start").addEventListener("click", start);
$("testton").addEventListener("click", () => {
  const t = new Float32Array(24000);
  for (let i = 0; i < t.length; i++) t[i] = Math.SQRT1_2 * Math.sin(2 * Math.PI * 1500 * i / 8000);
  spiele(t);                              // gleicher mittlerer Pegel wie die Daten
});

// ---------------------------------------------------------------- Senden
const kopf = () => ({ ruf: $("ruf").value, an: $("an").value || "CQ", stufe: $("stufe").value });

function abschicken(was, li) {
  fehler("");
  auftrag({ typ: "sende", ...was }, (m) => {
    if (m.typ === "fehler") return fehler(m.text);
    li ??= zeile(`${uhr()} · ${was.ruf.toUpperCase()} → ${was.an.toUpperCase()} · Stufe ${was.stufe}`, was.name ? "" : was.text, "eigen");
    li.wieder = was;
    if (was.name && !li.querySelector("img")) zeigeDatei(li, was.name, was.daten);
    zustand(li, "wartet auf freien Kanal");
    wartend.push(li);
    if (!was.name) { $("text").value = ""; vorschauDauer(); }
  });
}

$("senden").addEventListener("click", () => {
  if (!$("text").value.trim()) return fehler("Die Nachricht ist leer.");
  abschicken({ ...kopf(), text: $("text").value.trim(), name: "" });
});

let zeitgeber;
function vorschauDauer() {
  clearTimeout(zeitgeber);
  zeitgeber = setTimeout(() => {
    const text = $("text").value.trim();
    if (!bereit || !text || !$("ruf").value) { $("dauer").textContent = `${text.length} Zeichen`; return; }
    auftrag({ typ: "dauer", ...kopf(), text, name: "" }, (m) => {
      $("dauer").textContent = m.typ === "fehler" ? m.text
        : `${text.length} Zeichen · ${m.bloecke} ${m.bloecke === 1 ? "Block" : "Blöcke"} · ${sek(m.sende)} Sendezeit` +
          (m.gesamt > m.sende + 0.5 ? `, mit Hörzeiten ${sek(m.gesamt)}` : "");
    });
  }, 250);
}
for (const id of ["text", "ruf", "an", "stufe"]) $(id).addEventListener("input", () => { vorschauDauer(); fotoDauer(); });

// ---------------------------------------------------------------- Foto
/** Verkleinert ein Bild auf hoechstens FOTO_BUDGET Bytes: bestes Format, das der Browser schreiben kann,
 *  groesste Kante, bei der noch brauchbare Qualitaet hineinpasst. */
async function fotoKlein(datei) {
  const bild = await createImageBitmap(datei, { imageOrientation: "from-image" });
  const blob = (c, typ, q) => new Promise((r) => c.toBlob(r, typ, q));
  for (const [typ, endung] of [["image/avif", "avif"], ["image/webp", "webp"], ["image/jpeg", "jpg"]]) {
    for (const kante of [512, 384, 320, 256, 192, 128]) {
      const f = Math.min(1, kante / Math.max(bild.width, bild.height));
      const c = document.createElement("canvas");
      c.width = Math.round(bild.width * f);
      c.height = Math.round(bild.height * f);
      const g = c.getContext("2d");
      g.imageSmoothingQuality = "high";
      g.drawImage(bild, 0, 0, c.width, c.height);
      let lo = 0.3, hi = 0.95, best = await blob(c, typ, lo);
      if (!best || best.type !== typ) break;                // dieses Format schreibt der Browser nicht
      if (best.size > FOTO_BUDGET) continue;                // selbst bei niedriger Qualitaet zu gross: kleinere Kante
      for (let i = 0; i < 6; i++) {
        const q = (lo + hi) / 2, b = await blob(c, typ, q);
        if (b.size <= FOTO_BUDGET) { best = b; lo = q; } else hi = q;
      }
      return { blob: best, name: "foto." + endung, breite: c.width, hoehe: c.height };
    }
  }
  throw new Error("Das Foto lässt sich nicht auf 4,5 kB bringen.");
}

function fotoDauer() {
  if (!foto) return;
  auftrag({ typ: "dauer", ...kopf(), text: "", name: foto.name, daten: foto.daten }, (m) => {
    $("fotoinfo").textContent = `${foto.breite} × ${foto.hoehe} Pixel, ${foto.daten.length} Bytes. ` + (m.typ === "fehler" ? m.text
      : `${m.bloecke} Blöcke, ${sek(m.sende)} Sendezeit` + (m.gesamt > m.sende + 0.5 ? `, mit Hörzeiten ${sek(m.gesamt)}.` : "."));
    $("fotosenden").disabled = m.typ === "fehler";
  });
}

$("fotowahl").addEventListener("click", () => $("fotodatei").click());
$("fotodatei").addEventListener("change", async () => {
  const datei = $("fotodatei").files[0];
  $("fotodatei").value = "";
  if (!datei) return;
  fehler("");
  try {
    const f = await fotoKlein(datei);
    foto = { ...f, daten: new Uint8Array(await f.blob.arrayBuffer()) };
    $("fotobild").src = URL.createObjectURL(f.blob);
    $("vorschau").hidden = false;
    fotoDauer();
  } catch (e) {
    fehler(e.message);
  }
});
$("fotoweg").addEventListener("click", () => { foto = null; $("vorschau").hidden = true; });
$("fotosenden").addEventListener("click", () => {
  abschicken({ ...kopf(), text: "", name: foto.name, daten: foto.daten });
  foto = null;
  $("vorschau").hidden = true;
});
