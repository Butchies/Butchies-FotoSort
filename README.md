# Butchies FotoSort
Windows-Entwicklungsversion 0.14.1 · Zielversion 1.0.0

## 0.14.1 · NAS-Server übernimmt Gezeiten
Das NAS-Paket 1.2 benutzt die Ports von Gezeiten (8931 und 8098) und richtet den HTTPS-Zugang selbst ein. Uploads bis 1 GB. [Einrichtung](FERNZUGRIFF.md).

## 0.14.0 · Ausgeblendete Personen in eigenen Ordner
Außerdem: „Ortsordner vereinen“ holt „Ort · Zeitraum“-Ordner zurück nach Ort/Datum. Zusammengeführte Fotos eines Ortes bleiben im Ortsordner. Bilder und Videos ausgeblendeter Personen zeigt nur Einstellungen → Personen → Profil → „Bilder und Videos anzeigen“.
Beim Ausblenden einer Person bietet FotoSort an, alle ihre Dateien (auch Gruppenbilder) zu verschieben: Grundordner/Name/bisherige Ordnerstruktur. Grundordner unter Einstellungen → Personen wählbar, Vorgabe Alte Erinnerungen/Ausgeblendet/Personen. Bereits ausgeblendete Personen werden beim Start angeboten. Nichts wird überschrieben; nach dem Wiedereinblenden lassen sich die Dateien zurücklegen. Das Passwort schützt die Dateien im Explorer nicht.

## 0.13.18 · FotoSort unterwegs 1.1
Android und NAS mit getrenntem Handy-Backup und Galerie-Eingang. Optionales Mailkonto für unterwegs, Passwortwechsel, Zurücksetzen und Fingerabdruck. Home bleibt lokal ohne Login. Unter Einstellungen → Verbindungen → Unterwegs stehen Kontodaten und Mailanforderung. [Einrichtung und Grenzen](FERNZUGRIFF.md).

## 0.13.17 · Fortschritt und fehlende Orte
Fortschritt pro Arbeitsschritt mit Zähler, Prozent und Laufzeit. Bei unbekannter Gesamtzahl läuft der Balken ohne Prozent. Nach dem Scan neuer Medien mit fehlenden Orten lässt sich GPS einmalig über OpenStreetMap abgleichen. Unter Einstellungen → Orte ist die Prüfung auch später verfügbar. Ohne GPS nach Aufnahmetag und Ordner auswählen und einen Ort eingeben oder den Suchbegriff online prüfen. Ein eindeutiger Ort vom selben Tag ist nur ein Vorschlag. Fehlende Aufnahmedaten ergänzt FotoSort aus erkennbaren Kalenderdaten im Dateinamen oder im direkten Ordner. Der Dialog ändert nur den Katalog.

## 0.13.16 · Fotos dauerhaft drehen
Rechtsklick auf ein Foto oder eine Auswahl → 90° nach rechts oder links drehen. Auch direkt auf dem Bild einer Erinnerung. Bei JPEG ändert FotoSort die EXIF-Ausrichtung in der Originaldatei ohne erneute Bildkompression. Für andere Bildformate wird die Drehung lokal im Katalog gespeichert. Gesichtsfelder und Vorschaubilder drehen mit. Einstellungen → Darstellung → Ausrichtung der Hochkantbilder prüfen zeigt mögliche Korrekturen bei seitlichem blauem Himmel. Nur angehakte Vorschläge werden übernommen.

## 0.13.15 · Intensivsuche nur für offene Gesichter
Die normale Gruppierung läuft zuerst unverändert. Erst beim manuellen Personenscan werden anschließend übrig gebliebene auswertbare Gesichter einzeln mit bekannten Gruppen verglichen, einschließlich einer zweiten kontrastangepassten Ansicht, wenn möglich. Die 60-Prozent-Grenze gilt ausschließlich für diesen zweiten Durchgang. Unterhalb davon erscheint die Prüfung, ab 60 Prozent wird nur bei genügend Abstand zum zweitbesten Profil und ohne Konflikt zugeordnet. Gleichstände bleiben offen.

## 0.13.14 · Personen lernen und unsichere Gesichter prüfen
Nach einem manuellen Personenscan erscheinen auswertbare, noch unbekannte Gesichter unter 60 % Vergleichswert. Der Wert basiert auf SFace-Ähnlichkeit, nicht auf einer kalibrierten Wahrscheinlichkeit. Bei ähnlichen Gesichtern am selben Tag können ähnliche Farben im Haar- und Oberkörperbereich den Vergleich um höchstens 5 Prozentpunkte stützen. Nur eindeutig zu einem erkannten Gesicht passende manuelle Rahmen werden als lokale Referenz verwendet. Ganze Bilder oder Ordner sind keine Trainingsbeispiele. Überspringen gilt für den laufenden Durchgang. Unter Einstellungen → Personen lässt sich die Prüfung bis zum Programmende fortsetzen. Die eigenständige Android-Vorschau und das WD-Paket bleiben bei [0.13.13](https://github.com/Butchies/Butchies-FotoSort/releases/tag/v0.13.13).

## 0.13.13 · Fernzugriff als Vorschau
[WD-Server installieren, Apache einrichten und Android verbinden](FERNZUGRIFF.md). Eigenständige Android-App und WD-OS5-BIN im Release. Nur explizit freigegebene NAS-Medien, keine Schreiboperationen per App.

## 0.13.12 · Automatische Musikprojekte
Musik → Import oder für bestehende Ordner Musik → Abgleichen. In jedem gewählten Musikordner entstehen unter „FotoSort Musikprojekte“ geprüfte Kopien nach Titel / Sprache / Plattform / Version / Art / Bildformat. Dafür zusätzlichen Speicher einplanen. Einstellungen → Musik → Projektordner öffnen. Titelabgleich aus Tags, Dateinamen, Ordnern, lokal erkanntem Covertext und Strukturvergleich mit Covern und Videobildern. Mehrdeutiges unter „Zu prüfen“ per Rechtsklick korrigieren. Manuelle Zuordnungen bleiben erhalten. Nach Änderungen erneut abgleichen. Bereits erzeugte Kopien werden nicht gelöscht oder überschrieben. Der Player verwendet weiterhin die Quelldateien.

## 0.13.11 · Person für die gesamte Auswahl
Mehrere Bilder markieren, Rechtsklick auf ein markiertes Bild → Person markieren. Die Anzahl vor der Bestätigung prüfen. Das Profil wird jeder ausgewählten Datei einmal zugeordnet. Bestehende Gesichter bleiben erhalten. Bei einem einzelnen Foto weiterhin direkt den Gesichtsrahmen wählen.

## 0.13.10 · Namensvorschläge beim Zusammenführen auf dem NAS
Ordner auswählen und einen Vorschlag mit Ort, mehreren Orten oder eigenem Namen wählen. Von und Bis stammen aus den gültigen Aufnahmedaten der Auswahl und können für den Ordnernamen angepasst werden. Bei einem Tag erscheint das Datum einmal. Fehlende Angaben werden kenntlich gemacht. Die Vorschau zeigt den Zielpfad vor der Bestätigung.

## 0.13.9 · Personenordner und Musiksortierung
In Ordner einen oder mehrere Ordner anhaken und per Rechtsklick einer Person zuordnen. Die aktuell sichtbaren Dateien der jeweiligen Ordner erhalten eine Profilzuordnung ohne Gesichtsrahmen. Bestehende Gesichter und Originalpfade bleiben erhalten. Keine automatische Zuordnung späterer Neuzugänge.

Musik → Abgleichen ergänzt Sprachfassungen und Bildmaße. Lokale KI-Texterkennung für Cover unter Einstellungen → Musik. Sprachhinweise kommen aus Dateinamen, Ordnern, Metadaten und Texten. Keine Gesangstranskription. Im Songstudio und unter Plattformen die Sprache wählen. Rechtsklick → Datei zuordnen für manuelle Korrekturen. Export nach Plattform / Sprache / Version / Art / Format und Auflösung bei Bildern und Videos.

## 0.13.8 · Musik und Personenzuordnung
Unter Einstellungen → Musik die Startansicht per Miniatur wählen. Musikgalerie, Songstudio und Plattformen teilen sich einen lokalen Katalog. Einen eigenen Musikordner außerhalb des Fotoeingangs importieren. Vorschläge prüfen und per Rechtsklick bearbeiten. Der Player nutzt WebView2-Codecs. Ordner- und ZIP-Export kopieren Projektdateien ohne Upload. Originale bleiben unverändert.

Person markieren wählt ein einzelnes Gesicht vor. Bei mehreren Gesichtern den Rahmen anklicken. Ohne erkannten Rahmen ist eine Fotozuordnung möglich. Ausgeblendete Profile bleiben ausgeblendet. Geschützte Profile erfordern weiterhin die Freigabe.

## 0.13.7 · Flüssigere Anzeige und private Zuordnung
Filmstreifen mit sichtbaren Vorschaubildern und kleinem Vorlauf. Die Galerie aktualisiert bei der Auswahl nur betroffene Kacheln. Zuletzt geöffnete Originale werden begrenzt im Arbeitsspeicher gehalten. Wiederholte Auswahl und gleichbleibende Fenstergröße behalten den Zoom bei.

Person markieren zeigt auch ausgeblendete Profile. Geschützte Personen lassen sich im Dialog per Passwort für dieses Bild freigeben. Die Freigabe gilt höchstens drei Minuten und wird nach erfolgreicher Zuordnung verbraucht. Die übrige Galerie bleibt gesperrt. Fotos übernehmen die Sichtbarkeit zugeordneter Personen.

## 0.13.6 · Drag & Drop und Neustart
In Ordner auf der NAS-Hauptfotothek eine Kachel auf einen Zielordner ziehen. Im geöffneten Ordner einzelne oder angehakte Medien auf die durchsuchbare Zielzeile ziehen. Vor dem Verschieben Ziel und Anzahl prüfen. Nur die angezeigten Medien der Quellkacheln werden verschoben, Unterordner separat auswählen. RAW und Videos bleiben getrennt. Ort und Aufnahmedatum werden nicht geändert.

Der Updater wartet auf laufende Arbeiten, schließt FotoSort und startet die aktualisierte Version automatisch. Bei älteren Versionen muss FotoSort nach dem Download noch einmal selbst geschlossen werden.

## 0.13.5 · Personen, Filmstreifen und Fotoeditor
Person markieren zeigt alle verfügbaren Profile, einschließlich nummerierter Personen. Einen vorhandenen Rahmen anklicken oder einen neuen ziehen. Unter Einstellungen → Personen sind ausgeblendete Profile grau und per Rechtsklick verwaltbar. Gesperrte Personen bleiben bis zum Entsperren anonym. Die Sperre gilt für die Anzeige in FotoSort und verschlüsselt keine Dateien. Eigene Titelbilder liegen separat in der lokalen Datenbank.

Der Filmstreifen folgt der geöffneten Ansicht. Zurück oder Esc führt zur Galerie. Foto bearbeiten bietet einen verschiebbaren Vorher-Nachher-Vergleich, Filter, Stärke und manuelle Regler. Automatische Korrektur nutzt Helligkeitsverteilung und lokale KI-Gesichtserkennung zur Belichtungswahl. Bearbeitungen werden als neue JPEG-Datei neben dem Original gespeichert. Bei RAW werden keine Original-Metadaten übernommen.

Rechtsklick auf Ordner → Ordner ignorieren oder Einstellungen → Ordner und Formate. Ausnahmen gelten einschließlich Unterordner für lokale Scans, NAS-Import und NAS-Ordnung. Freigabe am selben Ort.

## 0.13.4 · NAS-Ordnung
Ordner zeigt Pfad, Ort und Aufnahmedatum oder Zeitraum. „NAS nach Ort ordnen“ verschiebt nach Bestätigung sichtbare Standardablagen in den Ortsordner, bei fehlendem Ort nach Ohne Ort/Datum. Das aktiviert diese Ablage auch für neue Importe. Eigene Ereignisordner bleiben erhalten. Die bisherige Sortierung bleibt unter Scan und Ordner wählbar.

„Ordner zusammenführen“ verschiebt die verfügbaren katalogisierten Medien direkt aus den ausgewählten Ordnern in einen gemeinsamen NAS-Ordner. Unterordner separat auswählen. RAW und Videos werden getrennt. Namenskonflikte werden nummeriert. Archiv, private Profile, eigene Personenordner und unerkannte Dateien bleiben außen vor. Vor großen Umzügen separat sichern. Bei Verbindungsabbruch kann die Rücknahme unvollständig sein.

## 0.13.3 · Personenlisten
Einstellungen → Personen zeigt ausgeblendete Profile mit Gesicht, Name, Bearbeiten und Wieder einblenden. Unter Namen bearbeiten kannst du alle zugänglichen Profile durchsuchen. Beim manuellen Markieren öffnet Namen ▾ die Liste verfügbarer Namen mit Vorschau.

## 0.13.2 · Galerieauswahl
Ein Klick setzt den Rahmen. Häkchen und Auswahlzähler erscheinen bei ausdrücklicher Auswahl über die Kästchen, Strg, Umschalt oder Alle auswählen. Einzelbildaktionen bleiben verfügbar.

## 0.13.1 · Schneller NAS-Start
Bei leerem Scanordner öffnet FotoSort den lokalen Katalog ohne NAS-Prüflauf. Nach einem unterbrochenen Import kann die Aktualisierung noch ausstehen. Unter Einstellungen → Speichern → NAS vollständig prüfen lassen sich die Prüfsummen manuell neu berechnen. Dabei bleiben Originale und Eingang unangetastet.

## 0.13.0 · Videos
Unter **Scan & Ordner** für bereits eingerichtete NAS-Importe einmal „Videos importieren“ aktivieren und bestätigen. Der bestehende Löschauftrag für Fotos wird damit auch auf erfolgreich geprüfte Videodateien und bytegleiche Dubletten erweitert. Die Videoansicht zeigt auch im Hauptordner vorhandene Clips. Ein Doppelklick startet den Windows-Standardplayer.

Der Scan berücksichtigt MP4, MOV, M4V, MTS, M2TS, AVI, MKV, WebM, 3GP, MPG und MPEG mit lesbarer Videospur. PyAV liest verfügbare Aufnahmezeit und eingebettete ISO-6709-Positionen. Videos liegen unter Ort / Datum / Videos. Stimmen Ort und Datum mit genau einem vorhandenen Fotoordner überein, erhält dieser den Video-Unterordner. Ereignisse und der gewählte Ordnermodus haben Vorrang. Bei fehlenden Angaben bleiben Ort oder Datum offen. Gesichts- und Schilderkennung beziehen sich auf das Vorschaubild.

Rechtsklick auf ein Video → Video einem Ordner zuordnen. Das verschiebt die Datei nach Bestätigung innerhalb der Fotothek in den Videos-Unterordner. Bei einem Tagesordner werden Ort und Tag im Katalog übernommen. Alternativ Namen, Ort und Datum bearbeiten, Person markieren oder GPS über Google Maps im Katalog ergänzen. Video- und Audiospuren werden nicht verändert. Für Sony-WLAN in Camera Transfer die Videoübertragung einschalten.
 
## 0.12.3 · Neue Bilder und Importoptionen
Unter Scan und Ordner Gesichter gruppieren und Orte zuordnen getrennt wählen. Die Einstellungen gelten für neue Aufnahmen. Ausgeblendete Profile erfordern weiterhin den Gesichtsabgleich. Bekannte GPS-Orte und der nächste verzeichnete Ort im Umkreis von fünf Kilometern dienen der Vorsortierung. Die Ortsnähe ist eine Schätzung. Ohne GPS werden lokale Vorschläge zur Bestätigung unter Einstellungen → Orte vorbereitet.

Neu erscheint auf neuen Bildern und Gruppen bis zur ausdrücklichen Auswahl. Der Kreis links oben wählt einzelne Fotos oder alle sichtbaren Bilder einer Gruppe aus. Öffnen eines Ordners reicht nicht zum Entfernen der Kennzeichnung. Nur neue Importe ab dieser Version erhalten das Kennzeichen.

## 0.12.2 · Fortschritt
Beim Scan und NAS-Startimport zeigt ein eigenes Fenster den aktuellen Schritt, Laufzeit und verfügbare Zähler. Prozentwerte gelten für den jeweiligen Schritt. Beim Suchen und Gruppieren ist die Dauer offen. Stoppen wartet auf laufende Dateizugriffe. Bereits übertragene Dateien bleiben erhalten. Die Zusammenfassung bleibt bis zum Schließen sichtbar.

## 0.12.1 · Sony-WLAN
Unter **Einstellungen → Verbindungen → Sony** startet das mitinstallierte, getrennte Open-Source-Programm [Camera Transfer 0.5.5 beta](https://github.com/dykomenko/camera-wifi-transfer/tree/90751f2692fcd2b7c04d2f069f8b1e980af4197a). Quellcode, Lizenz GPL-3.0 und Drittanbieterhinweise liegen unter CameraTransfer im Programmordner. Der Windows-Build erstellt das Programm separat aus dem festgelegten Quellstand. Für einen eigenen Build das dortige scripts/build.ps1 ausführen und den Inhalt des Paketordners einschließlich source vor Inno Setup unter CameraTransfer ablegen.

Die [α6000](https://helpguide.sony.net/mig/Z001924411/DE/contents/TP0000381043.html) und [RX100 II](https://helpguide.sony.net/gbmig/44659696/v1/de/contents/06/02/08/08.html) unterstützen „An Computer senden“. Mit diesen Modellen ist die offene Lösung experimentell. Kamera und PC ins gleiche Heimnetz bringen und jede Kamera gegebenenfalls einmal über USB koppeln. Den WLAN-Tab verwenden. Der separate Kartenmodus von Camera Transfer kann Dateien von einer Karte verschieben und ist für den WLAN-Import nicht erforderlich.

JPEG und ARW im Heimnetzmodus empfangen. Sobald die Übertragung abgeschlossen ist, in FotoSort den Empfangspfad aktualisieren und **Neue Fotos übernehmen** wählen. Bereits geprüfte Pfade werden je Fotothek anhand des Dateistands übersprungen. Dieser Import kopiert, ohne Dateien zu löschen. Einen eigenen Empfangsordner außerhalb der Fotothek und außerhalb des automatisch geleerten NAS-Eingangs verwenden. Alternativ den Empfangsordner von PlayMemories Home wählen. Sony-Software wird nicht mitgeliefert.

## 0.12.0 · Einstellungen → Verbindungen

1. Im eigenen [Google Cloud Projekt](https://console.cloud.google.com/auth/clients) die [Photos Picker API](https://console.cloud.google.com/apis/library/photospicker.googleapis.com) und die [Photos Library API](https://console.cloud.google.com/apis/library/photoslibrary.googleapis.com) aktivieren. OAuth-Zustimmungsbildschirm einrichten, bei Testbetrieb das eigene Google-Konto als Testnutzer hinzufügen.
2. OAuth-Client vom Typ **Desktop-App** erstellen, JSON herunterladen. Unter **Verbindungen → Desktop-JSON auswählen** lokal einlesen. Diese Datei niemals auf GitHub hochladen. **Mit Google verbinden** öffnet den Systembrowser. Beide Berechtigungen bestätigen. Der Rückruf erfolgt über 127.0.0.1. FotoSort speichert die Clientdaten und Anmeldetoken mit Windows-DPAPI im aktuellen Benutzerprofil. „Verbindung trennen“ versucht die Freigabe zu widerrufen und entfernt das lokale Token. Die Clientkonfiguration bleibt für erneute Anmeldung.
3. **Fotos bei Google auswählen** öffnen, im Browser abschließen und **Auswahl abgleichen** drücken. FotoSort lädt die ausgewählten unterstützten Fotos temporär herunter und vergleicht SHA-256 mit der Hauptfotothek. Videos werden übersprungen. Nur neue Dateien nach Bestätigung importieren oder Auswahl verwerfen. Nach erfolgreichem Import, Verwerfen oder regulärem Beenden werden temporäre Dateien entfernt. Google kann Standortdaten entfernen, identische Motive können verschiedene Dateiwerte haben.
4. Zum Hochladen Bilder in der Galerie auswählen und **Verbindungen** öffnen. Nach Bestätigung werden die gespeicherten Dateien mit eingebetteten Metadaten hochgeladen. Reine Katalogeinträge wie Personennamen werden nicht in die Dateien geschrieben. Bearbeitung und Papierkorb betreffen die lokale oder NAS-Fotothek. Zum Löschen bei Google separat „Google Fotos öffnen“ verwenden.

Kein automatischer Vollzugriff auf die Cloud und kein Überschreiben fremder Google-Originale. Die Verbindung verwendet die [Auswahl- und Upload-Berechtigungen](https://developers.google.com/photos/overview/authorization). Der Takeout-Vergleich bleibt auch ohne Anmeldung verfügbar.

## Automatischer NAS-Import
Unter **Scan & Ordner** oben den Scanordner für neue Fotos, unten den NAS-Hauptordner wählen. **Speichern und abgleichen** einmal bestätigen. Danach läuft der Import bei jedem Start. Die Galerie zeigt die NAS-Fotothek. Unter Einstellungen → Speichern lässt sich der automatische Abgleich deaktivieren. Die separate lokale Fotothek bleibt verfügbar.

**Achtung:** Nach erfolgreicher Übertragung löscht FotoSort die Quelldatei dauerhaft, auch wenn bereits eine bytegleiche Datei mit anderem Namen auf dem NAS liegt. Nach dem Verschieben ist das NAS möglicherweise die einzige Kopie. Separate Sicherung vorhalten. Keine synchronisierten Cloud-Ordner als Eingang verwenden. Die Datei .butchies-fotosort-id im Ziel dient der Wiedererkennung.

Bei neuen Eingängen gleicht FotoSort die NAS-Dateiliste ab. Nur für mögliche Dubletten gleicher Größe mit fehlendem oder geändertem Dateistempel wird der Inhalt neu gehasht. FotoSort speichert die SHA-256-Prüfsumme jeder bestätigten Übertragung vor dem Löschen der Quelle. FotoSort prüft Kopien vor der Umbenennung und liest Quelle und endgültiges Ziel vor dem Löschen erneut. Bestehende NAS-Dubletten bleiben unangetastet. Bei Namenskonflikten wird eine Nummer ergänzt. Unlesbare Fotos bleiben im Eingang.

Sortierung nach bekanntem Ort und Datum, alternativ Ort und Ordner. Fehlende Angaben ergeben „Ohne Ort“ und „Ohne Datum“. RAW erhält einen Unterordner, Hochzeiten behalten ihre Unterordner. Die NAS-Fotothek ist die Arbeitsgrundlage für weitere Bearbeitung. Die Freigabe darf selbst „Alte Erinnerungen“ heißen. Ausgeblendet und _FotoSort_Papierkorb bleiben ausgeschlossen.

## Personen, Momente und Google Fotos
Rechtsklick auf die Personenkachel → **Person ausblenden** blendet auch Gruppenbilder aus. Die lokalen Gesichtsmerkmale bleiben zur Erkennung neuer Treffer gespeichert. Einstellungen → Personen bietet das Wiedereinblenden. Die Zuordnung kann irren. Der Anzeigefilter ersetzt keinen Zugriffsschutz. Passwortsperre und Verschieben ins Archiv sind separate Aktionen.

Eine Erinnerung auf der Startseite öffnet die Diashow „Momente“ mit Pause, Blättern und Wechsel zum Tag. Unter Google Fotos einen entpackten Takeout-Ordner mit der Fotothek vergleichen. Der Vergleich ist schreibgeschützt und zeigt bis zu 50 fehlende Pfade. Keine direkte Cloud-Synchronisierung. Zum Löschen Google Fotos öffnen und dort die Auswahl prüfen.

## Bedienung
Ordner oder eingebundenes NAS auswählen. Der Scan durchsucht Unterordner lokal.
Im Filmstreifen ein Foto wählen, eine erkannte Gruppe auswählen und benennen.
Die Zuordnung ist ein Vorschlag. Namen bleiben bei weiteren Scans erhalten.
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

## Fotostudio 0.4.0
Die Einrichtung öffnet sich beim ersten Start. Danach wird die Fotothek lokal geladen.
Mit Strg+O einen eigenen Ordner öffnen. Gesichtsrahmen anklicken oder Strg+E drücken.
Kleine Gesichter unter 36 Pixeln in der Analyseansicht sind bei mehreren Treffern standardmäßig ausgeblendet und im Dialog verfügbar.
Doppelklick aufs Foto blendet die Werkzeuge ein. F11 schaltet das Vollbild um.
Das Zahnrad oben öffnet die Einstellungen. Sortierung und Anzeige kleiner Gesichter werden lokal gespeichert.

## WebView2 und Updates
Die Windows-App rendert studio.html im lokalen WebView2-Control. Keine externen UI-Ressourcen.
Bei fehlender Runtime startet Setup den signaturgeprüften Microsoft-Bootstrapper (Internet erforderlich).
Unter Einstellungen → Updates lässt sich die automatische Aktualisierung ausschalten.
Bei aktiviertem Schalter werden beim Start die neuesten stabilen Releases dieses Repositorys geprüft.
Nach Größen- und SHA-256-Prüfung wird FotoSort automatisch beendet, aktualisiert und wieder geöffnet. Der Hash stammt aus der GitHub-API. Das Setup ist nicht Authenticode-signiert.
Die automatische Veröffentlichung aus main setzt einen erfolgreichen Starttest der gebauten App voraus.
Für neue Versionen AppVersion, OutputBaseFilename und updates.VERSION gemeinsam erhöhen.

## 0.4.0 • Fenster und Galerie
Das Fenster startet ohne Windows-Titelleiste im Normalmodus. Rahmen an einer Kante oder Ecke ziehen, Doppelklick auf den Titel zum Maximieren oder Wiederherstellen. F11 wechselt ins Vollbild.
G wechselt zur Galerie, ein Doppelklick öffnet das Foto. Strg und Umschalt erweitern die Auswahl, Strg+A markiert alle Bilder. I öffnet Informationen. Rechtsklick bietet passende Aktionen, bei eigenen Fotos auch Explorer und Pfadkopie.
Unter Einstellungen → Darstellung lässt sich die Bildbreite von 100 bis 360 Pixeln wählen. Mit automatischer Anpassung ist dies ein Richtwert für die Spalten. Strg+Mausrad oder Strg+Plus/Minus verändert die Größe. Die Wahl bleibt gespeichert. Das Füllen der Fläche beschneidet nur die Vorschau.

## 0.5.1 • Ersteinrichtung und Fotothek
Der Quellordner ist erforderlich. Das Kopierziel kann später gewählt werden. Unterordner und Gesichtsanalyse sind separat wählbar.
Die lokale Datenbank unter %LOCALAPPDATA%\ButchiesFotoSort\library.sqlite enthält Vorschauen, Dateipfade, Gesichtsausschnitte als Koordinaten, Gruppen, Namen und Ortsangaben. Diese Dateien sind privat und gehören nicht ins Repository.
Der nächste Start stellt den letzten Stand ohne Scan wieder her. Weitere Scans ergänzen nur bisher unbekannte Dateipfade. Eigene Fotos werden dabei nicht verändert.
Die Suche nutzt Namen, Datei, Ordner, Datum und eingetragene Orte. Orte ohne Eintrag sind als „Ohne Ortsangabe“ gruppiert.

## Nur neue Bilder
Bekannte Pfade überspringt das Programm vor dem Einlesen. Auch bei einer geänderten Datei am selben Pfad bleibt der bisherige Eintrag bestehen. Kopien, Umbenennungen oder Verschiebungen unter einem neuen Pfad zählen als neu. Entfernte oder vorübergehend unerreichbare Bilder bleiben im Katalog. Ein abgebrochener Scan kann mit derselben Auswahl fortgesetzt werden.
Ab 0.5.1 speichert die lokale Datenbank zusätzlich Gesichtsmerkmale neuer Gruppen, um spätere Aufnahmen zuzuordnen. In Version 0.5.0 gab es diese Merkmale noch nicht. Alte Gruppen bleiben erhalten, werden nicht nachträglich analysiert und können daher bei neuen Bildern erneut auftauchen.

## 0.5.2 • Netzwerkpfade
Unter Einrichtung die UNC-Adresse direkt in Fotoordner oder Zielordner eingeben, z. B. \\NAS\Meine Fotos oder \\192.168.178.20\Bilder. Alternativ ein verbundenes Netzlaufwerk wählen. Die Freigabe muss im aktuellen Windows-Konto erreichbar sein. Anmeldedaten ggf. im Explorer eingeben. Im unteren Zielfeld mit Enter speichern oder direkt kopieren. Ein ungültiges Ziel bricht den Kopiervorgang ab.

## 0.5.3 • Netzlaufwerk
Ein NAS, das Pfade nicht auflösen oder Dateizeiten nicht setzen kann, blockiert das Programm nicht mehr. Gesperrte Unterordner werden übersprungen und am Ende gezählt.

## 0.5.4 • Freigabe wählen
Wird nur `\\NAS` ohne Freigabe eingegeben, zeigt „Fotothek erstellen“ die vorhandenen Freigaben zur Auswahl.

## 0.6.0 • Personenerkennung
Pro Person werden bis zu 20 Ansichten gemerkt. Gleicher Name vereint Gruppen. „Doppelte Personen zusammenführen“ steht unter Einstellungen → Personen. Farblose Steingesichter werden übersprungen; andere Statuen markiert man im Namensdialog als „keine Person“.
Rechtsklick auf Fotos: „Löschen“ verschiebt sie in `_FotoSort_Papierkorb` neben dem Original. Rechtsklick auf eine benannte Person: ausblenden mit Passwort (nur im Programm, kein Schutz der Dateien auf dem NAS). „Alle Personen neu erkennen“ behält vergebene Namen.
Nach Aktivierung der Online-Ortssuche in den Einstellungen erhalten Fotos mit GPS-Daten den Ortsnamen über OpenStreetMap (dafür werden die Koordinaten übertragen). Von Hand eingetragene Orte bleiben. Kartendaten © OpenStreetMap-Mitwirkende.
Rechtsklick: „Daten neu abgleichen“ liest Datum und GPS neu und sucht neue Fotos. „Ort als GPS in Datei eintragen“ schreibt die Ortsmitte in JPG-Dateien ohne GPS; Bild, Aufnahmedatum und übrige Angaben bleiben.

## Ort per KI (offline)
Für Fotos ohne GPS: Gebäude (Vergleich mit eigenen Fotos, deren Ort bekannt ist), Ortsschilder (RapidOCR und GeoNames, CC BY 4.0) und Aufnahmezeit (3 Stunden). Vorschläge gelten erst nach Bestätigung. Unbekannte Sehenswürdigkeiten ohne eigenes Vergleichsfoto werden nicht erkannt.

## 0.8.0 • Erst scannen, dann sortieren
Zuerst werden alle Gesichter aller Fotos gespeichert, danach gemeinsam zu Personen sortiert (`cluster.py`). Nur klare, direkt sichtbare Gesichter bilden Personen, und nur wenn sie auf mindestens 4 Fotos vorkommen (einstellbar unter Einstellungen → Personen, Neusortieren ohne neuen Scan). Als Titelbild wird das beste „Passbild“ genommen; per Rechtsklick auf die Person → „Titelbild wählen“ selbst bestimmbar. Bestehende Bibliotheken einmal „Nur Personen neu scannen“ oder „Alles neu einscannen“.

## 0.9.0 • Personen, Orte und Suche
[Amazon Photos](https://digprjsurvey.amazon.com/csad/help/node/G3BC9SVPPEVSB9T8?theme=light) beschreibt Gruppen ähnlicher Gesichter und [kombinierte Suchfunktionen](https://digprjsurvey.amazon.com/csad/help/node/GLSS4222BAQWWB3S). Die Hilfeseiten nennen keine konkreten Gesichtserkennungsmodelle. FotoSort verwendet lokal YuNet und SFace. Eine Gleichwertigkeit der Trefferquoten wurde nicht gemessen.

- Suche z. B. nach „Anna Jena 2025“ in beliebiger Reihenfolge. Alle Begriffe müssen in den Bilddaten vorkommen.
- Bei ähnlich starken Treffern für zwei Namen bleibt die Zuordnung offen. Schwächere Gesichter erhalten keinen Ersatznamen, wenn der beste Treffer im Bild bereits vergeben ist.
- Ortsvorschläge berücksichtigen auch den direkten Ordnernamen. Ohne nahe Referenz innerhalb von drei Stunden genügen mindestens drei übereinstimmende Aufnahmen desselben Tages. Bei widersprüchlichen Quellen entfällt der Vorschlag. Neue Vorschläge übernehmen keine Koordinaten eines anderen Fotos. Das Schreiben von GPS bleibt ein eigener Schritt.

## 0.10.0 • Startseite wählen
Nach Einrichtung des ersten Fotoordners öffnet sich die persönliche Startseite. Links lässt sich jederzeit zwischen Erinnerungen, klassischer Galerie, persönlicher Übersicht und freier Anordnung wechseln. Unter Darstellung lassen sich die sechs Bereiche einzeln verschieben oder ausblenden. Die Auswahl wird lokal gespeichert. Monatsalben und Tage basieren auf dem hinterlegten Aufnahmedatum, Erinnerungen öffnen alle sichtbaren Bilder desselben Tages. Die Ansicht Fotos zeigt die vollständige normale Galerie. Ein erneuter Scan ist für das Layout nicht erforderlich.

## 0.10.2 • Manuelle Zuordnung
Rechtsklick auf ein Foto → Person markieren. Rahmen aufziehen, Namen auswählen oder eingeben. Im gleichen Dialog lassen sich manuelle Markierungen einzeln entfernen. Die Zuordnung bleibt beim Neugruppieren erhalten und dient der Sortierung, ohne ein neues KI-Modell zu trainieren.

Rechtsklick → Ort zuordnen für ein Foto, eine Auswahl oder eine Ordnerkachel. Ordner umfassen direkt enthaltene sichtbare Fotos ohne Unterordner, unabhängig vom Suchfilter. Vorhandene Orte nur auf Wunsch ersetzen. Keine Änderung der Bilddateien.

## 0.10.3 • Ereignisse und Archiv
„Ort → Ordner“ erhält ab dem ersten Unterordner die vorhandene Struktur der ausgewählten Bilder, inklusive RAW. Bei „Hochzeit“ im Ordnernamen beginnt die Struktur ab diesem Ereignisordner, auch bei „Ort → Datum“. Mehrere Zielorte erfordern eine gemeinsame Zuordnung.

Rechtsklick auf eine Ordnerkachel → Ordner ausblenden. Bei Unterordnern kann vor der Bestätigung der gesamte Ereignisordner gewählt werden. Das verschiebt den Originalordner mit sämtlichen Dateien unterhalb der Fotoquelle nach Alte Erinnerungen / Ausgeblendet / Orte / Ort / Ereignis und entfernt die enthaltenen Bilder und Gesichtsdaten aus dem aktiven Katalog. Der Stammordner einer Quelle ist geschützt. Der Archivordner wird beim Scannen übersprungen und ist kein normales Kopierziel. Zum erneuten Import den Ordner im Explorer aus dem Archiv verschieben und neu scannen. Verschieben auf demselben Laufwerk erzeugt keine zweite Sicherungskopie.

Rechtsklick auf ausgewählte Fotos → Auswahl ausblenden. Als Ablage stehen unter Alte Erinnerungen / Ausgeblendet die Bereiche Personen / Name / Ort / Datum und Orte / Ort / Datum zur Wahl. RAW liegt im Unterordner RAW. Bei gleichen Dateinamen wird eine Nummer ergänzt. Nur eine gemeinsame benannte Person kann für die Auswahl gewählt werden. Gruppenfotos werden nur einmal verschoben und verlassen damit alle aktiven Gruppen. Die reine Anzeigesperre mit Passwort verschiebt keine Dateien. Die Archivdateien sind im Explorer sichtbar.

## 0.10.4 • Namen, Sortierung und Google Maps
Rechtsklick auf eine Ordnerkachel oder ein Foto zum Umbenennen des Originals. Der Scan-Stamm ist geschützt. Der vollständige Ordnerpfad erscheint beim Darüberfahren. Rechtsklick auf ein Datum unter Fotos oder Tage für einen eigenen Titel, die Ortszuordnung oder GPS. Tagesnamen gelten für dasselbe Datum in der Fotothek und verändern kein EXIF-Datum.

GPS für Auswahl, Ordner oder Tag öffnet einen Dialog. Google Maps im Browser starten, Rechtsklick auf den Punkt, oben die Koordinaten anklicken. Zurück in FotoSort „Koordinaten aus Zwischenablage einfügen“ wählen oder Strg+V drücken. FotoSort sendet beim Öffnen der Karte den eingegebenen Suchtext an Google, bei der optionalen Punktprüfung die Koordinaten. Erst nach Bestätigung werden JPG-Originale ohne GPS bearbeitet. Für RAW und bestehende GPS-Einträge wird nichts geschrieben.

## 0.10.5 • Einzelbild
Die Einzelbildansicht lädt das Original und passt es beim Öffnen, Foto- und Fensterwechsel vollständig in den verfügbaren Bereich ein. Mausrad über dem Bild zum Zoomen, linke Maustaste zum Verschieben. „Einpassen“, Doppelklick, 0 oder Escape im Zoom stellen die Gesamtansicht wieder her. Die Anzeige 1,00× bezieht sich auf das eingepasste Bild. Der Filmstreifen behält seine eigene Scrollfunktion.
