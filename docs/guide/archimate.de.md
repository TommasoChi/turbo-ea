# ArchiMate-Diagramme

Der **ArchiMate**-Editor zeichnet [ArchiMate-3](https://pubs.opengroup.org/architecture/archimate3-doc/)-Diagramme auf Basis Ihrer Karten: Sie platzieren Elemente der Standardnotation (Business Process, Application Component, Node usw.), verbinden sie mit den Beziehungen, die die Sprache erlaubt, und verknüpfen jedes Element auf Wunsch mit einer Karte Ihres Inventars. Ein Diagramm wird als **ArchiMate Model Exchange File** gespeichert (das XML-Format der Open Group, Version 3.1) und lässt sich daher mit anderen ArchiMate-Werkzeugen austauschen.

Das Modul ist standardmäßig deaktiviert. Wenn es aktiviert ist, bestimmen Ihre Berechtigungen, welche Diagramme Sie öffnen oder bearbeiten können. Veröffentlichen und Einbetten sind nicht verfügbar.

Die obere Zeile zeigt den Diagrammnamen, **Kartenfarben**, **Auf Karte anzeigen** und **Synchronisieren**. Die zweite Zeile enthält Zeichenwerkzeuge, Zoom, SVG-Export und das Eigenschaftenfenster. **Punktraster** blendet das Hintergrundraster ein oder aus. Ihr Browser speichert diese Auswahl für jedes Diagramm.

## Das Modul aktivieren

1. Öffnen Sie **Admin → Einstellungen** und suchen Sie die Kachel **ArchiMate-Diagramme** (neben den anderen Modulschaltern).
2. Schalten Sie sie ein. Die Kachel zeigt **ArchiMate ist aktiv**.
3. Sie können sie jederzeit wieder ausschalten. Die Diagramme bleiben erhalten; solange das Modul ausgeschaltet ist, sind die Seiten nicht erreichbar, und wer einem direkten Link folgt, sieht den üblichen Platzhalter „Modul deaktiviert“.

## Ein Diagramm öffnen

Solange das Modul aktiv ist, werden ArchiMate-Diagramme über die Seite **Diagramme** und über den Reiter **Ressourcen** jeder Karte erstellt und geöffnet, die sie referenzieren. `/admin/architectureStudio` ist weiterhin die Liste Ihrer ArchiMate-Diagramme, in der Sie sie erstellen, öffnen und löschen können; dafür sind eine Berechtigung auf mindestens einer ArchiMate-Ebene und das aktivierte Modul nötig. Im Editor führt **Zurück** zur Seite, von der Sie gekommen sind.


### Version von ArchiMate prüfen

Neben dem Diagrammnamen steht **ArchiMate 3.2**. Diese Angabe bezeichnet die Modellierungsregeln des Diagramms und erscheint auch in einer gefilterten schreibgeschützten Ansicht. Bestehende Diagramme verwenden 3.2. Die Version bleibt nach der Erstellung unverändert, auch wenn ein Administrator den Katalog wechselt. Das XML-Austauschformat bleibt bei 3.1.

![ArchiMate 3.2](../assets/img/de/122_archimate_editor_version.png)

## Ihr erstes Diagramm

Um von einer bestehenden Landschaft auszugehen, öffnen Sie den [Abhängigkeitsbericht](reports.md) oder den Abschnitt Abhängigkeiten einer Karte. **Natives ArchiMate-Diagramm erstellen** übernimmt die geprüften Karten und Beziehungen und öffnet sie im Editor an ihren Positionen aus der Abhängigkeitsansicht. Eine bei der Erstellung gewählte Form gilt nur für dieses Diagramm. Spätere Änderungen der Zuordnungen lassen seine gespeicherten Formen und Beziehungen unverändert.

Wenn Sie ein natives Diagramm aus der Galerie, Architecture Studio, einem Deliverable oder den Abhängigkeiten erstellen, beginnt **ArchiMate-Version** bei **3.2**. **4.0** ist deaktiviert, bis der 4.0-Editor verfügbar ist.

![ArchiMate 3.2 / 4.0](../assets/img/de/121_archimate_erstellen_version.png)

1. Wählen Sie in Architecture Studio **Neues ArchiMate-Diagramm**, geben Sie einen **Namen** ein, behalten Sie **3.2** bei und wählen Sie eine [Sichtweise](#viewpoints). Wählen Sie die **leere** Vorlage oder eines ihrer Beispiele, um den Editor zu öffnen.
2. **Elemente ablegen.** Die Palette listet die Elementtypen nach Schicht gruppiert auf (Strategie, Geschäft, Anwendung, Technologie, Physisch, Motivation, Implementierung & Migration, Sonstige). Ziehen Sie einen Eintrag auf die Zeichenfläche oder nutzen Sie die Tastatur: Wechseln Sie zu einem Eintrag und drücken Sie **Enter** oder **Space**, um das Element in der Mitte des sichtbaren Bereichs abzulegen. Ein neues Element öffnet seinen Namen sofort zur Bearbeitung.
3. **Eine Beziehung zeichnen.** Wählen Sie ein Element aus: Das Kontextfeld um das Element bietet Einträge **Zeichnen** *Beziehung* an. Wählen Sie einen aus und klicken Sie dann auf das Zielelement. Verbunden werden können nur Paare, die die ArchiMate-Beziehungstabelle erlaubt: Ein Eintrag wird nur angeboten, wenn die Sprache diese Beziehung von diesem Element zu mindestens einem Elementtyp zulässt, und ein Ziel, das die Tabelle nicht erlaubt, wird abgelehnt. Wählen Sie eine Verbindung aus, um ihre **Zugriffsart** (bei Access) oder ihre Richtung (bei Association) zu ändern.
4. **Ein Element mit einer Karte verknüpfen.** Wählen Sie das Element aus und nutzen Sie das Kontextfeld:
    - **Mit einer Karte verknüpfen** öffnet eine Auswahl, die auf die Kartentypen beschränkt ist, die diesem Elementtyp zugeordnet sind (siehe [Die Zuordnung](#mapping)).
    - **Eine Karte erstellen** fragt nach einem Kartentyp und einem Namen, erstellt die Karte und verknüpft sie in einem Schritt.
    - **Verknüpfte Karte öffnen** und **Verknüpfung mit der Karte aufheben** erscheinen, sobald eine Karte verknüpft ist.

    Verknüpfungen sind immer ausdrücklich. Das Ablegen eines Elements erstellt **nie** eine Karte, und das Entfernen eines Elements aus dem Diagramm (**Aus dem Diagramm entfernen**) löscht **nie** eine Karte. Beim Speichern wird die Menge der Karten, mit denen das Diagramm verknüpft ist, synchronisiert, wie bei anderen Diagrammen.
5. **Speichern.** Der Editor speichert drei Sekunden nach Ihrer letzten Änderung von selbst; die Schaltfläche **Speichern** speichert sofort. Der Status zeigt *Wird gespeichert…*, *Gespeichert* oder *Nicht gespeicherte Änderungen*.

!!! warning "Ein fehlgeschlagenes Speichern bleibt sichtbar"
    Schlägt das Speichern fehl, bleibt der Fehler mit einer Schaltfläche **Erneut versuchen** sichtbar, das Diagramm bleibt als ungespeichert markiert, und nichts wird stillschweigend verworfen. Wer die Seite verlässt (Tab schließen, die Zurück-Schaltfläche des Browsers nutzen oder eine andere Seite der Anwendung öffnen), während ungespeicherte oder fehlgeschlagene Änderungen vorliegen, wird zuerst um Bestätigung gebeten.

## Formen und Beziehungen formatieren

Wählen Sie eine Form und öffnen Sie ihre Eigenschaften. **Rahmenfarbe** ändert den Umriss unabhängig von der Füllung. Wählen Sie unter **Text** eine Schriftart, eine Größe von 8 bis 48 px und eine Textfarbe. Kombinieren Sie horizontale und vertikale Ausrichtung, um den Namen zu positionieren. Der Editor behält den vollständigen Namen, auch wenn nur ein Teil hineinpasst. Jedes Vorkommen desselben Elements kann einen eigenen Stil haben.

![Objekteigenschaften mit Rahmen, Textfarbe und Ausrichtung](../assets/img/de/118_archimate_objektstil.png)

Wählen Sie eine Beziehung, um die **Linienfarbe** einschließlich der Pfeilspitze festzulegen. Ziehen Sie ihren Namen, um den Text zu verschieben, ohne Linie und Endpunkte zu bewegen. Mit **Esc** brechen Sie das Ziehen ab. Hat der Name den Fokus, verschieben Sie ihn mit den Pfeiltasten in kleinen Schritten. Ein Doppelklick bearbeitet ihn.

Klicken Sie mit der rechten Maustaste auf die Linie oder ihren Namen und wählen Sie **Horizontal** oder **Vertikal**. Dieselben Optionen erscheinen nach einem einfachen Klick im Eigenschaftenfenster. Eine unbenannte Beziehung benötigt zuerst einen Namen. **Namen zentrieren** entfernt den Versatz und behält die Ausrichtung bei. **Gerade** und **Orthogonal** ändern nur den Linienverlauf.

![Beziehungseigenschaften mit verschobenem vertikalem Namen](../assets/img/de/119_archimate_beziehungsname.png)

Wenn Sie mehrere Formen oder Beziehungen auswählen, zeigt **Gemischt** unterschiedliche Werte an. Nur die von Ihnen geänderten Einstellungen werden auf die Auswahl angewendet. **Stil zurücksetzen** stellt das Standardaussehen wieder her und behält Linienverlauf und lokalen Namen bei.

## Inventaränderungen mit Synchronisieren prüfen

Mit **Synchronisieren** vergleichen Sie das gespeicherte Diagramm mit dem Inventar und den aktuellen Zuordnungen. Der Editor speichert zunächst ausstehende Änderungen und pausiert die Bearbeitung während der Prüfung. Eine abgeblendete Form oder Linie kann auf eine fehlende Verknüpfung oder eine Abweichung hinweisen. Schlägt die Inventarprüfung fehl, wählen Sie **Inventarprüfung wiederholen**, bevor Sie über Änderungen entscheiden.

Die Prüfung öffnet sich ohne ausgewählte Vorschläge. Wählen Sie die gewünschten Änderungen aus.

| Gruppe | Was bei der Bestätigung geschieht |
|---|---|
| Inventar → Diagramm | **Name aktualisieren** kopiert den aktuellen Kartennamen auf die ausgewählte Form. Die Karte und andere Vorkommen behalten ihre Namen. |
| Zuordnung → Diagramm | Aktualisiert eine Form oder Beziehung entsprechend der aktuellen Zuordnung. Wählen Sie bei Aufforderung einen kompatiblen Typ. Eine mit einer anderen Ansicht geteilte Strukturänderung kann blockiert werden. |
| Diagramm → Inventar | Verknüpft eine Linie mit einer bestehenden Beziehung oder erstellt eine zulässige Beziehung zwischen verknüpften Karten. Prüfen Sie die Richtung im Inventar und erforderliche Attribute. |

![Synchronisierungsprüfung mit getrennten Vorschlägen für Diagramm und Inventar](../assets/img/de/116_archimate_sync_pruefung.png)

**Referenz lösen** behält die Linie im Diagramm und lässt die Inventarbeziehung unverändert. **Nur im Diagramm behalten** schließt eine nicht verknüpfte Linie von der Synchronisierung aus. Um sie später erneut zu berücksichtigen, wählen Sie die Linie und **In Synchronisierung einbeziehen**.

Wählen Sie **Zusammenfassung**, um die Anzahl der Diagrammänderungen, Verknüpfungen und neuen Inventarbeziehungen zu prüfen. **Zurück** behält Ihre Auswahl. **Abbrechen** beendet die Prüfung vor der Übermittlung. **Bestätigen** wendet die Auswahl gemeinsam an. Hat ein anderer Benutzer eine andere Revision gespeichert, prüfen Sie diese Revision vor einem erneuten Versuch.

![Bestätigung mit Anzahl der Änderungen, Verknüpfungen und neuen Beziehungen](../assets/img/de/117_archimate_sync_bestaetigung.png)

!!! warning "Rückgängig ändert nur die Zeichnung"
    Rückgängig stellt das vorherige Diagramm wieder her. Im Inventar erstellte Beziehungen bleiben bestehen. Geht bei einer Übermittlung die Verbindung verloren, bleibt die Bearbeitung gesperrt, bis das Ergebnis bekannt ist. Prüfen Sie dieselbe Übermittlung mit **Erneut versuchen**.

### Kartenberechtigungen

Die Zusammenfassung der verknüpften Karte ist schreibgeschützt. Wählen Sie **Verknüpfte Karte öffnen**, um die Karte mit Ihren üblichen Berechtigungen zu bearbeiten. Wer ein Diagramm bearbeiten, eine Karte aber nur lesen darf, kann dennoch die Beschriftung einer Form aktualisieren. Das Erstellen einer Inventarbeziehung erfordert eine separate Berechtigung.

Wird eine im Modell referenzierte Karte unzugänglich, öffnet sich das Diagramm als gefilterte, schreibgeschützte Ansicht. Verborgene Elemente und ihre Verbindungen werden ausgelassen. Eine Association, die nur in der Datenbank außerhalb des Modells besteht, blockiert die Bearbeitung für sich genommen nicht.

![Gefiltertes Diagramm mit den für den Betrachter verfügbaren Inhalten](../assets/img/de/120_archimate_gefilterte_ansicht.png)

## Sichtweisen {#viewpoints}

Eine **Sichtweise** (Viewpoint) ist eine vordefinierte Auswahl von ArchiMate-Element- und Beziehungstypen für eine Zielgruppe oder ein Anliegen. Jedes ArchiMate-Diagramm wird in einer Sichtweise angelegt, und die Sichtweise bestimmt, welche Elementtypen die Palette anbietet.

- **Auswahl.** Die Auswahl listet den Katalog. Wählen Sie eine Sichtweise, dann deren **leeren** Startpunkt oder eines ihrer **Beispiele** (ein fertiges Diagramm). Der Startpunkt ist ab dem ersten Speichern der Inhalt des Diagramms.
- **Verknüpfte Karten.** Das Feld **Verknüpfte Karten** der Auswahl bietet die Karten an, deren Kartentyp einem Element zugeordnet ist, das die Sichtweise erlaubt. Jede gewählte Karte wird im Startpunkt als Knoten dieses Elements gezeichnet.
- **Die Palette.** Der Editor bietet nur die Elementtypen an, die die Sichtweise erlaubt, dazu die Schicht **Sonstiges** (Grouping, Location und die Verbindungsknoten), die jede Sichtweise beibehält. Ein Diagramm, das vor den Sichtweisen angelegt wurde, hat keine Sichtweise und bietet die volle Palette an.

Verwaltet wird der Katalog unter **Admin → Metamodell → Architecture Studio → Sichtweisen-Katalog**. Jede Zeile zeigt Symbol, Name, Schicht, Domänen, ob die Sichtweise integriert oder benutzerdefiniert ist, ihren Status und die Anzahl der zulässigen Objekte. Ausgeblendete Sichtweisen bleiben abgeblendet in der Liste.

- **Integrierte Sichtweisen** können nicht gelöscht werden. **Löschen** blendet sie aus, und das Augensymbol stellt sie wieder her.
- **Benutzerdefinierte Sichtweisen** können gelöscht werden, solange kein Diagramm sie verwendet. Andernfalls lehnt der Server ab und nennt die Anzahl der Diagramme.
- **Domänen** (Business, Anwendung, Technologie) bestimmen, unter welchem der drei ArchiMate-Reiter eine Sichtweise angeboten wird. Eine Sichtweise kann unter mehreren stehen. Die **Schicht** ist eine einzelne Einordnung, die im Katalog angezeigt wird.
- **Zulässige Objekte** sind die Enterprise-Objekte, die die Sichtweise zeichnet (siehe [Enterprise-Objekte](#enterprise-objects)).
- **Beispiele** werden als Archi-Datei `.archimate` oder als ArchiMate-Exchange-XML hochgeladen. Jede Datei wird zuerst geprüft: Eine Datei mit Problemen wird abgelehnt, und der Dialog listet die Probleme auf.

![Der ArchiMate-Sichtweisen-Katalog](../assets/img/de/110_admin_archimate_ansichtspunkte.png)

Der [MCP-Server](../admin/mcp.md) stellt denselben Katalog Assistenten über `list_viewpoints` bereit.

## Enterprise-Objekte {#enterprise-objects}

Ein **Enterprise-Objekt** ist ein Elementtyp, den der Editor zeichnen kann. Das Register enthält zwei Arten:

- **Standard-Objekte** sind die Elementtypen des Austauschformats der Open Group. Ihre Namen sind festgelegt, und Sie können sie ausblenden. **Grouping** ist gesperrt: Es lässt sich nicht bearbeiten und hat keine Kartenzuordnungen.
- **Benutzerdefinierte Objekte** legt ein Administrator mit **Neues Architekturobjekt** an. Jedes braucht einen Schlüssel, der kein ArchiMate-Elementname ist, einen Namen und optional eine Beschreibung, ein Symbol, eine Farbe, eine Schicht und einen Aspekt (passiv, Verhalten oder aktiv). Ein benutzerdefiniertes Objekt wird als allgemeines Kästchen mit seinem Namen gezeichnet.

Enterprise-Objekte können nicht gelöscht werden: Blenden Sie sie aus. Ein ausgeblendetes Objekt verschwindet aus der Zeichenpalette und bleibt in der Admin-Liste.

**Kartenzuordnungen** verbinden Kartentypen mit Objekten. Unter **Admin → Metamodell → Architecture Studio → Kartenzuordnung** öffnen Sie eine Zeile mit **Kartenzuordnungen bearbeiten**, fügen einen **Kartentyp** hinzu und optional einen seiner Untertypen (**Alle Subtypen**, wenn keiner gewählt ist), und entfernen eine Zuordnung über ihre Entfernen-Schaltfläche. Die Verknüpfungsauswahl im Editor bietet nur die Karten an, deren Kartentyp dem Element zugeordnet ist. Ein gesperrtes Objekt hat kein Zuordnungsfeld.

Öffnen Sie für die [Layered Dependency View](reports.md#layered-dependency-view-geschichtete-abhangigkeitsansicht) **Kartenzuordnungen bearbeiten**, wählen Sie neben dem Kartentyp oder Untertyp **Standardform**, wählen Sie ein Objekt und klicken Sie auf **Standard speichern**. Ein einzelnes geeignetes Objekt wird automatisch verwendet. Wenn mehrere Objekte passen, bleiben die anderen Zuordnungen bei der Wahl eines Standards verfügbar. Speichern Sie bei mehreren passenden Objekten **Kein Standard**, bleibt die Karte in der Standardnotation, bis ein Administrator eine Form auswählt. Eine genaue Untertypzuordnung hat Vorrang vor der Zuordnung für alle Untertypen, auch wenn ihre Objekte ausgeblendet sind.

!!! note "Benutzerdefinierte Objekte in einer Exchange-Datei"
    Ein benutzerdefiniertes Enterprise-Objekt wird in der Exchange-Datei als **Notiz** (Label) gespeichert und kommt daher als einfache Notiz mit seinem Namen zurück. Sein Typ, sein Symbol und seine Farbe bleiben nicht erhalten. Siehe [Bekannte Einschränkungen](#known-limits).

## Die Zuordnung {#mapping}

Die **Zuordnung** (Mapping) legt fest, welchem ArchiMate-Konzept ein Kartentyp, Untertyp oder Beziehungstyp von Turbo EA entspricht. Der Editor liest sie, um zu entscheiden, welche Karten mit welchem Element verknüpft werden können. Kartentypen und Untertypen erreichen ein Element über ihre [Enterprise-Objekt](#enterprise-objects)-Kartenzuordnungen. Jeder Beziehungstyp trägt eine ArchiMate-Beziehung; eine Beziehung trägt zusätzlich ein **Richtungs-Flag** (ist es gesetzt, wird die ArchiMate-Beziehung von der Zielkarte zur Quellkarte gezeichnet; zum Beispiel ist „Organisation *nutzt* Anwendung“ eine ArchiMate-Beziehung *Serving* von der Anwendung zur Organisation) und bei Access eine **Zugriffsart**.

!!! note
    Die Tabelle zeigt die bevorzugten Formen bei Neuinstallationen. Bei einem Upgrade bleiben Ihre bisherigen Zuordnungen und Einstellungen erhalten. Unter **Admin → Metamodell** teilen sich **Kartentypen** und **Architecture Studio → Kartenzuordnung** dieselbe bevorzugte Form für alle oder einen einzelnen Subtyp. Siehe [ArchiMate-Zuordnung](../admin/metamodel.md#archimate-mapping) für ein Beispiel und [Typfarbe](../admin/metamodel.md#type-color) für die Palettenvorschau. Beziehungstyp-Zuordnungen werden unter **Admin → Metamodell → Beziehungen** im Bearbeitungsdialog des Beziehungstyps bearbeitet (siehe [ArchiMate-Zuordnung](../admin/metamodel.md#archimate-mapping)). Mit **Synchronisieren** prüfen Sie eine gezeichnete Beziehung, bevor Sie sie mit dem Inventar verknüpfen oder eine Beziehung erstellen.

Die Namen der Elemente und Beziehungen sind die des Austauschformats der Open Group. Ein Subtyp ohne eigene Zuordnung erbt die Form seines Kartentyps. Für die Verknüpfung stehen weiterhin die ursprünglichen Alternativen zur Verfügung, darunter `Assessment` für Value Gate, `Grouping` für Plattform und `BusinessActor` für Organisation. Eine Karte eines Untertyps lässt sich mit den Elementen verknüpfen, die ihrem Untertyp zugeordnet sind, und mit denen, die ihrem Kartentyp zugeordnet sind.

### Kartentypen und Untertypen

| Kartentyp | ArchiMate-Element |
|---|---|
| Ziel | `Goal` |
| Ziel › Geschäftsziel | `Goal` |
| Ziel › Value Gate | `Value` |
| Plattform | `TechnologyService` |
| Plattform › Digital | `ApplicationCollaboration` |
| Plattform › Technisch | `TechnologyService` |
| Initiative | `WorkPackage` |
| Organisation | `Stakeholder` |
| Organisation › Geschäftseinheit | `BusinessActor` |
| Organisation › Kunde | `BusinessActor` |
| Organisation › Rechtseinheit | `BusinessActor` |
| Organisation › Region | `Location` |
| Geschäftsfähigkeit | `Capability` |
| Geschäftskontext | `BusinessService` |
| Geschäftskontext › Prozess | `BusinessProcess` |
| Geschäftskontext › Wertstrom | `ValueStream` |
| Geschäftskontext › Customer Journey | `BusinessProcess` |
| Geschäftskontext › Geschäftsprodukt | `Product` |
| Geschäftskontext › ESG-Fähigkeit | `Capability` |
| Geschäftsprozess | `BusinessProcess` |
| Geschäftsprozess › Prozesskategorie | `BusinessFunction` |
| Geschäftsprozess › Prozessgruppe | `BusinessFunction` |
| Anwendung | `ApplicationComponent` |
| Schnittstelle | `ApplicationInterface` |
| Datenobjekt | `BusinessObject` |
| IT-Komponente | `Node` |
| IT-Komponente › Software | `SystemSoftware` |
| IT-Komponente › Hardware | `Device` |
| IT-Komponente › SaaS | `TechnologyService` |
| IT-Komponente › PaaS | `TechnologyService` |
| IT-Komponente › IaaS | `TechnologyService` |
| IT-Komponente › Dienst | `TechnologyService` |
| IT-Komponente › KI-Modell | `SystemSoftware` |
| Technologiekategorie | `Grouping` |
| Anbieter | `BusinessActor` |

### Beziehungstypen

Bei einer Access-Beziehung bedeutet `crud`, dass die Zugriffsart den Create/Read/Update/Delete-Flags der Beziehung selbst folgt: nur Lesen ergibt Read, jedes Erstellen, Aktualisieren oder Löschen ergibt Write, beides ergibt Read/Write und keines ergibt einfaches Access. Beziehungen „folgt auf“ gibt es für jeden Kartentyp, der sie hat, und sie werden auf Association abgebildet, außer der von Business Context, die eine eigene Zeile in der Tabelle hat.

| Relation | ArchiMate-Beziehung | Hinweis |
|---|---|---|
| Ziel → Geschäftsfähigkeit, *verbessert* | `Association` | — |
| Plattform → Ziel, *unterstützt* | `Influence` | — |
| Plattform → Anwendung, *betreibt* | `Aggregation` | — |
| Plattform → IT-Komponente, *implementiert* | `Aggregation` | — |
| Initiative → Ziel, *unterstützt* | `Influence` | — |
| Initiative → Plattform, *beeinflusst* | `Association` | — |
| Initiative → Geschäftsfähigkeit, *verbessert* | `Association` | — |
| Initiative → Anwendung, *beeinflusst* | `Association` | — |
| Initiative → Schnittstelle, *beeinflusst* | `Association` | — |
| Initiative → Datenobjekt, *beeinflusst* | `Association` | — |
| Initiative → IT-Komponente, *beeinflusst* | `Association` | — |
| Organisation → Ziel, *besitzt* | `Association` | — |
| Organisation → Initiative, *besitzt* | `Assignment` | — |
| Organisation → Geschäftskontext, *besitzt* | `Association` | — |
| Organisation → Anwendung, *nutzt* | `Serving` | vom Ziel zur Quelle gezeichnet |
| Organisation → IT-Komponente, *besitzt* | `Association` | — |
| Anwendung → Geschäftsfähigkeit, *unterstützt* | `Realization` | — |
| Anwendung → Geschäftskontext, *unterstützt* | `Association` | — |
| Anwendung → Schnittstelle, *stellt bereit / konsumiert* | `Association` | — |
| Anwendung → Datenobjekt, *CRUD* | `Access` | Zugriffsart aus den CRUD-Flags |
| Anwendung → IT-Komponente, *nutzt* | `Serving` | vom Ziel zur Quelle gezeichnet |
| IT-Komponente → Technologiekategorie, *gehört zu* | `Aggregation` | vom Ziel zur Quelle gezeichnet |
| IT-Komponente → Plattform, *implementiert* | `Aggregation` | vom Ziel zur Quelle gezeichnet |
| Schnittstelle → Datenobjekt, *überträgt* | `Association` | — |
| Schnittstelle → IT-Komponente, *nutzt* | `Association` | — |
| Anbieter → Initiative, *unterstützt* | `Association` | — |
| Anbieter → Anwendung, *bietet an* | `Association` | — |
| Anbieter → IT-Komponente, *bietet an* | `Association` | — |
| Geschäftskontext → Geschäftsfähigkeit, *ist verknüpft mit* | `Association` | — |
| Geschäftsprozess → Geschäftsfähigkeit, *unterstützt* | `Realization` | — |
| Geschäftsprozess → Anwendung, *wird unterstützt von* | `Serving` | vom Ziel zur Quelle gezeichnet |
| Geschäftsprozess → Datenobjekt, *nutzt* | `Access` | Zugriffsart aus den CRUD-Flags |
| Geschäftsprozess → IT-Komponente, *nutzt* | `Serving` | vom Ziel zur Quelle gezeichnet |
| Geschäftsprozess → Geschäftsprozess, *hängt ab von* | `Association` | — |
| Geschäftsprozess → Geschäftsprozess, *ruft auf* | `Triggering` | — |
| Geschäftsprozess → Organisation, *gehört zu* | `Assignment` | vom Ziel zur Quelle gezeichnet |
| Geschäftsprozess → Initiative, *wird beeinflusst von* | `Association` | — |
| Geschäftsprozess → Ziel, *unterstützt* | `Influence` | — |
| Geschäftsprozess → Geschäftskontext, *realisiert* | `Realization` | — |
| Ziel → Geschäftskontext, *ist Ziel für* | `Association` | — |
| Datenobjekt → Datenobjekt, *steht in Beziehung zu* | `Association` | — |
| Geschäftskontext → Geschäftskontext, *folgt auf* | `Triggering` | vom Ziel zur Quelle gezeichnet |

Klicken Sie mit der rechten Maustaste auf eine Verbindungslinie und wählen Sie **Gerade** oder **Rechtwinklig**. Die Linienführung bleibt beim Verschieben eines Knotens sowie nach dem Speichern und erneuten Öffnen des Diagramms erhalten.

## Die Exchange-Datei {#exchange-file}

Die Symbolleiste bietet **Als Exchange-Datei exportieren** und **Exchange-Datei importieren** sowie **Als SVG exportieren** für ein Bild.

- **Export** lädt das Diagramm als ArchiMate Model Exchange File herunter (`.xml`, Format 3.1).
- **Import** ersetzt nach einer Bestätigung (**Diagramm ersetzen?**) den gesamten Inhalt des geöffneten Diagramms. Mit anderen Werkzeugen (etwa Archi) erstellte Diagramme lassen sich lesen, wenn sie dem Format der Open Group folgen.
- Die native ArchiMate Exchange-XML-Datei darf über alle Ansichten hinweg höchstens **10 MiB** (10.485.760 UTF-8-Bytes) umfassen. Dies gilt für Import, Validierung, Vorschau und Anwendung der Synchronisierung. Dateien mit DOCTYPE- oder Entity-Deklarationen werden abgelehnt.
- [DrawIO-Diagramme](diagrams.md) verwenden auch bei ArchiMate-Notation ein anderes Format.

**Was beim Import nicht erhalten bleibt:**

- **Ordner** (der Abschnitt `organizations`): Sie werden verworfen, und der Editor weist darauf hin.
- **Notizen, Gruppen und einfache Verbindungen** aus anderen Werkzeugen: Beschriftungen und Container ohne dahinterliegendes Element sowie Verbindungen ohne Beziehung werden ignoriert.
- **Eigenschaftstypen außer string**: Jede Eigenschaftsdefinition wird als Zeichenkette gelesen.
- **Andere Sprachen eines Namens**: Pro Element, Beziehung und Ansicht bleibt nur ein Name erhalten.
- Andere Werkzeuge ignorieren möglicherweise Turbo EAs Texteinstellungen pro Vorkommen, lokale Namen und Positionen von Beziehungsbeschriftungen. Turbo EA erhält sie in eigenen Exchange-Dateien.

## Das Modell prüfen

Die Schaltfläche **Modell prüfen** in der Symbolleiste sendet das aktuelle Diagramm an den Server, der es gegen die Austauschregeln der Open Group validiert und jedes gefundene Problem auflistet (höchstens 100). Jede Meldung hat einen Code; das Zeichen `…` steht für den betroffenen Namen oder Bezeichner:

| Code | Meldung |
|---|---|
| `too_large` | Das XML-Modell überschreitet in UTF-8 10 MiB. |
| `xml_invalid` | Das Modell ist kein wohlgeformtes XML. |
| `dtd_forbidden` | DOCTYPE- und Entity-Deklarationen sind nicht erlaubt. |
| `wrong_root` | Das Wurzelelement ist kein ArchiMate-Modell. |
| `missing_identifier` | Ein Element, eine Beziehung oder ein Diagrammknoten hat keinen Bezeichner. |
| `unknown_element_type` | Unbekannter Elementtyp: … |
| `unknown_relationship_type` | Unbekannter Beziehungstyp: … |
| `unknown_access_type` | Unbekannter Zugriffstyp bei … |
| `duplicate_identifier` | Doppelter Bezeichner: … |
| `dangling_source` | Die Beziehung … geht von etwas aus, das nicht existiert. |
| `dangling_target` | Die Beziehung … endet bei etwas, das nicht existiert. |
| `relationship_not_allowed` | ArchiMate erlaubt die Beziehung … nicht: weder zwischen diesen beiden Elementen noch von einer Beziehung zu sich selbst. |
| `dangling_element_ref` | Der Diagrammknoten … zeigt ein Element, das nicht existiert. |
| `dangling_relationship_ref` | Die Diagrammverbindung … zeigt eine Beziehung, die nicht existiert. |
| `connection_endpoint_mismatch` | Die Diagrammverbindung … verbindet nicht die Knoten ihrer Beziehung. |

Die Beziehungsprüfung lehnt außerdem eine Beziehung ab, die auf eine andere Beziehung zeigt, es sei denn, es ist eine Association, Aggregation oder Composition. Gibt es nichts zu melden, zeigt das Dialogfeld **Keine Probleme gefunden.**

## Tastenkürzel

Klicken Sie in der Symbolleiste auf **Tastenkürzel**, um die Liste zu sehen. Klicken Sie zuerst auf die Zeichenfläche, damit sie den Fokus hat.

| Aktion | Kürzel |
|--------|--------|
| Rückgängig | `Ctrl+Z` |
| Wiederholen | `Ctrl+Y` / `Ctrl+Shift+Z` |
| Kopieren | `Ctrl+C` |
| Einfügen | `Ctrl+V` |
| Löschen | `Delete` / `Backspace` |
| Umbenennen | `F2` / `Enter` |
| Alles auswählen | `Ctrl+A` |
| Vergrößern | `Ctrl++` |
| Verkleinern | `Ctrl+-` |
| An Bildschirm anpassen | `Ctrl+0` |

In der Palette legt `Enter` oder `Space` auf einem fokussierten Eintrag dieses Element ab.

## Bekannte Einschränkungen {#known-limits}

- **Pro Datei wird eine Ansicht bearbeitet.** Enthält eine importierte Datei mehrere Ansichten, wird die erste bearbeitet; die übrigen bleiben beim Speichern unverändert erhalten.
- **Beziehungen zwischen Beziehungen** (eine Association, Aggregation oder Composition, die auf eine andere Beziehung zeigt) werden gelesen und geschrieben, und die Prüfung akzeptiert sie, sie werden aber nicht gezeichnet.
- **Das Zeichnen einer Beziehung erfordert die Maus.** Mit der Tastatur lassen sich Elemente ablegen, aber nicht verbinden.
- **Ablegen per Tastatur stapelt.** Jedes mit `Enter` oder `Space` abgelegte Element landet in der Mitte des sichtbaren Bereichs, aufeinanderfolgende Elemente überlagern sich also, bis Sie sie verschieben.
- **Noch keine Veröffentlichung.** ArchiMate-Diagramme können nicht veröffentlicht oder eingebettet werden; Sie können sie über **Diagramme**, Architecture Studio oder eine verknüpfte Karte öffnen.
- **Verbindungsknoten (Junctions) haben keine Beschriftung.** Ein And- oder Or-Verbindungsknoten ist ein einfacher Punkt.
- Administratoren bearbeiten [Beziehungstyp-Zuordnungen](#mapping) im Metamodell. Ordner werden beim Import verworfen (siehe [Die Exchange-Datei](#exchange-file)), und ein benutzerdefiniertes Enterprise-Objekt wird als einfache Notiz gespeichert (siehe [Enterprise-Objekte](#enterprise-objects)).

---

ArchiMate® ist eine eingetragene Marke von The Open Group. Turbo EA zeichnet die ArchiMate-Notation und ist nicht von The Open Group zertifiziert.
