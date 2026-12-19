# Projektstammliste (PML)

Öffnen Sie **Projektmanagement → Projektliste** in der Hauptnavigation, um Initiativkarten, Budgets, Risiken, Aufgaben und Termine zu verfolgen. Dies öffnet den bestehenden Arbeitsbereich Projektstammliste mit Statusberichten, Finanzverfolgung und Gantt-Ansichten.

Die Startseite hat zwei Reiter: **Umsetzungskosten**, der erste und der Reiter, auf dem sie sich öffnet, sowie **Portfolio**, das Board der Initiativen. Ein Link auf `/ppm` ohne Reiter oder mit einem unbekannten Reiter öffnet Umsetzungskosten; das Portfolio-Board finden Sie unter `/ppm?tab=portfolio`.

!!! note
    Das PML-Modul kann von einem Administrator in den [Einstellungen](../admin/settings.md) aktiviert oder deaktiviert werden. Wenn deaktiviert, sind PML-Navigation und -Funktionen ausgeblendet.

## Umsetzungskosten {: #build-cost }

![PML-Bericht Umsetzungskosten](../assets/img/de/107_ppm_umsetzungskosten.png)

**Umsetzungskosten** zeigt, was das Initiativenportfolio kostet, aufgeschlüsselt nach Provider, mit dem ERP-Betrag, der dafür verbucht ist. Es ist derselbe Bericht wie der Eintrag **Umsetzungskosten** im Menü **Berichte**, der ihn unter `/reports/build-cost` öffnet (der Eintrag ist ausgeblendet, wenn PML ausgeschaltet ist). Der Bericht **Laufende Kosten** im selben Menü umfasst nur Anwendungen und IT-Komponenten; beide stimmen absichtlich nicht überein, weil Umsetzungskosten nach Initiative berichten.

Der Bericht listet **nur die Initiativen, deren Kosten Sie sehen können**, und nur aktive: Eine archivierte Initiative wird nicht gezählt. Jede Initiative zählt nur ihre **eigenen** Zeilen. Eine übergeordnete Initiative addiert die darunter liegenden Initiativen nicht, und die Seite weist unter den Kacheln darauf hin. Jede Summe ist die Summe der Initiativen, die der Bericht listet. Wenn Sie keine Kosten einer Initiative sehen, zeigt der Bericht *Keine Initiativen für diesen Bericht.* und sagt nichts über Zugriffsrechte.

### Werkzeugleiste

- **Alle Karten** — grenzt den Bericht auf die von Ihnen gewählten Initiativen ein. Deren untergeordnete Initiativen sind ebenfalls enthalten.
- **Time Travel** — das Geschäftsjahr, zunächst mit dem aktuellen ausgewählt. Es bietet die Jahre an, für die Zeilen existieren (siehe [Geschäftsjahre](#build-cost-fiscal-years)).
- **Filter** — die Felder der Initiative und verknüpfte Karten wie im Portfolio-Dashboard, mit **Unterkarten einbeziehen**. Tags werden nicht angeboten. Die Filter werden vom Server angewendet, sodass eine Zahl und die Liste, aus der sie sich ergibt, immer übereinstimmen.

Verwenden Sie die Titelleiste, um den Bericht zu drucken oder als gespeicherten Bericht zu sichern.

### Geschäftsjahre {: #build-cost-fiscal-years }

Jede Zeile gehört zu dem Jahr, in das sie datiert ist: eine Budgetzeile zu ihrem Geschäftsjahr, eine Kostenzeile und ihr ERP-Betrag zu ihrem Datum. Eine Initiative zählt im gewählten Jahr, wenn sie dort eine Zeile hat. Budget und Kosten werden in einer Zahl nie über Jahre hinweg vermischt. Geschäftsjahre beginnen in dem Monat, der unter [Einstellungen](../admin/settings.md#fiscal-year-start) festgelegt ist.

- **Kostenpositionen ohne Datum** gehören zu keinem Jahr. Ihre Summe wird in einem Hinweis angezeigt: *Kostenpositionen ohne Datum: …, außerhalb jedes Geschäftsjahres*.
- **Das Planjahr** (das aktuelle Geschäftsjahr + 1) wird ebenfalls angeboten. Kosten und ERP zeigen dort null, und ein Hinweis sagt das.

### Eingrenzung nach Provider

Der Filter **Provider** grenzt die Zeilen ein, nicht nur die Initiativen. Mit einem gewählten Provider behält der Bericht die damit verknüpften Initiativen und zählt nur die Zeilen dieses Providers, sodass die Summe *wie viel an diesen Provider geht* ausweist. Jede Kostenposition hat einen **wirksamen Provider**: ihren eigenen Provider, sonst den Provider ihrer Budgetzeile, also den übergeordneten Provider.

- Eine Budgetzeile zählt, wenn ihr Provider einer der gewählten Provider ist.
- Eine Kostenzeile und ihr ERP-Betrag zählen, wenn der Provider ihrer Budgetzeile oder ihr wirksamer Provider einer der gewählten Provider ist.

Bei einem gewählten **übergeordneten** Provider zählen also seine Budgetzeilen, ebenso die Kostenzeilen dieses Providers und seiner untergeordneten Provider. Bei einem gewählten **untergeordneten** Provider zählen die Kostenzeilen dieses Providers, aber keine Budgetzeile, weil das Budget beim übergeordneten Provider liegt. In diesem Fall weist ein Hinweis auf der Seite darauf hin: Der untergeordnete Provider zeigt kein Budget, und Budgetauslastung sowie Initiativen über Budget zeigen dann ohne Budget an. Ein Provider, den Sie nicht lesen können, wird als *Nicht angegeben* angezeigt und passt zu nichts. Jeder andere Filter wählt Initiativen aus und behält alle ihre Zeilen.

### Kennzahlenkacheln

| Kachel | Bedeutung |
|------|---------|
| **Initiativen** | Die Anzahl der Initiativen im Bericht |
| **Zugewiesenes Budget** | Budgetzeilen des Jahres |
| **Gesamte zugewiesene Kosten** | Ist-Kosten der Kostenzeilen |
| **Gesamt-ERP** | ERP-Beträge der im Jahr datierten Kostenzeilen |
| **Budgetauslastung** | Kosten ÷ Budget, als Prozentwert. Bei einem Budget von 0 zeigt sie *k. A.* |
| **Restbudget** | Budget − Kosten |
| **Initiativen über Budget** | Initiativen, deren Kosten höher sind als ihr Budget. Bei einem Budget von 0 zählt eine Initiative mit beliebigen Kosten als über Budget |

Eine zweite Zeile liefert eine **Schätzung des Earned Value** für das gesamte Portfolio: **CPI**, **EAC** und **Abweichung bei Fertigstellung**, mit denselben Formeln wie der Tab **Budget & Kosten** einer Initiative. Jede Kachel hat ein **(i)** mit der Formel, einem Rechenbeispiel und der Anzahl der ausgelassenen Initiativen. Der CPI des Portfolios ist die Summe des Earned Value geteilt durch die Summe der Kosten, über die Initiativen mit einer Fertigstellung (0 % eingeschlossen), Kosten und Budget; EAC und Abweichung bei Fertigstellung verwenden das Budget genau dieser Initiativen. Die Zeile umfasst die Initiativen des Berichts mit mindestens einer gezählten Zeile in irgendeinem Jahr und verwendet Gesamtwerte über die Laufzeit, folgt also nicht dem Geschäftsjahr. Jede Initiative zählt nur ihre eigenen Zeilen, daher kann der CPI eines Programms hier vom CPI auf seiner Seite abweichen. Gibt es nichts zu berechnen oder beträgt der CPI 0, zeigt eine Kachel *k. A.*.

### Diagramme

Die Ansicht **Diagramme** hat drei Diagramme. Der Untertitel jedes Diagramms nennt die Frage, die es beantwortet.

- **Wohin fließen die Kosten, nach übergeordnetem Provider** (Ring) — die gesamten Kosten, aufgeteilt nach dem Provider der Budgetzeile. Eine Kostenposition ohne Provider und ein Provider, den Sie nicht lesen können, landen bei *Nicht angegeben*, sodass die Segmente zusammen die gesamten Kosten ergeben.
- **Welche Provider erhalten das Geld** (Balken, sortiert) — die gesamten Kosten, die jeder wirksame Provider erhält. Die sechs größten Provider werden angezeigt, der Rest ist als *Sonstige* zusammengefasst.
- **Budget, Kosten und ERP je Initiative** (Balken, volle Breite) — die zehn Initiativen mit den höchsten Kosten, mit Budget, Kosten und ERP-Beträgen nebeneinander.

Klicken Sie auf einen Eintrag in der Legende eines Diagramms, um seine Reihe ein- oder auszublenden; die Summen folgen den angezeigten Reihen.

Klicken Sie auf ein Segment eines Rings, einen Balken des Provider-Diagramms oder einen Balken des Initiativendiagramms, um die [Initiativenliste](#build-cost-list) darunter auf die dahinterstehenden Initiativen einzugrenzen.

**Gutschriften.** Die Ist-Kosten einer Kostenzeile können negativ sein. Die Kacheln und Balken verwenden die Nettobeträge. Ein Ring lässt jedes Segment weg, dessen Netto null oder darunter liegt, und ein Hinweis darunter führt diese Segmente mit ihren Beträgen auf.

### Radar-Ansicht {: #build-cost-radar }

Neben **Diagramme** zeigt die **Radar-Ansicht** denselben Bericht als zwei Radardiagramme untereinander. **Tabelle** öffnet die [Tabellenansicht](#build-cost-table). Jede Achse ist ein Wert des gewählten Feldes, und der äußere Ring ist die Skala.

![Radar-Ansicht der Umsetzungskosten](../assets/img/de/108_ppm_umsetzungskosten_radar.png)

**Wohin fließt das Geld** (das erste Radar) vergleicht die Achsen nach der gewählten Kennzahl:

- **Radiale Achsen** — die Achsen. Wählen Sie ein Initiativfeld mit Einzelwerten, **Provider** oder **Organization**.
- **Kennzahl** — die Anzahl der Initiativen, das **Budget**, die **Kosten** oder der **ERP**-Betrag.
- **Reihen** — die farbigen Polygone. Wählen Sie **Kategorie** oder ein Auswahlfeld bzw. ein berechnetes Textfeld der Budget- und Kostenzeilen. Jede Reihe wird auf ihrer Achse gestapelt. Klicken Sie auf einen Legendeneintrag, um die Reihe ein- oder auszublenden; die Achsen folgen den sichtbaren Reihen.
- **Skala** — **Gesamt** (die Kennzahl über alle Achsen summiert) oder **Zwischensumme** (die größte Achse).

**Wie es verteilt ist** (das zweite Radar) verwendet dieselbe Kennzahl und dieselben gestapelten Polygone mit eigenen Reihen:

- **Radiale Achsen** und **Kennzahl** — gemeinsam mit dem ersten Radar: Eine Änderung in einem der beiden wirkt in beiden.
- **Reihen** — die farbigen Polygone. Wählen Sie eines der Felder, das auch für die Achsen angeboten wird (dieselbe Liste wie bei Radiale Achsen).
- **Skala** — eigene Skala, **Gesamt** oder **Zwischensumme**.

Klicken Sie auf einen Achsennamen, ein Polygon oder einen Balken eines Radars, um die [Initiativenliste](#build-cost-list) darunter auf die dahinterstehenden Initiativen einzugrenzen.

Unter jedem Radar nennen **Min** und **Max** die niedrigste und die höchste Achse mit ihrem Wert, und die **Streuung** ist das Maximum geteilt durch das Minimum. Nur Achsen über null werden ausgewertet; Achsen bei null oder darunter werden unter dem Radar aufgeführt. Liegt keine Achse über null, zeigt die Streuung *k. A.*.

**Zählregeln**

- **Provider**-Achsen verwenden den Provider jeder Zeile, wie bei der Eingrenzung nach Provider oben: Eine Budgetzeile zählt für ihren eigenen Provider, eine Kostenzeile und ihr ERP-Betrag für ihren wirksamen Provider. Nichts wird doppelt gezählt, die Achsen ergeben daher zusammen die Kennzahl.
- **Organization**-Achsen ordnen jede Initiative einer Organisation zu, und zwar der ersten, mit der sie verknüpft ist.
- **Anzahl der Initiativen** zählt eine Initiative einmal in jeder Reihe, in der sie eine Zeile hat. Eine Initiative mit Zeilen in zwei Reihen zählt in beiden, daher kann die gestapelte Summe höher sein als die Anzahl der Initiativen.
- Eine Kostenzeile übernimmt die Werte ihrer Budgetzeile, und ihr ERP-Betrag übernimmt die Werte ihrer Kostenzeile. Eine Reihe nach Kostenposition legt die Budgetzeilen unter *Nicht angegeben* ab.

Gibt es weniger als drei Achsen, kann kein Radar gezeichnet werden. Dann ersetzen gruppierte Balken es, mit derselben Legende sowie denselben Werten Min und Max.

Die Ansicht und die Auswahlfelder der beiden Radare werden mit dem Bericht gespeichert, sodass sich ein gespeicherter Bericht in derselben Ansicht öffnet. Ein Feld, das nicht mehr existiert, fällt auf seinen Standardwert zurück. Die Auswahl in der Legende wird nicht gespeichert.

### Initiativenliste {: #build-cost-list }

Unterhalb der Diagramme und Radare zeigt eine Liste die Initiativen des Berichts mit ihrem **Budget**, ihren **Kosten** und ihrem **ERP** für das Jahr sowie ihren Terminen. Der Name verlinkt auf die Karte. Klicken Sie auf ein Element eines Diagramms oder Radars, um die Liste zu filtern: Ein Chip nennt die Auswahl, und dessen **×** hebt sie auf. Klicken Sie dasselbe Element erneut oder wechseln Sie die Ansicht, um sie ebenfalls aufzuheben. Die Auswahl wird nicht mit dem Bericht gespeichert.

### Tabellenansicht {: #build-cost-table }

**Tabelle** listet die Initiativen des Berichts zeilenweise mit **Name**, **ID** und allen Feldern des Kartentyps Initiative in der Reihenfolge der Kartenseite. Kostenfelder erscheinen nur, wenn Sie Kosten sehen dürfen. Die Tabelle scrollt seitlich. Die Ansicht wird mit dem Bericht gespeichert, und **Zurücksetzen** kehrt zu den Diagrammen zurück.

!!! tip
    Der Plan eines Projekts (Arbeitspakete, Meilensteine, Aufgaben und Abhängigkeiten, mit ihren externen Referenzen), Statusberichte, Risiken und Aufgabenkommentare lassen sich auch über den [MCP-Server](../admin/mcp.md#available-capabilities) von einem KI-Assistenten lesen und pflegen, mit denselben Berechtigungen `ppm.view` / `ppm.manage`. Jede Änderung wird zuerst als Vorschau gezeigt; Arbeitspakete, Aufgaben, Berichte und Risiken werden nur hier gelöscht.

## Portfolio-Dashboard

![PML Portfolio-Dashboard](../assets/img/de/40_ppm_portfolio.png)

Der Reiter **Portfolio** (`/ppm?tab=portfolio`) ist das Haupt-Board der PML. Es bietet:

- **KPI-Leiste** — Die Anzahl der Initiativen, ihr Gesamtbudget (sofern Ihnen Kosten angezeigt werden) und wie viele beim Zeitplan Im Plan, Gefährdet oder Nicht im Plan sind. Die Werte folgen dem Portfolio: Die Suche, die Subtyp-Auswahl und der Abschnitt **Filter** grenzen sie auf die Initiativen ein, die Sie gerade betrachten
- Im internen Portfolio liegen **Plan** und **Ist** auf derselben Quartalsskala. Ein einzelnes Datum erscheint als Markierung. Berechtigte Personen sehen die genauen Termine. Das öffentliche Portfolio zeigt den Plan.
- **Termine-Spalte** — Neben jeder Initiative eine Zeile **Plan** mit ihren Quartalen und eine Zeile **Ist** mit ihrem tatsächlichen Start- und Enddatum, jeweils eingeleitet durch einen Punkt in der Farbe ihres Gantt-Balkens. Die Zeile **Ist** erscheint nur, wenn die Initiative tatsächliche Termine hat und Sie diese sehen dürfen. Die Spalte **PM** steht rechts, vor **Bericht**.

### Gruppierung und Filterung

Verwenden Sie die Symbolleiste, um:

- **Gruppieren nach** jedem verknüpften Kartentyp (z. B. Organisation, Plattform). Eine Initiative, die mit mehreren Karten dieses Typs verknüpft ist – etwa zwei Anwendungen –, wird in jeder ihrer Gruppen aufgeführt und zählt in den Summen jeder Gruppe mit; die KPI-Leiste zählt sie weiterhin nur einmal
- **Gruppieren nach** einem Untertyp der Initiative (z. B. Programm), aufgeführt in einem zweiten Abschnitt desselben Menüs, um jedes Programm mit allen Initiativen darunter zu sehen (siehe unten)
- **Filtern nach Subtyp** (Idee, Programm, Projekt, Epic)
- **Suchen** nach Initiativname
- **Hierarchie anzeigen** – die Initiativen jeder Gruppe unter ihrer übergeordneten Initiative einrücken (siehe unten)
- **Nach Untertyp untergliedern** – jede Gruppe nach Untertyp aufteilen (siehe unten)

Diese Einstellungen bleiben in der URL erhalten, sodass eine Seitenaktualisierung Ihre aktuelle Ansicht beibehält und ein geteilter Link dasselbe Portfolio öffnet. Das Portfolio merkt sich außerdem seine Suche, Gruppierung, den Subtyp, die Hierarchie-Einstellungen und die Filter in Ihrem Browser und stellt sie wieder her, wenn Sie zurückkehren – über das PML-Menü oder mit dem Zurück-Pfeil, nachdem Sie eine Initiative geöffnet haben. Ein Link mit eigenen Einstellungen öffnet sich mit diesen, und sie werden zu den gemerkten Einstellungen. Das Symbol **Auf Standard zurücksetzen** in der Titelleiste setzt das Portfolio auf seine Standardwerte zurück.

#### Der Abschnitt Filter

Unter der Symbolleiste befindet sich der Abschnitt **Filter**, beim ersten Öffnen des Portfolios eingeklappt, damit das Portfolio im Blick bleibt, und danach so, wie Sie ihn zuletzt verlassen haben; solange er eingeklappt ist, zeigt ein Chip in seiner Kopfzeile, wie viele Filter aktiv sind. Klappen Sie ihn auf, um das Portfolio mit denselben Filtern wie in den Berichten einzugrenzen:

- **Verknüpfte Karten** — behält die Initiativen, die mit den ausgewählten Karten verknüpft sind, zum Beispiel mit einer Organisation oder einer Anwendung. **Unterkarten einbeziehen** behält auch die Initiativen, die mit den Karten unterhalb einer ausgewählten Karte in deren Hierarchie verknüpft sind
- **Tags** — behält die Initiativen, die die ausgewählten Tags tragen
- **Felder** — behält die Initiativen, deren eigene Felder (die Attribute des Kartentyps Initiative) den ausgewählten Werten entsprechen Felder eines Abschnitts, den ein Administrator als **Aus Filtern ausgeblendet** markiert hat, werden nicht angezeigt, doch der Chip **Filter hinzufügen** am Ende der Zeile listet sie auf, durchsuchbar nach Feld- oder Abschnittsname; ein ergänztes Feld hat eine Schaltfläche **×**, die es samt seinen Werten entfernt. **Filter hinzufügen** bietet auch Text-, Zahlen- und Datumsfelder – ein Code, der einen Text enthält, ein Budget zwischen zwei Beträgen, einen Datumsbereich – sowie Kostenfelder für Personen, die Kosten sehen dürfen (siehe [Felder zum Filtern hinzufügen](reports.md#add-filter))
- **Stakeholder** — behält die Initiativen, bei denen eine Stakeholder-Rolle von einer der ausgewählten Personen besetzt ist (ein Auswahlfeld pro Rolle; **(leer)** behält die Initiativen, bei denen niemand die Rolle innehat). Der Filter wird nur Personen angezeigt, die sehen dürfen, wer einer Karte zugewiesen ist, und liest die heutigen Zuweisungen (siehe [Nach Stakeholdern filtern](reports.md#stakeholder-filter)). Ein Portfolio-Link mit einem Stakeholder-Filter zeigt Lesern ohne diese Berechtigung alle Initiativen: Der Filter wird für sie ignoriert

Aktive Filter bleiben in der URL erhalten und werden mit dem Rest des Portfolios gemerkt, sodass ein geteilter Link dasselbe Portfolio öffnet, und sie werden in der Parameterzeile eines Ausdrucks oder Exports aufgeführt. Die ergänzten Felder reisen im Link mit und werden ebenfalls gemerkt. **Alle löschen** leert die Werte im Abschnitt Filter, behält die ergänzten Felder und lässt den Rest der Symbolleiste unverändert; **Auf Standard zurücksetzen** entfernt auch die ergänzten Felder.

#### Die Initiativhierarchie anzeigen

Wenn einige Initiativen im Portfolio eine übergeordnete Initiative haben, die ebenfalls im Portfolio steht, bietet die Symbolleiste **Hierarchie anzeigen** an. Eingeschaltet listet jede Gruppe ihre Initiativen als Baum: Eine untergeordnete Initiative steht eingerückt unter ihrer übergeordneten, der Pfeil vor dem Namen einer übergeordneten Initiative klappt ihren Teilbaum ein oder aus, und jede Zeile zeigt ihren Untertyp, sodass die Rolle jeder Ebene (zum Beispiel Programm → Projekt → Epic) sichtbar bleibt. **Anzeigetiefe** begrenzt den Baum auf seine ersten Ebenen (*Ebene 1*, *Ebene 2*, … oder *Alle Ebenen*).

Die Gruppierung bleibt vorrangig: Die Hierarchie wird **innerhalb jeder Gruppe** aufgebaut, sodass eine Initiative, deren übergeordnete Initiative zu einer anderen Gruppe gehört, in ihrer eigenen Gruppe als Zeile der obersten Ebene erscheint. Die Filter wirken zuerst, und der Baum zeigt, was übrig bleibt: Schließen die Suche oder der Untertypfilter eine übergeordnete Initiative aus, rücken ihre untergeordneten Initiativen auf die oberste Ebene, statt dass die übergeordnete als Kontext erhalten bleibt.

![PML-Portfolio mit angezeigter Hierarchie](../assets/img/de/101_ppm_portfolio_hierarchie.png)

#### Nach Untertyp untergliedern

**Nach Untertyp untergliedern** teilt jede Gruppe in eine Untergruppe je Untertyp auf, in der Reihenfolge, in der die Untertypen am Typ Initiative definiert sind; Initiativen ohne Untertyp stehen zuletzt. Jede Untergruppe hat eine eigene Überschrift, lässt sich einzeln einklappen und hat eine eigene Summenzeile; die Summen der Gruppe umfassen weiterhin alle ihre Initiativen. Solange die Hierarchie angezeigt wird, ist der Schalter nicht verfügbar, da der Baum bereits alle Untertypen umfasst.

#### Nach einem Untertyp der Initiative gruppieren

Das Menü **Gruppieren nach** hat zwei Abschnitte: **Verknüpfte Kartentypen** und **Initiative-Subtypen**, die auf dem Typ Initiative definierten Untertypen. Wählen Sie einen Untertyp — etwa **Programm** —, zeigt das Board eine Gruppe je Programm-Initiative. Das Programm benennt seine Gruppe und ist **nur deren Kopfzeile, nie eine Zeile**; die Gruppe enthält **jede Initiative darunter, auf jeder Ebene** und gleich welchen Untertyps, sodass ein Programm unter einem anderen Programm eine Zeile in der Gruppe des obersten Programms ist.

Die Schlusszeile der Gruppe ersetzt die Summenzeile: Sie trägt den Namen des Untertyps und zeigt das **eigene** Budget, die eigenen Ist-Kosten und Termine des Programms oder — wo es keine eigenen hat — die aus den Initiativen darunter **abgeleiteten** Werte, umrandet, gestrichelt und kursiv dargestellt wie unter *Werte auf übergeordnete Initiativen aufsummieren* beschrieben. Initiativen ohne Programm darüber stehen unter **Nicht gruppiert**. Eine Initiative dazwischen, die Sie nicht sehen dürfen, die archiviert ist oder die ein Portal nicht veröffentlicht, **unterbricht die Kette**: Was darunter liegt, wird nicht mehr dem Programm darüber zugeordnet. **Hierarchie anzeigen** erscheint nur, wenn unterhalb der direkten Kinder eines Programms etwas verschachtelt ist, und der Untertyp-Filter bietet den gruppierenden Untertyp nicht an, weil dessen Initiativen Kopfzeilen und keine Zeilen sind.

#### Werte auf übergeordnete Initiativen aufsummieren

Jede Initiative zeigt ihre eigenen Werte, sobald sie welche hat: Die CapEx- und OpEx-Balken einer übergeordneten Initiative umfassen die auf ihr selbst erfassten Budget- und Kostenzeilen, ihr Gantt-Balken ihr eigenes Start- und Enddatum. Eine übergeordnete Initiative **ohne eigene Budgetzeilen** zeigt stattdessen das Budget der Initiativen darunter, eine **ohne eigene Kostenzeilen** deren Ist-Kosten; in beiden Fällen wird der Balken **umrandet** mit kursiven Werten gezeichnet, und sein Tooltip nennt, welche Hälfte von darunter stammt. Eine ohne **Start- und ohne Enddatum** erstreckt sich vom frühesten Start bis zum spätesten Ende darunter, als **gestrichelter** Balken mit kursiven Quartalen. Ein Tooltip nennt jeweils, wie viele Initiativen erfasst sind. Die drei Regeln gelten unabhängig voneinander – ein Programm, das das Budget hält, während seine Projekte die Ausgaben erfassen, zeigt sein eigenes Budget gegen deren Ist-Kosten, und ein Programm kann eigene Termine haben und trotzdem die Kosten seiner Projekte zeigen –, und schon eine Budgetzeile, eine Kostenzeile oder ein Datum auf der übergeordneten Initiative schaltet diesen Teil auf ihre eigenen Werte zurück. Es zählen nur die Initiativen, die Sie sehen dürfen, und auf einem Portal nur die, die das Portal veröffentlicht. Die Gruppensummen und die KPI-Leiste addieren weiterhin nur erfasste Zeilen, sodass jeder Wert genau einmal zählt.

Die abgeleiteten Werte gibt es nur auf dem PML-Board und auf den Reitern **Übersicht** und **Budget & Kosten** der Initiative selbst. Um eine aufsummierte Summe ins Inventar, in Berichte oder in ein Portal zu bringen, legen Sie ein berechnetes Feld an, das das eigene Budget jeder Ebene zu den Summen ihrer untergeordneten Initiativen addiert – siehe [PML-Werte entlang der Initiativhierarchie aufsummieren](../admin/calculations.md#rolling-ppm-figures-up-the-initiative-hierarchy). Eine PML-Änderung an einer untergeordneten Initiative führt die Berechnungen aller darüberliegenden Initiativen erneut aus, sodass sich die Summe der übergeordneten sofort aktualisiert.

### Drucken und Exportieren

Das Portfolio bietet dieselben Aktionen in der Titelleiste wie die Berichte:

- **Drucken / Als PDF speichern** — Das Druckersymbol druckt das Portfolio so, wie es auf dem Bildschirm aussieht. Die Registerkartenleiste, die Filterleiste und Hover-Popovers werden ausgeblendet, die aktive Gruppierung, der Subtyp, die Suche und die Filter des Abschnitts Filter erscheinen als kompakte Parameterzeile, und das Zeitplanraster wird nicht mehr beschnitten, sodass alle Spalten auf die Seite passen. Sind die Hierarchie oder die Untergliederung eingeschaltet, nennt die Parameterzeile auch diese, mit der Anzeigetiefe.
- **Export nach PowerPoint (.pptx)** — über das **⋮**-Menü. Die erste Folie enthält Titel, Erstellungszeitstempel und die aktiven Filter zusammen mit dem Portfolio in Präsentationsqualität; lange Portfolios werden auf weiteren Folien fortgesetzt und nur zwischen Initiativen getrennt — nie mitten in einer Zeile, einer Gruppenüberschrift oder einer Summenzeile.
- **Export nach Excel (.xlsx)** — ebenfalls über das **⋮**-Menü. Eine Zeile je Initiative mit Gruppe, Subtyp, Projektleitung, Start- und Enddatum, den drei Gesundheitsbewertungen, CapEx/OpEx geplant und tatsächlich sowie dem Datum des letzten Statusberichts. Die Zeilen folgen der Reihenfolge auf dem Bildschirm; solange die Hierarchie angezeigt wird, nennt eine Spalte **Übergeordnet** die übergeordnete Initiative jeder Initiative. Drei Spalten, **Budget aus**, **Kosten aus** und **Termine aus**, geben an, ob Budget, Ist-Kosten und Termine einer Zeile ihre eigenen sind oder die Summe der Initiativen darunter. Ist das Board nach einem Untertyp der Initiative gruppiert, ist die gruppierende Initiative die **erste Zeile ihrer Gruppe**, mit den Werten, die ihre Schlusszeile zeigt.

## Initiativ-Detailansicht

**Tatsächlicher Beginn** und **Tatsächliches Ende** sind eingebaute Felder der Initiativkarte. Ihre Werte können geändert oder geleert werden. Administratoren können Beschriftungen und Positionen im Metamodell ändern. Die Felddefinitionen sind vor dem Löschen geschützt.

Klicken Sie auf eine Initiative, um deren Detailseite mit sieben Tabs zu öffnen:

### Übersicht-Tab

![PML Initiativ-Übersicht](../assets/img/de/41_ppm_uebersicht.png)

Die Übersicht zeigt eine Zusammenfassung der Gesundheit und Finanzen der Initiative, in einer Spalte in dieser Reihenfolge:

- **Beschreibung** — Wird angezeigt, wenn die Initiative eine hat
- **Zeitachse** — Plan- und Ist-Termine und zwei Spuren auf derselben Quartalsskala, mit dem Ring **Fertigstellung** neben den Terminen
- **Gesundheitsübersicht** — Das Berichtsdatum, die Zeit-, Kosten- und Umfangsindikatoren und drei Texte (Zusammenfassung, Errungenschaften, nächste Schritte) aus dem letzten Statusbericht, je nach Sichtbarkeitsberechtigung. **Verwalten** öffnet den Editor für Statusberichte für einen neuen Bericht
- **Risikomanagement** — Die aktiven Risiken (offen und in Minderung): Kacheln, ein Donut nach Bewertungsstufe, dessen Legende Sie anklicken, um eine Stufe aus- oder einzublenden, ein Diagramm nach Status und eine kompakte Heatmap. **Verwalten** öffnet das Popup **Verwalten** auf dem Tab **Risiken**
- **Finanzen** — Budget vs. Kosten für Gesamt, CapEx und OpEx, mit der Abweichung (Kosten minus Budget: grün unter dem Budget, bernsteinfarben darüber); wird Lesern angezeigt, die Kosten sehen dürfen

Die Schaltflächen **Verwalten** erfordern die PML-Verwaltungsberechtigung und Bearbeitungsrechte für die Karte. Der Zurück-Pfeil der Seite, in der Kopfzeile und auf dem Smartphone, führt zum Tab **Portfolio** zurück.

- **Werte von darunter** — Hat die Initiative keine eigenen Budgetzeilen, zeigen ihr Gesamtbudget, ihre Budgetbalken und die Abweichung stattdessen das Budget der Initiativen darunter: kursiv, mit einem ↳-Pfeil markiert, mit umrandeter Budgetspur und einem Tooltip, der nennt, wie viele Initiativen erfasst sind. Hat sie keine eigenen Kostenzeilen, stammen ihre Ist-Kosten auf dieselbe Weise von darunter, mit umrandeten Ausgabenbalken. Beide Seiten werden getrennt entschieden, und die erste eigene Zeile schaltet diese Seite auf die eigenen Werte der Initiative zurück.
- **Unter dieser Initiative** — Hat die Initiative untergeordnete Initiativen, nennt eine Zeile unter den Budgetbalken deren Anzahl, ihr summiertes Budget und ihre Ist-Ausgaben sowie die Spanne ihrer Termine. Sie steht neben den eigenen Werten der Initiative und wird nie zu ihnen addiert. Stammen Budget und Ist-Kosten bereits beide von darunter, nennt die Zeile nur noch die Anzahl und die Terminspanne.

### Statusberichte-Tab

![PML Statusberichte](../assets/img/de/42_ppm_statusberichte.png)

Monatliche Statusberichte verfolgen die Projektgesundheit über die Zeit. Jeder Bericht enthält:

| Feld | Beschreibung |
|------|--------------|
| **Berichtsdatum** | Das Datum des Berichtszeitraums |
| **Zeitplan-Gesundheit** | Auf Kurs, Gefährdet oder Abweichend |
| **Kosten-Gesundheit** | Auf Kurs, Gefährdet oder Abweichend |
| **Umfangs-Gesundheit** | Auf Kurs, Gefährdet oder Abweichend |
| **Zusammenfassung** | Zusammenfassung des aktuellen Status |
| **Errungenschaften** | Was in diesem Zeitraum erreicht wurde |
| **Nächste Schritte** | Geplante Aktivitäten für den nächsten Zeitraum |

Jeder der drei Texte ist auf 250 Zeichen begrenzt. Der Editor zeigt einen Zähler und lässt nicht mehr zu.

### Budget & Kosten-Tab

![PML Budget und Kosten](../assets/img/de/43_ppm_budget_kosten.png)

Das **Geplante Budget** zeigt jede Budgetzeile mit den Spalten **Geschäftsjahr**, **Kategorie** (CapEx oder OpEx) und **Provider**. Die Tabellen scrollen seitlich, wenn sie breiter als die Seite sind. Klappen Sie eine Budgetzeile für ihre **Kostenpositionen** aus und eine Position für ihre Rechnungen unter **Fakturierter Ist-Betrag**. Das Geschäftsjahr beginnt nach den [Einstellungen](../admin/settings.md#fiscal-year-start).

Erfassen Sie Budget-, Kosten-, ERP- und Rechnungsbeträge ohne Umsatzsteuer. Eine Kostenposition enthält je einen Betrag für Geplant, Ist und ERP, jeweils in einer eigenen Spalte. Die Rechnungsübersicht erfasst bereits ausgestellte Rechnungen.

- Die Tabellen für Budget, Kostenpositionen und Rechnungen bieten nur Anlegen, Bearbeiten und Löschen.
- Legen Sie Kostenpositionen aus ihrer Budgetzeile an. Ältere Positionen ohne Budget stehen unter **Kosten ohne Budget**.
- Geben Sie Rechnungsdatum, Belegreferenz und Betrag ein. Verteilen Sie eine Rechnung über mehrere Kostenpositionen, indem Sie unter jeder Position den zugehörigen Teilbetrag erfassen.
- Die Kostenposition zeigt Ist-Kosten, fakturierten und noch zu fakturierenden Betrag. Der Rest sind die Ist-Kosten abzüglich des fakturierten Betrags und kann negativ sein. Das Budget summiert seine Kostenpositionen mit Zwischensummen je Geschäftsjahr und Kategorie.
- Die dokumentierten Budget- und Kostenbeträge bestimmen die Budget- und Ist-Zahlen sowie die Diagramme. Das Erfassen einer Rechnung ändert nur die Rechnungszahlen.

Ist für das Budget ein Anbieter konfiguriert, erscheint er in der Spalte **Provider**; Kostenpositionen übernehmen ihn und können, soweit erlaubt, einen direkt untergeordneten Anbieter wählen. Das Feld wird unter den weiteren Feldern nicht wiederholt. Weitere Felder und Berechnungen finden Sie in [Budget und Kosten konfigurieren](../admin/settings.md#pml-budget-costs).

Wenn eine Initiative keine eigenen Budget- oder Kostenpositionen hat, kann der jeweilige Betrag aus sichtbaren untergeordneten Initiativen kommen. Budget und Kosten werden unabhängig voneinander bestimmt. Abgeleitete Zeilen zeigen einen Strich für zugeordnete Kosten und Rechnungen. Die Summen aktualisieren `costBudget`, `costActual` und `costErp` (**ERP-Kosten**) auf der Karte. Wenn PML-Kostenpositionen vorliegen, sind diese Felder dort schreibgeschützt.

#### Summen

Ein Streifen oben auf dem Tab fasst das Geld der Initiative über ihre gesamte Laufzeit zusammen:

- **Gesamtbudget** und **Gesamtkosten** — die Beträge aus Geplantes Budget und Kostenpositionen. Klicken Sie auf **Gesamtbudget**, um Budget, Kosten und Abweichung nach **CapEx** und **OpEx** aufgeteilt zu sehen.
- **Abweichung** — Kosten minus Budget, mit ihrem Anteil am Budget in Prozent. Sie ist grün, solange die Kosten unter dem Budget liegen, und bernsteinfarben darüber. Die Übersicht und der Initiativbericht zeigen denselben Wert.
- **Insgesamt fakturiert** und **Noch nicht fakturiert** — was fakturiert wurde und die noch nicht fakturierten Kosten, jeweils als Anteil an den Gesamtkosten. Gezählt wird jede Kostenposition, auch Kosten ohne Budget; die Werte können daher höher sein als die Fußzeile von Geplantes Budget.

Eine zweite Zeile zeigt eine **Earned-Value-Schätzung**, die aus der Fertigstellung der Initiative (ihren Arbeitspaketen) und den obigen Summen berechnet wird. Jede Kachel hat ein **(i)** mit der Formel und einem Rechenbeispiel aus den eigenen Werten der Initiative:

- **EV** (Earned Value) = Fertigstellung × Budget
- **CPI** (Kostenleistung) = EV ÷ Kosten. Unter 1 sind die Ausgaben dem geleisteten Fortschritt voraus; darüber liegen sie dahinter.
- **EAC** (Schätzung bei Fertigstellung) = Budget ÷ CPI
- **Abweichung bei Fertigstellung** = EAC − Budget. Positiv bedeutet eine erwartete Überschreitung (bernsteinfarben), negativ eine erwartete Einsparung (grün). Sie hat dasselbe Vorzeichen wie die Abweichung; in der klassischen Earned-Value-Methode wird sie umgekehrt geschrieben.

Dies sind Schätzungen: Die Fertigstellung ist kein Buchungswert, und sie verwenden Gesamtwerte über die Laufzeit, folgen also nicht dem Geschäftsjahr. Ohne Arbeitspakete, ohne Kosten oder ohne Budget zeigen die Kacheln **k. A.** an.

#### Kosten nach Provider

Unterhalb des Streifens zeigen drei Diagramme, wohin das Geld fließt:

- **Wohin fließen die Kosten, nach übergeordnetem Provider** — ein Ringdiagramm der Gesamtkosten nach dem Provider der Budgetzeile. Die sechs größten erhalten ein eigenes Segment, der Rest wird als **Andere** zusammengefasst; in der Mitte steht die Summe der sichtbaren Segmente.
- **Welche Provider erhalten das Geld** — Balken der Gesamtkosten nach dem Provider jeder Kostenposition (der untergeordnete Provider, wenn einer gewählt ist), eingefärbt wie ihr übergeordneter Provider im Ringdiagramm. Die zehn größten erhalten einen eigenen Balken.
- **Werden wir so fakturiert, wie wir ausgeben?** — ein Balken **Kosten** und ein Balken **Fakturiert**, jeweils nach Provider gestapelt, vor einer gestrichelten Linie beim Gesamtbudget. Eine Rechnung zählt für den Provider ihrer Kostenposition.

Klicken Sie auf einen Legendeneintrag, um diesen Provider ein- oder auszublenden; die Summen folgen der Anzeige. Kosten ohne Provider werden als **Nicht angegeben** dargestellt, ein Provider, den Sie nicht sehen dürfen, als **Provider nicht sichtbar** ohne Namen, damit die Diagramme weiterhin die Gesamtkosten ergeben. Ein Provider mit Nettokosten von null oder weniger (zum Beispiel nach einer Gutschrift) wird unter dem Diagramm aufgeführt statt gezeichnet. Ist für Budgets kein Provider konfiguriert, werden die ersten beiden Diagramme durch einen Hinweis ersetzt.

Hat die Initiative keine eigenen Kostenpositionen und stammen ihre Kosten von darunterliegenden Initiativen, verwenden auch Insgesamt fakturiert und die drei Diagramme deren Rechnungen und Provider.

Der Streifen und die Diagramme erscheinen auch im Dialog **Verwalten**, den die Kartenseite bei den Kosten öffnet.

### Risikomanagement-Tab

![PML Risikomanagement](../assets/img/de/44_ppm_risikomanagement.png)

Das Risikoregister verfolgt die Risiken der Initiative. Jedes Risiko hat:

| Feld | Beschreibung |
|------|--------------|
| **Titel** | Kurze Beschreibung des Risikos |
| **Beschreibung** | Das Risiko in vollem Umfang |
| **Wahrscheinlichkeit** | Wahrscheinlichkeitswert (1–5) |
| **Auswirkung** | Auswirkungswert (1–5) |
| **Risikobewertung** | Automatisch berechnet als Wahrscheinlichkeit × Auswirkung |
| **Status** | Offen, In Behandlung, Behandelt, Geschlossen oder Akzeptiert |
| **Gegenmaßnahme** | Geplante Gegenmaßnahmen |
| **Verantwortlicher** | Benutzer, der für die Risikoverwaltung verantwortlich ist |

Eine Übersichtsleiste über dem Raster zeigt **Risiken gesamt**, die Anzahl der Risiken mit dem Status **Offen** und **Hohe Risiken**.

#### Das Risikoraster

Die Risiken werden in einem Raster aufgelistet, das wie das [Inventar](inventory.md) und das [Risikoregister](risks.md#register-grid) aufgebaut ist. Text wird nie abgeschnitten: Jede Zeile zeigt den Titel des Risikos fett mit der **vollständigen Beschreibung** darunter sowie die **vollständige Gegenmaßnahme**, jeweils umbrochen auf so viele Zeilen wie nötig. Webadressen in der Beschreibung und der Gegenmaßnahme sind anklickbar.

| Spalte | Zeigt |
|--------|-------|
| **Risiko** | Den Titel, mit der Beschreibung darunter |
| **Risikobewertung** | Die Bewertung als farbiger Chip, daneben *Wahrscheinlichkeit × Auswirkung* (zum Beispiel **20** *4 × 5*) |
| **Status** | Den Status-Chip |
| **Verantwortlicher** | Den Verantwortlichen des Risikos oder einen Strich |
| **Gegenmaßnahme** | Die geplante Gegenmaßnahme oder einen Strich |
| *(Schaltflächen)* | **Bearbeiten** und **Löschen** |

**Wahrscheinlichkeit** und **Auswirkung** gibt es auch als eigene Spalten; sie sind standardmäßig ausgeblendet — blenden Sie sie im Tab **Spalten** des Filterbereichs ein.

- **Sortieren** — klicken Sie auf eine Spaltenüberschrift. Solange Sie keine eigene Sortierung wählen, steht die höchste Bewertung oben.
- **Spalte filtern** — verwenden Sie die Filter in den Spaltenüberschriften, wie in den anderen Rastern.
- **Spalte fixieren** — klicken Sie auf den Pin in der Überschrift, um die Spalte beim seitlichen Scrollen am linken Rand zu halten; ein erneuter Klick löst sie wieder.
- **Spalten neu anordnen** — ziehen Sie eine Spaltenüberschrift.
- **Spaltenbreite ändern** — ziehen Sie den rechten Rand einer Überschrift oder doppelklicken Sie darauf, um sie an den Inhalt anzupassen; **Zurücksetzen** → **Breiten zurücksetzen** auf dem Tab **Spalten** setzt jede Spalte auf ihre Standardbreite zurück. Eine Zelle mit abgeschnittenem Text zeigt beim Darüberfahren den vollständigen Text; die Spalten **Risiko**, **Verantwortlicher** und **Gegenmaßnahme** umbrechen stattdessen.
- **Zellenmenü** — klicken Sie mit der rechten Maustaste auf eine Zelle (langes Drücken auf Touch-Geräten), um dasselbe Zellenmenü wie in den anderen Rastern zu öffnen.

#### Filterbereich

Der Bereich auf der linken Seite hat zwei Tabs:

- **Filter**
    - **Suche** — durchsucht Titel, Beschreibung, Gegenmaßnahme und Verantwortlichen.
    - **Status** — wählen Sie einen oder mehrere Status-Chips aus.
    - **Risikobewertung** — die Bewertungsstufen **Hoch** (15 oder mehr), **Mittel** (6 bis 14) und **Niedrig** (unter 6).
    - **Verantwortlicher** — die in der Liste vorkommenden Verantwortlichen sowie **Kein Verantwortlicher**.
    - **Alle Filter zurücksetzen** setzt alle Filter auf einmal zurück.
- **Spalten** — die Liste **Spaltenreihenfolge** (ziehen Sie eine Zeile, um eine Spalte zu verschieben, fixieren Sie sie mit ihrem Pin, **Reihenfolge zurücksetzen** stellt die Standardreihenfolge wieder her) und die Liste **Sichtbare Spalten** zum Ein- und Ausblenden von Spalten, mit **Alle auswählen**, um jede Spalte anzuzeigen. Die Spalte Risiko und die Schaltflächen werden immer angezeigt. Sobald die sichtbaren Spalten vom Standard abweichen, kehrt **Zurücksetzen** zu ihm zurück: alle Spalten außer Wahrscheinlichkeit und Auswirkung.

Der Bereich lässt sich zu einer schmalen Leiste einklappen, die anzeigt, wie viele Filter aktiv sind, und seine Kante lässt sich ziehen, um die Breite anzupassen. Auf dem Smartphone ist der Bereich eine Schublade, die über die Filter-Schaltfläche in der Werkzeugleiste geöffnet wird.

#### Werkzeugleiste

Die Werkzeugleiste zeigt, wie viele Risiken aufgelistet sind, und bietet:

- **Gruppieren nach** — gruppiert die Zeilen nach **Status**, **Verantwortlicher** oder **Bewertungsstufe**.
- **Exportieren** — lädt die aktuell angezeigten Risiken als `.xlsx` herunter (siehe unten).
- **Importieren** — lädt Risiken aus einer `.xlsx` (siehe unten).
- **Risiko hinzufügen** — öffnet den Dialog, um ein neues Risiko zu erfassen.

Sortierung, fixierte Spalten, Spaltenreihenfolge, Spaltenbreiten, sichtbare Spalten, Breite des Bereichs und Gruppierung werden in Ihrem Browser gespeichert.

#### Risiken nach Excel exportieren

**Exportieren** lädt die Risiken herunter, die das Raster gerade anzeigt — nach den Filtern des Bereichs, in der Reihenfolge des Rasters — als `.xlsx` mit einer Zeile pro Risiko und den Spalten **Risiko-ID**, **Risikotitel**, **Beschreibung**, **Wahrscheinlichkeit**, **Auswirkung**, **Risikobewertung**, **Status**, **Verantwortlicher** und **Gegenmaßnahme**. Die Datei ist zugleich eine gültige Importdatei: exportieren, in Excel bearbeiten und wieder importieren.

#### Risiken aus Excel importieren {: #importing-risks }

**Importieren** lädt eine `.xlsx`, um Risiken der Initiative hinzuzufügen oder zu aktualisieren. **Vorlage herunterladen** im Dialog liefert eine Arbeitsmappe mit den richtigen Überschriften und einer Beispielzeile.

- Eine Zeile mit einer **Risiko-ID** aus einem Export **aktualisiert** dieses Risiko, und zwar nur die geänderten Felder.
- Eine Zeile **ohne Risiko-ID** **legt** ein neues Risiko **an**.
- Eine Risiko-ID, die die Initiative nicht hat, oder eine, die in der Datei doppelt vorkommt, führt zur **Ablehnung** der Zeile.
- Risiken, die in der Datei fehlen, bleiben unberührt: **Der Import löscht nie**.

Bevor etwas geschrieben wird, listet eine Vorschau jede Zeile als **Neu**, **Aktualisierung** (mit den Feldern, die sich ändern), **Unverändert** oder **Abgelehnt** (mit dem Grund) auf und zählt die Warnungen. Abgelehnte Zeilen werden übersprungen; die Schaltfläche importiert die übrigen Änderungen. Anschließend zeigt ein Ergebnis, wie viele Risiken angelegt, aktualisiert und fehlgeschlagen sind.

| Spalte | Regel |
|--------|-------|
| **Risikotitel** | Erforderlich |
| **Wahrscheinlichkeit**, **Auswirkung** | Eine ganze Zahl von 1 bis 5. Leer bedeutet 3 bei einer neuen Zeile und lässt den Wert bei einer Aktualisierung unverändert |
| **Status** | Offen, In Behandlung, Behandelt, Geschlossen oder Akzeptiert. Leer bedeutet Offen bei einer neuen Zeile und lässt den Status bei einer Aktualisierung unverändert |
| **Verantwortlicher** | Zuordnung per E-Mail, dann per Name. Ein Verantwortlicher, der zu niemandem oder zu mehreren Personen passt, ergibt eine Warnung: Die Zeile wird trotzdem importiert und der Verantwortliche bleibt unverändert |
| **Beschreibung**, **Gegenmaßnahme**, **Verantwortlicher** | Eine leere Zelle leert das Feld bei einer Aktualisierung |
| **Risikobewertung**, jede andere Spalte | Ignoriert — die Bewertung wird immer berechnet |

Spalten werden anhand ihrer Überschrift in Ihrer Sprache oder auf Englisch erkannt. Eine Spalte, die in der Datei fehlt, bleibt bei jedem aktualisierten Risiko unverändert.

### Aufgaben-Tab

![PML Aufgaben-Board](../assets/img/de/45_ppm_aufgaben_board.png)

Der Aufgabenmanager unterstützt **Kanban-Board** und **Listen**-Ansichten mit vier Statusspalten:

- **Zu erledigen** — Noch nicht begonnene Aufgaben
- **In Bearbeitung** — Aufgaben, an denen gerade gearbeitet wird
- **Erledigt** — Abgeschlossene Aufgaben
- **Blockiert** — Aufgaben, die nicht fortgesetzt werden können

Aufgaben können nach Projektstrukturplan (PSP)-Element gefiltert und gruppiert werden. Bei Gruppierung erscheint jedes Arbeitspaket als Gruppe — auch eines, das noch keine Aufgaben enthält; es zeigt einen Hinweis und eine Schaltfläche **Aufgabe hinzufügen**, die den Aufgabendialog mit diesem Paket vorausgewählt öffnet. Meilensteine erscheinen erst, sobald sie eine Aufgabe enthalten. Ziehen Sie Karten zwischen Spalten, um den Status zu aktualisieren. Jede Aufgabe unterstützt:

- Eine Beschreibung, deren Feld im Aufgabendialog beim Tippen wächst — bis zu 16 Zeilen, danach scrollt es
- Prioritätsstufen (Kritisch, Hoch, Mittel, Niedrig)
- Zuständiger (mit Benachrichtigung bei Zuweisung)
- Start- und Fälligkeitsdatum
- Tags zur Kategorisierung
- Kommentare zur Diskussion
- Eine **externe Referenz** (siehe unten)

#### Externe Referenz {: #external-reference }

Oft liegt die Projektstruktur hier und die detaillierte Ausführung in einem anderen Tool — Jira, Microsoft Planner, Azure DevOps oder ähnlich. Eine Aufgabe oder ein Arbeitspaket kann auf den Eintrag verweisen, der es dort verfolgt: Tragen Sie in seinem Dialog unter **Externer Link** die Webadresse des Eintrags ein (sie muss mit `http://` oder `https://` beginnen) und optional unter **Anzeigename** eine kurze Bezeichnung wie `PROJ-123`. Ein Anzeigename braucht einen Link; um die Referenz zu entfernen, leeren Sie beide Felder (das Leeren nur des Links leert auch den Namen). Solange der Link gültig ist, öffnet die Schaltfläche am Ende des Felds ihn in einem neuen Tab.

Die Referenz wird als Link angezeigt, der in einem neuen Tab öffnet: auf der Karte einer Aufgabe im Board und in der Spalte **Referenz** des [Gantt-Diagramms](#gantt-tab) — der Anzeigename, falls vorhanden, sonst ein Link-Symbol (fahren Sie darüber, um die Adresse zu sehen). Ein Klick öffnet den Eintrag, ohne die Aufgabe zu öffnen.

Der Link öffnet das externe Element in einem neuen Tab. Turbo EA liest oder aktualisiert dieses Element nicht. Der Link erscheint weder im gedruckten [Initiativenbericht](#initiative-report) noch in Webportalen.

Anzeigefilter (Ansichtsmodus, WBS-Filter, Gruppierungs-Umschalter) bleiben in der URL zwischen Seitenaktualisierungen erhalten.

### Gantt-Tab {: #gantt-tab }

![PML Gantt-Diagramm](../assets/img/de/46_ppm_gantt.png)

Das Gantt-Diagramm visualisiert den Projektzeitplan mit:

- **Arbeitspakete (WBS)** — Hierarchische Projektstrukturplanelemente mit Start-/Enddaten
- **Aufgaben** — Einzelne Aufgabenbalken, die mit Arbeitspaketen verknüpft sind
- **Meilensteine** — Wichtige Termine, markiert mit Rautenindikatoren
- **Fortschrittsbalken** — Visueller Fertigstellungsgrad. Eine Aufgabe hat keinen eigenen Prozentwert: ihre Füllung folgt ihrem Status — **Zu erledigen (0%)**, **In Bearbeitung (50%)**, **Erledigt (100%)**. Klicken Sie auf den Prozent-Chip einer Aufgabe, um einen Schieberegler zu öffnen, dessen drei Stufen mit diesen Status beschriftet sind; die Wahl einer Stufe ändert den Status, und das Ziehen der Füllung auf dem Balken der Aufgabe tut dasselbe. Ein Blatt-Arbeitspaket hat einen freien Schieberegler in 5%-Schritten. Arbeitspakete mit untergeordneten Arbeitspaketen **oder Aufgaben** zeigen einen schreibgeschützten Chip, dessen Wert automatisch aus dem Teilbaum hochgerechnet wird.
- **Quartalstakte** — Zeitraster zur Orientierung

Interaktion mit dem Gantt-Diagramm:

- **Auf eine Spaltenüberschrift klicken** (Titel, %, Verantwortlich, Startdatum, Enddatum oder Referenz), um die Liste danach zu sortieren: beim ersten Klick aufsteigend, beim zweiten absteigend und beim dritten zurück zur geplanten Reihenfolge. Ein Pfeil neben der Überschrift zeigt die aktive Sortierung. Die Einträge werden unter ihren Geschwistern sortiert, sodass ein verschachteltes Arbeitspaket oder eine verschachtelte Aufgabe unter ihrem übergeordneten Element bleibt. Einträge ohne Verantwortlichen, ohne eigenes Datum oder ohne externe Referenz stehen in beiden Richtungen am Ende, und die **+**-Zeile bleibt unten. Referenz sortiert nach dem, was die Spalte zeigt: dem Anzeigenamen oder, wenn keiner vorhanden ist, der Adresse. Die Auswahl wird in Ihrem Browser gespeichert. Auf einem Smartphone, wo nur Titel und % angezeigt werden, lassen sich nur diese beiden sortieren
- **Auf einen Link in der Spalte Referenz klicken**, um die [externe Referenz](#external-reference) des Arbeitspakets oder der Aufgabe in einem neuen Tab zu öffnen. Der Klick öffnet weder den Dialog des Eintrags noch startet er ein Ziehen. Die Spalte wird auf einem Smartphone nicht angezeigt
- **Eine Zeile in der Aufgabenliste ziehen**, um sie neu anzuordnen: Legen Sie sie über oder unter einer anderen Zeile ab, um sie dort einzufügen, oder auf einem Arbeitspaket, um sie am Ende darin zu verschieben. Direkt unter einem geöffneten Arbeitspaket abgelegt, wird sie zum ersten Element dieses Pakets; auf einer Aufgabe abgelegt, landet sie direkt nach dieser Aufgabe. Arbeitspakete bleiben immer über den Aufgaben mit demselben übergeordneten Element; eine neben einem Arbeitspaket abgelegte Aufgabe landet daher ganz oben bei den Aufgaben ihres übergeordneten Elements. Ein Meilenstein kann keine anderen Elemente enthalten. Solange die Liste nach einer Spaltenüberschrift sortiert ist, heben Sie zuerst die Sortierung auf.
- **Skalenauswahl** — Tag, Woche, Monat, Quartal oder Jahr; die Auswahl wird im Browser gespeichert
- **Zoom-Schaltflächen (+/−)** — Schrittweises Vergrößern bzw. Verkleinern entlang derselben fünf Skalen
- **Punkte an den Balkenenden** — Vom rechten Punkt eines Balkens auf den linken Punkt eines anderen ziehen, um eine Finish-to-Start-Abhängigkeit zu erstellen. Funktioniert zwischen Arbeitspaketen und Aufgaben in jeder Kombination. Zyklen werden automatisch zurückgewiesen. **Pfeil doppelklicken**, um ihn zu entfernen.
- **Die +-Zeile** am Ende der Liste fragt, was erstellt werden soll — ein Arbeitspaket, ein Meilenstein oder eine Aufgabe —, sodass eine dort eingegebene Aufgabe im Aufgaben-Tab landet.

### Kartendetails-Tab

Der letzte Tab zeigt die vollständige Kartendetailansicht mit allen Standardabschnitten.

Unter **Kosten und Zeitplan** steht die **Zeitachse** an erster Stelle, mit der **Fertigstellung** neben den sichtbaren Plan- und Ist-Terminen. **Budget** und **Ist-Kosten** stehen nebeneinander mit einem **Gesamtbudget**-Balken, für Leser, die Kosten sehen dürfen. **Gesundheitsübersicht** und **Risikomanagement** folgen, wie im Übersicht-Tab. Siehe [Initiativübersicht](card-details.md#initiative-summary-initiative-cards).

### Initiativbericht {: #initiative-report }

![PML-Initiativbericht](../assets/img/de/103_ppm_initiativbericht.png)

Die Druckansicht umfasst die sichtbaren Plan- und Ist-Termine, die ausgeklappte Hierarchie und Zwischensummen pro Geschäftsjahr. Der fakturierte Gesamtbetrag erscheint gemäß Berechtigung.

Die Schaltfläche **Bericht** in der Kopfzeile der Initiative, neben dem Untertyp-Chip (auf dem Smartphone ein Symbol), öffnet den **Initiativbericht**: eine schreibgeschützte Seite, die zusammenfasst, was die Tabs zeigen, gestaltet wie die anderen Berichte, mit dem Namen der Initiative als Titel und einem Zurück-Pfeil, um zur Initiative zurückzukehren. Die Chips unter **Abschnitte** in der Werkzeugleiste blenden jeden Abschnitt ein oder aus; beim ersten Mal werden alle angezeigt, und Ihre Auswahl wird in Ihrem Browser gespeichert:

| Abschnitt | Was angezeigt wird |
|-----------|--------------------|
| **Übersicht** | Kacheln für **Gesamtbudget**, **Gesamtkosten**, **Abweichung** (Kosten minus Budget) und **Fertigstellung**; die **Gesundheitsübersicht** mit den drei Bewertungen des neuesten Statusberichts in Farbe und in Worten, mit Berichtsdatum und Texten; die Balken unter **Finanzen** für Gesamt, CapEx und OpEx; der Bereich **Zeitachse** mit sichtbaren Plan- und Ist-Terminen, Untertyp und Initiativstatus; und die Beschreibung. Werte, die aus den untergeordneten Initiativen stammen, sind gekennzeichnet, mit einem erläuternden Hinweis |
| **Statusberichte** | Der neueste Bericht vollständig, mit seinen Bewertungen, dann die früheren Berichte in einer Tabelle mit Datum, Berichterstatter und Gesundheitsbewertungen |
| **Budget & Kosten** | Der gleiche Summenstreifen wie im Tab (Gesamtbudget, Gesamtkosten, Abweichung, Insgesamt fakturiert, Noch nicht fakturiert und die Earned-Value-Schätzung) mit der CapEx-/OpEx-Tabelle darunter und den drei Diagrammen **Kosten nach Provider** mit allen Legendeneinträgen; danach die aufgeklappte Hierarchie **Geplantes Budget → Kostenpositionen → Fakturierter Ist-Betrag** mit Zwischensummen je Geschäftsjahr |
| **Risikomanagement** | Kacheln für **Risiken gesamt**, **Offen** und **Hohe Risiken**; die **Risiko-Heatmap** von Wahrscheinlichkeit gegen Auswirkung, jede Zelle nach Bewertungsstufe gefärbt und mit der Anzahl der Risiken darin, daneben eine Zählung **Nach Status**; dann jedes Risiko mit seiner Bewertung (und Wahrscheinlichkeit × Auswirkung), Status, Verantwortlichem, vollständiger Beschreibung und vollständiger Gegenmaßnahme, die höchste Bewertung zuerst |
| **Aufgaben & Zeitplan** | Eine Tabelle der Arbeitspakete, jeweils mit ihren Aufgaben darunter, dann die Aufgaben ohne Arbeitspaket, neben einer Zeitleiste auf Quartalsskala: ein Balken für jedes Arbeitspaket, gefüllt entsprechend seiner Fertigstellung, ein Balken für jede Aufgabe in ihrer Statusfarbe, eine Raute für einen Meilenstein (wie im Gantt-Diagramm), ein Punkt für ein Element mit nur einem Datum und eine Linie für heute, wenn es im Zeitraum liegt. Jede Zeile zeigt außerdem ihren Fortschritt oder Status und ihre Priorität, und eine Legende erklärt die Markierungen |

Um den Bericht zu drucken oder als PDF zu speichern, verwenden Sie wie bei jedem Bericht die Schaltfläche **Drucken / Als PDF speichern** in der Titelleiste; sie öffnet den Druckdialog des Browsers bzw. in Safari auf einem iPhone oder iPad das Druckblatt, in dem Sie ebenfalls als PDF speichern können. Die Seite wird im Querformat gedruckt, ohne die Werkzeugleiste und die Navigation der App, mit ihren Diagrammen in Druckgröße, und eine Zeile unter dem Titel nennt Untertyp, Initiativstatus, Start- und Enddatum sowie den Zeitpunkt des Drucks. Ein Abschnitt, in dem nichts erfasst ist, weist darauf hin.

Um den Bericht in eine Präsentation zu übernehmen, wählen Sie **Als PowerPoint exportieren (.pptx)** im **⋮**-Menü der Titelleiste. Die Präsentation beginnt mit einer Titelfolie mit dem Namen der Initiative, dem Erstellungsdatum sowie Untertyp, Status, Start- und Enddatum. Jeder auf der Seite angezeigte Abschnitt folgt auf einer eigenen Folie, überschrieben mit dem Namen des Abschnitts, als Bild des Abschnitts, so wie Sie ihn sehen; ein langer Abschnitt wird auf weiteren Folien fortgesetzt („Budget & Kosten — Seite 2 / 3“), und eine Tabelle, die weiterläuft, wiederholt ihre Kopfzeile. Die Präsentation folgt den Chips unter **Abschnitte**: Ein ausgeblendeter Abschnitt oder einer, in dem nichts erfasst ist, wird weggelassen. Während die Präsentation erstellt wird, zeigt die Menüschaltfläche einen Ladeindikator; schlägt der Export fehl, weist eine Meldung darauf hin, und Sie können es erneut versuchen.

Um einen **Risikobericht** weiterzugeben, zeigen Sie nur **Risikomanagement** an.

## Projektstrukturplan (PSP / WBS)

Der PSP bietet eine hierarchische Zerlegung des Projektumfangs:

- **Arbeitspakete** — Logische Gruppierungen von Aufgaben mit Start-/Enddaten und Fortschrittsverfolgung
- **Meilensteine** — Bedeutende Ereignisse oder Abschlusspunkte
- **Hierarchie** — Eltern-Kind-Beziehungen zwischen PSP-Elementen
- **Externe Referenz** — Ein optionaler Link zu dem Eintrag, der das Arbeitspaket in einem anderen Tool wie Jira oder Planner verfolgt, mit optionalem Anzeigenamen; im Dialog des Arbeitspakets festgelegt und in der Gantt-Spalte Referenz angezeigt. Nur ein Link, nie synchronisiert; siehe [Externe Referenz](#external-reference)
- **Auto-Fertigstellung** — Der Fertigstellungsgrad wird automatisch aus den Aufgaben im Teilbaum eines Arbeitspakets berechnet: jede Aufgabe zählt als 0% (Zu erledigen, Blockiert), 50% (In Bearbeitung) oder 100% (Erledigt), gewichtet nach ihrer Dauer in Tagen (ein Tag, wenn ein Datum fehlt), und wird dann rekursiv zu den übergeordneten Elementen aufgerollt. Ein Arbeitspaket ohne Aufgaben irgendwo unterhalb behält den von Hand eingetragenen Wert. Der Mittelwert der Arbeitspakete oberster Ebene ist der Gesamtfortschritt der Initiative — die Zahl auf dem Übersicht-Tab und die Variable `ppm.completion`, die ein [berechnetes Feld](../admin/calculations.md#ppm-data-on-initiative-cards) auf der Karte und in einem Portal anzeigen kann

## Kartendetail-Integration

Wenn PML aktiviert ist, zeigen **Initiativ**-Karten einen **PML**-Tab als letzten Tab in der [Kartendetailansicht](card-details.md). Ein Klick auf diesen Tab navigiert direkt zur PML-Initiativ-Detailansicht (Übersicht-Tab). Dies bietet einen schnellen Einstiegspunkt von jeder Initiativ-Karte zu ihrer vollständigen PML-Projektseite.

Umgekehrt zeigt der **Kartendetails**-Tab innerhalb der PML-Initiativ-Detailansicht die Standardabschnitte der Kartendetails ohne den PML-Tab, um zirkuläre Navigation zu vermeiden.

## Berechtigungen { #permissions }

| Berechtigung | Beschreibung |
|-------------|--------------|
| `ppm.view` | PML-Dashboard, Gantt-Diagramm und Initiativberichte anzeigen sowie Initiative-Karten lesen. Standardmäßig für alle Rollen gewährt |
| `ppm.manage` | Statusberichte, Aufgaben, Budgets, Kostenpositionen, Risiken und WBS-Elemente erstellen und verwalten, auf den Initiativen, bei denen auch die untenstehenden Kartenberechtigungen es erlauben. Gewährt für die Rollen Admin und PPM Manager |
| `reports.ppm_dashboard` | PML-Portfolio-Dashboard anzeigen. Standardmäßig für alle Rollen gewährt |

Es gelten zwei Ebenen. Die Anwendungsberechtigung öffnet eine Funktion; die Kartenberechtigung legt fest, auf welchen Initiativen sie gilt. Eine Karte, die Sie nicht lesen können, existiert für Sie nicht.

- **Verwalten** von Statusberichten, Risiken, Aufgaben und Gantt erfordert `ppm.manage` **und** Bearbeitungsrechte auf der Karte (`inventory.edit` oder eine Stakeholder-Rolle mit **card.edit**).
- Kosten (Budgetzeilen, Kostenpositionen, Rechnungen) werden mit `ppm.manage` **und** Kostenbearbeitungsrechten auf der Karte geschrieben (`costs.edit` oder eine Stakeholder-Rolle mit **card.edit_costs**), und die Kosten müssen sichtbar sein.
- Ein Benutzer ohne Kostenzugriff (`costs.view` oder eine Stakeholder-Rolle mit **card.view_costs**) sieht auf der Initiative **keine Beträge**: Zeilen, Beschreibungen, Jahre, Anbieter und Datumsangaben bleiben, während Beträge, Summen, Zwischensummen, Aufsummierungen sowie berechnete oder numerische benutzerdefinierte Werte weggelassen werden. Der Tab **Budget & Kosten** wird ohne Hinweis ausgeblendet, und das Portfolio zeigt keine Zahlen. Der Bericht Umsetzungskosten listet nur Initiativen auf, deren Kosten Sie sehen können.
- Die Rechnungs-Routen antworten einem Benutzer ohne Kostenzugriff mit „nicht gefunden“ (404).
- Das Moderieren (Bearbeiten oder Löschen) von Kommentaren anderer erfordert Bearbeitungsrechte auf der Karte.
- Die Schaltflächen „Verwalten“ der Initiative folgen diesen Rechten, und die Kostenschaltfläche **Verwalten** auf der Kartenseite erfordert `ppm.manage` und Kostenbearbeitungsrechte: Ein Benutzer, der Kosten nur ansieht, sieht sie nicht.

| Funktion | Erforderliche Berechtigungen |
|---|---|
| Die Karte sehen (allgemeine Daten) | `card.view` |
| Die Kosten der Karte sehen | `card.view` + `view_costs` |
| PML ohne Kosten sehen (Statusberichte, Risiken, Aufgaben, Gantt) | `card.view` + `ppm.view` |
| PML-Kosten sehen (Budget, Kostenpositionen, Rechnungen, Beträge) | `card.view` + `view_costs` + `ppm.view` |
| Kartendaten bearbeiten | `card.view` + `card.edit` |
| PML ohne Kosten bearbeiten | `card.view` + `card.edit` + `ppm.view` + `ppm.manage` |
| PML-Kosten bearbeiten | `card.view` + `view_costs` + `edit_costs` + `ppm.view` + `ppm.manage` |
| Kostenbericht erstellen | `ppm.view`; listet nur Karten mit `card.view` + `view_costs` |
| Die PML-Seiten öffnen | `ppm.view` |

`view_costs` ist `costs.view` oder **card.view_costs**; `edit_costs` ist `costs.edit` oder **card.edit_costs**. Bei Anwendungen und IT-Komponenten werden die jährlichen Kostenpositionen mit `card.view` + `view_costs` + `edit_costs` bearbeitet, ohne PML-Berechtigung.

Die Stakeholder-Rolle **Kostencontroller** liest die Initiative samt Statusberichten, Risiken und Gantt und bearbeitet nur die Kosten; weisen Sie ihren Inhabern die Anwendungsrolle **PPM Manager** zu. Ein Verantwortlicher oder IT-Projektleiter verwaltet die Initiative und ihre Kosten weiterhin. **Im Budget** auf der geschützten Zeitachse erfordert ebenfalls Kostensichtbarkeit.
