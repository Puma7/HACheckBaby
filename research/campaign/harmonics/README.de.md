# Lässt sich ein zweiter Oszillator von einer Harmonischen unterscheiden?

[English](README.md) · [Vollständige Ergebnisse](aggregate.csv)

**Auch ein eigener Kanal kann eine Kopie der Harmonischen des Grundsignals enthalten.** Ohne zweiten Oszillator, aber mit bewusst eingekoppelten 0,06 rad dieser Störung gab die Firmware in 96 von 96 Fenstern eine zweite Frequenz aus. Bei beiden passenden Kontrollen ohne Einkopplung waren es jeweils 0 von 96. Der Versuch zeigt einen möglichen Schätzfehler. Wie häufig Übersprechen an einem realen Modul auftritt, bleibt offen.

## Nachrechnen

Im Stammverzeichnis des Repositorys mit Python ab 3.10 und einem C++17-Compiler im PATH einen der folgenden Befehle ausführen. Standard ist g++ unter Linux oder clang++ mit LLD in einer Windows-Entwicklerkonsole. Über `CXX` lässt sich ein anderer Compiler auswählen.

```sh
python research/campaign/harmonics/run.py --quick
python research/campaign/harmonics/run.py
python research/campaign/harmonics/run.py --out results.csv
```

Nur `--out` speichert eine Datei dauerhaft. Ein temporäres Programm übergibt Distanz- und Phasenpakete mit Prüfsummen an den [C++-Prozessor](../../../esphome/components/checkbaby_mr60bha2/mr60bha2_dsp.h) des Projekts. Jedes Fenster beginnt mit einer neuen Instanz im Standardprofil. Geprüft werden Paketzähler, Anwesenheit, Status, Summen, Toleranzgrenzen sowie Positiv- und Negativkontrollen. Der Kurzlauf umfasst 954 Fenster mit einer Mittenfrequenz und den Phasenindizes 0 und 4. Der vollständige Lauf umfasst 7.590 Fenster in 480 Gruppen. Die beiliegende CSV entstand mit Clang 21.1.6 unter Windows. Gleitkommaergebnisse können je nach Build variieren.

## Eingespeiste Signale

Jedes 12-s-Fenster enthält 121 oder 241 gleichmäßig verteilte Abtastwerte bei 10 oder 20 Hz. Die Entfernung beträgt konstant 70 cm. Die Gesamtphase enthält bis zu drei Sinustöne. Der eigene Atemphasenkanal bleibt null.

| Komponente | Frequenz | Spitzenamplitude |
|---|---|---|
| Grundton | Mittenfrequenz geteilt durch Ordnung 2, 3 oder 4 | 0,50 rad |
| Harmonische | Mittenfrequenz 2,16 oder 2,52 Hz | 0 oder 0,10 rad |
| Zweitton | Mittenfrequenz plus −180, −50, 0, +50 oder +180 mHz | 0, 0,01, 0,04 oder 0,14 rad |

Die Prozentwerte der CSV beziehen sich auf 0,50 rad. Für Index `j = 0…7` beginnt der Grundton bei `0,31 j` rad. Die Harmonische beginnt bei dieser Phase mal ihrer Ordnung. Der Zweitton addiert zur Phase der Harmonischen `0,43 + 2π j / 8` rad. Jede reguläre Gruppe enthält zwei Mittenfrequenzen und acht Phasenpaare. Sechs einzelne Kontrollfenster der Ordnung null prüfen konstante Eingabe und einen isolierten Zweitton. Alle sechs wurden verworfen.

Bei `mixed` bleibt der Herzphasenkanal null. Bei `separate` enthält er den Zweitton und eine kleine Schwingung von 3,91 Hz und 0,006 rad. Sie hält den Kanal auch ohne Zweitton aktiv. Bei `leaky` kommen 60 % der Amplitude der Harmonischen auf diesem Kanal hinzu. Diese Variante läuft nur mit vorhandener Harmonischer.

## Vergleich unter gleichen Bedingungen

Die CSV nach `harmonic_pct = 20`, `secondary_pct > 0` und `delta_mhz ≠ 0` filtern. Jeder Pfad umfasst dann genau 1.152 Fenster. Als Treffer zählt eine Frequenzabweichung bis 20 mHz mit 0,01 mHz zusätzlichem Spielraum für die Rundung des float32-Frequenzrasters. Eine passende Frequenz allein belegt keine Signalquelle.

| Pfad | Treffer | Zurückgehalten | Falsch nahe der Harmonischen | Sonstige Fehler |
|---|---:|---:|---:|---:|
| Gemischt | 256 | 896 | 0 | 0 |
| Separat | 768 | 384 | 0 | 0 |
| Mit Übersprechen | 456 | 35 | 660 | 1 |

Bei Übersprechen meldete der Prozessor für alle 384 schwächsten Zweittöne die Harmonische. Bei 0,04 rad traf er 72-mal, hielt 35 Ausgaben zurück und lieferte 277 falsche Frequenzen. Bei 0,14 rad traf er in allen 384 Fällen. Ohne Harmonische in der Gesamtphase stieg die Trefferzahl im gemischten Pfad in den entsprechenden 1.152 Fenstern von 256 auf 384. Die Zahlen stammen aus einem vorgegebenen Raster künstlicher Oszillatoren ohne Messdaten von Menschen oder Referenzhardware.

Die fünf Ergebnisklassen für den Zweitton schließen sich gegenseitig aus. `withheld` bedeutet keine Ausgabe, `hit` einen Treffer und `coincident` eine passende Frequenz bei Abstand null mit unklarer Herkunft. `harmonic_false` und `other_false` zählen falsche Frequenzen nahe der Harmonischen beziehungsweise anderswo. Bei Negativkontrollen ist jede Zweittonausgabe falsch. Ablehnungen und Fehlfrequenzen des Grundtons werden separat gezählt. In allen 7.584 Fenstern mit Grundton stimmte seine Frequenz. Die Konsolensummen schließen Ordnung null aus und fassen unterschiedliche Bedingungen zusammen. Für Vergleiche die CSV wie oben filtern.

## Abwägung im Offline-Versuch

Die Spalten `veto_*` zählen Teilmengen der Ausgaben, die ein hypothetischer Filter verwerfen würde. Er unterdrückt eine gemeldete Zweitfrequenz im Abstand bis 1/12 Hz vom nächstgelegenen ganzzahligen Vielfachen von `breath_fine_hz` ab Faktor 2. Der Filter kennt weder die eingespeisten Sollwerte noch die intern verfeinerte Zweitfrequenz. Die Firmware bleibt unverändert.

Im Vergleich mit Übersprechen entfielen so 661 falsche Frequenzen **und 264 von 456 Treffern**. Im sauberen separaten Kanal entfielen 384 von 768 Treffern ohne einen einzigen korrigierten Fehler. Vor einer Änderung der Freigaberegel sollte ein Prüfstand mit zwei steuerbaren Bewegungsquellen und synchroner Referenz Kopplung und Frequenzabstand unabhängig variieren. Der Versuch kann weder physiologische Messungen noch die Alarmfunktion validieren.
