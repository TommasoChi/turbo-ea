# Automatisierungen

**Automatisierungen** (**Admin > Automatisierungen**) ermöglichen es einer Administratorin oder einem Administrator, **Regeln** zu schreiben, die das Inventar in Ordnung halten, ohne dass jemand daran denken muss: *wenn* mit einer Karte etwas geschieht, *falls* die Karte bestimmte Merkmale hat, *dann* wird etwas dagegen unternommen.

![Automatisierungen: die Liste der Regeln](../assets/img/de/124_admin_automatisierungen.png)

## Was eine Regel ist

Eine Regel bezieht sich auf einen Kartentyp und hat drei Teile:

| Teil | Frage, die er beantwortet | Beispiel |
|------|---------------------------|----------|
| **Wenn** | Was startet die Regel? | Eine Anwendung wird aktualisiert |
| **Falls** | Welche Karten betrifft sie? | Niemand ist technischer Verantwortlicher |
| **Dann** | Was soll geschehen? | Ein Risiko erfassen und eine Aufgabe anlegen |

Die Seite zeigt jede Regel als Satz in einfacher Sprache, sodass Sie lesen können, was sie tut, ohne sie zu öffnen.

Beispiele, wofür Regeln verwendet werden:

- Eine Aufgabe für die Person anlegen, die eine Anwendung ohne Geschäftsfähigkeit angelegt hat
- Ein Risiko für eine aktive Anwendung ohne technischen Verantwortlichen erfassen
- Eine Entscheidung als Entwurf anlegen, wenn eine Anwendung in die Phase der Außerbetriebnahme eintritt
- Jede Karte mit einem Schlagwort versehen, die seit einem Jahr nicht überprüft wurde

## Wer was darf

Drei Berechtigungen, festgelegt unter **Admin > Benutzer & Rollen**:

| Berechtigung | Was sie erlaubt |
|--------------|-----------------|
| `automations.view` | Die Regeln und die Seite **Aktivität** ansehen |
| `automations.manage` | Regeln anlegen, bearbeiten, testen, einschalten, ausführen und löschen; die Einstellungen ändern |
| `automations.grant_roles` | Regeln schreiben, die eine Stakeholder-Rolle zuweisen oder entfernen |

Standardmäßig besitzt nur die Rolle **Admin** diese Berechtigungen.

!!! warning "Eine Regel kann jede Karte verändern, auf die sie zutrifft"
    Eine Regel handelt mit der Autorität des Systems, nicht mit der Autorität der Person, die sie geschrieben hat. Wer `automations.manage` besitzt, kann daher eine Regel schreiben, die Karten verändert, die diese Person nur lesen oder gar nicht sehen kann. Geben Sie diese Berechtigung nur Personen, denen Sie das gesamte Inventar anvertrauen. `automations.grant_roles` ist davon getrennt, weil eine Stakeholder-Rolle der Person, die sie erhält, Berechtigungen auf der Karte gibt.

Eine Regel läuft weiter, wenn ihre Verfasserin oder ihr Verfasser die Berechtigung verliert oder das Unternehmen verlässt: Die Berechtigung entscheidet, wer Regeln schreiben darf, nicht, ob eine gespeicherte Regel läuft.

Eine Regel kann eine bestimmte Karte nennen, zum Beispiel die übergeordnete Karte, unter die eine Karte verschoben werden soll. Wenn Sie eine Regel öffnen, die eine Karte nennt, die Sie nicht lesen dürfen, zeigt der Editor an ihrer Stelle **Eine Karte, die Sie nicht sehen können**, ohne den Namen der Karte. Sie können es so belassen oder durch eine Karte ersetzen, die Sie lesen dürfen.

Das Anlegen, Bearbeiten, Ein- und Ausschalten sowie das Löschen einer Regel wird im [Sicherheits- & Admin-Protokoll](audit-log.md) festgehalten. Der Eintrag einer Änderung nennt, wer welche Regel und welchen Teil davon geändert hat: den Auslöser, eine Bedingung, eine Aktion, die Reihenfolge der Aktionen oder eine Option. Er listet die alten und neuen Werte nicht auf.

## Eine Regel anlegen

1. Öffnen Sie **Admin > Automatisierungen** und klicken Sie auf **Neue Regel**
2. Geben Sie der Regel einen Namen
3. Füllen Sie die drei Schritte aus: **Wenn**, **Falls**, **Dann**
4. Klicken Sie auf **Speichern**

Eine neue Regel wird **pausiert** gespeichert. Sie tut nichts, bis Sie sie einschalten.

![Automatisierungen: eine Regel im Editor geöffnet](../assets/img/de/125_admin_automatisierungen_editor.png)

Neben den Schritten zeigt **Einfach erklärt** den Satz, als den die Regel gelesen wird, sowie eine Liste der noch zu behebenden Punkte. Klicken Sie auf einen Eintrag der Liste, um zu seinem Feld zu springen. Eine Regel mit offenen Punkten kann gespeichert werden, aber nicht eingeschaltet.

### 1 · Wenn

Wählen Sie den **Kartentyp** und danach, was die Regel startet:

| Sie startet | Bedeutung |
|-------------|-----------|
| **Wenn die Karte angelegt wird** | Eine Karte dieses Typs wird angelegt |
| **Wenn die Karte aktualisiert wird** | Eine Karte dieses Typs wird geändert. Sie können dies auf eine Änderung bestimmter Felder eingrenzen |
| **Wenn die Karte archiviert wird** | Eine Karte dieses Typs wird archiviert |
| **Wenn die Karte wiederhergestellt wird** | Eine archivierte Karte dieses Typs wird wiederhergestellt |
| **Wenn eine Beziehung hinzugefügt wird** | Eine Beziehung des gewählten Beziehungstyps wird einer Karte dieses Typs hinzugefügt |
| **Wenn eine Beziehung entfernt wird** | Eine Beziehung des gewählten Beziehungstyps wird von einer Karte dieses Typs entfernt |
| **Wenn eine Aufgabe erledigt wird** | Eine Aufgabe, die mit einer Karte dieses Typs verknüpft ist, wird als erledigt markiert |
| **Nach Zeitplan** | Zu festen Zeiten: stündlich, täglich, wöchentlich, monatlich oder vierteljährlich |

Bei einem Zeitplan wählen Sie, wie oft und zu welcher Uhrzeit die Regel läuft, und der Editor zeigt die nächste Ausführung in Ihrer eigenen Zeitzone und in UTC. **Erweitert** zeigt den zugrunde liegenden Ausdruck mit fünf Feldern für Fälle, die das Formular nicht abdeckt. Zeitpläne laufen in UTC.

Wenn Sie den Kartentyp ändern, werden die Bedingungen und Aktionen gelöscht, weil sie von den Feldern des Typs abhängen. Der Editor fragt vorher nach.

### 2 · Falls

Bedingungen legen fest, welche Karten die Regel betrifft. Eine Regel ohne Bedingung betrifft jede Karte des Typs.

- Jede Bedingung vergleicht eine Eigenschaft der Karte mit einem Wert: ein Feld, den Lebenszyklus, den Untertyp, den Genehmigungsstatus, die Datenqualität, eine Stakeholder-Rolle (*hat niemanden*, *hat jemanden*), eine Beziehung (*hat keine*, *hat mindestens*), Schlagwörter, das Datum des Lebensendes oder wie lange die Karte zuletzt geändert wurde.
- Bedingungen werden mit **Alle davon** oder **Eine davon** kombiniert.
- **Gruppe hinzufügen** verschachtelt eine zweite Gruppe von Bedingungen in die erste, zum Beispiel *alle davon: Status ist Genehmigt, und eine davon: A oder B*. Gruppen sind höchstens eine Ebene tief verschachtelt.

### 3 · Dann

Aktionen laufen in der angezeigten Reihenfolge; mit den Pfeilen ordnen Sie sie neu. Eine Regel kann bis zu 25 Aktionen haben.

| Aktion | Was sie tut |
|--------|-------------|
| **Ein Feld setzen** | Schreibt einen Wert in eines der Felder der Karte |
| **Ein Feld leeren** | Leert ein Feld |
| **Ein Lebenszyklusdatum setzen** | Setzt das Datum einer Lebenszyklusphase |
| **Den Untertyp setzen** | Ändert den Untertyp der Karte |
| **Die übergeordnete Karte setzen** | Verschiebt die Karte unter eine andere Karte |
| **Den Namen setzen** | Benennt die Karte um |
| **Die Beschreibung setzen** | Ersetzt die Beschreibung |
| **Schlagwörter setzen** | Fügt Schlagwörter hinzu oder entfernt sie |
| **Eine verwandte Karte anlegen** | Legt eine neue Karte an und verknüpft sie mit dieser |
| **Eine Beziehung verknüpfen** | Verknüpft die Karte mit einer bestehenden Karte |
| **Die Karte archivieren** | Archiviert die Karte |
| **Eine Stakeholder-Rolle zuweisen** | Gibt einer Person eine Rolle auf der Karte (benötigt `automations.grant_roles`) |
| **Eine Stakeholder-Rolle entfernen** | Nimmt einer Person eine Rolle weg (benötigt `automations.grant_roles`) |
| **Eine Aufgabe anlegen** | Legt eine Aufgabe an, die mit der Karte verknüpft ist, für eine genannte Person oder für jede Person mit einer Rolle |
| **Ein Risiko erfassen** | Legt im Risikoregister ein Risiko an, verknüpft mit der Karte |
| **Ein Risiko aktualisieren** | Ändert das Risiko, das diese Regel zuvor für dieselbe Karte erfasst hat |
| **Eine Entscheidung als Entwurf anlegen** | Legt eine Architekturentscheidung als Entwurf an. Eine Regel unterzeichnet nie eine Entscheidung |
| **Personen benachrichtigen** | Sendet eine Benachrichtigung an die Personen Ihrer Wahl (siehe [Personen benachrichtigen](#personen-benachrichtigen)) |
| **Stoppen** | Beendet die Regel hier für diese Karte |

Texte wie der Titel einer Aufgabe können Platzhalter wie `{{card.name}}` enthalten, die beim Ausführen der Regel mit den Werten der Karte gefüllt werden. Ein Platzhalter für ein Kostenfeld bleibt leer, weil der Text von Personen gelesen werden kann, die die Kosten nicht sehen dürfen.

Wo eine Aktion eine Person braucht, können Sie eine Benutzerin oder einen Benutzer nennen oder auf jemanden zeigen, den die Karte bereits kennt: die Person, die die Karte angelegt hat, wer sie zuletzt geändert hat, oder die Inhaber einer Stakeholder-Rolle. Stellt sich heraus, dass niemand passt, tritt die **Ersatzperson** aus den Einstellungen an deren Stelle.

### Personen benachrichtigen

**Personen benachrichtigen** nimmt einen oder mehrere Empfänger, einen Titel und eine Nachricht entgegen. Ein Empfänger kann ein Benutzer sein, den Sie nennen, oder jemand, den die Karte bereits kennt, etwa die Inhaber einer Stakeholder-Rolle.

![Automatisierungen: die Aktion Personen benachrichtigen](../assets/img/de/128_admin_automatisierungen_benachrichtigen.png)

Eine Regel überflutet niemanden mit Benachrichtigungen:

- Läuft eine Regel über viele Karten auf einmal (ein Zeitplan, die nächtliche Prüfung, **Jetzt ausführen**), erhält jede Person **eine** Benachrichtigung, die die Karten auflistet.
- Reagiert eine Regel auf Änderungen, sobald sie geschehen, wird die erste Benachrichtigung sofort gesendet. Was in den folgenden Minuten hinzukommt, wird zurückgehalten und gemeinsam als eine **Zusammenfassung** gesendet. Wie lang das ist, bestimmt die Einstellung **Benachrichtigungen bündeln für**. Ein Import, der 300 Karten ändert, sendet deshalb zuerst eine Benachrichtigung und danach pro Zeitraum eine Zusammenfassung, nie 300.

Eine Zusammenfassung öffnet ihre Details in der App: die Regel und je einen Chip pro Karte. Dafür wird der **Titel der Zusammenfassung** der Aktion verwendet; er darf `{{rule.name}}`, `{{count}}` und `{{cards}}` enthalten.

Eine Person erfährt nur von Karten, die sie lesen darf: Eine Karte, die sie nicht lesen kann, fehlt in der Zusammenfassung, und eine Benachrichtigung nur über solche Karten wird nicht gesendet. Eine bereits zugestellte Zusammenfassung verlässt die Liste dieser Person, wenn eine ihrer Karten später gelöscht oder ihr verborgen wird. Eine Benachrichtigung nennt nie eine andere Karte, deshalb werden hier keine Platzhalter für die beiden Enden einer Beziehung angeboten. Jede Person entscheidet in ihren [Benachrichtigungseinstellungen](../guide/notifications.md#benachrichtigungseinstellungen), ob der **Automatisierungshinweis** die Glocke, den Posteingang oder keines von beiden erreicht; E-Mail ist standardmäßig aus.

### Weitere Optionen

- **Einmal pro Karte handeln** — Die Regel handelt einmal auf einer Karte und lässt sie danach in Ruhe, bis die Karte nicht mehr den Bedingungen entspricht. Passt sie später wieder, handelt die Regel erneut. Diese Option ist standardmäßig aktiv und verhindert, dass eine Regel bei jeder Bearbeitung einer Karte dieselbe Aufgabe erneut anlegt.
- **Jede Nacht erneut prüfen** — Für Regeln, die beim Anlegen oder Aktualisieren einer Karte starten: Jede Nacht um 03:00 UTC prüft die Regel zusätzlich alle Karten des Typs. Verwenden Sie dies für Bedingungen, die mit der Zeit und nicht durch eine Bearbeitung wahr werden, etwa *Lebensende in weniger als 90 Tagen*.
- **Beschreibung** — Eine Notiz für Ihre Kolleginnen und Kollegen, warum die Regel existiert.

## Vorlagen

Der Reiter **Vorlagen** bietet fertige Regeln, gegliedert nach Zweck: Governance, Lebenszyklus, Datenqualität und Umsetzung. **Diese Vorlage verwenden** legt die Regel pausiert an und öffnet sie im Editor, damit Sie sie vor dem Einschalten anpassen können. Die Texte ihrer Todos, Risiken und Benachrichtigungen sind in Ihrer Sprache verfasst.

![Automatisierungen: die Seite Vorlagen](../assets/img/de/127_admin_automatisierungen_vorlagen.png)

Eine Vorlage, die dieser Arbeitsbereich nicht ausführen kann, nennt, was fehlt, etwa einen Kartentyp, ein Feld oder eine Stakeholder-Rolle, die entfernt wurde.

## Testlauf

Der **Testlauf** zeigt, was die Regel *tun würde*, und schreibt nichts: zuerst die Summen (*würde 3 Karten aktualisieren, 2 Risiken erfassen*), dann Karte für Karte. Sie können eine Regel vor dem Speichern testen.

Ein von Ihnen gestarteter Testlauf umfasst nur die Karten, die Sie lesen dürfen. Sie sendet keine Benachrichtigung und verzögert weder einen geplanten Lauf noch **Jetzt ausführen** derselben Regel.

## Eine Regel einschalten

Verwenden Sie den Schalter in der Liste oder **Einschalten** im Editor. Turbo EA bietet an, sie **zuerst zu testen**; das ist für eine neue Regel die empfohlene Wahl.

Von da an läuft die Regel selbstständig: wenn ihr Ereignis eintritt oder zu ihrer geplanten Zeit. Wenn Sie sie ausschalten, wird sie wieder **pausiert**; was sie bereits getan hat, wird nicht rückgängig gemacht.

## Jetzt ausführen

**Jetzt ausführen** lässt eine Regel sofort alle Karten ihres Typs prüfen. Die Regel muss eingeschaltet sein. Bevor sie startet, sagt Turbo EA, was sie tun wird, und fragt, ob **Karten eingeschlossen werden sollen, auf die sie bereits reagiert hat**.

Wie ein Testlauf umfasst ein von Ihnen gestarteter Lauf nur die Karten, die Sie lesen dürfen. Geplante Läufe und Läufe, die durch ein Ereignis gestartet werden, umfassen jede Karte.

## Erneut handeln lassen

**Erneut handeln lassen** (im Menü **⋮** der Regel) lässt die Regel vergessen, auf welche Karten sie bereits reagiert hat. Verwenden Sie es, nachdem Sie ändern, was eine Regel tut, wenn Sie die neue Version auf Karten anwenden möchten, die die alte bereits bearbeitet hat.

## Aktivität

Der Reiter **Aktivität** listet auf, was die Regeln getan haben: wann, welche Regel, welche Karte, was den Lauf ausgelöst hat, das Ergebnis und eine Zusammenfassung. Filtern Sie nach Regel, Ergebnis oder Karte; öffnen Sie eine Zeile für die Details jeder Aktion.

![Automatisierungen: die Seite Aktivität](../assets/img/de/126_admin_automatisierungen_aktivitaet.png)

Sie sehen nur die Läufe auf Karten, die Sie lesen dürfen. Ein fehlgeschlagener Lauf nennt den Grund, und seine Regel erscheint in der Regelliste unter **Benötigt Aufmerksamkeit**. Eine Zusammenfassung erhält eine eigene Zeile (*Zusammenfassung an 3 Personen zu 12 Karten gesendet*); sie wird Personen angezeigt, die jede Karte lesen dürfen.

Die Aktivität behält die letzten 90 Tage. Ältere Zeilen werden gelöscht; die Änderungen selbst bleiben im **Verlauf** jeder Karte erhalten.

Eine Karte, auf die Regeln reagiert haben, zeigt in ihrem Kopfbereich einen Chip, etwa **3 Automatisierungsläufe**, eingefärbt nach dem letzten Ergebnis. Er öffnet die Aktivität, gefiltert auf diese Karte.

### Rückgängig machen, was eine Regel getan hat

Alles, was ein Lauf geändert hat, ist als ein Eintrag im [Audit-Protokoll](audit-log.md) zusammengefasst und nach der Regel benannt. Jede Zeile in der Aktivität verlinkt darauf. **Zurücksetzen** bei diesem Eintrag macht die Änderungen des Laufs an Karten, Beziehungen, Schlagwörtern, Stakeholdern, Risiken, Entscheidungen und noch offenen Aufgaben rückgängig.

Im Reiter **Verlauf** einer Karte wird eine Änderung, die eine Regel vorgenommen hat, als **Automatisierung: _Name der Regel_** angezeigt.

## Was Regeln startet und was nicht

Eine Regel reagiert auf eine Änderung, egal wer sie vornimmt: eine Person in der App, ein Excel-Import, ein Katalogimport, die ServiceNow-Synchronisierung, ein KI-Assistent über den MCP-Server oder ein Programm über die API.

Die **eigenen Änderungen einer Regel starten keine Regeln** — weder sie selbst noch eine andere Regel. Dadurch wird verhindert, dass Regeln einander in einer Schleife auslösen. Wenn zwei Dinge geschehen sollen, setzen Sie beide Aktionen in eine Regel.

## Was die Änderung einer Regel auslöst

Eine Änderung durch eine Regel ist eine normale Änderung an der Karte:

- berechnete Felder, die davon abhängen, werden neu berechnet
- der Wert der Datenqualität wird aktualisiert
- die Personen, die der Karte folgen, werden benachrichtigt, wie bei jeder anderen Änderung
- eine Karte, die jemand geöffnet hat, wird aktualisiert und zeigt an, dass die Änderung durch eine Automatisierung erfolgte
- eine genehmigte Karte wird **fehlerhaft**, wie nach jeder Bearbeitung

## Was eine Regel nicht kann

- **Eine Organisationskarte ändern.** Organisationskarten können nur von einer Administratorin oder einem Administrator geändert werden, und eine Regel ist keine Person. Der Editor warnt Sie, wenn Sie Organisation als Kartentyp wählen; ein Lauf auf einer solchen Karte wird als fehlgeschlagen erfasst.
- **Ein Datum setzen, das die Projektzeitleiste verwaltet.** Initiativdaten, die der Zeitleiste des PPM zugeordnet sind, werden nur über den Projektplan geändert.
- **Eine Entscheidung unterzeichnen, ersetzen oder widerrufen.** Eine Regel erstellt nur Entwürfe.
- **Eine Benachrichtigung zurückholen.** Das Zurücksetzen eines Laufs nimmt bereits versandte Benachrichtigungen nicht zurück.

## Einstellungen

Der Reiter **Einstellungen** (benötigt `automations.manage`):

| Einstellung | Bedeutung | Standard |
|-------------|-----------|----------|
| **Ersatzperson** | Wer eine Aufgabe, eine Benachrichtigung, eine Rolle oder die Verantwortung für ein Risiko erhält, wenn die Regel auf niemanden zeigt | Keine |
| **Karten pro geplanter Prüfung** | Ein geplanter Lauf liest höchstens so viele Karten eines Typs, bevor er anhält (100 bis 20.000) | 2.000 |
| **Benachrichtigungen bündeln für (Minuten)** | Minuten, in denen spätere Benachrichtigungen derselben Regel an dieselbe Person zurückgehalten und als eine Zusammenfassung gesendet werden (0 bis 1.440). Bei 0 wird jede sofort gesendet | 15 |

Die Einstellungen gehören zu dieser Instanz: Eine [Arbeitsbereichsübertragung](workspace-transfer.md) überträgt sie nicht.

## Gut zu wissen

- **Ereignisse können verpasst werden.** Eine Regel reagiert innerhalb weniger Sekunden auf eine Änderung, aber wenn der Server genau in diesem Moment neu startet, geht das Ereignis verloren. Schalten Sie **Jede Nacht erneut prüfen** für Regeln ein, die keine Karte verpassen dürfen.
- **Ein Backend-Prozess.** Automatisierungen halten ihre Warteschlange von Ereignissen und ihre laufenden Aufträge im Speicher des Backends. Sie sind für eine Bereitstellung mit einem einzigen Backend-Prozess ausgelegt, wie die übrigen Live-Funktionen von Turbo EA.
- **Ein langer Testlauf oder Jetzt ausführen wird nach einem Neustart vergessen.** Die Seite meldet dann, dass der Lauf verloren wurde; es bleibt nichts halb erledigt zurück, das ein neuer Lauf nicht aufgreifen würde.
- **Aus Demodaten angelegte Regeln sind pausiert.** Eine Demoinstanz enthält einige Beispielregeln; keine davon handelt, bis Sie sie einschalten.
