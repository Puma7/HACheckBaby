# Radarforschung R1 · 12. Dezember 2026

[Weiter zu R2](adaptive/README.de.md) · [R3 und Gegenproben](r3/README.de.md) · [R4 und fortlaufende Verläufe](r4/README.de.md) · [R5 und Wiederanlauf](r5/README.de.md) · Der gemeinsame Prüflauf umfasst 25 Tabellen.

[English](README.md) · [Versuchsplan](PLAN.de.md) · [Firmwarebasis](https://github.com/Puma7/HACheckBaby/tree/9f7e0dcf5fe85e91bef9a6ab0e73907ab740b7e5) · [Prüfsummen](reference.json)

**Die größte offene Frage ist die Herkunft der Schwingung.** Wurden identische Messpunkte einmal dem Ziel und einmal einer fremden Quelle zugeschrieben, meldeten alle lokal nachzentrierten Varianten bei der fremden Quelle 64/64 Werte je Bedingung. Ein anderer Frequenzschätzer allein kann diesen Unterschied nicht erkennen. Für den nächsten Prüfstand sind zwei unabhängig ansteuerbare Bewegungsquellen deshalb wichtiger als ein noch feineres Frequenzraster.

Alle Eingaben sind synthetisch. Es gab keine Versuche an Menschen und keine Messung der Zuverlässigkeit eines realen Geräts. Firmware, Home Assistant und Alarmregeln bleiben unverändert. Die Ergebnisse eignen sich weder zur Überwachung eines Kindes noch zur Beurteilung einer medizinischen Situation.

## Was haben die Gegenversuche gezeigt?

Bei den Endwertvergleichen zählt ein Treffer, wenn die geschätzte Frequenz am letzten Messpunkt höchstens ±2 Zyklen/min vom Soll abweicht. Auch ausgelassene Zielfenster bleiben im Nenner. Die Toleranz ist eine technische Konvention. Reihen haben verschiedene Szenarien und Startwerte. Nur gepaarte Vergleiche innerhalb derselben Reihe erlauben einen direkten Vergleich.

| Versuch und Daten | Beobachtung | Konsequenz für die nächste Prüfung |
| --- | --- | --- |
| [Reflexionen](physics/README.de.md) · [CSV](physics/results.csv) | Ein fester Reflektor mit relativer Amplitude 2 und 120° Versatz erzeugte bei beiden Differenzverfahren 32/32 Verdopplungen. Korrektur des Kreismittelpunkts half, meldete unter starkem Rauschen aber nur 8/32 Werte. | Verfügbarkeit komplexer I/Q-Daten am echten Modul klären. |
| [Übergänge](transitions/README.de.md) · [CSV](transitions/results.csv) | Ab vier Sekunden nach dem Stopp ergaben Störungen im Frequenzband 366/864 periodische Entscheidungen, außerhalb 0/864. | Stopps mit fortlaufender fremder Quelle prüfen. |
| [Übersprechen](harmonics/README.de.md) · [CSV](harmonics/aggregate.csv) | Ohne zweiten Oszillator gab es bei gezielter Kopplung 96/96 Zweitfrequenzen. Mit verstimmtem Zweitton hätte ein Filter 661 falsche Frequenzen und 264 von 456 Treffern entfernt. | Kopplung und Frequenzabstand getrennt variieren. |
| [Parameter](parameters/README.de.md) · [CSV](parameters/summary.csv) | Unter 27 Kombinationen stieg E bei 6 s und ±0,04 Hz gegenüber dem Standard von 268 auf 289 Treffer je 384 Fenster. Bei Teilauslöschung fiel E von 64 auf 38 Treffer je 64. | Zusätzliche Fälle mit Auslöschung zurückhalten, bevor Parameter gewählt werden. |
| [Endwert](endpoint/README.de.md) · [CSV](endpoint/results.csv) | E mit Fortschreibung traf 432/672, A mit Hann und Goertzel 348/672. Das quadratische Phasenmodell H traf bei Rampen 96/96, bei Umkehr 24/96. Alle neun Varianten verfehlten alle 96 Sprünge 0,4 s vor Schluss. | Zeit seit dem Wechsel separat auswerten. |
| [Zeitverhalten](timing/README.de.md) · [CSV](timing/aggregate.csv) | 1.062.960 Vergleiche der Live-Ausgaben mit und ohne Labor stimmten überein. Im simulierten Zeitplan verpasste All 1.241 Fristen, A keine. | Auf dem ESP32-C6 Laufzeit, UART-Abstände und Alter jedes Labordatensatzes anhand der ID messen. |
| [Stoppfilter](withdrawal/README.de.md) · [CSV](withdrawal/results.csv) | Ein 0,75-s-Filter senkte periodische Meldungen nach klarem Stopp von 149 auf 27 je 864 Entscheidungen. Nach Amplitudenabfall gingen 97/489 Treffer verloren. | Schwache fortlaufende Bewegung als Gegenprobe beibehalten. |
| [Lokale Zyklen](local_cycles/README.de.md) · [CSV](local_cycles/summary.csv) | Interpolierte Nulldurchgänge trafen 394/640, E 298/640. Bei Impulsen sank die Trefferzahl gegenüber E von 63 auf 48 je 64. | Die Annahme eines stabilen Nullpunkts gezielt brechen. |
| [Versatz und Drift](local_cycles/offset.py) · [CSV](local_cycles/offset.csv) | Mit neuen Startwerten trafen rohe Nulldurchgänge 385/640, bei +0,35 rad entfielen alle Ausgaben. Mittelwertabzug brachte 384 Treffer. Bei Drift schlug eine Gerade den Mittelwert mit 367 zu 329. | Drift mit Impulsen und Reflexionen kombinieren. |

Die ersten sechs Fragen standen im [Plan](PLAN.de.md). Stoppfilter, lokale Zyklen und die Wiederholung mit Versatz sind explorative Folgeversuche. Die neun Tabellen enthalten teils überlappende Gruppen und Summen. Ihre Zeilen sind keine unabhängigen Wiederholungen. Reproduktionsfälle stehen in [#25](https://github.com/Puma7/HACheckBaby/issues/25), [#34](https://github.com/Puma7/HACheckBaby/issues/34) und [#82](https://github.com/Puma7/HACheckBaby/issues/82).

## Wie lässt sich R1 nachrechnen?

Im Hauptverzeichnis mit Python, NumPy 2 und C++17 ausführen. Die Referenz entstand unter Windows mit Python 3.12.6, NumPy 2.2.0 und Clang 21.1.6 in einer Entwicklerkonsole mit MSVC, Windows SDK und LLD. Standard ist clang++ auf Windows und g++ auf Linux. Mit CXX lässt sich der Compiler auswählen.

~~~sh
python -m pip install "numpy==2.2.0"
python research/campaign/reproduce.py --quick
python research/campaign/reproduce.py --out replay-01
python research/campaign/reproduce.py --exact --out replay-02
~~~

Jeder Export benötigt ein neues Verzeichnis. Ohne `--out` bleiben die Dateien temporär. Der Kurzlauf prüft den Ablauf mit kleinen Eingaben. Der vollständige Lauf prüft Spalten und Gruppen, zählt abweichende Zeilen und fordert exakt gleiche Zähler für alle zusammengefassten Entscheidungen. Nur bei MAE, MAE-Differenzen und P95 sind absolute Abweichungen bis 0,001 Zyklen/min zulässig. Diese Grenze gilt für die numerische Reproduktion. `--exact` fordert zusätzlich übereinstimmende SHA-256-Prüfsummen nach Vereinheitlichung der Zeilenenden auf LF. Alle Modi prüfen die hinterlegten Tabellen gegen das Referenzmanifest.

Die [GitHub-Aktion](../../.github/workflows/ci.yml) speichert die Tabellen und `manifest.json` mit der Laufnummer als zeitlich begrenztes Artefakt. Dauerhaft bleiben die Referenztabellen, der Code und die Dokumentation im Git-Verlauf. Für neue Versuchsstände die Änderungen am Versuchsplan festhalten, in ein neues Verzeichnis rechnen, Abweichungen prüfen und Ergebnisse mit passendem Code und Manifest gemeinsam versionieren.

## Nächster Prüfstand

Zunächst einen einzelnen beweglichen Reflektor mit unabhängig aufgezeichnetem Weg und synchronen Zeitmarken verwenden. Dann die erste Quelle anhalten und eine zweite mit einstellbarem Abstand und eigener Frequenz weiterlaufen lassen. Ein unbewegter Reflektor, veränderte Winkel und definierte Datenpausen ergänzen den Versuch. Versorgung, Firmwareversion, Aufbau, UART-Empfangszeiten, verworfene Pakete, Labordaten-ID und Zeitstempel in Home Assistant gemeinsam protokollieren. Für jedes Verfahren Treffer, Auslassungen, falsche Zuordnungen und Dauer veralteter Werte auf denselben Aufzeichnungen auswerten.

[Bewegungsstörungen bei Radaraufnahmen](https://pmc.ncbi.nlm.nih.gov/articles/PMC8956695/) und [statische Beiträge im Radarsignal](https://pmc.ncbi.nlm.nih.gov/articles/PMC9781610/) motivieren die Versuche. Beide Arbeiten untersuchen andere Messaufbauten und validieren HACheckBaby nicht.

## Gesicherte Zwischenstände

[Versuchsplan](https://github.com/Puma7/HACheckBaby/commit/b99a7b98876f06e9112ab680a2c79a2b90950617) · [Reflexionen](https://github.com/Puma7/HACheckBaby/commit/f741ccf6093f1ea4c6370ae0f53d0bb5b336b4ef) · [Übergänge](https://github.com/Puma7/HACheckBaby/commit/45e2f198b0ab1510cbb5d78197ec8b7b5137592f) · [Parameter](https://github.com/Puma7/HACheckBaby/commit/80c7ee0661b547b1edb274a5612f92e3c7c71c51) · [Übersprechen](https://github.com/Puma7/HACheckBaby/commit/075239b532975a7a19f46034caf238c8432fc179) · [Zeitverhalten](https://github.com/Puma7/HACheckBaby/commit/e56a782217927caea584d120761e9d814a80ca3b) · [Endwertmodell fixiert](https://github.com/Puma7/HACheckBaby/commit/b9759482a77586ece77c5099197dcc01ee358c40) · [Endwertprüfung](https://github.com/Puma7/HACheckBaby/commit/e142753a2b78e9b67c5eb0576cb4932761c9ad4f) · [Stoppfilter](https://github.com/Puma7/HACheckBaby/commit/ef7ca33fb08185631e3edc2c0c276be072b4fb52) · [Zyklen](https://github.com/Puma7/HACheckBaby/commit/604bd74e015913106890c59dc3dd765200238c5e) · [Versatz und Drift](https://github.com/Puma7/HACheckBaby/commit/c04c36582e343cc9c59403763783e3ad125290e0) · [Reproduktion](https://github.com/Puma7/HACheckBaby/commit/79ec434511b70b73859b1d11c2c490b65fecbf86) · [Verkürzte Fenster](https://github.com/Puma7/HACheckBaby/commit/d255a481ff25cf78f67e5a7a3b6da95f9e64ad25) · [Referenzprüfung](https://github.com/Puma7/HACheckBaby/commit/3b4251b8c924ee924d9de71b951c767bc2b8921a)

