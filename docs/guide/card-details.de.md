# Kartendetails

Ein Klick auf eine beliebige Karte im Inventar öffnet die **Detailansicht**, in der Sie alle Informationen über die Komponente anzeigen und bearbeiten können.

![Kartendetailansicht](../assets/img/de/04_karten_detail.png)

<div id="kartenkopf" markdown="1">

## Kartenkopf { #card-header }

</div>

Der obere Bereich der Karte zeigt:

- **Typsymbol und -bezeichnung** — Farbcodierter Kartentyp-Indikator
- **Kartenname** — Inline bearbeitbar
- **Alias** — Der zweite Name der Karte, unter dem Titel angezeigt, wenn gesetzt. Über das Bearbeiten-Symbol am Titel lassen sich Name und Alias gemeinsam ändern. Aliasse werden von jedem Suchfeld berücksichtigt, sodass eine Karte über den in Ihrer Organisation tatsächlich verwendeten Namen gefunden wird.
- **Subtyp** — Sekundäre Klassifizierung (falls zutreffend)
- **Herkunfts-Chip** — Wird angezeigt, wenn die Karte nicht in der Weboberfläche erstellt wurde: **MCP** für eine Karte, die ein KI-Assistent über den [MCP-Server](../admin/mcp.md) angelegt hat, **API** für ein Skript oder eine Integration, **Erweiterung** für eine installierte Erweiterung, **System** für einen Hintergrundjob. Fahren Sie mit der Maus darüber, um zu sehen, wer die Karte wann erstellt hat — die Person bleibt der Ersteller; der Chip nennt den genutzten Kanal. Karten, die in der Weboberfläche erstellt wurden, sowie Karten, die vor der Erfassung des Kanals durch Turbo EA angelegt wurden, zeigen keinen Chip.
- **Genehmigungsstatus-Badge** — Entwurf, Genehmigt, Ungültig oder Abgelehnt
- **KI-Vorschlags-Schaltfläche** — Klicken, um eine Beschreibung mit KI zu generieren (sichtbar, wenn KI für diesen Kartentyp aktiviert ist und der Benutzer Bearbeitungsrechte hat)
- **Datenqualitätsring** — Visueller Indikator der Informationsvollständigkeit (0–100%). Fahren Sie mit der Maus darüber, um die drei Punkte zu sehen, die den Wert am stärksten erhöhen würden, jeweils mit der Punktzahl, die sie hinzufügen würde (zum Beispiel *Geschäftskritikalität ausfüllen +12,5%*). Klicken Sie darauf (oder fokussieren Sie ihn und drücken Sie die Eingabetaste), um die vollständige Aufschlüsselung als Bereich rechts auf der Seite zu öffnen, der beim Bearbeiten geöffnet bleibt: jeder noch auszufüllende Slot, sortiert nach seinem Beitrag, und eine Liste **Bereits berücksichtigt** mit allem, was vorhanden ist. Jedes noch auszufüllende Element ist ein Link: Ein Klick öffnet den Abschnitt, in dem es ausgefüllt wird, **im Bearbeitungsmodus** und mit fokussiertem Feld (oder den Dialog **Beziehung hinzufügen** für den Beziehungstyp, den Tag-Editor oder das Hinzufügen-Formular des Tabs **Stakeholder**); der Bereich bleibt geöffnet. Ohne das Recht, diesen Teil der Karte zu bearbeiten, öffnet der Link den Abschnitt nur und scrollt dorthin. Solange ein Pflichtfeld leer ist, bleibt der Wert bei 0%; die Aufschlüsselung nennt diese Felder und zeigt, wie hoch der Wert ohne sie wäre. Schließen Sie den Bereich mit der Schaltfläche **Schließen** in seiner Kopfzeile; Ihr Browser merkt sich, ob er geöffnet ist, sodass er auch bei der nächsten Karte noch da ist. In einem Fenster, das schmaler als 900 px ist, öffnet er sich stattdessen als Seitenleiste, die sich schließt, wenn Sie einem ihrer Links folgen.

![Bereich mit der Datenqualitäts-Aufschlüsselung](../assets/img/de/63_karte_datenqualitaet_aufschluesselung.png)

Wenn Sie ein **Datenobjekt** erstellen, wählen Sie einen der für diesen Kartentyp konfigurierten Untertypen aus. Diese Auswahl steht auch zur Verfügung, wenn Sie ein Datenobjekt aus der Hierarchie, über einen Vorgänger oder Nachfolger, aus einer Beziehungszelle im Inventar oder über ein ArchiMate-Element erstellen.

Wenn ein Administrator den [TurboRPG-Modus](../admin/settings.md#turborpg-gamified-data-quality) (gamifizierte Datenqualität) aktiviert, wird jedes Speichern, das den Wert erhöht, wie ein Lebenspunkte-Gewinn in einem Spiel gefeiert: Ein leuchtendes **+X%** verlässt den gerade gespeicherten Abschnitt, fliegt zum Wert und trifft ihn – der Ring blitzt und leuchtet auf, seine Füllung wächst auf den neuen Wert, und die Zahl zählt hoch. Sobald Sie am Kopfbereich vorbeigescrollt haben, hält eine unter der oberen Leiste angeheftete schmale Wertungsleiste den Wert im Blick, und der Zuwachs landet stattdessen dort. Klicken Sie auf den Wert der Leiste – den Chip mit dem Pfeil –, um dieselbe Aufschlüsselung wie beim Ring zu öffnen. Das Erreichen des grünen Bereichs (80%) und von 100% sind Meilensteine mit einem kurzen Konfettiregen. Das Leeren oder Entfernen von Daten spielt die abgeschwächte Umkehrung ab: Ein rotes **−X%** fliegt vom Wert zurück zum Abschnitt, und die Leiste leert sich und zählt herunter, ohne Aufblitzen und Konfetti. Ist in Ihrem Betriebssystem reduzierte Bewegung aktiviert, fliegt nichts; Sie sehen stattdessen ein statisches **+X%** oder **−X%**.
- **Aktionsmenü** — Archivierungs-, Lösch- und Freigabeaktionen. Enthält außerdem **Diese Karte beobachten**, wenn der Kartentyp eine Observer-Rolle definiert. Bei Organization-Karten kann dies nur Admin verwenden.

### Eigenes Logo

Karten eines Typs, der dies erlaubt, können ein eigenes **Logo** anstelle des
allgemeinen Typ-Symbols tragen — eine Anwendung für SAP, Kafka oder Jira zeigt
dann das Zeichen des jeweiligen Produkts. Wiedererkennbare Logos machen ein
Inventar deutlich schneller erfassbar, vor allem für Personen, die es lesen und
nicht pflegen.

Fahren Sie mit der Maus über das Symbol oben links auf der Karte und klicken
Sie darauf, um das Bild **hochzuladen**, zu **ersetzen** oder zu **entfernen**.
Das Typ-Symbol verschwindet dabei nicht: Es wandert als kleines Abzeichen in
die Ecke des Logos, sodass weiterhin auf einen Blick erkennbar bleibt, um
welche Art von Karte es sich handelt.

- **Zulässige Formate** — PNG, JPEG, WebP oder GIF, bis 1 MB. SVG wird nicht
  akzeptiert, da es Skripte enthalten kann.
- **Wo es erscheint** — im Kartenkopf, in der optionalen Spalte **Logo** im
  [Inventar](inventory.md) und in jedem veröffentlichten Webportal, das auf
  diesem Kartentyp basiert.
- **Ohne Logo** — die Karte greift wie bisher auf ihr Typ-Symbol zurück.

Logos stehen für Kartentypen zur Verfügung, für die eine Administratorin oder
ein Administrator sie aktiviert hat; standardmäßig sind das Anwendung und
IT-Komponente. Siehe [Metamodell](../admin/metamodel.md).

Klicken Sie auf das Logo und wählen Sie **Markensymbol wählen…**, um aus einem
integrierten Satz von mehreren tausend Markenzeichen auszuwählen — suchen Sie das
Produkt nach Namen und wählen Sie es aus; eine Bilddatei ist nicht nötig. Mit
**Hochladen** verwenden Sie stattdessen eine eigene Datei. Ein über
[MCP](../admin/mcp.md) verbundener KI-Assistent kann Logos auf demselben Weg in
großer Zahl setzen und holt das Zeichen selbst, wenn ein Produkt nicht im Satz
enthalten ist.

Dasselbe Menü steht in der Spalte **Logo** im [Inventar](inventory.md) zur
Verfügung — mit der Maus über eine Logo-Zelle fahren und klicken —, sodass sich
eine frisch importierte Landschaft mit Marken versehen lässt, ohne jede Karte
zu öffnen. Das geschieht bewusst Karte für Karte: Logos werden weder beim
Ausfüllen nach unten noch in der Massenbearbeitung angeboten.

### Genehmigungsworkflow

Karten können einen Genehmigungszyklus durchlaufen:

| Status | Bedeutung |
|--------|-----------|
| **Entwurf** | Standardstatus, noch nicht überprüft |
| **Genehmigt** | Überprüft und von einer verantwortlichen Person akzeptiert |
| **Ungültig** | War genehmigt, wurde aber seitdem bearbeitet — erneute Überprüfung nötig |
| **Abgelehnt** | Überprüft und abgelehnt, Korrekturen erforderlich |

Wenn eine genehmigte Karte bearbeitet wird, ändert sich ihr Status automatisch auf **Ungültig**, um anzuzeigen, dass eine erneute Überprüfung erforderlich ist. Das Archivieren einer übergeordneten Karte hat dieselbe Wirkung auf alle genehmigten untergeordneten Karten, die dabei in der Hierarchie verschoben werden. Alle Personen mit einer Stakeholder-Rolle auf der Karte werden benachrichtigt — mit Ausnahme derjenigen, die die Änderung vorgenommen hat — und der Wechsel wird auf dem Tab **Verlauf** der Karte festgehalten. Eine Aktion, die mehrere Karten betrifft, etwa eine Massenbearbeitung, sendet jeder Person eine einzige Zusammenfassung statt einer Benachrichtigung pro Karte.

**Wer darf freigeben?** Ein Administrator oder ein wirksam Verantwortlicher mit Freigaberecht kann eine lesbare Karte freigeben. Ein Verantwortlicher einer Organisation kann sie nur freigeben; Ablehnung oder Zurücksetzen erfordert einen Administrator. Weitere standardmäßige Freigebende hängen vom Kartentyp ab.

| Karte | Zusätzliche freigebende Person |
| --- | --- |
| Application oder IT Component | Zugewiesener Technical Application Owner bzw. Technical Component Owner |
| Initiative | Direkt zugewiesener Projektmanager |
| Business Process oder Business Context der Untertypen Process oder Value Stream | BPM Admin |
| Business Context der Untertypen Customer Journey oder Business Product (Service) | Zugewiesener Business Owner |

Das Freigabemenü zeigt Ihre verfügbaren Aktionen. Erfüllte Anforderungen verleihen keine Freigaberechte.

#### Was die Genehmigung blockieren kann { #what-can-block-approval }

Alle anwendbaren Pflichtattribute müssen ausgefüllt sein. Jede Pflichtrolle braucht eine direkt zugewiesene aktive Person mit gültigem Zugriff. Fehlende Angaben kosten nur ihr Gewicht, verhindern aber auch bei 100 % die Freigabe. Ergänzen Sie die im Freigabemenü genannten Angaben und versuchen Sie es erneut.

Eine Karte kann erst genehmigt werden, wenn sie für ihren Kartentyp vollständig genug ist:

- **Pflichtbeziehungen** und **Pflicht-Tag-Gruppen** müssen immer vorhanden sein. Eine geplante Beziehung erfüllt eine Pflichtbeziehung, eine beendete nur bei einer Karte, die selbst ihr End of Life erreicht hat (siehe [Wann eine Beziehung gilt](#when-a-relation-applies)).
- Wo Ihr Administrator sie für den Kartentyp eingeschaltet hat (siehe [Genehmigungsanforderungen](../admin/metamodel.md#approval-requirements)), muss jedes **Pflichtfeld** ausgefüllt sein und der **Datenqualitätsscore** einen Mindestprozentsatz erreichen.

Fehlt etwas, ist **Freigeben** deaktiviert und das Menü nennt fehlende Beziehungen, Tag-Gruppen, Pflichtfelder oder Qualitätspunkte. Jeder Eintrag führt zur passenden Stelle. Sind die Anforderungen erfüllt, können Berechtigte freigeben. **Ablehnen** und **Auf Entwurf zurücksetzen** überspringen die Vollständigkeitsprüfung; jede Aktion erfordert weiterhin eine Berechtigung.

Hat der Kartentyp einen Mindestscore und liegt die Karte darunter, zeigt die [Aufschlüsselung der Datenqualität](#kartenkopf) eine zusätzliche Zeile, die angibt, was die Genehmigung erfordert und wie viele Punkte noch fehlen (zum Beispiel *Genehmigung erfordert 70% (noch 12 Punkte)*).

Diese Anforderungen werden nur im Moment der Genehmigung geprüft. Eine genehmigte Karte bleibt genehmigt, wenn ihr Score später sinkt oder ihr Administrator die Anforderungen verschärft. Das Bearbeiten einer genehmigten Karte setzt sie weiterhin auf **Ungültig**, wie oben beschrieben, und sie muss die Anforderungen dann erfüllen, um erneut genehmigt zu werden.

## Detail-Tab (Hauptansicht)

Der Detail-Tab ist in **Abschnitte** gegliedert, die pro Kartentyp von einem Administrator neu angeordnet und konfiguriert werden können (siehe [Karten-Layout-Editor](../admin/metamodel.md#card-layout-editor)).

Eine geöffnete Karte hält sich selbst aktuell: Wenn ein anderer Benutzer, eine Integration oder eine Automatisierung sie ändert, zeigt die Seite die neuen Werte nach kurzer Zeit ohne Neuladen an. Das gilt für die eigenen Felder der Karte (einschließlich aus ihren Beziehungen abgeleiteter Datumsangaben) und für die Abschnitte **Beziehungen**, **Hierarchie** und **Herkunft**. Ein Abschnitt, den Sie gerade bearbeiten, bleibt unberührt, bis Sie speichern oder abbrechen, und zieht danach nach. Die Tabs – Verlauf, Stakeholder, Kommentare und die übrigen – zeigen den Stand zum Zeitpunkt des Öffnens; wechseln Sie zurück zum Tab oder laden Sie die Seite neu, um spätere Änderungen zu sehen. Wenn eine solche Änderung ändert, was Sie gerade sehen, nennt eine kurze Meldung am unteren Seitenrand, was sich geändert hat und, wenn es sich feststellen lässt, wer es geändert hat – zum Beispiel *Jane Doe hat Lebenszyklus und Kosten & Eigentümerschaft aktualisiert*, *Lebenszyklus wurde aktualisiert* oder *Die Beziehungen dieser Karte wurden aktualisiert* – und ihre Schaltfläche **Anzeigen** öffnet den geänderten Abschnitt und scrollt dorthin. Hat die Seite mehrere Änderungen auf einmal nachgezogen (nachdem Sie die Bearbeitung eines Abschnitts beendet, zum Browser-Tab zurückgekehrt sind oder die Verbindung wiederhergestellt wurde), nennt sie niemanden. Ihre eigenen Änderungen lösen sie nie aus.

### Beschreibungsabschnitt

- **Beschreibung** — Rich-Text-Beschreibung der Komponente. Unterstützt die KI-Vorschlagsfunktion zur automatischen Generierung
- **Zusätzliche Beschreibungsfelder** — Eine Administratorin kann beliebige eigene Felder eines Kartentyps dem Abschnitt Beschreibung zuordnen; dieser Abschnitt kann daher weitere Felder neben der Beschreibung selbst enthalten
- **Links** — Eine Webadresse (`http://` oder `https://`) in der Beschreibung, in einem beliebigen Textfeld, einem Kommentar oder einer Aufgabe wird zu einem Link, der sich in einem neuen Tab öffnet

### Lebenszyklusabschnitt {: #lifecycle-section }

Das Lebenszyklusmodell verfolgt eine Komponente durch fünf Phasen:

| Phase | Beschreibung |
|-------|-------------|
| **Planung** | In Erwägung, noch nicht begonnen |
| **Einführung** | Wird implementiert oder bereitgestellt |
| **Aktiv** | Derzeit in Betrieb |
| **Auslauf** | Wird außer Betrieb genommen |
| **Lebensende** | Nicht mehr in Gebrauch oder unterstützt |

Jede Phase verfügt über eine **Datumsauswahl**, damit Sie festhalten können, wann die Komponente in diese Phase eingetreten ist oder eintreten wird. Ein visueller Zeitleistenbalken zeigt die Position der Komponente in ihrem Lebenszyklus.

Wenn Ihr Administrator [Lebenszyklusphasen](../admin/metamodel.md#lifecycle-stages) für den Kartentyp konfiguriert hat, zeigt **Aktuelle Phase**, wo sich die Karte heute befindet. Wählen Sie beispielsweise **Testphase**, solange das Go-live-Datum noch nicht feststeht. Die aktuelle Phase und die Zeitplandaten werden getrennt gespeichert. Wird die aktuelle Phase einer genehmigten Karte geändert, wird ihr Genehmigungsstatus auf **Ungültig** gesetzt, damit die Karte erneut geprüft werden kann.

Liegt das Datum einer Phase nach dem einer folgenden Phase — zum Beispiel **Auslauf** nach **Lebensende** —, erscheint neben diesem Datum ein Warnsymbol, und beim Bearbeiten steht derselbe Hinweis unter dem Feld. Es ist nur ein Hinweis: Die Daten lassen sich trotzdem wie eingegeben speichern.

Ein Info-Symbol neben jeder Phase auf der Zeitleiste erklärt, was die Phase bedeutet – fahren Sie darüber, um die Definition zu lesen. Es zeigt eine Standarderklärung, sofern Ihr Administrator sie nicht geändert hat, um die Nutzung der Phase in Ihrer Organisation zu beschreiben, oder entfernt hat. Die Zeitleiste mit ihren Symbolen bleibt beim Bearbeiten der Daten sichtbar. Die Texte werden unter **Admin → Metamodell → Lebenszyklusphasen** festgelegt (siehe [Lebenszyklusphasen](../admin/metamodel.md#lifecycle-phases)).

**Automatisch gesetzte Daten** — Eine installierte Erweiterung kann einige Lebenszyklus-Daten einer Karte selbstständig aktuell halten, zum Beispiel aus den Daten der Beziehungen der Karte. Eine solche Phase trägt auf der Zeitleiste einen Chip **Automatisch**; fahren Sie darüber, um zu sehen, welche Erweiterung sie setzt. Beim Bearbeiten des Abschnitts ist das Datumsfeld dieser Phase ausgegraut, und nur die anderen Phasen lassen sich ändern. Deren Datumsauswahlen werden in Reihenfolge mit den automatischen Daten gehalten (ein Hinweis unter dem Feld sagt das), und beim Speichern kann Turbo EA ein von Ihnen eingegebenes Datum verschieben, damit es in Reihenfolge mit einem automatischen bleibt. Sind alle Phasen automatisch gesetzt, hat der Abschnitt keine Schaltfläche zum Bearbeiten. Dieselben Daten lassen sich auch nicht per Tabellenimport, REST-API oder KI-Assistent ändern: Ein Import lässt sie unverändert und meldet, wie viele er übersprungen hat, die anderen lehnen mit einer Meldung ab, die die Erweiterung nennt. Die Sperre gilt nur, solange die Erweiterung aktiviert und lizenziert ist — siehe [Von einer Erweiterung gesetzte Lebenszyklus-Daten](../admin/extensions.md#lifecycle-dates-set-by-an-extension).

**Lebenszyklen der Beziehungen** — Haben einige Beziehungen der Karte eigene Daten (siehe [Wann eine Beziehung gilt](#when-a-relation-applies)), endet der Lebenszyklusabschnitt mit einem Block **Lebenszyklen der Beziehungen**. Er legt sie mit der Karte selbst auf eine gemeinsame Zeitachse: Die oberste Zeile, **Diese Karte**, zeigt die eigenen Phasen der Karte, darunter ist jede Beziehung ein schlanker Phasenbalken, gruppiert unter ihrem Verb, wie es von dieser Karte aus gelesen wird (zum Beispiel *wird genutzt von*). Eine gestrichelte Linie **Heute** läuft über alle Zeilen, sodass Sie auf einen Blick sehen, welche Beziehungen geplant sind, welche gelten und welche beendet sind – und ob die Beziehungen der Karte zu ihren eigenen Phasen passen. Die Kopfzeile zählt die geltenden, geplanten und beendeten Beziehungen. Jede Zeile nennt die andere Karte (ein Klick öffnet sie) mit demselben Chip wie der Beziehungsabschnitt und zeigt ein Warnsymbol, wenn die Beziehung nach dem **End of Life** dieser Karte noch gilt. Wo Sie Beziehungen verwalten dürfen und der Beziehungstyp den Lebenszyklus verfolgt, bearbeitet die Uhr neben einer Zeile deren Daten; eine hier oder im Beziehungsabschnitt vorgenommene Änderung erscheint sofort an beiden Stellen. Beendete Beziehungen sind hinter **Beendete anzeigen** eingeklappt, und eine lange Liste zeigt mit **Alle anzeigen** zunächst die ersten acht Zeilen. Eine Karte ohne datierte Beziehungen zeigt keinen solchen Block. Der Block erscheint auch im Seitenpanel der Karte.

![Lebenszyklen der Beziehungen im Lebenszyklusabschnitt einer Karte](../assets/img/de/106_karte_beziehungslebenszyklen.png)

### Benutzerdefinierte Attributabschnitte

Abhängig vom Kartentyp werden Sie zusätzliche Abschnitte mit **benutzerdefinierten Feldern** sehen, die im Metamodell konfiguriert sind. Feldtypen umfassen:

- **Text** — Freitexteingabe
- **Mehrzeiliger Text** — Freitexteingabe, die Zeilenumbrüche beibehält und als automatisch wachsendes Textfeld dargestellt wird
- **Zahl** — Numerischer Wert
- **Kosten** — Numerischer Wert, angezeigt mit der konfigurierten Währung der Plattform. Kostenfelder werden Benutzern angezeigt, deren Rolle die Berechtigung `costs.view` besitzt (im Rolleneditor unter **Costs** aufgeführt), sowie den Stakeholdern einer Karte, wenn ihre [Stakeholder-Rolle](../admin/metamodel.md) dies **card.view_costs** gewährt. Alle anderen sehen stattdessen *Eingeschränkt* und können den Wert nicht ändern. Das Beobachten einer Karte macht ihre Kosten nicht sichtbar
- **Boolean** — Auswahl aus einer Ja/Nein-Liste, **Keine** leert das Feld; angezeigt als grüne *Ja*- oder blaue *Nein*-Marke, — wenn nicht gesetzt
- **Datum** — Datumsauswahl
- **URL** — Klickbarer Link (validiert für http/https/mailto)
- **Einfachauswahl** — Dropdown mit vordefinierten Optionen
- **Mehrfachauswahl** — Mehrfachauswahl mit Chip-Anzeige

Wo Ihr Administrator einen **Hilfetext** für ein Feld verfasst hat, erscheint neben seiner Bezeichnung ein Info-Symbol: Fahren Sie darüber (oder erreichen Sie es per Tab-Taste), um zu lesen, was das Feld bedeutet. Beim Bearbeiten des Abschnitts steht dasselbe Symbol neben dem Feld. Im Inventar zeigt auch das Darüberfahren über die Spaltenüberschrift des Felds den Text an.

Als **berechnet** markierte Felder zeigen ein Badge und können nicht manuell bearbeitet werden — ihre Werte werden durch [vom Administrator definierte Formeln](../admin/calculations.md) berechnet.

<div id="kostenabschnitt-anwendung-und-it-komponente" markdown="1">

### Kostenabschnitt (Anwendung und IT-Komponente) { #costs-section-application-and-it-component }

</div>

Anwendungen und IT-Komponenten erfassen ihre Kosten als Liste von **Kostenelementen** (zum Beispiel Lizenzen, Hosting, Support), nicht als einzelne eingetippte Zahl. Eine grüne **Time Travel**-Zeile oben im Abschnitt **Kosten** wechselt über sechs Geschäftsjahre: die vier vor dem aktuellen, das aktuelle und das **Forecast**. Darunter zeigt je Geschäftsjahr ein gestapelter Balken, wie sich das Jahr auf die Elemente verteilt, mit dem Forecast oben, dem ältesten Jahr unten und der Jahressumme am Ende des Balkens. Das gewählte Jahr ist hervorgehoben, die anderen sind abgedunkelt.

- **TCO** — Die Gesamtbetriebskosten des Jahres sind die Summe seiner Elemente. Sie werden nie von Hand eingegeben.
- **Diagramm und Kacheln** — Die Kacheln zeigen nur das gewählte Jahr. Jedes Element hat eine Kachel mit seinem **Jahresbetrag** und **Verlängerungsdatum**; eine Verlängerung innerhalb von 90 Tagen wird orange dargestellt. Kosten sind immer jährlich.
- **Hinzufügen und Bearbeiten** — Ein Element wird in einem Dialog hinzugefügt, bearbeitet oder gelöscht. Die Elemente stammen aus dem Katalog, den ein Administrator unter [Metamodell → Kostenelemente](../admin/metamodel.md#kostenelemente) verwaltet.
- **Anbieter** — Der Dialog hat ein optionales Feld **Anbieter**: der Lieferant, an den dieses Element gezahlt wird, einer pro Element. Die Liste bietet die aktiven Anbieter, die Sie lesen können und die mit dieser Karte, einer ihrer übergeordneten Karten oder einer ihrer Unterkarten verknüpft sind. Wählen Sie **Keiner**, um das Feld zu leeren. Ein Anbieter, der später archiviert oder getrennt wurde, bleibt am Element, bis Sie ihn ändern, und Sie können auf diesem Element weiterhin einen Betrag speichern. Ein Anbieter, den Sie nicht lesen können, wird nicht angezeigt, und Speichern entfernt ihn nie. Der Bericht [Laufende Kosten](reports.md#cost-report) kann nach diesem Feld gruppieren.
- **In Forecast kopieren** — Kopiert die Elemente des angezeigten Jahres in das Forecast-Jahr, um einen Plan auf Basis der aktuellen Zahlen zu beginnen. Der Anbieter wandert mit dem Element.

**Ein neues Geschäftsjahr.** Wechselt das Geschäftsjahr und hat eine Karte für das neue aktuelle Jahr noch keine Kosten, zeigt der Abschnitt die Elemente des Vorjahres als **nicht bestätigt**, mit vorgerückten Verlängerungsdaten. Sie bleiben so, bis jemand sie bestätigt oder einen Betrag ändert. Forecast und vergangene Jahre greifen nie auf ein anderes Jahr zurück.

**Wer Kosten sehen und bearbeiten darf.** Die Kosten einer Karte **ansehen** können Sie, wenn Ihre Rolle die Berechtigung `costs.view` besitzt (und der Kartentyp für Sie nicht gesperrt ist) oder wenn Sie auf dieser Karte eine Stakeholder-Rolle haben, die **card.view_costs** gewährt. Die Rolle **Beobachter** tut das nicht, und eine beliebige andere Stakeholder-Rolle genügt nicht. Kosten **bearbeiten** können Sie, wenn Sie sie sehen können und entweder Ihre Rolle `costs.edit` besitzt oder Sie eine Stakeholder-Rolle haben, die **card.edit_costs** gewährt; **card.edit** allein erlaubt das Bearbeiten von Kosten nicht mehr. Die integrierte Rolle **Kostencontroller** ist dafür gedacht: Sie liest die Karte und verwaltet ihre Kosten, sonst nichts. Mitglied und BPM-Admin besitzen `costs.view` nicht mehr, und standardmäßig besitzen nur Administratoren `costs.edit` (siehe [Benutzer & Rollen](../admin/users.md)). Ein Kostencontroller verwaltet die Kostenpositionen der Karte und, bei einer Initiative, ihr PPM-Budget und ihre Kostenzeilen; die eigenen Felder der Karte, etwa Budget und Ist-Kosten einer Initiative, zu ändern erfordert weiterhin **card.edit**.

Ohne dieses Recht ist jedes Feld vom Typ **Kosten** (zum Beispiel die jährlichen Kostenfelder einer Anwendung, Budget und Ist-Kosten einer Initiative, die Kosten eines Anbieters) auf der Kartenseite schreibgeschützt, der Erstellungsdialog bietet es nicht an, und Inventar-Raster und Massenbearbeitung machen es nicht bearbeitbar. Ein per Massenbearbeitung, Import, API, Umfrage-Übernahme oder Rollback gesendeter Wert behält den gespeicherten Wert (beim Erstellen wird er weggelassen); die übrigen Felder der Karte werden weiterhin gespeichert. Kostenattribute an Beziehungen sind nicht betroffen.

Das Feld **Jährliche Gesamtkosten** (`costTotalAnnual`) der Karte wird aus den Elementen des aktuellen Jahres abgeleitet und ist schreibgeschützt: Raster, Tabellenimport, Drag-Fill, API, MCP, ServiceNow und LeanIX können es nicht mehr setzen, und ein gesendeter Wert wird überschrieben. Eine Karte ohne Kostenelemente hat ein leeres Kostenfeld, nicht 0. Initiativen und Anbieter behalten ihre gewöhnlichen Kostenfelder.

<div id="lizenzabschnitt-anwendung-und-it-komponente" markdown="1">

### Lizenzabschnitt (Anwendung und IT-Komponente) { #licensing-section-application-and-it-component }

</div>

Der Abschnitt **Lizenzierung** erfasst Jahr für Jahr, wie viele Lizenzen die Karte vertraglich hat und wie viele tatsächlich genutzt werden. Er steht neben den Kosten und hat dieselbe grüne **Time Travel**-Zeile über sechs Jahre: die vier vor dem aktuellen, das aktuelle und das **Forecast**-Jahr. Alles im Abschnitt bezieht sich auf das gewählte Jahr.

Eine Karte hat die **Paare** *Kennzahl: Typ* (zum Beispiel *Benutzer: Admin* oder *Installationen: Prod*), die dem gewählten Jahr hinzugefügt wurden. Es gibt keine Einstellung auf Kartenebene zum Anhaken: Ein Paar existiert in einem Jahr, sobald Sie es hinzufügen.

![Lizenzabschnitt](../assets/img/en/104_card_licensing.png)

- **Balken** — Jedes Paar ist ein horizontaler Balken, gruppiert unter einer Überschrift je Kennzahl, sodass Benutzer nur mit Benutzern und Installationen nur mit Installationen verglichen werden. Die Segmente **Ist** und **Verfügbar** werden gestapelt: 100 lizenziert und 80 genutzt zeigen 80 Ist + 20 Verfügbar. Überverbrauch wird vollständig angezeigt: 120 genutzt bei 100 lizenziert zeigen 120 Ist und keine verfügbaren Lizenzen. Ein unbekannter Ist-Wert zeigt eine neutrale Zuteilung **Lizenziert**, ohne null Nutzung oder volle Verfügbarkeit anzunehmen. Die Balken haben abgerundete Enden, wie die Kostenbalken. Am Ende des Balkens steht der Verbrauch als **Ist / Lizenziert (%)** in derselben neutralen Farbe wie die Kostensummen; den Status zeigt der Chip neben dem Namen der Kennzahl. Ein Paar ohne Werte zeigt **keine Daten**.
- **Status** — Ein Chip oben gibt den Status der Karte für das Jahr an, und jede Kennzahl hat einen eigenen Chip: **Konform**, **Nahe am Limit** (ab 80 %), **Überlizenziert** (Ist über Lizenziert) oder **Keine Ist-Daten**. Eine Karte ohne Paar im Jahr hat **Keine Ist-Daten**. Das Forecast-Jahr hat keinen Status.
- **Verlauf** — Klicken Sie auf einen Balken oder auf den Chip des Paares unter dem Diagramm, um den **Verlauf** dieses Paares unter den Balken zu öffnen: seine lizenzierten und tatsächlichen Mengen für das aktuelle Jahr, die vier davor und das Forecast-Jahr (nur lizenziert), wobei die übrigen Paare abgeblendet sind. Klicken Sie erneut auf das Paar oder auf ein anderes, um den Verlauf zu schließen oder zu wechseln.
- **Lizenz hinzufügen** — Wählen Sie zuerst die **Kennzahl**, dann einen **Lizenztyp** dieser Kennzahl. Archivierte Kennzahlen und Typen sind nicht wählbar, und Paare, die das Jahr schon hat, werden nicht erneut angeboten. Das Paar wird nur dem gewählten Jahr hinzugefügt. Öffnen Sie ein Paar, um seine Mengen zu bearbeiten, oder leeren Sie es, um das Paar aus diesem Jahr zu entfernen, ohne andere Jahre zu berühren. Bleibt **Ist** leer, bedeutet das „keine Daten“, was etwas anderes ist als 0.
- **Forecast** — Das Forecast-Jahr nimmt nur die lizenzierte Menge auf. **Lizenziert nach Forecast kopieren** im Dialog kopiert die lizenzierte Menge des angezeigten Jahres.

Kennzahlen und Lizenztypen stammen aus dem Katalog, den ein Administrator unter [Metamodell → Lizenztypen](../admin/metamodel.md#lizenztypen) verwaltet.

**Ein neues Geschäftsjahr.** Hat eine Karte für das neue aktuelle Jahr noch keine Lizenzdaten, zeigt der Abschnitt die Paare des Vorjahres mit ihren lizenzierten Mengen, **abgeblendet** dargestellt und als **nicht bestätigt** markiert, ohne Ist-Menge, sodass ein neues Jahr nie den Verbrauch des letzten erbt. Sie bleiben so, bis jemand das Jahr bestätigt (**Bestätigen**) oder eine Menge ändert.

**Wer Lizenzen sehen und bearbeiten darf.** Sie können Lizenzen **ansehen**, wenn Ihre Anwendungsrolle Ihnen für den Kartentyp die Berechtigung `licenses.view` gewährt oder Ihre Stakeholder-Rolle auf der Karte `card.view_licenses` gewährt. Observer hat diese Berechtigung standardmäßig nicht. Zum **Bearbeiten** benötigen Sie außerdem `licenses.edit` oder eine Stakeholder-Rolle, die Ihnen auf dieser Karte `card.edit` gewährt. Standardmäßig besitzen nur Administratoren `licenses.edit`. Eine Änderung erscheint im Tab Verlauf als **Lizenzen aktualisiert**, nennt die betroffenen Paare (*Kennzahl: Typ*), aber nicht die Mengen, und kann nicht zurückgerollt werden.

### Hierarchieabschnitt

Für Kartentypen, die Hierarchie unterstützen (z.B. Organisation, Geschäftsfähigkeit, Anwendung):

- **Übergeordnete Karte** — Die übergeordnete Karte in der Hierarchie (klicken zum Navigieren)
- **Untergeordnete Karten** — Liste der untergeordneten Karten (klicken zum Navigieren)
- **In neuem Tab öffnen** — Übergeordnete Karte, untergeordnete Karten und Brotkrumen sind Links: Klicken Sie mit der mittleren Maustaste oder mit Strg/Cmd darauf (oder per Rechtsklick → *In neuem Tab öffnen*), um diese Karte in einem neuen Browser-Tab zu öffnen, während die aktuelle Karte geöffnet bleibt
- **Nach Untertyp gruppieren** — Hat eine Karte viele untergeordnete Karten verschiedener Untertypen (zum Beispiel Geschäftsbereiche, Regionen und Teams unter einem Unternehmen), werden sie automatisch in einklappbare Untertyp-Abschnitte mit Anzahl gruppiert; ein abschließender Abschnitt **Kein Untertyp** sammelt nicht klassifizierte Karten. Mit dem Gruppieren/Listen-Schalter neben der Anzahl der **untergeordneten Karten** wechseln Sie zwischen gruppierter und einfacher Ansicht.
- **Hierarchie-Brotkrumen** — Zeigt den vollständigen Pfad von der Wurzel zur aktuellen Karte
- **Verbindungstyp** — Wenn eine Administratorin Verbindungstypen für diesen Kartentyp konfiguriert hat, lässt sich jede Eltern-Kind-Verbindung benennen — zum Beispiel eine Tochtergesellschaft als *Vertrieb* und eine andere als *Verkauf*. Die Bezeichnung gehört zur untergeordneten Karte: Auf der übergeordneten Karte steht sie neben jeder untergeordneten Karte, auf der untergeordneten neben ihrer übergeordneten. Wird eine Karte entfernt oder auf die oberste Ebene verschoben, entfällt ihre Bezeichnung; die Änderung wird im Tab **Verlauf** festgehalten.

### Beziehungsabschnitt

Zeigt alle Verbindungen zu anderen Karten, gruppiert nach Beziehungstyp. Für jede Beziehung:

- **Name der verwandten Karte** — Klicken zum Navigieren zur verwandten Karte. Mit der mittleren Maustaste oder Strg/Cmd-Klick (oder per Rechtsklick → *In neuem Tab öffnen*) wird sie stattdessen in einem neuen Browser-Tab geöffnet — dasselbe funktioniert in der Liste **+N in Unterelementen**, in den Lineage-Listen und in der Hover-Karte eines Stakeholders
- **Beziehungstyp** — Die Art der Verbindung (z.B. «nutzt», «läuft auf», «hängt ab von»)
- **Beziehung hinzufügen** — Klicken Sie auf **+**, um den Dialog für diese Beziehung zu öffnen. Er listet passende Karten während der Eingabe auf (die besten Treffer zuerst, weitere werden beim Scrollen geladen) und blendet bereits verknüpfte Karten aus; eine Beschriftung nennt ihre Anzahl. Ein Klick auf eine Karte verknüpft sie sofort, und sie erscheint oben als Chip — ein Klick auf das **×** macht diese Zuordnung rückgängig. Der Dialog bleibt geöffnet, sodass Sie beliebig viele hinzufügen können; auf dem Smartphone öffnet er im Vollbild. Beziehungen ohne eigenen Abschnitt erreichen Sie über die Schaltfläche **Beziehung hinzufügen** am Ende des Abschnitts. Wenn der verknüpfte Typ hierarchisch ist — Business Capability, Organisation und Ähnliches —, zeigt der Dialog ihn als eingerückten Baum statt als alphabetische Liste, sodass Sie eine Teilfähigkeit über ihren Zweig auswählen können. Bei der Suche bleiben die übergeordneten Karten eines Treffers als Kontext sichtbar, und nicht auswählbare Karten (bereits verknüpft, gerade hinzugefügt oder die Karte selbst) bleiben ausgegraut an ihrem Platz, damit die Ebenen ringsum weiterhin stimmen. Verfolgt der Beziehungstyp den Lebenszyklus, können Sie die hinzugefügten Beziehungen über einen eingeklappten Block **Beziehungsdaten** im Dialog datieren: Die Daten gelten für jede Karte, die Sie danach hinzufügen, und eine Änderung aktualisiert die bereits in diesem Durchgang hinzugefügten Beziehungen (leere Daten bedeuten: gilt immer).
- **Sortierung** — Verwandte Karten werden alphabetisch nach Namen aufgelistet
- **Beziehung entfernen** — Klicken Sie auf das Löschsymbol, um eine Beziehung zu entfernen
- **Nach Untertyp gruppieren** — Enthält ein Beziehungsabschnitt viele verwandte Karten, werden sie automatisch in aufklappbare Untertyp-Gruppen (jeweils mit Anzahl) gruppiert, mit einer abschließenden Gruppe **Kein Untertyp** für nicht klassifizierte Karten. Über den Umschalter in der Abschnittsüberschrift wechseln Sie zwischen gruppierter und flacher Ansicht.
- **Mit Unterelementen verknüpfte Karten** — Hat eine Karte Unterelemente, zeigt jede Beziehungsgruppe einen Chip **+N in Unterelementen** mit der Anzahl der weiter unten in der Hierarchie verknüpften Karten — etwa die Anwendungen an den Unterfähigkeiten einer Fähigkeit. Ein Klick öffnet eine schreibgeschützte Liste, in der jede Zeile das Unterelement nennt, das die Verknüpfung hält (eine über mehrere Unterelemente erreichte Karte erscheint einmal, mit allen Herkünften). Gezählt werden nur Karten, die nicht bereits in der Gruppe darüber stehen. Zum Ändern einer Verknüpfung öffnen Sie das zugehörige Unterelement. Die Liste ist in aufklappbare Untertyp-Abschnitte gegliedert, sodass der Untertyp einmal pro Abschnitt statt in jeder Zeile genannt wird. Innerhalb eines Abschnitts stehen Karten, deren Lebenszyklusphase Aufmerksamkeit erfordert, zuerst (Ende der Lebensdauer, dann Auslaufphase); die Phase jeder Karte erscheint als farbiger Punkt neben ihrem Namen — der Name der Phase wird beim Überfahren mit der Maus angezeigt.

![Beziehungsgruppen mit dem Chip für Unterelemente](../assets/img/de/59_karte_unterelemente_chip.png)

![Über Unterelemente verknüpfte Karten, nach Untertyp gruppiert](../assets/img/de/60_karte_unterelemente_beziehungen.png)

#### Wann eine Beziehung gilt {: #when-a-relation-applies }

Eine Beziehung kann einen eigenen **Lebenszyklus** tragen – dieselben fünf Phasen wie eine Karte (Planung, Einführung, Aktiv, Auslauf, End of Life). Er dient für Sachverhalte, die nur für einen Zeitraum gelten: eine globale Anwendung, die mehrere Organisationen ab unterschiedlichen Zeitpunkten nutzen, oder eine Organisation, die eine Anwendung nächstes Jahr abschaltet, während andere weitermachen. Eine Beziehung ohne Daten gilt einfach, wie jede Beziehung bisher.

- **Daten festlegen** – wenn ein Administrator **Lebenszyklus verfolgen** für den Beziehungstyp aktiviert hat (siehe [Beziehungstypen](../admin/metamodel.md#relation-types)), trägt jede Beziehungszeile neben der Entfernen-Schaltfläche ein **Uhr**-Symbol, für alle, die Beziehungen verwalten dürfen. Das Symbol ist grau mit gestricheltem Rand, solange die Beziehung keine Daten hat. Ein Klick öffnet pro Phase ein Datumsfeld; speichern Sie zum Übernehmen oder nutzen Sie **Daten löschen**, damit die Beziehung wieder immer gilt. Sie können Beziehungen auch beim Hinzufügen datieren (der Block **Beziehungsdaten** des Hinzufügen-Dialogs) und im Beziehungs-Popover der Inventarliste, das dieselbe Uhr an jeder Beziehung trägt. Die Felder warnen – ohne das Speichern zu blockieren –, wenn eine Phase nach einer Phase datiert ist, die ihr folgen sollte, genau wie beim Karten-Lebenszyklus.
- **Geplant** – eine Beziehung, deren **Aktiv**-Datum noch in der Zukunft liegt (oder die ein Planungs- oder Einführungsdatum, aber noch kein Aktiv-Datum hat), hat noch nicht begonnen. Ihre Zeile bleibt in der Liste mit einem Chip wie *Geplant · ab 1. März 2027*.
- **Bis** – eine geltende Beziehung, deren **End-of-Life**-Datum noch in der Zukunft liegt, zeigt *Bis …* mit diesem Datum.
- **Beendet** – sobald das **End-of-Life**-Datum erreicht ist, ist die Beziehung beendet. Beendete Beziehungen bleiben erfasst, werden aber eingeklappt: Jede Gruppe bietet **Beendete anzeigen (N)**, um sie aufzulisten, mit einem Chip *Beendet …*.

Berichte, das Flag „verwaist“, Dashboards, berechnete Felder und die Zahl neben dem Abschnittstitel zählen nur Beziehungen, die **heute gelten**. Eine Ausnahme ist die erforderliche Beziehung: Sie wird durch eine Beziehung erfüllt, die gilt **oder geplant ist**, sodass eine geplante Beziehung die Genehmigung nicht blockiert und für diese erforderliche Beziehung zum Datenqualitäts-Score beiträgt. Bei einer Karte, die selbst ihr End of Life erreicht hat, erfüllt auch eine beendete Beziehung die erforderliche Beziehung: Ihre Historie ist der vollständige Nachweis. Bei einer Karte, die noch in Gebrauch ist, wird eine erforderliche Beziehung, deren Beziehungen alle beendet sind, als fehlend markiert – die Gruppe weist darauf hin. Nichts wird von Hand neu berechnet: Wenn das Start- oder Enddatum einer Beziehung eintritt, werden die Karten an beiden Enden über Nacht aktualisiert, ebenso eine Karte, deren eigenes End-of-Life-Datum eintritt.

Daten an einer Beziehung werden angezeigt, woher auch immer sie stammen – LeanIX-Import, Arbeitsbereichs-Transfer, API, KI-Assistent oder Erweiterung –, auch wenn der Beziehungstyp die Uhr nicht anbietet. Ein Kartenpaar hat pro Beziehungstyp eine Beziehung, daher hat eine Beziehung nur einen Zeitraum: Eine Organisation, die eine Anwendung abschaltet und später wieder einführt, lässt sich nicht als zwei Zeiträume an derselben Beziehung darstellen. Änderungen an den Daten einer Beziehung erscheinen im Tab **Verlauf** beider Karten, unter der Beziehung, zu der sie gehören. Um die datierten Beziehungen einer Karte auf einer Zeitachse zu sehen, öffnen Sie ihren Abschnitt **Lebenszyklus** (siehe [Lebenszyklusabschnitt](#lifecycle-section)) oder den [Lebenszyklus-Bericht](reports.md#lifecycle-report), der die datierten Beziehungen jeder Karte darunter auflistet.

### Abhängigkeiten-Abschnitt

Eine [Layered Dependency View](reports.md) der Karte und aller Karten in einem Schritt Entfernung, gruppiert nach den vier Architekturebenen. Mit Umschalt-Klick auf eine Karte zentrieren Sie die Ansicht neu und durchlaufen die Landschaft, ohne die Seite zu verlassen.

Wählen Sie in den [Ansichtsoptionen](reports.md#archimate-notation) Standard, Studio 3.2, wenn aktiviert, oder Draw.io 4.0. Aus der aktuellen Ansicht können Sie ein Diagramm erstellen. Studio erfordert die Detailansicht.

Das Symbol **in neuem Tab öffnen** in der Werkzeugleiste öffnet den vollständigen [Abhängigkeitsbericht](reports.md) in einem neuen Tab, zentriert auf die Karte, auf die die Ansicht gerade zentriert ist — also auf die Karte, zu der Sie navigiert sind, nicht zwingend auf die Ausgangskarte. Nützlich, wenn Sie das brauchen, was der Bericht rund um dasselbe Bild ergänzt: Zeitreise, die Übergangsmarkierungen, die Tabellenansicht und das Speichern der Ansicht als Bericht.

### Tags-Abschnitt

Wenden Sie Tags aus den konfigurierten [Tag-Gruppen](../admin/tags.md) an. Je nach Gruppenmodus können Sie ein Tag (Einfachauswahl) oder mehrere Tags (Mehrfachauswahl) auswählen.

<div id="registerkarte-ressourcen" markdown="1">

### Registerkarte Ressourcen { #resources-tab }

</div>

Die **Ressourcen**-Registerkarte bündelt alle unterstützenden Materialien einer Karte:

- **Dateianhänge** — Dateien hochladen und verwalten (Dokumente, Tabellen, Präsentationen, OpenDocument- und ältere Office-Dateien, Bilder, Archive, Outlook- und E-Mail-Nachrichten, CSV, Markdown, JSON und XML – bis zu 20 MB). Beim Hochladen wählen Sie eine **Dokumentenkategorie** aus: Architektur, Sicherheit, Compliance, Betrieb, Besprechungsnotizen, Design oder Sonstiges. Die Kategorie wird als Chip neben jeder Datei angezeigt. Über das Austauschsymbol neben einer Datei laden Sie an ihrer Stelle eine neue Version hoch – der Eintrag wird dann wie ein neuer Upload datiert und zugeordnet, und die vorherige Version bleibt nur im Verlauf-Tab der Karte erhalten –, über das Stiftsymbol benennen Sie sie um oder ändern ihre Kategorie; die Dateierweiterung muss dabei gleich bleiben.
- **Dokumentenlinks** — URL-basierte Dokumentenverweise. Beim Hinzufügen eines Links wählen Sie einen **Linktyp** aus: Dokumentation, Sicherheit, Compliance, Architektur, Betrieb, Support oder Sonstiges. Der Linktyp wird als Chip neben jedem Link angezeigt, und das Symbol ändert sich je nach ausgewähltem Typ. Über das Stiftsymbol neben einem Link ändern Sie dessen Namen, URL oder Linktyp; die URL muss mit `http://`, `https://` oder `mailto:` beginnen, und jede Änderung wird im Verlauf-Tab der Karte festgehalten.
- **Diagramme** — Verknüpfen Sie bestehende [Diagramme](diagrams.de.md) mit dieser Karte. Verknüpfte Diagramme werden als Miniaturvorschauen angezeigt, die Sie anklicken können, um sie im Diagramm-Editor zu öffnen. Verwenden Sie die Schaltfläche **Diagramm verknüpfen**, um ein vorhandenes Diagramm zu suchen und anzuhängen, oder klicken Sie auf das Entknüpfungssymbol, um die Zuordnung zu entfernen. [ArchiMate-Diagramme](archimate.de.md), die die Karte über eines ihrer Elemente referenzieren, werden ebenfalls aufgeführt, mit der Markierung **ArchiMate**, und öffnen sich im Architecture Studio; ihre Verknüpfungen stammen aus dem Modell und können hier weder verknüpft noch entknüpft werden, und Sie sehen nur die auf Ebenen, die Sie ansehen dürfen.

#### Dateien in der Vorschau ansehen {: #file-preview }

Klicken Sie auf den Namen einer Datei oder auf das Augen-Symbol daneben, um die Datei anzusehen, ohne sie herunterzuladen. Die Vorschau öffnet sich in einem Dialog mit einer Schaltfläche **Herunterladen**:

- **Bilder** — PNG, JPEG, GIF, WebP und SVG.
- **PDF** — alle Seiten in einer scrollbaren Ansicht, mit Vergrößern, Verkleinern und **An Breite anpassen**. Passwortgeschützte PDFs und PDFs mit mehr als 300 Seiten stehen nur zum Download zur Verfügung.
- **Text** — TXT, Markdown, JSON und XML, wie geschrieben angezeigt (Markdown wird nicht gerendert; JSON wird neu eingerückt). Von einer langen Datei wird nur das erste Megabyte angezeigt.
- **Tabellen** — CSV, XLSX, XLS und ODS als schreibgeschütztes Raster, ein Tab pro Blatt, begrenzt auf die ersten 1.000 Zeilen und 100 Spalten jedes Blatts. Der Browser lädt jeweils ein Blatt. Hat eine Arbeitsmappe mehr als 64 Blätter, dauert das Öffnen länger als 10 Sekunden oder überschreitet sie die Vorschaugrenzen, können Sie die Originaldatei dennoch herunterladen.

Jedes andere Format — Word, PowerPoint, OpenDocument-Text, Archive, E-Mail-Nachrichten — hat kein Augen-Symbol; ein Klick auf den Namen lädt es herunter. Für eine Vorschau ist dieselbe Berechtigung nötig wie für einen Download, und die Datei verlässt Turbo EA nie: Sie wird in Ihrem Browser dargestellt.

### EOL-Abschnitt

Standardmäßig bei Anwendungen und IT-Komponenten angezeigt, außerdem bei jedem anderen Kartentyp, bei dem der Administrator ihn [aktiviert hat](../admin/eol.md#lebensende-bei-anderen-kartentypen). Wenn die Karte mit einem [endoflife.date](https://endoflife.date/)-Produkt verknüpft ist (über die [EOL-Administration](../admin/eol.md)):

- **Produktname und Version** — ein eigenes Produkt wird mit seinem Titel benannt und als **Eigenes** gekennzeichnet
- **Supportstatus** — Farbcodiert, nach derselben Regel wie im EOL-Bericht: Unterstützt, EOL nähert sich (innerhalb von sechs Monaten vor dem EOL-Datum oder sobald der aktive Support beendet ist), Lebensende
- **Wichtige Daten** — Veröffentlichungsdatum, Ende des aktiven Supports, EOL-Datum, die neueste Version und ihr Veröffentlichungsdatum
- **Versionshinweise** — ein Link zur Produktseite auf endoflife.date oder die **Herstellerseite** eines eigenen Produkts

**Verknüpfen**, **Ändern** und **Verknüpfung aufheben** erscheinen nur, wenn Sie die Karte bearbeiten dürfen. Benutzer mit der Berechtigung **EOL verwalten** können direkt in diesem Abschnitt ein [eigenes EOL-Produkt](../admin/eol.md) definieren, über den Link **Als eigenes Produkt definieren …** unter der Produktsuche: Das Formular öffnet sich mit dem Namen der Karte (oder Ihrer Eingabe) als Produktname, und die Karte wird beim Speichern mit dem neuen Produkt verknüpft. Sie erhalten außerdem eine Verknüpfung zu **Eigene Produkte verwalten** in den Einstellungen und können in der Zyklenliste einen fehlenden Release-Zyklus hinzufügen. Alle anderen sehen einen Hinweis, einen EOL-Manager zu fragen, wenn endoflife.date keinen Treffer hat. Eigene Produkte verhalten sich sonst überall wie Produkte von endoflife.date.

## Kommentare-Tab

![Kartenkommentarbereich](../assets/img/de/05_karten_kommentare.png)

- **Kommentare hinzufügen** — Notizen, Fragen oder Entscheidungen über die Komponente hinterlassen
- **Zeitstempel** — Sehen, wann jeder Kommentar gepostet wurde und von wem. Ein Kommentar, den ein KI-Assistent über den MCP-Server gepostet hat, trägt neben dem Autor einen **MCP**-Chip
- **Links** — Eine Webadresse in einem Kommentar ist anklickbar und öffnet sich in einem neuen Tab
- **Kommentare löschen** — Ein Kommentar kann von seinem Autor und von allen gelöscht werden, die Kommentare verwalten dürfen, sei es über ihre Rolle oder über eine Stakeholder-Rolle, die dies auf der Karte gewährt. Die Schaltfläche **Löschen** steht rechts am Kommentar und fragt nach einer Bestätigung, bevor etwas entfernt wird. Beim Löschen eines Kommentars werden auch die Antworten darunter gelöscht, egal wer sie geschrieben hat; die Bestätigung nennt, wie viele es sind. Das Löschen ist endgültig: Der Kommentar, seine Antworten und die In-App-Benachrichtigungen, die ihn zitiert haben, sind weg (bereits versandte E-Mails lassen sich nicht zurückrufen), und die **Historie** der Karte hält nur fest, dass ein Kommentar gelöscht wurde, nicht was er enthielt

## Aufgaben-Tab

![Aufgaben einer Karte zugeordnet](../assets/img/de/06_karten_aufgaben.png)

- **Aufgaben erstellen** — Aufgaben erstellen, die mit dieser bestimmten Karte verknüpft sind
- **Zuweisen** — Einen verantwortlichen Benutzer für jede Aufgabe festlegen
- **Fälligkeitsdatum** — Fristen setzen
- **Status** — Zwischen Offen und Erledigt umschalten
- **Wiederkehrend** — Aktivieren Sie **Wiederholen**, damit ein Todo nach einem Zeitplan wiederkehrt (alle N Tage, Wochen, Monate oder Jahre); beim Abschließen wird automatisch das nächste Vorkommen erstellt

## Stakeholder-Tab

![Kartenstakeholder](../assets/img/de/07_karten_stakeholder.png)

Stakeholder sind Personen mit einer bestimmten **Rolle** auf dieser Karte. Die verfügbaren Rollen hängen vom Kartentyp ab (konfiguriert im [Metamodell](../admin/metamodel.md)). Häufige Rollen umfassen:

- **Anwendungseigner** — Verantwortlich für geschäftliche Entscheidungen
- **Technischer Eigner** — Verantwortlich für technische Entscheidungen
- **Benutzerdefinierte Rollen** — Zusätzliche Rollen, wie von Ihrem Administrator definiert

Stakeholder-Zuweisungen beeinflussen **Berechtigungen**: Die effektiven Berechtigungen eines Benutzers auf einer Karte sind die Kombination aus seiner anwendungsweiten Rolle und allen Stakeholder-Rollen, die er auf dieser Karte innehat.

### Erforderliche Rollen und Ersatz

Wählen Sie im Dialog **Karte erstellen** für jede erforderliche Rolle eine berechtigte Person. Berechtigt ist eine Person mit einem aktiven, nicht abgelaufenen Konto. Ist **IT Project Manager** für eine Initiative erforderlich, wird die erstellende Person vorgeschlagen, sofern sie berechtigt ist. Sie können jemand anderen wählen. Die erste Benennung gilt nur für die neue Karte; spätere Änderungen folgen den üblichen Stakeholder-Berechtigungen.

Ersetzen Sie eine Person einer erforderlichen Rolle unter **Stakeholder** durch eine andere berechtigte Person. Die letzte berechtigte Person kann in einem Vorgang ersetzt werden, aber nicht ohne Ersatz entfernt werden. Die Qualitätsübersicht nennt fehlende Rollen und berücksichtigt inaktive und abgelaufene Konten. Inventar- und Berichtswerte werden bei zeitbedingtem Ablauf beim nächsten erfolgreichen stündlichen Wartungslauf aktualisiert.

Wenn [Sichtbarkeitskegel](../admin/metamodel.md#visibility-cones) aktiviert sind, erhalten Führungskräfte auch Kartenberechtigungen aus Stakeholder-Zuweisungen der Personen unter ihnen in der Organization-Hierarchie. Der Tab **Stakeholder** zeigt geerbte Rollen schreibgeschützt. Wenn die Quelle sichtbar ist, zeigt er den Positionspfad und den Inhaber. **Meine Karten**, persönliche Aktivitäten und Benachrichtigungen bleiben an direkte Zuweisungen gebunden.

Ein geerbtes Anzeigerecht kann eine Karte öffnen, deren Typ die Ansicht verweigert. Für ein geerbtes Bearbeitungsrecht muss die Führungskraft die Karte auch sehen können. Kosten-, Lizenz- und separate Modulberechtigungen gelten weiterhin.

Nur Admin darf Organization-Karten und ihre Zuweisungen ändern. Der Erstellungsdialog fragt nach **Responsible**, wenn die Rolle erforderlich ist. Per API oder bei optionaler Rolle darf Admin die Position unbesetzt lassen. Organization-Positionsrollen sind vom Schutz der letzten Person ausgenommen. Andere berechtigte Benutzer können Karte und Zuweisungen ansehen.

Wenn für eine Rolle im Metamodell eine **Farbe** festgelegt ist, wird ihre Gruppe damit gekennzeichnet, sodass Sie einen Eigentümer auf einen Blick von einem Beobachter unterscheiden können.

Rollen erscheinen in der Reihenfolge, die Ihr Administrator für den Kartentyp festgelegt hat. Rollen, die niemanden zum Verantwortlichen der Karte machen, etwa **Beobachter**, stehen zuletzt unter **Diese Karte verfolgen**: Die dort aufgeführten Personen verfolgen die Karte und werden auf dem Laufenden gehalten, zählen aber weder als ihre Verantwortlichen noch für ihre Datenqualität.

Hat eine Rolle eine **Beschreibung**, erscheint neben ihrem Namen ein Info-Symbol: Fahren Sie darüber, um zu lesen, was die Rolle bedeutet. Die Beschreibung steht außerdem unter dem Rollennamen in der Rollenauswahl, wenn Sie einen Stakeholder hinzufügen.

### Suchen und einladen

Wähle einen Stakeholder über das **durchsuchbare Autocomplete** — beginne zu tippen und das Dropdown filtert sowohl nach Name als auch nach E-Mail (die E-Mail erscheint als sekundäre Zeile, sodass zwei Nutzer mit demselben Namen auf einen Blick unterschieden werden können).

Wenn die eingegebene E-Mail keinem bestehenden Nutzer entspricht, erscheint am Ende des Dropdowns eine Option **«Einladen «email» als neuen Nutzer»**. Bei Auswahl klappt direkt im Picker ein Inline-Mini-Formular auf — bearbeite optional den Anzeigenamen und sende ab. Der neue Nutzer erhält die unter [Benutzer & Rollen](../admin/users.md#rollen) festgelegte **Standardrolle**. Der neue Nutzer wird über die Standard-Einladungs-E-Mail eingeladen **und** in einem einzigen Schritt mit der gewählten Stakeholder-Rolle auf der Karte zugewiesen, sodass du die Karte nie verlassen musst, um einen Mitwirkenden zu onboarden.

Der Einladungspfad erfordert die **`users.invite`**-Berechtigung, eine delegierte Form von `admin.users`, die Admins an vertrauenswürdige Mitglieder vergeben können. Eine Schutzmechanik gegen Privilege-Escalation verhindert, dass Nicht-Admins Nutzer in andere Rollen einladen: Ohne `admin.users` kann ein eingeladener Nutzer nur die Standardrolle, Member oder Viewer erhalten.

## Verlauf-Tab

![Kartenänderungsverlauf](../assets/img/de/08_karten_historie.png)

Eine Änderung, die nicht aus der Weboberfläche stammt, trägt neben dem Namen der Person einen Chip: **MCP**, wenn ein KI-Assistent sie im Auftrag dieser Person über den [MCP-Server](../admin/mcp.md) vorgenommen hat, sonst **API**, **Erweiterung** oder **System**.

Eine Änderung durch eine [Automatisierungsregel](../admin/automations.md) zeigt **Automatisierung: _Name der Regel_** als Urheber an, mit dem Chip **Automatisierung**. Für Personen, die Automatisierungen sehen dürfen, zeigt auch der Kopfbereich der Karte, wie viele Automatisierungsläufe die Karte in den letzten 90 Tagen berührt haben; der Chip öffnet die Liste.

Eine Änderung, die eine Erweiterung vorgenommen hat, als jemand sie benutzte – etwa durch einen Klick auf eine Schaltfläche auf einer Erweiterungsseite –, kann unter dem Namen dieser Person erfasst werden, mit dem Chip **Erweiterung** daneben. Änderungen, die eine Erweiterung selbstständig vornimmt, etwa ein geplanter Sync, zeigen **System** als Autor.

Zeigt die **vollständige Historie** der an der Karte vorgenommenen Änderungen: **Wer** hat die Änderung vorgenommen, **wann** wurde sie durchgeführt und **was** wurde geändert (vorheriger Wert vs. neuer Wert). Dies ermöglicht die vollständige Nachverfolgbarkeit aller Änderungen über die Zeit.

Eine Änderung an den Kosten der Karte erscheint als **Kosten aktualisiert** mit einer lesbaren Zusammenfassung der betroffenen Elemente. Beträge sehen nur Benutzer, die die Kosten dieser Karte einsehen dürfen, und eine Kostenänderung kann nicht über das Audit-Protokoll zurückgesetzt werden.

Alles, was das Datum **Geändert** der Karte verschiebt, erscheint hier — eine manuelle Bearbeitung, ein Tabellen-Import, eine Plattform-Migration oder ServiceNow-Synchronisierung, eine Tag-Änderung, eine Massenbearbeitung oder eine Hierarchie-Verschiebung, die diese Karte mitgezogen hat. Systemseitige Wartung ändert beides nicht: Die Neuberechnung von Datenqualitätswerten, das erneute Ausführen berechneter Felder sowie das Nachfüllen von Hierarchieebenen oder Karten-IDs lassen Historie und **Geändert**-Datum unberührt.

## ADRs-Tab

Jede Karte besitzt einen **ADRs**-Tab, der die mit ihr verknüpften [Architekturentscheidungen](delivery.md) auflistet — die aktuelle Revision jeder Entscheidung sowie jede Revision, die gerade entworfen wird — mit Referenz, Titel, Geltung (oder ihrem Status, solange sie noch nicht unterzeichnet ist), allen verknüpften Karten und dem Zeitpunkt der letzten Änderung. Klicken Sie auf eine Zeile, um die Entscheidung zu öffnen; frühere Revisionen erreichen Sie von dort aus.

Wenn Sie ADR-Verknüpfungen verwalten dürfen, bietet der Tab zusätzlich **ADR verknüpfen**, um eine bestehende Entscheidung anzuhängen, und **ADR erstellen**, um eine neue anzulegen, die bereits mit dieser Karte verknüpft ist — sowie eine Aktion zum Aufheben der Verknüpfung in jeder Zeile. Auf Karten ohne verknüpfte Entscheidungen ist der Tab ausgeblendet, sofern Sie diese Berechtigung nicht besitzen; Benutzer mit reinem Lesezugriff sehen also nie einen leeren Tab.

Unter der Liste führt **Erwähnt in** die Entscheidungen und Statements of Architecture Work auf, deren Text diese Karte erwähnt, sowie jene, deren Diskussion sie erwähnt (markiert mit *in der Diskussion*), jeweils mit der Referenz oder Revision des Dokuments und seiner Geltung oder seinem Status. Eine Erwähnung verknüpft die Karte nicht mit der Entscheidung; sie erscheint nur hier. Die Liste zeigt nur Dokumente, die Sie öffnen können, und entfällt, wenn es keine gibt. Siehe [Erwähnungen](grc.md#decision-mentions).

## Risiken-Tab (GRC aktiviert, falls vorhanden)

Wenn das [GRC-Modul](grc.md) aktiviert ist **und** die Karte mindestens ein verknüpftes Risiko hat, erscheint ein **Risiken**-Tab, der jedes mit der Karte verknüpfte Risiko mit einem Ein-Klick-Pfad zurück zum [Risikoregister](risks.md) auflistet. Der Tab wird automatisch ausgeblendet, wenn kein Risiko verknüpft ist, sodass Karten ohne GRC-Aktivität keinen leeren Tab mitschleppen.

## Compliance-Tab (GRC aktiviert, falls vorhanden)

Wenn das [GRC-Modul](grc.md) aktiviert ist **und** die Karte mindestens einen verknüpften Compliance-Befund hat, erscheint ein **Compliance**-Tab, der jeden derzeit mit der Karte verknüpften Befund auflistet. Dieselben Aktionen Acknowledge / Accept / **Risiko erstellen** / **Risiko öffnen** wie im [GRC-Compliance-Grid](compliance.md) sind verfügbar, sodass der Karteneigentümer seine eigenen Befunde triagieren kann, ohne die Karte zu verlassen. Automatisch ausgeblendet, wenn kein Befund verknüpft ist.

## Prozessfluss-Tab (nur für Geschäftsprozess-Karten)

Für **Geschäftsprozess**-Karten erscheint ein zusätzlicher **Prozessfluss**-Tab mit einem eingebetteten BPMN-Diagramm-Betrachter/-Editor. Siehe [BPM](bpm.md) für Details zum Prozessflussmanagement.

### Initiativübersicht (Initiativ-Karten) { #initiative-summary-initiative-cards }

![Initiativ-Kartenseite](../assets/img/de/106_initiative_karte_ppm.png)

Auf einer **Initiativ**-Karte ist der Abschnitt **Kosten und Zeitplan** eine Zusammenfassung der Initiative:

- **Zeitachse** steht an erster Stelle, mit den sichtbaren Plan- und Ist-Terminen und dem Ring **Fertigstellung** neben den Terminen, zentriert unter seiner fett gedruckten Bezeichnung.
- **Budget** und **Ist-Kosten** stehen nebeneinander, gefolgt von einem **Gesamtbudget**-Balken, der beide vergleicht, und einem **ERP**-Balken, der den ERP-Betrag mit demselben Budget vergleicht. Die Balken gehören zur Kostenansicht und werden nur Lesern angezeigt, die Kosten sehen dürfen.
- Die **Gesundheitsübersicht** zeigt das Berichtsdatum, die Indikatoren **Pünktlich**, **Im Budget** und **Im Umfang** sowie drei Texte aus dem letzten Statusbericht. Jeder Text ist auf 250 Zeichen begrenzt: Der Editor für Statusberichte zeigt einen Zähler und lässt nicht mehr zu.
- **Risikomanagement** zeigt die aktiven Risiken (offen und in Minderung): Kacheln, einen Donut nach Bewertungsstufe, dessen Legende Sie anklicken, um eine Stufe aus- oder einzublenden, ein Diagramm nach Status und eine kompakte Heatmap.
- **Kommentare** zeigt die beiden neuesten Kommentare wie auf dem Tab **Kommentare**, mit **Alle anzeigen**, um diesen Tab zu öffnen. Der Bereich wird nur Lesern angezeigt, die Kommentare sehen dürfen.

Gesundheitsübersicht, Risikomanagement und Kommentare sind Gruppen des Abschnitts. Ein Administrator platziert sie, indem er dem Abschnitt im Layout des Kartentyps Gruppen mit genau diesen Namen hinzufügt; eine Gruppe, die im Layout nicht aufgeführt ist, erscheint nach den Feldern, in dieser Reihenfolge. Sie sind ausgeblendet, solange der Abschnitt bearbeitet wird.

Die Schaltflächen **Verwalten** der Gesundheitsübersicht und des Risikomanagements erfordern die PML-Verwaltungsberechtigung und Bearbeitungsrechte für die Karte. **Verwalten** bei der Gesundheitsübersicht öffnet den Editor für Statusberichte für einen neuen Bericht; **Verwalten** beim Risikomanagement öffnet das Popup **Verwalten** auf dem Tab **Risiken**.

## PML-Tab (nur für Initiativ-Karten) { #ppm-tab-initiative-cards-only }

Unter **Kosten und Zeitplan** vergleichen überlagerte Balken Budget und Ist-Kosten für Gesamt, CapEx und OpEx. Der fakturierte Gesamtbetrag der Initiative erscheint separat gemäß Berechtigung. Die Zeitachse zeigt sichtbare Plan- und Ist-Termine und die neuesten Indikatoren zu Zeit, Kosten und Leistungsumfang.

Wenn das [PML-Modul](ppm.md) aktiviert ist, zeigen **Initiativ**-Karten einen zusätzlichen **PML**-Tab als letzten Tab an. Ein Klick auf diesen Tab navigiert zur PML-Initiativ-Detailansicht, in der Sie Statusberichte, Budgets, Risiken, Aufgaben und Gantt-Zeitpläne verwalten können.

## Archivierung

Karten können über das Aktionsmenü **archiviert** (weich gelöscht) werden. Archivierte Karten:

- Werden in der Standard-Inventaransicht ausgeblendet (nur sichtbar mit dem Filter «Archivierte anzeigen»)
- Werden automatisch **nach 30 Tagen endgültig gelöscht**
- Können vor Ablauf des 30-Tage-Fensters wiederhergestellt werden
