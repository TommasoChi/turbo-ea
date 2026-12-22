# Automazioni

Le **Automazioni** (**Admin > Automazioni**) permettono a un amministratore di scrivere **regole** che mantengono in ordine l'inventario senza che nessuno debba ricordarsene: *quando* accade qualcosa a una scheda, *se* la scheda ha un certo aspetto, *allora* si fa qualcosa al riguardo.

![Automazioni: l'elenco delle regole](../assets/img/it/124_admin_automazioni.png)

## Che cos'è una regola

Una regola riguarda un tipo di scheda e ha tre parti:

| Parte | Domanda a cui risponde | Esempio |
|-------|------------------------|---------|
| **Quando** | Cosa avvia la regola? | Un'applicazione viene aggiornata |
| **Se** | A quali schede si applica? | Nessuno è Responsabile tecnico |
| **Allora** | Cosa deve succedere? | Segnalare un rischio e creare un todo |

La pagina mostra ogni regola come una frase in linguaggio semplice, così puoi capire cosa fa senza aprirla.

Esempi di utilizzo delle regole:

- Creare un todo per la persona che ha creato un'applicazione senza capacità di business
- Segnalare un rischio per un'applicazione attiva senza Responsabile tecnico
- Redigere una decisione quando un'applicazione entra nella fase di dismissione
- Taggare ogni scheda che non è stata verificata da un anno

## Chi può fare cosa

Tre permessi, impostati in **Admin > Utenti e ruoli**:

| Permesso | Cosa consente |
|----------|---------------|
| `automations.view` | Vedere le regole e la pagina **Attività** |
| `automations.manage` | Creare, modificare, testare, attivare, eseguire ed eliminare regole; modificare le impostazioni |
| `automations.grant_roles` | Scrivere regole che assegnano o rimuovono un ruolo di stakeholder |

Per impostazione predefinita solo il ruolo **Admin** li possiede.

!!! warning "Una regola può modificare qualsiasi scheda corrisponda"
    Una regola agisce con l'autorità del sistema, non con quella della persona che l'ha scritta. Chi possiede `automations.manage` può quindi scrivere una regola che modifica schede che può solo leggere, o che non può affatto vedere. Concedi questo permesso solo a persone di cui ti fidi per l'intero inventario. `automations.grant_roles` è separato perché un ruolo di stakeholder dà a chi lo riceve dei permessi sulla scheda.

Una regola continua a funzionare quando il suo autore perde il permesso o lascia l'azienda: il permesso decide chi può scrivere regole, non se una regola salvata viene eseguita.

Una regola può indicare una scheda specifica, per esempio la scheda padre sotto cui spostare una scheda. Quando apri una regola che indica una scheda che non ti è permesso leggere, l'editor mostra **Una scheda che non puoi vedere** al suo posto, senza il nome della scheda. Puoi lasciarla così o sostituirla con una scheda che puoi leggere.

Creare, modificare, attivare o disattivare ed eliminare una regola viene registrato nel [registro di sicurezza e amministrazione](audit-log.md). La voce di una modifica indica chi ha cambiato quale regola e quale parte di essa: il trigger, una condizione, un'azione, l'ordine delle azioni o un'opzione. Non elenca i valori precedenti e successivi.

## Creare una regola

1. Apri **Admin > Automazioni** e fai clic su **Nuova regola**
2. Assegna un nome alla regola
3. Compila i tre passaggi: **Quando**, **Se**, **Allora**
4. Fai clic su **Salva**

Una nuova regola viene salvata **In pausa**. Non fa nulla finché non la attivi.

![Automazioni: una regola aperta nell'editor](../assets/img/it/125_admin_automazioni_editor.png)

Accanto ai passaggi, **In parole semplici** mostra la frase che la regola rappresenta e un elenco di cose ancora da correggere. Fai clic su una voce dell'elenco per saltare al suo campo. Una regola con qualcosa da correggere può essere salvata, ma non può essere attivata.

### 1 · Quando

Scegli il **tipo di scheda**, poi cosa avvia la regola:

| Si avvia | Significato |
|----------|-------------|
| **Quando la scheda viene creata** | Viene creata una scheda di questo tipo |
| **Quando la scheda viene aggiornata** | Viene modificata una scheda di questo tipo. Puoi limitarlo alla modifica di campi specifici |
| **Quando la scheda viene archiviata** | Viene archiviata una scheda di questo tipo |
| **Quando la scheda viene ripristinata** | Viene ripristinata una scheda archiviata di questo tipo |
| **Quando una relazione viene aggiunta** | Alla scheda di questo tipo viene aggiunta una relazione del tipo scelto |
| **Quando una relazione viene rimossa** | Dalla scheda di questo tipo viene rimossa una relazione del tipo scelto |
| **Quando un todo viene completato** | Un todo collegato a una scheda di questo tipo viene segnato come fatto |
| **Secondo una pianificazione** | A orari fissi: ogni ora, giorno, settimana, mese o trimestre |

Per una pianificazione scegli con quale frequenza e a quale ora, e l'editor mostra la prossima esecuzione nel tuo fuso orario e in UTC. **Avanzate** mostra l'espressione sottostante a cinque campi per i casi che il modulo non copre. Le pianificazioni vengono eseguite in UTC.

Cambiare il tipo di scheda cancella le condizioni e le azioni, perché dipendono dai campi del tipo. L'editor lo chiede prima di farlo.

### 2 · Se

Le condizioni decidono a quali schede si applica la regola. Una regola senza condizioni si applica a ogni scheda del tipo.

- Ogni condizione confronta una caratteristica della scheda con un valore: un campo, il ciclo di vita, il sottotipo, lo stato di approvazione, la qualità dei dati, un ruolo di stakeholder (*non ha nessuno*, *ha qualcuno*), una relazione (*non ne ha*, *ne ha almeno*), i tag, la data di fine vita, o da quanto tempo la scheda è stata modificata.
- Le condizioni si combinano con **Tutte queste** oppure **Una qualsiasi di queste**.
- **Aggiungi gruppo** annida un secondo insieme di condizioni dentro il primo, per esempio *tutte queste: stato è Approvato, e una qualsiasi di queste: A o B*. I gruppi si annidano di un livello.

### 3 · Allora

Le azioni vengono eseguite nell'ordine mostrato; usa le frecce per riordinarle. Una regola può avere fino a 25 azioni.

| Azione | Cosa fa |
|--------|---------|
| **Imposta un campo** | Scrive un valore in uno dei campi della scheda |
| **Svuota un campo** | Svuota un campo |
| **Imposta una data del ciclo di vita** | Imposta la data di una fase del ciclo di vita |
| **Imposta il sottotipo** | Cambia il sottotipo della scheda |
| **Imposta la scheda padre** | Sposta la scheda sotto un'altra scheda |
| **Imposta il nome** | Rinomina la scheda |
| **Imposta la descrizione** | Sostituisce la descrizione |
| **Imposta i tag** | Aggiunge o rimuove tag |
| **Crea una scheda collegata** | Crea una nuova scheda e la collega a questa |
| **Collega una relazione** | Collega la scheda a una scheda esistente |
| **Archivia la scheda** | Archivia la scheda |
| **Assegna un ruolo di stakeholder** | Dà a una persona un ruolo sulla scheda (richiede `automations.grant_roles`) |
| **Rimuovi un ruolo di stakeholder** | Toglie a una persona un ruolo (richiede `automations.grant_roles`) |
| **Crea un todo** | Crea un todo collegato alla scheda, per una persona che indichi o per chiunque abbia un ruolo |
| **Segnala un rischio** | Crea un rischio nel Registro dei rischi, collegato alla scheda |
| **Aggiorna un rischio** | Modifica il rischio che questa regola ha segnalato in precedenza per la stessa scheda |
| **Redigi una decisione** | Crea una decisione di architettura come bozza. Una regola non firma mai una decisione |
| **Notifica alle persone** | Invia una notifica alle persone che scegli (vedi [Notifica alle persone](#notifica-alle-persone)) |
| **Fermati** | Termina qui la regola per questa scheda |

I testi, come il titolo di un todo, possono contenere segnaposto come `{{card.name}}`, che vengono riempiti con i valori della scheda quando la regola agisce. Un segnaposto per un campo di costo viene lasciato vuoto, perché il testo può essere letto da persone che non possono vedere i costi.

Quando un'azione ha bisogno di una persona, puoi indicare un utente oppure puntare a qualcuno che la scheda conosce già: il creatore della scheda, chi l'ha modificata per ultimo, o i titolari di un ruolo di stakeholder. Quando risulta che non c'è nessuno, la **persona di riserva** delle impostazioni ne prende il posto.

### Notifica alle persone

**Notifica alle persone** riceve uno o più destinatari, un titolo e un messaggio. Un destinatario può essere un utente che indichi o qualcuno che la scheda già conosce, come i titolari di un ruolo di stakeholder.

![Automazioni: l'azione Notifica alle persone](../assets/img/it/128_admin_automazioni_notifica.png)

Una regola non sommerge le persone di notifiche:

- Quando una regola viene eseguita su molte schede in una volta (una pianificazione, il controllo notturno, **Esegui ora**), ogni persona riceve **una** notifica che elenca le schede.
- Quando una regola reagisce alle modifiche man mano che avvengono, la prima notifica viene inviata subito. Quanto arriva nei minuti successivi viene trattenuto e inviato insieme come un unico **riepilogo**. La durata è l'impostazione **Raggruppa le notifiche per**. Un'importazione che modifica 300 schede invia quindi prima una notifica e poi un riepilogo per periodo, mai 300.

Un riepilogo apre i dettagli nell'app: la regola e un'etichetta per ogni scheda. Per il riepilogo si usa il **titolo del riepilogo** dell'azione; può contenere `{{rule.name}}`, `{{count}}` e `{{cards}}`.

A una persona vengono segnalate solo le schede che può leggere: una scheda che non può leggere viene esclusa dal riepilogo, e non viene inviata una notifica che riguardi solo schede di questo tipo. Un riepilogo già consegnato esce dalla lista di quella persona quando in seguito una delle sue schede viene eliminata o nascosta. Una notifica non nomina mai un'altra scheda, quindi qui non vengono proposti i segnaposto per le due estremità di una relazione. Ognuno decide nelle proprie [preferenze di notifica](../guide/notifications.md#preferenze-di-notifica) se l'**Avviso di automazione** arriva alla campanella, alla casella di posta o a nessuna delle due; l'e-mail è disattivata per impostazione predefinita.

### Altre opzioni

- **Agisci una volta per scheda** — la regola agisce su una scheda una sola volta, poi la lascia stare finché la scheda smette di corrispondere alle condizioni. Quando torna a corrispondere, la regola agisce di nuovo. È attiva per impostazione predefinita ed è ciò che impedisce a una regola di creare lo stesso todo ogni volta che una scheda viene modificata.
- **Ricontrolla ogni notte** — per le regole che si avviano alla creazione o all'aggiornamento di una scheda: ogni notte alle 03:00 UTC la regola controlla anche tutte le schede del tipo. Usala per condizioni che diventano vere con il tempo e non con una modifica, come *fine vita entro 90 giorni*.
- **Descrizione** — una nota per i colleghi sul motivo per cui esiste la regola.

## Modelli

La scheda **Modelli** offre regole pronte all'uso, raggruppate per scopo: governance, ciclo di vita, qualità dei dati e consegna. **Usa questo modello** crea la regola, in pausa, e la apre nell'editor così puoi modificarla prima di attivarla. I testi delle sue attività, dei rischi e delle notifiche sono scritti nella tua lingua.

![Automazioni: la pagina Modelli](../assets/img/it/127_admin_automazioni_modelli.png)

Un modello che questo spazio di lavoro non può eseguire indica cosa manca, per esempio un tipo di scheda, un campo o un ruolo di stakeholder che è stato rimosso.

## Esecuzione di prova

La **prova** mostra cosa la regola *farebbe*, senza scrivere nulla: prima i totali (*aggiornerebbe 3 schede, segnalerebbe 2 rischi*), poi scheda per scheda. Puoi provare una regola prima di salvarla.

Una prova avviata da te copre solo le schede che puoi leggere. Non invia notifiche e non ritarda un'esecuzione pianificata né **Esegui ora** della stessa regola.

## Attivare una regola

Usa l'interruttore nell'elenco, oppure **Attiva** nell'editor. Turbo EA propone di **provarla prima**; è la scelta consigliata per una nuova regola.

Da quel momento la regola viene eseguita da sola: quando si verifica il suo evento, oppure alla sua ora pianificata. Disattivarla la riporta **In pausa**; ciò che ha già fatto non viene annullato.

## Esegui ora

**Esegui ora** fa controllare immediatamente a una regola tutte le schede del suo tipo. La regola deve essere attiva. Prima di partire, Turbo EA dice cosa farà e chiede se **includere le schede su cui ha già agito**.

Come una prova, un'esecuzione avviata da te copre solo le schede che puoi leggere. Le esecuzioni pianificate e quelle avviate da un evento coprono ogni scheda.

## Permetti di agire di nuovo

**Permetti di agire di nuovo** (nel menu **⋮** della regola) fa dimenticare alla regola su quali schede ha già agito. Usalo dopo aver cambiato ciò che fa una regola, quando vuoi applicare la nuova versione alle schede che la vecchia aveva già gestito.

## Attività

La scheda **Attività** elenca ciò che hanno fatto le regole: quando, quale regola, quale scheda, cosa ha avviato l'esecuzione, l'esito e un riepilogo. Filtra per regola, esito o scheda; apri una riga per il dettaglio di ogni azione.

![Automazioni: la pagina Attività](../assets/img/it/126_admin_automazioni_attivita.png)

Vedi solo le esecuzioni su schede che puoi leggere. Un'esecuzione non riuscita indica il motivo, e la sua regola compare in **Richiede attenzione** nell'elenco delle regole. Un riepilogo ha una riga propria (*Riepilogo inviato a 3 persone su 12 schede*); viene mostrato alle persone che possono leggere ogni scheda.

L'attività conserva gli ultimi 90 giorni. Le righe più vecchie vengono eliminate; le modifiche stesse restano nella **cronologia** di ogni scheda.

Una scheda su cui le regole sono intervenute mostra un'etichetta nella propria intestazione, per esempio **3 esecuzioni di automazione**, colorata in base all'ultimo esito. Apre l'attività filtrata su quella scheda.

### Annullare ciò che ha fatto una regola

Tutto ciò che un'esecuzione ha modificato è raggruppato come una voce nel [Registro di audit](audit-log.md), con il nome della regola. Ogni riga in Attività vi rimanda. **Ripristina** su quella voce annulla le modifiche dell'esecuzione a schede, relazioni, tag, stakeholder, rischi, decisioni e todo ancora aperti.

Nella scheda **Cronologia** di una scheda, una modifica fatta da una regola viene mostrata come **Automazione: _nome della regola_**.

## Cosa avvia le regole e cosa no

Una regola reagisce a una modifica chiunque la faccia: una persona nell'app, un import da Excel, un import da catalogo, la sincronizzazione con ServiceNow, un assistente IA tramite il server MCP, o un programma tramite l'API.

Le **modifiche proprie di una regola non avviano mai regole** — né essa stessa né un'altra. Questo impedisce che le regole si attivino a vicenda in un ciclo. Se servono due cose, metti entrambe le azioni in un'unica regola.

## Cosa provoca la modifica di una regola

Una modifica fatta da una regola è una normale modifica della scheda:

- i campi calcolati che ne dipendono vengono ricalcolati
- il punteggio di qualità dei dati viene aggiornato
- le persone che seguono la scheda ricevono una notifica, come per qualsiasi altra modifica
- una scheda che qualcuno ha aperta si aggiorna e indica che la modifica è stata fatta da un'automazione
- una scheda approvata diventa **Guasta**, come dopo qualsiasi modifica

## Cosa una regola non può fare

- **Modificare una scheda Organizzazione.** Le schede Organizzazione possono essere modificate solo da un amministratore, e una regola non è una persona. L'editor ti avvisa quando scegli Organizzazione come tipo di scheda; un'esecuzione su una scheda del genere viene registrata come non riuscita.
- **Impostare una data che controlla la timeline del progetto.** Le date delle iniziative collegate alla timeline PPM vengono modificate solo dal piano di progetto.
- **Firmare, sostituire o revocare una decisione.** Una regola si limita a redigere bozze.
- **Richiamare una notifica.** Ripristinare un'esecuzione non ritira le notifiche già inviate a causa sua.

## Impostazioni

La scheda **Impostazioni** (richiede `automations.manage`):

| Impostazione | Significato | Predefinito |
|--------------|-------------|-------------|
| **Persona di riserva** | Chi riceve un todo, una notifica, un ruolo o la responsabilità di un rischio quando la regola non indica nessuno | Nessuna |
| **Schede per scansione pianificata** | Un'esecuzione pianificata legge al massimo queste schede di un tipo prima di fermarsi (da 100 a 20.000) | 2.000 |
| **Raggruppa le notifiche per (minuti)** | Minuti entro i quali le notifiche successive della stessa regola alla stessa persona vengono trattenute e inviate come un unico riepilogo (da 0 a 1.440). Con 0 ciascuna viene inviata subito | 15 |

Le impostazioni appartengono a questa istanza: un [trasferimento dello spazio di lavoro](workspace-transfer.md) non le porta con sé.

## Da sapere

- **Gli eventi possono andare persi.** Una regola reagisce a una modifica in pochi secondi, ma se il server si riavvia proprio in quel momento l'evento viene perso. Attiva **Ricontrolla ogni notte** per le regole che non devono perdere nessuna scheda.
- **Un solo processo backend.** Le automazioni mantengono la coda degli eventi e i lavori in esecuzione nella memoria del backend. Sono progettate per un deployment con un unico processo backend, come le altre funzioni in tempo reale di Turbo EA.
- **Una prova lunga o Esegui ora viene dimenticata dopo un riavvio.** La pagina segnala allora di aver perso la traccia dell'esecuzione; non resta nulla a metà che una nuova esecuzione non riprenderebbe.
- **Le regole create dai dati demo sono in pausa.** Un'istanza demo contiene alcune regole di esempio; nessuna agisce finché non la attivi.
