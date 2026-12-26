# Eigene Erweiterung entwickeln

Mit einem signierten internen Paket können Sie diese Instanz um Funktionen ergänzen. Der Zugriff auf Store und Community ist standardmäßig deaktiviert. Enthält eine Erweiterung Backend-Code, wird dieser im Anwendungsprozess ausgeführt. Prüfen Sie den Quellcode und die angeforderten Berechtigungen, bevor Sie dem Unterzeichner vertrauen.

## Internes Paket vorbereiten

Gehen Sie vom [Beispielprojekt](https://github.com/TommasoChi/turbo-ea/tree/main/examples/extensions/local-hello) aus. Wählen Sie eine neue Kennung, die mit `local-` beginnt. Behalten Sie die Kennung und den Signaturschlüssel für spätere Updates bei. Benennen Sie installierte Pakete nicht um und verwenden Sie keine Kennung eines anderen Publishers.

Führen Sie die folgenden Befehle in einer isolierten Entwicklungsumgebung im Stammverzeichnis des Repositorys aus. Das Beispiel verwendet Python 3.12 und das Paket `cryptography`.

```bash
python scripts/extension-tools/teax.py keygen
```

Erzeugen Sie das Schlüsselpaar nur einmal. Bewahren Sie den privaten Schlüssel in einer sicheren Datei außerhalb des Repositorys auf. Hinterlegen Sie im Test-Backend unter `EXTENSION_LOCAL_PUBLIC_KEYS` nur den öffentlichen Schlüssel. Der private Schlüssel darf niemals in einem Image, einem Bundle, einem Screenshot oder einem Commit enthalten sein.

## Paket prüfen, erstellen und signieren

Setzen Sie `SIGNING_KEY_FILE` auf den Pfad zur Datei mit dem privaten Schlüssel. Wenn Sie mit einer Kopie des Beispiels arbeiten, passen Sie das Quellverzeichnis und den Namen der Ausgabedatei entsprechend an.

```bash
SRC=examples/extensions/local-hello
python scripts/extension-tools/teax.py lint "$SRC"
python -m pip wheel --no-deps -w "$SRC/wheels" "$SRC/backend"
python scripts/extension-tools/teax.py pack "$SRC" --key-file "$SIGNING_KEY_FILE" --out local-hello-1.0.0.teax
```

## Installieren und testen

1. Öffnen Sie auf der isolierten Instanz **Admin → Erweiterungen → Installiert**. Wählen Sie die signierte Datei aus und prüfen Sie die Vorschau.
2. Prüfen Sie vor der Installation die Kennung, die Version, die Berechtigungen und die Änderungen an vorhandenen Daten. Enthält das Paket Backend-Code, starten Sie nur das Test-Backend neu.
3. Erteilen Sie einer Testrolle die Berechtigung `ext.local-hello.view`. Testen Sie die Seite mit und ohne diese Berechtigung. Prüfen Sie bei Updates, ob die bisherigen Einstellungen und Daten erhalten geblieben sind.

Informationen zum Manifest, zum Backend-SDK 1.23, zum UI-SDK 1.48, zu API-Brücken und zur Fehlerbehebung finden Sie unter [Vertrauen und Installation](extensions.md#self-built-extensions) und in der [Entwicklerreferenz](https://github.com/TommasoChi/turbo-ea/blob/main/scripts/extension-tools/AUTHORING.md).

## In der Community-Bibliothek veröffentlichen {: #publishing-to-the-community-library }

Die Veröffentlichung ist optional und von der internen Installation unabhängig. Die öffentliche Bibliothek stellt eine Version 48 Stunden nach ihrer Annahme bereit. Ein Administrator muss den Katalog ausdrücklich aktivieren. Ein Datenpaket darf nur zulässige Daten hinzufügen. Für Code eines Publishers müssen Sie diesem Publisher gesondert vertrauen. Siehe [Community-Bibliothek](extensions.md#community-library).

Signieren Sie vollständige Erweiterungen mit Ihrem eigenen Schlüssel. Die Kennung `local-<publisher>--<name>` bindet das Paket an seinen Publisher. Bitten Sie den Betreiber, `<publisher>=<key>` in `EXTENSION_LOCAL_PUBLIC_KEYS` einzutragen, oder teilen Sie bei aktivierten Seitenfreigaben den Fingerabdruck über einen unabhängigen Kanal. Der Administrator prüft ihn, bevor er [dem Publisher vertraut](extensions.md#trusting-a-publisher). Autorisierung und Installation erfordern getrennte Entscheidungen.

Prüfen Sie bei fehlgeschlagener Signaturprüfung Community-Konfiguration, Schlüssel und Fingerabdruck. Ein Rückzug kann die Verteilung über den Katalog verhindern. Der Entzug des Vertrauens verhindert neue Installationen und Updates mit diesem Schlüssel. Beim Neustart prüft das Backend Signaturen erneut und behält die Daten nicht ladbarer Erweiterungen.
