// Offline-Speicher: Nach dem ersten Laden liegen alle Dateien im Geraet, das Programm laeuft dann ohne Netz.
// VERSION und DATEIEN muessen zum Ordner passen; python3 test_station.py prueft das und nennt die richtigen Werte.
const VERSION = "kurier-46bb4cbda025";
const DATEIEN = ["./", "app.js", "aufnahme.js", "icon-192.png", "icon-512.png", "index.html", "kurier.py", "manifest.webmanifest", "pyodide/numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl", "pyodide/pyodide-lock.json", "pyodide/pyodide.asm.mjs", "pyodide/pyodide.asm.wasm", "pyodide/pyodide.mjs", "pyodide/python_stdlib.zip", "station.py", "worker.js"];

self.addEventListener("install", (e) => e.waitUntil(
  caches.open(VERSION)
    .then((c) => c.addAll(DATEIEN.map((u) => new Request(u, { cache: "reload" }))))   // alles oder nichts
    .then(() => self.skipWaiting())));

self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys()
    .then((alle) => Promise.all(alle.filter((n) => n !== VERSION).map((n) => caches.delete(n))))
    .then(() => self.clients.claim())));

self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET") return;
  e.respondWith(caches.match(e.request, { ignoreSearch: true }).then((r) => r || fetch(e.request)));
});
