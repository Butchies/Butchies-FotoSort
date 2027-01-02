# Übergabe für andere KI-Assistenten

Stand: 01.01.2027 · Version 0.9.0
Übernommen ab Commit `0c59201` (0.5.2). Alles danach stammt von Claude (KI).
Vollständiger Unterschied: `git diff 0c59201..HEAD`

## Änderungen je Version

| Version | Änderung | Dateien |
|---|---|---|
| 0.5.3 | Netzlaufwerk/NAS: Öffnen, Scannen, Kopieren robuster | desktop.py, fotosort.py, test_network.py |
| 0.5.4 | Nur NAS-Name eingegeben → Freigabenliste | shares.py, desktop.py, studio.html |
| 0.6.0 | Gesichtserkennung verbessert, Löschen in `_FotoSort_Papierkorb`, Personen mit Passwort ausblenden | desktop.py, fotosort.py, studio.html, test_people.py |
| 0.6.0 | Orte aus GPS (OpenStreetMap), GPS verlustfrei in JPG schreiben, Datenabgleich | places.py, exifgps.py |
| 0.6.0 | Orte ohne GPS offline (Gebäude, Schilder, Zeitnähe). Google Vision wurde wieder entfernt (kostet Zahlungsdaten) | offline.py |
| 0.7.0 | „Alles neu einscannen“, Personeneigenschaften, eigener Personenordner | desktop.py, studio.html |
| 0.8.0 | Personen in zwei Phasen: erst alle scannen, dann gemeinsam sortieren; Passbild-Titelbild und eigene Auswahl | cluster.py (neu), fotosort.py, desktop.py, studio.html |
| 0.9.0 | Mehrwortsuche, mehrdeutige Gesichter offenlassen, Tagesabgleich, GPS-Onlinesuche optional | cluster.py, offline.py, desktop.py, studio.html |

## Personenerkennung (seit 0.8.0)

1. `Faces.scan` (fotosort.py): YuNet findet, SFace beschreibt jedes Gesicht. Speicherung in Tabelle `faces`.
2. `group_faces` (cluster.py): Average-Linkage über alle Gesichter. Werte: `LINK=0.34`, `ATTACH=0.42`, `IGNORE=0.45`, Mindestfotos je Person 4 (Tabelle `state`, `min_photos`).
3. Titelbild: `rate` (Güte) und `face_cover`; eigene Wahl in Tabelle `face_chosen`.

Alte Tabellen `face_refs` und `face_samples` werden nicht mehr benutzt.

## Offen / ungetestet

- Nicht mit den echten Fotos des Nutzers getestet; die Schwellenwerte sind nur an wenigen Beispielbildern geprüft.
- Farbige Statuen werden nicht sicher erkannt (nur farblose). Abhilfe: Rechtsklick → „Keine Person“.
- Nach dem Update auf 0.8.0 muss die Bibliothek einmal neu gescannt werden.

## Arbeitsweise

- Tests: `python prepare.py`, dann `python -m unittest test_core test_ui test_people test_places test_gps test_offline test_network` (test_network braucht Windows).
- Push auf `main` mit neuer Versionsnummer (`updates.py`, `setup.iss`, `README.md`) erzeugt ein Release, das der Auto-Updater installiert. Für FotoSort sind automatische Veröffentlichungen nach bestandenen Tests ausdrücklich freigegeben.
- Keine privaten Fotos, Gesichtsdaten oder Zugangsdaten einchecken.
- Der Nutzer schreibt Deutsch und möchte kurze Antworten; Kosten und Voraussetzungen vorab nennen.

## 0.14.0 (02.01.2027, Claude)

Ausgeblendete Personen: `stash.py` (Planung und Verschieben), `Studio.stash_info/choose_stash/stash_hidden` in desktop.py, `sortHidden`/`stashSettings` in studio.html, Test `test_stash.py`. Im Katalog bleiben die Fotos; `item['stash']` ist der alte Pfad, `item['stashFor']` die Namen. Noch nicht mit dem echten NAS getestet.
Die Versionen 0.9.0 bis 0.13.18 stehen in der README und in der Git-Historie.

Ortsordner: `stash.plan_places`, `Studio.unite_places`; `organize_nas` legt Fotos eines Ortes immer unter Ort/Datum ab (Wunsch des Nutzers).

## 0.14.1 (02.01.2027, Claude)

NAS-Paket 1.2.0: `nas/FotoSort/enable-remote.sh` trägt FotoSort anstelle von Gezeiten in den Website-Proxy ein (Port 8931 → 8098), Test `nas/test_proxy.py`. Basis muss Debian 11 bleiben (32-KB-Speicherseiten, Debian 12 startet nicht).
