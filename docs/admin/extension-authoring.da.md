# Byg din egen udvidelse

Brug en signeret intern pakke til at føje funktioner til denne instans. Adgang til både Butik og Fællesskab er som standard deaktiveret. En udvidelse med backendkode kører i applikationens proces. Gennemgå kildekoden og de ønskede tilladelser, før du vælger at stole på den, der har signeret pakken.

## Forbered en intern pakke

Tag udgangspunkt i [eksempelprojektet](https://github.com/TommasoChi/turbo-ea/tree/main/examples/extensions/local-hello). Vælg et nyt id, der begynder med `local-`. Brug samme id og signeringsnøgle ved senere opdateringer. Omdøb aldrig en installeret pakke, og genbrug ikke en anden udgivers id.

Kør disse kommandoer fra roden af kodearkivet i et isoleret udviklingsmiljø. Eksemplet bruger Python 3.12 og pakken `cryptography`.

```bash
python scripts/extension-tools/teax.py keygen
```

Generér kun nøgleparret én gang. Opbevar den private nøgle i en sikker fil uden for kodearkivet. Registrer kun den offentlige nøgle i `EXTENSION_LOCAL_PUBLIC_KEYS` på testmiljøets backend. Medtag aldrig en privat nøgle i et image, en pakke, et skærmbillede eller et commit.

## Kontrollér, byg og signér

Angiv stien til filen med den private nøgle i `SIGNING_KEY_FILE`. Hvis du bruger en kopi af eksemplet, skal du tilpasse kildemappen og navnet på outputfilen.

```bash
SRC=examples/extensions/local-hello
python scripts/extension-tools/teax.py lint "$SRC"
python -m pip wheel --no-deps -w "$SRC/wheels" "$SRC/backend"
python scripts/extension-tools/teax.py pack "$SRC" --key-file "$SIGNING_KEY_FILE" --out local-hello-1.0.0.teax
```

## Installer og test

1. Åbn **Admin → Udvidelser → Installerede** på den isolerede instans. Vælg den signerede fil, og gennemgå forhåndsvisningen.
2. Kontrollér id, version, tilladelser og ændringer af eksisterende data inden installationen. Hvis pakken indeholder backendkode, skal du kun genstarte testmiljøets backend.
3. Giv en testrolle tilladelsen `ext.local-hello.view`. Kontrollér siden med og uden denne tilladelse. Ved opdateringer skal du kontrollere, at de eksisterende indstillinger og data er bevaret.

Se [Tillid og installation](extensions.md#self-built-extensions) og [udviklerreferencen](https://github.com/TommasoChi/turbo-ea/blob/main/scripts/extension-tools/AUTHORING.md) for oplysninger om manifestet, backend-SDK 1.23, UI-SDK 1.48, API-broer og fejlfinding.

## Udgiv i fællesskabsbiblioteket {: #publishing-to-the-community-library }

Udgivelse er valgfri og uafhængig af intern installation. Det offentlige bibliotek gør en version tilgængelig 48 timer efter godkendelsen. En administrator skal aktivere kataloget udtrykkeligt. En datapakke kan kun tilføje tilladte data. Hvis du vil bruge kode fra en udgiver, skal du særskilt angive, at du har tillid til den pågældende udgiver. Se [Fællesskabsbibliotek](extensions.md#community-library).

Signér fulde udvidelser med din egen nøgle. Identifikatoren `local-<publisher>--<name>` knytter pakken til udgiveren. Bed operatøren registrere `<publisher>=<key>` i `EXTENSION_LOCAL_PUBLIC_KEYS`, eller del fingeraftrykket via en uafhængig kanal, hvis sidetilladelser er slået til. Administratoren kontrollerer det, før vedkommende [betroer udgiveren](extensions.md#trusting-a-publisher). Godkendelse og installation kræver separate beslutninger.

Hvis signaturkontrollen fejler, skal Community-konfiguration, nøgle og fingeraftryk kontrolleres. Tilbagetrækning kan forhindre distribution via kataloget. Fjernet tillid forhindrer nye installationer og opdateringer med nøglen. Ved genstart kontrollerer backend signaturer igen og bevarer data for udvidelser, den ikke kan indlæse.
