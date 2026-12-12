# Prüfstandsmuster für Kamera und Radar

[English](README.md) · [Hardware-Leitfaden](../../docs/de/hardware.md)

> **Nur für den Prüfstand.** Verwende diese Druckteile niemals im Kinderzimmer, am oder über dem Bett. Das gilt auch für Pfostenklemme, Stab, Wandhalter und Clips. Die frühere Abbildung, Schraubenliste und Montagevorgaben sind zurückgezogen. Verwende frühere Exporte wegen bekannter Kollisionen nicht weiter.

**Halte Geräte, Netzteile, Akkus und den gesamten Kabelweg mindestens 1 m von jedem Teil des Bettes entfernt und außer Reichweite.** Befestige nichts am Bett. Verwende nur unabhängige Halterungen, die nicht ins Bett fallen können. Wenn die Messgeometrie das nicht zulässt, lass den Sensor weg. [CPSC / JPMA](https://www.cpsc.gov/s3fs-public/5066.pdf) warnt vor Strangulation durch Babyphone-Kabel.

## Grenzen der Modelle

| Datei | Einsatz am Prüfstand und Grenzen |
|---|---|
| [01](01_crib_corner_clamp.scad) | Nur für Testpfosten. Polster, beide Spalte, Schraubenweg und Zugang zu den Muttern prüfen. Die frühere Angabe von 30 mm Schraubenlänge ist zurückgezogen. Keine freiliegenden Gewindeenden zulassen. |
| [02](02_wall_corner_bracket.scad), [03](03_rod_top_head.scad) | Standardmäßig ein Kopf. Beim optionalen Doppelkopf beträgt der Achsabstand jetzt 86 mm. Die Rechnung berücksichtigt nur leere Platten. |
| [04](04_mr60bha2_radar_cradle.scad) | Nennmaße für Platine und Gehäuse. Anschlüsse, Halt, Abstand zur Antenne, Schwingungen und Radarsignal prüfen. |
| [05](05_universal_camera_mount.scad) | Kamera und Befestigung einzeln vermessen. Ein passender Stream sagt nichts über die mechanische Passform aus. |
| [06](06_cable_clip.scad) | Nur ein Kabel. Zwei runde Kabel mit je 3,5 mm passen nicht in die 6,2-mm-Tasche. Kabel nicht mit Gewalt durch den 3,2-mm-Schlitz drücken. |

Prüfe mit ungefährlichen Ersatzlasten an einem gesicherten Prüfstand. Kontrolliere Enden, Einführwege, Gewindeeingriff und beide Einbaurichtungen über den ganzen Neigungsbereich und an den Toleranzgrenzen. Berücksichtige Geräteabmessungen und Biegeradien der Kabel. Prüfe vor dem Einschalten Quetschung, Verrutschen, Zugentlastung, Schwingungen, Kriechen, Bruch und Absturz. Diese praktischen Prüfungen stehen aus. Belastbarkeit und Haltekraft sind unbekannt.

## Geometrie prüfen

Starte im Projektordner `python3 hardware/3d-prints/check_geometry.py` für Nennmaße und mit OpenSCAD `bash hardware/3d-prints/build_stls.sh --check` für die Netzprüfung. Ohne `--check` landet der Export in `dist/`. Das Skript begrenzt die geprüften Exporte auf 180 mm je Achse und prüft beim kleinsten und größten Profil beide Backen separat. Die kombinierte Anordnung kann zu breit sein. Exportiere dann `part="outer_body"` und `part="inner_jaw"` getrennt. Prüfe bei jeder Variante Randabstand, Stützen und nutzbare Druckfläche im Slicer. Eine Netzprüfung belegt keine mechanische oder elektrische Sicherheit.

## Stromversorgung und Ausfall

Bei funktionierendem Ton und ausgeschaltetem Atembewegungs-Alarm (Standard) kann ein optionales Radar ausfallen und nur einen INFO-Eintrag (`vital_sensor`) auslösen, ohne Push oder lokalen Alarm. Im reinen Radar-Betrieb oder bei eingeschaltetem Atembewegungs-Alarm zählt ein erkannter Ausfall bei aktiver Überwachung als Überwachungsstörung. Die Zustellung hängt von HA, den eingerichteten Kanälen und der Stromversorgung ab. Prüfe Trennung und Wiederverbindung am Prüfstand. Behalte ein unabhängiges Audio-Babyphone.

Eine Powerbank kann unerwartet abschalten. Prüfe Last, Laufzeit und Abschaltautomatik separat. Platziere niemals einen Akku über dem Bett.

## Kameraanschlüsse

| Modell | Lokales RTSP / ONVIF |
|---|---|
| Reolink E1 / E320 / E321 | Erfordert Reolink Home Hub oder NVR. |
| Reolink E1 Pro / E330 | Direkt möglich. Firmware prüfen und Stream aktivieren. |

Prüfe den Ethernet-Anschluss je Hardwareversion und teste lokales Bild und Ton in Frigate. Siehe [Reolink](https://support.reolink.com/articles/900000617826-Which-Reolink-Products-Support-CGI-RTSP-ONVIF/).
