# Elenco principale dei progetti (PML)

Apri **Gestione progetti → Elenco progetti** dalla navigazione principale per seguire schede Iniziativa, budget, rischi, attività e date. Si apre lo spazio di lavoro esistente Project Master List, che riunisce report di stato, dati finanziari e viste Gantt.

La home page ha due schede: **Costi di realizzazione**, la prima e quella su cui si apre, e **Portafoglio**, la bacheca delle iniziative. Un collegamento a `/ppm` senza scheda, o con una scheda sconosciuta, apre Costi di realizzazione; la bacheca Portafoglio si trova in `/ppm?tab=portfolio`.

!!! note
    Il modulo PML può essere abilitato o disabilitato da un amministratore nelle [Impostazioni](../admin/settings.md). Quando disabilitato, la navigazione e le funzionalità PML sono nascoste.

## Costi di realizzazione {: #build-cost }

![Report PML Costi di realizzazione](../assets/img/it/107_ppm_costi_realizzazione.png)

**Costi di realizzazione** mostra quanto costa il portafoglio di iniziative, suddiviso per Provider, con l'importo ERP registrato a fronte. È lo stesso report della voce **Costi di realizzazione** del menu **Report**, che lo apre in `/reports/build-cost` (la voce è nascosta quando PML è disattivato). Il report **Costi di esercizio** dello stesso menu copre solo applicazioni e componenti IT; i due non coincidono di proposito, perché Costi di realizzazione raggruppa per iniziativa.

Il report elenca **solo le iniziative i cui costi puoi vedere**, e solo quelle attive: un'iniziativa archiviata non viene conteggiata. Ogni iniziativa conta solo le **proprie** righe. Un'iniziativa padre non somma le iniziative sottostanti, e la pagina lo segnala sotto le tessere. Ogni totale è la somma delle iniziative elencate nel report. Se non vedi i costi di nessuna iniziativa, il report mostra *Nessuna iniziativa da riportare.* e non dice nulla sugli accessi.

### Barra degli strumenti

- **Tutte le card** — restringe il report alle iniziative che scegli. Sono incluse anche le loro iniziative figlie.
- **Time Travel** — l'anno fiscale, con quello corrente selezionato all'inizio. Offre gli anni che hanno righe (vedi [Anni fiscali](#build-cost-fiscal-years)).
- **Filtri** — i campi dell'Iniziativa e le card collegate, come nella dashboard del Portafoglio, con **Includi card figlie**. I tag non sono offerti. I filtri sono applicati dal server, quindi una cifra e l'elenco che somma sono sempre coerenti.

Usa la barra del titolo per stampare il report o salvarlo come report salvato.

### Anni fiscali {: #build-cost-fiscal-years }

Ogni riga appartiene all'anno in cui è datata: una riga di budget al suo anno fiscale, una riga di costo e il relativo importo ERP alla loro data. Un'iniziativa rientra nell'anno scelto quando ha almeno una riga in quell'anno. Budget e costo non vengono mai mescolati tra anni in un'unica cifra. Gli anni fiscali iniziano nel mese impostato in [Impostazioni](../admin/settings.md#fiscal-year-start).

- **Voci di costo senza data** non appartengono ad alcun anno. Il loro totale è mostrato in una nota: *Voci di costo senza data: …, fuori da ogni anno fiscale*.
- **L'anno di previsione** (l'anno fiscale corrente + 1) è offerto anch'esso. Costo ed ERP mostrano zero, e una nota lo dice.

### Restrizione per Provider

Il filtro **Provider** restringe le righe, non solo le iniziative. Con un Provider scelto, il report mantiene le iniziative collegate a esso e conta solo le righe di quel Provider, così il totale si legge come *quanto va a questo Provider*. Ogni voce di costo ha un **Provider effettivo**: il proprio, o altrimenti quello della riga di budget, cioè il Provider padre.

- Una riga di budget conta quando il suo Provider è uno dei Provider scelti.
- Una riga di costo e il relativo importo ERP contano quando il Provider della loro riga di budget, o il loro Provider effettivo, è uno dei Provider scelti.

Quindi, con un Provider **padre** scelto, contano le sue righe di budget, e anche le righe di costo di quel Provider e dei suoi figli. Con un Provider **figlio** scelto, contano le righe di costo di quel Provider, ma nessuna riga di budget, perché il budget è detenuto dal Provider padre. In quel caso una nota nella pagina lo segnala: il Provider figlio risulta senza budget, e Budget utilizzato e Iniziative oltre budget risultano quindi senza budget. Un Provider che non puoi leggere è mostrato come *Non specificato* e non corrisponde a nulla. Ogni altro filtro seleziona iniziative e mantiene tutte le loro righe.

### Tessere di indicatori

| Tessera | Significato |
|------|---------|
| **Iniziative** | Il numero di iniziative nel report |
| **Budget allocato** | Righe di budget dell'anno |
| **Costo totale allocato** | Costo effettivo delle righe di costo |
| **ERP totale** | Importi ERP delle righe di costo datate nell'anno |
| **Budget utilizzato** | Costo ÷ budget, in percentuale. Con un budget di 0 mostra *n/d* |
| **Budget residuo** | Budget − costo |
| **Iniziative oltre budget** | Iniziative il cui costo è superiore al budget. Con un budget di 0, un'iniziativa con qualunque costo conta come oltre budget |

Una seconda riga fornisce una **stima dell'earned value** per l'intero portafoglio: **CPI**, **EAC** e **Scostamento a completamento**, con le stesse formule della scheda **Budget e costi** di un'iniziativa. Ogni tessera ha una **(i)** con la formula, un esempio svolto e il numero di iniziative escluse. Il CPI del portafoglio è la somma dell'earned value divisa per la somma dei costi, sulle iniziative che hanno un Completamento (0% incluso), un costo e un budget; EAC e scostamento a completamento usano il budget di quelle stesse iniziative. La riga copre le iniziative del report che hanno almeno una riga conteggiata in un qualsiasi anno, e usa i totali cumulativi, quindi non segue l'anno fiscale. Ogni iniziativa conta solo le proprie righe, quindi il CPI di un programma qui può differire da quello nella sua pagina. Se non c'è nulla da calcolare, o con un CPI di 0, una tessera mostra *n/d*.

### Grafici

La vista **Grafici** ha tre grafici. Il sottotitolo di ogni grafico indica la domanda a cui risponde.

- **Dove va il costo, per Provider padre** (ciambella) — il costo totale, suddiviso per Provider della riga di budget. Un costo senza Provider, e un Provider che non puoi leggere, vanno in *Non specificato*, così le fette sommano il costo totale.
- **Quali Provider ricevono i soldi** (barre, ordinate) — il costo totale che riceve ciascun Provider effettivo. Sono mostrati i sei Provider più grandi, il resto è raggruppato come *Altri*.
- **Budget, costo ed ERP per iniziativa** (barre, larghezza piena) — le dieci iniziative con il costo più alto, con i rispettivi importi di budget, costo ed ERP affiancati.

Fai clic su una voce della legenda di un grafico per nascondere o mostrare la sua serie; i totali seguono le serie visibili.

Fai clic su una fetta di una ciambella, su una barra del grafico dei Provider o su una barra del grafico delle iniziative per restringere l'[elenco delle iniziative](#build-cost-list) sottostante a quelle che stanno dietro.

**Note di credito.** Il costo effettivo di una riga di costo può essere negativo. Le tessere e le barre usano gli importi netti. Una ciambella omette ogni fetta il cui netto è zero o inferiore, e una nota sotto elenca quelle fette con i loro importi.

### Vista radar {: #build-cost-radar }

Accanto a **Grafici**, la **Vista radar** mostra lo stesso report come due radar, uno sopra l'altro. **Tabella** apre la [vista Tabella](#build-cost-table). Ogni raggio è un valore del campo scelto, e l'anello esterno è la scala.

![Vista radar dei costi di realizzazione](../assets/img/it/108_ppm_costi_realizzazione_radar.png)

**Dove va il denaro** (il primo radar) confronta i raggi in base alla misura scelta:

- **Assi radiali** — i raggi. Scegli un campo dell'Iniziativa con valori singoli, **Provider** o **Organization**.
- **Misura** — il numero di iniziative, l'importo **Budget**, **Costo** o **ERP**.
- **Serie** — i poligoni colorati. Scegli **Categoria** o un campo a selezione, o un campo calcolato di testo, delle righe di budget e di costo. Ogni serie è impilata sul proprio raggio. Fai clic su una voce della legenda per nasconderla o mostrarla; i raggi seguono le serie visibili.
- **Scala** — **Totale** (la misura sommata su tutti i raggi) o **Subtotale** (il raggio più grande).

**Come è distribuito** (il secondo radar) usa la stessa misura e gli stessi poligoni impilati, con le proprie serie:

- **Assi radiali** e **Misura** — condivisi con il primo radar: cambiarne uno in uno dei due radar cambia entrambi.
- **Serie** — i poligoni colorati. Scegli uno dei campi offerti per i raggi (stessa lista di Assi radiali).
- **Scala** — la propria, **Totale** o **Subtotale**.

Fai clic su un nome di asse, su un poligono o su una barra di un radar per restringere l'[elenco delle iniziative](#build-cost-list) sottostante a quelle che stanno dietro.

Sotto ogni radar, **Min** e **Max** indicano il raggio più basso e quello più alto con il loro valore, e lo **spread** è il massimo diviso per il minimo. Vengono letti solo i raggi sopra zero; i raggi a zero o al di sotto sono elencati sotto il radar. Quando nessun raggio è sopra zero, lo spread mostra *n/d*.

**Regole di conteggio**

- I raggi **Provider** usano il Provider di ogni riga, come nella restrizione per Provider sopra: una riga di budget conta per il proprio Provider, una riga di costo e il relativo importo ERP per il loro Provider effettivo. Nulla viene contato due volte, quindi i raggi sommano la misura.
- I raggi **Organization** collocano ogni iniziativa sotto una sola Organization, la prima a cui è collegata.
- **Numero di iniziative** conta un'iniziativa una volta in ogni serie in cui ha una riga. Un'iniziativa con righe in due serie conta in entrambe, quindi il totale impilato può superare il numero di iniziative.
- Una riga di costo prende i valori della sua riga di budget, e il suo importo ERP prende i valori della sua riga di costo. Una serie per voce di costo mette le righe di budget in *Non specificato*.

Se ci sono meno di tre raggi, un radar non può essere disegnato, quindi al suo posto compaiono barre raggruppate, con la stessa legenda e gli stessi Min e Max.

La vista e i selettori dei due radar sono salvati con il report, così un report salvato si riapre nella stessa vista. Un campo che non esiste più torna al valore predefinito. La selezione della legenda non viene salvata.

### Elenco delle iniziative {: #build-cost-list }

Sotto i grafici e i radar, un elenco mostra le iniziative del report con il loro **Budget**, il **Costo** e l'**ERP** per l'anno, e le loro date. Il nome rimanda alla card. Fai clic su un elemento di un grafico o di un radar per filtrare l'elenco: un chip indica la selezione, e la sua **×** la cancella. Fai di nuovo clic sullo stesso elemento, o cambia vista, per cancellarla anche. La selezione non viene salvata con il report.

### Vista Tabella {: #build-cost-table }

**Tabella** elenca le iniziative del report, una per riga, con **Nome**, **ID** e ogni campo del tipo di card Iniziativa, nell'ordine della pagina della card. I campi di costo compaiono solo se puoi vedere i costi. La tabella scorre in orizzontale. La vista è salvata con il report, e **Reimposta** riporta a Grafici.

!!! tip
    Il piano di un progetto (pacchetti di lavoro, milestone, attività e dipendenze, con i loro riferimenti esterni), i report di stato, i rischi e i commenti alle attività possono anche essere letti e mantenuti da un assistente IA tramite il [server MCP](../admin/mcp.md#available-capabilities), con gli stessi permessi `ppm.view` / `ppm.manage`. Ogni modifica viene prima mostrata in anteprima; pacchetti di lavoro, attività, report e rischi si eliminano solo qui.

## Dashboard del Portafoglio

![Dashboard del Portafoglio PML](../assets/img/it/40_ppm_portafoglio.png)

La scheda **Portafoglio** (`/ppm?tab=portfolio`) è la bacheca principale di PML. Offre:

- **Barra dei KPI** — Il numero di iniziative, il loro budget totale (se i costi vi vengono mostrati) e quante sono In linea, A rischio e Fuori linea sul calendario. I valori seguono il portafoglio: la ricerca, il sottotipo scelto e la sezione **Filtri** li restringono alle iniziative che state guardando
- La vista interna mostra **Pianificato** ed **Effettivo** sulla stessa scala trimestrale. Una sola data appare come indicatore. Le date esatte sono visibili secondo i permessi. Il portafoglio pubblico mostra il piano.
- **Colonna Date** — Accanto a ogni iniziativa, una riga **Piano** con i suoi trimestri e una riga **Effettivo** con le date effettive di inizio e di fine, ciascuna preceduta da un punto del colore della propria barra di Gantt. La riga **Effettivo** compare solo quando l'iniziativa ha date effettive e vi sono mostrate. La colonna **PM** si trova a destra, prima di **Report**.

### Raggruppamento e filtri

Utilizzare la barra degli strumenti per:

- **Raggruppare per** qualsiasi tipo di card correlato (es. Organizzazione, Piattaforma). Un'iniziativa correlata a più card di quel tipo — ad esempio due Applicazioni — viene elencata in ciascuno dei rispettivi gruppi e conta nei totali di ogni gruppo; la barra dei KPI continua a contarla una sola volta
- **Raggruppare per** un sottotipo di iniziativa (es. Programma), elencato in una seconda sezione dello stesso menu, per vedere ogni programma con tutte le iniziative sottostanti (vedi sotto)
- **Filtrare per sottotipo** (Idea, Programma, Progetto, Epic)
- **Cercare** per nome dell'iniziativa
- **Mostrare la gerarchia** per annidare le iniziative di ogni gruppo sotto la loro iniziativa padre (vedi sotto)
- **Sottoraggruppare per sottotipo** per suddividere ogni gruppo per sottotipo (vedi sotto)

Queste impostazioni vengono mantenute nell'URL, quindi l'aggiornamento della pagina conserva la vista corrente e un link che condividete apre lo stesso portafoglio. Il portafoglio ricorda inoltre nel vostro browser la ricerca, il raggruppamento, il sottotipo, le impostazioni della gerarchia e i filtri, e li ripristina quando tornate — dal menu PML, oppure con la freccia indietro dopo aver aperto un'iniziativa. Un link che porta impostazioni proprie si apre con quelle, che diventano le impostazioni ricordate. L'icona **Reimposta predefiniti** nella barra del titolo riporta il portafoglio alle impostazioni predefinite.

#### La sezione Filtri

Sotto la barra degli strumenti si trova una sezione **Filtri**, chiusa la prima volta che aprite il portafoglio così che resti in vista, e in seguito come l'avete lasciata l'ultima volta; mentre è chiusa, un chip nella sua intestazione indica quanti filtri sono attivi. Apritela per restringere il portafoglio, con gli stessi filtri dei report:

- **Card correlate** — mantiene le iniziative collegate alle card che scegliete, per esempio un'Organizzazione o un'Applicazione. **Includi sotto-schede** mantiene anche le iniziative collegate alle card che si trovano sotto una card scelta nella sua gerarchia
- **Tag** — mantiene le iniziative che portano i tag che scegliete
- **Campi** — mantiene le iniziative i cui campi propri (gli attributi del tipo Iniziativa) corrispondono ai valori che scegliete I campi di una sezione che un amministratore ha contrassegnato come **Nascosto dai filtri** non sono mostrati, ma il chip **Aggiungi filtro** in fondo alla riga li elenca, con ricerca per nome del campo o della sezione; un campo aggiunto ha un pulsante **×** che lo rimuove insieme ai suoi valori. **Aggiungi filtro** offre anche campi di testo, numero e data — un codice che contiene del testo, un budget tra due importi, un intervallo di date — e campi di costo per chi può vedere i costi (vedi [Aggiungere campi su cui filtrare](reports.md#add-filter))
- **Stakeholder** — mantiene le iniziative in cui un ruolo stakeholder è ricoperto da una delle persone che scegliete (una selezione per ruolo; **(vuoto)** mantiene le iniziative in cui nessuno ricopre il ruolo). È mostrato solo a chi può vedere chi è assegnato a una scheda e legge le assegnazioni di oggi (vedi [Filtrare per stakeholder](reports.md#stakeholder-filter)). Un link al portafoglio con un filtro Stakeholder mostra tutte le iniziative a un lettore senza quel permesso: per lui il filtro viene ignorato

I filtri attivi vengono mantenuti nell'URL e ricordati insieme al resto del portafoglio, così un link che condividete apre lo stesso portafoglio, e sono elencati nella riga dei parametri di una stampa o di un'esportazione. I campi che avete aggiunto viaggiano nel link e vengono ricordati anch'essi. **Cancella tutto** svuota i valori della sezione Filtri, mantiene i campi aggiunti e lascia invariato il resto della barra degli strumenti; **Reimposta predefiniti** rimuove anche i campi aggiunti.

#### Mostrare la gerarchia delle iniziative

Quando alcune iniziative del portafoglio hanno un'iniziativa padre anch'essa presente nel portafoglio, la barra degli strumenti offre **Mostra gerarchia**. Una volta attivata, ogni gruppo elenca le proprie iniziative come un albero: un'iniziativa figlia compare rientrata sotto il padre, la freccia davanti al nome di un padre comprime o espande il suo sottoalbero e ogni riga mostra il proprio sottotipo, così il ruolo di ciascun livello (per esempio Programma → Progetto → Epic) resta visibile. **Profondità di visualizzazione** limita l'albero ai suoi primi livelli (*Livello 1*, *Livello 2*, … o *Tutti i livelli*).

Il raggruppamento resta prioritario: la gerarchia si annida **all'interno di ogni gruppo**, quindi un'iniziativa il cui padre appartiene a un altro gruppo compare come riga di primo livello del proprio gruppo. I filtri si applicano per primi e l'albero mostra ciò che resta: quando la ricerca o il filtro per sottotipo escludono un padre, le sue figlie salgono al primo livello invece di mantenere il padre come contesto.

![Portafoglio PML con la gerarchia visualizzata](../assets/img/it/101_ppm_portafoglio_gerarchia.png)

#### Sottoraggruppare per sottotipo

**Sottoraggruppa per sottotipo** divide ogni gruppo in un sottogruppo per sottotipo, nell'ordine in cui i sottotipi sono definiti sul tipo Iniziativa, con le iniziative senza sottotipo in fondo. Ogni sottogruppo ha la propria intestazione, si comprime separatamente e ha la propria riga dei totali; i totali del gruppo continuano a comprendere tutte le sue iniziative. L'interruttore non è disponibile mentre la gerarchia è visualizzata, perché l'albero comprende già tutti i sottotipi.

#### Raggruppare per un sottotipo di iniziativa

Il menu **Raggruppa per** ha due sezioni: **Tipi di scheda correlati** e **Sottotipi di iniziativa**, i sottotipi definiti sul tipo Iniziativa. Scegliendo un sottotipo — ad esempio **Programma** — la bacheca mostra un gruppo per ogni iniziativa di tipo Programma. Il programma dà il nome al gruppo ed è **solo la sua intestazione, mai una riga**; il gruppo contiene **tutte le iniziative sottostanti, a qualsiasi profondità** e di qualunque sottotipo, quindi un programma annidato sotto un altro programma è una riga nel gruppo del programma più in alto.

La riga finale del gruppo sostituisce la riga dei totali: porta il nome del sottotipo e mostra il budget, il consuntivo e le date **propri** del programma oppure, se non ne ha, gli importi **derivati** dalle iniziative sottostanti, disegnati con contorno, tratteggiati e in corsivo come descritto in *Aggregare gli importi sulle iniziative padre*. Le iniziative senza alcun programma sopra di sé compaiono in **Non raggruppato**. Un'iniziativa intermedia che non potete vedere, archiviata o non pubblicata da un portale **interrompe la catena**: ciò che sta sotto di essa non viene più raggruppato sotto il programma superiore. **Mostra gerarchia** compare solo quando qualcosa è annidato sotto i figli diretti di un programma, e il filtro per sottotipo non propone il sottotipo di raggruppamento, perché le sue iniziative sono intestazioni e non righe.

#### Aggregare gli importi sulle iniziative padre

Ogni iniziativa mostra i propri importi ogni volta che ne ha: le barre CapEx e OpEx di un padre coprono le righe di budget e di costo registrate sul padre, e la sua barra Gantt le sue date di inizio e fine. Un padre **senza righe di budget proprie** mostra invece il budget delle iniziative sottostanti, e un padre **senza righe di costo proprie** il loro consuntivo; in entrambi i casi la barra è disegnata **a contorno** con importi in corsivo, e il suo tooltip indica quale metà proviene dal basso. Un padre **senza data di inizio né di fine** copre il periodo che va dall'inizio più precoce alla fine più tardiva delle iniziative sottostanti, disegnato come barra **tratteggiata** con trimestri in corsivo. Un tooltip indica in ogni caso quante iniziative sono comprese. Le tre regole sono indipendenti — un programma che detiene il budget mentre i suoi progetti registrano la spesa mostra il proprio budget a fronte del loro consuntivo, e un programma può avere date proprie e mostrare comunque i costi dei suoi progetti — e basta registrare una riga di budget, una riga di costo o una data sul padre perché quella parte torni ai suoi importi. Contano solo le iniziative che potete vedere e, su un portale, quelle che il portale pubblica. I totali di gruppo e la barra dei KPI continuano a sommare solo le righe registrate, così ogni importo è contato una sola volta.

Gli importi derivati esistono solo sulla bacheca PML e sulle schede **Panoramica** e **Budget e costi** dell'iniziativa stessa. Per portare un totale aggregato nell'inventario, nei report o in un portale, definire un campo calcolato che sommi il budget proprio di ogni livello ai totali delle sue figlie: vedere [Aggregare gli importi PML lungo la gerarchia delle iniziative](../admin/calculations.md#rolling-ppm-figures-up-the-initiative-hierarchy). Una modifica PML su una figlia riesegue i calcoli di tutte le iniziative superiori, così il totale del padre si aggiorna subito.

### Stampa ed esportazione

Il portafoglio offre le stesse azioni nella barra del titolo dei report:

- **Stampa / Salva come PDF** — l'icona della stampante stampa il portafoglio così come appare a schermo. La barra delle schede, la barra dei filtri e i popover al passaggio del mouse vengono nascosti, il raggruppamento, il sottotipo e la ricerca attivi e i filtri della sezione Filtri vengono stampati come una riga compatta di parametri e la griglia della timeline non viene più ritagliata, così tutte le colonne entrano nella pagina. Quando la gerarchia o il sottoraggruppamento sono attivi, anche la riga dei parametri lo indica, con la profondità di visualizzazione.
- **Esporta in PowerPoint (.pptx)** — dal menu **⋮**. La prima diapositiva riporta titolo, data e ora di generazione e filtri attivi insieme al portafoglio in qualità da presentazione; i portafogli lunghi proseguono su altre diapositive, tagliate solo tra le iniziative — mai attraverso una riga, un'intestazione di gruppo o una riga dei totali.
- **Esporta in Excel (.xlsx)** — anch'esso dal menu **⋮**. Una riga per iniziativa con gruppo, sottotipo, project manager, date di inizio e fine, i tre indicatori di salute, CapEx/OpEx pianificato ed effettivo e la data dell'ultimo report di stato. Le righe seguono l'ordine sullo schermo; mentre la gerarchia è visualizzata, una colonna **Padre** indica l'iniziativa padre di ciascuna iniziativa. Tre colonne, **Origine del budget**, **Origine dei costi** e **Origine delle date**, indicano se il budget, il consuntivo e le date di una riga sono i suoi o il totale delle iniziative sottostanti. Quando la bacheca è raggruppata per un sottotipo di iniziativa, l'iniziativa che raggruppa è la **prima riga del suo gruppo**, con gli importi mostrati dalla sua riga finale.

## Vista Dettagliata dell'Iniziativa

**Inizio effettivo** e **Fine effettiva** sono campi integrati della scheda Iniziativa. Puoi modificarne o cancellarne i valori. Gli amministratori possono cambiare etichette e posizione nel Metamodel. Le definizioni sono protette dalla cancellazione.

Cliccare su qualsiasi iniziativa per aprire la sua pagina di dettaglio con sette schede:

### Scheda Panoramica

![Scheda Panoramica PML](../assets/img/it/41_ppm_panoramica.png)

La panoramica mostra un riepilogo della salute e delle finanze dell'iniziativa, in una colonna in questo ordine:

- **Descrizione** — Mostrata quando l'iniziativa ne ha una
- **Cronologia** — Date pianificate ed effettive e due tracce sulla stessa scala trimestrale, con l'anello **Completamento** accanto alle date
- **Riepilogo salute** — La data del report, gli indicatori di tempo, costo e ambito e tre testi (riepilogo, risultati, prossimi passi) dell'ultimo report di stato, secondo i permessi di visibilità. **Gestisci** apre l'editor del report di stato per un nuovo report
- **Gestione dei rischi** — I rischi attivi (aperti e in mitigazione): riquadri, una ciambella per fascia di punteggio la cui legenda si clicca per nascondere o mostrare una fascia, un grafico per stato e una mappa di calore compatta. **Gestisci** apre il popup **Gestisci** nella scheda **Rischi**
- **Finanze** — Budget vs. costo per totale, CapEx e OpEx, con lo scostamento (costo meno budget: verde sotto il budget, ambra sopra); mostrate ai lettori che possono vedere i costi

I pulsanti **Gestisci** richiedono il permesso di gestione PML e i diritti di modifica sulla card. La freccia indietro della pagina, nell'intestazione e su un telefono, riporta alla scheda **Portafoglio**.

- **Importi dal basso** — Quando l'iniziativa non ha righe di budget proprie, il budget totale, le barre del budget e la varianza mostrano invece il budget delle iniziative sottostanti: in corsivo, contrassegnati da una freccia ↳, con la traccia del budget a contorno e un tooltip che indica quante iniziative comprendono. Quando non ha righe di costo proprie, il suo consuntivo proviene dal basso allo stesso modo, con le barre della spesa a contorno. I due lati sono decisi separatamente, e la registrazione di una prima riga propria riporta quel lato agli importi propri dell'iniziativa.
- **Sotto questa iniziativa** — Quando l'iniziativa ha iniziative sottostanti, una riga sotto le barre del budget ne indica il numero, il budget e la spesa effettiva sommati e il periodo coperto dalle loro date. È mostrata accanto agli importi propri dell'iniziativa e non vi si somma mai. Quando il budget e il consuntivo provengono già entrambi dal basso, la riga mantiene solo il numero e il periodo delle date.

### Scheda Report di Stato

![Report di Stato PML](../assets/img/it/42_ppm_rapporti_stato.png)

I report di stato mensili monitorano la salute del progetto nel tempo. Ogni report include:

| Campo | Descrizione |
|-------|-------------|
| **Data del report** | La data del periodo di reportistica |
| **Salute del calendario** | In corso, A rischio o Fuori rotta |
| **Salute dei costi** | In corso, A rischio o Fuori rotta |
| **Salute dell'ambito** | In corso, A rischio o Fuori rotta |
| **Riepilogo** | Riepilogo esecutivo dello stato attuale |
| **Risultati** | Cosa è stato raggiunto in questo periodo |
| **Prossimi passi** | Attività pianificate per il prossimo periodo |

Ciascuno dei tre testi è limitato a 250 caratteri. L'editor mostra un contatore e non ne accetta di più.

### Scheda Budget e Costi

![Budget e Costi PML](../assets/img/it/43_ppm_budget_costi.png)

**Budget pianificato** mostra ogni riga con le colonne **Anno fiscale**, **Categoria** (CapEx o OpEx) e **Provider**. Le tabelle scorrono lateralmente quando sono più larghe della pagina. Espandi una riga di budget per vedere le **Voci di costo**, poi espandi una voce per vedere il **Fatturato effettivo**. L'inizio dell'esercizio dipende dalle [impostazioni](../admin/settings.md#inizio-dellanno-fiscale).

Inserisci gli importi di budget, costi, ERP e fatture al netto dell'IVA. Una voce di costo ha un importo Pianificato, uno Effettivo e uno ERP, ciascuno nella propria colonna. Il fatturato effettivo registra fatture già emesse.

- Le tabelle di budget, voci di costo e fatture offrono solo creazione, modifica ed eliminazione.
- Aggiungi una voce di costo dalla riga di budget. Le righe precedenti senza budget sono elencate in **Costi senza budget**.
- Registra data, riferimento e importo della fattura. Se una fattura copre più voci, registra la quota sotto ciascuna voce.
- Ogni voce mostra costo effettivo, fatturato e residuo. Il residuo è il costo effettivo meno il fatturato e può essere negativo. Il budget somma le voci collegate e mostra subtotali per esercizio e categoria.
- Budget, costo effettivo e grafici si basano sugli importi di budget e delle voci di costo. Registrare una fattura modifica solo i dati di fatturazione.

Se configurato, il Provider della riga di budget compare nella colonna **Provider** e viene ereditato dalle voci di costo, che possono scegliere un Provider figlio diretto consentito. Il campo non è ripetuto tra i campi aggiuntivi. Vedi [Configurare Budget e costi](../admin/settings.md#pml-budget-costs) per i campi aggiuntivi e calcolati.

Quando l'iniziativa non ha budget o costi propri, il dato corrispondente può provenire dalle iniziative discendenti visibili. I due lati sono indipendenti; le righe derivate mostrano un trattino per costi collegati e fatturazione. I totali del budget e dei costi aggiornano automaticamente `costBudget`, `costActual` e `costErp` (**Costo ERP**) sulla scheda. Quando esistono voci di costo PML, questi campi diventano di sola lettura.

#### Totali

Una striscia in cima alla scheda riassume il denaro dell'iniziativa per tutta la sua durata:

- **Budget totale** e **Costo totale** — gli importi registrati in Budget pianificato e Voci di costo. Fare clic su **Budget totale** per vedere budget, costo e scostamento suddivisi per **CapEx** e **OpEx**.
- **Scostamento** — costo meno budget, con la sua percentuale sul budget. È verde finché il costo è sotto il budget e ambra sopra. La Panoramica e il Report dell'iniziativa mostrano lo stesso valore.
- **Totale fatturato** e **Da fatturare** — quanto è stato fatturato e il costo non ancora fatturato, ciascuno come percentuale del Costo totale. Contano ogni voce di costo, comprese le spese senza budget, quindi possono superare il piè di pagina di Budget pianificato.

Una seconda riga fornisce una **stima dell'earned value**, costruita dal completamento dell'iniziativa (i suoi pacchetti di lavoro) e dai totali sopra. Ogni riquadro ha una **(i)** con la formula e un esempio svolto con i dati dell'iniziativa:

- **EV** (earned value) = Completamento × Budget
- **CPI** (performance dei costi) = EV ÷ Costo. Sotto 1 la spesa è avanti rispetto al lavoro svolto; sopra 1 è indietro.
- **EAC** (stima a finire) = Budget ÷ CPI
- **Scostamento a finire** = EAC − Budget. Positivo significa uno sforamento atteso (ambra), negativo un risparmio atteso (verde). Ha lo stesso segno dello Scostamento; il metodo classico dell'earned value lo scrive al contrario.

Sono stime: il completamento non è un valore contabile e usano totali sull'intera durata, quindi non seguono l'anno fiscale. Senza pacchetti di lavoro, senza costo o senza budget i riquadri mostrano **n.d.**.

#### Costo per Provider

Sotto la striscia, tre grafici mostrano dove va il denaro:

- **Dove va il costo, per Provider padre** — un ciambellone del Costo totale per Provider della riga di budget. I sei più grandi hanno una fetta propria, il resto è raggruppato come **Altri**; al centro compare il totale delle fette visibili.
- **Quali Provider ricevono il denaro** — barre del Costo totale per Provider di ciascuna voce di costo (il Provider figlio quando ne è selezionato uno), colorate come il loro Provider padre nel ciambellone. I dieci più grandi hanno una barra propria.
- **Fatturiamo man mano che spendiamo?** — una barra **Costo** e una barra **Fatturato**, ciascuna impilata per Provider, rispetto a una linea tratteggiata sul Budget totale. Una fattura conta per il Provider della sua voce di costo.

Fare clic su una voce della legenda per nascondere o mostrare quel Provider; i totali seguono ciò che è mostrato. Un costo senza Provider è mostrato come **Non specificato**, e un Provider che non puoi vedere come **Provider non visibile**, senza il nome, così i grafici continuano a sommarsi al Costo totale. Un Provider il cui costo netto è zero o negativo (ad esempio dopo una nota di credito) è elencato sotto il grafico invece di essere disegnato. Quando per i budget non è configurato alcun Provider, i primi due grafici sono sostituiti da una nota.

Quando l'iniziativa non ha voci di costo proprie e il suo costo deriva dalle iniziative sottostanti, anche Totale fatturato e i tre grafici usano le loro fatture e i loro Provider.

La striscia e i grafici compaiono anche nel popup **Gestisci** che la pagina della card apre sui costi.

### Scheda Gestione dei Rischi

![Gestione dei Rischi PML](../assets/img/it/44_ppm_gestione_rischi.png)

Il registro dei rischi monitora i rischi dell'iniziativa. Ogni rischio ha:

| Campo | Descrizione |
|-------|-------------|
| **Titolo** | Breve descrizione del rischio |
| **Descrizione** | Il rischio per intero |
| **Probabilità** | Punteggio di probabilità (1–5) |
| **Impatto** | Punteggio di impatto (1–5) |
| **Punteggio di rischio** | Calcolato automaticamente come probabilità × impatto |
| **Stato** | Aperto, In mitigazione, Mitigato, Chiuso o Accettato |
| **Mitigazione** | Azioni di mitigazione pianificate |
| **Responsabile** | Utente responsabile della gestione del rischio |

Una barra di riepilogo sopra la griglia conta i **Totale rischi**, quelli in stato **Aperto** e i **Rischi elevati**.

#### La griglia dei rischi

I rischi sono elencati in una griglia costruita come l'[Inventario](inventory.md) e il [Registro dei rischi](risks.md#griglia-del-registro). Il testo non viene mai tagliato: ogni riga mostra il titolo del rischio in grassetto con la sua **descrizione completa** sotto, e la **mitigazione completa**, che vanno a capo su tutte le righe necessarie. Gli indirizzi web nella descrizione e nella mitigazione sono cliccabili.

| Colonna | Mostra |
|---------|--------|
| **Rischio** | Il titolo, con la descrizione sotto |
| **Punteggio di rischio** | Il punteggio come chip colorato, con accanto *probabilità × impatto* (ad esempio **20** *4 × 5*) |
| **Stato** | Il chip dello stato |
| **Responsabile** | Il responsabile del rischio, oppure un trattino |
| **Mitigazione** | La mitigazione pianificata, oppure un trattino |
| *(pulsanti)* | **Modifica** ed **Elimina** |

Anche **Probabilità** e **Impatto** sono disponibili come colonne separate; sono nascoste per impostazione predefinita — attivatele nella scheda **Colonne** del pannello dei filtri.

- **Ordinare** — cliccate sull'intestazione di una colonna. Finché non scegliete un ordinamento vostro, il punteggio più alto viene per primo.
- **Filtrare una colonna** — usate i filtri nelle intestazioni, come nelle altre griglie.
- **Bloccare una colonna** — cliccate sulla puntina nella sua intestazione per tenerla sul bordo sinistro mentre scorrete lateralmente; cliccatela di nuovo per sbloccarla.
- **Riordinare le colonne** — trascinate l'intestazione di una colonna.
- **Ridimensionare una colonna** — trascinate il bordo destro di un'intestazione, oppure fateci doppio clic per adattarla al contenuto; **Ripristina** → **Reimposta larghezze** nella scheda **Colonne** riporta ogni colonna alla larghezza predefinita. Una cella il cui testo è troncato lo mostra per intero al passaggio del mouse; le colonne **Rischio**, **Responsabile** e **Mitigazione** vanno invece a capo.
- **Menu della cella** — cliccate con il tasto destro su una cella (pressione prolungata su un dispositivo touch) per lo stesso menu della cella delle altre griglie.

#### Pannello dei filtri

Il pannello a sinistra ha due schede:

- **Filtri**
    - **Cerca** — cerca nel titolo, nella descrizione, nella mitigazione e nel responsabile.
    - **Stato** — spuntate uno o più chip di stato.
    - **Punteggio di rischio** — le fasce di punteggio **Alto** (15 o più), **Medio** (da 6 a 14) e **Basso** (sotto 6).
    - **Responsabile** — i responsabili presenti nell'elenco, più **Nessun responsabile**.
    - **Cancella tutti i filtri** azzera tutti i filtri in una volta.
- **Colonne** — l'elenco **Ordine delle colonne** (trascinate una riga per spostare una colonna, usate la sua puntina per bloccarla, **Reimposta ordine** per ripristinare l'ordine predefinito) e l'elenco **Colonne visibili** per mostrare o nascondere le colonne, con **Seleziona tutto** per mostrarle tutte. La colonna Rischio e i pulsanti sono sempre mostrati. Quando le colonne visibili differiscono da quelle predefinite, **Reimposta** le ripristina: tutte le colonne tranne Probabilità e Impatto.

Il pannello si riduce a una barra stretta, che mostra quanti filtri sono attivi, e il suo bordo può essere trascinato per ridimensionarlo. Su un telefono il pannello è un cassetto, che si apre con il pulsante dei filtri nella barra degli strumenti.

#### Barra degli strumenti

La barra degli strumenti mostra quanti rischi sono elencati e offre:

- **Raggruppa per** — raggruppa le righe per **Stato**, **Responsabile** o **Fascia di punteggio**.
- **Esporta** — scarica i rischi attualmente mostrati come `.xlsx` (vedi sotto).
- **Importa** — carica rischi da un `.xlsx` (vedi sotto).
- **Aggiungi rischio** — apre la finestra di dialogo per registrare un nuovo rischio.

L'ordinamento, le colonne bloccate, l'ordine delle colonne, le larghezze delle colonne, le colonne visibili, la larghezza del pannello e il raggruppamento vengono ricordati nel vostro browser.

#### Esportare i rischi in Excel

**Esporta** scarica i rischi che la griglia mostra in quel momento — dopo i filtri del pannello, nell'ordine della griglia — come `.xlsx` con una riga per rischio e le colonne **ID rischio**, **Titolo del rischio**, **Descrizione**, **Probabilità**, **Impatto**, **Punteggio di rischio**, **Stato**, **Responsabile** e **Mitigazione**. Il file è anche un file di importazione valido: esportate, modificate in Excel e importatelo di nuovo.

#### Importare i rischi da Excel {: #importing-risks }

**Importa** carica un `.xlsx` per aggiungere o aggiornare i rischi dell'iniziativa. **Scarica modello** nella finestra di dialogo fornisce una cartella di lavoro con le intestazioni corrette e una riga di esempio.

- Una riga con un **ID rischio** proveniente da un'esportazione **aggiorna** quel rischio, e solo i campi che sono cambiati.
- Una riga **senza ID rischio** **crea** un nuovo rischio.
- Un ID rischio che l'iniziativa non ha, o uno usato due volte nel file, **rifiuta** la riga.
- I rischi assenti dal file restano invariati: **l'importazione non elimina mai nulla**.

Prima che venga scritto qualcosa, un'anteprima elenca ogni riga come **Nuovo**, **Aggiornamento** (con i campi che cambiano), **Invariato** o **Rifiutato** (con il motivo), e conta gli avvisi. Le righe rifiutate vengono saltate; il pulsante importa le altre modifiche. Un riepilogo mostra poi quanti rischi sono stati creati, aggiornati e non riusciti.

| Colonna | Regola |
|---------|--------|
| **Titolo del rischio** | Obbligatorio |
| **Probabilità**, **Impatto** | Un numero intero da 1 a 5. Vuoto significa 3 su una riga nuova e lascia il valore invariato in un aggiornamento |
| **Stato** | Aperto, In mitigazione, Mitigato, Chiuso o Accettato. Vuoto significa Aperto su una riga nuova e lascia lo stato invariato in un aggiornamento |
| **Responsabile** | Abbinato per e-mail, poi per nome. Un responsabile che non corrisponde a nessuno, o a più persone, genera un avviso: la riga viene comunque importata e il responsabile resta invariato |
| **Descrizione**, **Mitigazione**, **Responsabile** | Una cella vuota svuota il campo in un aggiornamento |
| **Punteggio di rischio**, qualsiasi altra colonna | Ignorato — il punteggio viene sempre calcolato |

Le colonne vengono riconosciute dalla loro intestazione nella vostra lingua o in inglese. Una colonna assente dal file resta invariata su ogni rischio che il file aggiorna.

### Scheda Attività

![Board Attività PML](../assets/img/it/45_ppm_board_attivita.png)

Il gestore delle attività supporta le viste **board Kanban** e **lista** con quattro colonne di stato:

- **Da fare** — Attività non ancora iniziate
- **In corso** — Attività attualmente in lavorazione
- **Completato** — Attività completate
- **Bloccato** — Attività che non possono procedere

Le attività possono essere filtrate e raggruppate per elemento della Struttura di Scomposizione del Lavoro (WBS). Quando sono raggruppate, ogni pacchetto di lavoro compare come gruppo — compreso uno che non contiene ancora attività, che mostra un suggerimento e un pulsante **Aggiungi attività** che apre la finestra di dialogo dell'attività con quel pacchetto preselezionato. Le milestone compaiono solo quando contengono un'attività. Trascina le card tra le colonne per aggiornare lo stato. Ogni attività supporta:

- Una descrizione, il cui campo nella finestra di dialogo dell'attività cresce mentre si digita — fino a 16 righe, poi scorre
- Livelli di priorità (Critica, Alta, Media, Bassa)
- Assegnatario (con notifica all'assegnazione)
- Date di inizio e di scadenza
- Tag per la categorizzazione
- Commenti per la discussione
- Un **riferimento esterno** (vedi sotto)

#### Riferimento esterno {: #external-reference }

Spesso i team tengono qui la struttura del progetto e l'esecuzione dettagliata in un altro strumento — Jira, Microsoft Planner, Azure DevOps o simili. Un'attività o un pacchetto di lavoro può puntare all'elemento che lo traccia là: nella sua finestra di dialogo compila **Link esterno** con l'indirizzo web dell'elemento (deve iniziare con `http://` o `https://`) e, facoltativamente, **Nome visualizzato** con un'etichetta breve come `PROJ-123`. Un nome visualizzato richiede un link; per rimuovere il riferimento, svuota entrambi i campi (svuotare solo il link cancella anche il nome). Finché il link è valido, il pulsante alla fine del campo lo apre in una nuova scheda.

Il riferimento è mostrato come un link che si apre in una nuova scheda: sulla card di un'attività nella bacheca e nella colonna **Riferimento** del [diagramma di Gantt](#gantt-tab) — il nome visualizzato se presente, altrimenti un'icona di link (passaci sopra per vedere l'indirizzo). Il clic apre l'elemento senza aprire l'attività.

È solo un link: Turbo EA non si connette all'altro strumento, non legge né aggiorna l'elemento e non vi crea nulla. Non fa parte del [report dell'iniziativa](#initiative-report) stampato e non è pubblicato su un portale web. È cosa diversa dall'estensione [Jira Todo Sync](../extensions/jira-todos.md), che rispecchia le attività da svolgere su Jira.

I filtri di visualizzazione (modalità vista, filtro WBS, interruttore raggruppamento) vengono mantenuti nell'URL tra gli aggiornamenti della pagina.

### Scheda Gantt {: #gantt-tab }

![Diagramma di Gantt PML](../assets/img/it/46_ppm_gantt.png)

Il diagramma di Gantt visualizza la tempistica del progetto con:

- **Pacchetti di lavoro (WBS)** — Elementi gerarchici della struttura di scomposizione del lavoro con date di inizio/fine
- **Attività** — Barre di attività individuali collegate ai pacchetti di lavoro
- **Milestone** — Date chiave contrassegnate con indicatori a diamante
- **Barre di avanzamento** — Percentuale di completamento visiva. Un'attività non ha una percentuale propria: il suo riempimento segue lo stato — **Da fare (0%)**, **In corso (50%)**, **Completato (100%)**. Fai clic sul chip percentuale di un'attività per aprire un cursore i cui tre scatti riportano quegli stati; scegliere uno scatto cambia lo stato, e trascinare il riempimento sulla barra dell'attività fa lo stesso. Un pacchetto di lavoro foglia ha un cursore libero a passi del 5%. I pacchetti di lavoro che hanno pacchetti di lavoro figli **o attività** mostrano un chip in sola lettura il cui valore viene calcolato automaticamente dal sottoalbero.
- **Segni trimestrali** — Griglia temporale per orientamento

Interagisci con il diagramma di Gantt:

- **Fai clic sull'intestazione di una colonna** (Titolo, %, Responsabile, Data di inizio, Data di fine o Riferimento) per ordinare l'elenco in base ad essa: crescente al primo clic, decrescente al secondo e di nuovo all'ordine pianificato al terzo. Una freccia accanto all'intestazione mostra l'ordinamento attivo. Gli elementi sono ordinati tra i loro fratelli, quindi un pacchetto di lavoro o un'attività annidati restano sotto il loro genitore. Gli elementi senza responsabile, senza una data propria o senza riferimento esterno vanno in fondo in entrambi i versi, e la riga **+** resta in basso. Riferimento si ordina in base a ciò che la colonna mostra: il nome visualizzato o, se manca, l'indirizzo. La scelta viene memorizzata nel browser. Su un telefono, dove sono mostrati solo Titolo e %, si possono ordinare solo queste due
- **Fai clic su un link nella colonna Riferimento** per aprire il [riferimento esterno](#external-reference) del pacchetto di lavoro o dell'attività in una nuova scheda. Il clic non apre la finestra di dialogo dell'elemento né avvia un trascinamento. La colonna non è mostrata su un telefono
- **Trascina una riga dell'elenco delle attività** per riordinarla: rilasciala sopra o sotto un'altra riga per collocarla lì, oppure su un pacchetto di lavoro per spostarla al suo interno, in fondo. Se la rilasci subito sotto un pacchetto di lavoro aperto, diventa il primo elemento di quel pacchetto; se la rilasci su un'attività, va subito dopo quell'attività. I pacchetti di lavoro restano sempre sopra le attività che condividono il loro genitore, quindi un'attività rilasciata accanto a un pacchetto di lavoro va in cima alle attività di quel genitore. Una milestone non può contenere altri elementi. Finché l'elenco è ordinato per l'intestazione di una colonna, rimuovi prima l'ordinamento.
- **Selettore della scala** — Scegli tra Giorno, Settimana, Mese, Trimestre e Anno; la scelta viene memorizzata nel browser
- **Pulsanti di zoom +/−** — Naviga di un livello alla volta lungo le stesse cinque scale
- **Punti alle estremità delle barre** — Trascina dal punto destro di una barra al punto sinistro di un'altra per creare una dipendenza finish-to-start. Funziona tra pacchetti di lavoro e attività in qualsiasi combinazione. I cicli vengono rifiutati automaticamente. **Fai doppio clic su una freccia** per rimuoverla.
- **La riga +** in fondo all'elenco chiede cosa creare — un pacchetto di lavoro, una milestone o un'attività — così un'attività digitata lì finisce nella scheda Attività.

### Scheda Dettagli della Card

L'ultima scheda mostra la vista completa dei dettagli della card, incluse tutte le sezioni standard.

In **Costi e tempistica** la **Cronologia** viene per prima, con il **Completamento** accanto alle date pianificate ed effettive consentite. **Budget** e **Costo effettivo** sono affiancati con una barra **Budget totale**, per i lettori che possono vedere i costi. Seguono il **Riepilogo salute** e la **Gestione dei rischi**, come nella scheda Panoramica. Vedi [Riepilogo dell'iniziativa](card-details.md#initiative-summary-initiative-cards).

### Report dell'iniziativa { #initiative-report }

![Report dell'iniziativa PML](../assets/img/it/103_ppm_report_iniziativa.png)

La stampa mostra le date pianificate ed effettive visibili, la gerarchia espansa e i subtotali per esercizio. Il totale fatturato dell'iniziativa compare secondo i permessi.

Il pulsante **Report** nell'intestazione dell'iniziativa, accanto al chip del sottotipo (un'icona su un telefono), apre il **Report dell'iniziativa**: un'unica pagina di sola lettura che raccoglie ciò che mostrano le schede, impaginata come gli altri report, con il nome dell'iniziativa come titolo e una freccia indietro per tornare all'iniziativa. I chip **Sezioni** nella barra degli strumenti mostrano o nascondono ciascuna sezione; la prima volta sono tutte visibili e la vostra scelta viene ricordata nel vostro browser:

| Sezione | Cosa mostra |
|---------|-------------|
| **Panoramica** | Riquadri per **Budget totale**, **Costo totale**, **Scostamento** (costo meno budget) e **Completamento**; il **Riepilogo salute** con i tre indicatori dell'ultimo rapporto di stato a colori e a parole, con la data del report e i testi; le barre **Finanze** per totale, CapEx e OpEx; la scheda **Cronologia** con le date pianificate ed effettive visibili, il sottotipo e lo stato dell'iniziativa; e la descrizione. Gli importi presi dalle iniziative sottostanti sono contrassegnati, con una nota che li spiega |
| **Rapporti di stato** | L'ultimo rapporto per intero, con i suoi indicatori, poi i rapporti precedenti in una tabella con data, relatore e indicatori di salute |
| **Budget e costi** | La stessa striscia di totali della scheda (Budget totale, Costo totale, Scostamento, Totale fatturato, Da fatturare e la stima dell'earned value), con la tabella CapEx / OpEx sotto, e i tre grafici **Costo per Provider** con tutte le voci della legenda; poi la gerarchia espansa **Budget pianificato → Voci di costo → Fatturato effettivo**, con subtotali per esercizio |
| **Gestione dei rischi** | Riquadri per **Totale rischi**, **Aperto** e **Rischi elevati**; la **Mappa di calore dei rischi** di probabilità rispetto a impatto, con ogni cella colorata per fascia di punteggio e il numero di rischi che contiene, accanto a un conteggio **Per stato**; poi ogni rischio con il punteggio (e probabilità × impatto), lo stato, il responsabile, la descrizione completa e la mitigazione completa, dal punteggio più alto |
| **Attività e pianificazione** | Una tabella dei pacchetti di lavoro, ciascuno con le sue attività sotto, poi le attività senza pacchetto di lavoro, affiancata da una timeline su scala trimestrale: una barra per ogni pacchetto di lavoro riempita fino al suo completamento, una barra per ogni attività nel colore del suo stato, un rombo per una milestone (come nel diagramma di Gantt), un punto per un elemento con una sola data e una linea per oggi quando cade nell'intervallo. Ogni riga mostra anche l'avanzamento o lo stato e la priorità, e una legenda spiega i simboli |

Per stampare il report o salvarlo come PDF, usate il pulsante **Stampa / Salva come PDF** nella barra del titolo, come in ogni report; apre la finestra di stampa del browser, oppure il foglio di stampa di Safari su iPhone o iPad, dove potete anche salvare come PDF. La pagina viene stampata in orizzontale senza la barra degli strumenti e la navigazione dell'applicazione, con i grafici in formato di stampa, e una riga sotto il titolo riporta il sottotipo, lo stato dell'iniziativa, le date di inizio e fine e il momento in cui il report è stato stampato. Una sezione senza contenuto lo indica.

Per portare il report in una presentazione, scegliete **Esporta in PowerPoint (.pptx)** dal menu **⋮** nella barra del titolo. La presentazione si apre con una diapositiva di titolo che riporta il nome dell'iniziativa, la data in cui è stata generata e il suo sottotipo, lo stato e le date di inizio e fine. Ogni sezione mostrata nella pagina segue su una propria diapositiva, intitolata con il nome della sezione, come immagine della sezione così come la vedete; una sezione lunga prosegue su altre diapositive («Budget e costi — Pagina 2 / 3») e una tabella che continua ripete la propria riga di intestazione. La presentazione segue i chip **Sezioni**: una sezione che avete nascosto, o una senza contenuto, viene esclusa. Mentre la presentazione viene creata, il pulsante del menu mostra un indicatore di caricamento; se l'esportazione non riesce, un messaggio lo segnala e potete riprovare.

Per distribuire un **report dei rischi**, mostrate solo **Gestione dei rischi**.

## Struttura di Scomposizione del Lavoro (WBS)

La WBS fornisce una scomposizione gerarchica dell'ambito del progetto:

- **Pacchetti di lavoro** — Raggruppamenti logici di attività con date di inizio/fine e monitoraggio del completamento
- **Milestone** — Eventi significativi o punti di completamento
- **Gerarchia** — Relazioni genitore-figlio tra elementi WBS
- **Riferimento esterno** — Un link facoltativo all'elemento che traccia il pacchetto di lavoro in un altro strumento come Jira o Planner, con un nome visualizzato facoltativo; impostato nella finestra di dialogo del pacchetto di lavoro e mostrato nella colonna Riferimento del Gantt. Solo un link, mai sincronizzato; vedi [Riferimento esterno](#external-reference)
- **Auto-completamento** — Il completamento viene calcolato automaticamente dalle attività nel sottoalbero di un pacchetto di lavoro: ogni attività conta come 0% (Da fare, Bloccato), 50% (In corso) o 100% (Completato), ponderata per la sua durata in giorni (un giorno quando manca una data), e poi cumulato ricorsivamente fino agli elementi padre. Un pacchetto di lavoro senza alcuna attività al di sotto conserva il valore inserito a mano. La media dei pacchetti di lavoro di primo livello è il progresso complessivo dell'iniziativa — il numero nella scheda Panoramica e la variabile `ppm.completion` che un [campo calcolato](../admin/calculations.md#ppm-data-on-initiative-cards) può mostrare sulla card e in un portale

## Integrazione con i dettagli della card

Quando il PML è attivato, le card **Iniziativa** mostrano una scheda **PML** come ultima scheda nella [vista dettagli della card](card-details.md). Cliccando su questa scheda si accede direttamente alla vista dettagliata PML dell'iniziativa (scheda Panoramica). Questo offre un punto di accesso rapido da qualsiasi card Iniziativa alla sua pagina completa del progetto PML.

Al contrario, la scheda **Dettagli della card** all'interno della vista dettagliata PML dell'iniziativa mostra le sezioni standard senza la scheda PML, evitando la navigazione circolare.

## Permessi { #permissions }

| Permesso | Descrizione |
|----------|-------------|
| `ppm.view` | Visualizzare il dashboard PML, il diagramma di Gantt e i report delle iniziative, e leggere le card Iniziativa. Concesso a tutti i ruoli per impostazione predefinita |
| `ppm.manage` | Creare e gestire report di stato, attività, budget, voci di costo, rischi ed elementi WBS, sulle iniziative in cui lo consentono anche i permessi di scheda indicati sotto. Concesso ai ruoli Admin e PPM Manager |
| `reports.ppm_dashboard` | Visualizzare il dashboard del portafoglio PML. Concesso a tutti i ruoli per impostazione predefinita |

Si applicano due livelli. Il permesso applicativo apre una funzione; il permesso di scheda dice su quali iniziative si applica. Una scheda che non puoi leggere non esiste per te.

- **Gestire** report di stato, rischi, attività e Gantt richiede `ppm.manage` **e** diritti di modifica sulla scheda (`inventory.edit` o un ruolo di stakeholder con **card.edit**).
- I costi (righe di budget, voci di costo, fatture) si scrivono con `ppm.manage` **e** diritti di modifica dei costi sulla scheda (`costs.edit` o un ruolo di stakeholder con **card.edit_costs**), e i costi devono essere visibili.
- Un utente senza accesso ai costi (`costs.view`, o un ruolo di stakeholder con **card.view_costs**) non vede **alcun importo** sull'iniziativa: righe, descrizioni, anni, fornitori e date restano, mentre importi, totali, subtotali, aggregazioni e valori personalizzati calcolati o numerici vengono omessi. La scheda **Budget e costi** è nascosta, senza messaggio, e il portafoglio non mostra cifre. Il report Costi di realizzazione elenca solo le iniziative di cui puoi vedere i costi.
- Le route delle fatture rispondono «non trovato» (404) a un utente senza accesso ai costi.
- Moderare (modificare o eliminare) i commenti altrui richiede diritti di modifica sulla scheda.
- I pulsanti Gestisci dell'iniziativa seguono questi diritti, e il pulsante **Gestisci** dei costi nella pagina della scheda richiede `ppm.manage` e diritti di modifica dei costi: un utente che si limita a vedere i costi non lo vede.

| Funzione | Permessi richiesti |
|---|---|
| Vedere la scheda (dati generali) | `card.view` |
| Vedere i costi della scheda | `card.view` + `view_costs` |
| Vedere PML senza costi (report di stato, rischi, attività, Gantt) | `card.view` + `ppm.view` |
| Vedere i costi PML (budget, voci di costo, fatture, importi) | `card.view` + `view_costs` + `ppm.view` |
| Modificare i dati della scheda | `card.view` + `card.edit` |
| Modificare PML senza costi | `card.view` + `card.edit` + `ppm.view` + `ppm.manage` |
| Modificare i costi PML | `card.view` + `view_costs` + `edit_costs` + `ppm.view` + `ppm.manage` |
| Produrre il report dei costi | `ppm.view`; elenca solo le schede con `card.view` + `view_costs` |
| Aprire le pagine PML | `ppm.view` |

`view_costs` è `costs.view` o **card.view_costs**; `edit_costs` è `costs.edit` o **card.edit_costs**. Per Applicazioni e Componenti IT le voci di costo annuali si modificano con `card.view` + `view_costs` + `edit_costs`, senza permessi PML.

Il ruolo di stakeholder **Controller dei costi** legge l'iniziativa con i suoi report di stato, rischi e Gantt e modifica solo i costi; assegna ai suoi titolari il ruolo applicativo **PPM Manager**. Un Responsabile o un Responsabile progetto IT continua a gestire l'iniziativa e i suoi costi. **Nel budget** nella Timeline protetta richiede anch'esso la visibilità dei costi.
