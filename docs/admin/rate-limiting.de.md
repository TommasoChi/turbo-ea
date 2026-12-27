# Anfragelimits im Backend

Turbo EA begrenzt bestimmte API-Anfragen pro IP. Behalten Sie `RATELIMIT_ENABLED=true`, bis eine externe Regel alle Zugänge zum Backend schützt. Der Schalter betrifft alle integrierten SlowAPI-Kontingente gemeinsam, ohne IP-Ausnahmen oder Benutzerkontingente.

## Wo Anfragen gezählt werden

```text
Browser  -> edge Nginx -> backend API -> SlowAPI on selected routes
MCP user -> edge Nginx -> MCP server -> backend API -> same route checks
```

Der MCP-Server ruft das Backend meist direkt auf. Ein API-Gateway vor Nginx kann diesen zweiten Schritt übersehen. Auch ein Service Mesh benötigt eine explizite Regel, um die Prüfung zu übernehmen.

Jeder Backend-Prozess zählt im Speicher nach Clientschlüssel und tatsächlichem Pfad ohne Query-String. Eine andere Ressourcen-ID im Pfad kann einen eigenen Zähler erhalten. Methoden mit gleichem Limit und Pfad können einen Zähler teilen. Die erste gezählte Anfrage startet ein Minutenfenster. Ein Neustart löscht die Zähler. Worker und Replikate haben getrennte Kontingente.

### Welche IP zählt?

- Standardmäßig zählt die direkte Gegenstelle. Bei `TRUST_PROXY_HEADERS=true` und einer gültigen abweichenden Adresse in `X-Real-IP` kombiniert der Schlüssel beide Adressen.
- Das mitgelieferte Nginx überschreibt `X-Real-IP`. Bei vorgeschaltetem Proxy nur Adressen oder CIDR-Bereiche vertrauenswürdiger Proxys in `NGINX_TRUSTED_PROXIES` eintragen. Prüfen Sie die Client-Adressen im [Audit-Log](audit-log.md).
- Halten Sie das Backend privat. Bei direktem Zugriff verhindert `TRUST_PROXY_HEADERS=false`, dass Clients die weitergeleitete Zähladresse wählen.

Zwei Beschäftigte hinter demselben Büro-NAT können zehn Anmeldeanfragen pro Minute teilen. Nach sechs und vier Anfragen über denselben Proxy und Backend-Prozess erhält die nächste im Fenster HTTP 429. Erfolge zählen mit. Direkte MCP-Aufrufe können ebenso die MCP-Serveradresse teilen.

## Integrierte Kontingente

Andere Vorgänge erhalten nicht automatisch ein Standardlimit.

| Bereich | Anfragen pro Minute |
|---|---|
| Authentifizierung | Je 5 für Registrierung, Passwort vergessen und Zurücksetzen. 10 für Anmeldung. 20 für den SSO-Callback. |
| Öffentliche Diagramme und Portale | 20 je SSO-Callback. Im Portal 240 Lesezugriffe auf Karten, 60 für Portfolio oder Prozesslandkarte und 120 für einen Prozessfluss. |
| MCP-Sitzungen | 120 zum Erstellen, 600 zum Erneuern, 60 zum Widerrufen. Nur Sitzungsvorgänge. |
| Automatisierungen | 60 für Regeländerungen, Aufheben von Sperren und Vorlagen. 30 für Ausführungen, Testläufe, Einstellungen und Änderungen von Webhook-Geheimnissen. |
| Eigene Sprachen | 30 für den Katalog, 10 für Installation oder Übersetzung und 600 für das Paket. |
| Erweiterungen | 30 für den Community-Katalog und 10 pro Installationsroute. |
| Umfragen | 60 für Antworten und jede Kosten- oder Lizenzvorschau. |

Bei ausgeschöpftem Kontingent liefert das Backend HTTP 429. Warten Sie auf das nächste Fenster, ohne sich auf den Header `Retry-After` zu verlassen. Prüfen Sie vor Limitänderungen, ob die Antwort vom Backend oder einem externen Proxy stammt.

## Konfigurationsbeispiele

### Docker Compose

Behalten Sie bei eigenständiger Installation den Standardwert in der `.env` der Bereitstellung.

```dotenv
RATELIMIT_ENABLED=true
```

Prüfen Sie die externe Abdeckung, setzen Sie zum Delegieren `RATELIMIT_ENABLED=false` und erstellen Sie das Backend mit der neuen Umgebung neu. In einem temporären Entwicklungs-Checkout führen Sie dort `python dev/compose.py up` aus. Ein Containerneustart übernimmt die geänderte Compose-Umgebung nicht.

### Helm

Verwenden Sie für ein konfiguriertes Gateway oder Service Mesh einen booleschen Wert in der Wertedatei für [Kubernetes](kubernetes.md).

```yaml
backend:
  rateLimitEnabled: false
```

Entfernen Sie doppelte `RATELIMIT_ENABLED`-Einträge aus `backend.extraEnv`. Wenden Sie die Werte beim nächsten Helm-Upgrade an. Gleichwertig ist `--set backend.rateLimitEnabled=false`.

## Änderung prüfen und zurücknehmen

1. Prüfen Sie isoliert, ob unterschiedliche Client-Adressen korrekt erscheinen, und erfassen Sie Clients, die den Randproxy umgehen.
2. Prüfen Sie bei aktiven internen Limits die externe Regel für Browser und direkte Dienstaufrufe einschließlich Anmeldung, Passwortwiederherstellung und MCP-Sitzungen. Nutzen Sie Testkonten und prüfen Sie die Quelle von HTTP 429 in den Protokollen.
3. Deaktivieren Sie die Backend-Limits erst nach erfolgreicher Prüfung. Kontrollieren Sie die externe Durchsetzung erneut. Bei Lücken stellen Sie `true` wieder her und erstellen oder verteilen das Backend neu.

Kontosperren nach Fehlanmeldungen und das separate Limit für Schreibstapel der Erweiterungen (`EXTENSION_MAX_BATCHES_PER_MINUTE`) bleiben aktiv. Der veröffentlichte OpenAPI-Vertrag führt in beiden Konfigurationen mögliche HTTP-429-Antworten auf.
