# Übergänge im Signal

[English](README.md) · [Vollständige Ergebnisse](results.csv)

Der Versuch speist synthetische UART-Bytes samt Prüfsumme in den tatsächlichen C++-Prozessor mit Standardprofil Infant ein. Er untersucht ausschließlich Entscheidungen über simulierte Bewegung. Messungen am Gerät, Aufnahmen von Menschen, Alarmzeiten und klinische Validierung gehören nicht zum Versuch.

## Nachvollziehen

Im Stammverzeichnis mit Python ab 3.10 und einem C++17-Compiler starten. Standard ist g++, alternativ CXX auf clang++ setzen. Das Programm löscht temporäre Binärdateien und gibt ohne --out CSV auf dem Bildschirm aus. Der Referenzlauf verwendete Python 3.12.6 und Clang 21.1.6 unter Windows. Gleitkommabibliotheken können Grenzfälle verschieben.

~~~sh
python research/campaign/transitions/run.py --quick
python research/campaign/transitions/run.py --out /tmp/transition-results
~~~

Für jeden der 19 Fälle variieren 8, 10, 20 und 25 Abtastungen/s, 0,4, 0,7 und 1,1 Hz, der Phasenindex 0–3 mal π/4 und der Beginn 1, fs oder 2fs Abtastungen nach 24 s. Daraus folgen 144 Verläufe je Fall und insgesamt 2.736. Der Kurzlauf nutzt 10 und 25 Abtastungen/s, 0,7 Hz, Phasen 0 und 2 sowie den ersten und letzten Beginn. Der Prozessor wertet seit Start alle 2 s aus. Nur die Gesamtphase variiert. Der Abstand beträgt grundsätzlich 70 cm.

Der Ton mit 0,60 rad geht stetig in die nächste Amplitude über. Beim Stopp verharrt er am Übergangswert. Der Start erfolgt aus einer konstanten Phase, der Neustart nach Stillstand ab Sekunde 16. Die Amplitudenstufen betragen 0,000005, 0,001, 0,04, 0,06, 0,079, 0,081 und 0,090 rad. Störungen laufen über den Zielstopp hinweg mit 0,55 Hz und 0,12 rad oder 2,2 Hz und 0,08 rad. Beim Verlassen meldet das Gerät Abwesenheit trotz weiterlaufender Phase. Ein einzelnes Ziel mit Doppler 3 simuliert Grobbewegung. Der Uhrsprung zieht fortan 0,5 s ab. Phasen-, UART- und Positionsausfall dauern 2, 12 und 10,5 s, auf ganze Abtastungen aufgerundet. Bei Rückkehr der Position stoppt das Ziel, bei den anderen Ausfällen läuft der Ton weiter.

## Ergebnisse lesen

Jeder Verlauf liefert acht Entscheidungen im Zeitraum [0,16) s sowie getrennte Entscheidungen während eines Ausfalls. Prior P und N zählen die vorherige Auswertung. P bedeutet periodisch, N no_motion, U unverwertbar, G Grobbewegung und E leer. Als Fehler zählen P bei stillstehendem Ziel oder N bei anhaltender Zielbewegung. U bleibt separat. Die Spalten at0 und ge4s trennen Zähler und Nenner. Beispiele nennen Abtastrate, Frequenz, Phasenindex und Startversatz. Die Perzentile der Zielzeit nutzen den nächsthöheren Rang unter den Treffern. Fehlende Treffer werden ausgewiesen. Tail verlangt mindestens zwei aufeinanderfolgende Treffer bis zur letzten Auswertung. Leere Felder sind nicht anwendbar. Überlappende Fenster sind voneinander abhängig.

- Der stabile Ton ergab 1.152/1.152 P. Nach dem Stopp blieben 185 P bis 3 s, ab 4 s keine. Alle 144 Verläufe erreichten N, Median 5 s, Maximum 5,96 s. Bevor der Atemnachweis den Übergang überdauerte, endeten 37 davon unverwertbar.
- Das erste P nach Start oder Neustart dauerte im Median 9 s, maximal 13 s. Alle 48 N beim Neustart lagen exakt bei null, vor der ersten erkennbaren Änderung. Bei 0,081 rad lag das erste P im Median bei 1 s, der abschließende stabile Abschnitt begann im Median bei 12 s.
- Bei 0,001 rad traten 7/1.152 N bis 3,96 s auf. Bei 0,000005 rad ergaben sich ab 4 s 864/864 N. Dieses synthetische Signal prüft die numerische Untergrenze.
- Die Störung im Frequenzband allein ergab ab 4 s noch 366/864 P bis 15,96 s. Außerhalb des Bands waren es 0/864 P. Dort ergaben 816 der 1.152 Auswertungen N, denn ein Ton deutlich über dem Atemband ist kein Atemzeichen. Ein einzelner Kanal kann eine plausible Schwingung keinem bestimmten Ziel zuordnen.
- Verlassen und Positionsrückkehr ergaben jeweils 1.152 U. Die Prüfungen umfassen Ablaufzeiten, Zeitbasis, Neuerfassung, schwache Signale, Grobbewegung, Protokoll und stabilen Kontrollton. Beobachtete Fehler bleiben ausdrücklich sichtbar.
