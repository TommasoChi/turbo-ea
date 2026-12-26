# Automatisierungen

**Automatisierungen** (**Admin > Automatisierungen**) ermöglichen es einer Administratorin oder einem Administrator, **Regeln** zu schreiben, die das Inventar in Ordnung halten, ohne dass jemand daran denken muss: *wenn* mit einer Karte etwas geschieht, *falls* die Karte bestimmte Merkmale hat, *dann* wird etwas dagegen unternommen.

![Automatisierungen: die Liste der Regeln](../assets/img/de/124_admin_automatisierungen.png)

## Was eine Regel ist

Eine Regel bezieht sich auf einen Kartentyp oder auf [Umfragen](#regeln-zu-umfragen) und hat drei Teile:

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
- Die Eigentümer geschäftskritischer Anwendungen mit geringer Datenqualität befragen
- Die Personen erinnern, die eine Umfrage noch nicht beantwortet haben

## Wer was darf

Drei Berechtigungen, festgelegt unter **Admin > Benutzer & Rollen**:

| Berechtigung | Was sie erlaubt |
|--------------|-----------------|
| `automations.view` | Die Regeln und die Seite **Aktivität** ansehen |
| `automations.manage` | Regeln anlegen, bearbeiten, testen, einschalten, ausführen und löschen; die Einstellungen ändern |
| `automations.grant_roles` | Regeln schreiben, die eine Stakeholder-Rolle zuweisen oder entfernen und so den Personen die Kartenberechtigungen dieser Rolle geben (einschließlich Kostenzugriff) |

Standardmäßig besitzt nur die Rolle **Admin** diese Berechtigungen.

!!! warning "Eine Regel kann jede Karte verändern, auf die sie zutrifft"
    Eine Regel handelt mit der Autorität des Systems, nicht mit der Autorität der Person, die sie geschrieben hat. Wer `automations.manage` besitzt, kann daher eine Regel schreiben, die Karten verändert, die diese Person nur lesen oder gar nicht sehen kann. Geben Sie diese Berechtigung nur Personen, denen Sie das gesamte Inventar anvertrauen. `automations.grant_roles` ist davon getrennt, weil eine Stakeholder-Rolle der Person, die sie erhält, Berechtigungen auf der Karte gibt.

Zwei Einschränkungen gelten für eine Person, die `automations.manage` besitzt, aber nicht alles sieht:

- **Verborgene Karten.** Wenn Ihre Rolle manche Karten vor Ihnen verbirgt, können Sie Regeln lesen, testen (außer [Regeln zu Umfragen](#regeln-zu-umfragen)), ausschalten und löschen. Sie können jedoch keine Regel speichern, keine einschalten, keine jetzt ausführen, keine erneut handeln lassen und die Einstellungen nicht ändern: Eine Regel läuft auf jeder Karte ihres Typs, auch auf den Karten, die Sie nicht sehen können.
- **Kosten.** Eine Bedingung auf ein Kostenfeld braucht die Berechtigung, Kosten zu sehen. Eine Aktion, die ein Kostenfeld schreibt, braucht außerdem die Berechtigung, Kosten zu ändern. Ohne sie können Sie eine solche Regel zwar lesen, ausschalten oder löschen, aber nicht speichern, testen, einschalten oder ausführen.

Eine Regel läuft weiter, wenn ihre Verfasserin oder ihr Verfasser die Berechtigung verliert oder das Unternehmen verlässt: Die Berechtigung entscheidet, wer Regeln schreiben darf, nicht, ob eine gespeicherte Regel läuft. Dasselbe gilt, wenn Sie später Karten vor einer Rolle verbergen: Die Regeln, die ihre Mitglieder zuvor gespeichert haben, bleiben aktiv und laufen auf jeder Karte weiter. Prüfen Sie diese Regeln, wenn Sie eine Rolle einschränken.

Eine Regel kann eine bestimmte Karte nennen, zum Beispiel die übergeordnete Karte, unter die eine Karte verschoben werden soll. Wenn Sie eine Regel öffnen, die eine Karte nennt, die Sie nicht lesen dürfen, zeigt der Editor an ihrer Stelle **Eine Karte, die Sie nicht sehen können**, ohne den Namen der Karte. Sie können es so belassen oder durch eine Karte ersetzen, die Sie lesen dürfen.

Eine Regel, die eine Karte oder eine Person nennt, die inzwischen gelöscht wurde, weist darauf in der Liste der Dinge zur Korrektur hin und lässt sich erst einschalten, wenn Sie sie ersetzen. Eine archivierte Karte und eine deaktivierte Person zählen weiterhin als vorhanden.

Das Anlegen, Bearbeiten, Ein- und Ausschalten sowie das Löschen einer Regel wird im [Sicherheits- & Admin-Protokoll](audit-log.md) festgehalten. Der Eintrag einer Änderung nennt, wer welche Regel und welchen Teil davon geändert hat: den Auslöser, eine Bedingung, eine Aktion, die Reihenfolge der Aktionen oder eine Option. Er listet die alten und neuen Werte nicht auf.

## Eine Regel anlegen

1. Öffnen Sie **Admin > Automatisierungen** und klicken Sie auf **Neue Regel**
2. Geben Sie der Regel einen Namen
3. Füllen Sie die drei Schritte aus: **Wenn**, **Falls**, **Dann**
4. Klicken Sie auf **Speichern**

Eine neue Regel wird **Pausiert** gespeichert. Sie tut nichts, bis Sie sie einschalten.

![Automatisierungen: eine Regel im Editor geöffnet](../assets/img/de/125_admin_automatisierungen_editor.png)

Neben den Schritten zeigt **Einfach erklärt** den Satz, als den die Regel gelesen wird, sowie eine Liste der noch zu behebenden Punkte. Klicken Sie auf einen Eintrag der Liste, um zu seinem Feld zu springen. Eine Regel mit offenen Punkten kann gespeichert werden, aber nicht eingeschaltet.

### 1 · Wenn

Wählen Sie unter **Betrifft** einen Kartentyp oder **Umfragen** (siehe [Regeln zu Umfragen](#regeln-zu-umfragen)). Wählen Sie danach, was die Regel startet:

| Sie startet | Bedeutung |
|-------------|-----------|
| **Beim Anlegen** | Eine Karte dieses Typs wird angelegt |
| **Beim Aktualisieren** | Eine Karte dieses Typs wird geändert. Sie können dies auf eine Änderung bestimmter Felder eingrenzen |
| **Beim Archivieren** | Eine Karte dieses Typs wird archiviert |
| **Beim Wiederherstellen** | Eine archivierte Karte dieses Typs wird wiederhergestellt |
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
| **Die Beschreibung aktualisieren** | Ersetzt die Beschreibung |
| **Schlagwörter ändern** | Fügt Schlagwörter hinzu oder entfernt sie |
| **Eine verwandte Karte anlegen** | Legt eine neue Karte an und verknüpft sie mit dieser |
| **Eine Beziehung hinzufügen** | Verknüpft die Karte mit einer bestehenden Karte |
| **Die Karte archivieren** | Archiviert die Karte |
| **Eine Person zuweisen** | Gibt einer Person eine Rolle auf der Karte (benötigt `automations.grant_roles`) |
| **Eine Person entfernen** | Nimmt einer Person eine Rolle weg (benötigt `automations.grant_roles`) |
| **Eine Aufgabe anlegen** | Legt eine Aufgabe an, die mit der Karte verknüpft ist, für eine genannte Person oder für jede Person mit einer Rolle |
| **Ein Risiko erfassen** | Legt im Risikoregister ein Risiko an, verknüpft mit der Karte |
| **Ein Risiko aktualisieren** | Ändert das Risiko, das diese Regel zuvor für dieselbe Karte erfasst hat |
| **Eine Entscheidung entwerfen** | Legt eine Architekturentscheidung als Entwurf an. Eine Regel unterzeichnet nie eine Entscheidung |
| **Personen benachrichtigen** | Sendet eine Benachrichtigung an die Personen Ihrer Wahl (siehe [Personen benachrichtigen](#personen-benachrichtigen)) |
| **Umfrage senden** | Bittet die Inhaber von Stakeholder-Rollen, Felder der passenden Karten zu prüfen (siehe [Eine Umfrage senden](#eine-umfrage-senden)). Nur für eine Regel, die nach Zeitplan läuft |
| **Personen erinnern** | Erinnert die Personen, die eine Umfrage noch nicht beantwortet haben (siehe [Regeln zu Umfragen](#regeln-zu-umfragen)). Nur für eine Regel über Umfragen |
| **Ein anderes System aufrufen (Webhook)** | Sendet die Karte an eine Adresse eines anderen Systems über HTTPS (siehe [Ein anderes System aufrufen](#ein-anderes-system-aufrufen)) |
| **Beenden** | Beendet die Regel hier für diese Karte |

Texte wie der Titel einer Aufgabe können Platzhalter wie `{{card.name}}` enthalten, die beim Ausführen der Regel mit den Werten der Karte gefüllt werden. Ein Platzhalter für ein Kostenfeld bleibt leer, weil der Text von Personen gelesen werden kann, die die Kosten nicht sehen dürfen.

Wo eine Aktion eine Person braucht, können Sie eine Benutzerin oder einen Benutzer nennen oder auf jemanden zeigen, den die Karte bereits kennt: die Person, die die Karte angelegt hat, wer sie zuletzt geändert hat, oder die Inhaber einer Stakeholder-Rolle. Stellt sich heraus, dass niemand passt, tritt die **Ersatzperson** aus den Einstellungen an deren Stelle.

### Personen benachrichtigen

**Personen benachrichtigen** nimmt einen oder mehrere Empfänger, einen Titel und eine Nachricht entgegen. Ein Empfänger kann ein Benutzer sein, den Sie nennen, oder jemand, den die Karte bereits kennt, etwa die Inhaber einer Stakeholder-Rolle.

![Automatisierungen: die Aktion Personen benachrichtigen](../assets/img/de/128_admin_automatisierungen_benachrichtigen.png)

Eine Regel überflutet niemanden mit Benachrichtigungen:

- Läuft eine Regel über viele Karten auf einmal (ein Zeitplan, die nächtliche Prüfung, **Jetzt ausführen**), erhält jede Person **eine** Benachrichtigung, die die Karten auflistet.
- Reagiert eine Regel auf Änderungen, sobald sie geschehen, wird die erste Benachrichtigung sofort gesendet. Was in den folgenden Minuten hinzukommt, wird zurückgehalten und gemeinsam als eine **Zusammenfassung** gesendet. Wie lang das ist, bestimmt die Einstellung **Benachrichtigungen bündeln für (Minuten)**. Ein Import, der 300 Karten ändert, sendet deshalb zuerst eine Benachrichtigung und danach pro Zeitraum eine Zusammenfassung, nie 300.

Eine Zusammenfassung öffnet ihre Details in der App: die Regel und je einen Chip pro Karte. Dafür wird der **Titel der Zusammenfassung** der Aktion verwendet; er darf `{{rule.name}}`, `{{count}}` und `{{cards}}` enthalten.

Eine Person erfährt nur von Karten, die sie lesen darf: Eine Karte, die sie nicht lesen kann, fehlt in der Zusammenfassung, und eine Benachrichtigung nur über solche Karten wird nicht gesendet. Eine bereits zugestellte Zusammenfassung verlässt die Liste dieser Person, wenn eine ihrer Karten später gelöscht oder ihr verborgen wird. Eine Benachrichtigung nennt nie eine andere Karte, deshalb werden hier keine Platzhalter für die beiden Enden einer Beziehung angeboten. Jede Person entscheidet in ihren [Benachrichtigungseinstellungen](../guide/notifications.md#benachrichtigungseinstellungen), ob der **Hinweis zur Automatisierung** die Glocke, den Posteingang oder keines von beiden erreicht; E-Mail ist standardmäßig aus.

### Eine Umfrage senden

**Umfrage senden** lässt eine Regel eine [Umfrage](surveys.md) zu den passenden Karten senden, zum Beispiel jedes Quartal zu den Anwendungen, die nicht vollständig dokumentiert sind. Die Aktion wird nur einer Regel angeboten, die **Nach Zeitplan** läuft, und eine Regel kann sie nur einmal enthalten. Eine solche Regel kann höchstens einmal am Tag laufen.

![Automatisierungen: die Aktion Umfrage senden](../assets/img/de/129_admin_automatisierungen_umfrage.png)

Sie füllen aus:

- **Name der Umfrage**, **Nachricht** und **Beschreibung**. Sie dürfen den Namen der Regel und das heutige Datum verwenden, aber keine Kartenwerte und keine Zahlen, weil derselbe Text an alle geht.
- **Zu befragende Rollen**: die Stakeholder-Rollen, deren Inhaber befragt werden.
- **Zu prüfende Felder**: bis zu 20 Felder des Kartentyps, jeweils auf **Bestätigen** oder **Aktualisieren** gesetzt. Kostenfelder werden nicht angeboten.

Ein Lauf sendet **eine** Umfrage für alle seine Karten, bis zu 500. Jede Person wird nur zu Karten befragt, die sie öffnen kann, und nur, wenn ihr Konto aktiv ist und nicht abgelaufen ist. Jede Person erhält eine Benachrichtigung, egal zu wie vielen Karten sie befragt wird. Eine Karte, für die niemand zu befragen ist, bleibt aus. Wenn zu keiner der passenden Karten jemand befragt werden kann, wird keine Umfrage gesendet; mit **Einmal pro Karte handeln** gelten diese Karten als erledigt und werden später nicht befragt, bis sie nicht mehr den Bedingungen entsprechen oder Sie **Erneut handeln lassen** verwenden.

Die Umfrage ist eine normale Umfrage ohne Verfasser: Sie verfolgen die Antworten, übernehmen sie und schließen die Umfrage unter **Admin > Umfragen**. Eine Regel schließt nie eine Umfrage und übernimmt nie eine Antwort.

**Mehr als 500 Karten.** Die Karten über den ersten 500 bleiben unberührt: Keine Aktion der Regel läuft auf ihnen, und sie warten auf den nächsten Lauf. Eine Regel, bei der **Einmal pro Karte handeln** ausgeschaltet ist, trifft jedes Mal dieselben ersten 500; grenzen Sie deshalb ihre Bedingungen ein.

**Wenn die Umfrage nicht gesendet werden kann.** Die Aktivität sagt, warum. Ist **Einmal pro Karte handeln** eingeschaltet, sendet der nächste Lauf die Umfrage und wiederholt keine der übrigen Aktionen der Regel. Eine Karte, die bis dahin nicht mehr den Bedingungen entspricht, wird nicht befragt. Eine Regel, bei der **Einmal pro Karte handeln** ausgeschaltet ist, führt alle ihre Aktionen erneut aus, wie immer.

!!! warning "Eine Umfrageregel darf das Feld nicht ändern, das ihre Bedingungen lesen"
    Hat eine andere Aktion derselben Regel eine Karte bereits aus den eigenen Bedingungen der Regel herausgenommen (etwa indem sie das Feld füllte, von dem die Bedingung ein leeres Feld erwartet), und die Umfrage schlägt danach fehl, wird diese Karte **nicht** befragt. Sie können trotzdem von Hand eine Umfrage senden.

**Zurücknehmen** des Laufs im [Audit-Protokoll](audit-log.md) schließt die Umfrage und zieht die Anfragen zurück, die noch niemand beantwortet hat. Bereits gegebene Antworten bleiben erhalten. Bereits gesendete Benachrichtigungen werden nicht zurückgeholt.

### Ein anderes System aufrufen

**Ein anderes System aufrufen (Webhook)** sendet die Karte als HTTPS-`POST` mit einem JSON-Body an eine Adresse eines anderen Systems, zum Beispiel an ein Einkaufstool oder einen Chat-Kanal. Es ist ausgeschaltet, bis ein Administrator die **erlaubten Hosts** unter [Einstellungen](#einstellungen) einträgt.

![Automatisierungen: die Einstellungsseite mit den erlaubten Hosts und den Signiergeheimnissen](../assets/img/de/130_admin_automatisierungen_einstellungen.png)

Sie tragen die **Adresse** ein und, falls gewünscht, ein **Signiergeheimnis**.

**Wohin ein Aufruf gehen darf.**

- Nur an eine `https://`-Adresse, deren Host zu den erlaubten Hosts gehört. Die Liste enthält Hostnamen ohne Port: Wer einen Host erlaubt, erlaubt alle seine Ports.
- Nur an öffentliche Adressen. Ein Host, der auf eine private, Loopback- oder anderweitig interne Adresse auflöst, wird abgewiesen, damit eine Regel die Systeme neben Turbo EA nicht erreichen kann.
- Nur an einen Server, dessen Zertifikat von einer öffentlichen Zertifizierungsstelle ausgestellt wurde.
- Eine Weiterleitung wird nicht verfolgt, und das andere System hat 10 Sekunden für die Antwort. Jede Antwort mit einem 2xx-Status gilt als zugestellt; gelesen wird nur der Statuscode.
- Der Aufruf verlässt den Server direkt und ignoriert `HTTPS_PROXY`. Webhooks funktionieren daher nicht auf einem Server, der das Internet nur über einen Proxy erreichen kann.

**Was gesendet wird.**

```json
{
  "rule": {"id": "…", "name": "New provider, tell another system"},
  "trigger": "card.created",
  "card": {
    "id": "…", "type": "Provider", "subtype": null, "name": "Example Supplier",
    "description": "…", "status": "ACTIVE", "approval_status": "DRAFT",
    "lifecycle": {}, "attributes": {}, "data_quality": 40,
    "created_at": "…", "updated_at": "…"
  },
  "changes": null,
  "fire_key": "…",
  "timestamp": "2026-01-15T09:30:00+00:00"
}
```

- `card` enthält außerdem die Referenz und den Alias. Es werden nie Kosten- oder Lizenzwerte, Personen, die übergeordnete Karte oder andere Karten mitgesendet. Eine Regel zu Umfragen sendet stattdessen `survey`, mit den Werten, die ihre Bedingungen lesen können.
- `changes` listet die geänderten Felder mit altem und neuem Wert, wenn die Regel bei einer Aktualisierung startete, ohne Kosten- und Lizenzwerte; sonst ist es `null`.
- `trigger` ist, was die Regel gestartet hat; ein Zeitplanlauf, die nächtliche Prüfung und **Jetzt ausführen** senden `schedule`.
- `fire_key` benennt die Regel, die Karte und den Zeitpunkt des Treffers, sodass zwei Aufrufe denselben tragen können. Das andere System kann ihn nutzen, um einen bereits erhaltenen Aufruf zu erkennen.
- Ein Body über 200.000 Bytes enthält nur die ID und den Namen der Karte, ohne Änderungen.

**Signieren.** Mit einem Signiergeheimnis trägt der Aufruf den Header `X-Signature-256`: `sha256=` gefolgt vom HMAC-SHA256 des rohen Bodys, mit dem Geheimnis als Schlüssel. Das andere System prüft ihn so:

```python
import hashlib, hmac

def is_from_turbo_ea(secret: str, raw_body: bytes, header: str) -> bool:
    digest = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, header)
```

Eine Regel, deren Geheimnis gelöscht wurde, schlägt fehl, statt einen unsignierten Aufruf zu senden.

!!! warning "Ein fehlgeschlagener Aufruf wird nicht wiederholt"
    Schlägt der Aufruf fehl, zählt die Karte trotzdem als bearbeitet, die Aktivität nennt den Grund, und die Aktionen danach laufen nicht: Stellen Sie den Webhook **ans Ende**. Um ihn erneut zu senden, verwenden Sie **Erneut handeln lassen** oder **Jetzt ausführen** mit **Karten einschließen, auf die bereits reagiert wurde**.

**Wenn das andere System nicht antwortet.** Nach drei Aufrufen in Folge ohne Antwort wird der Host unabhängig vom Port fünf Minuten lang in Ruhe gelassen. Eine Änderung in dieser Zeit zählt als fehlgeschlagener Aufruf. Ein Lauf über viele Karten (ein Zeitplan, die nächtliche Prüfung, **Jetzt ausführen**) stoppt stattdessen, und die Karten, die er nicht erreicht hat, warten auf den nächsten Lauf; nach **Jetzt ausführen** mit **Karten einschließen, auf die bereits reagiert wurde** starten Sie ihn erneut. Ein Host, der zwar antwortet, aber langsam, wird nicht in Ruhe gelassen: Jede Karte kann bis zu 10 Sekunden dauern. Währenddessen warten die Regeln, die durch eine Änderung ausgelöst werden, ebenso wie die anderen geplanten Regeln.

**Ein Aufruf pro Karte.** Eine Regel, die auf Änderungen reagiert, macht für jede Karte einen Aufruf: Pausieren Sie sie vor einem großen Import.

!!! warning "Kein Passwort in die Adresse schreiben"
    Personen, die Regeln verwalten dürfen, sehen die ganze Adresse, und eine [Arbeitsbereichsübertragung](workspace-transfer.md) trägt sie in der Datei mit. Wer Regeln nur ansehen darf, sieht nur den Host. Um zu belegen, woher ein Aufruf stammt, verwenden Sie ein Signiergeheimnis. Die Aktivität zeigt bei einem fehlgeschlagenen Aufruf den Host und den Statuscode, nie den Text der Antwort.

### Weitere Optionen

- **Einmal pro Karte handeln** — Die Regel handelt einmal auf einer Karte und lässt sie danach in Ruhe, bis die Karte nicht mehr den Bedingungen entspricht. Passt sie später wieder, handelt die Regel erneut. Diese Option ist standardmäßig aktiv und verhindert, dass eine Regel bei jeder Bearbeitung einer Karte dieselbe Aufgabe erneut anlegt.
- **Jede Nacht erneut prüfen** — Für Regeln, die beim Anlegen oder Aktualisieren einer Karte starten: Jede Nacht um 03:00 UTC prüft die Regel zusätzlich alle Karten des Typs. Verwenden Sie dies für Bedingungen, die mit der Zeit und nicht durch eine Bearbeitung wahr werden, etwa *Lebensende in weniger als 90 Tagen*.
- **Beschreibung** — Eine Notiz für Ihre Kolleginnen und Kollegen, warum die Regel existiert.

## Regeln zu Umfragen

Eine Regel kann statt über Karten über die Umfragen selbst handeln: Wählen Sie unter **Betrifft** die Option **Umfragen**. Sie prüft jede **aktive** Umfrage, pro Lauf bis zu 200, die neueste zuerst, und wird typischerweise verwendet, um die Personen nachzuverfolgen, die noch nicht geantwortet haben.

**Wer eine solche Regel schreiben darf.** Eine Person braucht `automations.manage` und außerdem `surveys.manage` und muss jede Karte sehen können. Dasselbe wird benötigt, um eine solche Regel zu testen, einzuschalten und jetzt auszuführen sowie ihre Zeilen in der Aktivität zu sehen. Zum Ausschalten braucht es kein `surveys.manage`. Eine Kartenregel, die eine Umfrage sendet, braucht ebenfalls beide Berechtigungen, aber keine Sicht auf jede Karte.

Eine Regel über Umfragen unterscheidet sich von einer Kartenregel in diesen Punkten:

- Sie läuft nur **Nach Zeitplan**.
- Ihre Bedingungen lesen die Umfrage: den Zielkartentyp, die Tage seit dem Versand, die gesendeten Anfragen, die erhaltenen und fehlenden Antworten, die Abschlussquote in Prozent und die Zahl der befragten Personen.
- Seine Aktionen sind **Personen erinnern**, **Personen benachrichtigen**, **Ein anderes System aufrufen (Webhook)** und **Beenden**. Sie kann **Personen erinnern** nur einmal haben.
- **Einmal pro Karte handeln** und **Jede Nacht erneut prüfen** gelten nicht.
- **Personen benachrichtigen** nimmt nur benannte Benutzer und erreicht nur jene, die Umfragen verwalten können. Passen mehrere Umfragen, erhält jede Person eine Zusammenfassung.

### Personen erinnern

**Personen erinnern** nimmt einen Titel und eine Nachricht entgegen, die den Namen der Regel, die Zahl der wartenden Anfragen, die Namen der Umfragen und das heutige Datum verwenden können. Jede Person erhält **eine** Erinnerung für alle passenden Umfragen, die sie noch beantworten muss. Bei einer Anfrage öffnet sich das Antwortformular; bei mehreren öffnet sich **Meine Umfragen**.

Zwei Grenzen halten die Erinnerungen in Schach:

- **Mindestens warten (Tage)**: Wie viele Tage seit dem Versand der Umfrage oder seit der letzten Erinnerung vergangen sein müssen. Von 1 bis 365; standardmäßig 7.
- **Höchstens (je Person und Umfrage)**: von 1 bis 20; standardmäßig 3.

Beide werden je Person und Umfrage **über alle Regeln hinweg** gezählt, sodass zwei Regeln dieselbe Person innerhalb der Wartezeit nicht zweimal zur selben Umfrage erinnern können. Die Tage sind Kalendertage in UTC.

Erinnert wird nur zu Karten, die die Person öffnen kann, und nur bei aktivem Konto. Ein Lauf berücksichtigt höchstens 5.000 wartende Anfragen; der nächste Lauf arbeitet den Rest ab. Ein Testlauf zeigt, wie viele Personen erinnert würden, und sendet nichts.

Der Benachrichtigungstyp ist **Umfrage-Erinnerung** in den [Benachrichtigungseinstellungen](../guide/notifications.md#benachrichtigungseinstellungen) jeder Person; E-Mail ist standardmäßig aktiv.

## Vorlagen

Der Reiter **Vorlagen** bietet fertige Regeln, gegliedert nach Zweck: Governance, Lebenszyklus, Datenqualität und Umsetzung. **Diese Vorlage verwenden** legt die Regel pausiert an und öffnet sie im Editor, damit Sie sie vor dem Einschalten anpassen können. Die Texte ihrer Todos, Risiken und Benachrichtigungen sind in Ihrer Sprache verfasst.

Zwei Vorlagen unter Datenqualität betreffen Umfragen:

- **Quartalsweise Datenaktualisierung**: Am ersten Tag jedes Quartals wird eine Umfrage zu den Anwendungen gesendet, die nicht vollständig dokumentiert sind. Dies wiederholt sich jedes Quartal, solange diese Anwendungen so bleiben. Die Verwendung erfordert `surveys.manage`.
- **Wöchentliche Umfrage-Erinnerung**: Jeden Montag werden die Personen erinnert, die noch eine Antwort auf eine vor mindestens einer Woche gesendete Umfrage schulden, höchstens dreimal pro Umfrage. Die Verwendung erfordert `surveys.manage`.

Eine Vorlage ruft ein anderes System auf:

- **Neuer Anbieter, anderes System benachrichtigen**: Wenn ein Anbieter angelegt wird, wird seine Karte an ein anderes System gesendet, etwa ein Einkaufstool. Die Adresse ist ein Platzhalter: Tragen Sie Ihre eigene ein, auf einem erlaubten Host, bevor Sie die Regel einschalten.

![Automatisierungen: die Seite Vorlagen](../assets/img/de/127_admin_automatisierungen_vorlagen.png)

Eine Vorlage, die dieser Arbeitsbereich nicht ausführen kann, nennt, was fehlt, etwa einen Kartentyp, ein Feld oder eine Stakeholder-Rolle, die entfernt wurde.

## Testlauf

Der **Testlauf** zeigt, was die Regel *tun würde*, und schreibt nichts: zuerst die Summen (*würde 3 Karten aktualisieren, 2 Risiken erfassen*), dann Karte für Karte. Sie können eine Regel vor dem Speichern testen.

Bei Umfragen zeigt er außerdem, wie viele gesendet würden und an wie viele Personen zu wie vielen Karten, beziehungsweise wie viele Personen erinnert würden.

Ein von Ihnen gestarteter Testlauf umfasst nur die Karten, die Sie lesen dürfen. Eine Bedingung auf Beziehungen zählt nur die Beziehungen zu Karten, die Sie lesen dürfen. Er sendet keine Benachrichtigung, und er verzögert weder einen geplanten Lauf noch **Jetzt ausführen** derselben Regel.

## Eine Regel einschalten

Verwenden Sie den Schalter in der Liste oder **Einschalten** im Editor. Turbo EA bietet die Option **Zuerst testen** an; das ist für eine neue Regel die empfohlene Wahl.

Von da an läuft die Regel selbstständig: wenn ihr Ereignis eintritt oder zu ihrer geplanten Zeit. Wenn Sie sie ausschalten, wird sie wieder **Pausiert**; was sie bereits getan hat, wird nicht rückgängig gemacht.

## Jetzt ausführen

**Jetzt ausführen** lässt eine Regel sofort alle Karten ihres Typs prüfen. Die Regel muss eingeschaltet sein. Bevor sie startet, sagt Turbo EA, was sie tun wird, und bietet die Option **Karten einschließen, auf die sie bereits reagiert hat** an.

Jetzt ausführen umfasst jede Karte des Regeltyps und zählt jede Beziehung, wie ein geplanter Lauf oder ein durch ein Ereignis gestarteter Lauf. Deshalb können Sie es nicht verwenden, wenn Ihre Rolle manche Karten vor Ihnen verbirgt; ein Testlauf bleibt verfügbar.

## Erneut handeln lassen

**Erneut handeln lassen** (im Menü **⋮** der Regel) lässt die Regel vergessen, auf welche Karten sie bereits reagiert hat. Verwenden Sie es, nachdem Sie ändern, was eine Regel tut, wenn Sie die neue Version auf Karten anwenden möchten, die die alte bereits bearbeitet hat. Bei einer Regel, die eine Umfrage sendet, braucht es außerdem `surveys.manage`.

## Aktivität

Der Reiter **Aktivität** listet auf, was die Regeln getan haben: wann, welche Regel, welche Karte, was den Lauf ausgelöst hat, das Ergebnis und eine Zusammenfassung. Filtern Sie nach Regel, Ergebnis oder Karte; öffnen Sie eine Zeile für die Details jeder Aktion.

![Automatisierungen: die Seite Aktivität](../assets/img/de/126_admin_automatisierungen_aktivitaet.png)

Umfragen und Erinnerungen haben eigene Zeilen: *Umfrage an 8 Personen zu 12 Karten gesendet* (oder *Niemand zu befragen*) und *3 Personen zu 2 Umfragen erinnert* (oder *Niemand zu erinnern*). Konnte eine nicht gesendet werden, nennt die Zeile den Grund. Mit `surveys.manage` verlinkt eine Zeile zu einer Umfrage auf deren Ergebnisse. Die Zeilen einer Regel über Umfragen sehen nur Personen mit `surveys.manage`, die jede Karte lesen können.

Sie sehen nur die Läufe auf Karten, die Sie lesen dürfen. Ein fehlgeschlagener Lauf nennt den Grund, und seine Regel erscheint in der Regelliste unter **Braucht Aufmerksamkeit**. Eine Zusammenfassung erhält eine eigene Zeile (*Zusammenfassung an 3 Personen zu 12 Karten gesendet*); sie wird Personen angezeigt, die jede Karte lesen dürfen.

Die Aktivität behält die letzten 90 Tage. Ältere Zeilen werden gelöscht; die Änderungen selbst bleiben im **Verlauf** jeder Karte erhalten.

Eine Karte, auf die Regeln reagiert haben, zeigt in ihrem Kopfbereich einen Chip, etwa **3 Automatisierungsläufe**, eingefärbt nach dem letzten Ergebnis. Er öffnet die Aktivität, gefiltert auf diese Karte.

### Rückgängig machen, was eine Regel getan hat

Alles, was ein Lauf geändert hat, ist als ein Eintrag im [Audit-Protokoll](audit-log.md) zusammengefasst und nach der Regel benannt. Jede Zeile in der Aktivität verlinkt darauf. **Zurücknehmen** bei diesem Eintrag macht die Änderungen des Laufs an Karten, Beziehungen, Schlagwörtern, Stakeholdern, Risiken, Entscheidungen und noch offenen Aufgaben rückgängig.

Im Reiter **Verlauf** einer Karte wird eine Änderung, die eine Regel vorgenommen hat, als **Automatisierung: _Name der Regel_** angezeigt.

## Was Regeln startet und was nicht

Eine Regel reagiert auf eine Änderung, egal wer sie vornimmt: eine Person in der App, ein Excel-Import, ein Katalogimport, die ServiceNow-Synchronisierung, ein KI-Assistent über den MCP-Server oder ein Programm über die API. Auch ein Arbeitsbereich-Import und eine Plattformmigration zählen: Jede Karte, die sie anlegen, startet die Regeln, die auf eine angelegte Karte reagieren. Pausieren Sie diese Regeln deshalb zuerst, wenn sie nicht auf importierte Karten reagieren sollen.

Die **eigenen Änderungen einer Regel starten keine Regeln** — weder sie selbst noch eine andere Regel. Dadurch wird verhindert, dass Regeln einander in einer Schleife auslösen. Wenn zwei Dinge geschehen sollen, setzen Sie beide Aktionen in eine Regel.

## Was die Änderung einer Regel auslöst

Eine Änderung durch eine Regel ist eine normale Änderung an der Karte:

- berechnete Felder, die davon abhängen, werden neu berechnet
- der Wert der Datenqualität wird aktualisiert
- die Personen, die der Karte folgen, werden benachrichtigt, wie bei jeder anderen Änderung
- eine Karte, die jemand geöffnet hat, wird aktualisiert und zeigt an, dass die Änderung durch eine Automatisierung erfolgte
- eine genehmigte Karte wird **Fehlerhaft**, wie nach jeder Bearbeitung

## Was eine Regel nicht kann

- **Eine Organisationskarte ändern.** Organisationskarten können nur von einer Administratorin oder einem Administrator geändert werden, und eine Regel ist keine Person. Der Editor warnt Sie, wenn Sie Organisation als Kartentyp wählen; ein Lauf auf einer solchen Karte wird als fehlgeschlagen erfasst.
- **Ein Datum setzen, das die Projektzeitleiste verwaltet.** Initiativdaten, die der Zeitleiste des PPM zugeordnet sind, werden nur über den Projektplan geändert.
- **Eine Entscheidung unterzeichnen, ersetzen oder widerrufen.** Eine Regel erstellt nur Entwürfe.
- **Eine Umfrage schließen oder ihre Antworten übernehmen.** Eine Regel sendet nur Umfragen und Erinnerungen.
- **Eine Benachrichtigung zurückholen.** Das Zurücksetzen eines Laufs nimmt bereits versandte Benachrichtigungen nicht zurück.
- **Einen Aufruf an ein anderes System zurückholen.** Das Rückgängigmachen eines Laufs informiert das andere System nicht; was es mit dem Aufruf gemacht hat, bleibt bestehen.

## Einstellungen

Der Reiter **Einstellungen** (benötigt `automations.manage`):

| Einstellung | Bedeutung | Standard |
|-------------|-----------|----------|
| **Ersatzperson** | Wer eine Aufgabe, eine Benachrichtigung, eine Rolle oder die Verantwortung für ein Risiko erhält, wenn die Regel auf niemanden zeigt. Da diese Person Rollen erhalten kann, braucht eine Änderung auch `automations.grant_roles` | Keine |
| **Karten pro geplanter Prüfung** | Ein geplanter Lauf liest höchstens so viele Karten eines Typs, bevor er anhält (100 bis 20.000) | 2.000 |
| **Benachrichtigungen bündeln für (Minuten)** | Minuten, in denen spätere Benachrichtigungen derselben Regel an dieselbe Person zurückgehalten und als eine Zusammenfassung gesendet werden (0 bis 1.440). Bei 0 wird jede sofort gesendet | 15 |
| **Erlaubte Hosts** | Die Hosts, die ein Webhook aufrufen kann, auf jedem Port, bis zu 50. Schreiben Sie jeden Namen ohne Schema, Port oder Pfad. Eine leere Liste hält Webhooks ausgeschaltet | Leer |

Darunter stehen die **Signiergeheimnisse**: bis zu 20 benannte Geheimnisse, mit denen eine Regel ihre Webhook-Aufrufe signieren kann. Ein Name besteht aus Kleinbuchstaben, Ziffern, Bindestrichen und Unterstrichen; ein Geheimnis hat 16 bis 500 Zeichen und wird nach dem Speichern nie wieder angezeigt. Ein Geheimnis unter einem vorhandenen Namen zu speichern, ersetzt es. Wird ein Geheimnis gelöscht, schlagen die Regeln fehl, die damit signieren. Das Hinzufügen, Ersetzen und Löschen eines Geheimnisses wird im [Sicherheits- & Admin-Protokoll](audit-log.md) ohne seinen Wert erfasst.

Die Einstellungen, die erlaubten Hosts und die Signiergeheimnisse gehören zu dieser Instanz: Eine [Arbeitsbereichsübertragung](workspace-transfer.md) übernimmt sie nicht. Sie übernimmt aber die Regeln, die pausiert ankommen.

## Gut zu wissen

- **Ereignisse können verpasst werden.** Eine Regel reagiert innerhalb weniger Sekunden auf eine Änderung, aber wenn der Server genau in diesem Moment neu startet, geht das Ereignis verloren. Schalten Sie **Jede Nacht erneut prüfen** für Regeln ein, die keine Karte verpassen dürfen.
- **Ein Backend-Prozess.** Automatisierungen halten ihre Warteschlange von Ereignissen und ihre laufenden Aufträge im Speicher des Backends. Sie sind für eine Bereitstellung mit einem einzigen Backend-Prozess ausgelegt, wie die übrigen Live-Funktionen von Turbo EA.
- **Ein langer Testlauf oder Jetzt ausführen wird nach einem Neustart vergessen.** Die Seite meldet dann, dass der Lauf verloren wurde; es bleibt nichts halb erledigt zurück, das ein neuer Lauf nicht aufgreifen würde.
- **Aus Demodaten angelegte Regeln sind pausiert.** Eine Demoinstanz enthält einige Beispielregeln; keine davon handelt, bis Sie sie einschalten.
