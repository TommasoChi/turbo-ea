# Creare la propria estensione

Usa un pacchetto interno firmato per aggiungere funzionalità a questa istanza. Per impostazione predefinita, l’accesso allo Store e alla Community è disabilitato. Un’estensione che contiene codice backend viene eseguita nel processo dell’applicazione. Controlla il codice sorgente e i permessi richiesti prima di considerare attendibile il firmatario.

## Preparare un pacchetto interno

Parti dal [progetto di esempio](https://github.com/TommasoChi/turbo-ea/tree/main/examples/extensions/local-hello). Scegli un nuovo identificativo che inizi con `local-`. Mantieni lo stesso identificativo e la stessa chiave di firma per gli aggiornamenti successivi. Non rinominare i pacchetti installati e non riutilizzare l’identificativo di un altro publisher.

Esegui questi comandi dalla radice del repository in un ambiente di sviluppo isolato. L’esempio usa Python 3.12 e il pacchetto `cryptography`.

```bash
python scripts/extension-tools/teax.py keygen
```

Genera la coppia di chiavi una sola volta. Conserva la chiave privata in un file sicuro fuori dal repository. Sul backend di test registra solo la chiave pubblica in `EXTENSION_LOCAL_PUBLIC_KEYS`. Non includere mai una chiave privata in un’immagine, in un pacchetto, in una schermata o in un commit.

## Verificare, creare e firmare il pacchetto

Imposta `SIGNING_KEY_FILE` sul percorso del file che contiene la chiave privata. Se usi una copia dell’esempio, adatta la directory dei sorgenti e il nome del file di output.

```bash
SRC=examples/extensions/local-hello
python scripts/extension-tools/teax.py lint "$SRC"
python -m pip wheel --no-deps -w "$SRC/wheels" "$SRC/backend"
python scripts/extension-tools/teax.py pack "$SRC" --key-file "$SIGNING_KEY_FILE" --out local-hello-1.0.0.teax
```

## Installare e provare l’estensione

1. Nell’istanza isolata apri **Admin → Estensioni → Installate**. Seleziona il file firmato e controlla l’anteprima.
2. Prima di installare il pacchetto, verifica l’identificativo, la versione, i permessi e le modifiche ai dati esistenti. Se il pacchetto contiene codice backend, riavvia solo il backend di test.
3. Assegna il permesso `ext.local-hello.view` a un ruolo di test. Verifica la pagina con e senza il permesso. In caso di aggiornamento, controlla che le impostazioni e i dati esistenti siano rimasti intatti.

Per informazioni sul manifest, sull’SDK backend 1.23, sull’SDK UI 1.48, sui bridge API e sulla risoluzione dei problemi, consulta [Attendibilità e installazione](extensions.md#self-built-extensions) e la [guida di riferimento per gli sviluppatori](https://github.com/TommasoChi/turbo-ea/blob/main/scripts/extension-tools/AUTHORING.md).

## Pubblicare nella libreria della community {: #publishing-to-the-community-library }

La pubblicazione è facoltativa e indipendente dall’installazione interna. La libreria pubblica rende disponibile ogni versione 48 ore dopo l’accettazione. Un amministratore deve abilitare esplicitamente il catalogo. Un pacchetto di dati può aggiungere solo i dati consentiti. Per utilizzare il codice di un publisher occorre indicare separatamente che quel publisher è attendibile. Vedi [Libreria della community](extensions.md#community-library).

Firma le estensioni complete con la tua chiave. L’identificatore `local-<publisher>--<name>` lega il pacchetto al publisher. Chiedi all’operatore di registrare `<publisher>=<key>` in `EXTENSION_LOCAL_PUBLIC_KEYS` oppure, se le autorizzazioni dalla pagina sono abilitate, condividi l’impronta tramite un canale indipendente. L’amministratore la verifica prima di [autorizzare il publisher](extensions.md#trusting-a-publisher). Autorizzazione e installazione richiedono decisioni separate.

Se la verifica della firma fallisce, controlla configurazione Community, chiave e impronta. Il ritiro può impedire la distribuzione dal catalogo. La revoca della fiducia impedisce nuove installazioni e aggiornamenti con quella chiave. Al riavvio il backend verifica nuovamente le firme e conserva i dati delle estensioni che non può caricare.
