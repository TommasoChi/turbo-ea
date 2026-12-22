# Automatiseringer

**Automatiseringer** (**Admin > Automatiseringer**) gør det muligt for en administrator at skrive **regler**, der holder beholdningen i orden, uden at nogen behøver at huske det: *når* noget sker med et kort, *hvis* kortet ser ud på en bestemt måde, *så* gør man noget ved det.

![Automatiseringer: listen over regler](../assets/img/da/124_admin_automations.png)

## Hvad en regel er

En regel handler om én korttype og har tre dele:

| Del | Spørgsmål den besvarer | Eksempel |
|-----|------------------------|----------|
| **Når** | Hvad starter reglen? | En applikation opdateres |
| **Hvis** | Hvilke kort gælder den for? | Ingen er teknisk ansvarlig |
| **Så** | Hvad skal ske? | Opret en risiko og en opgave |

Siden viser hver regel som en sætning i almindeligt sprog, så du kan læse, hvad den gør, uden at åbne den.

Eksempler på, hvad regler bruges til:

- Opret en opgave til den person, der oprettede en applikation uden forretningsevne
- Opret en risiko for en aktiv applikation uden teknisk ansvarlig
- Lav et udkast til en beslutning, når en applikation går ind i sin udfasningsfase
- Tilføj et mærkat til alle kort, der ikke er blevet gennemgået i et år

## Hvem der må hvad

Tre rettigheder, der sættes under **Admin > Brugere og roller**:

| Rettighed | Hvad den giver adgang til |
|-----------|---------------------------|
| `automations.view` | Se reglerne og siden **Aktivitet** |
| `automations.manage` | Oprette, redigere, teste, slå til, køre og slette regler; ændre indstillingerne |
| `automations.grant_roles` | Skrive regler, der tildeler eller fjerner en interessentrolle |

Som standard er det kun rollen **Admin**, der har dem.

!!! warning "En regel kan ændre ethvert kort, den rammer"
    En regel handler med systemets autoritet, ikke med den autoritet, den person har, der skrev den. Den, der har `automations.manage`, kan derfor skrive en regel, der ændrer kort, personen kun kan læse, eller slet ikke kan se. Giv kun denne rettighed til personer, du stoler på med hele beholdningen. `automations.grant_roles` er adskilt, fordi en interessentrolle giver den person, der får den, rettigheder på kortet.

En regel fortsætter med at køre, når dens forfatter mister rettigheden eller forlader virksomheden: rettigheden afgør, hvem der må skrive regler, ikke om en gemt regel kører.

En regel kan nævne et bestemt kort, for eksempel det overordnede kort, et kort skal flyttes under. Når du åbner en regel, der nævner et kort, du ikke må læse, viser editoren **Et kort, du ikke kan se**, i stedet uden kortets navn. Du kan lade det være som det er eller erstatte det med et kort, du kan læse.

Oprettelse, redigering, til- og frakobling og sletning af en regel registreres i [Sikkerheds- og admin-loggen](audit-log.md). Posten for en redigering angiver, hvem der ændrede hvilken regel og hvilken del af den: udløseren, en betingelse, en handling, rækkefølgen af handlingerne eller en valgmulighed. Den viser ikke de gamle og nye værdier.

## Oprettelse af en regel

1. Åbn **Admin > Automatiseringer** og klik på **Ny regel**
2. Giv reglen et navn
3. Udfyld de tre trin: **Når**, **Hvis**, **Så**
4. Klik på **Gem**

En ny regel gemmes som **På pause**. Den gør ingenting, før du slår den til.

![Automatiseringer: en regel åbnet i editoren](../assets/img/da/125_admin_automations_editor.png)

Ved siden af trinene viser **Med enkle ord** den sætning, reglen læses som, og en liste over det, der stadig skal rettes. Klik på et punkt på listen for at hoppe til dets felt. En regel med noget at rette kan gemmes, men den kan ikke slås til.

### 1 · Når

Vælg **korttypen** og derefter, hvad der starter reglen:

| Den starter | Betydning |
|-------------|-----------|
| **Når kortet oprettes** | Et kort af denne type oprettes |
| **Når kortet opdateres** | Et kort af denne type ændres. Du kan begrænse det til en ændring af bestemte felter |
| **Når kortet arkiveres** | Et kort af denne type arkiveres |
| **Når kortet gendannes** | Et arkiveret kort af denne type gendannes |
| **Når en relation tilføjes** | En relation af den valgte relationstype tilføjes til et kort af denne type |
| **Når en relation fjernes** | En relation af den valgte relationstype fjernes fra et kort af denne type |
| **Når en opgave fuldføres** | En opgave knyttet til et kort af denne type markeres som udført |
| **Efter en tidsplan** | På faste tidspunkter: hver time, dag, uge, måned eller kvartal |

Ved en tidsplan vælger du hvor ofte og hvornår, og editoren viser den næste kørsel i din egen tidszone og i UTC. **Avanceret** viser det underliggende udtryk med fem felter til tilfælde, formularen ikke dækker. Tidsplaner kører i UTC.

Ændring af korttypen rydder betingelserne og handlingerne, fordi de afhænger af typens felter. Editoren spørger først.

### 2 · Hvis

Betingelser afgør, hvilke kort reglen gælder for. En regel uden betingelser gælder for alle kort af typen.

- Hver betingelse sammenligner én ting ved kortet med en værdi: et felt, livscyklussen, undertypen, godkendelsesstatus, datakvaliteten, en interessentrolle (*har ingen*, *har nogen*), en relation (*har ingen*, *har mindst*), mærkater, datoen for udfasning, eller hvor længe siden kortet blev ændret.
- Betingelser kombineres med **Alle af disse** eller **En af disse**.
- **Tilføj gruppe** indlejrer et andet sæt betingelser i det første, for eksempel *alle af disse: status er Godkendt, og en af disse: A eller B*. Grupper kan indlejres ét niveau dybt.

### 3 · Så

Handlinger kører i den viste rækkefølge; brug pilene til at ændre den. En regel kan have op til 25.

| Handling | Hvad den gør |
|----------|--------------|
| **Sæt et felt** | Skriver en værdi i et af kortets felter |
| **Ryd et felt** | Tømmer et felt |
| **Sæt en livscyklusdato** | Sætter datoen for en livscyklusfase |
| **Sæt undertypen** | Ændrer kortets undertype |
| **Sæt det overordnede kort** | Flytter kortet under et andet kort |
| **Sæt navnet** | Omdøber kortet |
| **Sæt beskrivelsen** | Erstatter beskrivelsen |
| **Sæt mærkater** | Tilføjer eller fjerner mærkater |
| **Opret et relateret kort** | Opretter et nyt kort og relaterer det til dette |
| **Forbind en relation** | Relaterer kortet til et eksisterende kort |
| **Arkiver kortet** | Arkiverer kortet |
| **Tildel en interessentrolle** | Giver en person en rolle på kortet (kræver `automations.grant_roles`) |
| **Fjern en interessentrolle** | Tager en rolle fra en person (kræver `automations.grant_roles`) |
| **Opret en opgave** | Opretter en opgave knyttet til kortet, for en person du nævner, eller for den, der har en rolle |
| **Opret en risiko** | Opretter en risiko i risikoregistret, knyttet til kortet |
| **Opdater en risiko** | Ændrer den risiko, denne regel tidligere oprettede for det samme kort |
| **Lav et udkast til en beslutning** | Opretter en arkitekturbeslutning som udkast. En regel underskriver aldrig en beslutning |
| **Underret personer** | Sender en notifikation til de personer, du vælger (se [Underret personer](#underret-personer)) |
| **Stop** | Afslutter reglen her for dette kort |

Tekster, for eksempel en opgaves titel, kan indeholde pladsholdere såsom `{{card.name}}`, som udfyldes med kortets værdier, når reglen handler. En pladsholder for et omkostningsfelt efterlades tom, fordi teksten kan blive læst af personer, der ikke må se omkostninger.

Hvor en handling kræver en person, kan du nævne en bruger eller pege på en person, kortet allerede kender: kortets oprettelse, den der senest ændrede det, eller indehaverne af en interessentrolle. Hvis det viser sig, at ingen passer, træder **reserveperson** fra indstillingerne i stedet.

### Underret personer

**Underret personer** tager en eller flere modtagere, en titel og en besked. En modtager kan være en bruger, du angiver, eller nogen, kortet allerede kender, for eksempel indehaverne af en interessentrolle.

![Automatisering: handlingen Underret personer](../assets/img/da/128_admin_automations_notify.png)

En regel oversvømmer ikke folk med notifikationer:

- Når en regel kører over mange kort på én gang (en tidsplan, den natlige kontrol, **Kør nu**), modtager hver person **én** notifikation, som lister kortene.
- Når en regel reagerer på ændringer, efterhånden som de sker, sendes den første notifikation med det samme. Det, der følger inden for de næste minutter, holdes tilbage og sendes samlet som ét **resumé**. Hvor lang tid det er, styres af indstillingen **Gruppér notifikationer for**. En import, der ændrer 300 kort, sender derfor først én notifikation og derefter ét resumé pr. periode, aldrig 300.

Et resumé åbner sine detaljer i appen: reglen og et mærke pr. kort. Resumeet bruger handlingens **titel på resumé**; den må indeholde `{{rule.name}}`, `{{count}}` og `{{cards}}`.

En person får kun besked om kort, vedkommende må læse: et kort, personen ikke kan læse, udelades af resumeet, og en notifikation om udelukkende sådanne kort sendes ikke. Et allerede leveret resumé forsvinder fra personens liste, når et af dens kort senere slettes eller skjules for vedkommende. En notifikation nævner aldrig et andet kort, så pladsholdere for de to ender af en relation tilbydes ikke her. Hver person afgør i sine [notifikationspræferencer](../guide/notifications.md#notifikationsprferencer), om **Meddelelse om automatisering** når klokken, indbakken eller ingen af dem; e-mail er slået fra som standard.

### Flere valgmuligheder

- **Handl én gang pr. kort** — reglen handler på et kort én gang og lader det derefter være, indtil kortet holder op med at matche betingelserne. Når det matcher igen senere, handler reglen igen. Dette er slået til som standard, og det er det, der forhindrer en regel i at oprette den samme opgave, hver gang et kort redigeres.
- **Tjek igen hver nat** — til regler, der starter, når et kort oprettes eller opdateres: hver nat kl. 03:00 UTC tjekker reglen også alle kort af typen. Brug det til betingelser, der bliver sande med tiden og ikke gennem en redigering, såsom *udfasning inden for 90 dage*.
- **Beskrivelse** — en note til dine kolleger om, hvorfor reglen findes.

## Skabeloner

Fanen **Skabeloner** tilbyder færdige regler, grupperet efter formål: governance, livscyklus, datakvalitet og levering. **Brug denne skabelon** opretter reglen, sat på pause, og åbner den i editoren, så du kan justere den, før du slår den til. Teksterne til dens opgaver, risici og notifikationer er skrevet på dit sprog.

![Automatisering: siden Skabeloner](../assets/img/da/127_admin_automations_templates.png)

En skabelon, som dette arbejdsområde ikke kan køre, siger, hvad der mangler, for eksempel en korttype, et felt eller en interessentrolle, der er fjernet.

## Testkørsel

**Testkørsel** viser, hvad reglen *ville* gøre, og skriver ingenting: først totalerne (*ville opdatere 3 kort, oprette 2 risici*), derefter kort for kort. Du kan teste en regel, før du gemmer den.

En testkørsel, du starter, dækker kun de kort, du kan læse. Den sender ingen notifikation og forsinker heller ikke en planlagt kørsel eller **Kør nu** af samme regel.

## Slå en regel til

Brug kontakten på listen eller **Slå til** i editoren. Turbo EA tilbyder at **teste den først**; det er det anbefalede valg for en ny regel.

Fra da af kører reglen af sig selv: når dens hændelse indtræffer, eller på dens planlagte tidspunkt. Hvis du slår den fra, går den tilbage til **På pause**; intet, den allerede har gjort, fortrydes.

## Kør nu

**Kør nu** får en regel til straks at tjekke alle kort af sin type. Reglen skal være slået til. Før den starter, siger Turbo EA, hvad den vil gøre, og spørger, om den skal **medtage kort, den allerede har handlet på**.

Ligesom en testkørsel dækker en kørsel, du starter, kun de kort, du kan læse. Planlagte kørsler og kørsler startet af en hændelse dækker alle kort.

## Lad den handle igen

**Lad den handle igen** (i reglens **⋮**-menu) får reglen til at glemme, hvilke kort den allerede har handlet på. Brug den, efter du har ændret, hvad en regel gør, når du ønsker, at den nye version skal anvendes på kort, den gamle allerede behandlede.

## Aktivitet

Fanen **Aktivitet** viser, hvad reglerne har gjort: hvornår, hvilken regel, hvilket kort, hvad der startede kørslen, udfaldet og et resumé. Filtrer efter regel, udfald eller kort; åbn en række for detaljerne for hver handling.

![Automatiseringer: siden Aktivitet](../assets/img/da/126_admin_automations_activity.png)

Du ser kun kørsler på kort, du kan læse. En mislykket kørsel angiver, hvorfor, og dens regel vises under **Kræver opmærksomhed** i listen over regler. Et resumé får sin egen række (*Resumé sendt til 3 personer om 12 kort*); det vises for personer, der kan læse alle kortene.

Aktivitet gemmer de sidste 90 dage. Ældre rækker slettes; selve ændringerne bliver i hvert korts **historik**.

Et kort, som regler har handlet på, viser et mærke i sin overskrift, for eksempel **3 automatiseringskørsler**, farvet efter sidste resultat. Det åbner Aktivitet filtreret på netop det kort.

### Fortryd det, en regel gjorde

Alt, en kørsel ændrede, er samlet som én post i [Revisionsloggen](audit-log.md), opkaldt efter reglen. Hver række i Aktivitet linker til den. **Rul tilbage** på den post fortryder kørslens ændringer af kort, relationer, mærkater, interessenter, risici, beslutninger og opgaver, der stadig er åbne.

På fanen **Historik** for et kort vises en ændring foretaget af en regel som **Automatisering: _regelens navn_**.

## Hvad der starter regler, og hvad der ikke gør

En regel reagerer på en ændring, uanset hvem der foretager den: en person i appen, en Excel-import, en katalogimport, ServiceNow-synkroniseringen, en AI-assistent via MCP-serveren eller et program via API'et.

En regels **egne ændringer starter aldrig regler** — hverken sig selv eller en anden regel. Det forhindrer regler i at udløse hinanden i en løkke. Hvis to ting skal ske, skal du lægge begge handlinger i én regel.

## Hvad en regels ændring sætter i gang

En ændring foretaget af en regel er en almindelig ændring af kortet:

- beregnede felter, der afhænger af den, genberegnes
- scoren for datakvalitet opdateres
- de personer, der følger kortet, får besked, ligesom ved enhver anden ændring
- et kort, nogen har åbent, opdateres og siger, at ændringen blev foretaget af en automatisering
- et godkendt kort bliver **Defekt**, ligesom efter enhver redigering

## Hvad en regel ikke kan

- **Ændre et organisationskort.** Organisationskort kan kun ændres af en administrator, og en regel er ikke en person. Editoren advarer dig, når du vælger Organisation som korttype; en kørsel på et sådant kort registreres som mislykket.
- **Sætte en dato, som projekttidslinjen ejer.** Initiativdatoer, der er knyttet til PPM-tidslinjen, ændres kun fra projektplanen.
- **Underskrive, erstatte eller tilbagekalde en beslutning.** En regel laver kun udkast.
- **Tilbagekalde en underretning.** Tilbagerulning af en kørsel trækker ikke de underretninger tilbage, der allerede er sendt på grund af den.

## Indstillinger

Fanen **Indstillinger** (kræver `automations.manage`):

| Indstilling | Betydning | Standard |
|-------------|-----------|----------|
| **Reserveperson** | Hvem der modtager en opgave, en notifikation, en rolle eller ansvaret for en risiko, når reglen ikke peger på nogen | Ingen |
| **Kort pr. planlagt tjek** | En planlagt kørsel læser højst så mange kort af én type, før den stopper (100 til 20.000) | 2.000 |
| **Gruppér notifikationer for (minutter)** | Minutter, i hvilke senere notifikationer fra samme regel til samme person holdes tilbage og sendes som ét resumé (0 til 1.440). Med 0 sendes hver enkelt straks | 15 |

Indstillingerne hører til denne instans: en [arbejdsområdeoverførsel](workspace-transfer.md) overfører dem ikke.

## Godt at vide

- **Hændelser kan gå tabt.** En regel reagerer på en ændring inden for få sekunder, men hvis serveren genstarter i netop det øjeblik, går hændelsen tabt. Slå **Tjek igen hver nat** til for regler, der ikke må gå glip af et kort.
- **Én backend-proces.** Automatiseringer holder deres kø af hændelser og deres kørende job i backendens hukommelse. Det er designet til en udrulning med en enkelt backend-proces, ligesom resten af Turbo EA's live-funktioner.
- **En lang testkørsel eller Kør nu glemmes efter en genstart.** Siden siger så, at den har mistet styr på kørslen; der bliver intet halvt færdigt tilbage, som en ny kørsel ikke ville samle op.
- **Regler oprettet fra demodata er på pause.** En demoinstans indeholder nogle eksempelregler; ingen af dem handler, før du slår den til.
