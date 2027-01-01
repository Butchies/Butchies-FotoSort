# Butchies FotoSort
Windows-Entwicklungsversion 0.2.0 · Zielversion 1.0.0

## Bedienung
Ordner oder eingebundenes NAS auswählen. Der Scan durchsucht Unterordner lokal.
Im Filmstreifen ein Foto wählen, eine erkannte Gruppe auswählen und benennen.
Die Zuordnung ist ein Vorschlag. Namen gelten bis zum nächsten Scan.
Mehrere Bilder mit Strg oder Umschalt markieren. Ort und Datum eintragen und mit „Übernehmen“ für die gesamte Auswahl setzen.
Achtung, ein gefülltes Datum gilt dabei für alle ausgewählten Bilder. Die Metadaten bleiben unverändert.
Ziel außerhalb der Quelle wählen, Sortiermodus festlegen und Kopien bestätigen.
Bei Personensortierung werden alle benannten Personen des Fotos berücksichtigt.
JPG liegt direkt im Ziel, RAW im Unterordner RAW. Vorhandene Dateinamen werden übersprungen.

## Entwicklung
Python 3.12 x64 in einer virtuellen Umgebung verwenden.

    python -m pip install -r requirements.txt
    python prepare.py
    python -m unittest
    python desktop.py

prepare.py lädt YuNet 2023mar und SFace 2021dec aus dem OpenCV Zoo und prüft SHA-256. Modelllizenzen im Ordner models.
Der Windows-Build verwendet PyInstaller und Inno Setup 6. Die Modelle werden beim Build mitgeliefert.
Keine privaten Fotos, Gesichtsdaten oder Zugangsdaten einchecken.

## Noch offen
Dauerhafte Profile, Unsicherheitsprüfung, OCR, Sehenswürdigkeiten, Tagesabgleich,
GPS-Ergänzung, RAW-Metadaten, vollständige Einstellungen, Duplikatvergleich nach Inhalt,
individuelles Installerdesign und Windows-Abnahme. Webzugriff ist später geplant.

## Fotostudio 0.2.0
Die neun KI-generierten Beispielbilder zeigen den Einstieg und werden beim Scan entfernt.
Mit Strg+O einen eigenen Ordner öffnen. Gesichtsrahmen anklicken oder Strg+E drücken.
Kleine Gesichter unter 36 Pixeln in der Analyseansicht sind bei mehreren Treffern standardmäßig ausgeblendet und im Dialog verfügbar.
Doppelklick aufs Foto blendet die Werkzeuge ein. Doppelklick auf die Titelleiste oder F11 maximiert das Fenster.
Die Schieberegler oben öffnen die Einstellungen. Sortierung und Anzeige kleiner Gesichter werden lokal gespeichert.
