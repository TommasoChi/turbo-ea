# Workspace-Transfer

Workspace Transfer (**Admin → Einstellungen → Migration → Workspace Transfer**) überträgt Workspace-Inhalte zwischen Turbo-EA-Instanzen. So können Sie einen Workspace von Test nach Produktion übertragen und dabei die Verbindungen und Zugriffseinstellungen für gespeicherte Berichte und Ansichten jeder Umgebung beibehalten.

![Workspace-Transfer](../assets/img/de/58_workspace_transfer.png)

## Was übertragen wird und was lokal bleibt { #what-moves-and-what-stays-local }

| Bereich | Wird im ZIP übertragen | Bleibt in jeder Umgebung |
|---|---|---|
| Workspace-Daten | Kartentypen, Karten, Beziehungen, Kosten, Lizenzen, Diagramme, Dashboards sowie unterstützte Moduldaten und Anhänge | Karten- und Diagrammfavoriten, Auditprotokoll und KPI-Historie |
| Gespeicherte Berichte und Inventaransichten | Inhalt und Eigentümerreferenz öffentlicher oder geteilter Elemente. Neue Kopien sind privat und OData ist deaktiviert. | Private Elemente, Sichtbarkeit, Empfänger, Bearbeitungsrechte, Standardansichten und OData-Veröffentlichung |
| Benutzer | E-Mail, Anzeigename und Rolle zur Zuordnung von Eigentümerschaft und Zuweisungen | Passwörter und SSO-Identitäten |
| Workspace-Einstellungen | Währung, Geschäftsjahr, Datumsformat, Branding, aktivierte Sprachen, KI-Vorschlagstypen und Portfolio-Insights-Einstellung | SSO und Rollenzuordnungen, E-Mail, KI-Provider-Einstellungen, MCP, Selbstregistrierung sowie ServiceNow-Verbindungen und -Zuordnungen |
| Lokaler Betrieb | — | Zugangsdaten, Erweiterungsgeheimnisse, Markierungen geplanter Aufgaben sowie Update- und Erweiterungsbenachrichtigungen |

Admin- und Ops-Exporte verwenden dieselbe Regel. Existiert ein Bericht oder eine Ansicht bereits im Ziel, bleiben die lokalen Zugriffsrechte erhalten. Dieselben Ausschlüsse gelten beim Import älterer ZIP-Dateien. Für eine vollständige Wiederherstellung folgen Sie der [Backup-Anleitung](operations.md#backups).

[Diagramm zum Workspace-Transfer](../superpowers/specs/2026-12-11-workspace-transfer-local-data-design.md#what-travels)

## Was ist enthalten

Das ZIP-Bundle enthält eine Excel-Mappe mit einem Blatt je Bereich und einen Ordner `assets/` für Dateien wie Anhänge und Diagramme.

- **Metamodell** — Kartentypen und Beziehungstypen, einschließlich aller Custom-Felder, Subtypen, Sektionen und Übersetzungen.
- **Konfiguration** — Rollen, typspezifische Stakeholder-Rollen, Tag-Gruppen und Tags, berechnete Felder, EA-Prinzipien und Compliance-Regulierungen.
- **Einstellungen** — Währung, Datumsformat, Login-Branding, aktivierte Sprachen, Kartentypen mit KI-Vorschlägen und die Portfolio-Insights-Einstellung.
- **Benutzer** — E-Mail, Anzeigename, Rolle und Aktiv-Flag (verwendet, um Eigentümerschaft und Zuweisungen auf dem Ziel neu zu verknüpfen). Keine Passwörter oder SSO-Identitäten.
- **Kostenelemente** — der Katalog der Kostenelemente (Schlüssel, Bezeichnungen, Übersetzungen, Archiv-Kennzeichen) und die Kostenelemente jeder Anwendung oder IT-Komponente je Geschäftsjahr.
- **Lizenzkennzahlen und -typen** — die Blätter `LicenseMetrics` und `LicenseTypes` (die Typen jeder Kennzahl) sowie die Lizenzmengen jeder Anwendung oder IT-Komponente je Geschäftsjahr in `CardLicenses`. Ein Bundle, das vor den Lizenzkennzahlen geschrieben wurde, wird beim Import umgewandelt: Die Kennzahlen und die Kennzahl jedes Typs werden aus den Kartendaten im Bundle abgeleitet, und das alte Feld *Lizenzmodell* wird verworfen. Ein Bundle mit den neuen Blättern, das in eine ältere Instanz importiert wird, wird nicht abgelehnt, die ältere Instanz ignoriert die Blätter aber.
- **Inventar** — jede Karte (mit ihrer Hierarchie, ihrem Lifecycle und ihren Attributen), Karten-Tags und Beziehungen.
- **Karten-Kontext** — Stakeholder, Dokument-Links, Kommentare, Todos und Datei-Anhänge.
- **Moduldaten** — BPM (Prozessdiagramme, Elemente, Flow-Versionen, Assessments), PML (Statusberichte, geplante Budgets, Kostenelemente, Rechnungen, Risiken, Aufgaben, WBS, Abhängigkeiten), das GRC-Risikoregister (Risiken, Maßnahmen und Vorkommen, Kartenverknüpfungen), GRC-Compliance-Befunde mit ihren Analyseläufen, Architekturentscheidungen mit Verknüpfungen zu Freihand-Diagrammen und Statements of Architecture Work mit Bildern im Text, Freihand-Diagramme, Webportale und Umfragen.
- **Automatisierungsregeln** — die [Regeln](automations.md) aus **Admin > Automatisierungen**, wobei die Karten, Personen, Rollen und Schlagwörter, die sie nennen, auf ihre Kopien am Ziel zeigen. Jede Regel kommt **pausiert** an, egal welchen Zustand sie an der Quelle hatte. Eine Regel, die es am Ziel schon gibt, bleibt unverändert. Eine Regel, die etwas nennt, das es am Ziel nicht gibt, oder einen Host aufruft, den das Ziel nicht erlaubt, führt es in der Liste der Dinge zur Korrektur auf und lässt sich erst einschalten, wenn Sie das beheben. Die vollständige Adresse eines Webhooks steht in der Datei: behandeln Sie das Bundle entsprechend.
- **Öffentliche und geteilte Berichte und Inventaransichten** — Inhalt und Eigentümerreferenz werden übertragen. Neue Kopien sind privat. Bestehende Kopien behalten die Zugriffseinstellungen des Ziels.
- **Assets** — binäre Datei-Anhänge, Bilder im Text von Entscheidungen und SoAWs, Diagramm- und BPMN-XML sowie Logo/Favicon reisen als separate Dateien im `assets/`-Ordner des Bundles.

Der Abschnitt **Diagramme** enthält auch das gespeicherte Diagramm **Beziehungen zwischen Geschäftsobjekten**. Beim Import bleiben die Knotenpositionen erhalten, wenn Karten und Beziehungen auf dem Ziel neue IDs bekommen. Entwürfe verbleiben im Browser des Editors. Vorgemerkte Löschungen aus dem Inventar verbleiben in der ursprünglichen Bearbeitungssitzung.

Das Blatt **StakeholderRoles** enthält **Erforderlich** in `is_required`. Ein älteres Paket ohne diese Spalte erhält die Einstellung einer passenden Rolle im Ziel. Eine neu importierte Rolle ist dann optional. Beim Kartenimport dürfen erforderliche Rollen leer bleiben; die Qualitätsübersicht nennt diese Lücken.

## Was niemals enthalten ist

Kartentypen enthalten ihre Freigabeanforderungen. Draw.io-4.0-Zuordnungen umfassen Subtyp-Überschreibungen, Beziehungsrichtung und Zugriffsmodus. Studio-3.2-Viewpoints, Enterprise Objects und bevorzugte Formen bleiben am Ziel erhalten. Ein ausgelassener zugeordneter lokaler Subtyp bleibt erhalten. Der Draw.io-Versionsverlauf und native Einreichungsbelege bleiben lokal.

Jede Instanz behält die folgenden Daten. Auch beim Import älterer Bundles werden sie ignoriert.

- **Persönliche Auswahl** — Karten- und Diagrammfavoriten, private gespeicherte Berichte und private Inventaransichten.
- **Zugriff auf Berichte und Ansichten** — Sichtbarkeit, Empfänger, Bearbeitungsrechte, Standardansichten und OData-Veröffentlichung bleiben in der jeweiligen Instanz. Für neue Ansichten ist OData deaktiviert.
- **Zugriff und Verbindungen** — Single Sign-on und Verzeichnis-Rollenzuordnungen, Selbstregistrierung, MCP-Schalter, KI-Provider-Verbindung, sämtliche E-Mail-Einstellungen einschließlich öffentlicher URL in ausgehenden Nachrichten sowie ServiceNow-Verbindungen und -Zuordnungen.
- **Zustand der Automatisierungen** — die Einstellungen der Automatisierungen, die erlaubten Webhook-Hosts, die Signiergeheimnisse, das Aktivitätsprotokoll und welche Karten jede Regel bereits behandelt hat.
- **Zugangsdaten und Betriebszustand** — Passwörter, API-Schlüssel, Erweiterungsgeheimnisse, Markierungen geplanter Aufgaben sowie Update- und Erweiterungsbenachrichtigungen.
- **TurboLens-Analyseergebnisse** (Anbieteranalysen, Duplikat-Cluster, Modernisierungsbewertungen und gespeicherte Architekturbewertungen) und die KPI-Historie des Dashboards bleiben lokal. Führen Sie die Analysen im Ziel erneut aus. Compliance-Befunde werden übertragen.
- **Browser-lokaler Zustand** wird nicht übertragen. Die spontane Spaltenreihenfolge des Inventarras­ters liegt im lokalen Speicher des Browsers. Ein Spaltenlayout in einer öffentlichen oder geteilten Ansicht wird mit dieser übertragen.

## Exportieren

1. Öffnen Sie **Admin → Einstellungen → Migration → Workspace Transfer**.
2. (Optional) Aktivieren Sie **Archivierte Karten einschließen**, um archiviertes Inventar zum Bundle hinzuzufügen.
3. Klicken Sie auf **Bundle exportieren**. Ihr Browser lädt `workspace_export_<timestamp>.zip` herunter.

## Importieren

1. Öffnen Sie auf der **Ziel**-Instanz **Admin → Einstellungen → Migration → Workspace Transfer**.
2. Klicken Sie unter **Workspace importieren** auf **Bundle auswählen…** und wählen Sie die von Ihnen exportierte `.zip` aus.
3. Turbo EA parst das Bundle und zeigt eine **Probelauf-Vorschau** — eine Tabelle pro Sektion, die anzeigt, wie viele Entitäten erstellt, aktualisiert, übersprungen oder im Konflikt stehen würden. Es wird noch nichts geschrieben.
4. Überprüfen Sie die Vorschau und klicken Sie dann auf **Import anwenden**.

Wenn der Server während eines laufenden Imports neu startet, lassen Sie die Seite geöffnet, während sie die Verbindung wiederherstellt und den Transferstatus prüft. Wird eine Unterbrechung gemeldet, prüfen Sie den Workspace, klicken Sie auf **Verwerfen** und laden Sie das Bundle erneut hoch, um eine neue Vorschau zu erhalten.

Der Import ist **idempotent**: Metamodell und Konfiguration werden über den Schlüssel abgeglichen, Karten über die externe ID oder über Typ + Hierarchiepfad, und Benutzer über die E-Mail. Ein erneuter Import desselben Bundles ist sicher — bereits vorhandene Entitäten werden übersprungen statt dupliziert. Bestehende Built-in-Metamodell-Typen behalten ihre Identität; nur ihr editierbares Schema wird zusammengeführt. Das gilt auch für archivierte Karten im Bundle: Sie werden wiedererkannt statt erneut angelegt.

Beim ersten Import eines gespeicherten Diagramms **Beziehungen zwischen Geschäftsobjekten** kann es übernommen werden, wenn auf dem Ziel noch kein Diagramm dieser Art gespeichert wurde. Gibt es auf dem Ziel bereits ein gespeichertes Diagramm, bleibt es mitsamt seinen Positionen erhalten. Das gilt auch für ein leer gespeichertes Diagramm. Unter **Verweise** sehen Sie die Geschäftsobjekte oder Verknüpfungen, die beim Import nicht zugeordnet werden konnten. Ist auf dem Ziel bereits ein anderes führendes System für ein Geschäftsobjekt festgelegt, wird der Konflikt in den Ergebnissen für **Beziehungen** angezeigt. Die neue Verknüpfung behält ihre CRUD-Einstellungen.

### Die Vorschau lesen

- **Übersprungene Zeilen.** Eine Zeile wird übersprungen, wenn dieselben Daten bereits vorhanden sind oder lokal bleiben. Klappen Sie einen Abschnitt auf, um Gründe sowie Konflikt- oder Fehlermeldungen zu sehen.
- **Versionshinweis.** Die Vorschau zeigt, aus welcher Turbo-EA-Version das Bundle exportiert wurde, und warnt, wenn sie von der importierenden Instanz abweicht. Die Warnung ist rein informativ — der Import läuft trotzdem — aber Export und Import auf derselben Version ist der sicherste Weg.
- **Verweise folgen den Karten.** Karten, Beziehungen und Tags erhalten auf dem Ziel neue interne IDs. Alles, was auf sie verweist — die auf einem Diagramm gezeichneten Karten und Beziehungen, die verknüpften Karten und aufgerufenen Prozesse eines Prozessablaufs, Umfang und Filter eines gespeicherten Berichts, Ziele und Antworten einer Umfrage, der Tag-Filter eines Portals oder einer gespeicherten Ansicht, der Link einer Aufgabe — wird auf die IDs des Ziels übertragen. Klappen Sie einen Abschnitt auf, um die Aufschlüsselung **Verweise** zu sehen. Ein als *nicht im Paket* gezählter Eintrag verweist auf eine Karte, die in der Quelle archiviert oder gelöscht wurde, und bleibt unverändert; aktivieren Sie beim Export **Archivierte Karten einschließen**, um archivierte Karten und alles, was mit ihnen verknüpft ist, mitzunehmen.
- Das PML-Paket überträgt geplante Budgets, Kostenpositionen, Rechnungen, ihre Verknüpfungen, konfigurierte Felder und die Terminzuordnung. Die Vorschau meldet fehlende übergeordnete Datensätze und inkompatible Zuordnungen. Alte Kostenpositionen ohne Budget bleiben zuweisbar. Beim erneuten Import werden identische Zeilen übersprungen und Unterschiede gemeldet. Präzision und Format der Belegreferenzen bleiben erhalten.
- **Bundles aus einer früheren Version.** Ein vor Turbo EA 2.158.13 exportiertes Bundle enthält keine internen IDs. Seine Diagramme werden über Kartentyp und Namen neu verknüpft; die mit dem jeweiligen Diagramm verknüpften Karten unterscheiden dabei zwei gleichnamige Karten. Eine Form, die weiterhin zu mehreren Karten passt, bleibt unverändert und wird in den Meldungen genannt. Die übrigen Verweise eines solchen Bundles lassen sich nicht übertragen — exportieren Sie nach Möglichkeit erneut aus einer Quelle mit 2.158.13 oder neuer.
- **Einen früheren Import reparieren.** Wenn Sie ein Bundle mit einer früheren Version importiert haben und dessen Diagramme ihre Karten nun als gelöscht anzeigen, importieren Sie dasselbe Bundle erneut. Zeilen, die noch genau so sind, wie der erste Import sie hinterlassen hat, werden repariert und als *Zeilen aus einem früheren Import repariert* gezählt; seitdem Bearbeitetes bleibt unangetastet.

## Nach dem Import

- Konfigurieren Sie in einer neuen Instanz Anmeldung, E-Mail und KI-Verbindungen und entscheiden Sie, ob MCP und Selbstregistrierung aktiviert werden.
- Bestehende Konten behalten ihre Rollen. Neue Konten verwenden die angeforderte aktive Rolle oder ersatzweise Viewer. Gibt es keine aktive Ersatzrolle, wird das betroffene Konto übersprungen und gemeldet. Der Import erhält System- und Archivstatus der Viewer-Rolle am Ziel.
- Benutzer, die im Ziel noch fehlen, werden **deaktiviert** angelegt, da Passwörter nicht übertragen werden. Vorschau und Importergebnis zeigen ihre Anzahl; aktivieren Sie sie bei Bedarf unter **Admin → Benutzer**.
- **Die Eigentümerschaft folgt der E-Mail-Adresse.** Prüfen Sie das passende Konto auf zugewiesene Aufgaben und neue private Kopien öffentlicher oder geteilter Berichte und Ansichten. Bestehende Favoriten, private Berichte und Ansichten bleiben im Ziel erhalten.

## Von vorn beginnen

Es gibt kein eingebautes „Import rückgängig machen“. Um eine Zielinstanz zurückzusetzen und von Grund auf neu zu importieren, starten Sie sie einmal mit `RESET_DB=true` neu (löscht und erstellt alle Tabellen neu und führt anschließend das Seeding erneut aus), und setzen Sie den Wert **vor** dem nächsten Neustart wieder auf `RESET_DB=false`, damit Sie die frisch importierten Daten nicht löschen.

## Berechtigungen

Der Workspace-Transfer ist durch zwei dedizierte Berechtigungen geschützt, die beide Administratoren erteilt werden:

- `admin.export_workspace` — das Bundle exportieren.
- `admin.import_workspace` — einen Import in der Vorschau anzeigen und anwenden.

Nur Admin kann Änderungen am Organization-Organigramm, seinen Stakeholder-Zuweisungen oder Positionsrollen importieren. Workspace Transfer überträgt Positionsrollen und den Zustand verwaister Zweige. Fehlt einer Rolle im Bundle das Positionsrollen-Flag, wird es beim Import deaktiviert. Ein Import kann einen ausgesetzten Zweig weder für die Berechtigungsvererbung wieder verbinden noch die Aktivierung der Sichtbarkeitskegel im Ziel ändern. Wenn Sichtbarkeitskegel verfügbar sind, kann Admin die Vererbung eines verwaisten Zweigs wieder aufnehmen, indem er ihn im Organigramm ausdrücklich mit einem gültigen aktiven übergeordneten Element verbindet.
