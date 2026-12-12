# Radarversuche vom 12. Dezember 2026

[English](PLAN.md) · [Ausgangsstand](https://github.com/Puma7/HACheckBaby/tree/9f7e0dcf5fe85e91bef9a6ab0e73907ab740b7e5)

Diese Reihe verwendet ausschließlich künstliche Signale. Controller, HA, Warnlogik und Schwellen im laufenden Betrieb bleiben unverändert. Eine Wiedergabe in Software und die Reaktion eines echten Radars sind getrennte Fragen. Die Versuche enthalten keine Personenaufnahmen, medizinischen Zusagen oder Anleitungen zur Anwendung am Menschen.

## Vorab festgelegte Fragen

| Versuch | Einflussgrößen | Prüfung |
| --- | --- | --- |
| Übergänge | Start, Stopp, Wiederbeginn, Restsignal, Störung, Zielverlust, Datenlücken und Uhr | Falsche Zustände getrennt von fehlenden Entscheidungen zählen. Verzögerung und ausbleibende Erholung einbeziehen. |
| Zweitton | Harmonische 2–4, Verstimmung, Amplitudenverhältnis, Mischkanal, separater Kanal und Übersprechen | Fehlzuordnung, Mehrdeutigkeit und zurückgehaltene Werte unterscheiden. Kontrollen ohne Zweitquelle. |
| Funkmodell | radiale Projektion, komplexe Überlagerung, feste Reflektoren, indirekte Wege, Phasensprünge und Abtastung | Verfahren bei gleichen Störungen vergleichen. Ununterscheidbare Kontrollen einbeziehen. |
| Zeitverhalten | UART-Bedienung, Pausen, Paketstapel, Überlauf, Fristen und Zählerumlauf | Echte Programmschleife mit simulierten Ein- und Ausgängen. Reguläre Werte mit und ohne Labor paarweise vergleichen. |
| Parameter | 6/9/12 s × 0,01/0,02/0,04 Hz × 0,25/0,50/0,95 | Gegen 12 s, 0,02 Hz und 0,50 vergleichen. Entwicklungs- und Prüfdaten trennen. |
| Endwert | A–E, einfacher Median, Übereinstimmung, Modell der Frequenzänderung und bedingte Auswahl | Frequenz am letzten Messpunkt prüfen, einschließlich nichtlinearer Änderung und überlagerter Schwingungen. |

## Protokoll zum Endwertvergleich

Echten UART-Parser und die Verfahren A–E als Vorprüfung und Referenz nutzen. Offline-Varianten erhalten dieselben Proben. Jeder Datensatz ist eigenständig. Abtastung mit 10 und 25 Hz, Entwicklung mit Indizes 0–15, getrennte Auswertung mit 1000–1047. Gleichförmige Bewegung, Rampen, Umkehr, Frequenzsprung, Nachbarton, Amplitudenmodulation, Impuls, Pause, Rauschen und vertauschte Herkunft aufnehmen. Ein zusätzlicher Belastungsfall bleibt dem abschließenden Lauf vorbehalten. Keine Schwellen an die Prüfdaten anpassen.

Hauptkennzahl ist der Anteil **aller positiven Fenster**, deren Schätzung höchstens ±2 Zyklen/min von der eingespeisten Momentanfrequenz abweicht. Zusätzlich Abdeckung, Fehler bei Ausgabe, hohe Fehlerquantile, Ausgaben in Negativkontrollen und gepaarte Vergleiche auf gemeinsamen Fenstern ausweisen. Unsicherheit nach unabhängigen Versuchsindizes bestimmen, Szenarien und Abtastraten desselben Index zusammenhalten. Die Toleranz ist eine technische Konvention ohne klinische Bedeutung. Ein kleinerer Fehler durch Auslassen schwieriger Fenster reicht nicht als Auswahlgrund.

## Veröffentlichung

Jeden reproduzierbaren Zwischenstand mit Befehlen und verdichteten Messdaten in einem eigenen Git-Commit sichern. Temporäre Dateien und Binärprogramme bleiben außerhalb des Repositorys. Gescheiterte Ansätze, Grenzen und die nächste aussagekräftige Messung festhalten. Kein Austausch des bisherigen Verfahrens und keine Inbetriebnahme aufgrund einer Simulation.

