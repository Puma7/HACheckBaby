# Entitäten und Aktionen

[English version](../en/entities-and-actions.md) · [Zurück zur Übersicht](README.md)

Jedes Kind ist ein Gerät. Alle Entitäten unten gehören dazu. Die Entitäts-IDs in den Tabellen sind die eines Kindes mit dem Namen „baby" auf einem Home Assistant mit deutscher Spracheinstellung.

## Entitäts-IDs hängen von der Sprache ab

Home Assistant bildet eine Entitäts-ID aus dem Gerätenamen und dem Namen der Entität, wenn die Entität zum ersten Mal angelegt wird. Ein Kind namens „Emma" bekommt `sensor.emma_zustand`.

Der Name der Entität wird in der Sprache genommen, die in diesem Moment unter **Einstellungen → System → Allgemein** eingestellt ist. Umlaute verlieren dabei ihre Punkte: Aus „Geräuschpegel" wird `gerauschpegel`, aus „Überwachung" wird `uberwachung`. Auf einem englisch eingestellten Home Assistant entsteht derselbe Sensor als `sensor.emma_state`. Die englischen IDs stehen in der [englischen Fassung dieser Seite](../en/entities-and-actions.md). IDs ändern sich nicht, wenn du die Sprache später umstellst; du kannst sie in den Einstellungen der Entität von Hand umbenennen.

Prüfe in Automationen und Dashboards die echten IDs auf der Geräteseite, bevor du ein Beispiel übernimmst.

Die Zustandswerte in Klammern (zum Beispiel `asleep`) sind in jeder Sprache gleich. Sie sind das, was du in Automationen und Vorlagen vergleichst; die Oberfläche zeigt die deutschen Bezeichnungen.

## Sensoren

| Name | Entitäts-ID | Bedeutung |
|---|---|---|
| Zustand | `sensor.baby_zustand` | Der Zustand des Kindes: `empty` (Nicht im Bett), `asleep` (Schläft), `restless` (Unruhig), `awake` (Wach), `crying` (Weint), `attended` (Betreut), `unknown` (Unbekannt). Attribut `since`: seit wann der Zustand gilt. |
| Alarmstufe | `sensor.baby_alarmstufe` | Höchste Stufe unter den aktiven Alarmen: `none` (Keine), `info` (Hinweis), `warning` (Warnung), `critical` (Kritisch). Attribut `alerts`: jeder aktive Alarm mit `kind`, `level`, `acknowledged`, `shadow` und `since`. Alarme, die nur aufgezeichnet werden (`shadow: true`), erscheinen hier und sonst nirgends. |
| Alarmgrund | `sensor.baby_alarmgrund` | Der Alarm, der am dringendsten eine Antwort braucht, oder `none`: ein unbeantworteter vor einem gesehenen, danach die höhere Stufe. Die Attribute tragen die Einzelheiten dieses Alarms, zum Beispiel `seconds`, `problems`, `sources`, `reason`, `hazards` oder `temperature`. |
| Geräuschpegel | `sensor.baby_gerauschpegel` | Letzter Geräuschpegel in dBFS. |
| Gelernter Grundpegel | `sensor.baby_gelernter_grundpegel` | Diagnose. Der gelernte Pegel des Raums in dBFS. |
| Letzte Bewegung | `sensor.baby_letzte_bewegung` | Zeitpunkt der letzten gemeldeten Bewegung. |
| Schläft seit | `sensor.baby_schlaft_seit` | Beginn des laufenden Schlafs. Der Schlaf endet, wenn der Zustand „Wach", „Weint", „Betreut", „Nicht im Bett" oder „Unbekannt" wird. Schläft das Kind innerhalb von 20 Minuten wieder ein, gilt weiter der erste Beginn. |
| Meist müde ab | `sensor.baby_meist_mude_ab` | Solange das Kind nach einem Schlaf auf ist (auch außerhalb des Betts; leer, solange der Zustand unbekannt ist): das Ende dieses Schlafs plus das übliche Wachfenster für das Alter (Sleep Foundation: 0–1 Monat 30–90 min, 1–4 Monate (bis Tag 152) 1–3 h, 5–7 Monate 1,5–4,5 h, 7–10 Monate 1,5–6 h, 10–12 Monate 3–7,5 h, älter 4–6 h). Attribut `window_end`: das Ende dieses Fensters. Grobe Orientierung, kein Plan; jedes Kind ist anders. |
| Letzter Schlaf | `sensor.baby_letzter_schlaf` | Dauer des letzten abgeschlossenen Schlafs in Minuten. |
| Schlaf heute | `sensor.baby_schlaf_heute` | Stunden Schlaf seit Mitternacht. |
| Weinen heute | `sensor.baby_weinen_heute` | Minuten im Zustand „Weint" seit Mitternacht. |
| Husten heute Nacht | `sensor.baby_husten_heute_nacht` | Wie oft Frigate seit dem letzten 18:00 Uhr Husten gemeldet hat (jeder Wechsel auf „an“ zählt einmal). Nur mit `cough` in Frigates `listen`; nie ein Alarm. |
| Aufgewacht heute Nacht | `sensor.baby_aufgewacht_heute_nacht` | Wie oft das Kind seit dem letzten 18:00 Uhr von schlafend oder unruhig auf wach oder weinend gewechselt ist. |
| Atemrate (Schätzung) | `sensor.baby_atemrate_schatzung` | Atemzüge pro Minute, wie sie eine Vitalquelle meldet, die gerade Atembewegung sieht. Eine Schätzung aus einer nicht validierten Quelle, keine Messung. |
| Herzrate (Schätzung) | `sensor.baby_herzrate_schatzung` | Der Wert des eingerichteten Herzraten-Sensors. Nur Anzeige; er löst nie einen Alarm aus. |
| Schlafsack-Empfehlung | `sensor.baby_schlafsack_empfehlung` | Ein TOG-Wert zur aktuellen Raumtemperatur nach der üblichen Tabelle (zum Beispiel [South Tees NHS Trust](https://www.southtees.nhs.uk/?p=48625)): unter 16 °C 3,5 TOG, unter 18 °C 2,5 TOG plus eine Schicht, unter 20 °C 2,5 TOG, unter 24 °C 1,0 TOG, unter 27 °C 0,5 TOG, darüber 0,2 TOG oder weniger. An einer Grenze wird der leichtere Schlafsack empfohlen. Eine Orientierung, keine Regel: Ob dem Kind zu warm oder zu kalt ist, zeigt ein Griff in den Nacken oder an die Brust. |
| KI-Bewertung | `sensor.baby_ki_bewertung` | Gesamturteil der letzten KI-Bewertung: `ok`, `attention`, `warning`, `critical`. Attribute: `reason`, `position`, `airway_risk`, `face_visible`, `hazards`, `confidence`, `assessed_at`. Das Urteil wird nur angezeigt; Alarme folgen aus den einzelnen Feldern. |
| Lage | `sensor.baby_lage` | Körperlage aus der letzten KI-Bewertung: `supine` (Rückenlage), `prone` (Bauchlage), `side` (Seitenlage), `sitting`, `standing`, `unknown`. |
| Störungen der Überwachung | `sensor.baby_storungen_der_uberwachung` | Diagnose. Anzahl der Störungen. Attribut `problems`: ihre Namen. |
| KI-Aufrufe in der letzten Stunde | `sensor.baby_ki_aufrufe_in_der_letzten_stunde` | Diagnose. Wie viel vom stündlichen KI-Budget verbraucht ist. |
| Letzter bestandener Funktionstest | `sensor.baby_letzter_bestandener_funktionstest` | Diagnose. Zeitpunkt; Attribute `last_run` (letzter Test, bestanden oder nicht), `steps` (Ergebnis je Schritt: `true`, `false`, `null` für „trifft nicht zu“) und `running`. |
| Altersprofil | `sensor.baby_altersprofil` | Diagnose. `newborn` (Neugeborenes), `infant` (Säugling) oder `toddler` (Kleinkind), aus dem Geburtsdatum. |

## Binärsensoren

| Name | Entitäts-ID | Bedeutung |
|---|---|---|
| Weinen | `binary_sensor.baby_weinen` | Gerade ist Weinen oder Schreien zu hören, noch bevor eine Dauer angewendet wird. |
| Bewegung | `binary_sensor.baby_bewegung` | Gerade wird Bewegung gemeldet. |
| Im Bett | `binary_sensor.baby_im_bett` | Der Präsenzsensor des Bettes. Unbekannt, wenn keiner eingerichtet ist. |
| Jemand ist beim Kind | `binary_sensor.baby_jemand_ist_beim_kind` | An, solange der Zustand „Betreut" ist. |
| Atembewegung | `binary_sensor.baby_atembewegung` | An, solange eine brauchbare Vitalquelle Atembewegung sieht; aus, solange die brauchbaren Quellen keine sehen; **unbekannt, solange keine Quelle brauchbar ist**. Unbekannt heißt nicht „alles in Ordnung". |
| Unbeantworteter Alarm | `binary_sensor.baby_unbeantworteter_alarm` | An, solange eine Warnung oder ein kritischer Alarm nicht quittiert ist. |
| Störung der Überwachung | `binary_sensor.baby_storung_der_uberwachung` | Diagnose. An, solange mindestens eine Störung besteht. |
| KI-Bewertung verfügbar | `binary_sensor.baby_ki_bewertung_verfugbar` | Diagnose. An nach einer verwertbaren KI-Antwort, aus nach einem gescheiterten Versuch, unbekannt vor dem ersten Versuch. |
| Ruhezeit | `binary_sensor.baby_ruhezeit` | An, solange die Überwachung an, der Privatmodus aus und das Kind schlafend oder unruhig ist. Für eigene Automationen gedacht. |
| Ton-Weiterleitung läuft | `binary_sensor.baby_ton_weiterleitung_lauft` | An, solange die Ton-Weiterleitung den Stream auf dem Lautsprecher geöffnet hat. |

## Schalter

| Name | Entitäts-ID | Standard | Bedeutung |
|---|---|---|---|
| Überwachung | `switch.baby_uberwachung` | aus | Schaltet die Überwachung scharf. Solange sie aus ist, melden sich nur Rauch/CO und der Testalarm. |
| Privatmodus | `switch.baby_privatmodus` | aus | Pausiert Erkennung und Benachrichtigungen, siehe [So funktioniert es](how-it-works.md#privatmodus). |
| KI-Bewertung | `switch.baby_ki_bewertung` | an | Eine Pausentaste: Ausschalten hält die automatischen KI-Bewertungen an. „An" bewirkt für sich nichts; die Bewertung läuft, sobald eine KI eingerichtet und die Einwilligung gegeben ist, in der Einrichtung oder unter Konfigurieren → KI-Bewertung. |
| Atembewegungs-Alarm | `switch.baby_atembewegungs_alarm` | aus | Im Schattenmodus wird die Regel nur aufgezeichnet. Bei aktiviertem Schalter kann sie einen kritischen Alarm auslösen. **Lass ihn ausgeschaltet.** Siehe [Vitalquellen](vital-sources.md). |
| Radar-Rate unter 5 heißt keine Atembewegung | `switch.baby_radar_rate_unter_5_heisst_keine_atembewegung` | aus | An: Eine Radar-Rate über 0 und unter 5 (die 1,0 des MR60BHA2) zählt als „keine Atembewegung“, solange ein Bett-Sensor „im Bett“ sagt. Aus: Sie ist kein Messwert. Siehe [Vitalquellen](vital-sources.md). |
| Ton-Weiterleitung | `switch.baby_ton_weiterleitung` | aus | Spielt den Ton-Stream des Zimmers auf dem Lautsprecher, solange es Geräusch gibt. |
| Hinweis: wach, aber ruhig | `switch.baby_hinweis_wach_aber_ruhig` | aus | Schickt dem Handy im Dienst einen leisen Hinweis, wenn das Kind aus dem Schlaf aufgewacht und eine Minute lang ruhig geblieben ist (kein Weinen). Kein Alarm. |
| Hinweis: Wachfenster beginnt | `switch.baby_hinweis_wachfenster_beginnt` | aus | Schickt einen leisen Hinweis, sobald das übliche Wachfenster beginnt (siehe „Meist müde ab“), solange die Überwachung an ist: einmal je Aufwachen, auch über einen Neustart hinweg. Während eines Fensters eingeschaltet, kommt er für dieses Fenster noch. Kein Alarm, und er wird nicht wiederholt, wenn das Handy ihn verpasst hat. |
| Beruhigungsgeräusch läuft | `switch.baby_beruhigungsgerausch_lauft` | aus | Wird von der Vorlage für sanfte Beruhigung gesetzt, solange ihr Rauschen läuft. Solange er an ist, und 30 s danach, zählt der Pegel im Zimmer nicht als Geräusch oder Aufwachen und hebt den gelernten Grundpegel nicht an; die Weinerkennung bleibt unverändert. Nach einem Neustart aus, und er wirkt höchstens eine Stunde, auch wenn ihn niemand ausschaltet. |

## Zahlen

| Name | Entitäts-ID | Bereich | Standard | Bedeutung |
|---|---|---|---|---|
| Weinen bis zur Warnung | `number.baby_weinen_bis_zur_warnung` | 5 bis 120 s | 15 s | Ununterbrochenes Weinen bis zur Warnung. Skaliert durch Empfindlichkeit und Babysitter-Modus. |
| Unbeantwortetes Weinen bis kritisch | `number.baby_unbeantwortetes_weinen_bis_kritisch` | 60 bis 900 s | 180 s | Wie lange eine Wein-Warnung unquittiert bleiben darf, bevor sie kritisch wird. |
| Lautstärke über dem Grundpegel | `number.baby_lautstarke_uber_dem_grundpegel` | 3 bis 40 dB | 15 dB | Wie weit ein Pegel über dem gelernten Grundpegel liegen muss, um als Geräusch zu zählen. |
| Keine Atembewegung bis zum Alarm | `number.baby_keine_atembewegung_bis_zum_alarm` | 20 bis 60 s | 20 s | Lässt sich nicht unter 20 Sekunden stellen, siehe [Vitalquellen](vital-sources.md#warum-20-sekunden-die-untergrenze-sind). |
| Abstand der KI-Routineprüfung | `number.baby_abstand_der_ki_routineprufung` | 2 bis 60 min | 10 min | Zeit zwischen den routinemäßigen KI-Bewertungen. |
| Niedrigste Raumtemperatur | `number.baby_niedrigste_raumtemperatur` | 10 bis 22 °C | 16 °C | Unteres Ende des Bereichs für den Raumklima-Alarm. |
| Höchste Raumtemperatur | `number.baby_hochste_raumtemperatur` | 18 bis 30 °C | 22 °C | Oberes Ende des Bereichs. |
| Niedrigste Luftfeuchte | `number.baby_niedrigste_luftfeuchte` | 20 bis 50 % | 35 % | Unteres Ende des Bereichs für den Luftfeuchte-Hinweis. |
| Höchste Luftfeuchte | `number.baby_hochste_luftfeuchte` | 45 bis 80 % | 60 % | Oberes Ende des Bereichs. Liegt das untere Ende über dem oberen, kommt kein Hinweis. |
| Uhrzeit des Morgenberichts | `number.baby_uhrzeit_des_morgenberichts` | 0 bis 12 h | 7 | Wann der [Morgenbericht](#der-morgenbericht) gesendet wird, in Viertelstunden (7,5 = 07:30). 0 schaltet ihn ab. |
| Eskalation an alle nach | `number.baby_eskalation_an_alle_nach` | 60 bis 600 s | 180 s | Eine Warnung, die niemand beantwortet, geht nach dieser Zeit an alle Handys. |
| Nach „Gesehen“ erneut erinnern | `number.baby_nach_gesehen_erneut_erinnern` | 0 bis 60 min | 10 min | Weinen, fehlende Atembewegung, ein Haustier im Bett oder Rauch, die so lange nach „Gesehen“ anhalten, melden sich erneut. 0 schaltet das ab. |
| Erinnerung an den Funktionstest | `number.baby_erinnerung_an_den_funktionstest` | 0 bis 90 Tage | 30 Tage | Nach so vielen Tagen ohne bestandenen Funktionstest erscheint ein Reparaturhinweis. 0 schaltet die Erinnerung ab. |

## Auswahlen

| Name | Entitäts-ID | Optionen | Bedeutung |
|---|---|---|---|
| Modus | `select.baby_modus` | `night` (Nacht), `nap` (Nickerchen), `babysitter` | Siehe [So funktioniert es](how-it-works.md#modi-und-empfindlichkeit). |
| Empfindlichkeit | `select.baby_empfindlichkeit` | `low` (Niedrig), `medium` (Mittel), `high` (Hoch) | Verdoppelt, belässt oder halbiert die Wein-Dauer bis zur Warnung. |
| Überwachung automatisch einschalten | `select.baby_uberwachung_automatisch_einschalten` | `off` (Nie, nur von Hand), `schedule` (Nach Zeitplan), `in_bed` (Wenn das Kind im Bett liegt) | Siehe [Überwachung, die sich selbst einschaltet](#überwachung-die-sich-selbst-einschaltet). Standard `off`. |
| Vitalquellen müssen übereinstimmen | `select.baby_vitalquellen_mussen_ubereinstimmen` | `any` (Eine Quelle genügt), `all` (Alle Quellen) | Wie mehrere Vitalquellen zusammenwirken. Standard `all`. |
| Hat Dienst | `select.baby_hat_dienst` | `all` (Alle) und jedes eingerichtete Handy | Wer Warnungen zuerst bekommt. |
| Aktiver Schlafplatz | `select.baby_aktiver_schlafplatz` | Die Namen deiner Schlafplätze | Welcher Schlafplatz überwacht wird. |

## Zeiten

| Name | Entitäts-ID | Standard | Bedeutung |
|---|---|---|---|
| Zeitplan: Überwachung ab | `time.baby_zeitplan_uberwachung_ab` | 19:00 | Beginn des täglichen Zeitplans. |
| Zeitplan: Überwachung bis | `time.baby_zeitplan_uberwachung_bis` | 07:00 | Ende des Zeitplans; über Mitternacht, wenn es vor dem Beginn liegt. Beide Zeiten müssen verschieden sein. |

## Überwachung, die sich selbst einschaltet

Ein vergessener Schalter ist eine Nacht ohne Überwachung. Die Auswahl **Überwachung automatisch einschalten** bietet zwei Wege:

- **Nach Zeitplan** schaltet jeden Tag zum Beginn des Zeitplans ein, auch wenn Home Assistant erst später startet. Nach dem Ende bleibt die Überwachung an, bis das Kind zehn Minuten lang wach, betreut oder nicht im Bett ist.
- **Wenn das Kind im Bett liegt** braucht einen Sensor, der das meldet: einen Bettsensor, den Radar-Abstand oder den Vitalstatus des Radars. Eingeschaltet wird nach zwei Minuten im Bett, bei Weinen im Bett sofort, und ausgeschaltet nach 15 Minuten leerem Bett. Lässt sich der Sensor zehn Minuten lang nicht lesen, geht die Überwachung vorsichtshalber an.

Beide schalten nur aus, was sie selbst eingeschaltet haben, und nie, solange ein Alarm unbeantwortet oder der Zustand unbekannt ist. Benutzt du den Schalter selbst, gilt deine Wahl bis zum nächsten geplanten Abend oder bis das Kind wieder ins Bett gelegt wird. Ein leiser Hinweis auf dem Handy im Dienst meldet jeden Wechsel. Achte am ersten Abend darauf. Ist in dem Moment der Privatmodus an, sagt der Hinweis, dass **nichts** überwacht wird: Die Automatik beendet den Privatmodus nie.

## Batterien und Akkus, die leer werden

Ein Handy, das sich abgeschaltet hat, nimmt keinen Alarm an, und Home Assistant sagt das nicht. CheckBaby liest deshalb den Akkustand, den die Companion App meldet:

- Bei 20 Prozent oder weniger und ohne Ladegerät steht auf der Elternseite „Lade das Handy“ mit Namen und Rest. Bei eingeschalteter Überwachung bekommt das diensthabende Handy außerdem eine Nachricht, im Babysitter-Modus auch die Handys der Babysitter. Lässt sie sich nicht senden, versucht CheckBaby es nach fünf Minuten erneut. Die nächste kommt erst, nachdem es geladen wurde oder über 30 Prozent lag.
- Die App meldet den Stand ab und zu, nicht jede Minute. Sind ihre Akku-Sensoren in der App ausgeschaltet, weiß CheckBaby nichts über den Akku und sagt nichts.
- Die Seite nennt außerdem Sensoren des aktiven Schlafplatzes und Rauchmelder, deren Gerät 10 Prozent oder weniger oder eine schwache Batterie meldet. Eine Nachricht gibt es dafür nicht.

## Tasten

**Auf dem Handy** quittiert „Gesehen“ nur den angezeigten Vorfall. „5 min Ruhe“ pausiert nur diese Warnung. Tasten einer älteren Benachrichtigung können keinen neuen Vorfall quittieren. **In Home Assistant** gelten die Tasten und Aktionen für alle entsprechenden Alarme des gewählten Kindes. Prüfe vorher alle offenen Alarme.

| Name | Entitäts-ID | Was sie tut | Wo das Ergebnis erscheint |
|---|---|---|---|
| Gesehen | `button.baby_gesehen` | Quittiert die aktiven Warnungen und kritischen Alarme dieses Kindes. | Alarme anderer Kinder bleiben aktiv. |
| 5 Minuten Ruhe | `button.baby_5_minuten_ruhe` | Hält Warnungen fünf Minuten zurück. | Angezeigte Warnungen verschwinden von den Handys und aus den Benachrichtigungen von Home Assistant. |
| Schnell-Check | `button.baby_schnell_check` | Fasst in ein oder zwei Sätzen zusammen, wie es dem Kind gerade geht. | In den Benachrichtigungen von Home Assistant und auf dem Handy im Dienst. |
| KI-Check jetzt | `button.baby_ki_check_jetzt` | Fragt die KI zu einem frischen Kamerabild, unabhängig vom Schalter „KI-Bewertung", vom Budget und davon, ob die Überwachung an ist. Solange der Privatmodus an ist, wird kein Bild gesendet. | In den Benachrichtigungen von Home Assistant und auf dem Handy im Dienst: das Urteil der KI mit Sicherheit und Begründung, oder der Grund, warum kein Check lief. Siehe [KI-Bewertung](ai-assessment.md#das-ergebnis-von-ki-check-jetzt). |
| Nachtbericht senden | `button.baby_nachtbericht_senden` | Fasst die Nacht seit dem letzten 18:00 Uhr zusammen. | In den Benachrichtigungen von Home Assistant und auf dem Handy im Dienst. |
| Funktionstest starten | `button.baby_funktionstest_starten` | Diagnose. Startet den geführten Funktionstest (siehe [Installation](installation.md)): einen kritischen Testalarm und fünf Minuten, in denen eine abgespielte Weinaufnahme erkannt werden soll. | Anleitung und Ergebnis in den Benachrichtigungen von Home Assistant und auf dem Handy im Dienst. |
| Testalarm | `button.baby_testalarm` | Diagnose. Startet einen kritischen Testalarm. | Auf allen Handys und in den Benachrichtigungen von Home Assistant, wo zusätzlich ein Zustellbericht geschrieben wird. Der Bericht bleibt stehen, auch nachdem der Test beantwortet ist. |

Die „Benachrichtigungen von Home Assistant" sind die Glocke in der Seitenleiste. Ein Ergebnis wird immer dorthin geschrieben, damit ein Tastendruck auch dann etwas zeigt, wenn kein Handy eingerichtet oder erreichbar ist. Ein neueres Ergebnis derselben Taste ersetzt das ältere, dort und auf dem Handy.

Der Zustellbericht des Testalarms nennt, welche Benachrichtigungsdienste die Nachricht angenommen haben, welche nicht erreichbar waren, welche Entitäten als lokaler Alarm eingetragen sind und welche davon nicht erreichbar sind. Wurde die Nachricht gesendet, sagt er außerdem, was du am Handy prüfen kannst, wenn dort nichts erschienen ist: die Berechtigung der App für Mitteilungen und unter iOS die kritischen Hinweise.

## Ereignis

| Name | Entitäts-ID | Bedeutung |
|---|---|---|
| Alarm | `event.baby_alarm` | Löst aus, wenn ein Alarm zum ersten Mal eine Benachrichtigung sendet und wenn er auf eine höhere Stufe steigt. Der Ereignistyp ist der Alarmgrund: `crying`, `no_breathing`, `airway_risk`, `prone_position`, `hazard`, `camera_view`, `left_bed`, `bed_empty_unseen`, `pet_in_bed`, `climate`, `humidity`, `smoke`, `monitoring_failure`, `internet_down`, `interruption`, `test`. Das Attribut `level` ist `warning` oder `critical`; die Einzelheiten des Alarms sind weitere Attribute. |

Das Ereignis löst nicht aus bei Hinweisen, bei Wiederholungen, bei der Wiederholung an alle Handys nach der Zeit unter „Eskalation an alle nach“ und bei Alarmen, die nur aufgezeichnet werden. Eine Warnung, die durch Schlummern zurückgehalten wird, löst aus, wenn sie nach der Ruhezeit gesendet wird.

Wie du diese Entität, den Binärsensor „Unbeantworteter Alarm" oder den lokalen Alarm für ein Wanddisplay nutzt, steht unter [Wanddisplays und Tablets](how-it-works.md#wanddisplays-und-tablets).

## Aktionen

Jede Aktion nimmt das optionale Feld `config_entry_id` an (angezeigt als „Kind"). Du brauchst es nur, wenn mehr als ein Kind eingerichtet ist; bei genau einem Kind kannst du es weglassen. Fehlt es bei mehreren Kindern, scheitert die Aktion mit „Bitte das Kind wählen". Wer in Home Assistant eingeschränkte Rechte hat, braucht für `night_report` und `quick_check` das Recht, den Sensor „Zustand“ des Kindes zu lesen, und für alles andere das Recht, ihn zu steuern. Mit `notify: true` oder `with_ai: true` brauchen auch diese beiden das Recht, ihn zu steuern.

| Aktion | Felder | Was sie tut | Rückgabe |
|---|---|---|---|
| `checkbaby.acknowledge` | – | Markiert alle aktiven Warnungen und kritischen Alarme als gesehen. | Nichts |
| `checkbaby.snooze` | `minutes` (1 bis 120, Standard 5) | Hält Warnungen so lange zurück. Kritische Alarme kommen trotzdem durch. | Nichts |
| `checkbaby.test_alert` | `level`: `critical` (Standard) oder `warning` | Durchläuft die Benachrichtigungskette mit einem Testalarm, bis quittiert wird, höchstens 10 Minuten. Funktioniert auch bei ausgeschalteter Überwachung. Schreibt wie die Taste den Zustellbericht in die Benachrichtigungen von Home Assistant. | Nichts |
| `checkbaby.start_sleep` | – | Setzt den Zustand jetzt auf „Schläft". | Nichts |
| `checkbaby.end_sleep` | – | Setzt den Zustand jetzt auf „Wach". | Nichts |
| `checkbaby.assess_now` | – | Fragt die eingerichtete KI zu einem frischen Kamerabild. Anders als die Taste zeigt sie nichts an; sie gibt nur die Daten zurück. | `assessment` |
| `checkbaby.quick_check` | `with_ai` (Standard false): zuerst einen frischen KI-Blick einholen (entfällt, solange der Privatmodus an ist). `notify` (Standard false): die Zusammenfassung zusätzlich an das Handy im Dienst senden und in die Benachrichtigungen von Home Assistant schreiben. | Meldet, wie es dem Kind gerade geht. | Siehe unten |
| `checkbaby.night_report` | `notify` (Standard false): die Zusammenfassung zusätzlich an das Handy im Dienst senden und in die Benachrichtigungen von Home Assistant schreiben. | Meldet die Nacht seit dem letzten 18:00 Uhr. | Siehe unten |

### Was `assess_now` zurückgibt

`assessment` ist leer (`null`), wenn keine KI eingerichtet ist, die Einwilligung fehlt, der Schlafplatz keine Kamera-Entität hat, der Privatmodus an ist, gerade eine andere Bewertung läuft oder keine KI eine verwertbare Antwort gegeben hat. Sonst enthält es:

| Schlüssel | Wert |
|---|---|
| `presence` | `in_bed`, `not_visible` oder `caregiver_present` |
| `position` | `supine`, `prone`, `side`, `sitting`, `standing`, `unknown` |
| `face_visible` | true, false oder leer |
| `airway_risk` | `none`, `possible`, `likely` |
| `state` | `asleep`, `awake_calm`, `awake_restless`, `crying`, `unknown` |
| `view_ok` | false, wenn das Bild zu dunkel oder verdeckt ist oder kein Bett zeigt |
| `verdict` | `ok`, `attention`, `warning`, `critical` |
| `confidence` | 0 bis 1 |
| `reason` | Ein Satz in der Sprache deines Home Assistant |
| `hazards` | Liste der losen Gegenstände, die die KI genannt hat |
| `at` | Zeitpunkt der Bewertung als Unix-Zeitstempel |

### Was `quick_check` zurückgibt

| Schlüssel | Wert |
|---|---|
| `state` | Der Zustand wie im Sensor, zum Beispiel `asleep` |
| `state_text` | Der Zustand in Worten, in der Sprache deines Home Assistant |
| `alert_level` | `none`, `info`, `warning`, `critical` |
| `alert` | Der Alarmgrund, oder leer |
| `asleep_minutes` | Minuten seit Beginn des laufenden Schlafs; leer, außer der Zustand ist „Schläft" oder „Unruhig" |
| `noise_level` | Letzter Geräuschpegel in dBFS, oder leer |
| `breathing_movement` | true, false, oder leer, wenn keine Vitalquelle brauchbar ist |
| `problems` | Liste der Störungen der Überwachung |
| `assessment`, `assessment_reason` | Urteil und Satz der letzten KI-Bewertung, oder leer |
| `summary` | Ein oder zwei Sätze, zum Beispiel „baby: schläft. Schläft seit 42 min." Der Teil zur Schlafdauer erscheint nur, solange der Zustand „Schläft" oder „Unruhig" ist. |

Einen eingebauten Sprachbefehl „Wie geht es dem Baby?" gibt es nicht. Du kannst `checkbaby.quick_check` aus einem Skript aufrufen und deinen Sprachassistenten `summary` vorlesen lassen.

### Was `night_report` zurückgibt

| Schlüssel | Wert |
|---|---|
| `since`, `until` | Beginn (das letzte 18:00 Uhr) und Ende (jetzt) als Unix-Zeitstempel |
| `slept_seconds` | Sekunden Schlaf in dieser Zeit |
| `cried_seconds` | Sekunden im Zustand „Weint" |
| `wakeups` | Anzahl der Aufwachphasen |
| `coughs` | Anzahl der Hustenanfälle |
| `sleep_phases` | Anzahl getrennter Schlafphasen |
| `longest_stretch_seconds` | Längster Schlaf ohne Unterbrechung in Sekunden |
| `vital_sources` | Wie gut die Vitalquellen den Schlaf abgedeckt haben: unter `sources` je Quelle (`radar`, `video`) `watched_seconds` (Schlaf, in dem die Quelle eingerichtet war), `usable_percent` (Anteil davon mit brauchbarem Messwert), `dropouts` (Aussetzer) und `longest_dropout_seconds`; dazu `breathing_hints` (wie oft die Regel „keine Atembewegung“ galt) und `breathing_hints_shadow` (davon nur aufgezeichnet). Der Satz in `summary` nennt diese Zahlen ebenfalls. |
| `breath_rate_mean`, `heart_rate_mean` | Mittlere Atem- und Herzfrequenz des Radars im Schlaf in dieser Nacht, oder `null` bei weniger als 10 Minuten Messwerten |
| `summary` | Ein Satz mit diesen Zahlen |

Ein neuer Schlaf, der weniger als 20 Minuten nach dem Ende des letzten beginnt, zählt als Fortsetzung derselben Schlafphase, außer CheckBaby konnte das Kind zwischendurch nicht sehen. Die Zeit wach zählt trotzdem nicht als Schlaf, und der längste Schlaf endet mit dem Aufwachen.

### Der Morgenbericht

Zur Uhrzeit in „Uhrzeit des Morgenberichts“ (Standard 7:00, 0 = aus) sendet CheckBaby den Nachtbericht von selbst, an das Handy im Dienst und in die Benachrichtigungen von Home Assistant, wenn Schlaf aufgezeichnet wurde. Dazu kommt der Vergleich mit den eigenen früheren Nächten des Kindes (höchstens die 7 davor, Nächte ohne aufgezeichneten Schlaf zählen nicht):

- die Hustenanfälle neben dem Schnitt der Nächte davor;
- die mittlere Atem- und Herzfrequenz des Radars im Schlaf neben dem eigenen Schnitt (ab 3 früheren Nächten mit Messwerten);
- ein Hinweis, wenn diese Nacht deutlich über dem Schnitt lag: die Herzfrequenz um mehr als 15 pro Minute, die Atemfrequenz um mehr als ein Viertel. Ein warmes Zimmer, eine Erkältung oder Fieber können das bewirken. Das ist eine Information für den Morgen, nie ein Alarm, und CheckBaby ist kein Medizinprodukt.

Der Bericht zeigt die Nacht bis dahin. Festgehalten wird die Nacht selbst um 12 Uhr, unabhängig von der Berichtszeit, damit ein früher Bericht (etwa 05:30 bei einem Kind, das bis 07:00 schläft) den Rest der Nacht nicht abschneidet. Konnte eine Nacht um 12 Uhr nicht festgehalten werden (Home Assistant war aus), geschieht das, wenn um 18 Uhr die nächste Nacht beginnt. War Home Assistant zur Berichtszeit aus, wird ein Bericht, der mehr als 2 Stunden zu spät käme, nicht mehr gesendet. Liegt die Berichtszeit vor dem Aufwachen, kommt der Bericht, während das Kind noch schläft.

### Beispiel: einen Rückgabewert verwenden

```yaml
action: checkbaby.quick_check
data:
  with_ai: false
response_variable: check
```

Nach diesem Schritt enthält `{{ check.summary }}` den Satz.

## Diagnose

**Diagnose herunterladen** am Eintrag liefert dir die Einstellungen, die Schlafplätze, den letzten Stand und die letzten 300 Einträge des Ereignisprotokolls, das jeden Zustandswechsel, jeden Alarm, jede Quittierung und jede KI-Antwort mit ihrer Ursache festhält. Der Name des Kindes, das Geburtsdatum, die Adresse des Ton-Streams, die Namen der Schlafplätze und die Sätze der KI werden entfernt. Die Namen deiner Benachrichtigungsdienste, die Entitäts-IDs, Frigate-Kamera, Bettzone und Engine-ID werden durch Platzhalter wie `redacted_3` oder `siren.redacted_4` ersetzt; derselbe Name bekommt in der Datei immer denselben Platzhalter. Der Dashboard-Pfad wird entfernt.
