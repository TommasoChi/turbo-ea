# Berechnungen

Die **Berechnungen**-Funktion (**Admin > Metamodell > Berechnungen**-Tab) ermöglicht es Ihnen, **Formeln zu definieren, die Feldwerte automatisch berechnen**, wenn Karten gespeichert werden. Dies ist leistungsstark zur Ableitung von Metriken, Bewertungen und Aggregationen aus Ihren Architekturdaten.

## Funktionsweise

1. Ein Administrator definiert eine Formel, die auf einen bestimmten Kartentyp und ein Feld abzielt
2. Wenn eine Karte dieses Typs erstellt oder aktualisiert wird, wird die Formel automatisch ausgeführt
3. Das Ergebnis wird in das Zielfeld geschrieben
4. Das Zielfeld wird auf der Kartendetailseite als **schreibgeschützt** markiert (Benutzer sehen ein «Berechnet»-Badge), es sei denn, die Berechnung ist eine [Regel *Nur füllen, wenn leer*](#fill-only-when-empty)

## Eine Berechnung erstellen

![Der Berechnungseditor](../assets/img/de/83_admin_berechnung_editor.png)

Klicken Sie auf **+ Neue Berechnung** und konfigurieren Sie:

| Feld | Beschreibung |
|------|-------------|
| **Name** | Beschreibender Name für die Berechnung |
| **Zieltyp** | Der Kartentyp, auf den diese Berechnung angewendet wird |
| **Zielfeld** | Das Feld, in dem das Ergebnis gespeichert wird. Es kann ein Zahlen-, Kosten-, Prozent-, Text-, Einzelauswahl- oder Boolean-Feld des Zieltyps sein (siehe [Was eine Berechnung als Ziel haben kann](#what-a-calculation-can-target)) |
| **Formel** | Der auszuwertende Ausdruck (siehe Syntax unten) |
| **Ausführungsreihenfolge** | Reihenfolge der Ausführung, wenn mehrere Berechnungen für denselben Typ existieren (niedrigere Zahl wird zuerst ausgeführt) |
| **Aktiv** | Die Berechnung aktivieren oder deaktivieren |
| **Nur füllen, wenn leer** | Schreibt das Ergebnis nur, solange das Zielfeld keinen Wert hat, und ändert es danach nie. Siehe [Nur füllen, wenn leer](#fill-only-when-empty) |
| **Leere Zahlen als Null behandeln** | Ein leeres numerisches Feld wird als `0` ausgewertet, statt zu scheitern (siehe [Umgang mit leeren Werten](#handling-empty-values)) |
| **Jede Nacht neu berechnen** | Führt die Berechnung einmal täglich für jede aktive Karte des Typs erneut aus, für eine Formel, die das Datum liest (siehe [Arbeiten mit Datumsangaben](#working-with-dates)) |

Eine neue Berechnung wird inaktiv gespeichert. Schalten Sie sie in der Liste mit dem Schalter **Aktiv** ein.
Bis dahin berechnet sie nichts: Ihr Zielfeld bleibt bearbeitbar, das Speichern einer Karte führt sie nicht aus, und **Neu berechnen** ist in ihrer Zeile nicht verfügbar.

### Was eine Berechnung als Ziel haben kann { #what-a-calculation-can-target }

Die Liste **Zielfeld** bietet die Felder des gewählten Kartentyps an, deren Typ einer der folgenden ist:

| Feldtyp | Was die Formel zurückgeben soll |
|------------|--------------------------------|
| **Zahl**, **Kosten**, **Prozent** | Eine Zahl |
| **Text** | Einen Text |
| **Einzelauswahl** | Den Schlüssel einer der Optionen des Feldes |
| **Boolean** | `True` oder `False` |

Alles andere wird aus der Liste ausgelassen und kann nicht berechnet werden:

* **Mehrzeiliger Text**-, **Datums**-, **URL**- und **Mehrfachauswahl**-Felder;
* **Tags**. Eine Tag-Gruppe ist kein Feld eines Kartentyps, daher kann eine Berechnung die Tags einer Karte weder setzen noch lesen. Um eine Bezeichnung aus anderen Werten abzuleiten, fügen Sie dem Kartentyp ein Einzelauswahl-Feld hinzu und wählen Sie dieses als Ziel.

## Formelsyntax

Formeln verwenden eine sichere, sandboxed Ausdruckssprache. Sie können die Felder der aktuellen Karte, verwandte und untergeordnete Karten, die übergeordnete Karte sowie Lebenszyklusdaten referenzieren.

!!! warning "Verwenden Sie den Feldschlüssel, nicht die Feldbezeichnung"
    Felder werden über ihren **Schlüssel** referenziert, üblicherweise in camelCase
    (`costTotalAnnual`), nicht über die auf der Karte angezeigte Bezeichnung
    (`Jährliche Gesamtkosten`). Ein nicht existierender Name wird zu `None` aufgelöst, und
    jede Rechenoperation auf `None` scheitert mit einem generischen **Auswertungsfehler**.

    Den Schlüssel finden Sie unter **Admin > Metamodell >** *(Kartentyp)*, indem Sie das Feld
    öffnen und seinen **Schlüssel** ablesen. Einfacher: Im Formeleditor listen die Chips
    unterhalb des Formelfelds `data.<schlüssel>` für jedes Feld des ausgewählten Typs auf, und
    die Eingabe von `data.` öffnet die Autovervollständigung.

### Kontextvariablen

| Variable | Beschreibung | Beispiel |
|----------|-------------|---------|
| `data.<feldSchlüssel>` | Beliebiges benutzerdefiniertes Feld der aktuellen Karte, über seinen Schlüssel | `data.costTotalAnnual` |
| `data.name`, `data.description`, `data.status`, `data.subtype`, `data.approval_status`, `data.reference` | Eingebaute Karteneigenschaften | `data.subtype` |
| `data.lifecycle.<phase>` | Lebenszyklusdaten, wobei die Phase `plan`, `phaseIn`, `active`, `phaseOut` oder `endOfLife` ist | `data.lifecycle.endOfLife` |
| `relations.<beziehungstypSchlüssel>` | Array der über diesen Beziehungstyp verknüpften Karten, in beide Richtungen | `relations.relAppToITC` |
| `relation_count.<beziehungstypSchlüssel>` | Anzahl der über diesen Beziehungstyp verknüpften Karten | `relation_count.relAppToITC` |
| `children` | Array der direkten untergeordneten Karten (hierarchische Typen) | `SUM(PLUCK(children, "attributes.costTotalAnnual"))` |
| `children_count` | Anzahl der direkten untergeordneten Karten | `children_count` |
| `parent` | Die übergeordnete Karte (Objekt mit `id`, `name`, `type`, `subtype`, `attributes`, `lifecycle`) oder `None` bei einer Wurzelkarte | `IF(parent, parent.attributes.businessCriticality, data.businessCriticality)` |
| `parent.lifecycle.<phase>` | Ein Lebenszyklusdatum der übergeordneten Karte, mit denselben Phasen wie `data.lifecycle` | `IF(parent, parent.lifecycle.endOfLife, None)` |
| `hierarchy_level` | Tiefe der aktuellen Karte in ihrer Eltern-Kind-Hierarchie (`1` = Wurzel, nicht begrenzt). `1` für nicht-hierarchische Kartentypen | `hierarchy_level * 10` |

Der Beziehungstyp-Schlüssel ist der Schlüssel aus **Admin > Metamodell > Beziehungen**, zum
Beispiel `relAppToITC` oder `relInitiativeToApp`. Die Richtung spielt keine Rolle: Eine Karte
findet einen Beziehungstyp unter demselben Schlüssel, unabhängig davon, ob sie am Quell- oder
am Zielende steht. Archivierte Karten sind in `relations`, `relation_count` und `children`
nicht enthalten.

### Felder einer verknüpften Karte auslesen { #reading-fields-off-a-related-card }

Jedes Element in `relations.<beziehungstypSchlüssel>` und in `children` ist ein
Hüllobjekt, nicht direkt das Feld der verknüpften Karte:

```json
{
  "id": "8f1c…",
  "name": "NexaCore ERP",
  "type": "Application",
  "attributes":     { "costTotalAnnual": 45000, "businessCriticality": "missionCritical" },
  "lifecycle":      { "active": "2021-03-01", "endOfLife": "2029-12-31" },
  "rel_attributes": { "costTotalAnnual": 12000 },
  "rel_lifecycle":  { "active": "2024-01-01" }
}
```

* `attributes` enthält die eigenen Feldwerte der verknüpften Karte.
* `lifecycle` enthält die Lebenszyklusdaten der verknüpften Karte unter denselben
  Phasenschlüsseln wie `data.lifecycle` (`plan`, `phaseIn`, `active`, `phaseOut`, `endOfLife`).
  Eine Karte ohne Daten hat ein leeres `lifecycle`.
* `rel_attributes` enthält Werte, die **an der Verknüpfung selbst** gespeichert sind, sofern
  der Beziehungstyp ein Attributschema definiert. `relAppToITC` führt zum Beispiel ein eigenes
  `costTotalAnnual`, sodass Sie erfassen können, was eine Anwendung für eine einzelne
  IT-Komponente ausgibt.
* `rel_lifecycle` enthält die Daten, die **an der Verknüpfung selbst** gespeichert sind, sofern
  die Beziehung welche hat. `relations` listet nur die heute gültigen Beziehungen auf, also
  Beginn und Ende einer aktuellen Beziehung: Eine bereits beendete oder noch nicht begonnene
  Beziehung steht nicht in der Liste.

Ein Element in `children` und `parent` tragen ebenfalls `lifecycle`, aber kein `rel_attributes`
oder `rel_lifecycle`: Eine Eltern-Kind-Verknüpfung ist keine Beziehung.

Das ist entscheidend für `PLUCK` und `FILTER`: Beide erwarten einen Schlüsselpfad und
brauchen daher das Präfix `attributes.`, um ein Feld zu erreichen:

```
# Jährliche Kosten der IT-Komponenten summieren, die diese Anwendung nutzt
SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))

# Stattdessen die an jeder Anwendung-Komponente-Verknüpfung erfassten Kosten summieren
SUM(PLUCK(relations.relAppToITC, "rel_attributes.costTotalAnnual"))

# Das früheste Ende-des-Lebenszyklus-Datum unter diesen IT-Komponenten
EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife"))
```

Ein blosser Schlüssel wie `"costTotalAnnual"` wird auf dem Hüllobjekt gesucht, dort nicht
gefunden und ergibt eine Liste aus `None`, die `SUM` als `0` meldet. Eine Beziehungsformel,
die hartnäckig `0` liefert, ist fast immer ein fehlendes `attributes.`-Präfix.

### Umgang mit leeren Werten { #handling-empty-values }

Ein Feld ohne Wert wird zu `None` aufgelöst, und `None` in einem arithmetischen Ausdruck löst
einen Fehler aus. Umschliessen Sie jedes möglicherweise leere Feld mit `COALESCE`:

```
COALESCE(data.licenseCost, 0) + COALESCE(data.supportCost, 0) + COALESCE(data.infraCost, 0)
```

`SUM`, `AVG`, `MIN` und `MAX` überspringen nicht-numerische Einträge bereits von sich aus und
brauchen keine Absicherung.

### Arbeiten mit Datumsangaben { #working-with-dates }

Ein Datumsfeld und jedes Lebenszyklusdatum gelangen als Text in der Form `YYYY-MM-DD` in eine Formel. Diese Funktionen arbeiten damit:

* `TODAY()` liefert das heutige Datum in derselben Form.
* `DAYS_BETWEEN(start, end)` liefert die ganzen Tage von `start` bis `end`. Der Wert ist negativ, wenn `end` das frühere Datum ist, und `None`, wenn eine Seite leer oder kein Datum ist, sodass ein leeres Datumsfeld die Formel nicht scheitern lässt.
* `YEAR(date)`, `MONTH(date)` und `DAY(date)` liefern einen Teil eines Datums als Zahl: das Jahr, den Monat (1 bis 12) und den Tag des Monats (1 bis 31). Jede Funktion liefert `None` für einen leeren Wert oder einen, der kein Datum ist.
* `EARLIEST(list)` und `LATEST(list)` liefern das früheste und das späteste Datum in einer Liste, etwa die, die `PLUCK` aus verknüpften Karten aufbaut. Leere Einträge werden übersprungen, und das Ergebnis ist `None`, wenn die Liste kein Datum enthält. `MIN` und `MAX` lesen nur Zahlen und können das daher nicht.

**Verbleibende Tage bis zu einem Datumsfeld:**
```
DAYS_BETWEEN(TODAY(), data.endDate)
```

**Tage, seit eine Karte aktiv wurde:**
```
DAYS_BETWEEN(data.lifecycle.active, TODAY())
```

**Ein Flag statt einer Zahl:**
```
IF(data.endDate is None, None, IF(data.endDate < TODAY(), "expired", "current"))
```

**Fällt ein Datum in das laufende Jahr?**
```
YEAR(data.endDate) == YEAR(TODAY())
```

**Das Quartal (1 bis 4), in das ein Datum fällt:**
```
IF(data.endDate is None, None, (MONTH(data.endDate) + 2) // 3)
```

**Tage, bis die erste von einer Anwendung genutzte IT-Komponente ihr Lebensende erreicht:**
```
DAYS_BETWEEN(TODAY(), EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife")))
```

**Tage, bis die erste dieser Beziehungen selbst endet:**
```
DAYS_BETWEEN(TODAY(), EARLIEST(PLUCK(relations.relAppToITC, "rel_lifecycle.endOfLife")))
```

Lebenszyklusdaten funktionieren überall gleich, wo sie vorkommen: `data.lifecycle.<phase>` auf der Karte selbst, `parent.lifecycle.<phase>` auf ihrer übergeordneten Karte und `"lifecycle.<phase>"` als Schlüsselpfad über verknüpfte Karten oder `children` (siehe [Felder einer verknüpften Karte auslesen](#reading-fields-off-a-related-card)). Der Formel-Editor listet die fünf `data.lifecycle`-Daten unter **Verfügbare Felder** auf und schlägt sie nach `data.lifecycle.` vor.

Datumsangaben in dieser Form lassen sich mit `<`, `<=`, `>`, `>=` und `==` korrekt vergleichen, wie im letzten Beispiel. Verwenden Sie `DAYS_BETWEEN` für eine Differenz: Ein Datum von einem anderen abzuziehen ist ein Fehler.

!!! warning "Eine Formel mit TODAY() braucht „Jede Nacht neu berechnen“"
    Ein berechneter Wert wird gespeichert und standardmässig nur neu berechnet, wenn die Karte gespeichert wird (siehe [Wann Berechnungen ausgeführt werden](#when-calculations-run)). Ein Countdown bliebe daher auf der Zahl des Tages stehen, an dem jede Karte zuletzt gespeichert wurde. Schalten Sie in der Berechnung **Jede Nacht neu berechnen** ein, damit er aktuell bleibt. Die Liste zeigt bei einer Berechnung, die `TODAY()` ohne diesen Schalter verwendet, eine Warnung an.

„Heute“ ist der Tag des Servers in UTC, für alle Benutzer gleich: Um Mitternacht kann er vom Datum Ihrer eigenen Uhr abweichen.

### PML-Daten auf Initiative-Karten { #ppm-data-on-initiative-cards }

Für Berechnungen auf Budget-, Kosten- oder Rechnungszeilen verwenden Sie die [PML-Finanzfelder](settings.md#pml-budget-costs). Diese Seite beschreibt Berechnungen auf Karten.

Die Wurzel `ppm` macht die Daten des PML-Moduls für Formeln zugänglich: die Budget- und Kostenzeilen, getrennt nach Capex und Opex und aufgeschlüsselt nach Geschäftsjahr — Detail, das die auf der Karte zusammengefassten Attribute `data.costBudget` / `data.costActual` nicht liefern können — sowie die Umsetzungskennzahlen der Initiative: ihren Gesamtfortschritt, ihre Arbeitspakete, Aufgaben und Risiken und den letzten Statusbericht.

| Variable | Beschreibung |
|----------|-------------|
| `ppm.capexBudget`, `ppm.opexBudget`, `ppm.totalBudget` | Geplantes Budget, aus den PML-Budgetzeilen |
| `ppm.capexPlanned`, `ppm.opexPlanned`, `ppm.totalPlanned` | Geplante Beträge auf den PML-Kostenzeilen |
| `ppm.capexActual`, `ppm.opexActual`, `ppm.totalActual` | Ist-Werte auf den PML-Kostenzeilen |
| `ppm.byYear` | Dieselben neun Kennzahlen je Geschäftsjahr, als Liste `{year, capexBudget, …}` |
| `ppm.currentFiscalYear` | Das Geschäftsjahr, in das der heutige Tag fällt |
| `ppm.unscheduledPlanned`, `ppm.unscheduledActual` | Kostenzeilen ohne Datum: zählen zu den Summen, gehören aber zu keinem Jahr |
| `ppm.unscheduledCapexActual` | Die CapEx-Ist-Kosten dieser Kostenzeilen ohne Datum |
| `ppm.unscheduledOpexActual` | Die OpEx-Ist-Kosten dieser Kostenzeilen ohne Datum |
| `ppm.completion` | Gesamtfortschritt in % — der Mittelwert der Arbeitspakete oberster Ebene, genau die Zahl, die der Übersicht-Tab der Initiative anzeigt |
| `ppm.wbsCount`, `ppm.milestoneCount` | Anzahl der Arbeitspakete und der Meilensteine |
| `ppm.taskCount`, `ppm.tasksTodo`, `ppm.tasksInProgress`, `ppm.tasksDone`, `ppm.tasksBlocked` | Anzahl der Aufgaben, insgesamt und je Status |
| `ppm.tasksOverdue` | Aufgaben, deren Fälligkeitsdatum überschritten ist und die nicht erledigt sind |
| `ppm.riskCount`, `ppm.risksOpen`, `ppm.riskScoreMax` | PML-Risiken: alle, noch offene und der höchste Risikoscore |
| `ppm.reportCount`, `ppm.reportDate` | Wie viele Statusberichte es gibt, und das Datum des letzten (`None`, solange keiner vorliegt) |
| `ppm.scheduleHealth`, `ppm.costHealth`, `ppm.scopeHealth` | Die Gesundheitsindikatoren des letzten Statusberichts: `onTrack`, `atRisk` oder `offTrack` (`None`, solange keiner vorliegt) |

`byYear` ist eine Liste statt eines nach Jahr indizierten Objekts, damit die gewohnten Funktionen `FILTER` und `PLUCK` darauf arbeiten:

```
# Gesamtes Capex-Budget über alle Jahre
ppm.capexBudget

# Nur das Capex-Budget des laufenden Geschäftsjahres
SUM(PLUCK(FILTER(ppm.byYear, "year", ppm.currentFiscalYear), "capexBudget"))

# Capex-Budget jeder mit dieser Karte verknüpften Initiative
SUM(PLUCK(relations.relInitiativeToApp, "ppm.capexBudget"))

# Gesamtfortschritt und ein Umsetzungs-Flag aus dem letzten Statusbericht
ppm.completion
IF(ppm.tasksOverdue > 0, "Gefährdet", COALESCE(ppm.scheduleHealth, "Kein Bericht"))
```

* **Ein Geschäftsjahr trägt den Namen des Kalenderjahres, in dem es endet.** Bei einem Beginn im Oktober fällt der 15.10.2025 in GJ2026 und der 30.09.2025 in GJ2025. Beim voreingestellten Januar-Beginn entspricht das Geschäftsjahr schlicht dem Kalenderjahr.
* **Budget- und Kostenzeilen beziehen ihr Jahr aus unterschiedlichen Quellen.** Eine Budgetzeile trägt das Geschäftsjahr, das Sie eingetragen haben; das einer Kostenzeile wird aus ihrem Datum abgeleitet. Benennt Ihre Organisation Geschäftsjahre nach dem *Startjahr*, weichen beide voneinander ab.
* `total*` ist die Summe aller Zeilen, nicht `capex + opex`. Eine Zeile mit einer anderen Kategorie (etwa aus einem Import) zählt trotzdem zur Summe.
* Eine Karte, die keine Initiative ist, liest alle `ppm`-Kennzahlen als `0` mit leerem `byYear` — eine Formel auf dem falschen Kartentyp liefert also Null statt zu scheitern. Die Felder des letzten Berichts liefern `None` statt `0` — «noch kein Bericht» und «auf Kurs» sind zwei verschiedene Sachverhalte —, sichern Sie sie daher mit `COALESCE` ab.

Das Bearbeiten einer PML-Budget- oder Kostenzeile, eines Arbeitspakets, einer Aufgabe, eines Risikos oder eines Statusberichts führt die Berechnungen der Initiative erneut aus, sodass alles daraus Abgeleitete sofort aktuell ist und die Änderung im Historie-Tab der Karte erscheint. Karten, die die PML-Daten einer *anderen* Karte über eine Beziehung lesen, werden nicht aktualisiert — siehe [Wann Berechnungen ausgeführt werden](#when-calculations-run).

#### Initiativfortschritt auf einer Karte oder in einem Portal anzeigen { #show-initiative-progress-on-a-card-or-a-portal }

Der Fortschritt einer Initiative lebt auf ihrem Übersicht-Tab; Karten und veröffentlichte Portale zeigen immer nur Attribute. So bringen Sie dieselbe Zahl auf die Karte und in ein [Web-Portal](web-portals.md):

1. Fügen Sie unter **Admin → Metamodell** dem Typ Initiative ein Feld vom Typ **Prozentsatz** hinzu — etwa `progress` mit der Bezeichnung *Fortschritt*. Es wird als Fortschrittsbalken dargestellt.
2. Legen Sie unter **Admin → Berechnungen** eine Berechnung auf Initiative mit der Formel `ppm.completion` an, wählen Sie dieses Feld als Ziel und aktivieren Sie sie.
3. Haken Sie in den Eigenschaften des Portals das Feld für die Kartenliste und die Detailansicht an.

Von da an bewegt jedes Erledigen einer Aufgabe, jedes Bearbeiten des Fertigstellungsgrads eines Arbeitspakets und jedes Löschen eines Arbeitspakets den Balken überall dort, wo die Karte angezeigt wird.

#### PML-Werte entlang der Initiativhierarchie aufsummieren { #rolling-ppm-figures-up-the-initiative-hierarchy }

Das PML-Portfolio zeigt einer übergeordneten Initiative ohne eigene Budget- oder Kostenzeilen die Summe der Initiativen darunter, doch dieser Wert existiert nur auf dem Board. Um auf einem Programm – im Inventar, in Berichten und Portalen – das Budget von allem darunter anzuzeigen, verwenden Sie eine einzige Berechnung, die das Ergebnis ihrer untergeordneten Initiativen liest:

1. Fügen Sie unter **Admin → Metamodell** dem Typ Initiative ein Feld vom Typ **Kosten** hinzu — etwa `rolledUpBudget` mit der Bezeichnung *Aufsummiertes Budget*.
2. Legen Sie unter **Admin → Berechnungen** eine Berechnung auf Initiative mit der Formel `ppm.totalBudget + SUM(PLUCK(children, "attributes.rolledUpBudget"))` an, wählen Sie dieses Feld als Ziel und aktivieren Sie sie.
3. Führen Sie sie einmal aus der Liste aus, um die bereits vorhandenen Initiativen zu befüllen.

Dieselbe Formel dient jeder Ebene: Ein Projekt addiert sein eigenes Budget zu nichts, ein Programm addiert seines zu den Summen seiner Projekte, und so weiter nach oben. Da jede Ebene liest, was ihre untergeordneten Initiativen enthalten, kommt es auf die Reihenfolge an, und Turbo EA kümmert sich darum: Ein manueller Lauf verarbeitet die Hierarchie von der tiefsten Ebene an, und eine Änderung an einer Budgetzeile, Kostenzeile, einem Arbeitspaket, einer Aufgabe, einem Risiko oder einem Statusbericht führt die Berechnungen der übergeordneten Initiativen erneut aus, die nächstgelegene zuerst. Ersetzen Sie `ppm.totalBudget` durch `ppm.totalActual`, `ppm.capexBudget` oder einen anderen `ppm`-Wert, um eine andere Kennzahl aufzusummieren — ein Feld je Kennzahl.

### Eingebaute Funktionen { #built-in-functions }

| Funktion | Beschreibung | Beispiel |
|----------|-------------|---------|
| `IF(bedingung, wahr_wert, falsch_wert)` | Bedingte Logik. Nur der gewählte Zweig wird ausgewertet | `IF(data.businessCriticality == "missionCritical", 100, 25)` |
| `SUM(array)` | Summe numerischer Werte | `SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `AVG(array)` | Durchschnitt numerischer Werte | `AVG(PLUCK(children, "attributes.numberOfUsers"))` |
| `MIN(array)` | Minimalwert | `MIN(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `MAX(array)` | Maximalwert | `MAX(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `COUNT(array)` | Anzahl der Elemente | `COUNT(relations.relAppToInterface)` |
| `ROUND(wert, dezimalstellen)` | Eine Zahl runden | `ROUND(data.costTotalAnnual / 12, 2)` |
| `ABS(wert)` | Absolutwert | `ABS(data.budgetVariance)` |
| `LN(wert)` | Natürlicher Logarithmus. Gibt `None` für null, negative und nicht-numerische Eingaben zurück | `LN(data.numberOfUsers)` |
| `COALESCE(a, b, ...)` | Erster nicht-null Wert | `COALESCE(data.customScore, 0)` |
| `LOWER(text)` | Text in Kleinbuchstaben | `LOWER(data.productName)` |
| `UPPER(text)` | Text in Großbuchstaben | `UPPER(data.subtype)` |
| `CONCAT(a, b, ...)` | Zeichenketten verbinden | `CONCAT(data.name, " (", data.subtype, ")")` |
| `CONTAINS(text, suche)` | Prüfen ob Text eine Teilzeichenkette enthält | `CONTAINS(data.description, "legacy")` |
| `PLUCK(array, schlüsselpfad)` | Einen Schlüsselpfad aus jedem Element extrahieren | `PLUCK(relations.relAppToITC, "attributes.costTotalAnnual")` |
| `FILTER(array, schlüsselpfad, wert)` | Elemente behalten, deren Schlüsselpfad einem Wert entspricht | `FILTER(relations.relOrgToApp, "attributes.hostingType", "onPremise")` |
| `MAP_SCORE(wert, zuordnung)` | Kategoriale Werte auf Punktzahlen abbilden | `MAP_SCORE(data.businessCriticality, {"missionCritical": 3, "businessCritical": 2})` |
| `TODAY()` | Heutiges Datum (UTC) als `YYYY-MM-DD`, in der Form, in der ein Datumsfeld gespeichert wird | `data.endDate < TODAY()` |
| `DAYS_BETWEEN(start, end)` | Ganze Tage von `start` bis `end`. Liefert `None`, wenn eines von beiden leer oder kein Datum ist | `DAYS_BETWEEN(TODAY(), data.endDate)` |
| `YEAR(wert)` | Das Jahr einer ISO-Datumszeichenkette (zum Beispiel "2024-09-10" oder ein Datum-Uhrzeit-Text) als Zahl. Gibt nichts (`None`) für einen leeren oder ungültigen Wert zurück, ebenso für einen Wert, der kein Text ist | `YEAR(data.startDate)` |
| `MONTH(date)` | Monat eines Datums, 1 bis 12. Liefert `None`, wenn es leer oder kein Datum ist | `(MONTH(data.endDate) + 2) // 3` |
| `DAY(date)` | Tag des Monats eines Datums, 1 bis 31. Liefert `None`, wenn es leer oder kein Datum ist | `DAY(data.lifecycle.active)` |
| `EARLIEST(array)` | Frühestes Datum in einer Liste, als `YYYY-MM-DD`. Leere Einträge werden übersprungen; `None`, wenn es kein Datum gibt | `EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife"))` |
| `LATEST(array)` | Spätestes Datum in einer Liste, als `YYYY-MM-DD`. Leere Einträge werden übersprungen; `None`, wenn es kein Datum gibt | `LATEST(PLUCK(children, "lifecycle.active"))` |

Die sicheren Python-Builtins `len`, `str`, `int`, `float`, `bool`, `abs`, `round`, `min`,
`max` und `sum` stehen ebenfalls zur Verfügung, ebenso die üblichen Operatoren und Vergleiche.

### Was eine Formel enthalten darf { #what-a-formula-may-contain }

Eine Formel wird abgelehnt, wenn sie nicht gelesen werden kann oder wenn sie eine von fünf nicht erlaubten Formen verwendet:

| Nicht erlaubt | Beispiel | Stattdessen schreiben |
|---|---|---|
| `relations` oder `relation_count` ohne Beziehungstyp | `len(relations)`, `relations.get("relAppToITC")` | `relations.relAppToITC`, `relation_count.relAppToITC` |
| Ein Methodenaufruf auf einen Wert | `data.name.lower()` | `LOWER(data.name)` |
| Eine Comprehension oder ein Generatorausdruck | `[e.name for e in relations.relAppToITC]` | `PLUCK(relations.relAppToITC, "name")` |
| Ein `key`-Argument, das kein Text in Anführungszeichen ist | `max(relations.relAppToITC, key=len)` | `MAX(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| Eine Zeile, die weder ein einzelner Ausdruck noch eine Zuweisung `name = Ausdruck` ist | `import os`, `x += 1`, `if data.x: 1`, `a; b` | Ein Ausdruck pro Zeile: `x = data.a`, danach `x + 1` |

Nur die [eingebauten Funktionen](#built-in-functions) dürfen aufgerufen werden, und nur über ihren Namen. Dass Sie den Beziehungstyp nennen, ermöglicht es Turbo EA, nur die Beziehungen zu laden, die eine Formel liest.

Ein Beziehungstyp, dessen Schlüssel zugleich der Name einer Dictionary-Methode ist (`items`, `keys`, `values`, `copy`, `get` ...), wird mit eckigen Klammern gelesen: `relations["items"]`.

Eine Formel mit einem Syntaxfehler oder mit einer dieser Formen wird überall gleich behandelt:

* **Beim Speichern oder Aktivieren** wird eine Berechnung abgelehnt, und die Meldung nennt, was zu ändern ist. Es wird nichts gespeichert. Eine Berechnung können Sie trotzdem umbenennen oder ihr Ziel ändern, ohne die Formel anzufassen.
* **Eine bereits aktive Berechnung** mit einer solchen Formel wird beim nächsten Start von Turbo EA deaktiviert. Der Grund wird an der Berechnung angezeigt und im Sicherheitsprotokoll festgehalten. Korrigieren Sie die Formel und aktivieren Sie die Berechnung danach erneut.
* **Ein Workspace-Import oder ein Content Pack einer Erweiterung**, der eine solche Berechnung als aktiv mitbringt, installiert sie deaktiviert und führt sie in der Vorschau und nach dem Import unter den Fehlern des Abschnitts Berechnungen auf.

### Formelbeispiele { #example-formulas }

**Summe mehrerer Kostenfelder derselben Karte:**
```
COALESCE(data.licenseCost, 0) + COALESCE(data.supportCost, 0) + COALESCE(data.infraCost, 0)
```

**Gesamte jährliche Kosten der IT-Komponenten, die eine Anwendung nutzt:**
```
SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))
```

**Risikobewertung basierend auf Kritikalität:**
```
IF(data.businessCriticality == "missionCritical", 100, IF(data.businessCriticality == "businessCritical", 75, 25))
```

**Anzahl der verknüpften Schnittstellen:**
```
relation_count.relAppToInterface
```

**Anzahl der On-Premise-Anwendungen in einer Organisation:**
```
COUNT(FILTER(relations.relOrgToApp, "attributes.hostingType", "onPremise"))
```

**Kosten aus untergeordneten Karten aufsummieren:**
```
SUM(PLUCK(children, "attributes.costTotalAnnual"))
```

**TIME-Model-Platzierung (Tolerate / Invest / Migrate / Eliminate)**, dasselbe Beispiel, das Sie im Panel **Formelreferenz** unter **Admin → Metamodell → Berechnungen** beim Anlegen einer neuen Berechnung sehen. Zieltyp = `Application`, Zielfeld = `timeModel`. Es liest die integrierten Felder **Funktionale Eignung** und **Technische Eignung** und funktioniert daher auf einer Standardinstallation, ohne dass Sie ein Feld hinzufügen müssen:
```
# ── TIME Model (Tolerate / Invest / Migrate / Eliminate) ──
# Target: Application → TIME Model. Uses the built-in fields
# functionalSuitability and technicalSuitability.
#
# Each rating maps to a 1-4 score (4 = best); threshold 2.5:
#   Invest    = high functional + high technical
#   Migrate   = high functional + low technical
#   Tolerate  = low functional  + high technical
#   Eliminate = low functional  + low technical
#
ff = MAP_SCORE(data.functionalSuitability, {"perfect": 4, "appropriate": 3, "insufficient": 2, "unreasonable": 1})
tf = MAP_SCORE(data.technicalSuitability, {"fullyAppropriate": 4, "adequate": 3, "unreasonable": 2, "inappropriate": 1})
IF(ff is None or tf is None, None, IF(ff >= 2.5, IF(tf >= 2.5, "invest", "migrate"), IF(tf >= 2.5, "tolerate", "eliminate")))
```

Wie das Beispiel zeigt, kann eine Formel über mehrere Zeilen gehen. Eine Zeile der Form
`name = ausdruck` speichert einen Zwischenwert, den spätere Zeilen wiederverwenden können,
und der Wert der letzten Zeile wird in das Zielfeld geschrieben.

Dies ist auch das durchgearbeitete Beispiel, das im [EA-Einsteigerleitfaden](../beginners-guide/customise-the-metamodel.md#option-derive-a-field-automatically-with-a-calculation) referenziert wird.

**Kommentare** werden mit `#` unterstützt:
```
# Gewichtete Risikobewertung berechnen
IF(data.businessCriticality == "missionCritical", data.riskScore * 2, data.riskScore)
```

## Nur füllen, wenn leer { #fill-only-when-empty }

Aktivieren Sie **Nur füllen, wenn leer** unter *Leere Zahlen als Null behandeln*, um eine Berechnung in eine **Füllregel** zu verwandeln. Eine Füllregel schreibt ihr Ergebnis nur, solange das Zielfeld keinen Wert hat: das Feld fehlt, ist leerer Text oder eine leere Liste. Hat das Feld einen Wert, ändert die Regel ihn nie wieder, auch wenn die Formel inzwischen ein anderes Ergebnis liefern würde. Verwenden Sie sie für Werte, die einmal gesetzt und danach den Personen überlassen werden sollen, etwa eine Standardpriorität oder einen Status, der aus einem Datum abgeleitet wird.

![Nur füllen, wenn leer im Berechnungseditor](../assets/img/de/113_admin_berechnung_fuellen_wenn_leer.png)

Die Liste zeigt bei jeder Füllregel einen kleinen **Füllt leere Felder**-Chip.

* **Das Feld bleibt bearbeitbar.** Ein Feld, auf das nur Füllregeln zielen, ist nicht gesperrt und trägt auf der Kartenseite kein «Berechnet»-Badge, sodass Personen es von Hand setzen oder ändern können. Zielt außerdem eine gewöhnliche Berechnung auf dasselbe Feld, bleibt es gesperrt, weil die gewöhnliche Berechnung es besitzt.
* **Wann sie läuft.** Eine Füllregel läuft:
    * wenn eine Karte ihres Typs **erstellt** wird, einzeln oder im Massenimport (zum Beispiel die Zeilen, die ein Excel-Import hinzufügt), und wenn eine Karte **gespeichert** wird, auch bei Speicherungen über Umfragen, Erweiterungen und Katalogimporte;
    * wenn ein Administrator bei der Berechnung auf **Ausführen** drückt. Der Lauf-Bericht zeigt, wie viele Karten gefüllt wurden;
    * jede Nacht um **00:15 UTC** für jede aktive Füllregel, auf den Karten, deren Zielfeld noch leer ist.
* **Wann sie nicht läuft.** Beziehungsänderungen, PPM, TurboLens und Schreibvorgänge der Massenbearbeitung lösen Füllregeln nicht aus, ebenso wenig ein Workspace-Import, damit ein importierter Workspace treu zu seiner Quelle bleibt. Der nächtliche Lauf holt diese Karten nach.
* **Leere und ungültige Ergebnisse werden übersprungen.** Liefert die Formel ein leeres Ergebnis, wird nichts geschrieben. Bei einem Feld mit Einfach- oder Mehrfachauswahl wird ein Ergebnis, das keine Option dieses Feldes ist, ebenfalls nicht geschrieben. Keiner der beiden Fälle ist ein Fehler, daher wird die Berechnung nicht rot.
* **Freigaben und Benachrichtigungen sind nicht betroffen.** Eine Füllung verschiebt eine freigegebene Karte nie nach *Broken* und benachrichtigt nie Stakeholder.
* **Historie.** Jede Füllung erscheint in der Historie der Karte. Die Füllungen eines nächtlichen Laufs bilden einen gemeinsamen Mutations-Batch, der zurückgerollt werden kann.
* **Testen.** Bei einer gespeicherten Füllregel sagt **Testen**, ob sie schreiben würde: den Wert, den sie schreiben würde, oder den Grund, warum nicht: das Feld hat bereits einen Wert, das Ergebnis ist keine gültige Option, das Ergebnis ist leer oder die Formel enthält einen Fehler. Testen schreibt nichts.

Bei einem Initiative-Typ, dessen Startdatum und Tatsächlicher Start Datumsfelder sind, vergeben beispielsweise diese beiden Füllregeln einmalig einen Status und ein Geschäftsjahr, für Karten, die keines von beiden haben:

```
# Target: status
IF(data.actualStart is None, "notYetStarted", IF(data.actualStart > TODAY(), "notYetStarted", "onTrack"))

# Target: fiscalYear
IF(YEAR(data.startDate) is None, None, CONCAT("fy", YEAR(data.startDate) % 100))
```

Ein Startdatum, dessen Jahr keine passende Option hat, zum Beispiel 2005, was `fy5` ergibt, wird nicht geschrieben, und das Feld bleibt leer.

## Validieren und Testen

Der Formeleditor bietet zwei verschiedene Prüfungen, die sich unterschiedlich verhalten:

* **Validieren** führt die Formel gegen eine synthetische Karte aus. Jedes numerische Feld
  erhält den Dummy-Wert `1`, und die Karte hat **keine Beziehungen, keine untergeordneten
  Karten und keine eigenen Elterndaten**. Das bestätigt, dass die Syntax stimmt und die
  verwendeten Namen existieren, aber eine Formel, die über `relations` oder `children`
  aggregiert, zeigt hier immer `0` oder ein leeres Ergebnis. Das ist erwartetes Verhalten und
  kein Hinweis auf eine fehlerhafte Formel.
* **Testen**, verfügbar für eine gespeicherte Berechnung, läuft gegen eine echte Karte Ihrer
  Wahl. Das ist die richtige Wahl für alles, was Beziehungen, untergeordnete Karten oder die
  übergeordnete Karte betrifft. Es wird nichts auf die Karte geschrieben, das Ergebnis wird
  Ihnen nur angezeigt.

Drei weitere Prüfungen laufen ohne Ihr Zutun:

* **Eine Formel, die nicht ausgeführt werden kann, wird beim Speichern und beim Aktivieren abgelehnt.** Eine fehlende Klammer oder ein unvollständiger Ausdruck wird abgefangen, bevor die Formel eine Karte erreicht, ebenso die fünf Formen aus [Was eine Formel enthalten darf](#what-a-formula-may-contain). Bei einem Syntaxfehler nennt die Meldung die fehlerhafte Anweisung der Formel; gezählt wird ab 1, leere Zeilen und Kommentare werden übersprungen. Eine korrekt geschriebene Formel wird auch dann gespeichert, wenn Validieren sie nicht vorab anzeigen kann.
* **Ein Feldschlüssel, den es nicht gibt, wird beim Speichern abgelehnt.** Die Fehlermeldung nennt den Schlüssel und schlägt den nächstliegenden richtigen vor, sodass `data.LicenseCost` abgefangen wird, bevor die Formel eine Karte erreicht, statt auf jeder einzelnen zu scheitern. Geprüft werden nur Formel und Zieltyp, und nur wenn Sie diese ändern, damit eine ältere Berechnung weiterhin umbenannt oder umsortiert werden kann.
* **Ein `PLUCK`- oder `FILTER`-Schlüssel, der nicht passen kann, erzeugt eine Warnung.** Wenn Sie ein Feld einer verknüpften Karte ohne das Präfix `attributes.` lesen, wird überhaupt kein Fehler ausgelöst; es liefert still und dauerhaft `0`, daher ist eine Warnung der einzige Weg, das herauszufinden. Warnungen blockieren das Speichern nie; sie erscheinen unter der Formel und als Chip in der Liste der Berechnungen.

## Die Ergebnisse einer manuellen Ausführung lesen

Eine manuelle Ausführung berechnet aktive Regeln für die Ihnen verfügbaren Karten. Für eine inaktive Berechnung gibt es keine Aktion **Neu berechnen**. Sind keine aktiven Karten im Umfang, meldet das Ergebnis, dass keine verfügbar waren. Wurde keine Formel ausgeführt, prüfen Sie, ob Regeln aktiv sind und ihre Zielfelder noch gefüllt werden müssen. Eine Regel, die nur leere Felder füllt, kann alle Karten überspringen, wenn diese Felder bereits Werte enthalten.

Nur durch eine Formel geänderte Karten benötigen eine neue Datenqualitätsbewertung. Wählen Sie **Details anzeigen** im Ergebnisbanner für die Aufschlüsselung.

* **Ein Block pro Berechnung**, mit der Anzahl fehlerfrei berechneter und fehlgeschlagener
  Karten. Alle aktiven Berechnungen des Typs laufen gemeinsam, daher zeigt dies, welche davon
  das Problem verursacht.
* **Eine Zeile pro eindeutigem Fehler**, mit der Anzahl der betroffenen Karten. Eine fehlerhafte
  Formel ist überall auf dieselbe Weise fehlerhaft, einundzwanzig Fehlschläge sind also meist
  eine einzige Korrektur, nicht einundzwanzig.
* **Die Karten selbst**, unter jedem Fehler aufgeführt und verlinkt, sodass Sie eine öffnen und
  die verursachenden Daten ansehen können. Pro Fehler werden höchstens zehn aufgeführt; sind es
  mehr, wird der Rest als Anzahl angezeigt.

**Bericht kopieren** legt die gesamte Aufschlüsselung als Text in die Zwischenablage.

Der Status-Chip in der Berechnungsliste spiegelt dieselbe Ausführung wider: rot, sobald eine
Karte fehlgeschlagen ist, grün nur, wenn alle berechnet wurden.

## Wann Berechnungen ausgeführt werden { #when-calculations-run }

Die Berechnungen einer Karte werden neu ausgewertet, wenn:

* die Karte wird erstellt;
* die Karte wird gespeichert, wenn eine ihrer Berechnungen die eigenen Felder der Karte (`data`) liest, eine [Füllregel](#fill-only-when-empty) ist oder nichts von der Karte liest (nur `TODAY()`);
* eine Beziehung, die die Karte berührt, wird erstellt, geändert oder gelöscht, wenn eine ihrer Berechnungen diesen Beziehungstyp liest (`relations.<type>`, `relation_count.<type>`). Jedes Ende der Beziehung wird einzeln geprüft;
* die Karte wird einem neuen Elternteil zugeordnet, wenn eine ihrer Berechnungen `parent`, `hierarchy_level`, `children` oder die eigenen Felder der Karte liest. Dieselbe Prüfung gilt für jede darunterliegende Karte, deren Ebene sich verschoben hat;
* von Hand wird ein Wert in ein berechnetes Feld geschrieben (über die API, einen Import oder eine Erweiterung): die Berechnung läuft sofort und schreibt ihr Ergebnis zurück;
* Sie die Berechnung manuell aus der Liste ausführen, wodurch sie für jede Karte des Zieltyps
  ausgewertet und die Ergebnisse gespeichert werden;
* jede Nacht um **00:15 UTC** auf jeder Karte, die noch ein leeres Ziel einer aktiven [Füllregel](#fill-only-when-empty) hat; siehe [Wann Berechnungen ausgeführt werden](#nightly-pass), was dieser Lauf genau tut;
* eine PML-Budgetzeile, Kostenzeile, ein Arbeitspaket, eine Aufgabe, ein Risiko oder ein
  Statusbericht auf der Karte geändert wird, bei einer Initiative.
* die obige Änderung an einer Initiative weiter unten in der Hierarchie erfolgt: Jede
  Initiative darüber wird ebenfalls neu berechnet, die nächstgelegene zuerst, sodass eine
  [Aufsummierung](#rolling-ppm-figures-up-the-initiative-hierarchy) der Änderung folgt;
* die Nacht vergeht, bei einer Berechnung mit eingeschaltetem **Jede Nacht neu berechnen** (siehe
  [Jede Nacht neu berechnen](#recalculating-every-night)).

Wenn eine Änderung die Berechnungen einer Karte tatsächlich ausführt, laufen alle ihre Berechnungen, nicht nur die, die das Geänderte lesen. Wenn nicht, sind das Speichern oder die Beziehungsänderung ansonsten dasselbe: Der Datenqualitäts-Score und die Kostensummen werden trotzdem aktualisiert.

!!! warning "Nach dem Aktivieren oder Bearbeiten einer Berechnung drücken Sie „Neu berechnen“"
    Das Aktivieren oder Bearbeiten einer Berechnung führt selbst nichts aus. Eine Berechnung, die nur Beziehungen, das Elternelement oder die untergeordneten Karten liest, wird beim nächsten Speichern einer Karte nicht mehr berechnet, sodass ihr Feld leer oder veraltet bleibt, bis Sie für den Typ **Neu berechnen** drücken.

Ein manueller Lauf wertet die Karten eines hierarchischen Typs von der tiefsten Ebene an aus,
untergeordnete vor ihrer übergeordneten, sodass eine Formel, die die berechneten Werte ihrer
untergeordneten Karten liest, in einem einzigen Lauf zum Endwert kommt. Ein nächtlicher Lauf verfährt ebenso.

Sie werden **nicht** neu ausgewertet, wenn eine andere Karte bearbeitet wird, aus der diese Formel liest. Wenn Sie Kosten an einer IT-Komponente ändern, bewegt sich eine Anwendung, die diese aggregiert, erst dann, wenn eine Änderung an dieser Anwendung ihre Berechnungen ausführt (siehe Liste oben) oder Sie die Berechnung für den Typ ausführen. Führen Sie Berechnungen über Daten, die andere pflegen, regelmässig oder nach einem Massenimport aus, oder schalten Sie dafür **Jede Nacht neu berechnen** ein.

Eine Formel, die `TODAY()` verwendet, wird aktualisiert, wenn die Karte gespeichert oder die Berechnung ausgeführt wird. Die nächtliche Verarbeitung ist die einzige Ausnahme, und sie erreicht nur einen Teil der Karten. Für jede Karte, die noch mindestens ein leeres Zielfeld einer Füllregel hat, führt der nächtliche Lauf alle Berechnungen dieser Karte aus, auch die gewöhnlichen, und berechnet deren abgeleitete Kosten und den Datenqualitäts-Score neu. Die Historie der Karte zeigt nur dann einen Eintrag, wenn eine Füllregel tatsächlich einen Wert schreibt. Daher wird auch eine gewöhnliche `TODAY()`-Formel über Nacht aktualisiert, aber nur auf diesen Karten. Auf allen anderen Karten bleibt sie unverändert, bis eines dieser Ereignisse eintritt.
{: #nightly-pass }

!!! note "Hinweis"
    Dasselbe gilt für von `parent` und `hierarchy_level` abgeleitete Werte: Sie werden bei
    einer Neuzuordnung und bei einer manuellen Ausführung aktualisiert, nicht bei jeder
    Bearbeitung der übergeordneten Karte. Sichern Sie eine `parent`-Referenz immer mit
    `IF(parent, …)` ab, damit Wurzelkarten, bei denen `parent` `None` ist, keinen Fehler
    verursachen.

### Jede Nacht neu berechnen { #recalculating-every-night }

**Jede Nacht neu berechnen** ist ein Schalter an jeder Berechnung und standardmässig aus. Ist er an, wird die Berechnung einmal täglich, kurz nach Mitternacht UTC, für jede aktive Karte ihres Zieltyps erneut ausgeführt. Er ist für Formeln gedacht, die das Datum lesen, etwa einen [Countdown bis zu einem Enddatum](#working-with-dates), dessen Ergebnis sich ändert, obwohl niemand etwas speichert.

* **Nur die Berechnungen mit eingeschaltetem Schalter werden erneut ausgeführt.** Jede andere Berechnung desselben Typs behält den Wert ihres letzten Laufs. Eine Berechnung, die das Ergebnis einer nächtlichen Berechnung liest, braucht daher ebenfalls den Schalter, mit einer höheren [Ausführungsreihenfolge](#execution-order).
* **Der Lauf ist keine Bearbeitung.** Das *Geändert*-Datum einer Karte ändert sich nicht, und ihrem Verlauf wird nichts hinzugefügt. Ihr Datenqualitätswert wird aktualisiert, da ein berechnetes Feld dazu zählt.
* **Das Einschalten führt die Berechnung nicht aus.** Die Werte erscheinen mit dem nächsten nächtlichen Lauf. Um sie sofort zu erhalten, verwenden Sie in der Liste **Neu berechnen**.
* **Letzter Lauf** in der Liste zeigt, wann die Berechnung zuletzt lief, nächtliche Läufe eingeschlossen.

Der Lauf erfasst jede Nacht jede Karte des Typs; setzen Sie den Schalter daher nur bei den Berechnungen, die ihn brauchen.

## Ausführungsreihenfolge { #execution-order }

Wenn mehrere Berechnungen auf denselben Kartentyp abzielen, werden sie in der durch ihren **Ausführungsreihenfolge**-Wert festgelegten Reihenfolge ausgeführt. Dies ist wichtig, wenn eine Berechnung vom Ergebnis einer anderen abhängt: Setzen Sie die Abhängigkeit auf eine niedrigere Nummer, damit sie zuerst ausgeführt wird.

Turbo EA weist einen Satz von Berechnungen zurück, der einen Zyklus bilden würde, zum Beispiel ein Feld A, das aus Feld B berechnet wird, während B aus A berechnet wird.
