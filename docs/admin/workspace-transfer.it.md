# Trasferimento del workspace

Il Trasferimento del workspace (**Amministrazione → Impostazioni → Migrazione → Trasferimento del workspace**) sposta contenuti tra istanze Turbo EA. Usatelo per promuovere un workspace da Test a Produzione mantenendo le connessioni e le impostazioni di accesso a report e viste di ogni ambiente.

![Trasferimento del workspace](../assets/img/it/58_trasferimento_workspace.png)

## Cosa viene trasferito e cosa resta locale {#what-moves-and-what-stays-local}

| Area | Trasferito nello ZIP | Resta in ogni ambiente |
|---|---|---|
| Dati del workspace | Tipi di card, card, relazioni, costi, licenze, diagrammi, dashboard, dati dei moduli supportati e allegati | Preferiti di card e diagrammi, registro di audit e storico KPI |
| Report salvati e viste dell’inventario | Contenuto e riferimento al proprietario degli elementi pubblici o condivisi. Le nuove copie sono private, con OData disattivato. | Elementi privati, visibilità, destinatari, permessi di modifica, scelte della vista predefinita e pubblicazione OData |
| Utenti | Email, nome visualizzato e ruolo per collegare proprietà e assegnazioni | Password e identità SSO |
| Preferenze del workspace | Valuta, calendario fiscale, formato data, marchio, lingue abilitate, tipi di suggerimento IA e impostazione degli approfondimenti del portafoglio | SSO e relative mappature dei ruoli, email, impostazioni del provider IA, MCP, registrazione autonoma, connessioni e mappature ServiceNow |
| Operazioni locali | — | Credenziali, segreti delle estensioni, indicatori dei processi pianificati e notifiche di aggiornamenti ed estensioni |

Le esportazioni Admin e Ops applicano la stessa politica. Se un report o una vista esiste già nella destinazione, il suo accesso locale resta invariato. Anche i vecchi ZIP seguono le stesse esclusioni all’importazione. Per il ripristino completo seguite la [procedura di backup](operations.md#backup).

[Diagramma del trasferimento del workspace](../superpowers/specs/2026-12-11-workspace-transfer-local-data-design.md#what-travels)

## Cosa è incluso

Il bundle ZIP contiene una cartella di lavoro Excel con un foglio per dominio e una cartella `assets/` per file come allegati e diagrammi:

- **Metamodello** — tipi di carta e tipi di relazione, inclusi tutti i campi personalizzati, sottotipi, sezioni e traduzioni.
- **Configurazione** — ruoli, ruoli stakeholder per tipo, gruppi di tag e tag, campi calcolati, principi EA e regolamenti di compliance.
- **Impostazioni del workspace** — valuta, formato data, marchio di accesso, lingue abilitate, tipi di card per cui sono disponibili suggerimenti IA e attivazione degli approfondimenti del portafoglio.
- **Utenti** — email, nome visualizzato, ruolo e flag di attività (usati per ricollegare proprietà e assegnazioni sul target). Nessuna password né identità SSO.
- **Elementi di costo** — il catalogo delle elementi di costo (chiavi, etichette, traduzioni, flag di archiviazione) e le elementi di costo di ogni Applicazione o Componente IT per anno fiscale.
- **Metriche e tipi di licenza** — i fogli `LicenseMetrics` e `LicenseTypes` (i tipi di ciascuna metrica), e le quantità di licenze di ogni Applicazione o Componente IT per anno fiscale in `CardLicenses`. Un bundle scritto prima dell'esistenza delle metriche di licenza viene convertito all'importazione: le metriche e la metrica di ciascun tipo sono dedotte dai dati delle card nel bundle, e il vecchio campo *Modello di licenza* viene scartato. Un bundle con i nuovi fogli importato in un'istanza più vecchia non viene rifiutato, ma l'istanza più vecchia li ignora.
- **Inventario** — ogni carta (con la sua gerarchia, ciclo di vita e attributi), tag delle carte e relazioni.
- **Contesto delle carte** — stakeholder, collegamenti a documenti, commenti, todo e allegati di file.
- **Dati dei moduli** — BPM (diagrammi di processo, elementi, versioni di flusso e valutazioni), PML (report di stato, budget pianificati, voci di costo, fatture, rischi, attività, WBS e dipendenze), registro dei rischi GRC (rischi, attività e occorrenze di mitigazione e collegamenti alle card), rilevazioni di conformità GRC (con le relative analisi), decisioni architetturali (con collegamenti ai diagrammi a mano libera), Statement of Architecture Work (con le immagini nel testo), diagrammi a mano libera, portali web e sondaggi.
- **Regole di automazione** — le [regole](automations.md) di **Admin > Automazioni**, con le card, le persone, i ruoli e i tag che nominano puntati alle loro copie sulla destinazione. Ogni regola arriva **in pausa**, qualunque fosse il suo stato sull'origine. Una regola già presente sulla destinazione resta com'è. Una regola che nomina qualcosa che la destinazione non ha, o che chiama un host che la destinazione non consente, compare nell'elenco delle cose da correggere e non può essere attivata finché non la si corregge. L'indirizzo completo di un webhook viaggia nel file: trattate il bundle di conseguenza.
- **Report e viste dell’inventario pubblici o condivisi** — il bundle include contenuto e riferimento al proprietario. Le nuove copie sono private. Le copie esistenti conservano le impostazioni di accesso della destinazione.
- **Asset** — gli allegati binari, le immagini nel testo di decisioni e SoAW, l'XML dei diagrammi e BPMN e il logo/favicon viaggiano come file separati all'interno della cartella `assets/` del bundle.

La sezione **Diagrammi** include anche il disegno salvato di **Relazioni tra oggetti di business**. L’importazione conserva le posizioni dei nodi quando le card e le relazioni ricevono nuovi ID nell’istanza di destinazione. Le bozze restano nel browser di chi modifica il disegno. Le rimozioni dall’inventario accodate restano nella sessione di modifica originale.

Il foglio **StakeholderRoles** contiene l'impostazione **Obbligatorio** in `is_required`. Un bundle precedente senza la colonna conserva l'impostazione del ruolo corrispondente nella destinazione. Un nuovo ruolo importato da tale bundle è facoltativo. L'importazione può lasciare ruoli obbligatori vuoti, che compariranno nel dettaglio della qualità.

## Cosa non è mai incluso

I tipi di scheda portano con sé i requisiti di approvazione. Le mappature Draw.io 4.0 includono le eccezioni dei sottotipi, la direzione della relazione e la modalità Access. Viewpoint Studio 3.2, Enterprise Object e forme preferite restano nella destinazione. Un sottotipo locale mappato ma omesso viene conservato. La cronologia delle revisioni Draw.io e le ricevute degli invii nativi restano locali.

Ogni istanza conserva questi dati. Anche i bundle precedenti vengono importati senza modificarli.

- **Preferenze personali** — card e diagrammi preferiti, report privati e viste private dell’inventario.
- **Accesso a report e viste** — visibilità, destinatari, permessi di modifica, scelte della vista predefinita e pubblicazione OData restano su ogni istanza. Le nuove viste hanno OData disattivato.
- **Accesso e connessioni** — SSO, ruoli della directory, registrazione autonoma, MCP, connessione IA, impostazioni email e URL pubblico, connessioni e mappature ServiceNow.
- **Stato delle automazioni** — le impostazioni di Automazioni, gli host webhook consentiti, i segreti di firma, il registro Attività e le card che ogni regola ha già trattato.
- **Credenziali e stato operativo** — password, chiavi API, segreti delle estensioni, indicatori dei processi pianificati e notifiche di aggiornamenti ed estensioni.


- **I risultati delle analisi TurboLens** (analisi dei vendor, cluster di duplicati, valutazioni di modernizzazione, valutazioni di architettura salvate) e lo storico dei KPI della dashboard sono locali all'istanza — rieseguite le analisi sul target. Le rilevazioni di conformità sono l'eccezione e vengono trasferite.
- **Stato locale del browser** — non viene trasferito: l’ordinamento occasionale delle colonne della griglia dell’inventario è nel browser, non nel database. Il layout delle colonne salvato in una vista pubblica o condivisa viene trasferito con la vista.

## Esportazione

1. Aprite **Amministrazione → Impostazioni → Migrazione → Trasferimento del workspace**.
2. (Opzionale) spuntate **Includi carte archiviate** per aggiungere l'inventario archiviato al bundle.
3. Cliccate **Esporta bundle**. Il browser scarica `workspace_export_<timestamp>.zip`.

## Importazione

1. Sull'istanza **target**, aprite **Amministrazione → Impostazioni → Migrazione → Trasferimento del workspace**.
2. Sotto **Importa workspace**, cliccate **Scegli bundle…** e selezionate il `.zip` che avete esportato.
3. Turbo EA analizza il bundle e mostra un'**anteprima dry-run** — una tabella per sezione di quante entità verrebbero create, aggiornate, saltate o sono in conflitto. Nulla viene ancora scritto.
4. Revisionate l'anteprima, poi cliccate **Applica importazione**.

Se il server si riavvia durante un'importazione, lasciate aperta la pagina mentre si riconnette e controlla lo stato del trasferimento. Se segnala un'interruzione, controllate l'area di lavoro di destinazione, fate clic su **Scarta** e caricate di nuovo il file per ottenere una nuova anteprima.

L'importazione è **idempotente**: il metamodello e la configurazione sono abbinati per chiave, le carte per id esterno o per tipo + percorso gerarchico, e gli utenti per email. Reimportare lo stesso bundle è sicuro — le entità già presenti vengono saltate invece che duplicate. I tipi di metamodello built-in esistenti mantengono la loro identità; solo il loro schema modificabile viene unito. Vale anche per le carte archiviate incluse nel bundle: vengono riconosciute invece di essere create di nuovo.

Il disegno salvato di **Relazioni tra oggetti di business** può essere importato in un’istanza di destinazione che non ne ha ancora salvato uno. Se la destinazione ha già un disegno salvato, anche vuoto, l’importazione conserva il disegno e le posizioni della destinazione. Consultate il dettaglio **Riferimenti** per individuare gli oggetti di business o i collegamenti che l’importazione non ha potuto risolvere. Se a destinazione un oggetto di business ha già un’altra applicazione master, la sezione **Relazioni** dei risultati segnala il conflitto e il nuovo collegamento conserva le proprie impostazioni CRUD.

### Come leggere l'anteprima

- **Righe saltate.** Una riga può essere saltata perché gli stessi dati sono già presenti o perché restano locali. Espandete una sezione per vedere i motivi ed eventuali messaggi di conflitto o errore.
- **Avviso di versione.** L'anteprima mostra da quale versione di Turbo EA è stato esportato il bundle e avverte quando differisce dall'istanza che importa. L'avviso è solo informativo — l'importazione viene comunque eseguita — ma esportare e importare sulla stessa versione è la via più sicura.
- **I riferimenti seguono le carte.** Carte, relazioni e tag ricevono nuovi ID interni sulla destinazione. Tutto ciò che vi fa riferimento — le carte e le relazioni disegnate su un diagramma, le carte collegate e i processi chiamati di un flusso di processo, l'ambito e i filtri di un report salvato, i destinatari e le risposte di un sondaggio, il filtro per tag di un portale o di una vista salvata, il link di un'attività — viene tradotto negli ID della destinazione. Espandete una sezione per vedere il dettaglio **Riferimenti**. Una voce contata come *non presente nel pacchetto* indica una carta archiviata o eliminata all'origine e resta invariata; selezionate **Includi carte archiviate** in esportazione per portare con sé le carte archiviate e tutto ciò che vi è collegato.
- Il bundle PML conserva budget pianificato, voci di costo, fatturato effettivo, collegamenti, campi configurati e mapping della timeline. L'anteprima segnala record senza genitore e mappature incompatibili. È possibile assegnare le voci storiche senza budget. Reimportare salta le righe identiche e segnala le differenze. Importi e riferimenti restano esatti.
- **Bundle di una versione precedente.** Un bundle esportato prima di Turbo EA 2.158.13 non contiene ID interni. I suoi diagrammi vengono ricollegati per tipo di carta e nome, usando le carte collegate a ciascun diagramma per distinguere due carte con lo stesso nome; una forma che corrisponde ancora a più carte resta invariata ed è indicata nei messaggi. Gli altri riferimenti di un bundle di questo tipo non possono essere tradotti: se possibile, esportate di nuovo da un'origine con la 2.158.13 o successiva.
- **Riparare un'importazione precedente.** Se avete importato un bundle con una versione precedente e i suoi diagrammi mostrano ora le carte come eliminate, importate di nuovo lo stesso bundle. Le righe ancora esattamente come le ha lasciate la prima importazione vengono riparate e contate come *Righe di un'importazione precedente riparate*; ciò che è stato modificato nel frattempo non viene toccato.

## Dopo l'importazione

- Nelle nuove istanze configurate SSO, email e IA e scegliete se abilitare MCP e registrazione autonoma.
- Gli account esistenti mantengono i propri ruoli. I nuovi account usano il ruolo attivo richiesto oppure Viewer come alternativa. Se non esiste un ruolo alternativo attivo, l’account interessato viene saltato e segnalato. L’importazione conserva gli stati di sistema e archiviazione di Viewer nella destinazione.
- Gli utenti che la destinazione non ha ancora vengono creati **disattivati**, perché le password non vengono mai trasferite. L'anteprima e il risultato dell'importazione indicano quanti sono; attivateli in **Amministrazione → Utenti** secondo necessità.
- **La proprietà segue l’indirizzo email dell’utente.** Controllate l’account corrispondente per le attività assegnate e le nuove copie private di report e viste pubblici o condivisi. Ogni utente conserva nella destinazione i preferiti, i report privati e le viste private già presenti.

## Ripartire da zero

Non esiste una funzione integrata di «annulla importazione». Per reimpostare un'istanza target e reimportare da zero, riavviatela una volta con `RESET_DB=true` (elimina e ricrea tutte le tabelle, poi riesegue il seeding), quindi reimpostate `RESET_DB=false` **prima** del riavvio successivo per non cancellare i dati appena importati.

## Permessi

Il Trasferimento del workspace è protetto da due permessi dedicati, entrambi concessi agli amministratori:

- `admin.export_workspace` — esportare il bundle.
- `admin.import_workspace` — visualizzare l'anteprima e applicare un'importazione.

Solo Admin può importare modifiche all’organigramma di **Organization**, alle relative assegnazioni di stakeholder o ai ruoli di posizione. Workspace Transfer trasferisce i flag dei ruoli di posizione e lo stato dei rami orfani. Se un bundle non include il flag di un ruolo, il ruolo viene importato con il flag disattivato. Un’importazione non può ricollegare un ramo sospeso per l’ereditarietà della visibilità né modificare l’attivazione dei coni di visibilità nella destinazione. Quando i coni saranno disponibili, Admin può riprendere l’ereditarietà di un ramo orfano ricollegandolo esplicitamente a un padre attivo valido nell’organigramma.
