# FotoSort unterwegs · Vorschau 1

## WD My Cloud EX2 Ultra mit OS 5

1. Im [Release 0.13.13](https://github.com/Butchies/Butchies-FotoSort/releases/tag/v0.13.13) die Datei `FotoSort-MyCloudEX2Ultra-OS5.bin` herunterladen. Die Windows-Version erhält das PC-Update separat.
2. Docker muss laufen. Die Standardfreigabe liegt auf dem NAS unter `/mnt/HD/HD_a2/Alte Erinnerungen`. Für ein anderes Verzeichnis den absoluten NAS-Pfad als einzige Zeile in `/mnt/HD/HD_a2/fotosort-root.txt` hinterlegen. Der ausgewählte FotoSort-Hauptordner muss bereits vom PC eingerichtet sein und die Datei `.butchies-fotosort-id` enthalten.
3. Im WD-Dashboard unter Apps das BIN-Paket manuell installieren und aktivieren. Der erste Start benötigt Internet für das Docker-Image. Bei Problemen `/mnt/HD/HD_a2/fotosort.log` prüfen. Der Server benötigt Lesezugriff für UID 65534 auf die freigegebenen Medien und den Index. Keine pauschalen Schreibrechte vergeben.
4. Lokal am NAS mit `curl -fsS http://127.0.0.1:18097/health` prüfen. Die erwartete Antwort ist `FotoSort-1`. Bei einem Container mit eigener Netzwerkschnittstelle funktioniert diese Loopback-Adresse nur im selben Netzwerk-Namespace. Das Setup setzt wie Gezeiten den Host-Netzwerkmodus voraus.

## Bestehenden HTTPS-Zugang ergänzen

Die eigentliche Serverinstallation ändert die gemeinsame Apache-Konfiguration nicht. Voraussetzung ist der funktionierende Gezeiten-Zugang mit gültigem Zertifikat auf Port 8931. Die bestehende Proxy-Konfiguration und Zertifikatsdateien vorab sichern. Im Verzeichnis `/mnt/HD/HD_a2/butchies-raucherstube/https-proxy` die tatsächlich geladene Gezeiten-Konfiguration prüfen. Im bestehenden TLS-VirtualHost für 8931 **vor** der allgemeinen ProxyPass-Regel für / die folgenden zwei Zeilen aus `nas/FotoSort/fotosort.conf` einfügen.

```apache
ProxyPass "/fotosort/" "http://127.0.0.1:18097/" timeout=240
ProxyPassReverse "/fotosort/" "http://127.0.0.1:18097/"
```

Keine zweite Listen-Direktive anlegen. Im laufenden Apache-Container zuerst `apachectl -t`, bei erfolgreicher Prüfung `apachectl -k graceful`. Bei Fehlern die Sicherung zurückspielen. Anschließend den normalen Gezeiten-Aufruf und `https://DEIN-SERVER:8931/fotosort/health` auch über Mobilfunk prüfen. Port 18097 bleibt intern. Keine zusätzlichen Routerfreigaben nötig, sofern 8931 bereits extern erreichbar ist. Die Adresse /fotosort/ ist eine Statusseite. Die Galerie läuft in der Android-App.

## Medien freigeben

- Auf dem PC Bilder und Videos mit den Häkchen auswählen. **Einstellungen → Verbindungen → Fernzugriff · Android** öffnen und die Anzahl prüfen. Die Freigabe ersetzt den bisherigen Schlüssel. Den Schlüssel jetzt kopieren und vertraulich behandeln. Wer ihn besitzt, kann die Auswahl einschließlich Namen und Original-Metadaten abrufen.
- Der Index `.fotosort-remote.sqlite` enthält Namen, relative Pfade, Vorschaubilder, Ablaufzeit und den Hash des Schlüssels. Die NAS-Freigabe darf nur vertrauenswürdigen Benutzern zugänglich sein. Nach sieben Tagen endet der Zugriff, die Indexdatei bleibt bis zum Beenden oder Ersetzen erhalten. Der PC kann nach dem Freigeben ausgeschaltet werden.
- Die Auswahl wird beim Freigeben auf ausgeblendete, geschützte und getrennt geführte Personen geprüft. **Vor späterem Ausblenden die Freigabe beenden.** Die Freigabe ist eine Momentaufnahme. Eine nachträgliche Änderung im PC-Katalog beendet sie nicht. Laufende Übertragungen und bereits angezeigte Inhalte werden nicht zurückgerufen.
- `FotoSort-Android.apk` auf Android ab 8 installieren. Den eigenen vertrauenswürdigen Gezeiten-Hostnamen und den Schlüssel eingeben. Der Hostname wird gespeichert, der Schlüssel nur im Arbeitsspeicher verwendet. Die App hat eine eigene Suche und Filter für Fotos und Videos. Bei RAW und anderen nicht direkt unterstützten Formaten erscheint die vorhandene Vorschau. Videowiedergabe hängt vom Gerät und Format ab. Keine Musikfreigabe oder Bearbeitung in dieser Vorschau.
- Unter Verbindungen jederzeit **Freigabe beenden**. Vor dem Entfernen des NAS-Pakets die Freigabe beenden und die zwei Apache-Regeln entfernen. Originale bleiben erhalten.

## Builds

Der Workflow baut mit Android SDK 35 und dem WDCommunity-OS5-Paketwerkzeug. Ohne GitHub-Secrets FOTOSORT_KEYSTORE (Base64) und FOTOSORT_STOREPASS entsteht ein einmalig signierter Vorschau-Build. Bei einem anderen Signaturschlüssel muss die Vorschau-App vor einem späteren Android-Update deinstalliert werden. Das Windows-Update ist davon unabhängig.
