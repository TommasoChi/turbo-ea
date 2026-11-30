# Accesso alla piattaforma

## Login

![Schermata di login](../assets/img/it/24_accesso.png)

Quando si accede alla piattaforma, viene visualizzata la schermata di login dove è necessario inserire il proprio indirizzo email e la password.

**Passaggi per effettuare il login:**

1. Aprite il browser web e inserite l'URL della piattaforma
2. Nel campo **Email**, digitate il vostro indirizzo email registrato
3. Nel campo **Password**, digitate la vostra password
4. Cliccate sul pulsante **Accedi**

**Nota importante:** Il primo utente a registrarsi sulla piattaforma riceve automaticamente il ruolo di **Amministratore**, che consente di configurare l'intero sistema.

## Login con SSO (Single Sign-On)

Se la vostra organizzazione ha configurato SSO, un pulsante **Accedi con [Provider]** appare nella pagina di login sotto il modulo della password. L'etichetta del pulsante mostra il nome del provider configurato (es. "Accedi con Microsoft", "Accedi con Okta", "Accedi con SSO").

**Passaggi per effettuare il login con SSO:**

1. Aprite il browser web e inserite l'URL della piattaforma
2. Cliccate sul pulsante **Accedi con [Provider]**
3. Verrete reindirizzati alla pagina di login del vostro identity provider (es. Microsoft Entra ID, Google Workspace, Okta o il provider OIDC della vostra organizzazione)
4. Autenticatevi con le vostre credenziali aziendali
5. Dopo l'autenticazione riuscita, verrete reindirizzati a Turbo EA e connessi automaticamente

**Note:**

- Se il vostro account non esiste ancora in Turbo EA, verrà creato automaticamente al primo login SSO (se l'auto-registrazione è abilitata) o associato a un invito pre-creato
- Se un amministratore vi ha già invitato tramite email, il vostro login SSO verrà collegato a quell'account e erediterete il ruolo pre-assegnato
- Gli utenti SSO possono comunque avere una password locale impostata come fallback, se configurato dall'amministratore

## Registrazione di nuovi utenti

Se è la prima volta che accedete alla piattaforma, potete registrarvi cliccando su "Registrati". Gli amministratori possono anche invitare utenti dal pannello di amministrazione (vedi [Utenti e ruoli](../admin/users.md)).

## Orientarsi nella navigazione

Dopo l'accesso, la navigazione principale segue questo ordine:

| Menu | Contenuto |
|---|---|
| **Dashboard** | La dashboard e lo spazio di lavoro |
| **Inventario** | Le schede del metamodello |
| **Report** | I report esistenti, con **Costi e licenze** che raggruppa **Costi di realizzazione**, **Costi correnti**, **Licenze** e **Fine vita** |
| **Architettura → Business** | **Catena del valore**, **Percorso del cliente**, **Gestione dei processi aziendali** e **Diagramma di Business** |
| **Architettura → Applicazioni** | **Data Modeller**, **Flusso dati**, le estensioni applicative installate come **What-if Analysis** e **Diagramma applicativo** |
| **Architettura → Tecnologia** | **Diagramma tecnologico** |
| **Architettura → Diagrammi** | La galleria generale dei diagrammi |
| **Gestione progetti → Elenco progetti** | Lo spazio di lavoro Project Master List esistente |
| **Governance** | **Architettura aziendale**, **Rischio** e **Conformità**, oltre alle estensioni di governance installate |

![Menu di navigazione Architettura](../assets/img/it/109_navigazione_architettura.png)

**Percorso del cliente** apre una pagina **In costruzione**. Anche **Flusso dati** resta una pagina per una funzionalità in corso di sviluppo. What-if Analysis compare solo se la relativa estensione è installata e disponibile per il vostro ruolo. I menu e i loro contenuti dipendono dai permessi e dai moduli abilitati; un gruppo vuoto viene nascosto.

Su desktop, aprite un menu e i suoi sottomenu per raggiungere una pagina. Sugli schermi più piccoli, usate il pannello di navigazione ed espandete gli stessi gruppi. **Attività** resta una voce di servizio; **Amministrazione**, le impostazioni dell'account, la ricerca e le notifiche mantengono la loro posizione. Sotto **Governance**, **Architettura aziendale** apre la sezione Governance esistente con principi e decisioni; Rischio e Conformità aprono direttamente le rispettive sezioni.

## Cambio della lingua

La piattaforma supporta otto lingue. Per cambiare la lingua:

1. Cliccate sull'icona del profilo (angolo in alto a destra)
2. Selezionate **Lingua**
3. Scegliete la lingua desiderata:
   - English
   - Español
   - Français
   - Deutsch
   - Italiano
   - Português
   - 中文 (Chinese)
   - Русский (Russian)
