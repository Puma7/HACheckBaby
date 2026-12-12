# Vergleich der Firmware-Schätzer am Rechner

[English](README.md) · [Separate Offline-Studie](../README.de.md)

[benchmark.cpp](benchmark.cpp) speist künstliche Distanz- und Phasenpakete mit gültiger Prüfsumme in den [Parser und die Signalverarbeitung der Firmware](../../esphome/components/checkbaby_mr60bha2/mr60bha2_dsp.h) am PC ein. Erst wenn die Firmware die Phase akzeptiert, startet der [Diagnosevergleich](../../esphome/components/checkbaby_mr60bha2/research.h). Es gibt keine Aufnahmen von Menschen, Geräteverbindungen oder Alarmentscheidungen.

## Im Hauptverzeichnis ausführen

Benötigt werden Python ab 3.10 und ein C++17-Compiler. Das Skript nutzt die Python-Standardbibliothek und baut das Programm in einem temporären Verzeichnis. Über `CXX` lässt sich die ausführbare Datei des Compilers wählen. Unter Linux ist `g++` voreingestellt. Unter Windows verwendet das Skript `clang++` mit LLD in einer Entwicklerkonsole mit MSVC und Windows SDK.

~~~sh
python research/embedded/run.py
python research/embedded/run.py --out embedded-windows.csv
~~~

Der optionale Export erwartet einen neuen Dateinamen. Er enthält auch verworfene Fenster, Status, Anzahl der Rechenschritte, vorgegebene Raten in der Mitte und am Ende sowie Schätzwerte in Schwingungen/min. Fehlende Werte sind als `nan` markiert.

## Vergleichsgrundlage

Jedes Szenario verwendet dieselben 240 deterministischen Startwerte bei 10 und 25 Hz. Zwölf Sekunden bei 10 Hz liefern 121 Werte. Bei 25 Hz bleiben die letzten 256 im Ringpuffer und decken etwa 10,2 Sekunden ab. `centre` bezeichnet die zeitliche Mitte der behaltenen physikalischen Messpunkte. Eine Distanz von 70 cm und ein Sinus mit 0,32 rad Amplitude und 27–76 Schwingungen/min in der Fenstermitte modellieren eine einzelne Quelle.

- **clean** kommt ohne zusätzliches Rauschen aus. **jitter** ergänzt Schwankungen der Empfangszeiten bis zu 8 % eines Abtastintervalls, Rauschen, Drift und einen 2,15-Hz-Ton.
- **neighbor** ergänzt das Jitter-Szenario um einen zweiten Ton 0,101 Hz oberhalb der Zielfrequenz.
- **rising** und **falling** erweitern das Jitter-Szenario um eine lineare Änderung von ±1 Schwingung/min pro Sekunde.

A nutzt das Hann/Goertzel-Raster von 0,02 Hz und B die parabolische Verfeinerung des Maximums. C und D passen einen Sinus mit Offset und linearem Trend an die Empfangszeitpunkte an. C gewichtet gleichmäßig und D mit einem Hann-Fenster. E passt beide Hälften mit Hann-Gewichten an und schreibt den Verlauf bis zum letzten Messpunkt fort. Die Standardwerte sind 12 s, ±0,02 Hz für C/D, ±0,085 Hz für E und mindestens 0,5 erklärter Energieanteil. A–D beschreiben primär das Fenster. E zielt auf dessen Ende.

## Ergebnisse am Rechner

Windows, Clang 21.1.6, Python 3.12.6. MAE bezeichnet den mittleren absoluten Fehler in Schwingungen/min für die ausgegebenen Werte. P95 nutzt das Nearest-Rank-Verfahren. Der gemeinsame MAE vergleicht Endwertfehler auf den 2.321 Fenstern mit Ausgaben aller Methoden. Die letzte Spalte vergleicht akzeptierte Werte mit einer separaten ternären Suche derselben Zielfunktion in doppelter Genauigkeit über 16 Iterationen.

| Methode | Werte / 2.400 | MAE Mitte | MAE Ende | P95 Ende | Gemeinsamer MAE Ende | Max. Suchdifferenz |
|---|---:|---:|---:|---:|---:|---:|
| A | 2.391 | 0,419 | 2,513 | 6,286 | 2,542 | — |
| B | 2.391 | 0,188 | 2,395 | 6,025 | 2,434 | — |
| C | 2.321 | 0,091 | 2,351 | 6,046 | 2,351 | 0,00426 |
| D | 2.391 | 0,187 | 2,394 | 6,023 | 2,433 | 0,00209 |
| E | 2.387 | 2,760 | 0,580 | 3,714 | 0,547 | 0,09039 |

E profitiert von den bewusst linearen Rampen. Beim Nachbarton lag sein größter Endwertfehler bei **5,69 Schwingungen/min**. C lieferte in 74 der 480 Nachbartonfälle keinen Wert. Geringe Fehler können durch diese Auswahl entstehen. Das Skript prüft den Aufwand (≤168 Schritte) und die Suchdifferenzen (≤0,02 bei C/D und ≤0,15 bei E) auf diesen Testdaten. Die Grenzen dienen der Softwareprüfung. Rundungen verschiedener Compiler können Grenzfälle beeinflussen.

Alle Fenster enthalten ein Ziel. Dieser Versuch kann weder Fehlmeldungen bei fehlendem Ziel messen noch die Ursache einer Bewegung bestimmen, einen Atembewegungshinweis validieren oder Laufzeiten auf dem ESP32-C6 belegen. Laufzeiten auf dem Gerät, UART-Verzögerungen, unabhängige Referenzen und gezielte Störeinflüsse erfordern eigene Versuche.

