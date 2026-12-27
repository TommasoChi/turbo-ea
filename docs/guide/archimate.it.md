# Diagrammi ArchiMate

L'editor **ArchiMate** disegna diagrammi [ArchiMate 3](https://pubs.opengroup.org/architecture/archimate3-doc/) sopra le tue schede: si posizionano gli elementi della notazione standard (Business Process, Application Component, Node e così via), li si collega con le relazioni che il linguaggio consente e, se si vuole, si collega ogni elemento a una scheda dell'inventario. Un diagramma viene salvato come **ArchiMate Model Exchange File** (il formato XML dell'Open Group, versione 3.1), quindi può essere scambiato con altri strumenti ArchiMate.

Il modulo è disattivato per impostazione predefinita. Quando è attivo, i tuoi permessi determinano quali diagrammi puoi aprire o modificare. La pubblicazione e l’incorporamento non sono disponibili.

La prima riga mostra il nome del diagramma, **Colori delle card**, **Mostra sulla card** e **Sincronizza**. La seconda contiene gli strumenti di disegno, lo zoom, l’esportazione SVG e il pannello delle proprietà. **Griglia a punti** mostra o nasconde la griglia di sfondo. Il browser ricorda la scelta per ciascun diagramma.

## Attivare il modulo

1. Apri **Admin → Impostazioni** e trova la scheda **Diagrammi ArchiMate** (accanto agli altri interruttori dei moduli).
2. Attivala. La scheda mostra **ArchiMate è attivo**.
3. Puoi disattivarla in qualsiasi momento. I diagrammi vengono conservati; finché il modulo è disattivato le pagine sono irraggiungibili e chi segue un collegamento diretto vede il segnaposto standard «modulo disattivato».

## Aprire un diagramma

Finché il modulo è attivo, i diagrammi ArchiMate si creano e si aprono dalla pagina **Diagrammi** e dalla scheda **Risorse** di ogni card che referenziano. `/admin/architectureStudio` resta l'elenco dei tuoi diagrammi ArchiMate, dove puoi crearli, aprirli ed eliminarli; servono un permesso su almeno un livello ArchiMate e il modulo attivo. Nell'editor, **Indietro** riporta alla pagina da cui sei arrivato.


### Controllare la versione ArchiMate

Accanto al nome del diagramma trovi **ArchiMate 3.2**. Questa etichetta indica le regole di modellazione usate dal diagramma ed è visibile anche in una vista filtrata di sola lettura. I diagrammi esistenti usano la 3.2. La versione resta fissa dopo la creazione, anche se un amministratore cambia catalogo. Il formato XML di scambio rimane la versione 3.1.

![ArchiMate 3.2 accanto al nome del diagramma nell’editor](../assets/img/it/122_archimate_editor_versione.png)

## Il primo diagramma

Per partire da un panorama esistente, apri il [report Dipendenze](reports.md) o la sezione Dipendenze di una scheda. **Crea diagramma ArchiMate nativo** usa le schede e le relazioni verificate e le apre nell’editor nelle posizioni che occupano nella vista delle dipendenze. Una forma scelta durante la creazione si applica solo a questo diagramma. Le successive modifiche alle mappature lasciano intatte le forme e le relazioni salvate.

Quando crei un diagramma nativo dalla galleria, da Architecture Studio, da un deliverable o dalle Dipendenze, **Versione ArchiMate** parte da **3.2**. **4.0** è disabilitata finché non sarà disponibile l’editor 4.0.

![Nuovo diagramma con 3.2 selezionata e 4.0 non disponibile](../assets/img/it/121_archimate_crea_versione.png)

1. In Architecture Studio seleziona **Nuovo diagramma ArchiMate**, inserisci un **Nome**, mantieni **3.2** e scegli un [punto di vista](#viewpoints). Scegli il modello **vuoto** o uno degli esempi del punto di vista per aprire l’editor.
2. **Trascina gli elementi.** La tavolozza elenca i tipi di elemento raggruppati per livello (Strategia, Business, Applicazione, Tecnologia, Fisico, Motivazione, Implementazione e migrazione, Altro). Trascina una voce sull'area di disegno, oppure usa la tastiera: spostati su una voce e premi **Enter** o **Space** per inserire l'elemento al centro dell'area visibile. Un nuovo elemento apre subito il proprio nome in modifica.
3. **Disegna una relazione.** Seleziona un elemento: il riquadro contestuale attorno ad esso offre le voci **Disegna** *relazione*. Scegline una, poi fai clic sull'elemento di destinazione. Si possono collegare solo le coppie che la tabella delle relazioni ArchiMate consente: una voce viene offerta solo se il linguaggio ammette quella relazione da questo elemento verso almeno un tipo di elemento, e una destinazione non ammessa dalla tabella viene rifiutata. Seleziona una connessione per cambiarne il **tipo di accesso** (per Access) o la direzione (per Association).
4. **Collega un elemento a una scheda.** Seleziona l'elemento e usa il riquadro contestuale:
    - **Collega a una scheda** apre un selettore limitato ai tipi di scheda che corrispondono a questo tipo di elemento (vedi [La mappatura](#mapping)).
    - **Crea una scheda** chiede un tipo di scheda e un nome, crea la scheda e la collega in un solo passaggio.
    - **Apri la scheda collegata** e **Scollega la scheda** compaiono quando una scheda è collegata.

    I collegamenti sono sempre espliciti. Rilasciare un elemento **non** crea mai una scheda e rimuovere un elemento dal diagramma (**Rimuovi dal diagramma**) **non** elimina mai una scheda. Al salvataggio l'insieme delle schede a cui il diagramma è collegato viene sincronizzato, come per gli altri diagrammi.
5. **Salva.** L'editor salva da solo tre secondi dopo l'ultima modifica; il pulsante **Salva** salva subito. Lo stato mostra *Salvataggio…*, *Salvato* oppure *Modifiche non salvate*.

!!! warning "Un salvataggio fallito resta visibile"
    Se un salvataggio non riesce, l'errore resta visibile con un pulsante **Riprova**, il diagramma resta contrassegnato come non salvato e nulla viene scartato in silenzio. Lasciare la pagina (chiudere la scheda del browser, usare il pulsante Indietro del browser o aprire un'altra pagina dell'applicazione) con modifiche non salvate o non riuscite chiede prima una conferma.

## Formattare forme e relazioni

Seleziona una forma e apri le sue proprietà. **Colore del bordo** modifica il contorno indipendentemente dal riempimento. Sotto **Testo**, scegli un carattere, una dimensione da 8 a 48 px e un colore. Combina gli allineamenti orizzontale e verticale per posizionare il nome. L’editor conserva il nome completo anche se ne entra solo una parte. Ogni occorrenza dello stesso elemento può avere uno stile proprio.

![Proprietà dell’oggetto con bordo, colore e allineamento del testo](../assets/img/it/118_archimate_stile_oggetto.png)

Seleziona una relazione per impostare il **Colore della linea**, inclusa la punta della freccia. Trascina il nome per spostare il testo mantenendo fermi linea ed estremi. Premi **Esc** per annullare il trascinamento. Quando il nome è selezionato, usa i tasti freccia per piccoli spostamenti. Fai doppio clic per modificarlo.

Fai clic destro sulla linea o sul nome e scegli **Orizzontale** o **Verticale**. Le stesse scelte compaiono nel pannello delle proprietà dopo un clic. Se la relazione non ha un nome, assegnagliene prima uno. **Ricentra nome** rimuove lo spostamento mantenendo l’orientamento. **Retta** e **Ortogonale** modificano solo il percorso.

![Proprietà della relazione con nome verticale spostato](../assets/img/it/119_archimate_nome_relazione.png)

Quando selezioni più forme o relazioni, **Valori diversi** indica che i valori differiscono. Alla selezione si applicano solo le impostazioni che modifichi. **Ripristina stile** ripristina l’aspetto predefinito mantenendo il percorso e il nome locale.

## Esaminare le modifiche all’inventario con Sincronizza

Usa **Sincronizza** per confrontare il diagramma salvato con l’inventario e le mappature correnti. L’editor salva prima le modifiche in sospeso e sospende la modifica durante la revisione. Una forma o linea attenuata può indicare un collegamento mancante o una differenza. Se la verifica dell’inventario non riesce, scegli **Riprova la verifica dell’inventario** prima di decidere cosa modificare.

La revisione si apre con tutte le proposte deselezionate. Seleziona le modifiche desiderate.

| Gruppo | Cosa accade alla conferma |
|---|---|
| Inventario → diagramma | **Aggiorna nome** copia il nome attuale della card nella forma selezionata. La card e le altre occorrenze mantengono i propri nomi. |
| Mapping → diagramma | Aggiorna una forma o relazione in base alla mappatura corrente. Scegli un tipo compatibile quando richiesto. Una modifica strutturale condivisa con un’altra vista può essere bloccata. |
| Diagramma → inventario | Collega una linea a una relazione esistente o crea una relazione consentita tra card collegate. Verifica la direzione nell’inventario e gli eventuali attributi obbligatori. |

![Revisione della sincronizzazione con proposte separate per diagramma e inventario](../assets/img/it/116_archimate_sync_revisione.png)

**Scollega riferimento** mantiene la linea nel diagramma e lascia intatta la relazione nell’inventario. **Mantieni solo nel diagramma** esclude dalla sincronizzazione una linea non collegata. Per riconsiderarla in seguito, selezionala e scegli **Includi nella sincronizzazione**.

Scegli **Riepilogo** per verificare quante modifiche al diagramma, collegamenti e nuove relazioni nell’inventario saranno applicati. **Indietro** conserva la selezione. **Annulla** esce dalla revisione prima dell’invio. **Conferma** applica insieme la selezione. Se un altro utente ha salvato una revisione diversa, esaminala prima di riprovare.

![Conferma con il numero di modifiche, collegamenti e nuove relazioni](../assets/img/it/117_archimate_sync_conferma.png)

!!! warning "Annulla modifica solo il disegno"
    Annulla ripristina il diagramma precedente. Le relazioni create nell’inventario rimangono. Se la connessione si interrompe durante l’invio, la modifica resta bloccata finché il risultato non è noto. Usa **Riprova** per verificare la stessa richiesta.

### Permessi sulle card

Il riepilogo della card collegata è in sola lettura. Scegli **Apri la card collegata** per modificarla con i tuoi normali permessi. Chi modifica un diagramma e può solo leggere una card può comunque aggiornare l’etichetta di una forma. La creazione di una relazione nell’inventario richiede un permesso separato.

Se una card a cui il modello fa riferimento diventa indisponibile, il diagramma si apre come vista filtrata in sola lettura. Gli elementi nascosti e le loro connessioni sono omessi. Un’associazione presente solo nel database, fuori dal modello, non blocca di per sé la modifica.

![Diagramma filtrato con i soli contenuti disponibili all’utente](../assets/img/it/120_archimate_vista_filtrata.png)

## Punti di vista {#viewpoints}

Un **punto di vista** (viewpoint) è una selezione predefinita di tipi di elemento e di relazione ArchiMate, adatta a un pubblico o a una preoccupazione. Ogni diagramma ArchiMate viene creato in un punto di vista, e questo decide quali tipi di elemento offre la palette.

- **Scegliere un punto di vista.** Il selettore elenca il catalogo. Scegli un punto di vista, poi il suo modello **vuoto** o uno dei suoi **esempi** (un diagramma già pronto). Il modello diventa il contenuto del diagramma dal primo salvataggio.
- **Schede collegate.** Il campo **Schede collegate** del selettore propone le schede il cui tipo di scheda corrisponde a un elemento consentito dal punto di vista. Ogni scheda selezionata viene disegnata come nodo di quell'elemento nel modello.
- **La palette.** L'editor offre solo i tipi di elemento consentiti dal punto di vista, più il livello **Altro** (Grouping, Location e le giunzioni), che ogni punto di vista mantiene. Un diagramma creato prima dei punti di vista non ne ha uno e offre la palette completa.

Il catalogo si gestisce in **Admin → Metamodello → Architecture Studio → Catalogo delle viste**. Ogni riga mostra icona, nome, livello, domini, se è integrato o personalizzato, lo stato e il numero di oggetti consentiti. I punti di vista nascosti restano nell'elenco, attenuati.

- **I punti di vista integrati** non si possono eliminare. **Elimina** li nasconde, e l'icona dell'occhio li ripristina.
- **I punti di vista personalizzati** si possono eliminare, a meno che un diagramma non li usi: in quel caso il server rifiuta e indica quanti diagrammi li usano.
- **I domini** (business, applicazione, tecnologia) decidono sotto quale delle tre schede ArchiMate viene offerto un punto di vista. Un punto di vista può comparire sotto più di un dominio. Il **livello** è un'unica classificazione mostrata nel catalogo.
- **Gli oggetti consentiti** sono gli Oggetti aziendali che il punto di vista disegna (vedi [Oggetti aziendali](#enterprise-objects)).
- **Gli esempi** si caricano come file `.archimate` di Archi o come XML ArchiMate Exchange. Ogni file viene prima controllato: un file con problemi viene rifiutato e la finestra elenca i problemi.

![Il catalogo dei punti di vista ArchiMate](../assets/img/it/110_admin_archimate_punti_di_vista.png)

Il [server MCP](../admin/mcp.md) espone lo stesso catalogo agli assistenti tramite `list_viewpoints`.

## Oggetti aziendali {#enterprise-objects}

Un **Oggetto aziendale** (Enterprise Object) è un tipo di elemento che l'editor può disegnare. Il registro ne contiene due tipi:

- Gli oggetti **standard** sono i tipi di elemento del formato di scambio dell'Open Group. I loro nomi sono fissi e si possono nascondere. **Grouping** è bloccato: non si può modificare e non ha mappature di schede.
- Gli oggetti **personalizzati** li aggiunge un amministratore con **Nuovo oggetto di architettura**. Ognuno richiede una chiave che non sia il nome di un elemento ArchiMate, un nome e, facoltativamente, una descrizione, un'icona, un colore, un livello e un aspetto (passivo, comportamentale o attivo). Un oggetto personalizzato viene disegnato come un riquadro generico con il suo nome.

Gli oggetti aziendali non si possono eliminare: nascondili. Un oggetto nascosto esce dalla palette di disegno e resta nell'elenco di amministrazione.

Le **mappature delle schede** collegano i tipi di scheda agli oggetti. In **Admin → Metamodello → Architecture Studio → Mappatura delle schede**, apri una riga con **Modifica mappature delle schede**, aggiungi un **Tipo di scheda** e, se vuoi, uno dei suoi sottotipi (**Tutti i sottotipi** se non ne scegli nessuno), e rimuovi una mappatura con il suo pulsante di rimozione. Il selettore di collegamento dell'editor propone solo le schede il cui tipo di scheda corrisponde all'elemento. Un oggetto bloccato non ha il controllo di mappatura.

Per la [Layered Dependency View](reports.md#layered-dependency-view-vista-delle-dipendenze-a-livelli), apri **Modifica mappature delle schede**, scegli **Forma predefinita** accanto al tipo di scheda o al sottotipo, seleziona un oggetto e fai clic su **Salva predefinita**. Se un solo oggetto è idoneo, viene usato automaticamente. Se corrispondono più oggetti, scegliere una forma predefinita mantiene disponibili le altre mappature. Se corrispondono più oggetti, salvare **Nessuna predefinita** lascia la scheda nella notazione standard finché un amministratore non sceglie una forma. Una mappatura del sottotipo esatto prevale su quella per tutti i sottotipi, anche quando i suoi oggetti sono nascosti.

!!! note "Oggetti personalizzati in un file Exchange"
    Un oggetto aziendale personalizzato viene salvato nel file Exchange come **Nota** (un Label), quindi torna come semplice nota con il suo nome. Il suo tipo, la sua icona e il suo colore non vengono conservati. Vedi [Limiti noti](#known-limits).

## La mappatura {#mapping}

La **mappatura** indica a quale concetto ArchiMate corrisponde un tipo di scheda, un sottotipo o un tipo di relazione di Turbo EA. L'editor la legge per decidere quali schede si possono collegare a quale elemento. I tipi di scheda e i sottotipi raggiungono un elemento tramite le mappature dei loro [oggetti aziendali](#enterprise-objects). Ogni tipo di relazione porta una relazione ArchiMate; una relazione porta anche un **flag di direzione** (se impostato, la relazione ArchiMate è disegnata dalla scheda di destinazione verso quella di origine: per esempio «Organizzazione *usa* Applicazione» è una relazione ArchiMate *Serving* dall'applicazione all'organizzazione) e, per Access, un **tipo di accesso**.

!!! note
    La tabella mostra le forme preferite nelle nuove installazioni. Gli aggiornamenti mantengono le mappature e le preferenze esistenti. In **Admin → Metamodello**, **Tipi di card** e **Architecture Studio → Mappatura delle schede** condividono la stessa forma preferita per tutti i sottotipi o per un singolo sottotipo. Vedi [Mappatura ArchiMate](../admin/metamodel.md#archimate-mapping) per un esempio e [Colore del tipo](../admin/metamodel.md#type-color) per l’anteprima della palette. Le mappature dei tipi di relazione si modificano in **Admin → Metamodello → Relazioni**, nella finestra di modifica del tipo di relazione (vedi [Mappatura ArchiMate](../admin/metamodel.md#archimate-mapping)). Usa **Sincronizza** per esaminare una relazione disegnata prima di collegarla all’inventario o creare una relazione.

I nomi degli elementi e delle relazioni sono quelli del formato di scambio dell'Open Group. Un sottotipo senza una mappatura propria eredita la forma del tipo di card a cui appartiene. Per i collegamenti restano disponibili le alternative originarie, tra cui `Assessment` per Value Gate, `Grouping` per Piattaforma e `BusinessActor` per Organizzazione. Una scheda di un sottotipo può essere collegata agli elementi mappati per il suo sottotipo e a quelli mappati per il suo tipo di scheda.

### Tipi di scheda e sottotipi

| Tipo di card | Elemento ArchiMate |
|---|---|
| Obiettivo | `Goal` |
| Obiettivo › Obiettivo di business | `Goal` |
| Obiettivo › Value Gate | `Value` |
| Piattaforma | `TechnologyService` |
| Piattaforma › Digitale | `ApplicationCollaboration` |
| Piattaforma › Tecnica | `TechnologyService` |
| Iniziativa | `WorkPackage` |
| Organizzazione | `Stakeholder` |
| Organizzazione › Unità aziendale | `BusinessActor` |
| Organizzazione › Cliente | `BusinessActor` |
| Organizzazione › Entità giuridica | `BusinessActor` |
| Organizzazione › Regione | `Location` |
| Capacità aziendale | `Capability` |
| Contesto aziendale | `BusinessService` |
| Contesto aziendale › Processo | `BusinessProcess` |
| Contesto aziendale › Flusso di valore | `ValueStream` |
| Contesto aziendale › Percorso del cliente | `BusinessProcess` |
| Contesto aziendale › Prodotto aziendale | `Product` |
| Contesto aziendale › Capacità ESG | `Capability` |
| Processo aziendale | `BusinessProcess` |
| Processo aziendale › Categoria di processo | `BusinessFunction` |
| Processo aziendale › Gruppo di processi | `BusinessFunction` |
| Applicazione | `ApplicationComponent` |
| Interfaccia | `ApplicationInterface` |
| Oggetto dati | `BusinessObject` |
| Componente IT | `Node` |
| Componente IT › Software | `SystemSoftware` |
| Componente IT › Hardware | `Device` |
| Componente IT › SaaS | `TechnologyService` |
| Componente IT › PaaS | `TechnologyService` |
| Componente IT › IaaS | `TechnologyService` |
| Componente IT › Servizio | `TechnologyService` |
| Componente IT › Modello IA | `SystemSoftware` |
| Categoria tecnologica | `Grouping` |
| Fornitore | `BusinessActor` |

### Tipi di relazione

Per una relazione Access, `crud` significa che il tipo di accesso segue i flag Create/Read/Update/Delete della relazione stessa: la sola lettura dà Read, qualsiasi creazione, aggiornamento o eliminazione dà Write, entrambe danno Read/Write e nessuna dà il semplice Access. Le relazioni «succede a» esistono per ogni tipo di scheda che le prevede e corrispondono ad Association, tranne quella di Business Context, che ha una riga propria nella tabella.

| Relazione | Relazione ArchiMate | Nota |
|---|---|---|
| Obiettivo → Capacità aziendale, *migliora* | `Association` | — |
| Piattaforma → Obiettivo, *supporta* | `Influence` | — |
| Piattaforma → Applicazione, *esegue* | `Aggregation` | — |
| Piattaforma → Componente IT, *implementa* | `Aggregation` | — |
| Iniziativa → Obiettivo, *supporta* | `Influence` | — |
| Iniziativa → Piattaforma, *influenza* | `Association` | — |
| Iniziativa → Capacità aziendale, *migliora* | `Association` | — |
| Iniziativa → Applicazione, *influenza* | `Association` | — |
| Iniziativa → Interfaccia, *influenza* | `Association` | — |
| Iniziativa → Oggetto dati, *influenza* | `Association` | — |
| Iniziativa → Componente IT, *influenza* | `Association` | — |
| Organizzazione → Obiettivo, *possiede* | `Association` | — |
| Organizzazione → Iniziativa, *possiede* | `Assignment` | — |
| Organizzazione → Contesto aziendale, *possiede* | `Association` | — |
| Organizzazione → Applicazione, *utilizza* | `Serving` | disegnata dalla destinazione verso l'origine |
| Organizzazione → Componente IT, *possiede* | `Association` | — |
| Applicazione → Capacità aziendale, *supporta* | `Realization` | — |
| Applicazione → Contesto aziendale, *supporta* | `Association` | — |
| Applicazione → Interfaccia, *fornisce / consuma* | `Association` | — |
| Applicazione → Oggetto dati, *CRUD* | `Access` | tipo di accesso dai flag CRUD |
| Applicazione → Componente IT, *utilizza* | `Serving` | disegnata dalla destinazione verso l'origine |
| Componente IT → Categoria tecnologica, *appartiene a* | `Aggregation` | disegnata dalla destinazione verso l'origine |
| Componente IT → Piattaforma, *implementa* | `Aggregation` | disegnata dalla destinazione verso l'origine |
| Interfaccia → Oggetto dati, *trasferisce* | `Association` | — |
| Interfaccia → Componente IT, *utilizza* | `Association` | — |
| Fornitore → Iniziativa, *supporta* | `Association` | — |
| Fornitore → Applicazione, *offre* | `Association` | — |
| Fornitore → Componente IT, *offre* | `Association` | — |
| Contesto aziendale → Capacità aziendale, *è associato a* | `Association` | — |
| Processo aziendale → Capacità aziendale, *supporta* | `Realization` | — |
| Processo aziendale → Applicazione, *è supportato da* | `Serving` | disegnata dalla destinazione verso l'origine |
| Processo aziendale → Oggetto dati, *utilizza* | `Access` | tipo di accesso dai flag CRUD |
| Processo aziendale → Componente IT, *utilizza* | `Serving` | disegnata dalla destinazione verso l'origine |
| Processo aziendale → Processo aziendale, *dipende da* | `Association` | — |
| Processo aziendale → Processo aziendale, *richiama* | `Triggering` | — |
| Processo aziendale → Organizzazione, *appartiene a* | `Assignment` | disegnata dalla destinazione verso l'origine |
| Processo aziendale → Iniziativa, *è influenzato da* | `Association` | — |
| Processo aziendale → Obiettivo, *supporta* | `Influence` | — |
| Processo aziendale → Contesto aziendale, *realizza* | `Realization` | — |
| Obiettivo → Contesto aziendale, *è obiettivo per* | `Association` | — |
| Oggetto dati → Oggetto dati, *è collegato a* | `Association` | — |
| Contesto aziendale → Contesto aziendale, *succede a* | `Triggering` | disegnata dalla destinazione verso l'origine |

Fai clic con il tasto destro su una linea e scegli **Retto** o **Ortogonale**. La linea mantiene il percorso scelto quando sposti un nodo e dopo il salvataggio e la riapertura del diagramma.

## Il file Exchange {#exchange-file}

La barra degli strumenti offre **Esporta come file Exchange** e **Importa un file Exchange**, oltre a **Esporta come SVG** per un'immagine.

- **Esporta** scarica il diagramma come ArchiMate Model Exchange File (`.xml`, formato 3.1).
- **Importa** sostituisce tutto il contenuto del diagramma aperto, dopo una conferma (**Sostituire il diagramma?**). I diagrammi creati con altri strumenti (come Archi) si possono leggere se seguono il formato dell'Open Group.
- Il file XML nativo ArchiMate Exchange può occupare al massimo **10 MiB** (10.485.760 byte UTF-8) per tutte le viste insieme. Lo stesso limite vale per importazione, validazione, anteprima e applicazione della sincronizzazione. I file con dichiarazioni DOCTYPE o di entità vengono rifiutati.
- I [diagrammi DrawIO](diagrams.md) usano un altro formato anche quando scegliete la notazione ArchiMate.

**Cosa non viene mantenuto all'importazione:**

- **Cartelle** (la sezione `organizations`): vengono scartate e l'editor te lo segnala.
- **Note, gruppi e connessioni semplici** provenienti da altri strumenti: le etichette e i contenitori senza un elemento dietro, e le connessioni senza una relazione, vengono ignorati.
- **Tipi di proprietà diversi da string**: ogni definizione di proprietà viene letta come stringa.
- **Altre lingue di un nome**: per ogni elemento, relazione e vista si mantiene un solo nome.
- Altri strumenti potrebbero ignorare le impostazioni del testo per occorrenza, i nomi locali e le posizioni delle etichette delle relazioni. Turbo EA li conserva nei propri file Exchange.

## Verificare il modello

Il pulsante **Verifica il modello** nella barra degli strumenti invia il diagramma corrente al server, che lo convalida secondo le regole di scambio dell'Open Group ed elenca ogni problema trovato (al massimo 100). Ogni messaggio ha un codice; il simbolo `…` rappresenta il nome o l'identificatore interessato:

| Code | Messaggio |
|---|---|
| `too_large` | Il modello XML in UTF-8 supera i 10 MiB. |
| `xml_invalid` | Il modello non è un XML ben formato. |
| `dtd_forbidden` | Le dichiarazioni DOCTYPE e di entità non sono consentite. |
| `wrong_root` | L'elemento radice non è un modello ArchiMate. |
| `missing_identifier` | Un elemento, una relazione o un nodo del diagramma non ha un identificatore. |
| `unknown_element_type` | Tipo di elemento sconosciuto: … |
| `unknown_relationship_type` | Tipo di relazione sconosciuto: … |
| `unknown_access_type` | Tipo di accesso sconosciuto su … |
| `duplicate_identifier` | Identificatore duplicato: … |
| `dangling_source` | La relazione … parte da qualcosa che non esiste. |
| `dangling_target` | La relazione … termina su qualcosa che non esiste. |
| `relationship_not_allowed` | ArchiMate non consente la relazione …: né tra questi due elementi, né da una relazione a sé stessa. |
| `dangling_element_ref` | Il nodo del diagramma … mostra un elemento che non esiste. |
| `dangling_relationship_ref` | La connessione del diagramma … mostra una relazione che non esiste. |
| `connection_endpoint_mismatch` | La connessione del diagramma … non collega i nodi della sua relazione. |

La verifica delle relazioni rifiuta anche una relazione che punta a un'altra relazione, a meno che non sia una Association, Aggregation o Composition. Se non c'è nulla da segnalare, la finestra dice **Nessun problema trovato.**

## Scorciatoie da tastiera

Premi **Scorciatoie da tastiera** nella barra degli strumenti per vedere l'elenco. Fai prima clic sull'area di disegno perché abbia il focus.

| Azione | Scorciatoia |
|--------|-------------|
| Annulla | `Ctrl+Z` |
| Ripeti | `Ctrl+Y` / `Ctrl+Shift+Z` |
| Copia | `Ctrl+C` |
| Incolla | `Ctrl+V` |
| Elimina | `Delete` / `Backspace` |
| Rinomina | `F2` / `Enter` |
| Seleziona tutto | `Ctrl+A` |
| Ingrandisci | `Ctrl++` |
| Riduci | `Ctrl+-` |
| Adatta allo schermo | `Ctrl+0` |

Sulla tavolozza, `Enter` o `Space` su una voce con il focus inserisce quell'elemento.

## Limiti noti {#known-limits}

- **Per ogni file si modifica una sola vista.** Se un file importato contiene più viste, si modifica la prima e le altre vengono mantenute intatte al salvataggio.
- **Le relazioni tra relazioni** (una Association, Aggregation o Composition che punta a un'altra relazione) vengono lette e scritte e il controllo le accetta, ma non vengono disegnate.
- **Disegnare una relazione richiede il mouse.** Con la tastiera si possono inserire gli elementi, ma non collegarli.
- **Gli inserimenti da tastiera si sovrappongono.** Ogni elemento inserito con `Enter` o `Space` finisce al centro dell'area visibile, quindi gli inserimenti successivi si sovrappongono finché non li sposti.
- **Ancora nessuna pubblicazione.** I diagrammi ArchiMate non possono essere pubblicati né incorporati; puoi aprirli da **Diagrammi**, Architecture Studio o una card collegata.
- **Le giunzioni non hanno etichetta.** Una giunzione And o Or è un semplice punto.
- Gli amministratori modificano le [mappature dei tipi di relazione](#mapping) nel metamodello. Le cartelle vengono scartate all'importazione (vedi [Il file Exchange](#exchange-file)) e un oggetto aziendale personalizzato viene salvato come semplice nota (vedi [Oggetti aziendali](#enterprise-objects)).

---

ArchiMate® è un marchio registrato di The Open Group. Turbo EA disegna la notazione ArchiMate e non è certificato da The Open Group.
