# UART-Abfragen und Zeitgrenzen im Labormodus

[English](README.md) · [Ergebnisse](aggregate.csv) · [Laborsteuerung](../../../docs/development/radar-lab.de.md) · [Prüfprotokoll](../../../docs/development/radar-validation.de.md)

**Während einer neuen Berechnung kann der vorherige Lab Record sichtbar bleiben.** Ordne die Daten über die ID im jeweiligen Datensatz zu. Im Versuch blieb die alte ID bis zu 3.000 ms lang sichtbar, gemessen an den Aufrufzeiten. Jeder neu veröffentlichte Datensatz passte zum aktuellen Heartbeat, zum letzten einbezogenen Abtastzeitpunkt und zum Live-Wert A.

## Versuch wiederholen

Starte im Projektverzeichnis mit Python 3 und einem C++17-Compiler. Unter Linux verwendet das Skript standardmäßig g++, unter Windows clang++. Über `CXX` kannst du einen anderen Compiler wählen. Der Build ist temporär. Nur `--out` speichert eine Datei dauerhaft und benötigt einen neuen Pfad.

```sh
python research/campaign/timing/run.py --quick
python research/campaign/timing/run.py
python research/campaign/timing/run.py --out timing-local.csv
```

[Das Testprogramm](timing.cpp) verbindet den [Originaladapter](../../../esphome/components/checkbaby_mr60bha2/checkbaby_mr60bha2.cpp) mit den simulierten ESPHome-Schnittstellen des Adaptertests und einer [synthetischen Uhr](clock/esphome/core/hal.h). Zwei Instanzen erhalten dieselben UART-Bytes samt Prüfsummen zu identischen Aufrufzeiten. Eine bleibt auf Off, die andere nutzt A oder All. Jeder 40-s-Lauf startet mit leerem Puffer und simuliert eine sinusförmige Phase mit 0,707 Hz bei 70 cm Abstand. Nach jedem Durchlauf prüft der Test Live-Werte, Verfügbarkeit, Anzahl der Veröffentlichungen und verworfene Daten. Bei Abweichungen oder falscher Zuordnung bricht er ab. Das gilt auch, wenn nach verworfenen Daten, gleichzeitigen Phasentelegrammen oder über 300 ms ohne neue Messpunkte Laborwerte stehen bleiben.

## Versuchsplan

- 10 oder 25 Messpunkte/s, Veröffentlichungsintervall 500, 2.000 oder 3.000 ms, A oder All und ein simulierter Zeitverbrauch von 0 oder 400 µs je `micros()`-Aufruf. Das belastet das Zeitbudget von 1,5 ms. Der nächste Aufrufzeitpunkt ist für beide Instanzen vorgegeben. Der Kurztest prüft All mit 10 Hz / 500 ms / 400 µs und 25 Hz / 2.000 ms / 0 µs in allen Szenarien.
- `steady` ruft den Adapter alle 10 ms auf. `jitter` variiert reproduzierbar zwischen 6 und 24 ms. `service40` und `sample_only` rufen ihn alle 40 ms beziehungsweise einmal je Messpunkt auf. `batch200` liefert die Daten gebündelt alle 200 ms.
- Die übrigen Fälle variieren den 10-ms-Grundtakt oder die Eingabe gezielt. Bei 22,4 s setzen `gap249/250/500` den Abstand zum nächsten Aufruf auf die angegebene Millisekundenzahl. `rx895/896` legen um 22,41 s so viele Nullbytes in den 1.024-Byte-Puffer. `silence` unterdrückt die Eingabe nach 22,4 s bis 25 s. `ms_wrap` und `us_wrap` beginnen kurz vor dem 32-Bit-Überlauf und lösen eine zusätzliche Veröffentlichung beim Start aus.

## Ergebnisse auf dem Entwicklungsrechner

Clang 21.1.6, Python 3.12.6, Windows. Alle 1.062.960 paarweisen Vergleiche stimmten überein. Von 11.696 Veröffentlichungen je Seite meldeten 8.892 periodische Bewegung. Bei Bündelung alle 200 ms meldete der Adapter nie periodische Bewegung. Abstände von 250 und 500 ms sowie 896 gepufferte Bytes führten zum Verwerfen von UART-Daten. Ein Abstand von 249 ms störte die Abtastung bereits ohne diesen Zählereintrag.

| Modus | Intervall (ms) | Gestartet | Datensätze | Frist verpasst | Abgebrochen | Am Ende offen |
|---|---:|---:|---:|---:|---:|---:|
| A | Alle Intervalle | 4.446 | 4.380 | 0 | 0 | 66 |
| All | 500 | 3.098 | 1.892 | 1.160 | 5 | 41 |
| All | 2.000 | 812 | 712 | 51 | 9 | 40 |
| All | 3.000 | 536 | 500 | 30 | 0 | 6 |

**Korrektur in Alpha 6.** Im Modus All mit 500 ms Veröffentlichungsintervall und 400 µs je Uhrabfrage blieb bei 22.400 ms Arbeit für den Termin 22.500 ms offen. Die nächste Bedienung nach 250 bzw. 500 ms war zu spät. Bei 10 und 25 Hz zählen diese vier UART-Verwerfungen jetzt als verpasste Fristen statt als vorzeitige Abbrüche. Der Test prüft die Fälligkeit vor jedem Verwerfen unabhängig anhand der Aufrufzeiten. Verglichen mit [Alpha 5](https://github.com/Puma7/HACheckBaby/blob/f3fe00706e8aa1a2496850d7a47e540a10ff2cf2/research/campaign/timing/aggregate.csv) blieben alle anderen Spalten und die übrigen 308 Zeilen gleich. Die 500 ms sind ein Belastungstest. Die USB-Prüffassung veröffentlicht regulär alle zwei Sekunden.

Bei 25 Hz, 2.000 ms, All und 400 µs schloss der Adapter im 10-ms-Takt 17 von 18 Berechnungen ab. Eine blieb offen. Bei Aufrufen nur zum Dateneingang verpassten 17 die Frist und eine blieb offen.

Die CSV zählt ab Start. `batches` zählt Aufrufe mit mehreren Messpunkten. `retained` zählt neue Live-Meldungen mit noch sichtbarem altem Datensatz. `max_retained_ms` nutzt die Aufrufgrenzen. Für fertige Datensätze misst `p95_delay_ms` das 95. Perzentil nach der Nearest-Rank-Methode vom Beginn des Live-Aufrufs bis zum simulierten Abschluss. `max_age_ms` beginnt beim letzten einbezogenen UART-Empfangszeitpunkt. Ohne fertigen Datensatz stehen beide auf null. `max_periodic_gap_ms` bezieht die Grenzen der 40 s ein.

Feste Zeitpläne erfassen keine reale Prozessorkonkurrenz, Treiberverluste, WLAN-Effekte oder Home-Assistant-Latenzen. Der Versuch belegt weder Geräteleistung noch Sicherheit. Verwende für Prüfstandstests eine unabhängige mechanische Referenz fern von Kindern.
