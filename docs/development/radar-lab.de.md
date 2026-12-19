# Sieben Verfahren am selben Radarsignal vergleichen

[English](radar-lab.md) · [Installation und OTA](ota-and-runtime.de.md) · [Abnahmeprotokoll](radar-validation.de.md) · [Simulation der Firmware](../../research/embedded/README.de.md) · [14 Offline-Verfahren](../../research/README.de.md)

**Controller 0.1.0-alpha.6 für den Prüfstand.** Nutze einen mechanischen Bewegungssimulator mit unabhängiger Referenz, fern von Kindern. Trenne dieses Gerät von aktiven Alarmen. Eine gemeinsam erkannte Schwingung kann von einer ganz anderen Quelle kommen. Weder ein Wert noch ein fehlender Wert erlaubt eine Aussage zur Sicherheit eines Kindes.

[Fristentest mit Alpha 3 bis 5](../../research/campaign/deadlines/README.de.md). Am Prüfstand mit R2 beginnen. R4 erst nach dem Vergleich der Laufzeiten zuschalten. Der neue Host-Messwert für den adaptiven Arbeitsspeicher beträgt 6.984 Byte.

## Entscheidung für den Prüfstand

**R4** ist der Kandidat für schnelle Frequenzwechsel. **R2** ist der einfachere adaptive Vergleich. A bleibt im normalen Signalpfad und E ist der gemeinsame Vergleich für die Schätzung am Fensterende. R3 steckt als Rückfallstufe in R4. R5 bleibt wegen der [Fehler bei zwei Quellen](../../research/campaign/r5/README.de.md) und verlorener Treffer offline. [USB-Vorbereitung und Prüfablauf](../../esphome/BENCH.de.md).

Im Menü **Lab Algorithms** wählt **R2** die Kombination A, E, R2 (Maske 49). **R4** aktiviert A, E, R2 und R4 (113). **All** bleibt für ältere Protokolle A–E. Die adaptiven Modi erfordern freigegebene Gesamtphase und das Frequenzband I. Im Erwachsenenprofil oder bei Wahl des anderen Kanals bleibt der Datensatz auf `waiting`. **Custom** oder ein geänderter Einzelschalter übernimmt nur A–E. Die Algorithmen verändern weder den normalen Messwert noch Alarmregeln.

R2 prüft die jüngste Auslenkung und kombiniert Nulldurchgänge mit der Phasensteigung. Bei unzureichender Übereinstimmung kann E einspringen. R3 prüft eine Änderung der Frequenz ohne Phasensprung. R4 vergleicht diese Erklärung mit einem Phasenversatz, einer kurzen Rampe und bei hohem Restfehler einer Mischung. Ohne R2-Ausgabe gibt es keine R4-Ausgabe. Unter sieben Sekunden übernimmt R4 R2. Identische Zahlen sind daher keine unabhängige Bestätigung.

## Modellabgleich

`python research/campaign/bench_parity.py` vergleicht den C++-Adapter über simuliertes UART mit der Python-Kette auf 32 neuen Startwerten (31000–31031), 10 und 25 Hz und 18 Szenarien einschließlich Sprüngen, Stillstand, Störquellen und Kombinationen. Von 8.064 Terminen in 1.152 Verläufen lieferten 5.659 gepaarte Datensätze und 2.405 blieben in beiden Modi auf `waiting`. R2 lieferte 5.393 Werte, R4 5.348. Keine unterschiedliche Entscheidung über Ausgabe oder Enthaltung. Maximale Abweichung unter 0,000502 Zyklen/min bei 0,002 Toleranz. Der Abgleich verwendet dieselbe zugelassene Zeitspanne und den auf drei Stellen ausgegebenen E-Wert. Zusätzliche Schleifendurchläufe bei stehender Uhr erlauben keine Aussage zur Rechenzeit auf dem C6. Alpha 3 belegte für den adaptiven Arbeitsspeicher auf dem Rechner 6.864 Byte. Die Zuordnung zu einer Quelle bleibt ungeklärt.

## Ohne erneutes Flashen umschalten

1. Installiere [YAML und Komponente](../../esphome/README.de.md) aus demselben Commit auf dem XIAO. Prüfe in Home Assistant unter **Einstellungen → Geräte & Dienste → ESPHome** am Gerät **Controller Firmware**. **Radar Firmware** bezeichnet das separate Modul.
2. Beginne mit **Lab Algorithms → Off**. Protokolliere Profil, Kalibrierung, Quelle, Qualität, Zeit, UART-Fehler, maximale Schleifenpause und freien Stack unter WLAN-Last. Die normale Auswertung läuft immer. Die Lab-Entitäten gehören in keine CheckBaby-Eingabefelder oder Alarmregeln.
3. Wähle **All**. Die Auswahl **A** bis **E** beschränkt die Ausgaben auf ein Verfahren. Ändere einzelne Schalter **Lab … Enabled**, um beliebige Kombinationen zu bilden. **Custom** übernimmt die bisherige Auswahl. Von **Off** aus ist sie leer, bis ein Schalter aktiv ist. Der letzte ausgeschaltete Schalter setzt den Modus auf **Off**.
4. Lies die wirksamen Werte nach dem nächsten Aktualisierungsintervall ab. Eine Änderung verwirft laufende Berechnungen und alte Ergebnisse. Ein reiner Laborwechsel erhält den gemeinsamen Datenpuffer. Warte für einen neuen Versuch mindestens ein vollständiges Fenster mit stabilen Bedingungen ab. Nach Neustart oder OTA ist das Labor aus, Standardparameter und die YAML-Kalibrierung gelten wieder.
5. Exportiere **Lab Record** lokal, wenn du Verfahren paaren willst. Vergleiche Zeitfenster derselben Referenzbewegung. Die übrigen Sensoren erreichen HA einzeln. Eine neue Methode, die noch nicht eingebaut ist, braucht ein Firmware-Update.

## Was wird geschätzt?

Nur eine aktuell als periodisch eingeordnete Phase mit eindeutiger Belegung und ohne grobe Bewegung startet einen Vergleich. Rohwerte des Moduls genügen dafür nicht. Alle Varianten hängen von derselben vorangehenden Auswahl von Kanal und Frequenz ab. Die Schätzung betrifft Bewegung in Zyklen/min. Keine Variante liefert einen experimentellen Puls an HA.

| Wahl | Berechnung | Grenze |
| --- | --- | --- |
| A | Referenz aus Hann-Fenster und Goertzel-Suche auf einem Raster von 0,02 Hz | Rasterabstand 1,2/min, keine Genauigkeitsgarantie |
| B | Parabel durch den Spitzenwert und seine Nachbarn aus A | Ein zweiter Ton kann das Maximum verschieben |
| C | Sinus, Kosinus, Offset und linearen Trend gemeinsam an den UART-Empfangszeiten schätzen | Gleiche Gewichte, störanfällig an den Rändern |
| D | Modell C mit zeitbezogenen Hann-Gewichten | Randwerte zählen weniger, schnelle Änderungen kommen später an |
| E | Zwei getrennte Hann-Anpassungen, lineare Fortschreibung vom Mittelpunkt der zweiten Hälfte bis zur letzten Probe | Zielt auf das Fensterende. Ein Nachbarton kann eine falsche Steigung erzeugen |

A und B nutzen das reguläre Fenster. Für C bis E lässt sich der jüngste Ausschnitt wählen. Bei 25 Hz begrenzen 256 Ringplätze die Spanne auf ungefähr 10,2 s. Die Zeitstempel markieren den Empfang im Controller. Das genaue Aufnahmeintervall im Modul ist unbekannt. Das Labor prüft keine unabhängige Zielidentität und kann Fehler vor der Abtastung nicht rückgängig machen.

| Einstellung | Bereich | Startwert | Wirkung auf C bis E |
| --- | --- | --- | --- |
| Lab Fit Window | 6–12 s | 12 s | Maximale Länge des jüngsten Ausschnitts |
| Lab Search Radius | 0,01–0,04 Hz | 0,02 Hz | Radius um A, für E je Hälfte das 4,25-Fache bis höchstens 0,12 Hz |
| Lab Minimum Fit | 0,25–0,95 | 0,50 | Mindestanteil erklärter Energie nach Abzug des Trends, bei E der schlechtere Teilwert |

Der Controller rundet Eingaben im gültigen Bereich auf Schritte von 0,5 s, 0,005 Hz und 0,05. Er verwirft ungültige Eingaben. Das Protokoll enthält die tatsächlich verwendeten Parameter.

Ein hoher Fit ist keine Wahrscheinlichkeit einer korrekten Zuordnung. Kurze Fenster, zu wenige Perioden oder ein unzureichend bestimmtes Maximum können eine Ausgabe verhindern. Ergebnisse mit kleinerem Fehler bei deutlich mehr Ausfällen sind nicht automatisch besser.

## Messprotokoll

Exportiere den Verlauf von **Lab Record** als CSV einer einzelnen Entität. Starte im Projektordner `python research/records.py messung.csv`. Die [lokale Auswertung](../../research/README.de.md) trennt Parametergruppen und vergleicht gepaarte Werte mit A. Für die absolute Genauigkeit brauchst du zusätzlich eine unabhängige Referenz.

**Lab Record** enthält `off`, `waiting` oder einen Datensatz. Bei einem Formatfehler steht dort `invalid`. Die 19 Felder sind durch Kommas getrennt, Dezimaltrennzeichen ist der Punkt.

~~~text
v1,id,end_s,profile,mask,window_s,radius_hz,min_fit,n,span_s,A,B,C,D,E,fit_C,fit_D,fit_E,cost_us
v2,id,end_s,profile,mask,window_s,radius_hz,min_fit,n,span_s,A,B,C,D,E,fit_C,fit_D,fit_E,cost_us,R2,R4,controller_ms,published_ms
~~~

- **Lab Tick** enthält bei aktivem Labor `t1,id,controller_ms` auch ohne fertigen Datensatz. Bei v2 stehen Bit 32 für R2 und 64 für R4. Die letzten Felder markieren Start der Auswertung und Erstellung des Datensatzes in Millisekunden auf derselben Controlleruhr. Sie messen keinen HA-Empfang.
- `id` gehört zum Heartbeat bei Beginn der Auswertung und läuft nach 999999 auf 0 zurück. `end_s` ist die Zeit der letzten Probe seit Start der Controller-Uhr. Trenne Sitzungen nach Neustart, behalte zusätzlich den HA-Zeitstempel und synchronisiere die Referenz unabhängig.
- `profile` ist I oder A für den jeweiligen Suchbereich. Die Bits 1, 2, 4, 8, 16 der Maske stehen für A bis E. `n` und `span_s` beschreiben den für die Anpassungen verfügbaren Ausschnitt. `nan` bedeutet deaktiviert oder verworfen. Beachte die Maske.
- `cost_us` summiert die gemessene Rechenzeit für Kopie und Teilschritte ohne Wartezeit und HA-Übertragung. Der Controller bearbeitet zwischen UART-Abfragen bis zu acht Schritte mit begrenzter Arbeit. Nach 1,5 ms beginnt kein weiterer Schritt in diesem Durchlauf. Ein einzelner Schritt kann länger dauern.
- Bei verlorener Gültigkeit oder verpasster Frist wird die Vergleichsmessung verworfen. Der letzte abgeschlossene Datensatz kann während der nächsten Berechnung sichtbar bleiben. Paare nur über die gespeicherte ID. Ein Verlauf mit einzelnen Statuswechseln zählt weder alle ausgefallenen Fenster noch die Dauer von Ausfällen.

## Welche Entscheidung folgt aus dem Versuch?

Nimm auch den Fall auf, dass das Ziel zwischen zwei Meldungen verschwindet oder seine Position veraltet und die Phase weiterläuft. Sobald die Positionsgrundlage wegfällt, darf die Auswertung frühere Bewegung nicht auf ein zurückgekehrtes Ziel übertragen.

Wiederhole denselben Ablauf mit Labor aus, einzelnen Varianten und allen Varianten unter hoher WLAN-Last. Prüfe vorab festgelegte Zeitpunkte mit konstantem Signal, Rampen, abruptem Stopp, schwachem Restsignal, Fremdbewegung, leerem Aufbau und Verbindungsabbruch. Erfasse Abdeckung und Fehler gegenüber der unabhängigen Referenz, falsche Ausgaben ohne Ziel, Zeit bis zur Rücknahme, UART-Verwerfungen, verpasste Fristen, größte Rechenscheibe und kleinste Stackreserve. Brich bei Neustarts, Datenverlust, verzögerten regulären Meldungen oder instabilen Zeitstempeln ab. Veröffentliche keine personenbezogenen Daten.

Die reguläre Auswertung dieser Version prüft zusätzlich schwache kohärente Restsignale, die jüngste Amplitude und die Unterstützung eines Spektralmaximums auf den ursprünglichen Zeitpunkten. Im Mischkanal verwirft sie weitere mögliche Oberwellen als Pulskandidaten. Das kann häufiger zu fehlenden Werten führen. Diese Änderungen gelten auch bei **Off**. Für einen Vergleich mit der Vorgängerversion ist deren gesicherter Build oder ein separates Replay erforderlich. Eine Übernahme eines Versuchsverfahrens in die reguläre Auswertung erfordert eine gesonderte Prüfung.
