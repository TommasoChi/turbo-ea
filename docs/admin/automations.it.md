# Automazioni

**Automazioni** (**Amministrazione > Automazioni**) permette a un amministratore di scrivere **regole** che mantengono l'inventario in ordine senza che nessuno debba ricordarsene: *quando* accade qualcosa a una scheda, *se* la scheda presenta determinate caratteristiche, *allora* si fa qualcosa al riguardo.

![Automazioni: l'elenco delle regole](../assets/img/it/124_admin_automazioni.png)

## Che cos'è una regola

Una regola riguarda un tipo di schede oppure [i sondaggi](#regole-sui-sondaggi), e ha tre parti:

| Parte | Domanda a cui risponde | Esempio |
|-------|------------------------|---------|
| **Quando** | Che cosa avvia la regola? | Un'applicazione viene aggiornata |
| **Se** | Quali scheda riguarda? | Nessuno è Technical Owner |
| **Allora** | Che cosa deve succedere? | Registrare un rischio e creare un to-do |

La pagina mostra ogni regola come una frase in parole semplici, così puoi capire che cosa fa senza aprirla.

Esempi di che cosa si usano le regole:

- Creare un to-do per la persona che ha creato un'applicazione senza business capability
- Registrare un rischio per un'applicazione attiva che non ha un Technical Owner
- Redigere una decisione quando un'applicazione entra nella fase di dismissione
- Etichettare ogni scheda che non viene rivista da un anno
- Sottoporre a sondaggio i responsabili delle applicazioni business-critical con una bassa qualità dei dati
- Sollecitare le persone che non hanno risposto a un sondaggio

## Chi può fare cosa

Tre permessi, impostati in **Amministrazione > Utenti e ruoli**:

| Permesso | Che cosa consente |
|----------|-------------------|
| `automations.view` | Vedere le regole e la pagina **Attività** |
| `automations.manage` | Creare, modificare, testare, attivare, eseguire ed eliminare regole; modificare le impostazioni |
| `automations.grant_roles` | Scrivere regole che assegnano o rimuovono un ruolo di stakeholder, dando alle persone i permessi sulle schede di quel ruolo (accesso ai costi incluso) |

Per impostazione predefinita solo il ruolo **Amministrazione** possiede questi permessi.

!!! warning "Una regola può modificare qualsiasi scheda a cui si applica"
    Una regola agisce con l'autorità del sistema, non con quella della persona che l'ha scritta. Chi possiede `automations.manage` può quindi scrivere una regola che modifica scheda che può solo leggere. Concedi questo permesso solo a persone di cui ti fidi per l'intero inventario. `automations.grant_roles` è separato, perché un ruolo di stakeholder concede alla persona che lo riceve dei permessi sulla scheda.

Due limiti si applicano a una persona che possiede `automations.manage` ma non vede tutto:

- **Scheda nascoste.** Se il tuo ruolo nasconde alcune schede, puoi leggere le regole, testarle (tranne [le regole sui sondaggi](#regole-sui-sondaggi)), disattivarle ed eliminarle, ma non puoi salvare una regola, attivarne una, eseguirne una ora, farne agire di nuovo una o modificare le impostazioni: una regola si applica a ogni scheda del suo tipo, comprese quelle che non puoi vedere.
- **Costi.** Una condizione su un campo di costo richiede il permesso di vedere i costi. Un'azione che scrive un campo di costo richiede anche il permesso di modificare i costi. Senza questi permessi puoi leggere una regola del genere, disattivarla o eliminarla, ma non puoi salvarla, testarla, attivarla o eseguirla.

Una regola continua a funzionare quando il suo autore perde il permesso o lascia l'azienda: il permesso decide chi può scrivere regole, non se una regola salvata viene eseguita. Lo stesso vale quando in seguito nascondi scheda a un ruolo: le regole salvate in precedenza dai suoi membri restano attive e continuano a girare su ogni scheda. Rivedi quelle regole quando limiti un ruolo.

Una regola può indicare una scheda specifica, per esempio il padre sotto cui spostare una scheda. Quando apri una regola che indica una scheda che non ti è consentito leggere, l'editor mostra **Una scheda che non puoi vedere** al suo posto, senza il nome della scheda. Puoi lasciarla così o sostituirla con una scheda che puoi leggere.

Una regola che nomina una card o una persona eliminate nel frattempo lo segnala nell'elenco delle cose da correggere e non può essere attivata finché non la sostituite. Una card archiviata e una persona disattivata continuano a risultare presenti.

La creazione, la modifica, l'attivazione o disattivazione e l'eliminazione di una regola sono registrate nel [registro di sicurezza e amministrazione](audit-log.md). La voce di una modifica indica chi ha cambiato quale regola e quale parte di essa: il trigger, una condizione, un'azione, l'ordine delle azioni o un'opzione. Non elenca i valori precedenti e quelli nuovi.

## Creare una regola

1. Apri **Amministrazione > Automazioni** e fai clic su **Nuova regola**
2. Assegna un nome alla regola
3. Compila i tre passaggi: **Quando**, **Se**, **Allora**
4. Fai clic su **Salva**

Una nuova regola viene salvata **In pausa**. Non fa nulla finché non la attivi.

![Automazioni: una regola aperta nell'editor](../assets/img/it/125_admin_automazioni_editor.png)

Accanto ai passaggi, **In parole semplici** mostra la frase in cui la regola si traduce e un elenco delle cose ancora da sistemare. Fai clic su una voce dell'elenco per saltare al suo campo. Una regola con qualcosa da sistemare può essere salvata, ma non attivata.

### 1 · Quando

Sotto **Riguarda**, scegli un tipo di schede oppure **Sondaggi** (vedi [Regole sui sondaggi](#regole-sui-sondaggi)). Poi scegli che cosa avvia la regola:

| Si avvia | Significato |
|----------|-------------|
| **Alla creazione** | Viene creata una scheda di questo tipo |
| **All'aggiornamento** | Una scheda di questo tipo viene modificata. Puoi restringere la regola a una modifica di campi specifici |
| **All'archiviazione** | Una scheda di questo tipo viene archiviata |
| **Al ripristino** | Una scheda archiviata di questo tipo viene ripristinata |
| **Quando una relazione viene aggiunta** | Una relazione del tipo scelto viene aggiunta a una scheda di questo tipo |
| **Quando una relazione viene rimossa** | Una relazione del tipo scelto viene rimossa da una scheda di questo tipo |
| **Quando un todo viene completato** | Un to-do collegato a una scheda di questo tipo viene segnato come fatto |
| **Secondo una pianificazione** | A orari fissi: ogni ora, giorno, settimana, mese o trimestre |

Per una pianificazione scegli con quale frequenza e a che ora, e l'editor mostra la prossima esecuzione nel tuo fuso orario e in UTC. **Avanzate** mostra l'espressione a cinque campi sottostante, per i casi che il modulo non copre. Le pianificazioni vengono eseguite in UTC.

Se cambi il tipo di schede, le condizioni e le azioni vengono cancellate, perché dipendono dai campi del tipo. L'editor lo chiede prima di farlo.

### 2 · Se

Le condizioni determinano quali scheda riguarda la regola. Una regola senza condizioni riguarda ogni scheda del tipo.

- Ogni condizione confronta una caratteristica della scheda con un valore: un campo, il ciclo di vita, il sottotipo, lo stato di approvazione, la qualità dei dati, un ruolo di stakeholder (*non ha nessuno*, *ha qualcuno*), una relazione (*non ne ha*, *ne ha almeno una*), le etichette, la data di fine vita o da quanto tempo la scheda è stata modificata.
- Le condizioni si combinano con **Tutte queste** oppure **Una qualsiasi di queste**.
- **Aggiungi gruppo** annida un secondo insieme di condizioni dentro il primo, per esempio *tutte queste: lo stato è Approvato, e una qualsiasi di queste: A o B*. I gruppi possono essere annidati al massimo su un livello.

### 3 · Allora

Le azioni vengono eseguite nell'ordine mostrato; usa le frecce per riordinarle. Una regola può avere fino a 25 azioni.

| Azione | Che cosa fa |
|--------|-------------|
| **Imposta un campo** | Scrive un valore in uno dei campi della scheda |
| **Svuota un campo** | Svuota un campo |
| **Imposta una data del ciclo di vita** | Imposta la data di una fase del ciclo di vita |
| **Imposta il sottotipo** | Modifica il sottotipo della scheda |
| **Imposta la scheda padre** | Sposta la scheda sotto un'altra scheda |
| **Imposta il nome** | Rinomina la scheda |
| **Aggiorna la descrizione** | Sostituisce la descrizione |
| **Modifica i tag** | Aggiunge o rimuove etichette |
| **Crea una scheda collegata** | Crea una nuova scheda e la collega a questa |
| **Aggiungi una relazione** | Collega la scheda a una scheda esistente |
| **Archivia la scheda** | Archivia la scheda |
| **Assegna una persona** | Assegna a una persona un ruolo sulla scheda (richiede `automations.grant_roles`) |
| **Rimuovi una persona** | Toglie un ruolo a una persona (richiede `automations.grant_roles`) |
| **Crea un todo** | Crea un to-do collegato alla scheda, per una persona che indichi o per chiunque ricopra un ruolo |
| **Segnala un rischio** | Crea un rischio nel Risk Register, collegato alla scheda |
| **Aggiorna un rischio** | Modifica il rischio che questa regola aveva registrato in precedenza per la stessa scheda |
| **Redigi una decisione** | Crea una decisione architetturale come bozza. Una regola non firma mai una decisione |
| **Notifica alle persone** | Invia una notifica alle persone che scegli (vedi [Notifica alle persone](#notifica-alle-persone)) |
| **Invia un sondaggio** | Chiede ai titolari dei ruoli di stakeholder di verificare i campi delle schede che corrispondono (vedi [Invia un sondaggio](#invia-un-sondaggio)). Solo per una regola che viene eseguita secondo una pianificazione |
| **Sollecita le persone** | Sollecita le persone che non hanno risposto a un sondaggio (vedi [Regole sui sondaggi](#regole-sui-sondaggi)). Solo per una regola sui sondaggi |
| **Chiamare un altro sistema (webhook)** | Invia la card a un indirizzo di un altro sistema tramite HTTPS (vedi [Chiamare un altro sistema](#chiamare-un-altro-sistema)) |
| **Fermati** | Termina qui la regola per questa scheda |

Testi come il titolo di un to-do possono contenere segnaposto come `{{card.name}}`, che vengono sostituiti con i valori della scheda quando la regola agisce. Un segnaposto per un campo di costo resta vuoto, perché il testo può essere letto da persone che non possono vedere i costi.

Quando un'azione richiede una persona, puoi indicare un utente oppure qualcuno che la scheda già conosce: chi ha creato la scheda, chi l'ha modificata per ultimo, o i titolari di un ruolo di stakeholder. Se risulta che non c'è nessuno, la **Persona di riserva** delle impostazioni prende il suo posto.

### Notifica alle persone

**Notifica alle persone** riceve uno o più destinatari, un titolo e un messaggio. Un destinatario può essere un utente che indichi oppure qualcuno che la scheda già conosce, come i titolari di un ruolo di stakeholder.

![Automazioni: l'azione Notifica alle persone](../assets/img/it/128_admin_automazioni_notifica.png)

Una regola non sommerge nessuno di notifiche:

- Quando una regola viene eseguita su molte scheda in una volta (una pianificazione, il controllo notturno, **Esegui ora**), ogni persona riceve **una** notifica che elenca le schede.
- Quando una regola reagisce alle modifiche man mano che avvengono, la prima notifica viene inviata subito. Ciò che arriva nei minuti successivi viene trattenuto e inviato insieme come un unico **riepilogo**. La durata è impostata dall'opzione **Raggruppa le notifiche per (minuti)**. Un'importazione che modifica 300 scheda invia quindi prima una notifica e poi un riepilogo per ogni periodo, mai 300.

Un riepilogo apre i suoi dettagli nell'app: la regola e un chip per ogni scheda. Per esso viene usato il **Titolo del riepilogo** dell'azione; può contenere `{{rule.name}}`, `{{count}}` e `{{cards}}`.

Una persona viene informata solo delle schede che può leggere: una scheda che non può leggere viene esclusa dal riepilogo, e una notifica riguardante solo tali scheda non viene inviata. Un riepilogo già consegnato lascia l'elenco di quella persona quando in seguito una delle sue scheda viene eliminata o nascosta. Una notifica non nomina mai un'altra scheda, quindi qui non vengono offerti i segnaposto per le due estremità di una relazione. Ogni persona decide, nelle sue [preferenze di notifica](../guide/notifications.md#preferenze-di-notifica), se l'**Avviso di automazione** raggiunge la campanella, la sua casella di posta o nessuna delle due; l'e-mail è disattivata per impostazione predefinita.

### Invia un sondaggio

**Invia un sondaggio** fa sì che una regola invii un [sondaggio](surveys.md) sulle schede che corrispondono, per esempio ogni trimestre sulle applicazioni che non sono completamente documentate. Viene proposta solo a una regola che viene eseguita **Secondo una pianificazione**, e una regola può averla una sola volta. Una regola così può essere eseguita al massimo una volta al giorno.

![Automazioni: l'azione Invia un sondaggio](../assets/img/it/129_admin_automazioni_sondaggio.png)

Compili:

- **Nome del sondaggio**, **Messaggio** e **Descrizione**. Possono usare il nome della regola e la data di oggi, ma nessun valore di schede né conteggi, perché lo stesso testo arriva a tutti.
- **Ruoli da consultare**: i ruoli di stakeholder i cui titolari vengono interpellati.
- **Campi da verificare**: fino a 20 campi del tipo di schede, ciascuno impostato su **Conferma** o **Aggiorna**. I campi di costo non vengono proposti.

Un'esecuzione invia **un solo** sondaggio per tutte le sue scheda, fino a 500. Ogni persona viene interpellata solo sulle schede che può aprire, e solo se il suo account è attivo e non è scaduto. Ogni persona riceve una sola notifica, indipendentemente da quante scheda la riguardano. Una scheda per cui non c'è nessuno da interpellare viene esclusa. Quando non si può interpellare nessuno per nessuna delle schede che corrispondono, non viene inviato alcun sondaggio; con **Agisci una volta per scheda** quelle schede risultano gestite e non vengono interpellate in seguito, finché non smettono di corrispondere alle condizioni o non usi **Consenti di agire di nuovo**.

Il sondaggio è un normale sondaggio senza autore: segui le risposte, le applichi e lo chiudi in **Amministrazione > Sondaggi**. Una regola non chiude mai un sondaggio e non applica mai una risposta.

**Più di 500 scheda.** Le scheda oltre le prime 500 non vengono toccate: nessuna azione della regola viene eseguita su di esse, e attendono l'esecuzione successiva. Una regola con **Agisci una volta per scheda** disattivato incontra ogni volta le stesse prime 500, quindi restringi le sue condizioni.

**Quando il sondaggio non può essere inviato.** L'attività indica il motivo. Con **Agisci una volta per scheda** attivo, l'esecuzione successiva invia il sondaggio e non ripete nessuna delle altre azioni della regola. Una scheda che nel frattempo non corrisponde più alle condizioni non viene interpellata. Una regola con **Agisci una volta per scheda** disattivato esegue di nuovo tutte le sue azioni, come sempre.

!!! warning "Non lasciare che una regola sondaggio modifichi il campo che leggono le sue condizioni"
    Se un'altra azione della stessa regola ha già fatto uscire una scheda dalle condizioni della regola (per esempio riempiendo il campo che la condizione si aspetta vuoto) e il sondaggio poi non viene inviato, quella scheda **non** viene interpellata. Puoi comunque inviare un sondaggio a mano.

**Annulla** l'esecuzione nel [registro di audit](audit-log.md) chiude il sondaggio e ritira le richieste a cui nessuno ha ancora risposto. Le risposte già date vengono mantenute. Le notifiche già inviate non vengono richiamate.

### Chiamare un altro sistema

**Chiamare un altro sistema (webhook)** invia la card a un indirizzo di un altro sistema, per esempio uno strumento per gli acquisti o un canale di chat, come `POST` HTTPS con un corpo JSON. È disattivato finché un amministratore non elenca gli **host consentiti** in [Impostazioni](#impostazioni).

![Automazioni: la pagina Impostazioni con gli host consentiti e i segreti di firma](../assets/img/it/130_admin_automazioni_impostazioni.png)

Compili l'**Indirizzo** e, se lo desidera, un **Segreto di firma**.

**Dove può andare una chiamata.**

- Solo verso un indirizzo `https://` il cui host è tra gli host consentiti. L'elenco contiene nomi di host senza porta: consentire un host consente tutte le sue porte.
- Solo verso indirizzi pubblici. Un host che si risolve in un indirizzo privato, di loopback o interno viene rifiutato, così una regola non può raggiungere i sistemi accanto a Turbo EA.
- Solo verso un server il cui certificato è emesso da un'autorità di certificazione pubblica.
- Un reindirizzamento non viene seguito, e l'altro sistema ha 10 secondi per rispondere. Qualsiasi risposta con stato 2xx conta come consegnata; viene letto solo il codice di stato.
- La chiamata esce dal server direttamente e ignora `HTTPS_PROXY`. I webhook quindi non funzionano su un server che può raggiungere Internet solo tramite un proxy.

**Che cosa viene inviato.**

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

- `card` contiene anche il riferimento e l'alias. Non contiene mai valori di costo o di licenza, persone, il padre né altre card. Una regola sui sondaggi invia invece `survey`, con i valori che le sue condizioni possono leggere.
- `changes` elenca i campi modificati con il valore precedente e quello nuovo quando la regola è partita da un aggiornamento, senza valori di costo e di licenza; altrimenti è `null`.
- `trigger` è ciò che ha avviato la regola; un'esecuzione pianificata, il controllo notturno e **Esegui ora** inviano `schedule`.
- `fire_key` identifica la regola, la card e il momento in cui ha trovato corrispondenza, così due chiamate possono portare la stessa chiave. L'altro sistema può usarla per riconoscere una chiamata già ricevuta.
- Un corpo di oltre 200.000 byte contiene solo l'id e il nome della card, senza modifiche.

**Firma.** Con un segreto di firma la chiamata ha l'intestazione `X-Signature-256`: `sha256=` seguito dall'HMAC-SHA256 del corpo grezzo, con il segreto come chiave. L'altro sistema lo verifica così:

```python
import hashlib, hmac

def is_from_turbo_ea(secret: str, raw_body: bytes, header: str) -> bool:
    digest = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, header)
```

Una regola il cui segreto è stato eliminato fallisce invece di inviare una chiamata non firmata.

!!! warning "Una chiamata non riuscita non viene ripetuta"
    Quando la chiamata fallisce, la card conta comunque come gestita, Attività indica il motivo e le azioni successive non vengono eseguite: metta il webhook **per ultimo**. Per inviarla di nuovo usi **Consenti di agire di nuovo**, oppure **Esegui ora** con **Includi le card su cui ha già agito**.

**Quando l'altro sistema non risponde.** Dopo tre chiamate consecutive senza risposta, l'host viene lasciato in pace per cinque minuti, qualunque sia la porta. Una modifica fatta in quel periodo conta come chiamata non riuscita. Un'esecuzione su molte card (una pianificazione, il controllo notturno, **Esegui ora**) si ferma invece, e le card che non ha raggiunto aspettano la successiva esecuzione; dopo **Esegui ora** con **Includi le card su cui ha già agito**, la avvii di nuovo. Un host che risponde, ma lentamente, non viene lasciato in pace: ogni card può richiedere fino a 10 secondi. Nel frattempo attendono le regole avviate da una modifica, così come le altre regole pianificate.

**Una chiamata per card.** Una regola che reagisce alle modifiche fa una chiamata per ogni card: la metta in pausa prima di un import grande.

!!! warning "Non metta una password nell'indirizzo"
    Le persone che possono gestire le regole vedono l'indirizzo completo, e un [trasferimento dello spazio di lavoro](workspace-transfer.md) lo porta nel file. Chi può solo consultare le regole vede soltanto l'host. Per dimostrare da dove proviene una chiamata, usi un segreto di firma. Attività mostra l'host e il codice di stato di una chiamata non riuscita, mai il testo della risposta.

### Altre opzioni

- **Agisci una volta per scheda** — la regola agisce una volta su una scheda, poi la lascia in pace finché la scheda non smette di corrispondere alle condizioni. Quando corrisponde di nuovo più tardi, la regola agisce di nuovo. Questa opzione è attiva per impostazione predefinita ed è ciò che impedisce a una regola di creare lo stesso to-do ogni volta che una scheda viene modificata.
- **Ricontrolla ogni notte** — per le regole che partono quando una scheda viene creata o aggiornata: ogni notte alle 03:00 UTC la regola controlla anche tutte le schede del tipo. Usala per condizioni che diventano vere con il tempo e non con una modifica, come *fine vita entro 90 giorni*.
- **Descrizione** — una nota per i colleghi sul motivo per cui esiste la regola.

## Regole sui sondaggi

Una regola può riguardare i sondaggi stessi invece delle schede: scegli **Sondaggi** sotto **Riguarda**. Controlla ogni sondaggio **attivo**, fino a 200 per esecuzione, dal più recente, e di solito serve a sollecitare le persone che non hanno risposto.

**Chi può scriverne una.** Una persona ha bisogno di `automations.manage` e anche di `surveys.manage`, e deve poter vedere ogni scheda. Lo stesso serve per testare una regola del genere, attivarla ed eseguirla ora, e per vederne le righe in Attività. Disattivarla non richiede `surveys.manage`. Anche una regola sulle schede che invia un sondaggio richiede entrambi i permessi, ma non la visibilità su tutte le schede.

Una regola sui sondaggi si differenzia da una regola sulle schede in questi punti:

- Viene eseguita solo **Secondo una pianificazione**.
- Le sue condizioni leggono il sondaggio: il tipo di schede di destinazione, i giorni dall'invio, le richieste inviate, le risposte ricevute e mancanti, il completamento in percentuale e il numero di persone interpellate.
- Le sue azioni sono **Sollecita le persone**, **Notifica alle persone**, **Chiamare un altro sistema (webhook)** e **Fermati**. Può avere **Sollecita le persone** una sola volta.
- **Agisci una volta per scheda** e **Ricontrolla ogni notte** non si applicano.
- **Notifica alle persone** accetta solo utenti indicati per nome, e raggiunge solo quelli che possono gestire i sondaggi. Quando corrispondono più sondaggi, ogni persona riceve un riepilogo.

### Sollecita le persone

**Sollecita le persone** riceve un titolo e un messaggio, che possono usare il nome della regola, il numero di richieste in attesa, i nomi dei sondaggi e la data di oggi. Ogni persona riceve **un** sollecito per tutti i sondaggi che corrispondono e a cui deve ancora rispondere. Con una sola richiesta apre il modulo di risposta; con più richieste apre **I miei sondaggi**.

Due limiti controllano i solleciti:

- **Attendi almeno (giorni)**: quanti giorni devono essere passati dall'invio del sondaggio, o dall'ultimo sollecito. Da 1 a 365; 7 per impostazione predefinita.
- **Al massimo (per persona e sondaggio)**: da 1 a 20; 3 per impostazione predefinita.

Entrambi vengono conteggiati per persona e sondaggio **su tutte le regole**, quindi due regole non possono sollecitare due volte la stessa persona riguardo allo stesso sondaggio entro il periodo di attesa. I giorni sono giorni di calendario in UTC.

I solleciti vengono inviati solo per le schede che la persona può aprire, e solo con un account attivo. Un'esecuzione considera al massimo 5.000 richieste in attesa; l'esecuzione successiva prosegue con le restanti. Un test indica quante persone verrebbero sollecitate e non invia nulla.

Il tipo di notifica è **Sollecito del sondaggio** nelle [preferenze di notifica](../guide/notifications.md#preferenze-di-notifica) di ogni persona, con l'e-mail attiva per impostazione predefinita.

## Modelli

La scheda **Modelli** offre regole già pronte, raggruppate per scopo: governance, ciclo di vita, qualità dei dati e consegna. **Usa questo modello** crea la regola, in pausa, e la apre nell'editor così che tu possa adattarla prima di attivarla. I testi dei suoi to-do, rischi e notifiche sono scritti nella tua lingua.

Due modelli sulla qualità dei dati riguardano i sondaggi:

- **Aggiornamento trimestrale dei dati**: il primo giorno di ogni trimestre invia un sondaggio sulle applicazioni che non sono completamente documentate. Si ripete ogni trimestre finché restano in quello stato. Usarlo richiede `surveys.manage`.
- **Sollecito settimanale dei sondaggi**: ogni lunedì sollecita le persone che devono ancora rispondere a un sondaggio inviato almeno una settimana prima, al massimo tre volte per sondaggio. Usarlo richiede `surveys.manage`.

Un modello chiama un altro sistema:

- **Nuovo fornitore, avvisa un altro sistema**: quando viene creato un fornitore, invia la sua card a un altro sistema, come uno strumento per gli acquisti. L'indirizzo è un segnaposto: imposti il proprio, su un host consentito, prima di attivare la regola.

![Automazioni: la pagina Modelli](../assets/img/it/127_admin_automazioni_modelli.png)

Un modello che questo spazio di lavoro non può eseguire dice che cosa manca, per esempio un tipo di schede, un campo o un ruolo di stakeholder che è stato rimosso.

## Esecuzione di prova

**Prova** mostra che cosa la regola *farebbe*, e non scrive nulla: prima i totali (*aggiornerebbe 3 scheda, registrerebbe 2 rischi*), poi scheda per scheda. Puoi testare una regola prima di salvarla.

Per i sondaggi indica anche quanti ne verrebbero inviati, a quante persone riguardo a quante scheda, oppure quante persone verrebbero sollecitate.

Un'esecuzione di prova avviata da te copre solo le schede che puoi leggere. Una condizione sulle relazioni conta solo le relazioni verso scheda che puoi leggere. Non invia alcuna notifica e non ritarda né un'esecuzione pianificata né **Esegui ora** della stessa regola.

## Attivare una regola

Usa l'interruttore nell'elenco oppure **Attiva** nell'editor. Turbo EA propone l'opzione **Provala prima**; è la scelta consigliata per una nuova regola.

Da quel momento la regola viene eseguita da sola: quando si verifica il suo evento, oppure all'ora pianificata. Disattivarla la riporta **In pausa**; ciò che ha già fatto non viene annullato.

## Esegui ora

**Esegui ora** fa sì che una regola controlli subito tutte le schede del suo tipo. La regola deve essere attiva. Prima di partire, Turbo EA dice che cosa farà e propone l'opzione **Includi le schede su cui ha già agito**.

Esegui ora copre ogni scheda del tipo della regola e conta ogni relazione, come un'esecuzione pianificata o avviata da un evento. Per questo non puoi usarlo quando il tuo ruolo nasconde alcune schede; un'esecuzione di prova resta disponibile.

## Consenti di agire di nuovo

**Consenti di agire di nuovo** (nel menu **⋮** della regola) fa dimenticare alla regola su quali scheda ha già agito. Usalo dopo aver modificato ciò che fa una regola, quando vuoi applicare la nuova versione alle schede che la vecchia aveva già gestito. Per una regola che invia un sondaggio, serve anche `surveys.manage`.

## Attività

La scheda **Attività** elenca che cosa hanno fatto le regole: quando, quale regola, quale scheda, che cosa ha avviato l'esecuzione, l'esito e un riepilogo. Filtra per regola, esito o scheda; apri una riga per il dettaglio di ogni azione.

![Automazioni: la pagina Attività](../assets/img/it/126_admin_automazioni_attivita.png)

Sondaggi e solleciti hanno righe proprie: *Sondaggio inviato a 8 persone su 12 scheda* (oppure *Nessuno da consultare*), e *3 persone sollecitate su 2 sondaggi* (oppure *Nessuno da sollecitare*). Se uno non è potuto essere inviato, la riga ne indica il motivo. Con `surveys.manage`, una riga relativa a un sondaggio rimanda ai suoi risultati. Le righe di una regola sui sondaggi sono visibili solo alle persone con `surveys.manage` che possono leggere ogni scheda.

Vedi solo le esecuzioni sulle schede che puoi leggere. Un'esecuzione non riuscita indica il motivo, e la sua regola compare sotto **Richiede attenzione** nell'elenco delle regole. Una notifica di riepilogo ha una riga propria (*Riepilogo inviato a 3 persone su 12 scheda*); viene mostrata alle persone che possono leggere ogni scheda.

Attività conserva gli ultimi 90 giorni. Le righe più vecchie vengono eliminate; le modifiche in sé restano nella **Cronologia** di ogni scheda.

Una scheda su cui hanno agito delle regole mostra un chip nella sua intestazione, per esempio **3 esecuzioni di automazione**, colorato in base all'ultimo esito. Apre Attività filtrata su quella scheda.

### Annullare ciò che ha fatto una regola

Tutto ciò che un'esecuzione ha modificato è raggruppato come un'unica voce nel [registro di audit](audit-log.md), con il nome della regola. Ogni riga in Attività rimanda ad essa. **Annulla** su quella voce disfa le modifiche dell'esecuzione a scheda, relazioni, etichette, stakeholder, rischi, decisioni e to-do ancora aperti.

Nella scheda **Cronologia** di una scheda, una modifica fatta da una regola viene mostrata come **Automazione: _nome della regola_**.

## Che cosa avvia le regole e che cosa no

Una regola reagisce a una modifica chiunque la faccia: una persona nell'app, un'importazione Excel, un'importazione da catalogo, la sincronizzazione ServiceNow, un assistente IA tramite il server MCP oppure un programma tramite l'API. Contano anche un'importazione di spazio di lavoro e una migrazione della piattaforma: ogni scheda che creano avvia le regole che reagiscono a una scheda creata, quindi metti prima in pausa quelle regole se non vuoi che agiscano sulle schede importate.

Le **modifiche proprie di una regola non avviano mai regole**, né la regola stessa né un'altra. Questo impedisce che le regole si attivino a vicenda in un ciclo. Se servono due cose, metti entrambe le azioni in un'unica regola.

## Che cosa provoca la modifica di una regola

Una modifica fatta da una regola è una normale modifica alla scheda:

- i campi calcolati che ne dipendono vengono ricalcolati
- il punteggio di qualità dei dati viene aggiornato
- le persone che seguono la scheda ricevono una notifica, come per qualsiasi altra modifica
- una scheda che qualcuno ha aperta si aggiorna e indica che la modifica è stata fatta da un'automazione
- una scheda approvata diventa **Guasto**, come dopo qualsiasi modifica

## Che cosa una regola non può fare

- **Modificare una scheda Organization.** Le scheda Organization possono essere modificate solo da un amministratore, e una regola non è una persona. L'editor ti avvisa quando scegli Organization come tipo di schede; un'esecuzione su una scheda del genere viene registrata come fallita.
- **Impostare una data che gestisce la timeline del progetto.** Le date di un'iniziativa mappate sulla timeline PPM vengono modificate solo dal piano di progetto.
- **Firmare, sostituire o revocare una decisione.** Una regola redige solo bozze.
- **Chiudere un sondaggio o applicarne le risposte.** Una regola invia solo sondaggi e solleciti.
- **Richiamare una notifica.** Annullare un'esecuzione non ritira le notifiche già inviate a causa sua.
- **Richiamare una chiamata a un altro sistema.** Annullare un'esecuzione non avvisa l'altro sistema; ciò che ha fatto con la chiamata resta fatto.

## Impostazioni

La scheda **Impostazioni** (richiede `automations.manage`):

| Impostazione | Significato | Predefinito |
|--------------|-------------|-------------|
| **Persona di riserva** | Chi riceve un to-do, una notifica, un ruolo o la responsabilità di un rischio quando la regola non indica nessuno. Poiché questa persona può ricevere ruoli, modificarla richiede anche `automations.grant_roles` | Nessuna |
| **Schede per scansione pianificata** | Il massimo di schede di un tipo che un'esecuzione pianificata legge prima di fermarsi (da 100 a 20.000) | 2.000 |
| **Raggruppa le notifiche per (minuti)** | Minuti durante i quali le notifiche successive della stessa regola alla stessa persona vengono trattenute e inviate come un unico riepilogo (da 0 a 1.440). Con 0 ciascuna viene inviata subito | 15 |
| **Host consentiti** | Gli host che un webhook può chiamare, su qualsiasi porta, fino a 50. Scriva ogni nome senza schema, porta o percorso. Un elenco vuoto mantiene i webhook disattivati | Vuoto |

Sotto, **Segreti di firma** contiene fino a 20 segreti con nome con cui una regola può firmare le proprie chiamate webhook. Un nome accetta lettere minuscole, cifre, trattini e trattini bassi; un segreto va da 16 a 500 caratteri e non viene mai mostrato dopo il salvataggio. Salvarne uno con un nome esistente lo sostituisce. Eliminarne uno fa fallire le regole che firmano con esso. L'aggiunta, la sostituzione e l'eliminazione di un segreto vengono registrate nel [registro di sicurezza e amministrazione](audit-log.md), senza il valore.

Le impostazioni, gli host consentiti e i segreti di firma appartengono a questa istanza: un [trasferimento dello spazio di lavoro](workspace-transfer.md) non li porta con sé. Porta invece le regole, che arrivano in pausa.

## Da sapere

- **Gli eventi possono andare persi.** Una regola reagisce a una modifica in pochi secondi, ma se il server si riavvia proprio in quel momento, l'evento va perso. Attiva **Ricontrolla ogni notte** per le regole che non devono perdere nessuna scheda.
- **Un solo processo backend.** Le automazioni mantengono la loro coda di eventi e i loro job in esecuzione nella memoria del backend. Sono progettate per un deployment con un unico processo backend, come il resto delle funzioni in tempo reale di Turbo EA.
- **Un'esecuzione di prova lunga o Esegui ora viene dimenticata dopo un riavvio.** La pagina indica allora di aver perso traccia dell'esecuzione; non resta nulla di fatto a metà che una nuova esecuzione non riprenderebbe.
- **Le regole create da dati di demo sono in pausa.** Un'istanza demo contiene alcune regole di esempio; nessuna agisce finché non le attivi.
