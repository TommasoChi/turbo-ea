# Automatiseringer

**Automatiseringer** (**Administration > Automatiseringer**) gør det muligt for en administrator at skrive **regler**, der holder inventaret i orden uden at nogen skal huske det: *når* der sker noget med et kort, *hvis* kortet ser ud på en bestemt måde, *så* gør man noget ved det.

![Automatiseringer: listen over regler](../assets/img/da/124_admin_automations.png)

## Hvad en regel er

En regel handler om en korttype eller om [undersøgelser](#regler-om-undersgelser), og den har tre dele:

| Del | Spørgsmål den besvarer | Eksempel |
|-----|------------------------|----------|
| **Når** | Hvad starter reglen? | En applikation opdateres |
| **Hvis** | Hvilke kort vedrører den? | Ingen er Technical Owner |
| **Så** | Hvad skal der ske? | Oprette en risiko og en opgave |

Siden viser hver regel som en sætning i klartekst, så du kan læse, hvad den gør, uden at åbne den.

Eksempler på, hvad regler bruges til:

- Oprette en opgave til den person, der oprettede en applikation uden forretningsevne
- Oprette en risiko for en aktiv applikation uden Technical Owner
- Oprette en beslutning som kladde, når en applikation går ind i udfasningen
- Markere alle kort, der ikke er gennemgået i et år
- Spørge ejerne af forretningskritiske applikationer, hvis datakvalitet er lav
- Minde de personer, der ikke har svaret på en undersøgelse

## Hvem der må hvad

Tre tilladelser, der angives under **Administration > Brugere og roller**:

| Tilladelse | Hvad den giver adgang til |
|------------|---------------------------|
| `automations.view` | Se reglerne og siden **Aktivitet** |
| `automations.manage` | Oprette, redigere, teste, slå til, køre og slette regler; ændre indstillingerne |
| `automations.grant_roles` | Skrive regler, der tildeler eller fjerner en interessentrolle, så personer får rollens korttilladelser (også adgang til omkostninger) |

Som standard er det kun rollen **Administration**, der har disse tilladelser.

!!! warning "En regel kan ændre ethvert kort, den passer på"
    En regel handler med systemets myndighed, ikke med myndigheden hos den person, der skrev den. Den, der har `automations.manage`, kan derfor skrive en regel, der ændrer kort, de kun kan læse. Giv kun denne tilladelse til personer, du har tillid til for hele inventaret. `automations.grant_roles` er adskilt, fordi en interessentrolle giver den person, der får den, tilladelser på kortet.

To begrænsninger gælder for en person, der har `automations.manage`, men ikke ser alt:

- **Skjulte kort.** Hvis din rolle skjuler nogle kort for dig, kan du læse regler, teste dem (undtagen [regler om undersøgelser](#regler-om-undersgelser)), slå dem fra og slette dem, men du kan ikke gemme en regel, slå en til, køre en nu, lade en handle igen eller ændre indstillingerne: en regel kører på hvert kort af sin type, også de kort, du ikke kan se.
- **Omkostninger.** En betingelse på et omkostningsfelt kræver tilladelsen til at se omkostninger. En handling, der skriver i et omkostningsfelt, kræver også tilladelsen til at ændre omkostninger. Uden dem kan du læse en sådan regel, slå den fra eller slette den, men du kan ikke gemme, teste, slå til eller køre den.

En regel fortsætter med at køre, når dens forfatter mister tilladelsen eller forlader virksomheden: Tilladelsen afgør, hvem der må skrive regler, ikke om en gemt regel kører. Det samme gælder, når du senere skjuler kort for en rolle: De regler, dens medlemmer gemte tidligere, forbliver aktive og kører på hvert kort. Gennemgå disse regler, når du begrænser en rolle.

En regel kan nævne et bestemt kort, for eksempel det overordnede kort, som et kort skal flyttes under. Når du åbner en regel, der nævner et kort, du ikke må læse, viser editoren **Et kort, du ikke kan se** i stedet, uden kortets navn. Du kan lade det stå eller erstatte det med et kort, du må læse.

En regel, der nævner et kort eller en person, som siden er slettet, viser det på listen over ting, der skal rettes, og kan ikke slås til, før du erstatter det. Et arkiveret kort og en deaktiveret person tæller stadig som til stede.

Oprettelse, redigering, til- og frakobling og sletning af en regel registreres i [sikkerheds- og administrationsloggen](audit-log.md). Posten for en redigering angiver, hvem der ændrede hvilken regel og hvilken del af den: udløseren, en betingelse, en handling, rækkefølgen af handlinger eller en indstilling. Den viser ikke de gamle og nye værdier.

## Oprettelse af en regel

1. Åbn **Administration > Automatiseringer** og klik på **Ny regel**
2. Giv reglen et navn
3. Udfyld de tre trin: **Når**, **Hvis**, **Så**
4. Klik på **Gem**

En ny regel gemmes **På pause**. Den gør ingenting, før du slår den til.

![Automatiseringer: en regel åbnet i editoren](../assets/img/da/125_admin_automations_editor.png)

Ved siden af trinene viser **Med enkle ord** den sætning, reglen læses som, og en liste over det, der stadig skal rettes. Klik på et punkt på listen for at hoppe til dets felt. En regel med noget at rette kan gemmes, men ikke slås til.

### 1 · Når

Under **Vedrører** vælger du en korttype eller **Undersøgelser** (se [Regler om undersøgelser](#regler-om-undersgelser)). Vælg derefter, hvad der starter reglen:

| Den starter | Betydning |
|-------------|-----------|
| **Ved oprettelse** | Et kort af denne type oprettes |
| **Ved opdatering** | Et kort af denne type ændres. Du kan begrænse det til en ændring af bestemte felter |
| **Ved arkivering** | Et kort af denne type arkiveres |
| **Ved gendannelse** | Et arkiveret kort af denne type gendannes |
| **Når en relation tilføjes** | En relation af den valgte relationstype tilføjes et kort af denne type |
| **Når en relation fjernes** | En relation af den valgte relationstype fjernes fra et kort af denne type |
| **Når en opgave fuldføres** | En opgave, der er knyttet til et kort af denne type, markeres som udført |
| **Efter en tidsplan** | På faste tidspunkter: hver time, dag, uge, måned eller kvartal |

For en plan vælger du, hvor ofte og på hvilket tidspunkt, og editoren viser den næste kørsel i din egen tidszone og i UTC. **Avanceret** viser det underliggende udtryk med fem felter til tilfælde, som formularen ikke dækker. Planer kører i UTC.

Hvis du ændrer korttypen, ryddes betingelserne og handlingerne, fordi de afhænger af typens felter. Editoren spørger først.

### 2 · Hvis

Betingelser afgør, hvilke kort reglen vedrører. En regel uden betingelser vedrører alle kort af typen.

- Hver betingelse sammenligner én ting ved kortet med en værdi: et felt, livscyklussen, undertypen, godkendelsesstatus, datakvaliteten, en interessentrolle (*har ingen*, *har nogen*), en relation (*har ingen*, *har mindst én*), mærkater, slutdatoen for livscyklussen eller hvor længe siden kortet blev ændret.
- Betingelser kombineres med **Alle disse** eller **En af disse**.
- **Tilføj gruppe** indlejrer et andet sæt betingelser i det første, for eksempel *alle disse: status er Godkendt, og en af disse: A eller B*. Grupper kan kun indlejres ét niveau dybt.

### 3 · Så

Handlinger køres i den viste rækkefølge; brug pilene til at ændre rækkefølgen. En regel kan have op til 25.

| Handling | Hvad den gør |
|----------|--------------|
| **Sæt et felt** | Skriver en værdi i et af kortets felter |
| **Ryd et felt** | Tømmer et felt |
| **Sæt en livscyklusdato** | Sætter datoen for en livscyklusfase |
| **Sæt undertypen** | Ændrer kortets undertype |
| **Sæt det overordnede kort** | Flytter kortet under et andet kort |
| **Sæt navnet** | Omdøber kortet |
| **Opdater beskrivelsen** | Erstatter beskrivelsen |
| **Ændr mærkater** | Tilføjer eller fjerner mærkater |
| **Opret et relateret kort** | Opretter et nyt kort og relaterer det til dette |
| **Tilføj en relation** | Relaterer kortet til et eksisterende kort |
| **Arkiver kortet** | Arkiverer kortet |
| **Tildel en person** | Giver en person en rolle på kortet (kræver `automations.grant_roles`) |
| **Fjern en person** | Fratager en person en rolle (kræver `automations.grant_roles`) |
| **Opret en opgave** | Opretter en opgave knyttet til kortet, til en person, du angiver, eller til den, der har en rolle |
| **Opret en risiko** | Opretter en risiko i risikoregistret, knyttet til kortet |
| **Opdater en risiko** | Ændrer den risiko, som reglen tidligere oprettede for det samme kort |
| **Udkast til en beslutning** | Opretter en arkitekturbeslutning som kladde. En regel underskriver aldrig en beslutning |
| **Underret personer** | Sender en notifikation til de personer, du vælger (se [Underret personer](#underret-personer)) |
| **Send en undersøgelse** | Beder indehaverne af interessentroller om at gennemgå felter på de kort, der matcher (se [Send en undersøgelse](#send-en-undersgelse)). Kun for en regel, der kører efter en plan |
| **Mind personerne** | Minder de personer, der ikke har svaret på en undersøgelse (se [Regler om undersøgelser](#regler-om-undersgelser)). Kun for en regel om undersøgelser |
| **Kald et andet system (webhook)** | Sender kortet til en adresse i et andet system over HTTPS (se [Kald et andet system](#kald-et-andet-system)) |
| **Stop** | Afslutter reglen her for dette kort |

Tekster, for eksempel en opgaves titel, kan indeholde pladsholdere som `{{card.name}}`, der udfyldes med kortets værdier, når reglen handler. En pladsholder for et omkostningsfelt efterlades tom, fordi teksten kan læses af personer, der ikke må se omkostninger.

Når en handling har brug for en person, kan du nævne en bruger eller pege på en, kortet allerede kender: den, der oprettede kortet, den, der sidst ændrede det, eller indehaverne af en interessentrolle. Viser det sig, at ingen passer, træder **Reserveperson** fra indstillingerne i stedet.

### Underret personer

**Underret personer** modtager en eller flere modtagere, en titel og en besked. En modtager kan være en bruger, du nævner, eller en person, kortet allerede kender, for eksempel indehaverne af en interessentrolle.

![Automatiseringer: handlingen Underret personer](../assets/img/da/128_admin_automations_notify.png)

En regel oversvømmer ingen med notifikationer:

- Når en regel kører over mange kort på én gang (en plan, den nattlige kontrol, **Kør nu**), modtager hver person **én** notifikation, der lister kortene.
- Når en regel reagerer på ændringer, efterhånden som de sker, sendes den første notifikation med det samme. Det, der følger i de næste minutter, holdes tilbage og sendes samlet som ét **resumé**. Hvor lang tid det er, bestemmes af indstillingen **Gruppér notifikationer for (minutter)**. En import, der ændrer 300 kort, sender derfor først én notifikation og derefter ét resumé pr. periode, aldrig 300.

Et resumé åbner sine detaljer i appen: reglen og ét chip pr. kort. Til det bruges handlingens **Titel på resumé**; den kan indeholde `{{rule.name}}`, `{{count}}` og `{{cards}}`.

En person får kun besked om kort, de må læse: Et kort, de ikke kan læse, udelades fra resuméet, og en notifikation, der kun handler om sådanne kort, sendes ikke. Et resumé, der allerede er leveret, forlader personens liste, når et af dets kort senere slettes eller skjules for dem. En notifikation nævner aldrig et andet kort, så pladsholdere for de to ender af en relation tilbydes ikke her. Hver person afgør i sine [notifikationsindstillinger](../guide/notifications.md#notifikationsprferencer), om **Meddelelse om automatisering** når klokken, deres indbakke eller ingen af delene; e-mail er slået fra som standard.

### Send en undersøgelse

**Send en undersøgelse** får en regel til at sende en [undersøgelse](surveys.md) om de kort, den matcher, for eksempel hvert kvartal om de applikationer, der ikke er fuldt dokumenteret. Den tilbydes kun til en regel, der kører **Efter en tidsplan**, og en regel kan kun have den én gang. En sådan regel kan højst køre én gang om dagen.

![Automatiseringer: handlingen Send en undersøgelse](../assets/img/da/129_admin_automations_survey.png)

Du udfylder:

- **Undersøgelsens navn**, **Besked** og **Beskrivelse**. De kan bruge reglens navn og dagens dato, men ingen kortværdier og ingen tal, fordi den samme tekst sendes til alle.
- **Roller der skal spørges**: de interessentroller, hvis indehavere bliver spurgt.
- **Felter der skal gennemgås**: op til 20 felter på korttypen, hver sat til **Bekræft** eller **Opdater**. Omkostningsfelter tilbydes ikke.

En kørsel sender **én** undersøgelse for alle sine kort, op til 500. Hver person spørges kun om kort, de kan åbne, og kun hvis deres konto er aktiv og ikke er udløbet. Hver person får én notifikation, uanset hvor mange kort de spørges om. Et kort uden nogen at spørge udelades. Når ingen kan spørges om nogen af de matchede kort, sendes der ingen undersøgelse; med **Handl én gang pr. kort** tæller disse kort som håndteret og spørges ikke senere, før de holder op med at matche betingelserne, eller du bruger **Lad den handle igen**.

Undersøgelsen er en almindelig undersøgelse uden forfatter: Du følger svarene, anvender dem og lukker den under **Administration > Undersøgelser**. En regel lukker aldrig en undersøgelse og anvender aldrig et svar.

**Mere end 500 kort.** Kortene ud over de første 500 røres ikke: Ingen af reglens handlinger køres på dem, og de venter på næste kørsel. En regel med **Handl én gang pr. kort** slået fra møder de samme første 500 hver gang, så indsnævr dens betingelser.

**Når undersøgelsen ikke kan sendes.** Aktiviteten viser, hvorfor. Med **Handl én gang pr. kort** slået til sender den næste kørsel undersøgelsen og gentager ingen af reglens øvrige handlinger. Et kort, der på det tidspunkt ikke længere matcher betingelserne, spørges ikke. En regel med **Handl én gang pr. kort** slået fra kører alle sine handlinger igen, som den altid gør.

!!! warning "Lad ikke en undersøgelsesregel ændre det felt, dens betingelser læser"
    Hvis en anden handling i samme regel allerede har fjernet et kort fra reglens egne betingelser (for eksempel ved at udfylde det felt, betingelsen forventer tomt) og undersøgelsen derefter ikke kan sendes, spørges det kort **ikke**. Du kan stadig sende en undersøgelse manuelt.

**Rul tilbage** af kørslen i [revisionsloggen](audit-log.md) lukker undersøgelsen og trækker de anmodninger tilbage, som ingen endnu har besvaret. Svar, der allerede er givet, bevares. Notifikationer, der allerede er sendt, tilbagekaldes ikke.

### Kald et andet system

**Kald et andet system (webhook)** sender kortet til en adresse i et andet system, for eksempel et indkøbsværktøj eller en chatkanal, som en HTTPS-`POST` med en JSON-body. Den er slået fra, indtil en administrator angiver de **tilladte værter** under [Indstillinger](#indstillinger).

![Automatiseringer: siden Indstillinger med de tilladte værter og signeringshemmelighederne](../assets/img/da/130_admin_automations_settings.png)

Du udfylder **Adressen** og, hvis du vil, en **Signeringshemmelighed**.

**Hvor et kald må hen.**

- Kun til en `https://`-adresse, hvis vært er blandt de tilladte værter. Listen indeholder værtsnavne uden port: at tillade en vært tillader alle dens porte.
- Kun til offentlige adresser. En vært, der slås op til en privat, loopback- eller anden intern adresse, afvises, så en regel ikke kan nå de systemer, der ligger ved siden af Turbo EA.
- Kun til en server, hvis certifikat er udstedt af en offentlig certifikatudsteder.
- En omdirigering følges ikke, og det andet system har 10 sekunder til at svare. Ethvert svar med status 2xx tæller som leveret; kun statuskoden læses.
- Kaldet forlader serveren direkte og ignorerer `HTTPS_PROXY`. Webhooks virker derfor ikke på en server, der kun kan nå internettet via en proxy.

**Hvad der sendes.**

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

- `card` indeholder også referencen og aliaset. Det indeholder aldrig omkostnings- eller licensværdier, personer, forælderen eller andre kort. En regel om undersøgelser sender i stedet `survey`, med de værdier, dens betingelser kan læse.
- `changes` lister de ændrede felter med gammel og ny værdi, når reglen startede på en opdatering, uden omkostnings- og licensværdier; ellers er det `null`.
- `trigger` er det, der startede reglen; en planlagt kørsel, den nattlige kontrol og **Kør nu** sender `schedule`.
- `fire_key` navngiver reglen, kortet og tidspunktet for matchet, så to kald kan bære den samme. Det andet system kan bruge den til at genkende et kald, det allerede har modtaget.
- En body over 200.000 bytes indeholder kun kortets id og navn, og ingen ændringer.

**Signering.** Med en signeringshemmelighed har kaldet headeren `X-Signature-256`: `sha256=` efterfulgt af HMAC-SHA256 af den rå body, nøglet med hemmeligheden. Det andet system kontrollerer den sådan:

```python
import hashlib, hmac

def is_from_turbo_ea(secret: str, raw_body: bytes, header: str) -> bool:
    digest = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, header)
```

En regel, hvis hemmelighed er slettet, fejler i stedet for at sende et usigneret kald.

!!! warning "Et mislykket kald gentages ikke"
    Når kaldet fejler, tæller kortet stadig som håndteret, Aktivitet forklarer hvorfor, og handlingerne efter det kører ikke: placér webhooken **til sidst**. For at sende den igen bruger du **Lad den handle igen**, eller **Kør nu** med **Medtag kort, den allerede har handlet på**.

**Når det andet system ikke svarer.** Efter tre kald i træk uden svar lades værten være i fem minutter, uanset port. En ændring i dette tidsrum tæller som et mislykket kald. En kørsel over mange kort (en tidsplan, den nattlige kontrol, **Kør nu**) stopper i stedet, og de kort, den ikke nåede, venter på næste kørsel; efter **Kør nu** med **Medtag kort, den allerede har handlet på** skal du starte den igen. En vært, der svarer, men langsomt, lades ikke være: hvert kort kan tage op til 10 sekunder. Imens venter de regler, en ændring starter, og de andre planlagte regler venter også.

**Ét kald pr. kort.** En regel, der reagerer på ændringer, laver ét kald for hvert kort: sæt den på pause før en stor import.

!!! warning "Læg ikke en adgangskode i adressen"
    Personer, der kan administrere regler, ser hele adressen, og en [overførsel af arbejdsområde](workspace-transfer.md) medtager den i filen. Personer, der kun kan se regler, ser kun værten. For at bevise, hvor et kald kommer fra, bruger du en signeringshemmelighed. Aktivitet viser værten og statuskoden for et mislykket kald, aldrig svarteksten.

### Flere valgmuligheder

- **Handl én gang pr. kort** — reglen handler på et kort én gang og lader det derefter være, indtil kortet holder op med at matche betingelserne. Når det matcher igen senere, handler reglen igen. Denne indstilling er slået til som standard, og den er det, der forhindrer en regel i at oprette den samme opgave, hver gang et kort redigeres.
- **Tjek igen hver nat** — for regler, der starter, når et kort oprettes eller opdateres: hver nat kl. 03:00 UTC kontrollerer reglen også alle kort af typen. Brug det til betingelser, der bliver sande med tiden og ikke via en redigering, for eksempel *livscyklussens slutdato inden for 90 dage*.
- **Beskrivelse** — en note til dine kolleger om, hvorfor reglen findes.

## Regler om undersøgelser

En regel kan handle om selve undersøgelserne i stedet for kort: vælg **Undersøgelser** under **Vedrører**. Den kontrollerer hver **aktiv** undersøgelse, op til 200 pr. kørsel, nyeste først, og den bruges typisk til at følge op på de personer, der ikke har svaret.

**Hvem der kan skrive en.** En person skal have `automations.manage` og også `surveys.manage`, og skal kunne se alle kort. Det samme kræves for at teste en sådan regel, slå den til og køre den nu, og for at se dens rækker i Aktivitet. At slå den fra kræver ikke `surveys.manage`. En kortregel, der sender en undersøgelse, kræver også begge tilladelser, men ikke at man kan se alle kort.

En regel om undersøgelser adskiller sig fra en kortregel på disse punkter:

- Den kører kun **Efter en tidsplan**.
- Dens betingelser læser undersøgelsen: måltypen for kortet, antal dage siden afsendelse, de sendte anmodninger, de modtagne og manglende svar, besvarelsen i procent og antallet af personer, der blev spurgt.
- Dens handlinger er **Mind personerne**, **Underret personer**, **Kald et andet system (webhook)** og **Stop**. Den kan kun have **Mind personerne** én gang.
- **Handl én gang pr. kort** og **Tjek igen hver nat** gælder ikke.
- **Underret personer** tager kun navngivne brugere og når kun dem, der kan administrere undersøgelser. Når flere undersøgelser matcher, får hver person ét resumé.

### Mind personerne

**Mind personerne** modtager en titel og en besked, som kan bruge reglens navn, antallet af ventende anmodninger, undersøgelsernes navne og dagens dato. Hver person får **én** påmindelse for alle de matchende undersøgelser, de stadig skylder et svar på. Ved én anmodning åbnes svarformularen; ved flere åbnes **Mine undersøgelser**.

To grænser holder påmindelserne i ave:

- **Vent mindst (dage)**: hvor mange dage der skal være gået siden undersøgelsen blev sendt, eller siden den sidste påmindelse. Fra 1 til 365; 7 som standard.
- **Højst (pr. person og undersøgelse)**: fra 1 til 20; 3 som standard.

Begge tælles pr. person og undersøgelse **på tværs af alle regler**, så to regler ikke kan minde den samme person to gange om den samme undersøgelse inden for ventetiden. Dage er kalenderdage i UTC.

Personer minder kun om kort, de kan åbne, og kun med en aktiv konto. En kørsel tager højst 5.000 ventende anmodninger i betragtning; den næste kørsel fortsætter med resten. En testkørsel viser, hvor mange personer der ville blive mindet, og sender ingenting.

Notifikationstypen er **Påmindelse om undersøgelse** i hver persons [notifikationsindstillinger](../guide/notifications.md#notifikationsprferencer), med e-mail slået til som standard.

## Skabeloner

Fanen **Skabeloner** tilbyder færdige regler, grupperet efter formål: styring, livscyklus, datakvalitet og levering. **Brug denne skabelon** opretter reglen, på pause, og åbner den i editoren, så du kan justere den, før du slår den til. Teksterne til dens opgaver, risici og notifikationer er skrevet på dit sprog.

To skabeloner under datakvalitet vedrører undersøgelser:

- **Kvartalsvis dataopdatering**: Den første dag i hvert kvartal sender den én undersøgelse om de applikationer, der ikke er fuldt dokumenteret. Den gentages hvert kvartal, så længe de forbliver sådan. Brug kræver `surveys.manage`.
- **Ugentlig påmindelse om undersøgelser**: Hver mandag minder den de personer, der stadig skylder et svar på en undersøgelse sendt for mindst en uge siden, højst tre gange pr. undersøgelse. Brug kræver `surveys.manage`.

En skabelon kalder et andet system:

- **Ny leverandør, underret et andet system**: når en leverandør oprettes, sendes dens kort til et andet system, f.eks. et indkøbsværktøj. Adressen er en pladsholder: angiv din egen, på en tilladt vært, før du slår reglen til.

![Automatiseringer: siden Skabeloner](../assets/img/da/127_admin_automations_templates.png)

En skabelon, som dette arbejdsområde ikke kan køre, siger, hvad der mangler, for eksempel en korttype, et felt eller en interessentrolle, der er fjernet.

## Testkørsel

**Test** viser, hvad reglen *ville* gøre, og skriver ingenting: først summerne (*ville opdatere 3 kort, oprette 2 risici*), derefter kort for kort. Du kan teste en regel, før du gemmer den.

For undersøgelser viser den også, hvor mange der ville blive sendt, og til hvor mange personer om hvor mange kort, eller hvor mange personer der ville blive mindet.

En testkørsel, du starter, dækker kun de kort, du kan læse. En betingelse om relationer tæller kun relationer til kort, du kan læse. Den sender ingen notifikation, og den forsinker hverken en planlagt kørsel eller **Kør nu** for samme regel.

## Slå en regel til

Brug kontakten på listen eller **Slå til** i editoren. Turbo EA tilbyder valgmuligheden **Test den først**; det er det anbefalede valg for en ny regel.

Fra da af kører reglen af sig selv: når dens hændelse indtræffer, eller på det planlagte tidspunkt. Hvis du slår den fra, vender den tilbage til **På pause**; det, den allerede har gjort, fortrydes ikke.

## Kør nu

**Kør nu** får en regel til straks at kontrollere alle kort af sin type. Reglen skal være slået til. Før den starter, fortæller Turbo EA, hvad den vil gøre, og tilbyder valgmuligheden **Medtag kort, den allerede har handlet på**.

Kør nu dækker hvert kort af reglens type og tæller hver relation, ligesom en planlagt kørsel eller en kørsel startet af en hændelse. Derfor kan du ikke bruge den, når din rolle skjuler nogle kort for dig; en testkørsel er stadig tilgængelig.

## Lad den handle igen

**Lad den handle igen** (i reglens **⋮**-menu) får reglen til at glemme, hvilke kort den allerede har handlet på. Brug den, efter at du har ændret, hvad en regel gør, når du vil have den nye version anvendt på kort, den gamle allerede har behandlet. For en regel, der sender en undersøgelse, kræver det også `surveys.manage`.

## Aktivitet

Fanen **Aktivitet** viser, hvad reglerne har gjort: hvornår, hvilken regel, hvilket kort, hvad der udløste kørslen, resultatet og et resumé. Filtrer efter regel, resultat eller kort; åbn en række for detaljerne om hver handling.

![Automatiseringer: siden Aktivitet](../assets/img/da/126_admin_automations_activity.png)

Undersøgelser og påmindelser har egne rækker: *Undersøgelse sendt til 8 personer om 12 kort* (eller *Ingen at spørge*) og *3 personer mindet om 2 undersøgelser* (eller *Ingen at minde*). Hvis en af dem ikke kunne sendes, angiver rækken hvorfor. Med `surveys.manage` linker en række om en undersøgelse til dens resultater. Rækkerne for en regel om undersøgelser vises kun til personer med `surveys.manage`, der kan læse alle kort.

Du ser kun kørsler på kort, du kan læse. En mislykket kørsel angiver hvorfor, og dens regel vises under **Kræver opmærksomhed** i listen over regler. En resumé-notifikation har en egen række (*Resumé sendt til 3 personer om 12 kort*); den vises til personer, der kan læse alle kort.

Aktivitet gemmer de sidste 90 dage. Ældre rækker slettes; selve ændringerne bliver i hvert korts **Historik**.

Et kort, som regler har handlet på, viser et chip i sin overskrift, for eksempel **3 automatiseringskørsler**, farvet efter det seneste resultat. Det åbner Aktivitet filtreret på netop det kort.

### Fortryd det, en regel gjorde

Alt, en kørsel har ændret, er samlet som én post i [revisionsloggen](audit-log.md), navngivet efter reglen. Hver række i Aktivitet linker til den. **Rul tilbage** på den post fortryder kørslens ændringer af kort, relationer, mærkater, interessenter, risici, beslutninger og opgaver, der stadig er åbne.

På fanen **Historik** for et kort vises en ændring, en regel har lavet, som **Automatisering: _regelens navn_**.

## Hvad der starter regler, og hvad der ikke gør

En regel reagerer på en ændring, uanset hvem der foretager den: en person i appen, en Excel-import, en katalogimport, ServiceNow-synkroniseringen, en AI-assistent via MCP-serveren eller et program via API'et. En arbejdsområdeimport og en platformsmigrering tæller også med: hvert kort, de opretter, starter de regler, der reagerer på et oprettet kort, så sæt de regler på pause først, hvis du ikke vil have dem til at handle på importerede kort.

En regels **egne ændringer starter aldrig regler** — hverken den selv eller en anden regel. Det forhindrer, at regler udløser hinanden i en løkke. Hvis to ting skal ske, skal du sætte begge handlinger i én regel.

## Hvad en regels ændring sætter i gang

En ændring foretaget af en regel er en almindelig ændring af kortet:

- beregnede felter, der afhænger af den, genberegnes
- værdien for datakvalitet opdateres
- de personer, der følger kortet, får besked, ligesom ved enhver anden ændring
- et kort, som nogen har åbent, opdateres og viser, at ændringen blev foretaget af en automatisering
- et godkendt kort bliver **Defekt**, som efter enhver redigering

## Hvad en regel ikke kan

- **Ændre et organisationskort.** Organisationskort kan kun ændres af en administrator, og en regel er ikke en person. Editoren advarer dig, når du vælger Organisation som korttype; en kørsel på et sådant kort registreres som mislykket.
- **Angive en dato, som projekttidslinjen ejer.** Initiativdatoer, der er knyttet til PPM-tidslinjen, ændres kun fra projektplanen.
- **Underskrive, erstatte eller tilbagekalde en beslutning.** En regel laver kun kladder.
- **Lukke en undersøgelse eller anvende dens svar.** En regel sender kun undersøgelser og påmindelser.
- **Tilbagekalde en notifikation.** Tilbagerulning af en kørsel trækker ikke de notifikationer tilbage, der allerede er sendt på grund af den.
- **Tilbagekald et kald til et andet system.** Tilbagerulning af en kørsel informerer ikke det andet system; det, det gjorde med kaldet, forbliver gjort.

## Indstillinger

Fanen **Indstillinger** (kræver `automations.manage`):

| Indstilling | Betydning | Standard |
|-------------|-----------|----------|
| **Reserveperson** | Hvem der modtager en opgave, en notifikation, en rolle eller ansvaret for en risiko, når reglen ikke peger på nogen. Fordi denne person kan modtage roller, kræver ændring af den også `automations.grant_roles` | Ingen |
| **Kort pr. planlagt tjek** | Det højeste antal kort af en type, som en planlagt kørsel læser, før den stopper (100 til 20.000) | 2.000 |
| **Gruppér notifikationer for (minutter)** | Minutter, hvor senere notifikationer fra den samme regel til den samme person holdes tilbage og sendes som ét resumé (0 til 1.440). Ved 0 sendes hver enkelt med det samme | 15 |
| **Tilladte værter** | De værter, en webhook må kalde, på enhver port, op til 50. Angiv hvert navn uden protokol, port eller sti. En tom liste holder webhooks slået fra | Tom |

Derunder står **Signeringshemmeligheder**: op til 20 navngivne hemmeligheder, som en regel kan signere sine webhook-kald med. Et navn består af småbogstaver, cifre, bindestreger og understregninger; en hemmelighed er 16 til 500 tegn og vises aldrig igen, når den er gemt. Gemmes en under et eksisterende navn, erstattes den. Sletning af en hemmelighed får de regler, der signerer med den, til at fejle. Tilføjelse, udskiftning og sletning af en hemmelighed registreres i [sikkerheds- og administrationsloggen](audit-log.md) uden dens værdi.

Indstillingerne, de tilladte værter og signeringshemmelighederne hører til denne instans: en [overførsel af arbejdsområde](workspace-transfer.md) medtager dem ikke. Den medtager dog reglerne, som ankommer sat på pause.

## Godt at vide

- **Hændelser kan gå tabt.** En regel reagerer på en ændring inden for få sekunder, men hvis serveren genstarter netop i det øjeblik, går hændelsen tabt. Slå **Tjek igen hver nat** til for regler, der ikke må misse et kort.
- **Én backend-proces.** Automatiseringer holder deres kø af hændelser og deres kørende job i backendens hukommelse. De er designet til en opsætning med én enkelt backend-proces, ligesom resten af Turbo EA's live-funktioner.
- **En lang testkørsel eller Kør nu glemmes efter en genstart.** Siden oplyser så, at den har mistet kørslen af syne; der bliver ikke noget halvt udført tilbage, som en ny kørsel ikke ville tage over.
- **Regler oprettet fra demodata er sat på pause.** En demoinstans indeholder nogle eksempelregler; ingen af dem handler, før du slår dem til.
