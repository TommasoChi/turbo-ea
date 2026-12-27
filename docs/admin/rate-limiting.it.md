# Limiti delle richieste al backend

Turbo EA limita alcune richieste API per IP. Mantieni `RATELIMIT_ENABLED=true` finché una regola esterna non protegge tutti i percorsi verso il backend. Il parametro agisce su tutte le quote SlowAPI integrate insieme, senza eccezioni per IP né modalità per utente.

## Dove si contano le richieste

```text
Browser  -> edge Nginx -> backend API -> SlowAPI on selected routes
MCP user -> edge Nginx -> MCP server -> backend API -> same route checks
```

Il server MCP di norma contatta il backend direttamente. Un gateway API davanti a Nginx può quindi non vedere il secondo passaggio. Anche una service mesh richiede una regola esplicita per sostituire i controlli.

Ogni processo backend conserva contatori propri in memoria per chiave del client e percorso effettivo, senza stringa di query. Un altro ID risorsa nel percorso può avere un contatore separato. Metodi con lo stesso limite sullo stesso percorso possono condividerlo. La prima richiesta conteggiata apre una finestra di un minuto. Il riavvio azzera i contatori. Worker e repliche hanno quote distinte.

### Quale IP conta?

- Di norma conta il nodo direttamente connesso. Con `TRUST_PROXY_HEADERS=true` e un indirizzo valido e diverso in `X-Real-IP` la chiave combina i due indirizzi.
- Nginx incluso sovrascrive `X-Real-IP`. Con un altro proxy a monte indica in `NGINX_TRUSTED_PROXIES` solo indirizzi o intervalli CIDR di proxy fidati. Controlla gli IP dei client nel [registro di audit](audit-log.md).
- Mantieni il backend privato. Se i client possono raggiungerlo direttamente imposta `TRUST_PROXY_HEADERS=false` per impedire che scelgano l’indirizzo inoltrato per il conteggio.

Due dipendenti dietro lo stesso NAT possono condividere dieci richieste di accesso al minuto. Dopo sei richieste di uno e quattro dell’altro tramite lo stesso proxy e processo backend, la successiva nella finestra riceve HTTP 429. Contano anche le richieste riuscite. Le chiamate MCP dirette possono condividere allo stesso modo l’IP del server MCP.

## Quote integrate

Le altre operazioni non ereditano automaticamente una quota predefinita.

| Area | Richieste al minuto |
|---|---|
| Autenticazione | 5 ciascuna per registrazione, password dimenticata e reimpostazione. 10 per l’accesso. 20 per il callback SSO. |
| Diagrammi e portali pubblici | 20 per ogni callback SSO. Nel portale, 240 letture per le schede, 60 per il portafoglio o la mappa dei processi e 120 per un flusso di processo. |
| Sessioni MCP | 120 creazioni, 600 rinnovi e 60 revoche. Solo per le operazioni di sessione. |
| Automazioni | 60 per modifiche alle regole, rimozione delle sospensioni e utilizzo dei modelli. 30 per esecuzioni, prove, impostazioni e modifiche ai segreti dei webhook. |
| Lingue personalizzate | 30 per il catalogo, 10 per installazione o traduzione e 600 per il pacchetto. |
| Estensioni | 30 per il catalogo della community e 10 per ciascun percorso di installazione. |
| Sondaggi | 60 per le risposte e per ciascuna anteprima di costi o licenze. |

Esaurita la quota il backend restituisce HTTP 429. Attendi la nuova finestra senza fare affidamento sull’intestazione `Retry-After`. Prima di cambiare il limite verifica se la risposta arriva dal backend o da un proxy esterno.

## Esempi di configurazione

### Docker Compose

Per un’installazione autonoma mantieni il valore predefinito nel file `.env` della distribuzione.

```dotenv
RATELIMIT_ENABLED=true
```

Verificata la copertura esterna, imposta `RATELIMIT_ENABLED=false` per delegare il controllo e ricrea il backend con il nuovo ambiente. In un checkout di sviluppo temporaneo esegui `python dev/compose.py up` dalla relativa cartella. Il semplice riavvio del container non applica le modifiche all’ambiente Compose.

### Helm

Per delegare a un gateway o a una service mesh già configurati usa un booleano nel file dei valori di [Kubernetes](kubernetes.md).

```yaml
backend:
  rateLimitEnabled: false
```

Rimuovi le voci `RATELIMIT_ENABLED` duplicate da `backend.extraEnv`. Applica i valori al prossimo aggiornamento Helm. Puoi usare anche `--set backend.rateLimitEnabled=false`.

## Verifica e ripristino

1. In un ambiente isolato controlla che gli indirizzi dei client siano distinti come previsto ed elenca chi evita il proxy perimetrale.
2. Con i limiti integrati attivi verifica la regola esterna dal browser e nelle chiamate dirette tra servizi. Includi accesso, recupero password e sessioni MCP. Usa account di prova e controlla nei log l’origine di HTTP 429.
3. Disattiva le quote del backend solo dopo il superamento dei controlli. Verifica che il controllo esterno resti efficace. Se un percorso è scoperto ripristina `true` e ricrea o ridistribuisci il backend.

Restano attivi il blocco degli account dopo accessi falliti e il limite separato per i lotti di scritture delle estensioni (`EXTENSION_MAX_BATCHES_PER_MINUTE`). Il contratto OpenAPI pubblicato riporta le possibili risposte HTTP 429 in entrambe le configurazioni.
