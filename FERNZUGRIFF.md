# FotoSort unterwegs · Vorschau 1.1

## Neu in 1.1 · Nur unterwegs anmelden

Home am Windows-PC verlangt keine Kontoanmeldung. Die APK und das WD-Paket aus demselben Release installieren. Die Windows-Aktualisierung installiert beide nicht. Bei abweichendem Android-Signaturschlüssel die bisherige Vorschau-App vorher deinstallieren. Voraussetzungen für Docker und HTTPS stehen unten.

1. Das NAS legt beim ersten Start unter /mnt/HD/HD_a2 die privaten Verzeichnisse .fotosort-accounts und FotoSort-Handy-Backup an. Nicht als öffentliche Freigabe einrichten. Für den Kontomodus in .fotosort-accounts die Datei mail.json mit den eigenen Werten als Administrator hinterlegen. Leserecht nur für den Dienst (UID 65534, Modus 600). SMTP mit direktem TLS verwenden. Keine Zugangsdaten ins Repository schreiben. Beispiel mit Platzhaltern:

```json
{"host":"smtp.example.org","port":465,"sender":"fotosort@example.org","username":"fotosort@example.org","password":"SMTP-APP-PASSWORT","users":{"person@example.org":["gallery","upload"]}}
```

2. Nur im Voraus eingetragene Adressen in Kleinbuchstaben erhalten Zugang. gallery erlaubt allen so zugelassenen Konten dieselbe zeitlich freigegebene PC-Auswahl. upload erlaubt Sicherungen und das Hinzufügen zur Fotothek, auch ohne Lesefreigabe. Ohne mail.json gilt der bisherige Schlüsselmodus. Vor Aktivierung alte Schlüssel am PC beenden. Im Kontomodus sind die Schlüssel keine gültigen Anmeldedaten. Für die Galerie weiterhin eine Auswahl am PC veröffentlichen. Das Beenden der PC-Auswahl sperrt den Galerieabruf. Zum Sperren eines Kontos dessen Eintrag aus users entfernen.
3. APK → Servername ohne Port und E-Mail → Startpasswort anfordern. Das einmalige Passwort aus der Mail innerhalb einer Stunde oben eintragen, Startpasswort verwenden und das eigene Passwort zweimal angeben (mindestens 12 Zeichen). Fingerabdruck ist auf unterstützten Geräten mit hinterlegtem Finger optional und öffnet die bestehende Sitzung. Nach 24 Stunden ist die Passworteingabe erneut nötig.
4. Passwort vergessen in der APK oder Home → Einstellungen → Verbindungen → Unterwegs → eigenen HTTPS-Servernamen eingeben → Passwort zurücksetzen. Der Dienst sendet nur an die zugelassene Kontoadresse, frühestens alle zwei Minuten. Den Code wie bei der Erstanmeldung verwenden. Erst nach Bestätigung werden bisherige Sitzungen ungültig. Auch unter Einstellungen in der APK kann das Passwort geändert werden.
5. Home liest Registrierung, letzte Anmeldung, letzten Zugriff (minutengenau) und spätesten Sitzungsablauf aus .fotosort-status/activity.json in der NAS-Hauptfotothek. Gültige Sitzung bedeutet nicht zwingend online. Die Übersicht und der Galerie-Eingang sind für Leser dieser NAS-Freigabe sichtbar. Zugriff auf vertrauenswürdige Personen beschränken.

## Handy-Backup und Galerie

In der APK ausgewählte Bilder und Videos manuell übertragen. Kein automatischer Hintergrunddienst. Originale bleiben auf dem Handy, die App während der Übertragung offen lassen. Nur sichern legt Originalinhalte außerhalb der Fotothek ab. Für die Galerie dieselbe oder eine andere Auswahl am Handy separat bestätigen. Das ist eine eigene Kopie in Handy-Eingang und keine Freigabe im Internet. Beim nächsten NAS-Scan wird sie in Home eingelesen. Scanordner muss erreichbar sein. Videos in den Scanoptionen einschalten. Backup-Wiederherstellung über den NAS-Administrator, keine Wiederherstellung in der APK.

SHA-256 und Dateigröße werden geprüft, gleiche Inhalte pro Ziel nur einmal abgelegt, Dateinamen mit Prüfsumme und bereinigtem ursprünglichem Namen. Unterstützt sind JPEG, PNG, WebP, HEIC und gängige MP4/MOV-Varianten bis 1 GiB je Datei. Proxy-Limits können niedriger liegen. Ohne Mailkonfiguration in Home unter Fernzugriff den gesonderten Upload-Schlüssel erzeugen und in der APK unter Älterer Server verwenden.

## WD My Cloud EX2 Ultra mit OS 5

FotoSort übernimmt Ports und Zugang von Gezeiten: 8931 (HTTPS von außen) und 8098 (nur auf dem NAS). Vorhandene Portfreigaben für 8931 in Hub und Fritzbox bleiben gültig.

1. Gezeiten im WD-Dashboard unter Apps entfernen, falls es noch da ist. Solange es läuft, startet FotoSort nicht.
2. In FotoSort am PC muss die NAS-Hauptfotothek eingerichtet sein (Datei `.butchies-fotosort-id`). Standard ist die Freigabe „Alte Erinnerungen“. Für einen anderen Ordner den absoluten NAS-Pfad als einzige Zeile in `/mnt/HD/HD_a2/fotosort-root.txt` eintragen.
3. Aus dem [neuesten Release](https://github.com/Butchies/Butchies-FotoSort/releases/latest) `FotoSort-MyCloudEX2Ultra-OS5.bin` laden und im WD-Dashboard unter Apps manuell installieren. Docker muss laufen. Der erste Start braucht Internet und einige Minuten.
4. In PuTTY zusehen, bis `FERTIG. Adresse für die App: …` erscheint:

```
tail -f /mnt/HD/HD_a2/fotosort.log
```

5. Am Handy mit mobilen Daten `https://DEINE-ADRESSE:8931/fotosort/health` öffnen. Erwartet wird `FotoSort-1`. Diese Adresse ohne `https://` und Port in der App eintragen.

Der Zugang wird automatisch im HTTPS-Proxy der Website eingetragen (`https-proxy/fotosort.conf`), mit deren Zertifikat. Vorher wird `httpd-https.conf` nach `httpd-https.conf.vor-fotosort` gesichert, die alte `gezeiten.conf` heißt danach `gezeiten.conf.alt`. Lehnt Apache die Einstellung ab, wird alles zurückgesetzt. Website und Media Center bleiben unverändert. Beendet eine App-Installation den Proxy, startet FotoSort ihn wieder. Von Hand wiederholen:

```
sh /mnt/HD/HD_a2/Nas_Prog/FotoSort/enable-remote.sh
```

Das Image nutzt Debian 11, weil Debian 12 auf diesem NAS nicht startet. Debian 11 erhält seit September 2026 keine Sicherheitsupdates mehr.

## Medien freigeben

- Auf dem PC Bilder und Videos mit den Häkchen auswählen. **Einstellungen → Verbindungen → Fernzugriff · Android** öffnen und die Anzahl prüfen. Die Freigabe ersetzt den bisherigen Schlüssel. Den Schlüssel jetzt kopieren und vertraulich behandeln. Wer ihn besitzt, kann die Auswahl einschließlich Namen und Original-Metadaten abrufen.
- Der Index `.fotosort-remote.sqlite` enthält Namen, relative Pfade, Vorschaubilder, Ablaufzeit und den Hash des Schlüssels. Die NAS-Freigabe darf nur vertrauenswürdigen Benutzern zugänglich sein. Nach sieben Tagen endet der Zugriff, die Indexdatei bleibt bis zum Beenden oder Ersetzen erhalten. Der PC kann nach dem Freigeben ausgeschaltet werden.
- Die Auswahl wird beim Freigeben auf ausgeblendete, geschützte und getrennt geführte Personen geprüft. **Vor späterem Ausblenden die Freigabe beenden.** Die Freigabe ist eine Momentaufnahme. Eine nachträgliche Änderung im PC-Katalog beendet sie nicht. Laufende Übertragungen und bereits angezeigte Inhalte werden nicht zurückgerufen.
- `FotoSort-Android.apk` auf Android ab 8 installieren. Den eigenen NAS-Hostnamen und den Schlüssel eingeben. Der Hostname wird gespeichert, der Schlüssel nur im Arbeitsspeicher verwendet. Die App hat eine eigene Suche und Filter für Fotos und Videos. Bei RAW und anderen nicht direkt unterstützten Formaten erscheint die vorhandene Vorschau. Videowiedergabe hängt vom Gerät und Format ab. Keine Musikfreigabe oder Bearbeitung in dieser Vorschau.
- Unter Verbindungen jederzeit **Freigabe beenden**. Vor dem Entfernen des NAS-Pakets die Freigabe beenden. Der Proxy-Eintrag wird mit entfernt. Originale bleiben erhalten.

## Builds

Der Workflow baut mit Android SDK 35 und dem WDCommunity-OS5-Paketwerkzeug. Ohne GitHub-Secrets FOTOSORT_KEYSTORE (Base64) und FOTOSORT_STOREPASS entsteht ein einmalig signierter Vorschau-Build. Bei einem anderen Signaturschlüssel muss die Vorschau-App vor einem späteren Android-Update deinstalliert werden. Das Windows-Update ist davon unabhängig.
