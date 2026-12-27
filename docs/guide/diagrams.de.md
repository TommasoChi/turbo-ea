# Diagramme

Das Modul **Diagramme** ermöglicht es Ihnen, **visuelle Architekturdiagramme** mit einem eingebetteten [DrawIO](https://www.drawio.com/)-Editor zu erstellen -- vollständig integriert mit Ihrem Karteninventar. Ziehen Sie Karten auf die Leinwand, verbinden Sie sie mit Beziehungen, navigieren Sie durch Hierarchien und färben Sie nach beliebigen Attributen ein -- das Diagramm bleibt mit Ihren EA-Daten synchronisiert.

![Diagramm-Galerie](../assets/img/de/16_diagramme.png)

Öffnen Sie die allgemeine Galerie über **Architektur → Diagramme**. Die ebenenspezifischen Einträge sind **Architektur → Geschäft → Business-Diagramm**, **Architektur → Anwendungen → Anwendungsdiagramm** und **Architektur → Technologie → Technologie-Diagramm**.

Ist das ArchiMate-Modul aktiviert, bietet die Galerie auch [native ArchiMate-Diagramme](archimate.md). Wählen Sie **ArchiMate**, um die Versionsauswahl anzuzeigen. **3.2** ist verfügbar. **4.0** erfordert den kommenden Editor. Das Diagramm behält seine Version beim erneuten Öffnen. DrawIO-Diagramme haben keine ArchiMate-Versionsauswahl.

## Diagramm-Galerie

Die Galerie listet jedes Diagramm als kompakte Karte mit Vorschaubild, Name, Autor und der Anzahl der referenzierten Karten auf. **Erstellen**, **Öffnen**, **Details bearbeiten**, organisieren oder **Löschen** Sie jedes Diagramm. Wird ein Diagramm gelöscht, wird es auch aus jeder Entscheidung entfernt, an die es angehängt war (siehe [Diagramme mit Entscheidungen verknüpfen](#linking-diagrams-to-decisions)).

### Diagramme finden

- **Filter-Seitenleiste** — die linke Leiste schränkt die Galerie auf **Alle Diagramme**, **Von mir erstellt** oder Ihre **Favoriten** ein. Mit dem Pfeil lässt sie sich zu einer schmalen Leiste einklappen; auf kleinen Bildschirmen öffnet die Schaltfläche **Filter** sie als eingeblendetes Panel.
- **Suche** — das Suchfeld findet Diagramme anhand ihres Namens, ihres Autors und der Namen der darin gezeichneten Karten, sodass Sie ein Diagramm anhand seines Inhalts finden können.
- **Sortierung** — nach zuletzt aktualisiert, zuletzt erstellt oder Name.
- **Favoriten** — klicken Sie auf den Stern einer Karte, um sie zu Ihren persönlichen Favoriten hinzuzufügen; der Filter **Favoriten** zeigt sie alle an.

### Gruppen

Gruppieren Sie zusammengehörige Diagramme in **Gruppen** — gemeinsame, arbeitsbereichsweite Etiketten. Ein Diagramm kann gleichzeitig zu mehreren Gruppen gehören. In der Kartenansicht zeigt die Galerie jede Gruppe als einklappbare Überschrift; nicht zugeordnete Diagramme erscheinen unter **Nicht gruppiert**.

- Verwenden Sie **Gruppen verwalten** in der Seitenleiste, um Gruppen zu erstellen, umzubenennen, umzufärben oder zu löschen.
- Verwenden Sie **Zu Gruppen hinzufügen…** im Menü eines Diagramms, um es in eine oder mehrere Gruppen einzuordnen (Sie können dabei direkt eine neue Gruppe erstellen).
- Die Auswahl einer Gruppe in der Seitenleiste filtert die Galerie auf genau diese Gruppe.


## Der Diagramm-Editor

**Größenlimits.** DrawIO-Diagramme erlauben bis zu **10 MiB** XML in UTF-8 einschließlich eingebetteter Bilder, sowohl in Standard- als auch in ArchiMate-Notation. Das mitgelieferte Nginx erlaubt **21 MiB** für die gesamte Speicheranfrage einschließlich JSON-Kodierung. Für [native ArchiMate-Diagramme](archimate.md) gilt dasselbe XML-Limit bei anderem Format.

Beim Öffnen eines Diagramms startet der DrawIO-Editor im Vollbildmodus in einem Same-Origin-iframe. Die native DrawIO-Symbolleiste steht für Formen, Verbinder, Text und Layout zur Verfügung -- jede Turbo-EA-Aktion ist über das Rechtsklick-Kontextmenü, die Sync-Schaltfläche in der Symbolleiste und das Chevron-Overlay über jeder Karte erreichbar.

![Diagramm-Editor mit nach Geschäftskritikalität eingefärbten Karten](../assets/img/de/99_diagramm_editor.png)

### Karten einfügen

Verwenden Sie den Dialog **Karten einfügen** (aus der Symbolleiste oder dem Kontextmenü), um Karten zur Leinwand hinzuzufügen:

- **Typen-Chips mit Live-Zählern** in der linken Spalte filtern die Ergebnisse.
- Suchen Sie rechts nach Namen; jede Zeile hat ein Kontrollkästchen. Beschränken Sie den Filter auf einen einzigen hierarchischen Typ, wird die Liste zu einem eingerückten Baum, sodass Sie eine Karte über ihren Zweig finden.
- Markierte Karten erscheinen als Chips über der Liste und bleiben ausgewählt, während Sie Filter oder Suche ändern — entfernen Sie eine mit ihrem ×.
- **Alle angezeigten auswählen** markiert alles, was der aktuelle Filter übrig lässt; **Ausgewählte einfügen** fügt die markierten Karten als Raster auf der Leinwand ein.

Derselbe Dialog öffnet sich im Einzelauswahlmodus für **Verknüpfte Karte ändern** und **Mit bestehender Karte verknüpfen**.

In der Standardnotation zeigt jede Karte auf der Arbeitsfläche ihr **Kartentyp-Symbol** als kleines weißes Glyph in der oberen linken Ecke, neben der Typfarbe — der Typ einer Karte wird also sowohl durch Symbol als auch durch Farbe vermittelt. Das entspricht den in der gesamten Anwendung verwendeten Symbolen und verbessert die Lesbarkeit für farbenblinde Benutzer. Das Symbol erscheint auf ab jetzt eingefügten Karten. Um Symbole zu Karten hinzuzufügen, die bereits auf einem älteren Diagramm liegen, klicken Sie in der Editor-Symbolleiste auf **Kartentyp-Symbole anwenden**. Trägt eine Karte ein eigenes **Logo**, wird stattdessen dieses angezeigt; das Kartentyp-Symbol bleibt als kleines Abzeichen in der Ecke erhalten — so zeigt die Form sowohl, um welches Produkt es sich handelt, als auch um welchen Kartentyp. Logos erscheinen beim Öffnen des Diagramms und werden bei einer Änderung aktualisiert; eine Karte ohne Logo und jede Karte eines Typs, für den ein Administrator Logos deaktiviert hat, wird genau wie zuvor gezeichnet. Ein Häkchen **Kartenlogos** im selben Menü schaltet sie ab, wenn Sie ein schmuckloses Diagramm möchten; standardmäßig ist es aktiv.

### Rechtsklick-Aktionen

- **Synchronisierte Karten**: *Karte öffnen*, *Verknüpfte Karte ändern*, *Karte trennen*, *Aus Diagramm entfernen*.
- **Einfache Formen / nicht verknüpfte Zellen**: *Mit bestehender Karte verknüpfen*, *In Karte umwandeln* (behält die Geometrie und macht aus der Form eine ausstehende Karte mit dem Form-Label), *In Container umwandeln* (verwandelt die Form in ein Swimlane, in dem andere Karten verschachtelt werden können).

### Das Erweiterungsmenü

Jede synchronisierte Karte trägt ein kleines Chevron-Overlay. Ein Klick öffnet ein Menü mit drei Abschnitten, die jeweils in einem einzigen Roundtrip geladen werden:

- **Abhängigkeiten anzeigen** -- Nachbarn über ausgehende oder eingehende Beziehungen, gruppiert nach Beziehungstyp mit Zählern. Jede Zeile ist ein Kontrollkästchen; bestätigen Sie mit **Einfügen (N)**.
- **Drill-Down** -- macht die aktuelle Karte zu einem Swimlane-Container mit ihren `parent_id`-Kindern verschachtelt. Wählen Sie welche Kinder einbezogen werden sollen oder *Alle Kinder einbeziehen*.
- **Roll-Up** -- umschließt die aktuelle Karte und ausgewählte Geschwister (Karten mit gleicher `parent_id`) in einem neuen übergeordneten Container.

Zeilen mit Zähler = 0 sind ausgegraut, und Nachbarn oder Kinder, die bereits auf der Leinwand sind, werden automatisch übersprungen.

Eine ausgeklappte Karte zeigt ein `−`-Symbol zum erneuten Einklappen. Beim Einklappen werden die ausgeklappten Karten von der Leinwand entfernt — Turbo EA fragt daher vorher nach, wenn Sie eine davon verschoben oder umgestaltet haben; beim erneuten Ausklappen erscheinen sie genau dort wieder, wo Sie sie gelassen haben.

Eine Karte oder Beziehung, die Sie von der Leinwand entfernen, während eine Karte ausgeklappt ist, bleibt beim erneuten Ausklappen dieser Karte ausgeblendet — bis Sie die Seite neu laden. Eine Karte, die auf diese Weise etwas auslässt, zeigt oben links ein orangefarbenes `!`: Klicken Sie darauf, um das Entfernte zu vergessen; beim nächsten Ausklappen kommt dann wieder alles zurück.

### Hierarchie auf der Leinwand

Container entsprechen der `parent_id` einer Karte:

- **Eine Karte in** einen gleichtypigen Container ziehen öffnet «Kind» als Kind von «Eltern» hinzufügen?. **Ja** stellt eine Hierarchie-Änderung in die Warteschlange; **Nein** lässt die Karte zurückspringen.
- **Eine Karte aus** einem Container ziehen fragt nach dem Lösen (Setzen von `parent_id = null`).
- **Typenübergreifende Drops** springen still zurück -- die Hierarchie ist auf Karten desselben Typs beschränkt.
- Alle bestätigten Bewegungen landen im Bucket **Hierarchie-Änderungen** im Sync-Drawer mit *Anwenden*- und *Verwerfen*-Aktionen.

### Karten aus dem Diagramm entfernen

Das Löschen einer Karte von der Leinwand wird als rein **visuelle Geste** behandelt -- «Ich möchte sie hier nicht sehen». Die Karte bleibt im Inventar; ihre verbundenen Beziehungs-Kanten verschwinden still mit ihr. Handgezeichnete Pfeile, die keine registrierten EA-Beziehungen sind, werden niemals automatisch entfernt. **Die Archivierung ist Aufgabe der Inventar-Seite**, nicht des Diagramms.

### Kanten löschen

Das Entfernen einer Kante, die eine echte Beziehung trägt, öffnet «Beziehung zwischen QUELLE und ZIEL löschen?»:

- **Ja** stellt die Löschung in den Sync-Drawer; **Alle synchronisieren** sendet das Backend-`DELETE /relations/{id}`.
- **Nein** stellt die Kante an Ort und Stelle wieder her (Stil und Endpunkte erhalten).

### Ansichts-Perspektiven

Das Dropdown **Färben nach** in der Symbolleiste färbt die Karten auf der Leinwand ein:

- **Kartenfarben** (Standard) -- jede Karte nutzt ihre Kartentyp-Farbe.
- **Genehmigungsstatus** -- färbt nach `genehmigt` / `ausstehend` / `defekt`.
- **Feldwerte** -- haken Sie ein Einzelauswahl-Feld unter einem beliebigen Kartentyp auf der Leinwand an. **Mehrere Kartentypen können gleichzeitig je eine Regel tragen** -- Anwendungen nach Kritikalität *und* IT-Komponenten nach Hosting-Modell. Ein Kartentyp ohne Regel behält seine bisherige Farbe, auch eine von Hand gesetzte Füllung; grau wird nur eine Karte, deren eigene Regel keinen Wert findet. Ein zweites Feld innerhalb eines Kartentyps ersetzt das erste, denn eine Karte hat eine Füllung.

Eine schwebende Legende unten links zeigt eine Skala je aktiver Regel. Feldregeln und **Genehmigungsstatus** sind Alternativen, keine Ebenen: die Wahl der einen löscht die andere. Werden alle Regeln abgewählt, kehrt die Leinwand zu den Kartenfarben zurück. Die Wahl wird mit dem Diagramm gespeichert. Dieselbe Legende erscheint auch, wenn das Diagramm im Ansichtsmodus geöffnet oder über seinen veröffentlichten bzw. eingebetteten Link angezeigt wird, damit Leser die Bedeutung der Farben erkennen.

![Diagramm im Ansichtsmodus mit Farblegende](../assets/img/de/99b_diagramm_ansicht_legende.png)

#### Auf Karte anzeigen

Eine zweite Schaltfläche in der Symbolleiste, **Auf Karte anzeigen**, bestimmt, **was jede Form aussagt**. Wählen Sie den **Kartentyp**, den **Untertyp**, den **Alias** (als Zeile *Alias:* angezeigt, nur auf Karten, die einen haben) oder ein beliebiges Attribut der aktuell auf der Leinwand vorhandenen Kartentypen — jede Form erhält dann kleine Detailzeilen unter ihrem Namen. Die Felder stehen unter dem Kartentyp, zu dem sie gehören; ein Feld, das mehrere dieser Typen teilen, steht unter **Gemeinsam**. Eine eigene Schaltfläche neben **Färben nach**, damit für keine der beiden Listen an der anderen vorbeigescrollt werden muss. **Alle löschen** entfernt sämtliche Häkchen auf einmal.

Jede Auswahl wird auf der Form gezeichnet, und die Form **wächst mit**. Zwei Zeilen passen ohnehin in eine Karte, es ändert sich also nichts, bis Sie eine dritte anhaken; ab dann wird jede Karte pro Auswahl etwas höher und schrumpft wieder, wenn Sie eine wegnehmen. Eine von Hand vergrößerte Karte behält Ihre Höhe: sie gewinnt oder gibt lediglich den Platz einer Zeile.

Diese Zeilen werden mit dem Diagramm gespeichert, sodass alle Lesenden — auch beim Öffnen eines veröffentlichten Links — dieselben Formen sehen. Karten, die über **Ausklappen** auf die Leinwand kommen, tragen dieselben Zeilen wie jede andere Karte und wachsen genauso. Karten in einem **Drill-Down**- oder **Roll-Up**-Container zeigen, was in ihre Kachel passt: eine höhere Karte würde die Zeile darunter überdecken. Die Titelleiste des Containers selbst wächst dagegen mit ihren Zeilen — und sein Inhalt rückt mit nach unten —, sodass die Umwandlung einer Karte in einen Container nie kostet, was sie ausgesagt hat.

Die Schaltfläche **Diagramm erstellen** im [Abhängigkeitsbericht](reports.md) überträgt ihre eigenen Kartenanzeige-Einstellungen, sodass ein aus einem Bericht erzeugtes Diagramm genau die Zeilen zeigt, die der Bericht zeigte — und zwar alle, auch die, für die der Bericht selbst keinen Platz hatte.

### Wie Beziehungskanten gezeichnet werden

Jede Turbo-EA-Beziehung sieht auf der Leinwand gleich aus, unabhängig davon, wie sie dorthin gelangt ist — von Hand mit der Beziehungsauswahl gezeichnet oder über **+** / das Erweiterungsmenü aus dem Inventar geholt:

- **Eine neutrale dunkelgraue Linie**, nicht die Farbe der Karte am anderen Ende. Eine Kante *ist* eine Beziehung; sie nach Kartentyp einzufärben wiederholt nur, was der Knoten ohnehin schon sagt.
- **Eine Pfeilspitze am Zielende**, sodass die Richtung auf einen Blick erkennbar ist, ohne das Verb zu lesen. Holen Sie eine Beziehung herein, die *auf* die erweiterte Karte zeigt, sitzt die Pfeilspitze am anderen Ende.
- **Das Verb liest sich in Pfeilrichtung.** Da die Pfeilspitze das Ziel der Beziehung markiert, vervollständigt die Beschriftung stets den Satz *Anfang → Verb → Ende*. Eine Verbindung liest sich damit gleich, von welcher Karte aus Sie auch erweitert haben: Erweitern Sie eine Organisation, sehen Sie *nutzt*; erweitern Sie eine ihrer Anwendungen, steht bei den zurückkommenden Organisationen ebenfalls *nutzt* — nur zeigt der Pfeil in die andere Richtung.
- **Eine gestrichelte Linie**, solange die Beziehung noch aussteht; sie wird durchgezogen, sobald sie ins Inventar übertragen wurde.

#### Anbieter und Konsument

Manche Beziehungen tragen eine **Flussrichtung** — allen voran die Verbindung zwischen einer Anwendung und einer Schnittstelle, bei der eine Anwendung die Schnittstelle *bereitstellt* und andere sie *konsumieren*. Legen Sie sie beim Zeichnen im Beziehungsdialog fest (oder nachträglich im Abschnitt Beziehungen der Karte), und die Pfeilspitze folgt dann den Daten statt der Beziehung:

| Flussrichtung | Pfeilspitze |
|---|---|
| **Anbieter** (Quelle → Ziel) | zeigt auf die Schnittstelle |
| **Konsument** (Ziel → Quelle) | zeigt zurück auf die Anwendung |
| **Bidirektional** | Pfeilspitzen an beiden Enden |

Das entspricht dem, was die [Layered Dependency View](reports.md) bereits zeichnet, sodass Diagramm und Abhängigkeitsbericht übereinstimmen. Verbindungen ohne gesetzte Flussrichtung behalten den einfachen Beziehungspfeil — die Information muss im Modell stehen, bevor ein Diagramm sie zeigen kann.

### Beziehungsbeschriftungen ausblenden

Jede Beziehungskante trägt ihr Verb — *stellt bereit*, *nutzt*, *unterstützt*. In einer dichten Landschaft wird das schnell mehr Rauschen als Information, daher bietet das Überlaufmenü **⋮** die Option **Beziehungsbeschriftungen ausblenden** (und **einblenden**, um sie zurückzuholen).

In einem Diagramm in [ArchiMate-Notation](#archimate-notation) gilt die Einstellung für die Beziehungen, die nicht als ArchiMate-Beziehungen gezeichnet sind; die als solche gezeichneten zeigen nie ein Verb.

Das betrifft nur die Anzeige: Die Beziehung selbst bleibt unverändert, das Ausblenden ist also jederzeit rückgängig zu machen. Die Einstellung wird mit dem Diagramm gespeichert, sodass der schreibgeschützte Viewer, jedes veröffentlichte Diagramm sowie PNG-/SVG-Exporte genau dem entsprechen, was Sie eingerichtet haben. Danach gezeichnete Kanten folgen der aktuellen Einstellung. Selbst beschriftete Anmerkungskanten bleiben unberührt — betroffen sind nur Turbo-EA-Beziehungskanten.

### Sync-Drawer

Die **Sync**-Schaltfläche in der Symbolleiste öffnet den Seiten-Drawer mit allem, was für die nächste Synchronisierung in der Warteschlange steht:

- **Neue Karten** -- in ausstehende Karten umgewandelte Formen, bereit zum Push ins Inventar.
- **Neue Beziehungen** -- zwischen Karten gezeichnete Kanten, bereit zur Anlage im Inventar.
- **Entfernte Beziehungen** -- von der Leinwand gelöschte Beziehungs-Kanten, in der Warteschlange für `DELETE /relations/{id}`. *Im Inventar behalten* setzt die Kante wieder ein.
- **Hierarchie-Änderungen** -- bestätigte Drag-In- / Drag-Out-Container-Bewegungen, in der Warteschlange als `parent_id`-Aktualisierungen.
- **Inventar geändert** -- Änderungen, die seit dem Speichern des Diagramms im Inventar vorgenommen wurden, bereit zur Übernahme auf die Leinwand. Jede Zeile bietet die passende Aktion, und **Alle übernehmen** löst alle Zeilen auf einmal:
    - eine **umbenannte** Karte -- *Update übernehmen* schreibt die Zellbeschriftung neu;
    - eine **gelöschte** oder **archivierte** Karte -- *Vom Diagramm entfernen* nimmt die Zelle (samt ihrer Kanten) von der Leinwand;
    - eine **gelöschte Relation** -- *Kante vom Diagramm entfernen* nimmt die veraltete Kante von der Leinwand;
    - eine Relation mit geänderter **Flussrichtung** -- *Update übernehmen* richtet die Pfeilspitze nach dem Inventar aus.

![Synchronisierungsleiste im Diagramm-Editor](../assets/img/de/99a_diagramm_synchronisierung.png)

Turbo EA **prüft bei jedem Öffnen eines Diagramms automatisch auf Inventaränderungen** -- ein blaues Badge auf der Sync-Schaltfläche der Symbolleiste zählt die zu prüfenden Änderungen. Nichts wird ohne Ihre Bestätigung angewendet; das Badge lädt nur in die Seitenleiste ein. Die Schaltfläche **Updates prüfen** in der Seitenleiste führt dieselbe Prüfung bei Bedarf erneut aus.

Die Sync-Schaltfläche der Symbolleiste zeigt eine pulsierende «N unsynchron»-Pille, sobald ausstehende Arbeit existiert. Das Verlassen des Tabs mit nicht synchronisierten Änderungen löst eine Browser-Warnung aus, und die Leinwand wird alle fünf Sekunden im lokalen Speicher gespeichert, damit ein versehentlicher Refresh beim erneuten Öffnen wiederhergestellt werden kann. Sie können einen Entwurf im selben Browser mit demselben Konto wiederherstellen. Ältere Entwürfe ohne Angabe ihres Besitzers bleiben im Browser und werden nicht zur Wiederherstellung angeboten.

### ArchiMate®-Notation {: #archimate-notation }

Ein Diagramm kann in der **Standardnotation** von Turbo EA gezeichnet werden — den oben beschriebenen farbigen Karten mit Symbolen und grauen Pfeilen — oder in der **ArchiMate-Notation**, in der Karten als ArchiMate-4-Formen und Beziehungen als ArchiMate-Beziehungslinien gezeichnet werden. Die Notation gehört zu jedem einzelnen Diagramm, ein Team kann also beide Arten nebeneinander führen.

Für Draw.io: **Auswahl.** Der Dialog **Neues Diagramm** enthält eine Auswahl **Notation** (**Standard** oder **ArchiMate®**). Ein neues Diagramm beginnt in der Standardnotation, sofern Sie nicht **ArchiMate®** wählen; die Wahl wird mit dem Diagramm gespeichert. Die [Layered Dependency View](reports.md#archimate-notation) lässt sich über ihr Menü **Ansichtsoptionen** auf dem Bildschirm ebenfalls in ArchiMate-Notation anzeigen.

**Was ein Diagramm in ArchiMate-Notation zeichnet:**

- **Karten als ArchiMate-Elemente.** Jede Karte wird als das Element gezeichnet, dem ihr Kartentyp — oder ihr Untertyp — im [Metamodell](../admin/metamodel.md#archimate-mapping) zugeordnet ist: eine Anwendung als Anwendungskomponente, eine Organisation als Geschäftsakteur, eine Hardware-IT-Komponente als Gerät usw. Name der Karte, Link zum Inventar und die Zeilen unter **Auf Karte anzeigen** funktionieren wie bei jeder anderen Karte.
- **Ebenenfarben.** Jede Form wird mit der Farbe ihrer ArchiMate-Ebene gefüllt — den Farben, die die ArchiMate-4-Bibliothek von DrawIO verwendet, sodass eine Karte zu einer aus dieser Bibliothek gezogenen Form passt —, unabhängig von der Farbe des Kartentyps an anderer Stelle in Turbo EA.
- **Beziehungen als ArchiMate-Beziehungen.** Eine Beziehung, deren Typ zugeordnet ist, wird als diese Beziehung mit eigener Linie und Pfeilspitze gezeichnet (Bedienung, Realisierung, Zuordnung, Zugriff, Fluss, Auslösung, …) und zeigt in die Richtung, in die die ArchiMate-Beziehung verläuft. Eine Beziehung, deren Typ Fluss zugeordnet ist — standardmäßig Anwendung zu Schnittstelle —, zeigt wie in der Standardnotation in die Richtung ihrer Flussrichtung (Anbieter oder Konsument).
- **Kein Verb auf ArchiMate-Linien.** Eine als ArchiMate-Beziehung gezeichnete Linie zeigt kein Verb: Die Linie selbst sagt, was die Beziehung ist. Eine Linie, die nicht als ArchiMate-Beziehung gezeichnet wird — meist weil ihr Beziehungstyp keine ArchiMate-Zuordnung hat —, behält den Standardpfeil und ihr Verb, und **Beziehungsbeschriftungen ausblenden** blendet diese weiterhin aus.
- **Halbe Deckkraft für Nicht-Synchronisiertes.** Mehrere ArchiMate-Formen und -Linien sind per Definition gestrichelt; eine Karte oder Beziehung, die noch nicht ins Inventar übertragen wurde, wird daher mit halber Deckkraft statt gestrichelt gezeichnet.
- **Die ArchiMate-Bibliothek in DrawIO.** Das Formenpanel von DrawIO öffnet auch seine ArchiMate-4-Bibliothek, sodass Sie Elemente ohne Kartentyp in Turbo EA — eine Junction, eine Anforderung — als einfache Formen hineinziehen können. Die Bibliotheken, die Sie für Ihre anderen Diagramme gewählt haben, ändern sich dadurch nicht.

**Ein bestehendes Diagramm umstellen.** Öffnen Sie im Editor das Menü **⋮** (**Weitere Aktionen**) und wählen Sie **ArchiMate-Notation anwenden** — oder in einem ArchiMate-Diagramm **Standardnotation anwenden**. Ein Dialog nennt die Änderungen; erst nach einem Klick auf **Anwenden** geschieht etwas. Turbo EA lädt zuerst die Karten und Beziehungen auf der Arbeitsfläche aus dem Inventar; schlägt das fehl, wird es gemeldet und nichts geändert. Dann, in einem Schritt:

- **Zur ArchiMate-Notation:** Jede Karte, deren Kartentyp (oder Untertyp) ein Element hat, wird als dieses Element neu gezeichnet. Eine **von Hand gewählte Füllfarbe dieser Karten wird durch die Ebenenfarbe ersetzt**, und **Karten-Logos werden entfernt**. Beziehungslinien, deren Typ eine Beziehung hat, werden als diese Beziehung neu gezeichnet und verlieren ihr Verb.
- **Zur Standardnotation:** Jede als ArchiMate-Element gezeichnete Karte wird wieder zu einer Standardkarte in Farbe und Symbol ihres Kartentyps — wiederum unter Ersetzung einer von Hand gewählten Füllung —, und Karten-Logos kehren zurück, wenn das Diagramm sie zeigt. Beziehungslinien werden wieder Standardpfeile, und ihre Verben kehren zurück, es sei denn, das Diagramm blendet Beziehungsbeschriftungen aus.
- **Unberührt bleiben:** Container (sie behalten ihr Aussehen; die darin liegenden Karten werden umgestellt), nicht mit einer Karte verknüpfte Formen, Karten, die Sie in eine andere Form verwandelt haben (eine Ellipse, eine Wolke, …), Positionen und Größen der Karten, Textgröße und -stil, Routing und Wegpunkte der Linien, Beziehungslinien, deren Typ keine ArchiMate-Beziehung hat (einschließlich der von Ihnen gesetzten Pfeilspitzen oder Strichelungen; nur ihr Verb folgt der Beschriftungseinstellung des Diagramms), Karten, deren Typ ein Administrator ausgeblendet hat, und — beim Anwenden oder Aktualisieren der ArchiMate-Notation — Linien, deren Typ ausgeblendet ist. Diese bleiben genau so, wie sie sind, und die Meldung nennt, wie viele Karten und Linien unverändert bleiben mussten.

Das Neuzeichnen ist **ein Rückgängig-Schritt**: Ein einzelnes Strg+Z (Cmd+Z auf dem Mac) stellt jede Form und Linie wieder her. Um das Diagramm selbst wieder auf die andere Notation umzustellen, führen Sie die entgegengesetzte Aktion im selben Menü aus. Eine Meldung nennt, wie viele Karten und Beziehungslinien neu gezeichnet wurden. Speichern Sie das Diagramm, um die Änderung zu behalten.

**Ein ArchiMate-Diagramm aktualisieren.** In einem ArchiMate-Diagramm bietet dasselbe Menü auch **ArchiMate-Formen und -Linien aktualisieren**. Es zeichnet Karten und Beziehungslinien nach der aktuellen Zuordnung neu, wie die Umstellung in einem Rückgängig-Schritt: Karten und Linien, die bereits übereinstimmen, bleiben genau so, wie sie sind, eine Karte, deren Typ inzwischen sein Element verloren hat, wird wieder zur Standardkarte, und eine Linie, deren Beziehungstyp ihre Beziehung verloren hat, wird wieder zum Standardpfeil mit ihrem Verb. Wie bei der Umstellung wird eine von Hand gewählte Füllung einer ArchiMate-Karte ersetzt; alles, was die Notation nicht zeichnet, bleibt erhalten.

**Grenzen:**

- Karten-Logos und Kartentyp-Symbole werden auf ArchiMate-Formen nicht angezeigt — die Form sagt, um welche Art von Ding es sich handelt —, daher ist **Kartentyp-Symbole anwenden** in einem ArchiMate-Diagramm nicht verfügbar (das Menü nennt den Grund unter dem Eintrag).
- Ein Kartentyp (oder Beziehungstyp) ohne ArchiMate-Zuordnung behält in einem ArchiMate-Diagramm die Standardform (bzw. den Standardpfeil). Ein Administrator kann ihn im Metamodell zuordnen.
- Eine spätere Änderung einer Zuordnung oder einer Kartentypfarbe zeichnet bereits gezeichnete Diagramme nicht neu. Führen Sie **ArchiMate-Formen und -Linien aktualisieren** aus, um ein ArchiMate-Diagramm auf den Stand der Zuordnung zu bringen.
- Die [Layered Dependency View](reports.md#dependencies-report) vergleicht Standard, Studio 3.2 und Draw.io 4.0. Wählen Sie beim Erstellen ein unterstütztes Ziel. Bestehende native Modelle bleiben in Studio.

ArchiMate® ist eine eingetragene Marke von The Open Group.

### Versionsverlauf {: #version-history }

Das Wiederherstellen einer Draw.io-Version ändert nur die Zeichnung. Vergleichen Sie die wiederhergestellten Seiten mit dem Inventar und verwenden Sie Sync separat, wenn Sie die Verknüpfungen aktualisieren möchten. Wenn eine Version auf eine Karte verweist, die Sie nicht sehen können, können Sie diese Version weder ansehen noch wiederherstellen. Ist Ihr Kartenzugriff eingeschränkt, gilt dasselbe, wenn die Verweise nicht geprüft werden können. Die aktuelle Zeichnung bleibt unverändert.

Jede Speicherung, die die Zeichenfläche ändert, wird als Version des Diagramms aufbewahrt — die gesamte Datei, alle Seiten, zusammen mit der Farbansicht, den auf Karten angezeigten Feldern und der Notation. Die **letzten 20 Versionen** bleiben erhalten; entsteht durch eine Speicherung eine 21., entfällt die älteste. Wird nur der Name, die Beschreibung oder werden nur die verknüpften Karten geändert, entsteht keine Version. Auch eine Änderung nur der Farbansicht oder der auf Karten angezeigten Felder erzeugt keine, doch dieser Zustand geht nicht verloren: Die nächste Speicherung oder Wiederherstellung bewahrt ihn zuerst als eigene Version ohne Namen auf. Speicherungen eines KI-Assistenten über den [MCP-Server](../admin/mcp.md) sind ebenfalls Versionen und zeigen einen **MCP**-Chip.

Öffnen Sie ihn über **Versionsverlauf** im Menü **Weitere Aktionen** (⋮) des Editors oder über die Schaltfläche **Versionsverlauf** in der Symbolleiste des Ansichtsmodus des Diagramms. Jede Version zeigt, wann und von wem sie gespeichert wurde, wie viele Seiten sie hat, sowie eine Markierung für die **Aktuelle** Version (keine, solange das Diagramm eine Änderung enthält, die noch keine Version ist, etwa eine neue Farbansicht), eine Wiederherstellung (**Wiederhergestellt aus Version N**) und, bei einem Diagramm, das vor dem Versionsverlauf gezeichnet wurde, die damalige Zeichenfläche (**Vor dem Versionsverlauf**).

![Versionsverlauf eines Diagramms](../assets/img/de/99c_diagramm_versionsverlauf.png)

- **Vorschau** öffnet die Version schreibgeschützt im selben Viewer wie der Ansichtsmodus. Wechseln Sie mit den Seitensteuerungen unten zwischen ihren Seiten.
- **Wiederherstellen** stellt die Version nach Ihrer Bestätigung wieder her, alle Seiten eingeschlossen. Die bisherige Zeichenfläche geht nicht verloren: Sie bleibt in der Liste, und die Wiederherstellung wird als neue Version aufgezeichnet, sodass sie sich durch Wiederherstellen der davorliegenden Version rückgängig machen lässt. Name, Beschreibung, verknüpfte Karten und Freigabeeinstellungen des Diagramms ändern sich nicht.

Wenn Sie aus dem Editor heraus wiederherstellen, lädt der Editor mit der wiederhergestellten Datei neu. Im Editor nicht gespeicherte Änderungen werden verworfen; die Bestätigung weist darauf hin, wenn es welche gibt.

Der Versionsverlauf erfordert die Berechtigung zum Bearbeiten von Diagrammen (`diagrams.manage`). Ein gelöschtes Diagramm nimmt seine Versionen mit, und Versionen sind nicht Teil einer [Workspace-Übertragung](../admin/workspace-transfer.md).

### Diagramme mit Karten verknüpfen

Diagramme können von der Registerkarte **Ressourcen** einer Karte aus mit **jeder beliebigen Karte** verknüpft werden (siehe [Karten-Details](card-details.de.md#registerkarte-ressourcen)). Wenn ein Diagramm mit einer **Initiative**-Karte verknüpft ist, erscheint es auch im Modul [EA Delivery](delivery.md) zusammen mit SoAW-Dokumenten.

### Diagramme mit Entscheidungen verknüpfen {: #linking-diagrams-to-decisions }

Ein Diagramm kann auch an eine Architekturentscheidung angehängt werden, über den Abschnitt **Diagramme** im Editor der Entscheidung (siehe [Diagramme einer Entscheidung](grc.md#decision-diagrams)). Die Entscheidung zeigt das Diagramm so, wie es jetzt ist: Wird das Diagramm bearbeitet, ändert sich, was die Entscheidung zeigt, selbst bei einer unterzeichneten Entscheidung; wird das Diagramm gelöscht, wird es aus jeder Entscheidung entfernt, an die es angehängt war.

## Data Modeller

Öffnen Sie **Data Modeller** über **Architektur → Anwendungen**. Die obere Zeile enthält **Kartenfarben**, **Auf Karte anzeigen** und **Synchronisieren**. Die Werkzeugleiste darunter enthält Zeichenaktionen, Seitenleisten, Zoom, Filter und SVG-Export. Das Diagramm beginnt mit der zuletzt freigegebenen Zeichnung. Prüfen Sie das Inventar mit **Synchronisieren** erneut und sehen Sie die Ergebnisse unter **Inventaränderungen** ein.

![Diagramm der Beziehungen zwischen Geschäftsobjekten mit dem führenden System und der Karte des ausgewählten Geschäftsobjekts](../assets/img/de/105_beziehungen_geschaeftsobjekte.png)

Ziehen Sie an der Linie oder ihren Griffen, um ein Segment zu verschieben, einen Knick hinzuzufügen oder den Anschluss am Rand eines Objekts zu versetzen. Speichern Sie den neuen Verlauf. Eine einfache Linie steht für eins. Ein Krähenfuß steht für viele (N oder M). Über **Punktraster** blenden Sie die Punkte im Hintergrund ein oder aus. Der Browser speichert Ihre Auswahl für jedes Diagramm.

Klicken Sie mit der rechten Maustaste auf eine Verbindungslinie und wählen Sie **Gerade** oder **Rechtwinklig**. Die Linienführung bleibt beim Verschieben eines Knotens sowie nach dem Speichern und erneuten Öffnen des Diagramms erhalten.

Halten Sie die linke Maustaste auf dem Hintergrund gedrückt und ziehen Sie, um die Ansicht zu verschieben. Mit dem Mausrad scrollen Sie vertikal, mit **Umschalt** und dem Mausrad horizontal und mit **Strg** und dem Mausrad zoomen Sie. Sie können auch den Fokus auf die Arbeitsfläche setzen und die Pfeiltasten verwenden.

Öffnen Sie **Tastenkürzel** in der Symbolleiste, um die verfügbaren Befehle zu sehen. Mit der Schaltfläche für den Seitenbereich blenden Sie die Kartendetails ein oder aus. Wenn Sie ein Geschäftsobjekt auswählen, werden seine Details wieder angezeigt.

Mit Bearbeitungsrechten können Sie Änderungen am aktuellen Diagrammentwurf mit **Rückgängig** und **Wiederholen** zurücknehmen oder erneut anwenden. Mit **Löschen** entfernen Sie ausgewählte Geschäftsobjekte beim Speichern aus dem Diagramm. Ihre Karten und Verknüpfungen bleiben im Inventar verfügbar. Für eine ausgewählte Linie gelten die übliche Bestätigung und Synchronisierung. **Kopieren** und **Einfügen** öffnen für jedes kopierte Geschäftsobjekt einen neuen Entwurf, sodass Sie vor dem Hinzufügen seinen Namen ändern können. Wenn Sie eine gespeicherte Karte umbenennen, wird das Inventar aktualisiert. Synchronisieren Sie die Änderung, um den neuen Namen in das Diagramm zu übernehmen.

1. Prüfen Sie die hinzugefügten, aktualisierten oder entfernten Geschäftsobjekte und Verknüpfungen.
2. Wenn Sie das Diagramm bearbeiten dürfen, klicken Sie bei den gewünschten Änderungen auf **Synchronisieren**. Die Änderungen erscheinen auf Ihrer Leinwand. Wurde beispielsweise ein Geschäftsobjekt umbenannt und dem Untertyp **Dokument** zugeordnet, erhält es an derselben Position den neuen Namen und eine gefaltete Ecke.
3. Klicken Sie auf **Speichern**, um den aktualisierten Stand freizugeben. Bis dahin sehen andere Benutzer den vorherigen Stand. Wurde ein Inventareintrag inzwischen erneut geändert, prüfen Sie ihn, bevor Sie die neue Fassung übernehmen.

Bei diesem Abgleich und dieser Synchronisierung werden die Daten aus dem Inventar gelesen. Bestätigte Entfernungen von Linien, deren Beziehungen noch aus dem Inventar gelöscht werden sollen, erscheinen in einer separaten Liste. Synchronisieren Sie diese Entfernungen separat.

### Einen Entwurf für Beziehungen zwischen Geschäftsobjekten wiederherstellen

Der Editor hält einen Entwurf in Ihrem Browser vor und aktualisiert ihn während der Bearbeitung etwa alle fünf Sekunden. Wenn Sie **Beziehungen zwischen Geschäftsobjekten** im selben Browser mit demselben Konto erneut öffnen, erscheint der zuletzt freigegebene Stand. Ist ein Entwurf verfügbar, wählen Sie **Wiederherstellen**, um Ihre Änderungen auf die Leinwand zu übernehmen, oder **Verwerfen**, um den Entwurf zu löschen. Andere Benutzer sehen Ihre Änderungen erst, wenn **Speichern** oder **Speichern und schließen** erfolgreich war.

Jeder geöffnete Editor hält einen eigenen Entwurf vor. Sind mehrere Entwürfe verfügbar, wird nach dem Verwerfen des angezeigten Entwurfs der nächste angeboten. Wenn Sie einen Entwurf wiederhergestellt haben, können Sie den Editor erneut öffnen, um einen weiteren Entwurf wiederherzustellen.

Wenn **Speichern** meldet, dass ein Geschäftsobjekt oder eine Verknüpfung mit einer Anwendung abgelehnt wurde, klicken Sie neben dem Eintrag auf **Verwerfen**. Wenn Sie ein neues Geschäftsobjekt verwerfen, werden auch seine Position und die davon abhängigen Verknüpfungen aus dem Entwurf entfernt. Anschließend können Sie Ihre übrigen Änderungen speichern.

Ist ein Geschäftsobjekt während der Bearbeitung nicht mehr verfügbar, überspringt **Speichern** dessen Position und speichert die Positionen, die Sie weiterhin aktualisieren können.

Eine entfernte Linie kann auch im wiederhergestellten Diagramm fehlen. Beim erneuten Öffnen ist die Liste der vorgemerkten Löschungen leer. Wenn die Beziehung noch vorhanden und für Sie sichtbar ist, können Sie die Linie über **Änderungen im Inventar** zurückholen. Um die Beziehung aus dem Inventar zu löschen, bestätigen Sie die Entfernung in der aktuellen Sitzung erneut und klicken Sie auf **Entfernung synchronisieren**.

**Speichern und schließen** lässt den Editor geöffnet, wenn Sie noch Änderungen prüfen müssen. Bei vorgemerkten Löschungen aus dem Inventar warnt der Editor Sie vor dem Schließen.

## Ein Diagramm außerhalb von Turbo EA teilen

Ein Diagramm kann als **schreibgeschützter Link** veröffentlicht und in eine Wiki-Seite wie Confluence eingebettet werden. Ist die Anmeldung erforderlich, sehen Besucher den Namen und Inhalt erst nach der Authentifizierung.

Öffnen Sie in der Galerie das **⋮**-Menü des Diagramms und wählen Sie **Teilen / einbetten…**. Das Veröffentlichen erfordert die Berechtigung *Diagramme veröffentlichen*, die getrennt von der Bearbeitungsberechtigung vergeben wird — eine Administratorin erteilt sie bewusst.

Der Dialog bietet zwei Optionen und zwei Zeichenfolgen zum Kopieren:

- **Jeder mit dem Link** — keine Anmeldung. Behandeln Sie den Link wie ein Passwort: Wer ihn weitergeleitet bekommt, kann das Diagramm sehen.
- **Nur angemeldete Personen** — Besucher authentifizieren sich über Ihren Identitätsanbieter, optional beschränkt auf bestimmte E-Mail-Domains. Es wird kein Turbo-EA-Konto für sie angelegt. In einer Einbettung öffnet sich die Anmeldung in einem kleinen Pop-up-Fenster, und Turbo EA muss über HTTPS bereitgestellt werden, damit die Sitzung im Frame erhalten bleibt; Besucher melden sich einmal pro Website an, in die das Diagramm eingebettet ist.

Alle Seiten müssen unkomprimiertes Draw.io-XML verwenden, damit Turbo EA private Metadaten entfernen kann. Ist eine Seite komprimiert oder nicht lesbar, kann der öffentliche Link die Zeichnung nicht anzeigen. Sie können das private Diagramm weiterhin bearbeiten oder die Freigabe deaktivieren.

Die veröffentlichte Seite zeigt nur das Bild. Sie lässt sich verschieben und zoomen, es gibt jedoch keinen Absprung zu Kartendetails, und die Kartenkennungen hinter den Formen werden entfernt, bevor das Diagramm den Server verlässt. Das Deaktivieren der Veröffentlichung wirkt sofort, auch für Personen, die gerade zusehen. Ein späteres erneutes Veröffentlichen stellt denselben Link wieder her, sodass bereits eingefügte URLs weiter funktionieren.

!!! warning "Für das Einbetten ist ein Administrationsschritt nötig"
    Aus Sicherheitsgründen darf keine andere Website Turbo EA in einen Frame einbetten, sofern eine Administratorin es nicht erlaubt. Setzen Sie `TURBO_EA_EMBED_ALLOWED_ORIGINS` in `.env` auf die Websites, die Diagramme einbetten dürfen, und starten Sie den Stack neu:

    ```dotenv
    TURBO_EA_EMBED_ALLOWED_ORIGINS=https://ihrunternehmen.atlassian.net
    ```

    Bis dahin funktionieren veröffentlichte Links weiterhin beim direkten Aufruf — sie können lediglich nicht von einer anderen Website eingebettet werden.

### In Confluence einbetten

1. Veröffentlichen Sie das Diagramm und kopieren Sie den **Einbettungscode** aus dem Teilen-Dialog.
2. Bitten Sie eine Administratorin, Ihre Confluence-Basis-URL zu `TURBO_EA_EMBED_ALLOWED_ORIGINS` hinzuzufügen.
3. Fügen Sie in Confluence ein **HTML**-Makro ein (oder *Iframe* / *HTML include*, je nachdem, was Ihre Instanz zulässt) und setzen Sie den Einbettungscode ein.

Erlaubt Ihr Confluence keine HTML-Makros, fügen Sie stattdessen den einfachen **Link** ein — er öffnet dieselbe Ansicht in einem neuen Tab.

!!! note "Anmeldung in einer Einbettung"
    Ein für *Nur angemeldete Personen* veröffentlichtes Diagramm zeigt in der Einbettung eine Schaltfläche **Anmelden**. Sie öffnet Ihren Identitätsanbieter in einem kleinen Pop-up-Fenster; sobald sich dieses Fenster schließt, erscheint das Diagramm. Drei Dinge können im Weg stehen: Turbo EA muss über **HTTPS** bereitgestellt werden (Browser behalten die websiteübergreifende Sitzung, die eine Einbettung braucht, nur auf einem sicheren Ursprung); die einbettende Seite muss Pop-ups aus ihren Frames zulassen (ein Sandbox-Frame ohne `allow-popups` blockiert sowohl das Pop-up als auch den Ersatzlink); und in Safari verwenden Sie den Link **Diagramm in einem neuen Tab öffnen**, den die Anmeldeseite anbietet. Unabhängig davon weigert sich Chrome, eine Einbettung von einer Adresse im privaten Netz (eine interne IP oder ein interner Hostname) in eine öffentliche Seite wie Confluence Cloud zu laden — veröffentlichen Sie die Instanz unter einem öffentlichen HTTPS-Hostnamen oder betten Sie sie aus einem Wiki im selben Netz ein.
