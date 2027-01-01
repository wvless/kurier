# KURIER – Daten-Betriebsart für Notfunk über jede Sprechfunk-Strecke (Entwurf 0.7)

KURIER überträgt Text und Fotos als Töne im Sprachkanal. Es braucht nur ein Funkgerät mit
Mikrofon- und Lautsprecheranschluss und ein Gerät mit Soundkarte (Smartphone, Tablet, PC).
Dasselbe Signal läuft über SSB und über FM, von 160 m bis zum Satelliten QO-100.

Status: Signalformat festgelegt, Referenzmodem (`kurier.py`) läuft und ist im simulierten
Kanal vermessen. Quittung und Nachsendung sind festgelegt und mit Dateien durchspielbar. Noch nicht
an echten Funkgeräten getestet, keine App; den automatischen Ablauf kann erst sie leisten.

## Woran der Kanal bemessen ist

Am Sprachweg des Funkgeräts, nicht am Kanalraster des Bandes. Jedes Sprechfunkgerät reicht
zwischen Mikrofonbuchse und Lautsprecher etwa 300 bis 2700 Hz durch, egal ob das Raster
12,5 kHz (FM), 25 kHz oder gar keines (SSB) ist. Auf Kurzwelle deckt sich das mit der
gesetzlichen Obergrenze von 2,7 kHz belegter Bandbreite. KURIER belegt höchstens 2,03 kHz
zwischen 480 und 2515 Hz und passt damit durch jedes dieser Geräte.

Mehr Bandbreite wäre auf 2 m, 70 cm und darüber erlaubt, aber nur mit Geräten, die den
Sprachweg umgehen (9600-Bd-Anschluss, SDR). Das wäre Spezialhardware und fällt deshalb weg.
Tempo kommt stattdessen aus mehr Bit je Hertz bei gutem Signal: den Stufen 3 und 4.

## Die vier Stufen

Je höher die Stufe, desto schneller. Je niedriger, desto sicherer. Kommt nichts an: eine
Stufe runter. Der Empfänger erkennt die Stufe selbst, einzustellen ist sie nur beim Senden.

| Stufe | Wofür | Verfahren | Bandbreite (99 %) | Daten je Block | Blockdauer | Netto | Grenze AWGN* | Scheitelfaktor |
|---|---|---|---|---|---|---|---|---|
| 1 | nur Text: sehr schwache Signale, 30 m | 8-FSK, 55,6 Bd, Code 1/2 | 0,46 kHz | 58 B | 6,70 s | 69 bit/s | −9 dB | 3 dB |
| 2 | Text und Foto bei schwachem Signal oder in Bewegung | 4 Töne zugleich (4× 4-FSK), 125 Bd, Code 1/2 | 1,97 kHz | 125 B | 2,26 s | 442 bit/s | −1 dB | 6,5 dB |
| 3 | Foto, sicher | OFDM, DQPSK, Code 2/3 | 1,99 kHz | 333 B | 1,38 s | 1925 bit/s | +6 dB | 6,6 dB |
| 4 | Foto, schnell | OFDM, D8PSK, Code 5/6 | 1,99 kHz | 632 B | 1,38 s | 3653 bit/s | +14 dB | 6,6 dB |

\* SNR bezogen auf 2500 Hz und die mittlere Signalleistung, bei dem etwa 9 von 10 Blöcken
ankommen. Stufe 1 sendet einen Ton zur Zeit mit konstanter Hüllkurve: Die Endstufe läuft
ohne Reserve, Übersteuerung schadet kaum. Stufe 2 sendet vier Töne zugleich, Stufe 3 und 4
senden 32 Träger zugleich; alle drei brauchen etwa 6,6 dB Aussteuerungsreserve. Stufe 3 und 4
sind gut 4- und gut 8-mal schneller als Stufe 2 und brauchen ein gutes Signal.

Stufe 1 überträgt nur Text; Dateien lehnt die Referenz dort ab. Eine Meldung mit 256 Zeichen
braucht in Stufe 1 komprimiert 27 s (4 Blöcke), unkomprimierbar höchstens 34 s (5 Blöcke); das
passt in einen Sendeabschnitt. Eine App sollte diese Dauer vor dem Senden anzeigen.

Faustregel für FM-Handfunk: Klingt Sprache rauschfrei, Stufe 4. Ist sie verrauscht, aber gut
verständlich, Stufe 3. Ist sie kaum verständlich oder ist man in Fahrt, Stufe 2. Geht auch
das nicht, Stufe 1 (nur Text).

### Neu in Entwurf 0.7: alle vier Stufen nachgemessen, neuer Fehlerschutz

Frage: Sind die Parameter der vier Stufen die besten, mit Schwerpunkt Tempo und Signalstärke?
Gegen die theoretische Grenze (Shannon) fehlten den Stufen von Entwurf 0.6 zwischen 8 und
13 dB. Ein Teil davon ist der Preis für die einfache Modulation ohne Phasenbezug, der Rest
steckte im Fehlerschutz. Deshalb zwei Schritte: erst der Code, dann je Stufe die Varianten.

**Der Code.** Bisher ein Faltungscode (K = 7, Viterbi), bei Code 3/4 durch Weglassen von
Bits. Jetzt ein Repeat-Accumulate-Code, eine einfache Form der LDPC-Codes, wie sie auch FT8
nutzt. Er rechnet über den ganzen Block statt über 7 Bit, und jede Coderate entsteht direkt,
ohne Weglassen. Gewinn bei gleicher Rate: 2 dB bei Code 1/2 auf den Mehrträger-Stufen,
3 dB bei Code 3/4, auf den Ton-Stufen (FSK) nur 0,2 bis 0,5 dB.

**Die Varianten.** Grenze = SNR in dB (2500 Hz), ab dem etwa 9 von 10 Blöcken ankommen.
Gemessen mit idealem Takt, 40 bis 80 Blöcke je Punkt; „–“ heißt nicht gemessen.

Stufe 1 (ein Ton zur Zeit, Code 1/2):

| Variante | Netto | Bandbreite | AWGN | SSB mobil | KW schlecht | FM mobil |
|---|---|---|---|---|---|---|
| 8 Tonhöhen, 55,6 Bd, alter Code (bisher) | 69 bit/s | 0,46 kHz | −9,5 | −4 | −4 | 0 |
| **8 Tonhöhen, 55,6 Bd, neuer Code (gewählt)** | **69 bit/s** | **0,46 kHz** | 0,2 bis 0,5 dB besser | | | |
| 16 Tonhöhen, 31,25 Bd | 51 bit/s | 0,50 kHz | −11,5 | – | – | – |
| 16 Tonhöhen, 55,6 Bd | 91 bit/s | 0,89 kHz | −9,0 | −6 | −4 | 0 |
| 32 Tonhöhen, 41,7 Bd | 84 bit/s | 1,33 kHz | −9,9 | −6 | −6 | −2 |
| 32 Tonhöhen, 41,7 Bd, Code 2/3 | 117 bit/s | 1,33 kHz | −8,9 | −4 | – | 0 |
| 64 Tonhöhen, 31,25 Bd | 75 bit/s | 2,0 kHz | −10,5 | −6 | – | −2 |

Mehr Tonhöhen sind bei einem Ton zur Zeit das wirksamste Mittel: 32 Tonhöhen wären 22 %
schneller und 0,4 bis 2 dB empfindlicher. Sie brauchen aber 1,33 kHz, und auf dem 30-m-Band
sind nur 800 Hz erlaubt; Stufe 1 ist die einzige Stufe, die dort läuft. Sie bleibt deshalb
schmal. Wer 30 m nicht braucht, kann die Zeile mit 32 Tonhöhen nehmen; im Modem ist das eine
Zeile in `MODES`. Nicht gemessen ist die Zwischenlösung 16 Tonhöhen bei 41,7 Bd (0,67 kHz,
etwa gleiches Tempo wie heute, erwartet rund 1 dB empfindlicher).

Stufe 2 (mehrere Töne zugleich, neuer Code):

| Variante | Netto | AWGN | SSB mobil | KW schlecht | FM mobil | KW mittel |
|---|---|---|---|---|---|---|
| 4 Töne, alter Code 1/2 (bisher) | 438 bit/s | −0,5 | 3 | 5 | 10 | 4 |
| **4 Töne, Code 1/2 (gewählt)** | **442 bit/s** | **−1,0** | **2** | **4** | **9** | **2** |
| 4 Töne, Code 3/5 | 537 bit/s | −0,5 | 4 | 6 | 10 | 4 |
| 4 Töne, Code 2/3 | 601 bit/s | 0,0 | 5 | 7 | 11 | 5 |
| 4 Töne, Code 3/4 | 678 bit/s | +1,0 | 8 | 10 | 12 | – |
| 2 Töne (2× 8-FSK), Code 1/2 | 325 bit/s | −3,5 | 0 | 2 | 6 | – |
| 2 Töne (2× 8-FSK), Code 2/3 | 442 bit/s | −2,5 | 3 | 5 | 8 | 4 |
| 2 Töne (2× 8-FSK), Code 3/4 | 502 bit/s | −1,5 | 4 | 8 | 9 | 5 |

Die Vier-Ton-Aufteilung bleibt. Schwächere Codes gewinnen Tempo im reinen Rauschen fast
umsonst, verlieren aber bei Schwund 2 bis 8 dB, und Stufe 2 ist die Stufe für Schwund und
Bewegung. Gewählt ist deshalb Code 1/2: gleiches Tempo, überall 0,5 bis 2 dB besser. Die
Alternative ist Code 3/5: 23 % schneller als bisher bei etwa dem Signalbedarf von bisher
(Standardfoto rund 63 statt 75 s Sendezeit). Verworfen: 3 oder 4 Töne frei aus 16 gewählt
(502 bit/s bei +0,5 dB, 558 bit/s bei +1,5 dB, also schlechter als die Gruppen), 8 Töne
zugleich, und 2 Töne mit doppelter Schrittrate (fällt auf Kurzwelle aus).

Stufe 3 und 4 (32 Träger):

| Variante | Netto | AWGN | KW schlecht | FM mobil |
|---|---|---|---|---|
| DQPSK, alter Code 1/2 (Stufe 3 bisher) | 1428 bit/s | 6,0 | 8 | 20 |
| DQPSK, Code 1/2 | 1434 bit/s | 4,0 | 8 | 18 |
| **DQPSK, Code 2/3 (Stufe 3, gewählt)** | **1925 bit/s** | **6,0** | **10** | **20** |
| DQPSK, Code 3/4 | 2173 bit/s | 6,5 | 12 | 20 |
| DQPSK, Code 5/6 | 2416 bit/s | 8,0 | – | – |
| D8PSK, alter Code 3/4 (Stufe 4 bisher) | 3277 bit/s | 14,5 | 28 | 30 |
| D8PSK, Code 2/3 | 2913 bit/s | 10,0 | 16 | 24 |
| D8PSK, Code 3/4 | 3283 bit/s | 11,5 | 18 | 26 |
| **D8PSK, Code 5/6 (Stufe 4, gewählt)** | **3653 bit/s** | **13,5** | **22** | **26** |
| D16PSK, Code 3/4 | 4393 bit/s | 20,5 | – | – |

Stufe 3 nimmt den Gewinn als Tempo: 35 % schneller bei gleichem Mindestsignal im Rauschen.
Der Preis: Auf Kurzwelle mit Schwund braucht sie 1 bis 2 dB mehr als bisher. Stufe 4 nimmt
beides: 11 % schneller, 1 dB weniger im Rauschen, auf Kurzwelle mit Schwund etwa 5 dB weniger. Wer statt
Tempo Reichweite will, nimmt in Stufe 3 Code 1/2 (Tempo wie bisher, 2 dB weniger) oder in
Stufe 4 Code 3/4 (Tempo wie bisher, 3 dB weniger); auch das ist je eine Zeile in `MODES`.
16 Phasenlagen (D16PSK) lohnen nicht: 20 % mehr Tempo für 7 dB.

Ergebnis gegen Entwurf 0.6, mit dem echten Empfänger nachgemessen (Tabellen unten; die alten
Werte stammen aus einem Raster von 3 dB, daher „etwa“):

| Stufe | Netto | Standardfoto | AWGN | FM mobil | KW schlecht |
|---|---|---|---|---|---|
| 1 | 69 bit/s, unverändert | nur Text | −9 dB, unverändert | 2 dB, unverändert | −5 statt etwa −4 dB |
| 2 | 442 statt 438 bit/s | 75 statt 78 s | −1 statt 0 dB | 9 statt etwa 10 dB | 4 statt etwa 5 dB |
| 3 | 1925 statt 1428 bit/s | 18 statt 24 s | +6 dB, unverändert | 19 statt etwa 18 dB | 10 statt etwa 8 dB |
| 4 | 3653 statt 3277 bit/s | 10 statt 11 s | +14 statt +15 dB | 28 dB, etwa unverändert | 21 statt etwa 26 dB |

Was offen bleibt: Stufe 3 und 4 fallen auf SSB in schneller Bewegung weiter aus. Dagegen
hülfe eine Modulation mit Pilottönen oder mit Phasenvergleich zwischen Nachbarträgern; das
wäre ein neues Signal und ist nicht versucht.

### Entwurf 0.6: Stufe 2 mit vier Tönen gleichzeitig

Bis Entwurf 0.5 sendete Stufe 2 einen Ton zur Zeit aus 16 Tonhöhen (16-FSK, 205 bit/s,
Grenze −5 dB). Zwischen ihr und Stufe 3 lagen 11 dB und der Faktor 7: Ein Foto brauchte in
Stufe 2 fünf Minuten, es galt alles oder nichts. Jetzt sind die 16 Tonhöhen in vier Gruppen
geteilt, in jeder Gruppe klingt immer genau ein Ton. Verglichen wurden (Grenze = SNR, ab dem
etwa 9 von 10 Blöcken ankommen; mittlere Signalleistung):

| Variante | Netto | AWGN | FM mobil 10 Hz | SSB mobil 10 Hz | KW schlecht | Scheitel |
|---|---|---|---|---|---|---|
| 1 Ton aus 16, 125 Bd (bisher) | 205 bit/s | −5 dB | +6 dB | −2 dB | 0 dB | 3 dB |
| 2 Töne zugleich (2× 8-FSK) | 322 bit/s | −3 dB | +7 dB | +1 dB | +2 dB | 6 dB |
| **4 Töne zugleich (4× 4-FSK), gewählt** | **438 bit/s** | **0 dB** | **+10 dB** | **+4 dB** | **+6 dB** | 6,5 dB begrenzt |
| 1 Ton aus 8, doppelt so schnell (250 Bd) | 322 bit/s | −3 dB | +7 dB | +1 dB | +6 dB | 3 dB |
| 1 Ton aus 4, viermal so schnell (500 Bd) | 438 bit/s | −0,5 dB | +11 dB | +3 dB | fällt aus | 3 dB |
| 32 Träger, 1 Bit je Sprung (DBPSK) | 657 bit/s | +2,5 dB | +17 dB | fällt aus | +6 dB | 6,6 dB |
| zum Vergleich Stufe 3 | 1428 bit/s | +6 dB | +18 dB | fällt aus | +8,5 dB | 6,6 dB |

Was daraus folgt:

- Gleichzeitige Töne teilen sich die Sendeleistung. Doppeltes Tempo kostet deshalb mindestens
  3 dB; geschenkt gibt es nichts. Vier Töne bringen gut das Doppelte für 5 dB.
- Denselben Gewinn bringt ein einzelner Ton, der schneller wechselt, aber nur auf ruhiger
  Strecke: Auf Kurzwelle mit 2 ms Mehrwegeausbreitung fallen so kurze Töne aus. Lange Töne
  nebeneinander halten das aus.
- 32 Träger mit einem Bit je Sprung wären noch einmal 1,5-mal schneller, brechen in Bewegung
  aber ein wie Stufe 3. Als Zwischenstufe hülfen sie dann nicht.
- Die gewählte Variante liegt auf jeder gemessenen Strecke 3 bis 8 dB unter Stufe 3 und
  läuft auch dort, wo Stufe 3 ausfällt. Das Standardfoto braucht in ihr 78 s Sendezeit statt
  165 s, mit Hörzeiten 2 statt 5 Minuten.
- Der Preis: Zwischen −5 und 0 dB lief bisher Text in Stufe 2, jetzt nur noch in Stufe 1
  (256 Zeichen in 27 s statt 9 s). Auf SSB mit begrenzter Spitzenleistung kostet der höhere
  Scheitelfaktor zusätzlich etwa 3,5 dB mittlere Leistung.

Die Varianten sind mit idealem Takt gemessen (60 Blöcke je Punkt), die gewählte danach mit
dem echten Empfänger (80 Blöcke je Punkt); beide Messungen stimmen auf 1 dB überein.

Gegenüber Entwurf 0.3 sind drei Modi gestrichen, die Signale der übrigen sind unverändert
(Stufe 1 bis 4 = früher E, R, T, X):

- **S** (4-FSK, 422 bit/s) fiel auf Kurzwelle aus und war für Text kaum schneller.
- **N** (8-FSK, 312 bit/s) war auf jeder gemessenen Strecke 2 bis 6 dB empfindlicher gegen
  Störungen als die damalige Stufe 2 und sparte bei einer Kurzmeldung nur 0,8 s.
- **U** (DQPSK, Code 3/4) lag zwischen Stufe 3 und 4. FM-Strecken sind meist entweder
  rauschfrei oder schlecht; die Zwischenstufe brachte eine Entscheidung mehr, aber wenig Zeit.

## Was das für Text und Fotos heißt

Gemessene Sendezeit samt Vorlauf. In Klammern die Dauer samt Hörzeiten, wenn das Sendekonto
eine Sendung in mehrere Abschnitte teilt (siehe übernächster Abschnitt):

| Inhalt | Größe | Stufe 1 | Stufe 2 | Stufe 3 | Stufe 4 |
|---|---|---|---|---|---|
| Kurztext, bis 57 Zeichen | 57 B | 7,0 s | 2,6 s | 1,7 s | 1,7 s |
| Text, 256 Zeichen | 269 B | 27 s | 4,8 s | 1,7 s | 1,7 s |
| Foto klein, 320×240 | 1,9 kB | – | 37 s | 9 s | 6 s |
| Foto Standard, 512×384 | 4,1 kB | – | 75 s (111 s) | 18 s | 10 s |
| Foto groß, 640×480 | 9,1 kB | – | 167 s (294 s) | 39 s | 21 s |

Der Text mit 256 Zeichen ist eine Lagemeldung samt Adresse, vom Modem komprimiert. Das Modem überträgt jede Datei unverändert; das
Fotoprofil ist eine Empfehlung. Ein Videoprofil gibt es nicht mehr: Bewegtbild passt nicht
in einen Sprachkanal, eine Folge von Fotos sagt mehr und ist schneller.

## Fotoprofil

`kurier.py foto` verkleinert ein Bild auf ein Bytebudget (Standard 4500 B) und speichert es
als AVIF, dem Standbildformat des Videocodecs AV1:

- Kantenlänge 320 px unter 3,5 kB, 512 px bis 8 kB, darüber 640 px.
- Encoder auf Bildähnlichkeit (SSIM) statt auf Signalabstand getrimmt, Farbe 4:2:0.
- EXIF und Farbprofil werden entfernt, weil sie vom Budget abgingen.
- Die höchste Qualitätsstufe, die ins Budget passt, wird per Intervallsuche gefunden.

Gemessen an fünf Testfotos, verglichen mit dem Original bei 640 px Kantenlänge (das Bild
wird dafür wieder hochskaliert, kleine Auflösung kostet also), Mittelwerte:

| Verfahren | Budget | Kante | PSNR | SSIM |
|---|---|---|---|---|
| JPEG 2000 | 6 kB | 400 px | 26,5 dB | 0,739 |
| JPEG | 6 kB | 320 px | 28,1 dB | 0,820 |
| WebP (Entwurf 0.3) | 6 kB | 320 px | 29,2 dB | 0,847 |
| AVIF, Voreinstellung | 6 kB | 480 px | 29,9 dB | 0,864 |
| AVIF, SSIM-Abstimmung | 6 kB | 480 px | 30,5 dB | 0,869 |
| **AVIF, SSIM-Abstimmung (Standard)** | **4,5 kB** | **512 px** | **29,2 dB** | **0,837** |
| AVIF, SSIM-Abstimmung | 3 kB | 320 px | 27,6 dB | 0,789 |
| AVIF, SSIM-Abstimmung | 2 kB | 320 px | 26,2 dB | 0,735 |

Das Standardfoto hat damit etwa die Qualität des bisherigen 6-kB-WebP bei rund einem Viertel
weniger Daten und 512 statt 320 Pixel Kantenlänge. Zwischen 480 und 640 Pixel ändert sich
die gemessene Qualität bei gleichem Budget praktisch nicht. Weichzeichnen vor dem Kodieren, Farbe in
4:4:4 und die langsamste Encoder-Einstellung brachten nichts oder kosteten Qualität bzw.
die achtfache Rechenzeit für 0,3 dB.

Probe an einem detailreichen Kamerafoto (10 Megapixel, 3888×2592, 736 kB JPEG): Das
Standardprofil macht daraus 512×341 Pixel und 4,3 kB, also Faktor 170, bei 32,6 dB gegen das
Original in 640 px. Die Lage bleibt klar erkennbar; Takelage, einzelne Fenster und Schrift
gehen verloren. Wer ein Detail braucht, fotografiert es formatfüllend. Die Datei kam in
Stufe 4 (FM-Strecke, 22 dB) und in Stufe 3 (12 dB) bitgleich an: Die Funkstrecke ändert
nichts am Bild, es kommt unverändert an oder gar nicht. Eine 48-Megapixel-Datei (dasselbe
Foto hochskaliert) verkleinert die Referenz in 2,3 s auf dasselbe Ergebnis. iPhones speichern
ab Werk HEIC; das liest die Referenz nicht, dort vorher als JPEG exportieren.

Ein eigenes Bildformat gibt es bewusst nicht. Zwischen JPEG von 1992 und dem besten fertigen
Verfahren liegen hier 2,4 dB; ein selbst geschriebener Codec läge nach meiner Einschätzung
(nicht gemessen) eher beim alten Ende, und die Gegenstelle bräuchte einen eigenen Decoder.
Die eigene Leistung steckt in der Abstimmung des Encoders auf diesen Kanal.

AVIF zeigen Android ab 12, iOS ab 16 und aktuelle Browser ohne Zusatzprogramm an (aus dem
Gedächtnis, vor dem Einsatz am eigenen Gerät prüfen). Die Referenz braucht Pillow ab 11.3.

## Sendekonto: Schutz für Endstufe und Antenne

Ein FM-Gerät sendet unabhängig vom Audio immer mit voller Leistung. Eine lange Datensendung
belastet Endstufe und Antenne deshalb wie Dauersprechen ohne Atempause. Fällt das einzige
Handfunkgerät aus, ist die Verbindung weg. Der Standard begrenzt die Belastung deshalb selbst,
aber nicht mehr mit einer starren Pause, sondern mit einem Konto:

1. **Jede Station hat 40 s Sendeguthaben.** Senden verbraucht eine Sekunde je Sekunde, Hören
   füllt im gleichen Tempo wieder auf, nie über 40 s.
2. **Gesendet wird, sobald das Guthaben den nächsten Abschnitt deckt.** Eine Quittung oder
   eine Nachsendung von wenigen Sekunden geht deshalb sofort raus. Das Standardfoto (20 s in
   Stufe 3) braucht gar keine Wartezeit.
3. **Kein Sendeabschnitt länger als 40 s.** Längere Sendungen werden in gleich lange
   Abschnitte geteilt. Jeder beginnt mit dem Vorlaufton; am Empfänger ändert sich nichts,
   weil jeder Block für sich dekodierbar ist. Zwischen den Abschnitten wird genau so lange
   gehört, bis das Guthaben für den nächsten reicht, höchstens 40 s. In dieser Hörzeit bleibt
   der Kanal für die Nachricht belegt (siehe Kanalzugriff, Regel 2).
4. **Kleinste Leistungsstufe, die reicht.**

Was das ändert: Im Entwurf 0.4 folgte auf jeden Abschnitt eine Pause von gleicher Länge, auch
vor einer Nachsendung von 1,7 s. Jetzt wartet nur, wer sein Guthaben aufgebraucht hat. Das
große Foto (9,6 kB, 41 s Sendezeit in Stufe 3) hört zwischen seinen zwei Abschnitten 0,8 s
statt 21 s, und im Beispiel unten folgt die Nachsendung sofort. Auf Dauer bleibt der
Sendeanteil bei 50 %, kurzzeitig liegt er höher: bis zu 40 s am Stück aus dem Stand.

Woher die Werte kommen: 40 s liegen unter der üblichen Sendezeitbegrenzung von 60 s
(Werkseinstellung laut Kenwood-Handbuch). 50 % nennt ein Hersteller-Handbuch (Maxon) als
Obergrenze für Handfunkgeräte; ein allgemein gültiger Wert existiert nicht. Billige Geräte
vertragen bei voller Leistung womöglich weniger, darum Regel 4. Beide Werte sind Konstanten
der Referenz (`BURST`, `DUTY`) und nicht an Geräten gemessen. Das Konto unterstellt, dass ein
Gerät so schnell abkühlt, wie es sich erwärmt; auch das ist nicht gemessen. Eine Feststation
mit dauerstrichfester Endstufe darf die Werte lockern, ein Handfunkgerät nicht.

## Rollen, Quittung und Nachsendung

Es gibt keine Zentrale. An einer Sendung sind beteiligt:

- **User 1** sendet die Nachricht und später das, was fehlt.
- **User 2**, der Adressat, empfängt und quittiert. Nur er antwortet.
- **Alle anderen in Reichweite** empfangen mit und senden nie. Sie bekommen die Nachricht
  auch, samt Nachsendungen, können aber nichts nachfordern.

In der nächsten Sendung können die Rollen getauscht sein; User 1 und User 2 sind
gleichberechtigt.

Ablauf (dynamisch: Niemand wartet eine feste Zeit, jeder Schritt folgt auf den vorigen):

1. User 1 sendet einen Abschnitt.
2. Kommt eine Sekunde lang kein Block mehr (Umschaltzeit), sendet User 2 eine Quittung:
   ein Block in Stufe 2, 2,6 s (nach einer Nachricht in Stufe 1: in Stufe 1, 7,0 s). Sie nennt die Kennung der Nachricht und entweder
   „vollständig“ oder die höchste empfangene Blocknummer und die fehlenden Nummern darunter.
3. User 1 sendet nach einer weiteren Sekunde genau die fehlenden Blöcke. Reicht das
   Sendekonto nicht, wartet er so lange wie nötig.
4. Schritt 2 und 3 wiederholen sich, bis die Quittung „vollständig“ lautet.

Bleibt die Quittung 5 s aus, sendet User 1 Block 0 noch einmal: Er trägt die Adresse, und
ohne ihn weiß User 2 nicht, dass er gemeint ist. Nach zwei Versuchen ohne Antwort meldet die
App „keine Verbindung“; dann eine Stufe runter.

Beispiel (Standardfoto, 14 Blöcke, Stufe 3, ein Block gestört): 19,7 s Sendung, 1 s,
Quittung 2,6 s, 1 s, Nachsendung 1,7 s, 1 s, Quittung „vollständig“ 2,6 s. Nach 26,0 s hat
User 2 das Foto, nach 29,5 s weiß User 1 das auch. Ohne Störung sind es 23,3 s.

Was die Referenz davon kann: `quittung` erzeugt die Quittung aus einer Aufnahme, und zwar
nur für Nachrichten an das angegebene Rufzeichen; `rx` zeigt empfangene Quittungen an,
`txfile … 7` sendet einzelne Blöcke, `warten` und `hoeren` führen das Sendekonto. Den Ablauf
selbst, also Umschaltzeit und Zeitüberschreitung, leistet die Website (`docs/station.py`, siehe „Website“);
`hoerproben/beispiel.py` spielt ihn einmal mit WAV-Dateien durch. Die Umschaltzeit von 1 s ist eine Annahme: Sie muss länger sein, als das Funkgerät nach
dem letzten Ton noch sendet (VOX-Nachlauf), und ist nicht an Geräten gemessen.

Antenne: Die Gummiantenne sieht dieselbe mittlere Leistung wie die Endstufe, die Regel
schützt beide. Fehlanpassung erkennt das Modem nicht: Antenne fest anschrauben, frei halten,
nicht am Körper oder an Metall anliegen lassen.

SSB: Stufe 1 hat 100 % der Spitzenleistung als Mittelwert; Leistung wie bei FT8 oder RTTY
auf den Dauerstrich-Wert des Geräts zurücknehmen. Stufe 2, 3 und 4 liegen bei etwa 22 % der
Spitzenleistung.

## Alltag: CQ, Rundspruch und wer wann senden darf

Im Notfall zählt, dass der Adressat alles vollständig hat. Im Alltag will man erst einmal
jemanden finden. Dafür braucht es kein neues Signal, nur zwei besondere Adressen:

- **`CQ`** ist der allgemeine Anruf, auf den eine Antwort erwartet wird:
  `USER1>CQ: Bochum, höre auf diesem Kanal`. Ein Block in Stufe 2, 2,6 s, bis 124 Zeichen.
- **`ALLE`** ist der Rundspruch ohne erwartete Antwort.

Nachrichten an `CQ` und `ALLE` werden nie quittiert. Sonst würden alle Mithörer gleichzeitig
senden. Wer auf ein CQ antworten will, sendet eine gewöhnliche adressierte Nachricht
(`USER2>USER1: …`). Von da an läuft der Austausch wie oben, mit Quittung.

Damit sich niemand ins Wort fällt, gilt eine Regel für den Kanalzugriff:

1. **Im laufenden Austausch** antwortet der Adressat nach 1 s (Umschaltzeit).
2. **Eine offene Nachricht hält den Kanal, auch wenn Stille ist.** Offen ist eine Nachricht
   für jeden, der Blöcke von ihr gehört hat, aber noch nicht ihren letzten Block (Bit 7 in
   Byte 2), oder der zuletzt eine Quittung mit fehlenden Blöcken zu ihr gehört hat. Dann
   sendet der Absender gerade nicht, weil sein Sendekonto leer ist, und setzt gleich fort.
   Alle anderen warten, bis die Nachricht fertig ist (letzter Block gehört und keine Blöcke
   mehr gefordert, oder Quittung „vollständig“). Hören sie 45 s lang gar nichts, gilt die
   Nachricht als abgebrochen. Der Absender selbst setzt fort, sobald sein Guthaben reicht
   und gerade niemand sendet.
3. **Alle anderen** senden sonst erst, wenn 3 s lang nichts zu hören war, und warten dann noch
   eine zufällige Zeit zwischen 0 und 4 s. Hören sie in dieser Zeit ein Signal, beginnt
   das Warten von vorn. Das gilt für CQ-Rufe, für Antworten auf ein CQ und für jede neue
   Nachricht.

Regel 2 gibt es seit Entwurf 0.7. Ohne sie hätte Regel 3 mitten in eine lange Sendung
gegriffen: Das Sendekonto lässt den Absender zwischen zwei Abschnitten bis zu 40 s hören
(Standardfoto in Stufe 2: 15 s und 25 s), andere dürften aber schon nach 3 bis 7 s senden.
Die 45 s sind die längste Hörzeit, die das Sendekonto erzeugen kann, plus 5 s (`HALTEN`
in der Referenz). Ein neues Signal braucht die Regel nicht: Blocknummer und Schlussbit
stehen in jedem Block, und jeder in Reichweite liest sie ohnehin mit.

Was Regel 2 nicht abdeckt: Wer erst in der Hörzeit einschaltet oder die Blöcke nicht lesen
konnte, weiß nichts von der offenen Nachricht und sendet nach Regel 3. Und wer nur User 1
hört, nicht aber User 2, hält die Nachricht nach dem letzten Block für fertig, auch wenn
noch eine Nachsendung aussteht. In beiden Fällen gehen schlimmstenfalls Blöcke verloren;
die Quittung fordert sie nach.

Der laufende Austausch hat so immer Vorrang, und wollen mehrere auf ein CQ antworten, sendet
der mit der kürzesten Wartezeit zuerst; die anderen hören ihn und warten. Zwei Stationen, die
einander nicht hören, können trotzdem zusammenstoßen; dann bleibt die Quittung aus, und der
Ablauf oben wiederholt die Sendung. Bleibt ein CQ etwa 10 s ohne Antwort, darf es wiederholt
werden; wie oft, begrenzt das Sendekonto.

Stand: Die Adressen und die Regel „nur der Adressat quittiert“ sind in der Referenz
umgesetzt und im Selbsttest geprüft. Das Hören vor dem Senden und Regel 2 setzt die Website um
(`docs/station.py`, geprüft in `test_station.py` an einer simulierten Strecke); die Zeiten 3 s,
4 s und 45 s sind Annahmen und nicht an Funkgeräten erprobt.

## Signalformat

Audio, Abtastrate der Referenz 8000 Hz. Eine Sendung besteht aus einem Vorlaufton 1500 Hz
(Standard 0,3 s, für PTT/VOX/Squelch), beliebig vielen Blöcken direkt hintereinander und
10 ms Ausklang, zusammen höchstens 40 s. Jeder Block ist für sich dekodierbar.

### Block

1. **Sync:** 16 Töne in FSK. Folge W = 0 2 8 9 12 4 14 10 15 13 7 6 3 11 1 5 (Welch-Costas).

   | Stufe | Sync-Töne | Symbolrate | Folge |
   |---|---|---|---|
   | 1 | 8 | 55,6 Bd | W mod 8 |
   | 2 | 16 | 125 Bd | W |
   | 3 | 8 | 250 Bd | W rückwärts, mod 8 |
   | 4 | 8 | 250 Bd | 7 − (W rückwärts mod 8) |

   Töne: `f_k = 1500 Hz + (k − (M−1)/2) · Δ`, Tonabstand Δ = Symbolrate. Am Sync erkennt
   der Empfänger Stufe, Zeitlage und Frequenzablage (Suche ±250 Hz).
2. **Inhalt:** K−4 Bytes + CRC-32 (zlib, Big-Endian), MSB zuerst, mit Nullbits auf k
   Infobits aufgefüllt. L = Zahl der Kanalbits, k = ⌊L · Coderate⌋, K = ⌊k/8⌋:

   | Stufe | L | Coderate | k | K |
   |---|---|---|---|---|
   | 1 | 1068 | 1/2 | 534 | 66 |
   | 2 | 2136 | 1/2 | 1068 | 133 |
   | 3 | 4096 | 2/3 | 2730 | 341 |
   | 4 | 6144 | 5/6 | 5120 | 640 |
3. **Fehlerschutz:** systematischer Repeat-Accumulate-Code (ein LDPC-Code). Gesendet werden
   die k Infobits u und m = L − k Paritätsbits p. Es gibt m Prüfgleichungen; Gleichung j
   enthält eine Auswahl von Infobits sowie p[j] und p[j−1], also
   `p[j] = p[j−1] XOR (Summe der Infobits von Gleichung j)`, p[−1] = 0.
   Welche Infobits in welcher Gleichung stehen, legt diese Vorschrift fest (Sender und
   Empfänger bauen damit denselben Graphen):
   - Infobit i steht in 8 Gleichungen, wenn 20·i < 3·k (die ersten 15 %), sonst in 3.
   - Die Infobits werden der Reihe nach bearbeitet, die Gleichungen eines Bits nacheinander
     gewählt. Kandidaten sind die erlaubten Gleichungen mit den bisher wenigsten Infobits
     (fertig bearbeitete Bits und die schon gewählten des aktuellen zählen), aufsteigend
     nach Nummer. Gewählt wird Kandidat Nummer `x mod Anzahl`, wobei vor jeder Wahl
     `x = (x · 1103515245 + 12345) mod 2³¹` gerechnet wird, Startwert 12345.
   - Nicht erlaubt für ein Bit: eine Gleichung, die es schon hat, deren beide Nachbarinnen
     (j ± 1, zyklisch), und jede Gleichung, in der ein früheres Infobit steht, das mit dem
     aktuellen bereits eine Gleichung teilt. Ist nichts mehr erlaubt, sind nur die eigenen
     Gleichungen verboten.

   Empfänger der Referenz: normalisiertes Min-Sum (Faktor 0,8), höchstens 60 Durchläufe,
   Abbruch, sobald alle Gleichungen erfüllt sind. Ob ein Block stimmt, entscheidet die CRC.
4. **Interleaver:** Kanalbit i = Codebit `(p·i) mod L` (Codebits = u, dann p), p = kleinste
   zu L teilerfremde Zahl ab ⌊0,618·L⌋ (bei 1068 ist das 661, bei 2136 ist es 1321).
5. **Symbole:** je b Bit (MSB zuerst) ein Wert v, gesendet wird Index k mit
   `k XOR (k>>1) = v` (Gray). Stufe 1 (b = 3): k ist der Ton. Stufe 2 (b = 2): siehe
   unten. Stufe 3 und 4: k ist der Phasenschritt `2π·k/2^b`.

### Vier-Ton-Teil (Stufe 2)

- Die 16 Töne des Syncs (562,5 bis 2437,5 Hz, Abstand 125 Hz) bilden vier Gruppen: Gruppe j
  (0 bis 3) hat die Töne 4·j bis 4·j + 3.
- Nach dem Sync folgen 267 Schritte zu 8 ms. In jedem Schritt sendet jede Gruppe genau einen
  Ton, alle vier gleichzeitig: Die Indizes k gehen der Reihe nach an Gruppe 0, 1, 2, 3 des
  ersten Schritts, dann an die des zweiten und so weiter; Gruppe j sendet Ton 4·j + k.
- Jede Gruppe läuft für sich phasenkontinuierlich, alle beginnen mit Phase 0. Die Summe wird
  wie im Mehrträger-Teil auf etwa 6,6 dB Scheitel begrenzt und auf 400 bis 2540 Hz gefiltert.
- Vorlaufton und Sync bleiben ein Ton zur Zeit, mit derselben mittleren Leistung wie die Daten.
- Empfänger: je Schritt die Amplituden aller 16 Töne, je Gruppe die stärkste; kein
  Phasenbezug nötig.

### Mehrträger-Teil (Stufe 3 und 4)

- 32 Träger bei 62,5 Hz · (8 … 39), also 500 bis 2437,5 Hz. Symbol 16 ms plus 4 ms
  Schutzintervall (zyklisch vorangestellt), 50 Symbole je Sekunde.
- Nach dem Sync folgen 2 gleiche Referenzsymbole, dann 64 Datensymbole. Phase des
  Referenzsymbols auf Träger c: π · Bit c von 0x668A420F.
- Daten differenziell in der Zeit: Phase(Träger c, Symbol t) = Phase(c, t−1) + Schritt.
  Reihenfolge der Schritte: Symbol für Symbol, darin Träger aufsteigend. Der Empfänger
  braucht dadurch keine Kanalschätzung; Frequenzgang und Laufzeit des Geräts sind egal.
- Der Sender begrenzt den Scheitel auf etwa 6,6 dB und filtert auf 400 bis 2540 Hz.
- Frequenzablage: Bruchteil aus der Drehung zwischen den Referenzsymbolen, Vielfache von
  50 Hz über das Vorzeichenmuster des Referenzsymbols.

### Blockinhalt und Nachrichten

| Byte | Inhalt |
|---|---|
| 0–1 | Nachrichten-ID = untere 16 Bit der CRC-32 der unkomprimierten Nachricht |
| 2 | Bit 7: letzter Block, Bit 6: Deflate-komprimiert (raw, RFC 1951), Bit 5: Datei, Bit 4: Quittung |
| 3 | Blocknummer 0–255 |
| 4– | Daten |

Die Nachricht (gegebenenfalls komprimiert) erhält die Endemarke 0x80 und wird mit Nullen
auf volle Blöcke aufgefüllt. Höchstens 256 Blöcke: 14,8 kB in Stufe 1, 32 kB in Stufe 2, 85 kB in
Stufe 3, 162 kB in Stufe 4.

- Text beginnt mit `ABSENDER>EMPFÄNGER: `, z. B. `USER1>USER2: …`. Im Amateurfunk stehen dort
  die Rufzeichen; das ist zugleich die Rufzeichennennung. Erlaubt sind je 1 bis 16 Zeichen aus
  Buchstaben, Ziffern, `/` und `-`, Groß- und Kleinschreibung zählt nicht. `CQ` und `ALLE`
  als Empfänger meinen jeden.
- Datei: `ABSENDER>EMPFÄNGER:dateiname`, Zeilenende, dann die Bytes der Datei.
- Weil die ID aus dem Inhalt folgt, setzt der Empfänger eine Nachricht auch aus Blöcken
  mehrerer Sendungen zusammen und prüft am Ende, ob der Inhalt zur ID passt.
- Quittung (Bit 4, ein einzelner Block in Stufe 2; war die Nachricht in Stufe 1, dann in
  Stufe 1, weil Stufe 2 bei so schwachem Signal nicht ankäme): Bytes 0–1 sind die ID der
  quittierten Nachricht, Byte 2 ist 0x90, Byte 3 ist 0. Die Daten: Rufzeichen des
  Quittierenden (höchstens 16 Zeichen), Zeilenende 0x0A, dann nichts (vollständig) oder die
  höchste empfangene Blocknummer und danach die fehlenden Nummern darunter, je ein Byte;
  am Schluss die Endemarke 0x80 und Nullen. Der Sender schickt die genannten Blöcke und alle
  über der höchsten Nummer nach. Passen nicht alle Nummern in den Block, meldet die nächste
  Quittung den Rest.

## Messwerte (Simulation, 50 Blöcke je Punkt)

Anteil dekodierter Blöcke in %, Zeilen = Stufe, SNR in dB bezogen auf 2500 Hz. Bandpass
300–2700 Hz, zufällige Fehlabstimmung ±100 Hz. Alle Zeilen sind für Entwurf 0.7 mit dem
Empfänger der Referenz neu gemessen. Nachmessen: `python3 kurier.py sim`.

```
AWGN
       -12  -9  -6  -3   0   3   6   9  12  15  18  21  24  27
  1      0  98 100 100 100 100 100 100 100 100 100 100 100 100
  2      0   0   0   0  98 100 100 100 100 100 100 100 100 100
  3      0   0   0   0   0   0 100 100 100 100 100 100 100 100
  4      0   0   0   0   0   0   0   0   0 100 100 100 100 100

FM-Handfunk, Begrenzer
       -12  -9  -6  -3   0   3   6   9  12  15  18  21  24  27
  1      0  98 100 100 100 100 100 100 100 100 100 100 100 100
  2      0   0   0   0  98 100 100 100 100 100 100 100 100 100
  3      0   0   0   0   0   0 100 100 100 100 100 100 100 100
  4      0   0   0   0   0   0   0   0   0  98 100 100 100 100

FM mobil (10 Hz Schwund)
       -12  -9  -6  -3   0   3   6   9  12  15  18  21  24  27
  1      0   0   0  52  88  92 100 100 100 100 100 100 100 100
  2      0   0   0   0   0   0  60  94 100 100 100 100 100 100
  3      0   0   0   0   0   0   0   2  14  38  74  98 100 100
  4      0   0   0   0   0   0   0   0   0   0   2  28  64  88

SSB mobil (Rayleigh 10 Hz)
       -12  -9  -6  -3   0   3   6   9  12  15  18  21  24  27
  1      0   0 100 100 100 100  96  98  96  98  94  98  96 100
  2      0   0   0   0   0 100 100 100 100 100 100 100 100 100
  3      0   0   0   0   0   0   0   0   0   0   0   0   0   0
  4      0   0   0   0   0   0   0   0   0   0   0   0   0   0

KW mittel (2 Pfade 1 ms, 0.5 Hz)
       -12  -9  -6  -3   0   3   6   9  12  15  18  21  24  27
  1      0  12  72 100 100 100 100 100 100 100 100 100 100 100
  2      0   0   0   0  12  94 100 100 100 100 100 100 100 100
  3      0   0   0   0   0   0   0  90 100 100 100 100 100 100
  4      0   0   0   0   0   0   0   0   0   0  32  94  98 100

KW schlecht (2 Pfade 2 ms, 1 Hz)
       -12  -9  -6  -3   0   3   6   9  12  15  18  21  24  27
  1      0   2  90  98  98 100 100 100  98 100 100 100  96 100
  2      0   0   0   0   0  84  98 100 100 100 100 100 100 100
  3      0   0   0   0   0   0   0  76 100 100 100 100 100 100
  4      0   0   0   0   0   0   0   0   0   0  36  88  98  98
```

Dieselbe Messung in Schritten von 1 dB: kleinstes SNR in dB, ab dem mindestens 9 von 10
Blöcken ankamen (bei 50 Blöcken je Punkt auf etwa 1 dB genau):

| Strecke | Stufe 1 | Stufe 2 | Stufe 3 | Stufe 4 |
|---|---|---|---|---|
| AWGN | −9 | −1 | 6 | 14 |
| FM-Handfunk | −9 | −1 | 6 | 15 |
| FM mobil | 2 | 9 | 19 | 28 |
| SSB mobil | −6 | 3 | fällt aus | fällt aus |
| KW mittel | −4 | 3 | 9 | 20 |
| KW schlecht | −5 | 4 | 10 | 21 |

Was die Zahlen sagen:

- **FM-Handfunk im Stand:** Preemphasis und Hubbegrenzer kosten fast nichts; Stufe 4
  braucht etwa 1 dB mehr als im reinen Rauschkanal.
- **FM in Bewegung** (Signal schwankt mit 10 Hz): Alle Stufen brauchen 10 bis 14 dB mehr
  mittleres SNR. Für Fotos aus der Bewegung Stufe 2 (ab etwa 9 dB) oder Stufe 3 (ab etwa
  19 dB); Stufe 4 braucht dort 28 dB.
- **Kurzwelle:** Stufe 2 läuft auch bei 2 ms Mehrwegeausbreitung ab 3 bis 4 dB, Stufe 3 ab
  9 bis 10 dB, Stufe 4 ab 20 bis 21 dB.
- **SSB in schneller Bewegung** (Pegelschwund mit 10 Hz): Stufe 3 und 4 fallen aus, weil
  die Phase zwischen zwei Symbolen zu stark dreht. Dort nur Stufe 1 und 2. Stufe 1 verliert
  dort auch bei starkem Signal einzelne Blöcke (bis 6 %); die Nachsendung holt sie.

## Bänder und Recht in Deutschland

Angaben aus dem Gedächtnis; vor dem Sendebetrieb gegen AFuV Anlage 1, den
IARU-Region-1-Bandplan und die jeweilige Allgemeinzuteilung prüfen.

| Bereich | Grenze belegte Bandbreite | Betrieb | Stufen |
|---|---|---|---|
| 160, 80, 60, 40, 20, 17, 15, 12 m | 2,7 kHz | SSB | alle |
| 30 m | 800 Hz | SSB | nur 1 |
| 10 m | 7 kHz, FM oberhalb 29 MHz | SSB, FM | alle |
| 6 m, 2 m, 70 cm, 23 cm und höher | 12 kHz bis mehrere MHz | FM im 12,5-kHz-Raster, SSB | alle |
| QO-100 (2,4 GHz hinauf, 10,5 GHz herunter) | 2,7 kHz (Betreiberregel) | SSB | alle |
| CB, PMR446, Freenet | je nach Allgemeinzuteilung | FM | technisch alle |

- Laut Bandplan gehören Signale über 500 Hz in die Abschnitte für Digimodes bis 2700 Hz.
- Notfunk-Aktivitätszentren IARU Region 1: 3760, 7110, 14300, 18160, 21360 kHz.
- QO-100: Leistung so einstellen, dass das Signal nicht stärker als die Bake ist. Stufe 3
  und 4 brauchen einen frequenzstabilen Empfangsumsetzer.
- Satelliten auf niedriger Bahn mit SSB-Umsetzer sind nicht untersucht (Dopplerdrift).
- Amateurfunk: Rufzeichen nennen, keine Verschlüsselung. Die Spezifikation ist offen, die
  Kompression damit keine Verschlüsselung.
- Funkamateure dürfen nur mit Funkamateuren funken. Nachrichten für Dritte sind nur in
  Not- und Katastrophenfällen zulässig (AFuG § 5). User 1 und User 2 senden beide und
  brauchen also beide eine Amateurfunkzulassung, oder man nutzt eine Jedermannfunk-Anwendung,
  soweit deren Zuteilung Datenübertragung erlaubt. Wer nur mithört, sendet nie; Amateurfunk
  darf nach meinem Wissen jeder empfangen (vor dem Einsatz prüfen).

## Anschluss und Einpegeln

- Kabel: Kopfhörerausgang → Mikrofoneingang des Funkgeräts, Lautsprecherausgang →
  Mikrofoneingang des Smartphones (TRRS-Adapter oder USB-Soundkarte). Sendetastung über VOX,
  der Vorlaufton ist dafür da. Ohne Kabel geht notfalls auch Lautsprecher an Mikrofon.
- Der Vorlaufton hat denselben mittleren Pegel wie die Daten. SSB: Pegel so einstellen,
  dass die ALC beim Vorlaufton gerade nicht anspricht. FM: Vorlaufton auf etwa zwei Drittel
  des Maximalhubs.
- Empfang: Squelch offen oder so eingestellt, dass er während des Vorlauftons öffnet.
  Am Smartphone Sprachverbesserung/AGC der Audioaufnahme abschalten (Android: Audioquelle
  „unprocessed“).
- Verlängert das Gerät seine Tastverzögerung über 0,3 s, den Vorlauf (`lead`) erhöhen.

## Energie (Abschätzung, nicht gemessen)

- Handfunkgerät 5 W HF, etwa 11 W Aufnahme beim Senden: Das Standardfoto in Stufe 4 kostet
  rund 10 s × 11 W = 110 J (0,03 Wh), eine Kurznachricht in Stufe 2 rund 30 J. Ein
  15-Wh-Akku reicht rechnerisch für über 400 Fotos, wenn man den Empfang nicht mitzählt.
- Smartphone: Die Python-Referenz sucht in 60 s Audio alle vier Stufen in 0,3 s ab und
  dekodiert 13 s Stufe 4 in 0,4 s (Server-Prozessor). Den Verbrauch bestimmt das Display.
  Viele Stunden Empfangsbereitschaft sind realistisch, das muss eine echte App erst zeigen.
- Das Foto vorzubereiten kostet 7 Kodierdurchläufe, am Server zusammen etwa 2 s.

## Benutzung der Referenz

Braucht Python 3.8+ und numpy, für `foto` zusätzlich Pillow ab 11.3.

```bash
python3 kurier.py tx 2 meldung.wav "USER1>USER2: Sammelpunkt Turnhalle, 3 Verletzte"
```

```bash
python3 kurier.py tx 2 cq.wav "USER1>CQ: Bochum, höre auf diesem Kanal"
```

```bash
python3 kurier.py foto lage.jpg lage.avif
```

```bash
python3 kurier.py txfile 4 bild.wav USER1 USER2 lage.avif
```

```bash
python3 kurier.py quittung aufnahme.wav quittung.wav USER2
```

```bash
python3 kurier.py txfile 4 nach.wav USER1 USER2 lage.avif 7
```

```bash
python3 kurier.py rx aufnahme.wav empfangen/
```

```bash
python3 kurier.py test
```

`rx` erwartet WAV mit 8000 Hz, mono, 16 Bit und probiert alle vier Stufen. `txfile 1` wird
abgelehnt: Stufe 1 ist nur für Text. `foto` nimmt als
drittes Argument ein anderes Budget in Bytes, etwa 2000 für schwache Strecken. `quittung`
schreibt eine Quittung für das, was in der Aufnahme an USER2 adressiert war; `rx` beim Absender zeigt
sie an, und die letzte Zeile oben sendet daraufhin nur Block 7 nach.

## Website und Programm: senden und empfangen auf jedem Gerät

Der Ordner `docs/` ist eine fertige Website für GitHub Pages (Einstellung: Branch `main`, Ordner
`/docs`). Sie braucht keinen Server und keine Installation: Das Referenzmodem `kurier.py` läuft
unverändert im Browser (Pyodide, also Python als WebAssembly; liegt mit numpy in `docs/pyodide/`,
es wird nichts von fremden Servern geladen). Mikrofon und Lautsprecher des Geräts ersetzen die
WAV-Dateien. Lokal ausprobieren: `python3 -m http.server -d docs`, dann `http://localhost:8000`
öffnen. Das Mikrofon gibt der Browser nur über HTTPS oder localhost frei.

| Datei | Aufgabe |
|---|---|
| `docs/station.py` | der Ablauf: Blöcke im laufenden Audio finden, quittieren, nachsenden, Sendekonto, Kanalzugriff |
| `docs/kurier.py` | Kopie der Referenz (nach jeder Änderung: `cp kurier.py docs/`; `test_station.py` prüft das) |
| `docs/worker.js` | startet Python im Hintergrund, reicht Audio hinein und Ereignisse heraus |
| `docs/app.js`, `index.html`, `aufnahme.js` | Bedienung, Mikrofon, Lautsprecher, Foto verkleinern |
| `docs/sw.js`, `manifest.webmanifest`, `icon-*.png` | Programm: Offline-Speicher, Name und Symbol für die Installation |

Die Website ist zugleich das Programm für alle Plattformen: Einmal mit Netz geöffnet, legt sie
alle Dateien im Gerät ab und startet danach ohne Netz und ohne Server. Installiert (Android:
Chrome-Menü „App installieren“; iPhone/iPad: Safari, Teilen, „Zum Home-Bildschirm“; Windows,
Linux, macOS: Installieren-Symbol in Chrome oder Edge, in Safari „Zum Dock hinzufügen“) hat sie
ein eigenes Symbol und ein eigenes Fenster. Die Anleitung steht auch auf der Seite. Eine neue
Fassung holt sich das Programm beim nächsten Start mit Netz; dafür muss `docs/sw.js` zum Ordner
passen. `python3 test_station.py sw` trägt Dateiliste und Version ein, ohne `sw` prüft der Test sie.

Was die Station von selbst tut:

- Sie hört dauernd auf alle vier Stufen und zeigt jede vollständige Nachricht, auch fremde (Mithörer).
- Ist eine Nachricht an das eigene Rufzeichen gerichtet, quittiert sie 1 s nach dem Ende der
  Sendung. Das Ende erkennt sie daran, dass am erwarteten Beginn des nächsten Blocks keine
  Sync-Folge mehr steht.
- Kommt auf eine eigene Nachricht eine Quittung mit fehlenden Blöcken, sendet sie genau diese
  1 s später nach. Bleibt die Quittung aus, meldet sie das und bietet „Noch einmal senden“ an.
- Eine neue Nachricht geht erst raus, wenn der Kanal 3 s plus Zufall (0 bis 4 s) frei war und
  keine fremde Nachricht mehr offen ist (Kanalzugriff, Regeln 2 und 3).
- Das Sendekonto gilt über alle Sendungen der Sitzung, auch über Quittungen.
- Zwischen zwei Abschnitten derselben Nachricht hört sie mindestens 5 s. Das Sendekonto allein
  würde manchmal nur 1 bis 4 s verlangen; in dieser Lücke hätte die Zwischenquittung (2,6 s
  nach 1 s Umschaltzeit) keinen Platz. Diese Regel ist neu und gehört zum Ablauf.

Grenzen der Website:

- „Kanal belegt“ erkennt sie nur an KURIER-Blöcken, nicht am Pegel. Sprache oder andere
  Betriebsarten auf dem Kanal sieht sie nicht: vor dem Senden selbst hinhören.
- Fotos verkleinert der Browser, und Browser schreiben kein AVIF. Es wird WebP (Chrome,
  Firefox) oder JPEG (Safari), bei 4,5 kB also etwa 384 Pixel Kante statt 512. Das Fotoprofil
  oben (AVIF) erreicht nur `kurier.py foto`.
- Die Seite muss im Vordergrund bleiben; im Hintergrund halten Telefone das Mikrofon an.
- Das erste Laden braucht Netz und holt etwa 16 MB. Löscht der Browser seine Website-Daten
  (iOS tut das bei lange nicht genutzten, nicht installierten Seiten), muss neu geladen werden.
- Geprüft ist sie in Chromium mit einer Aufnahme als Mikrofon, auch nach abgeschaltetem Server
  (Neustart und Senden ohne Netz). Nicht geprüft: Funkgeräte, ein Telefon, Safari, Firefox und
  die Installation selbst.

Tests: `python3 kurier.py test` (Modem) und `python3 test_station.py` (drei Stationen an einer
simulierten Strecke: Foto mit Aussetzer, Mithörer, CQ, lange Sendung mit wartender dritter
Station, Stufe 1, Abtastraten 44,1 und 48 kHz).

## Hörproben

Im Ordner `hoerproben/`, erzeugt und geprüft von `hoerproben/beispiel.py`:

- `kurier_hoerprobe_beispiel.wav` (32 s): User 1 sendet User 2 das Standardfoto (4,3 kB,
  14 Blöcke, Stufe 3), aufgenommen von einem Mithörer hinter einer simulierten FM-Strecke
  (15 dB). 20 s Sendung mit einem eingebauten Aussetzer von 0,7 s in Block 7, eine Sekunde
  später die Quittung von User 2 („bis Block 13 da, Block 7 fehlt“, ein Vierklang), dann
  die Nachsendung von Block 7 (1,7 s) und die Quittung „vollständig“. Der Referenzempfänger
  liest aus genau dieser Aufnahme das Foto bitgleich und beide Quittungen.
- `kurier_hoerprobe_sendepause.wav` (121 s): dasselbe Foto in Stufe 2, sauberes
  Sendesignal. Das Sendekonto teilt: 27 s senden (Blöcke 0 bis 11), 15 s hören, 27 s senden
  (Blöcke 12 bis 23), 25 s hören, 25 s senden (Blöcke 24 bis 34). Das große Foto in Stufe 3
  taugt dafür nicht mehr: Es hört nur noch 0,8 s.

## Nicht enthalten

- Eigene Apps aus den App-Läden (Android, iOS) und Betrieb im Hintergrund: Das Programm ist
  die installierte Website und arbeitet nur, solange sein Fenster offen und vorn ist.
- Die automatische Wahl der Stufe nach Signalqualität und das automatische Wiederholen ohne
  Quittung. Belegt-Erkennung am Pegel (fremde Signale auf dem Kanal).
- Sendekonto über mehrere Dateien: Die Kommandozeile beginnt jede Datei mit vollem Guthaben
  und kann nicht verhindern, dass zwei Dateien direkt nacheinander abgespielt werden.
- Vorwärtskorrektur über Blöcke hinweg (Zusatzblöcke, damit Mithörer ohne Rückkanal einzelne
  Verluste verkraften). Bewusst zurückgestellt: Es zählt, dass der Adressat alles hat.
- KISS-/AX.25-Schnittstelle für vorhandene Programme (Winlink/Pat, APRS-Apps).
- Modulation mit Pilottönen oder Phasenvergleich zwischen Nachbarträgern für Stufe 3 und 4:
  liefe auch auf SSB in schneller Bewegung, braucht aber Kanalschätzung und deutlich mehr
  Code. Nicht gemessen.
