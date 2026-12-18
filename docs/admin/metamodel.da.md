# Metamodel

**Metamodellen** definerer hele platformens datastruktur — hvilke typer kort der findes, hvilke felter de har, hvordan de relaterer til hinanden, og hvordan kortdetaljesider er opbygget. Alt er **datadrevet**: du konfigurerer metamodellen gennem admin-UI'et, ikke ved at ændre kode.

![Metamodel-konfiguration](../assets/img/da/20_admin_metamodel.png)

Naviger til **Admin > Metamodel** for at få adgang til metamodel-editoren. Den har syv faneblade: **Korttyper**, **Relationstyper**, **Beregninger**, **Tags**, **Metamodel-graf**, **EA-principper** og **Compliance-reguleringer**.

## Korttyper

Fanebladet Korttyper viser alle typer i systemet. Turbo EA leveres med 14 indbyggede typer på tværs af fire arkitekturlag:

| Lag | Typer |
|-------|-------|
| **Strategy & Transformation** | Objective, Platform, Initiative |
| **Business Architecture** | Organization, Business Capability, Business Context, Business Process |
| **Application & Data** | Application, Interface, Data Object |
| **Technical Architecture** | IT Component, Tech Category, Provider, System |

### Kategorier (arkitekturlag)

Hver korttype hører til en **kategori** — det arkitekturlag, den grupperes under. Kategoriernes rækkefølge er lagenes rækkefølge overalt, hvor de tegnes: inventarets typefilter, **metamodelgrafen** og banerne i Layered Dependency View, hver i kategoriens farve og på læserens sprog.

- **De fire indbyggede lag er låst.** Strategi og transformation, Forretningsarkitektur, Applikationer og data og Teknisk arkitektur kan hverken omdøbes, farves om eller slettes, og de er oversat til alle understøttede sprog.
- **Opret dine egne.** Skriv i feltet **Kategori** i typeeditoren eller i **+ Ny type** et navn, der ikke findes endnu, og vælg **Opret kategorien «…»**. Vælg en farve, tilføj eventuelt oversættelser, og typen flyttes til den nye kategori.
- **Flyt enhver type.** Også indbyggede typer kan flyttes — læg for eksempel Interface i et eget *Integration*-lag.
- **Administrer kategorier.** Knappen **Administrer kategorier** ved siden af **+ Ny type** viser alle kategorier med deres farve og antallet af korttyper, der bruger dem. Med pilene ændrer du lagenes rækkefølge (et eget lag kan ligge mellem to indbyggede), med blyanten omdøber, omfarver eller oversætter du en egen kategori, og med skraldespanden sletter du den. En kategori, som en korttype stadig bruger, kan ikke slettes — flyt først dens typer til en anden kategori.

![Administrer kategorier](../assets/img/da/100_admin_metamodel_categories.png)

### Oprettelse af en brugerdefineret type

Klik på **+ Ny type** for at oprette en brugerdefineret korttype. Konfigurer:

| Felt | Beskrivelse |
|-------|-------------|
| **Nøgle** | Unik identifikator (et bogstav efterfulgt af bogstaver og cifre, uden mellemrum eller andre tegn, f.eks. `myCustomType`) — kan ikke ændres efter oprettelse |
| **Etiket** | Visningsnavn vist i UI'et |
| **Ikon** | Google Material Symbol-ikonnavn |
| **Farve** | Brandfarve for typen (bruges i lager, rapporter og diagrammer) |
| **Kategori** | Det arkitekturlag, typen grupperes under — vælg en eksisterende kategori, eller skriv et nyt navn for at oprette en (se [Kategorier](#kategorier-arkitekturlag)) |
| **ArchiMate-element** | Valgfrit: det ArchiMate-element, som kort af denne type tegnes som i ArchiMate-diagrammer (se [ArchiMate®-tilknytning](#archimate-mapping)) |
| **Har hierarki** | Hvorvidt kort af denne type kan have forælder/barn-relationer |

### Redigering af en type

Klik på en hvilken som helst type for at åbne **Typedetaljepanelet**. Her kan du konfigurere:

#### Typefarve { #type-color }

Hver korttype — også de indbyggede — har en farve, der kan tilpasses, og som bruges i inventaret, rapporter, afhængighedsvisninger og diagrammer. Det lader dig afstemme Turbo EA efter din organisations visuelle konventioner. Hvis du vil farve alle tilknyttede korttyper efter deres ArchiMate®-lag i ét trin, så brug **Anvend ArchiMate-farver** (se [ArchiMate-farver](#archimate-colours)).

- Vælg en farve med farveprøven i panelet. Der vises et hint, når den valgte farve har meget lav kontrast mod lyse eller mørke baggrunde.
- Indbyggede typer viser en **nulstil**-knap ved siden af farveprøven, når farven afviger fra Turbo EA-standarden, så du altid kan vende tilbage til standardpaletten.
- Tekst oven på typefarver (chips, diagramformer) skifter automatisk mellem sort og hvid for læsbarhed, både i lys og mørk tilstand.
- Vælgeren viser en **live-forhåndsvisning** ved siden af paletten: typenavn, chip, kortikon, undertype, kort-ID-pille og en afhængighedsvisningsnode, gengivet én gang i lys og én gang i mørk tilstand, og opdateret mens du vælger.

Når ArchiMate er aktiveret, kan en metamodeladministrator åbne **Korttyper → Mere → Anvend ArchiMate-farver**. Sammenlign de nuværende og foreslåede farver før bekræftelse. Forhåndsvisningen bruger laget for den form, der er fundet for **Alle**. Den medtager mappede skjulte typer og springer typer uden en afklaret form for hele typen over. Aktivér nuancer for at give typer i samme lag forskellige farvetoner. **Gendan standardfarver** viser ændringer for typer med en gemt standard. Hvis en farve ændres under handlingen, skal du gennemgå den opdaterede liste og bekræfte de resterende ændringer.

![Forhåndsvisning af ArchiMate-farver](../assets/img/da/archimate_type_colour_preview.png)

#### Felter

Felter definerer de brugerdefinerede egenskaber, der er tilgængelige på kort af denne type. Hvert felt har:

| Indstilling | Beskrivelse |
|---------|-------------|
| **Nøgle** | Unik feltidentifikator |
| **Etiket** | Visningsnavn |
| **Type** | text, multiline_text, number, cost, percentage, boolean, date, url, single_select eller multiple_select. En procent er et tal fra 0 til 100, der vises som en fremgangsbjælke og redigeres med en skyder eller indtastes præcist. En boolean vælges fra en Ja/Nej-liste med **Ingen** til at rydde den og vises som en grøn *Ja*- eller blå *Nej*-mærkat, eller som — når den ikke er angivet, hvilket inventarets filter **(tom)** finder |
| **Indstillinger** | For udvælgelsesfelter: de tilgængelige valg med etiketter og valgfri farver. Ændr rækkefølgen med pilene op og ned ud for hver valgmulighed: menuer og filtre viser valgmulighederne i den rækkefølge, og chips for en flervalgsværdi følger den på alle kort. |
| **Hjælpetekst** | Valgfri vejledning til feltet. Mens et kort læses, vises den som et infoikon ved siden af feltets etiket (hold musen over eller sæt fokus på det for at læse teksten) og som et værktøjstip på feltets kolonneoverskrift i Lageret; mens et kort redigeres, sidder det samme ikon ved siden af feltet. Den skrives pr. sprog og kan angives af enhver metamodel-administrator; på et felt, som en udvidelse har bidraget med, er den skrivebeskyttet |
| **Påkrævet** | Hvorvidt feltet er obligatorisk — se håndhævelsesreglerne nedenfor |
| **Datakvalitet** | Hvert felts bidrag til scoren håndteres i panelet **Datakvalitet** (se nedenfor) |
| **Skrivebeskyttet** | Forhindrer manuel redigering (nyttigt for beregnede felter) |

**Sådan håndhæves påkrævede felter.** Oprettelse af et kort kræver aldrig disse felter — kort kan oprettes hurtigt og udfyldes senere. Så længe et påkrævet felt er tomt, forbliver kortets datakvalitetsscore på **0**, og kortets detaljeside viser et advarselsbanner med de felter, der skal udfyldes. Når en kortsektion redigeres, markeres et påkrævet felt, der stadig er tomt, med en note, men det forhindrer ikke, at sektionen gemmes, så et kort kan udfyldes ét felt ad gangen; at tømme et påkrævet felt, der allerede har en værdi, afvises, både i editoren og af API'et. Boolske og skrivebeskyttede (beregnede) felter er undtaget.

Klik på **+ Tilføj felt** for at oprette et nyt felt, eller klik på et eksisterende felt for at redigere det i **Feltredigeringsdialogen**.

#### Sektioner

Felter er organiseret i **sektioner** på kortdetaljesiden. Du kan:

- Oprette navngivne sektioner for at gruppere relaterede felter
- Indstille sektioner til **1-kolonne-** eller **2-kolonne**-layout
- Organisere felter i **grupper** inden for en sektion (gengivet som sammenklappelige underoverskrifter)
- Omarranger felter inden for et afsnit ved at trække, og flyt et felt til et andet afsnit via dets **flyt**-handling
- Tage et felt ud af dets gruppe ved at slippe det på zonen **Slip her for at tage et felt ud af dets gruppe** nederst i enhver kolonne, der indeholder en gruppe — feltet lander sidst i kolonnen, uden gruppe

Det særlige sektionsnavn `__description` tilføjer felter til Beskrivelsessektionen af kortdetaljesiden.

#### Kort-ID

Slå **generering af kort-ID** til for at give kort af denne type et stabilt, læsbart ID (for eksempel `APP-00001`). ID'et vises som en kopiér-pille ved siden af kortets type på detaljesiden, som en valgfri (sorterbar og filtrerbar) kolonne i inventaret, i Excel-eksporter og i formler for beregnede felter (via `data.reference`).

**Nummeret genereres altid automatisk**; du styrer kun **præfikset**. Når du slår til, vises et foreslået præfiks (udledt af typenavnet, f.eks. `APP-`) som tekst — klik på blyanten for at ændre det. To indstillinger justerer nummeret:

- **Start ved** — det første nummer i serien (standard `1`).
- **Min. cifre** — bredden af nuludfyldningen (standard `5`), så `1` vises som `00001`. Det er et minimum; numrene bliver længere, når de overstiger det. Et **Eksempel** viser live det første ID.

ID'er er **globalt unikke, skrivebeskyttede og genbruges eller ændres aldrig**. Nummersekvensen føres **pr. præfiks på tværs af hele arbejdsområdet**, så to typer med samme præfiks danner én sammenhængende, kollisionsfri serie. Når et kort af denne type har et ID, låses hele formatet — præfiks, start og min. cifre — (felterne bliver skrivebeskyttede); du kan stadig slå generering fra. Lagring tildeler aldrig ID'er til eksisterende kort; brug den dedikerede **Generér ID'er**-knap til at udfylde efterslæbet efter behov (med statuslinje og bekræftelse).

<div id="datakvalitetsscore" markdown="1">

#### Datakvalitetsscore { #data-quality-scoring }

</div>

Et korts **datakvalitetsscore** er et vægtet mål for, hvor komplet det er. Hver bidragende faktor – hvert felt samt fem indbyggede faktorer – håndteres ét sted: fanen **Datakvalitet** i korttypeeditoren. (Editoren er organiseret i faner – Generelt, Relationer, Interessentroller og Datakvalitet – oversættelser er tilgængelige via ikonet i headeren.)

**Påkrævede felter tilsidesætter scoren.** Så længe et påkrævet felt på et kort er tomt, forbliver dets score på **0** uanset vægtene — den vægtede beregning gælder først, når alle påkrævede felter er udfyldt (boolske og skrivebeskyttede felter er undtaget; se indstillingen **Påkrævet** ovenfor).

Et felt tæller som udfyldt, så snart det har en værdi. For et Ja/Nej-felt tæller både **Ja** og **Nej** — kun **Ingen** er tomt — og et talfelt tæller, når det indeholder 0.

Hver faktors vigtighed angives med en enkel skyder over fire niveauer, der også viser det underliggende tal:

- **Ignorér (0)** – udelukket helt fra scoren.
- **Normal (1)** – tæller én gang (standard).
- **Vigtig (2)** – tæller dobbelt.
- **Kritisk (3)** – tæller tredobbelt.

Panelet viser de fem **indbyggede faktorer** — **Beskrivelse**, **Livscyklus**, **Påkrævede relationer**, **Påkrævede tags** og **Interessentroller** — samt felter grupperet efter sektion. Hver faktor har en skyder. Vælg eksempelvis *Ignorér* for **Livscyklus** på en type uden datoer.

Faktoren **Interessentroller** får sin vægt, når hver påkrævet rolle har en direkte tildelt indehaver med en aktiv og ikke udløbet konto. Kortets oversigt viser manglende roller, som kun påvirker denne faktor. Uden påkrævede roller er én tildeling til en rolle, der **Tæller med i datakvaliteten**, tilstrækkelig.

En **scorens sammensætning**-bjælke under [godkendelseskravene](#approval-requirements) viser hver faktors andel af den maksimalt mulige score, så du med et blik kan se, hvilke faktorer der dominerer. I kortlayoutet på fanen **Generelt** viser hvert felt – og de indbyggede sektioner Beskrivelse, Livscyklus og Relationer – et lille mærke med sit aktuelle niveaunummer, så du kan se vægtningen uden at forlade fanen.

Brugerne ser resultatet faktor for faktor på selve kortet: når man holder musen over datakvalitetsringen, vises de punkter, der ville hæve scoren mest, og et klik åbner den fulde opdeling (se [Kortdetaljer](../guide/card-details.md#kortets-sidehoved)).

Ændring af en vigtighed genberegner straks scoren for alle eksisterende kort af den type. Nye felter er som standard *Normal* og tæller derfor med i scoren, så snart du tilføjer dem.

#### Godkendelseskrav { #approval-requirements }

Et kort kan altid kun godkendes, når dets **obligatoriske relationer** og **obligatoriske tag-grupper** er på plads. To yderligere regler kan slås til pr. korttype, i blokken **Godkendelseskrav** øverst på fanen **Datakvalitet** i korttypeeditoren. Begge er **slået fra som standard**. Hver ændring gemmes, så snart den er foretaget — en kontakt, når du slår den til eller fra, minimumsscoren, når du forlader feltet eller trykker på Enter — så der er ingen knap **Gem** at trykke på.

- **Påkrævede felter skal være udfyldt** — et kort kan ikke godkendes, så længe et af dets påkrævede felter er tomt. Påkrævet betyder feltets indstilling **Påkrævet** (se [Felter](#felter)); felter, der er skjult for kortets undertype, ja/nej-felter og skrivebeskyttede felter tæller aldrig. Et tomt påkrævet felt sætter allerede kortets datakvalitetsscore til **0**, så det fejler også ethvert minimum nedenfor.
- **Mindste datakvalitet** — et kort kan ikke godkendes, så længe dets score ligger under den procentsats, du angiver i **Minimumsscore** (1–100), feltet der vises, når kontakten er slået til. Sammenligningen bruger scoren, som brugerne ser den på kortet, afrundet til en hel procent: med et minimum på 70 består et kort, der viser 70 %, mens et, der viser 69 %, ikke gør.

Reglerne gælder **kun i det øjeblik, et kort godkendes**:

- Kort, der allerede er godkendt, forbliver godkendt. At slå en regel til, hæve minimummet eller en score, der senere falder, tilbagekalder ingen godkendelse. Redigering af et godkendt kort ændrer det stadig til **Brudt** som hidtil, og det skal derefter opfylde reglerne for at blive godkendt igen.
- **Afvis** og **Nulstil til kladde** blokeres aldrig.
- Den samme kontrol gælder overalt, hvor et kort kan godkendes: handlingen **Godkend** på kortet, godkendelse af flere kort med [Masseredigering](../guide/inventory.md#mass-edit), oprettelse af mange kort via API'et og [MCP-serveren](mcp.md). Når noget mangler, ser brugerne handlingen **Godkend** deaktiveret med en liste over det, der mangler, og hvert punkt fører dem derhen, hvor det udfyldes (se [Godkendelsesarbejdsproces](../guide/card-details.md#godkendelsesarbejdsproces)).

**Valg mellem de to regler.** Brug **påkrævede felter** til de få ting, der skal være kendt, før nogen godkender — en ejer, en forretningskritikalitet, en hostingtype. Brug en **minimumsscore**, når det, der betyder noget, er at kortet er komplet samlet set, uden at insistere på et bestemt felt. De kan kombineres. Et minimum giver kun mening, hvis alle kort af typen kan nå det: et element, der ikke gælder for nogle kort, bør ikke tælle imod dem. Giv det vigtigheden *Ignorér* (se [Datakvalitetsscore](#datakvalitetsscore)), skjul feltet for de undertyper, det ikke passer til, eller markér en obligatorisk relation som ikke påkrævet for en undertype (se [Undertyper](#undertyper-sub-skabeloner)).

!!! warning "Gør ikke et felt påkrævet, hvis ingen kan udfylde det manuelt"
    Et felt, der ikke er skrivebeskyttet, men kun angives af en installeret udvidelse eller af PPM-modulet, kan ikke udfyldes fra kortet. Hvis et sådant felt er markeret som **Påkrævet**, mens **Påkrævede felter skal være udfyldt** er slået til, kan kort, hvor feltet stadig er tomt, ikke godkendes, før udvidelsen eller PPM udfylder det. Lad sådanne felter være valgfrie.

#### Undertyper (sub-skabeloner)

Undertyper fungerer som **sub-skabeloner** inden for en korttype. Hver undertype kan styre, hvilke felter der er synlige for kort af den undertype, mens alle felter forbliver defineret på korttypeniveau.

For eksempel har Application-typen undertyperne: Business Application, Microservice, AI Agent og Deployment. En admin kan skjule serverrelaterede felter for SaaS-undertypen, da de ikke er relevante.

**Konfiguration af feltsynlighed pr. undertype:**

1. Åbn en korttype i metamodel-administrationen.
2. Klik på en hvilken som helst undertype-chip for at åbne dialogen **Undertype-skabelon**.
3. Slå feltsynlighed til/fra ved hjælp af kontakterne — felter, der er slået fra, vil være skjulte for kort af den undertype.
4. Skjulte felter er udelukket fra datakvalitetsscoren, så brugere ikke straffes for felter, de ikke kan se.

Når der ikke er valgt nogen undertype på et kort (eller typen ikke har nogen undertyper), er alle felter synlige. Skjulte felter bevarer deres data — hvis et korts undertype ændres, bevares tidligere skjulte værdier.

**Omdøb en undertype:** klik på blyanten ved siden af dens chip, skriv den nye etiket, og tryk på Enter (eller klik et andet sted); Escape annullerer. Kun etiketten ændres: nøglen, som kortene gemmer, forbliver den samme, og undertypens oversættelser (redigeres fra oversættelsesikonet i overskriften) bevares.

**Relationer, der ikke er påkrævet for en undertype:**

En relation, der er markeret som påkrævet på korttypen, gælder for alle kort af den type. Når den ikke passer til én undertype — for eksempel en SaaS-applikation uden en hostende IT-komponent — åbner du dialogen **Undertype-skabelon** og markerer den under **Relationer, der ikke er påkrævet for denne undertype**. Listen viser kun typens påkrævede relationer, hver navngivet med sit verbum, som det læses fra denne korttype. For kort af den undertype blokerer relationen ikke længere godkendelse, trækker ikke længere datakvalitetsscoren ned, og kortdetaljen markerer den ikke længere som **Påkrævet**; den vises stadig, hvis relationstypen er sat til at være synlig. Kort af andre undertyper og kort uden undertype skal stadig have den. Når du gemmer, får typens eksisterende kort straks en ny score.

#### Interessentroller { #stakeholder-roles }

Definer brugerdefinerede roller for denne type (f.eks. "Application Owner", "Technical Owner"). Hver rolle bærer **tilladelser på kortniveau**, der kombineres med brugerens applikationsrolle, når der tilgås et kort. Se [Brugere og roller](users.md) for mere om tilladelsesmodellen.

Slå **Påkrævet** til på rollens række for at vælge en indehaver ved oprettelse. Opgraderingen aktiverer standarderne for Initiative, Application, IT Component, Provider, Organization og Business Process. Eksisterende tildelinger bevares, og indstillingerne kan ændres efterfølgende.

En type, du opretter, starter med to roller, **Ansvarlig** og **Observatør**, med de samme rettigheder som på de indbyggede typer. Rediger, arkivér eller slet dem som enhver anden rolle. Tilføjelse af egne roller beholder dem.

Brug pilene **op** og **ned** på en rolle til at ændre dens plads på listen. Fanen **Interessenter** på et kort og rollevælgeren viser rollerne i denne rækkefølge. Roller, der ikke tæller med i datakvaliteten (se **Tæller med i datakvaliteten** nedenfor), kommer altid sidst på et kort under **Følger dette kort**, så personer, der blot følger et kort, aldrig forveksles med dets ejere.

Hver rolle har en **nøgle** (den identifikator der gemmes på kort, og som bruges af `stakeholder:<rollenøgle>`-import/eksportkolonnerne) og en **etiket** (det brugerne ser). Nøglen følger samme konvention som enhver anden metamodelnøgle — kun bogstaver og cifre, begyndende med et bogstav, 3–50 tegn, efter konvention camelCase som `businessArchitect`. Den udfyldes automatisk ud fra etiketten, så du sjældent selv skal skrive en.

##### Påkrævede roller

En påkrævet rolle kontrolleres de fire steder:

- **Oprettelse af kort.** Oprettelsesdialogen viser et personfelt for hver påkrævet, ikke-arkiveret rolle. **Opret** forbliver deaktiveret, indtil hvert felt har en berettiget person: en aktiv konto, der ikke er udløbet.
- **Sidste indehaver.** Et kort skal beholde en berettiget indehaver for hver påkrævet rolle. Det afvises at fjerne eller erstatte den sidste, medmindre samme handling angiver en erstatning. Positionsroller i Organization er undtaget, så en position kan stå ledig.
- **Datakvalitet.** Faktoren **Interessentroller** tæller kun som udfyldt, når hver påkrævet rolle har en berettiget indehaver. Opdelingen navngiver de manglende roller uden at nævne personerne.
- **API og importer.** Oprettelsesendepunktet og importer afviser ikke et kort uden dets påkrævede indehavere. Et sådant kort gemmes, og opdelingen af datakvalitet viser hullet.

Arkivering af en rolle ophæver dens krav. En korttype uden rolledefinition, og som dermed kun har sin ældre rolleliste, har aldrig påkrævede roller.

![En påkrævet interessentrolle](../assets/img/da/112_admin_stakeholder_required_roles.png)

For **Organization** kan kun Admin ændre organisationsdiagrammet eller tildele dets interessentroller. På fanen **Interessentroller** kan Admin markere egnede roller som positionsroller. Den indbyggede rolle **Responsible** er markeret som standard. Admin kan slå markeringen fra, og indstillingen bevares efter genstart. **Observer** kan ikke bestride en position.

##### Synlighedskegler { #visibility-cones }

Synlighedskegler er som udgangspunkt slået fra i alle arbejdsområder. For at slå dem til skal du åbne **Admin → Metamodel → Organization → Interessenter**. Kontrollér **Parent**-forbindelserne og personerne på hver position. Gennemgå de viste toppositioner, og bekræft dem, der skal være øverst i organisationsdiagrammet. Tilknyt en forældreløs gren udtrykkeligt til en aktiv overordnet position.

For at tilknytte en gren igen skal du som Admin sende `PATCH /api/v1/cards/{id}` med den aktive Organizations ID som `parent_id` og `reattach_organization_branch: true`. Brug grenens rod-ID i stien.

Vælg **Aktivér synlighedskegler**, og bekræft gennemgangen. Hver leder får korttilladelserne fra aktive personer på underliggende positioner, også over flere niveauer. Ubesatte positioner forbinder stadig grenene nedenunder. Ubekræftede rødder og forældreløse grene indgår ikke i arven, mens gyldige grene fortsat virker.

![Kontakten for synlighedskegler](../assets/img/da/111_admin_organization_visibility_cones.png)

**Hvad en kegle giver.** Kun Admin kan slå synlighedskegler til eller fra, og kontakten afvises, indtil gennemgangen af organisationsdiagrammet er bekræftet. En kegle opbygges af positionsroller (se ovenfor), som aktive, ikke-udløbne konti har på de Organization-positioner, der er forbundet til en bekræftet rod.

- **Hvem der ser hvad.** En leder ser et kort, når en indehaver af en position under vedkommende har en interessentrolle på kortet, hvis tilladelser inkluderer **card.view**. Tildelingen nedarves og er skrivebeskyttet, og den gælder på hvert niveau under lederen. Et sådant kort vises derefter i lederens lister, søgning, optællinger og rapporter, ligesom ethvert kort vedkommende må læse.
- **Uden for keglen.** En bruger, der ikke står over en indehaver, ser kun de kort, som brugerens egne roller, applikationsrolle og typens tilladelser giver adgang til. Et kort, der kun er synligt via en andens kegle, findes ikke for vedkommende: det mangler i lister, optællinger og relationer, og hvis man åbner det direkte, returneres «ikke fundet».
- **Skrivning.** En leder kan kun ændre et nedarvet kort, hvor rollen også giver ret til ændringen, og kun hvis lederen kan læse kortet.
- **Slå fra.** Når kontakten slås fra, fjernes alle nedarvede tildelinger med det samme. Direkte tildelinger forbliver.

Listen indeholder bekræftede og ubekræftede Organization-kort på øverste niveau. Brug **Tilbagekald bekræftelse** på en bekræftet rod for at stoppe arvede tilladelser for dens gren, eller **Skift rod** for at vælge en anden aktiv Organization, som allerede er uden **Parent**. Skiftet tilbagekalder den gamle rod og bekræfter den valgte i én handling. Kort flyttes ikke, Parent-forbindelser ændres ikke, og andre bekræftede rødder påvirkes ikke. Direkte interessenttilladelser bevares. Du kan bekræfte en tilbagekaldt rod igen senere.

![Organization-synlighedsrødder](../assets/img/da/102_admin_organization_visibility_roots.png)

Slå kontakten fra for at fjerne arvet adgang og bevare diagrammet og rolletildelingerne. Import af arbejdsområde bevarer indstillingen i destinationen. Gennemgå nye toppositioner i destinationen efter import.

Giv en rolle en **beskrivelse** for at angive, hvad den betyder i din organisation – hvad en *Kontraktejer* underskriver, hvad en *Teknisk ejer* står til ansvar for. Brugerne ser den som et infoikon ved siden af rollen på et korts fane **Interessenter**, under rollens navn i rollevælgeren, som et værktøjstip på rollens kolonneoverskrift i Lageret, i **Mine roller** på dashboardet og i interessentoversigten. Beskrivelsen oversættes pr. sprog ligesom etiketten: hvert aktiveret sprog har sit eget beskrivelsesfelt under **Oversættelser** i rolleeditoren, og typens **oversættelsesdialog** viser den også. Et sprog, der står tomt, falder tilbage til den engelske beskrivelse. De indbyggede roller (**Ansvarlig**, **Observatør**, de to applikationsejere, **IT-projektleder** og **Procesejer**) leveres med en beskrivelse på alle sprog, som du kan redigere eller rydde som enhver anden, og knappen **Gem** i skuffens header gemmer også en rolle, du redigerer under denne fane.

For en type uden påkrævede roller bestemmer **Tæller med i datakvaliteten**, hvilke tildelinger der opfylder faktoren. Slå den fra for passive roller som **Observatør**. Uden påkrævede eller tællende roller bidrager faktoren ikke. Ændring af en af kontakterne genberegner typens scorer.

En rolles tilladelser afgør også, om dens indehavere ser et korts **omkostningsfelter**. Brugere, hvis approlle har `costs.view`, ser omkostninger på alle kort. For alle andre skal du markere **card.view_costs** på en interessentrolle: Dens indehavere ser så omkostningerne for de kort, hvor de har den rolle, og kan ændre dem, hvis rollen også kan redigere. De indbyggede roller leveres med den slået til, undtagen **Observatør** — uden for Organization kan enhver, der kan se et kort, gøre sig selv til dets Observatør med **Observe this card**; på Organization-kort kan kun Admin bruge handlingen. En rolle, du opretter, starter med den slået fra. Vær opmærksom på, hvem der kan tildele en rolle: En bruger, der må administrere interessenter (tilladelsen `stakeholders.manage` eller en interessentrolle med **card.manage_stakeholders**), kan tildele en rolle, der viser omkostninger, til hvem som helst, sig selv inklusive. Hvor omkostninger skal forblive lukkede for sådanne brugere, så fjern denne tilladelse fra dem, eller fjern markeringen af **card.view_costs** på de roller, de kan tildele.

**Redigering af omkostninger er en separat ret.** En interessentrolle har også **card.edit_costs** (»Redigér omkostningerne for dette kort«). Indehavere ændrer kun et korts omkostninger, hvis de kan se dem, og enten deres approlle har `costs.edit`, eller interessentrollen har **card.edit_costs**; **card.edit** alene er ikke længere nok, så du kan bygge en rolle, der redigerer et kort, men ikke dets omkostninger. Roller, der fandtes før denne indstilling, beholder det, de havde: **card.edit_costs** blev kopieret fra **card.edit**. På et Initiativ kræver skrivning af omkostninger desuden app-tilladelsen `ppm.manage`, se [Projektmasterliste](../guide/ppm.md#permissions).

Den indbyggede rolle **Omkostningscontroller** (Initiativ, Applikation og IT-komponent) læser kortet og styrer dets omkostninger og ikke andet: **card.view**, **card.view_costs**, **card.edit_costs** og **card.create_comments** er slået til, alt andet er slået fra. Den tæller med i datakvaliteten. Den tilføjes ved opstart, hvor den mangler, også på eksisterende installationer, og en indbygget rolle, du sletter, genskabes ved næste genstart (arkivér den i stedet for at holde op med at bruge den). Den, der har **card.manage_stakeholders**, kan tildele den, præcis som for **card.view_costs**. På et Initiativ har Omkostningscontrolleren desuden brug for approllen **PPM Manager**, som har `ppm.manage`.

Roller kan fjernes på to måder:

- **Arkivér** — rollen bliver på de kort der allerede bruger den, men kan ikke længere tildeles, og den giver ikke længere sine rettigheder på kortniveau. Arkiverede roller vises bag **Vis arkiverede**-kontakten og kan gendannes når som helst. Det er det rigtige valg for en rolle der reelt har været brugt.
- **Slet** — permanent, og tilbydes kun så længe rollen ikke er i brug. Turbo EA nægter at slette en rolle som nogen har på et kort af denne type, som en undersøgelse bruger, eller som er typens sidste aktive rolle; bekræftelsesdialogen oplyser hvilken af delene der gælder og tilbyder at arkivere den i stedet. Sådan rydder du op i en rolle der blev oprettet ved en fejl.

En rolles nøgle kan rettes, så længe **ingen har rollen** — undersøgelser der bruger den følger automatisk med omdøbningen, og det er også i orden at omdøbe en types eneste rolle, da rollen overlever det. Så snart nogen har rollen, låses nøglen, og feltet forklarer hvorfor. Roller oprettet før denne konvention beholder den nøgle de allerede har og fungerer fortsat; kun en ny eller ændret nøgle kontrolleres.

#### Tilladelser { #permissions }

Korttyper kan begrænse, hvad hver applikationsrolle må gøre med deres kort. Åbn fanen **Tilladelser** i typepanelet for at se en matrix af roller over for de fem korthandlinger — **Vis**, **Opret**, **Rediger**, **Arkivér** og **Slet**.

![Tilladelser pr. korttype](../assets/img/da/85_admin_card_type_permissions.png)

Hver celle har tre tilstande:

- **Arv** (standard) — rollens landskabsdækkende tilladelse afgør det. Ikonet viser, hvad den aktuelt er.
- **Tillad** — rollen må udføre denne handling på kort af denne type, også når den mangler tilladelsen globalt.
- **Nægt** — rollen må ikke udføre denne handling på kort af denne type, heller ikke når den har tilladelsen globalt.

Det gør det muligt at sige «alle må oprette applikationer, men kun det centrale team opretter organisationer og initiativer» uden at opfinde en rolle pr. korttype. At nægte **Opret** på en type fjerner den også fra oprettelsesdialogen, diagrameditoren og regnearksimporten.

**Afgræns en tilladelse eller et afslag til specifikke undertyper.** For en type med undertyper vises en lille justeringsknap (🎛) ved siden af en celle, så snart den sættes til Tillad eller Nægt. Et klik åbner listen over typens undertyper: er ingen markeret, gælder tilladelsen stadig for alle undertyper som før; er en eller flere markeret, gælder den kun for dem — et kort af en anden undertype af samme type behandles, som havde cellen ingen tilladelse, og falder tilbage til rollens almindelige tilladelse. Det gør det muligt at sige «medlemmer kan redigere alle applikationer undtagen AI-agenter» i stedet for at nægte **Rediger** for hele typen Applikation.

Nogle regler er værd at kende:

- **Administratorer begrænses aldrig.** Administratorrækken er låst.
- **Interessentroller gælder stadig.** At nægte en rolle **Rediger** på en type fjerner dens landskabsdækkende tilladelse, ikke den myndighed nogen har som tildelt ejer af ét bestemt kort. Se [Brugere og roller](users.md). For **Organization** gælder en undtagelse: Kun den indbyggede Admin-rolle kan skrive, også når en anden bruger har en interessentrolle med redigeringsret.
- **Masseredigering følger et nej, ikke et ja.** En type, der nægter **Rediger**, blokerer også masseredigeringer; en tilladelse giver ikke i sig selv den separate masseredigeringstilladelse.
- Ændringer træder i kraft for andre brugere, næste gang de genindlæser applikationen.

##### Skjul en korttype for en rolle { #hiding-a-card-type-from-a-role }

At nægte **Vis** skjuler typen helt for rollen. For rollens brugere findes kort af den type ikke: de er udeladt af lageret, søgning, optællinger og eksporter, af relationerne og hierarkiet på andre kort og af alle rapporter, grafer, afhængighedsgrafer og dashboards samt af listerne i BPM, PML, GRC, beslutninger, diagrammer og TurboLens. Åbnes et sådant kort fra et link, vises **ikke fundet** i stedet for **adgang nægtet**, så siden ikke engang afslører, at kortet findes.

- **Tilladt visning giver en rolle adgang til inventaret.** Tilladt visning på én type lader rollens brugere gennemse den type. Direkte eller arvede visningstilladelser kan også vise bestemte kort af andre typer.
- **Arv læses på to måder for Vis.** I lageret, på kortsider, i søgning og i eksporter følger *arv* rollens landskabsdækkende **Vis**-tilladelse. I moduler, der har deres egen tilladelse — rapporter, BPM, PML, risici, beslutninger, diagrammer, TurboLens — skjuler kun et udtrykkeligt **Nægt** noget, så en rolle, der må læse rapporter, men ikke gennemse lageret, beholder sine rapporter.
- **Et nej til Vis låser de øvrige celler.** På fanen **Tilladelser** viser cellerne **Opret**, **Rediger**, **Arkiver** og **Slet** et låseikon. Deres gemte værdier gælder igen, når applikationsrollen kan se typen.
- **Visningstilladelser på kort gælder stadig.** En direkte interessentrolle eller en aktiveret synlighedskegle kan vise et bestemt kort på trods af afvist visning. Adgang til inventaret kræver fortsat brugerens egen globale visningstilladelse eller tilladt visning på mindst én type.
- **Nægtet visning af Initiative gælder også i PML.** PML-tilladelsen alene lader disse initiativer forblive skjult. En passende visningstilladelse på kortniveau kan vise et enkelt initiativ.
- **Links, du ikke kan se, bevares.** Når nogen redigerer de kort, der er knyttet til en beslutning, et diagram eller et procestrin, bliver links til kort, som vedkommende ikke kan se, liggende.
- **Architecture AI kræver hele landskabet.** TurboLens' Architecture AI ræsonnerer over alle kort, så den er ikke tilgængelig for en rolle, der har blot én korttype skjult.

Nogle ting filtreres bevidst ikke, fordi de er publikationer eller administration snarere end gennemsyn:

- publicerede webportaler og publicerede diagrammer;
- selve tegningen på et diagram og teksten skrevet i en beslutning eller et Statement of Architecture Work (de kort, der er knyttet til dem, filtreres);
- værdier fra beregnede felter, som udregnes på tværs af hele landskabet;
- hændelsesloggen og den direkte hændelsesstrøm for administratorer samt arbejdsområdeeksporten;
- undersøgelser, som en administrator har sendt til brugeren;
- udvidelser, som handler på vegne af systemet frem for en bruger.

#### Oversættelser

Klik på knappen **Oversæt** i typepanelets værktøjslinje for at åbne **Oversættelsesdialogen**. Her kan du levere oversættelser for alle metamodel-etiketter i hvert understøttet sprog:

- **Type-etiket** — Visningsnavnet for korttypen
- **Undertyper** — Etiketter for hver undertype
- **Hierarkiske forbindelsestyper** — Etiketter for hver hierarkisk forbindelsestype
- **Sektioner** — Sektionsoverskrifter på kortdetaljesiden
- **Felter** — Feltetiketter og udvælgelsesindstillingsetiketter
- **Hjælpetekst** — Et felts hjælpetekst, vist under feltet, når den er indtastet i felteditoren. Redigeres den på engelsk, opdateres feltets standardhjælpetekst også
- **Interessentroller** — Rollenavne og -beskrivelser. En rolles beskrivelse vises under dens navn, så snart rollen har en beskrivelse på et eller andet sprog; redigeres den på engelsk, opdateres rollens standardbeskrivelse også

Oversættelser gemmes sammen med hver korttype og opløses ved render-tid ved hjælp af brugerens valgte lokalitet. Uoversatte etiketter falder tilbage til den engelske standard.

### Livscyklusfaser { #lifecycle-stages }

Åbn en korttype under **Administration → Metamodel → Korttyper**, og vælg **Livscyklusfaser** for at konfigurere de faser, der er tilgængelige på dens kort. Føj for eksempel **Test** og **Begrænset udrulning** til typen Application. Hver fase har en nøgle, en etiket og en farve. Sortér dem i den ønskede rækkefølge.

Når du har gemt, kan redaktører vælge **Aktuel fase** i kortets livscyklussektion. I Inventar kan du filtrere kort af den valgte type efter deres aktuelle fase. En tildelt fase kan først fjernes, når tildelingerne er ryddet eller ændret.

### Sletning af en type

- **Indbyggede typer** soft-slettes (skjules) og kan gendannes. Slet-knappen i typeeditoren er låst for dem — brug **Skjul type** i stedet.
- **Brugerdefinerede typer** — dem du selv har oprettet — kan **slettes permanent**. Åbn typen, klik på **Slet type** i toppen, og Turbo EA viser alt, som sletningen tager med sig: typens kort (med deres relationer, interessenter, kommentarer og vedhæftninger), de relationstyper der forbinder den med andre typer, de beregninger der er rettet mod den, og dens interessentroller. Skriv typens nøgle for at låse **Slet permanent** op. Sletningen kan ikke fortrydes; typens arkiverede kort slettes også, og hvert slettet kort registreres i sikkerheds- og administrationsloggen og i hændelseshistorikken.

## Relationstyper {: #relation-types }

Relationstyper definerer de tilladte forbindelser mellem korttyper. Hver relationstype specificerer:

| Felt | Beskrivelse |
|-------|-------------|
| **Nøgle** | Unik identifikator — foreslås ud fra dit verbum, kan redigeres under oprettelsen og ligger fast bagefter. Relationstypens redigeringsdialog viser den, fordi det er navnet, Excel bruger: kolonnen `rel:<key>` og værdien `relation_type` på arket `Relations` (se [Excel-import / -eksport](../guide/inventory.md#excel-import)) |
| **Etiket** | Etiket for fremadrettet retning (f.eks. "bruger") |
| **Omvendt etiket** | Etiket for baglæns retning (f.eks. "bruges af") |
| **Kildetype** | Korttypen på "fra"-siden |
| **Måltype** | Korttypen på "til"-siden |
| **Kardinalitet** | n:m (mange-til-mange) eller 1:n (en-til-mange) |

Klik på **+ Ny relationstype** for at oprette en relation, eller klik på en eksisterende for at redigere dens etiketter og egenskaber.

Hver relationsrække har desuden kontakterne **Synlig** og **Obligatorisk** for *hver* af sine to ender, navngivet efter den korttype de gælder: Synlig afgør, om relationen vises på den types kortdetaljeside, Obligatorisk om den skal udfyldes. En relationstype, hvis to ender er samme korttype, får ét sæt kontakter pr. retning, så den indgående side kan konfigureres separat fra den udgående.

Slå **Spor livscyklus** til på relationstypens række i listen eller i dens oprettelses- eller redigeringsdialog — også indbyggede typer — for at give relationer af den type deres egen livscyklus — de fem faser fra kortets livscyklus — så en relation kan være planlagt, aktiv eller afsluttet uafhængigt af de to kort, den forbinder. I kortets detaljer sætter eller rydder et ur på hver relation af den type dens datoer. Sådan modellerer du for eksempel den samme applikation, som flere organisationer bruger fra forskellige datoer: én relation pr. organisation, hver med sin egen periode. En relation, der er planlagt eller afsluttet, tæller ikke længere med i rapporter, flag og beregnede felter, men står stadig på kortet; en planlagt relation opfylder stadig en obligatorisk relation (og tæller derfor med i datakvalitetsscoren), en afsluttet først når kortet selv har nået sit Udløb (se [Hvornår en relation gælder](../guide/card-details.md#when-a-relation-applies)). Kontakten sidder på hver række i relationslisten — fanen **Relationer** og en korttypes egen Relationer-fane — efter kontakterne Synlig og Obligatorisk, så du kan se, hvilke typer der sporer den, og ændre den uden at åbne dialogen. Det er én indstilling for hele relationstypen: begge rækker for en type, hvis to ender er den samme korttype, viser og ændrer den samme værdi. Kontakten afgør kun, om livscyklussen kan redigeres på kortet: datoer, en relation allerede har — fra en import, API'et eller en udvidelse — vises og tælles uanset, og når den slås fra, slettes ingen datoer. Et kortpar har én relation pr. relationstype, så hver relation har én enkelt periode. Ændringen af kontakten logges i sikkerheds- og adminloggen.

![Relationsliste med kontakten Spor livscyklus på en relationstype](../assets/img/da/104_admin_relation_track_lifecycle.png)

Felterne **Etiket** og **Omvendt etiket** skrives på det sprog, du bruger lige nu — feltets betegnelse viser hvilket (for eksempel *Etiket (Dansk)*). Når du omdøber en relation, opdateres det sprog alle steder, hvor udsagnsordet optræder: afsnittet **Relationer** på et kort, inventarets relationskolonner, rapporter, portaler og diagrammer. Andre sprog beholder deres egen ordlyd, indtil du oversætter dem.

Brug **Administrér oversættelser** øverst på fanen Relationer, over dens underfaner, til at oversætte alle relationers udsagnsord til hvert aktiveret sprog på én gang. Vælg en sprogfane, udfyld ordlyden ved siden af den engelske kilde, og gem — tælleren på hver fane viser, hvor mange udsagnsord det sprog stadig mangler. Engelsk står ikke her, fordi det er ordlyden på selve relationen; et uoversat udsagnsord falder tilbage til den. Den samme dialog har et separat afsnit **Hierarkiske forbindelsestyper** med ordforrådet for hver hierarkisk korttype, så udsagnsord og forbindelsestyper oversættes i én omgang.

### Hierarkiske forbindelsestyper

For en korttype med hierarki slået til kan du definere **forbindelsestyper** — et kort ordforråd, der sætter etiket på hver forælder-barn-forbindelse. I et organisationstræ kan man for eksempel markere ét datterselskab som *kommercielt* og et andet som *salg*, uden at opfinde en relationstype mere.

1. Åbn underfanen **Hierarkiske forbindelsestyper** på fanen **Relationer** — hver korttype med hierarki slået til er anført der. (Den første underfane, **Relationstyper**, er den almindelige relationsliste.) En korttypes egen fane **Relationer** viser det samme som en enkelt linje øverst, afgrænset til den type.
2. Klik på **Rediger forbindelsestyper**, og tilføj én post pr. etiket med nøgle, navn og farve.
3. Oversæt navnene med knappen **Oversæt**, som enhver anden metamodel-etiket.

Redaktører vælger derefter en forbindelsestype i kortets **Hierarki**-sektion eller i inventarets kolonne **Forbindelsestype**. Etiketten hører til barnekortet og ryddes derfor automatisk, når det kort flyttes til øverste niveau.

At fjerne en forbindelsestype omskriver **ikke** de kort, der allerede bruger den: de beholder den gemte værdi og viser den som en ukendt forbindelsestype, indtil nogen ændrer den — så en utilsigtet fjernelse mister intet. Dialogen fortæller, hvor mange kort det berører, før du bekræfter.

### Relationsegenskaber

Nogle relationer bærer ekstra egenskaber, som du angiver på hvert enkelt link i stedet for på relationstypen. For eksempel har den indbyggede relation **Organisation → Applikation** (»bruger«) en **Brugstype**-egenskab — angiv den til **Ejer**, **Bruger** eller **Interessent** på hvert link. Dermed kan du modellere en applikation, der *ejes af* én organisation og *bruges af* andre, via en enkelt relationstype. Den valgte værdi vises som en farvet chip i kortets **Relationer**-sektion; angiv den, når du tilføjer relationen, eller senere via redigeringsikonet på relationsrækken.

Du kan også oprette **flere relationstyper mellem det samme par af korttyper** — for eksempel en organisation, der *ejer* en applikation, ved siden af en, der *bruger* den. Foretræk en egenskab, når du beskriver varianter af én og samme relation (det bevarer én kolonne i inventaret og én linje på et diagram); opret en anden relationstype, når relationerne reelt er forskellige og fortjener deres egne verber, egne egenskaber eller egne filtre. Når et par bærer mere end én relationstype, viser inventaret én kolonne pr. relationstype med dens verbum og den relaterede korttype som overskrift (*ejer Applikation*, *bruger Applikation*). På et kort beholder hver relationstype sit eget afsnit: afsnit, der peger på den samme korttype, vises sammen, og et kort, du har knyttet via mere end én af dem, er markeret med *Også …* i hvert af sine afsnit. En relationstype, hvis to ender er den samme korttype — en organisation, der *har lokation* en anden organisation — viser *begge* verber på et kort som to afsnit og i inventaret som to kolonner og to filterrækker; giv sådan en type en omvendt etiket, ellers læses de to afsnit ens.

Når et par bærer mere end én relationstype, kan rapporter, portaler og undersøgelser målrette en bestemt: Porteføljerapporten tilbyder en grupperingsakse og et filter pr. relation, Kapabilitetskortet tilføjer et filter pr. relation, portalens filtre og relationsafsnit mærkes med deres verbum, og en undersøgelses **relateret til**-filter får en **Via relation**-vælger. At vælge intet betyder fortsat „relateret via en hvilken som helst af dem“.

### Administrer relationsværdier

Klik på ikonet **Administrer relationsværdier** (etiket) på en relationsrække for at redigere værdierne for dens «type»-attributter. Du kan:

- **Tilføje dine egne værdier** til en eksisterende vælger — for eksempel en ny brugstype ud over Ejer / Bruger / Interessent.
- **Tilføje en helt ny type-vælger** til en relation, der ingen har, via **Tilføj type** — også på indbyggede relationer.

Indbyggede værdier (Ejer, Bruger, Interessent, flowretningsværdierne …) er **låst**: de kan ikke omdøbes, omfarves eller slettes. Du kan dog **skjule** en indbygget værdi, så den ikke længere vises i vælgeren på kort — en allerede valgt værdi forbliver synlig. Dine egne værdier kan redigeres og fjernes frit.

## ArchiMate-mapping { #archimate-mapping }

For at [ArchiMate-editoren](../guide/archimate.md) kan knytte diagrammer til kort, knytter metamodellen korttyper og relationstyper til ArchiMate 3-begreber.

**Korttyper og undertyper** mappes under **Architecture Studio → Kortmapping**, via [Enterprise Objects](../guide/archimate.md#enterprise-objects). En korttype kan mappes til flere elementer. En mapping kan gælde for hele korttypen eller for én undertype; et kort af en undertype kan knyttes til elementerne i begge. En mapping til et brugerdefineret eller skjult Enterprise Object tæller ikke, når et kort knyttes. Det ældre felt `archimate_type` vises stadig på korttyper i metamodel-API'et (`/metamodel/types`), men intet læser det, og en skrivning ignorerer det.

Når ArchiMate-modulet er aktiveret, kan metamodeladministratorer også vælge formen i afhængighedsvisningen under **Korttyper**. Åbn typen eller en af dens undertyper, se formen, og gem. Begge skærmbilleder redigerer samme indstilling. Vælg for eksempel **Node** for **Alle** og **Device** for **Hardware**. En Software-undertype uden mappinger arver Node. Brug **Brug denne form som standard** for at gøre et arvet eller automatisk valg eksplicit. Rydning af en indstilling bevarer dens tilknytninger. Hvis en anden administrator ændrer indstillingen først, skal du kontrollere den opdaterede værdi før du gemmer igen.

**ArchiMate-version** starter på **3.2**. En undertype bruger først sine egne mappinger og arver kun **Alle**, hvis den ingen har. Én egnet form vælges automatisk. Hvis flere er egnede, skal du vælge en standard. Åbn en undertype ved at klikke på dens navn. Versionsvælgeren starter med den overordnede types valg og ændrer kun undertypens formular.

![Formvælger for Hardware](../assets/img/da/archimate_type_shape_picker.png)

![Samme standard i kortmapping](../assets/img/da/archimate_shared_card_mapping.png)

**Kortmapping** og **Viewpoint-katalog** deler en versionsvælger i Architecture Studio. Når du forlader Studio, nulstilles den til **3.2**. Vælg **4.0** for at kontrollere tilgængeligheden. Kataloget er endnu ikke klar, så du kan ikke ændre former, mappinger eller viewpoints for 4.0. Under **Korttyper** kan du stadig redigere andre felter. Vælg **Tilbage til 3.2** for at se dine eksisterende indstillinger.

![ArchiMate 4.0](../assets/img/da/archimate_catalog_preview.png)

Hvis skift af version eller fane vil skjule ikke-gemte ArchiMate-ændringer, skal du vælge **Fortsæt redigering** for at afslutte dem. **Kassér og skift** kasserer kun den berørte ArchiMate-klade. Andre formularfelter bevarer deres værdier.

**Relationstyper** bærer selv deres mapping. Rediger den under **Relationer → Relationstyper** i relationstypens redigeringsdialog:

| Felt i dialogen | API-felt | Betydning |
|----|-------|---------|
| **ArchiMate-relation** | `archimate_type` | ArchiMate-relationen (for eksempel `Serving`, `Flow`, `Access`) |
| **ArchiMate-retning er omvendt (mål → kilde)** | `archimate_reversed` | Når det er sat, går ArchiMate-relationen fra målkortet til kildekortet; så «Organisation *bruger* Applikation» er et *Serving* fra applikationen til organisationen |
| **Adgangstype** | `archimate_access` | Kun for `Access`: `Access`, `Read`, `Write`, `ReadWrite` eller `crud` (følger relationens egne Create/Read/Update/Delete-flag) |

Element- og relationsnavnene er dem fra Open Groups udvekslingsformat. Standardværdierne kommer fra seed; de fulde standardtabeller findes i [Mappingen](../guide/archimate.md#mapping).

<div id="omkostningsposter" markdown="1">

## Omkostningsposter { #cost-items }

</div>

**Omkostningsposter** er kataloget over omkostningslinjer, som kort af typen Applikation og IT-komponent kan have (se [omkostningssektionen](../guide/card-details.md#omkostningssektion-applikation-og-it-komponent)). Det administreres under **Admin > Metamodel > Omkostningsposter**.

Hver post har en fast **nøgle**, en **etiket** og valgfri **oversættelser** af etiketten. Poster **arkiveres**, de slettes ikke: en arkiveret post kan ikke længere føjes til et kort, men beløb, der allerede er indtastet, tæller stadig med i TCO og i [Løbende omkostninger](../guide/reports.md#cost-report).

Den downloadbare [Excel-importskabelon](../guide/reports.da.md#import-costs-from-excel) bruger dette katalog. Når en katalogændring gemmes, opdateres referencearket til efterfølgende downloads. Den aktuelle skabelon genbruges, indtil kataloget ændres. Referencearket indeholder aktive nøgler i katalogrækkefølge, men ingen kortdata eller beløb.

Indtastning af beløb på et kort kræver `costs.edit` (eller en stakeholder-rolle, der må redigere kortet); ændring af kataloget kræver tilladelsen til administration af metamodellen.

<div id="licenstyper" markdown="1">

## Licenstyper { #license-types }

</div>

**Licensmålinger og licenstyper** er kataloget bag [licenssektionen](../guide/card-details.md#licenssektion-applikation-og-it-komponent) på kort af typen Applikation og IT-komponent. En **måling** er det, licenser tælles i; standardmålingerne er **Brugere** og **Installationer**. Hver måling har sine egne **licenstyper**, for eksempel *Business* og *Admin* under Brugere eller *Prod* og *No-Prod* under Installationer. Et kort registrerer sine antal pr. **par**, som *Brugere: Admin*, og antal fra forskellige målinger lægges aldrig sammen.

Du administrerer begge under **Admin > Metamodel > Korttyper > Licenstyper**. Dialogen **Licenstyper** viser målingerne og under hver måling dens typer:

- **Tilføj måling** og **Tilføj type** opretter en post med en fast **nøgle** (bogstaver, cifre og understregninger, begynder med et bogstav, låst efter oprettelsen), et **navn** og valgfrie **oversættelser** af navnet. En type oprettes inden for en måling og flyttes aldrig til en anden, så to målinger kan hver have en type med samme nøgle.
- **Rediger** ændrer navn og oversættelser; **Flyt op** og **Flyt ned** omordner. En type beholder en fast farve i diagrammerne efter sin rækkefølge inden for sin måling.
- **Arkivér** og **Gendan** erstatter sletning: intet slettes nogensinde. En arkiveret måling eller type kan ikke vælges til et nyt par, men antal, der allerede er indtastet, tæller stadig med i statusserne og i [Licensrapporten](../guide/reports.md#licensrapport), og den vises stadig i de år, der indeholder data for den.

To tilladelser styrer licensering. `licenses.view` lader en rolle læse licenserne på ethvert kort, og `licenses.edit` lader den ændre dem og importere dem fra Licensrapporten; en interessent på et kort kan også læse dem og redigere dem, når vedkommendes rolle må redigere kortet. Som standard har kun administratorer `licenses.edit`. Ændring af kataloget kræver tilladelsen til metamodeladministration.

### Overgang fra udvidelsen Licensing Analysis

Licensering er nu en del af Turbo EA. Ved opgradering flyttes data fra den tidligere udvidelse *Licensing Analysis* automatisk: de licenserede og faktiske antal går ind i det aktuelle regnskabsår for hvert kort, hver fritekstkategori bliver til en licenstype, udvidelsens tilladelser `ext.licensing.view` og `ext.licensing.manage` kopieres til `licenses.view` og `licenses.edit`, og udvidelsens fire antalsfelter fjernes fra kortene. Værdier, der ikke kunne flyttes, er opført i en rapport, der gemmes i programindstillingerne. **Afinstallér udvidelsen** efter opgraderingen (Admin → Udvidelser); dens gemte rapporter konverteres ikke.

### Målinger erstatter feltet Licensmodel

Tidligere versioner holdt licenstyperne i én flad liste, og et beskyttet felt **Licensmodel** på korttypen angav, hvilke målinger et kort sporede. Det felt og dets sektion **Licensering** findes ikke længere. Ved opgradering oprettes standardmålingerne **Brugere** og **Installationer**, og hver eksisterende licenstype placeres under den måling, hvis data den indeholder; en type, der bruges under begge målinger, duplikeres, og en type uden data knyttes til begge (arkivér det, du ikke har brug for). Antal, der allerede er gemt, bevares, også dem fra en måling, som kortet ikke sporede før: de vises nu, fordi deres par findes i deres år. Et kort har præcis de par, der er føjet til det for hvert år, så der er intet at markere på korttypen eller på kortet.

## Beregninger

Beregnede felter bruger admin-definerede formler til automatisk at beregne værdier, når kort gemmes. Se [Beregninger](calculations.md) for den fulde vejledning.

## ArchiMate®-tilknytning {: #archimate-mapping }

Turbo EA kan tegne diagrammer i [ArchiMate-notation](../guide/diagrams.md#archimate-notation), og afhængighedsvisningen kan vises i [ArchiMate-notation](../guide/reports.md#archimate-notation) på skærmen. Det, der afgør, hvordan et kort eller en relation tegnes dér, er den **tilknytning**, du vedligeholder i metamodellen: Hver korttype (og, hvis du vil, hver undertype) angiver det ArchiMate 4-element, den tegnes som, og hver relationstype angiver den ArchiMate-relation, den tegnes som. De indbyggede typer leveres tilknyttet; enhver værdi kan ændres eller ryddes, og brugerdefinerede typer kan tilknyttes på samme måde. En type uden tilknytning beholder Turbo EA's standardform eller standardpil i et ArchiMate-diagram.

### Korttyper og undertyper

En korttypes element angives inde i korttypen på tre steder, alle med den samme vælger **ArchiMate-element**. Listen er grupperet efter ArchiMate-lag (Motivation, Strategi, Forretning, Applikation, Teknologi, Implementering og migrering, Fælles) og kan søges i efter navn; ved siden af hvert element viser en lille tegning, hvordan det ser ud i et ArchiMate-diagram, i sit lags farve. Ryd feltet for at lade typen stå uden tilknytning.

**Når du opretter typen.** Dialogen **Opret korttype**, som **+ Ny type** åbner, har et felt **ArchiMate-element** lige under farven. Det er valgfrit: lad det stå tomt og angiv det senere.
**I typedetaljeskuffen.** Åbn en korttype: Feltet **ArchiMate-element** findes under **Typeegenskaber**, lige under **Farve** og over **Understøtter hierarki (forælder/barn)**, og det gemmes sammen med resten af typen.
**Pr. undertype.** En undertype kan tegnes som et andet element end sin korttype — en *Hardware*-IT-komponent som en Enhed, en *SaaS*-komponent som en Teknologitjeneste. Når du tilføjer en undertype med **Tilføj undertype** i skuffen, kan du med et felt **ArchiMate-element** under nøgle og etiket vælge det med det samme. For en eksisterende undertype klikker du på dens chip for at åbne dialogen **Undertypeskabelon** og vælger det i feltet **ArchiMate-element** øverst. Hvis feltet er tomt (det viser *Samme som korttypen*), tegnes undertypen som korttypens element.

Hvis en værdi er kommet med et importeret arbejdsområde, og denne version af Turbo EA ikke kender den, viser feltet den under **Findes ikke i denne ArchiMate-version**; den behandles som ikke tilknyttet, indtil du vælger et andet element.

### Relationstyper

Dialogerne til oprettelse og redigering af en relationstype har en liste **ArchiMate-relation** (vælg **Ikke tilknyttet** for at rydde den) og en kontakt **Går fra målet til kilden**.

En ArchiMate-relation har sin egen retning, og den er ikke altid den retning, din relations verbum læses i. Kontakten angiver, hvordan de to passer sammen: Slået fra går ArchiMate-relationen fra relationens kildekorttype til dens mål; slået til går den fra målet til kilden. Sætningen under kontakten beskriver resultatet med dine egne ord, så du kan tjekke det, før du gemmer.

For eksempel er den indbyggede relation **Organisation *bruger* Applikation** tilknyttet **Betjening** med kontakten slået til: I ArchiMate er det applikationen, der betjener organisationen, så linjen tegnes som *Applikation betjener Organisation* — pilespidsen for Betjening peger på Organisationen. **Applikation *understøtter* Forretningskapabilitet**, tilknyttet **Realisering** med kontakten slået fra, tegnes som *Applikation realiserer Forretningskapabilitet*.

Kontakten har kun betydning, når en relation er valgt; når relationen ryddes, ryddes den også.

### Standardtilknytningen

De indbyggede korttyper er tilknyttet som følger. En undertype, der ikke er nævnt, tegnes som sin korttypes element.

| Korttype | ArchiMate-element | Undertyper med eget element |
|----------|-------------------|-----------------------------|
| Mål | Mål | – |
| Platform | Gruppering | – |
| Initiativ | Arbejdspakke | – |
| Organisation | Forretningsaktør | Region → Lokation |
| Forretningskapabilitet | Kapabilitet | – |
| Forretningskontekst | Forretningsfunktion | Proces → Forretningsproces; Værdistrøm og Kunderejse → Værdistrøm; Forretningsprodukt → Produkt; ESG-kapabilitet → Kapabilitet |
| Forretningsproces | Forretningsproces | – |
| Applikation | Applikationskomponent | – |
| Grænseflade | Applikationsgrænseflade | – |
| Dataobjekt | Dataobjekt | – |
| IT-komponent | Node | Software → Systemsoftware; Hardware → Enhed; SaaS, PaaS og Tjeneste → Teknologitjeneste; AI-model → Artefakt |
| Teknologikategori | Gruppering | – |
| Leverandør | Forretningsaktør | – |

De indbyggede relationstyper er også tilknyttet — til Realisering, Betjening, Adgang, Tildeling, Aggregering, Flow, Udløsning, Påvirkning eller Association, hver med sin retning angivet — og det samme gælder afstamningsrelationstyperne (forgænger / efterfølger), der tegnes som Udløsning fra forgængeren til efterfølgeren. Åbn en vilkårlig relationstype for at se eller ændre dens tilknytning. Ændringer af tilknytningen registreres i Sikkerhed og administration-loggen.

### ArchiMate-farver {: #archimate-colours }

To handlinger i menuen **Flere handlinger** (knappen **⋮** for enden af bjælken på fanen **Korttyper**, efter **+ Ny type**) ændrer korttypernes farver i ét trin:

- **Anvend ArchiMate-farver** giver hver korttype, der er tilknyttet et ArchiMate-element, farven fra det elements lag — forretningstyper én farve, applikationstyper en anden og så videre. Korttyper uden element beholder deres farve. Markér **Nuancér typer, der deler et lag** for i stedet at give hver type i et lag sin egen lysere eller mørkere nuance af lagfarven, så for eksempel Organisation og Forretningsproces stadig kan skelnes.
- **Gendan standardfarver** sætter hver indbygget korttype tilbage til den farve, den blev leveret med. Brugerdefinerede korttyper beholder deres farve; ændr en tilbage i hånden i dens skuffe, hvis du har brug for det.

Hver handling åbner først en dialog, der viser hver korttype, der ville ændre sig, med nuværende og ny farve side om side, og gør intet, før du klikker på **Anvend på N typer** (eller **Gendan N typer**). Hvis alle typer allerede har farven, siger dialogen, at der intet er at ændre. Skjulte korttyper er med.

Disse handlinger ændrer **selve korttypernes farver**, så de nye farver vises overalt, hvor en typefarve bruges — inventaret, rapporter, Layered Dependency View og diagrammer i standardnotation — for alle brugere. Lagfarverne er separate, mørkere toner af de samme nuancer som de lyse udfyldninger, ArchiMate-diagrammer bruger, så ikoner og tekst forbliver læselige på en hvid side; diagrammer tegnet i ArchiMate-notation bruger altid ArchiMate 4-bibliotekets egne lagudfyldninger (de farver, DrawIO's ArchiMate 4-bibliotek giver hvert lag), uanset korttypernes farver. Hver farveændring registreres i Sikkerhed og administration-loggen, og en enkelt indbygget type kan stadig nulstilles med nulstillingsknappen ved siden af dens farveprøve.

ArchiMate® er et registreret varemærke tilhørende The Open Group.

## Tags

Tag-grupper og tags kan administreres fra dette faneblad. Se [Tags](tags.md) for den fulde vejledning.

## EA-principper

Fanebladet **EA-principper** lader dig definere de arkitekturprincipper, der styrer din organisations IT-landskab. Disse principper fungerer som strategiske rettesnore — for eksempel "Genbrug før Køb før Byg" eller "Hvis vi køber, køber vi SaaS".

Hvert princip har fire felter:

| Felt | Beskrivelse |
|-------|-------------|
| **Titel** | Et koncist navn for princippet |
| **Statement** | Hvad princippet siger |
| **Begrundelse** | Hvorfor dette princip er vigtigt |
| **Implikationer** | Praktiske konsekvenser af at følge princippet |

Principper kan **aktiveres** eller **deaktiveres** individuelt ved hjælp af omskifteren på hvert kort.

Hvert princip har et **referencenummer** (`P-001`, `P-002`, …), som tildeles ved oprettelsen og vises ved siden af titlen. Referencer nummereres pr. instans: et princip, der bringes ind via [workspace-overførsel](workspace-transfer.md), får det næste ledige nummer på målet.

### Eksport og import af principper {: #principles-import }

**Eksportér** (ved siden af **Nyt princip**) downloader alle principper som en `.xlsx`-fil med kolonnerne `reference_number`, `title`, `description`, `rationale`, `implications`, `is_active` og `sort_order`. Eksporten er en gyldig importfil, så du kan redigere principper i Excel og indlæse dem igen.

**Importér** indlæser principper samlet fra en `.xlsx`-fil. Klik på **Download skabelon** for at få en startprojektmappe, udfyld ét princip pr. række, og upload den. Hver række matches med et eksisterende princip først via `reference_number`, derefter via titlen (uden forskel på store og små bogstaver):

- Et matchet princip **opdateres** med de værdier, der afviger; hvis intet afviger, **springes** rækken **over**. Forhåndsvisningen viser hver opdateret række med de felter, den ændrer.
- Enhver anden række **opretter** et nyt princip med den næste ledige reference. En reference, der ikke findes på denne instans, genbruges ikke; forhåndsvisningen advarer om det.
- En række uden reference, hvis titel tilhører to principper, afvises som flertydig: tilføj referencen for at angive, hvilket du mener.
- En kolonne, der mangler i arket, lader feltet være uændret. En tom celle i `description`, `rationale` eller `implications` rydder den tekst; en tom celle i `is_active` eller `sort_order` lader værdien stå uændret. `title` er den eneste obligatoriske kolonne.
- `is_active` accepterer `true` / `false` (også `yes` / `no`, `1` / `0`); `sort_order` skal være et heltal. Nye principper uden `sort_order` tilføjes sidst på listen.
- En titel eller reference, der forekommer to gange i filen, eller en omdøbning til et andet princips titel, får rækken til at fejle.

Før der skrives noget, får du en forhåndsvisning af, hvor mange rækker der bliver oprettet, opdateret, sprunget over og fejler, med hver fejl og advarsel listet pr. række; intet ændres, før du bekræfter. Import kræver tilladelsen `admin.metamodel` og registreres i [sikkerheds- og administrationsloggen](audit-log.md).

### Import fra Principkataloget

Turbo EA leveres med et **kurateret referencekatalog med 10 industristandard EA-principper**, så du ikke skal starte fra en blank side. Åbn avatarmenuen i øverste højre hjørne og vælg **Referencekataloger → Principkatalog**. Derfra kan du:

- Søge og browse de medfølgende principper (titel, beskrivelse, begrundelse, implikationer).
- Multi-vælge de poster, du ønsker, og klikke på **Import** — valgte principper lander i EA-principper-fanebladet som standard, fuldt redigerbare rækker.
- Genimportere sikkert: principper, der allerede eksisterer (matchet af deres stabile katalog-ID), springes over, selv hvis du har omdøbt dem lokalt. Kataloget viser et grønt "Allerede importeret"-badge for disse.

Brug kataloget som udgangspunkt, og skræddersy derefter hvert princips titel, statement, begrundelse og implikationer til din organisation.

### Hvordan principper påvirker AI-indsigter

Når du genererer **AI Portfolio Insights** på [Porteføljerapporten](../guide/reports.md#ai-portfolio-insights), inkluderes alle aktive principper i analysen. AI'en evaluerer dine porteføljedata mod hvert princip og rapporterer:

- Hvorvidt porteføljen **stemmer overens med** eller **bryder** princippet
- Specifikke datapunkter som bevis
- Anbefalede korrigerende handlinger

For eksempel ville et "Køb SaaS"-princip få AI'en til at flage on-premise- eller IaaS-hostede applikationer og foreslå prioriteter for cloud-migrering.

## Metamodel-graf

![Metamodel-grafvisualisering](../assets/img/da/38_metamodel_graph.png)

Fanebladet **Metamodel-graf** viser et visuelt SVG-diagram over alle korttyper og deres relationstyper. Dette er en skrivebeskyttet visualisering, der hjælper dig med at forstå forbindelserne i din metamodel ved et blik.

<div id="compliance-reguleringer" markdown="1">

## Compliance-reguleringer { #compliance-regulations }

</div>

Fanebladet **Compliance-reguleringer** administrerer de regulatoriske rammer, som [Governance → Compliance-scanneren](../guide/grc.md#compliance) kører imod. Seks rammer leveres aktiveret som standard:

| Regulering | Omfang |
|------------|-------|
| **EU AI Act** | Krav til AI-/ML-systemer placeret på EU-markedet |
| **GDPR** | EU's generelle databeskyttelsesforordning |
| **NIS2** | EU's net- og informationssikkerhedsdirektiv 2 |
| **DORA** | EU's Digital Operational Resilience Act for finansielle enheder |
| **SOC 2** | AICPA Service Organization Controls Trust Services Criteria |
| **ISO/IEC 27001** | Informationssikkerhedsledelsesstandard |

For hver række kan du:

- **Aktivere/deaktivere** reguleringen med kontakten — deaktiverede rammer springes over ved hver efterfølgende scanning, og deres fund udelades fra dashboards. Eksisterende fund bevares (slettes ikke), hvis du aktiverer dem igen senere.
- **Redigere** titlen, omfangsbeskrivelsen og promptkonteksten, der bruges af LLM'en.
- **Tilføje en brugerdefineret regulering** med **+ Ny regulering** — for eksempel HIPAA, interne politikker eller sektorspecifikke rammer. Brugerdefinerede reguleringer er førsteklasses: de vises i per-regulering-fanebladet, bidrager til den overordnede compliance-score og understøtter alle de samme fund-handlinger (anerkend, accepter, forfrem til Risiko).
- **Slette** en brugerdefineret regulering — indbyggede reguleringer kan ikke slettes, kun deaktiveres.

Compliance-scanneren og risiko-forfremmelsesflowet fungerer, **selv når ingen AI-udbyder er konfigureret** — manuel fund-indtastning, statusovergange og forfremmelsesstien til Risiko forbliver alle tilgængelige. AI er kun påkrævet, når du faktisk udløser en ny scanning.

## Livscyklusfaser {: #lifecycle-phases }

Sektionen **Livscyklus** på hvert kort gennemløber fem faste faser: Planlagt, Indfasning, Aktiv, Udfasning og Udløb. Hvad hver fase betyder, varierer mellem organisationer – for eksempel om *Udfasning* stadig tillader nye brugere, eller hvornår en komponent regnes for *Udløb*. Fanen **Livscyklusfaser** lader dig skrive det ned én gang for hele arbejdsområdet.

Fanen viser ét tekstfelt pr. fase og en række sprogfaner (engelsk først, derefter hvert aktiveret sprog). I et nyt arbejdsområde er felterne forudfyldt med en standardforklaring af hver fase på alle sprog, så hjælpen er der fra start; ret en hvilken som helst tekst til, så den passer til, hvordan din organisation arbejder. Et sprog, der står tomt, viser den engelske tekst. Lad en fase stå tom for ikke at vise hjælp til den – hvis du tømmer alle fem faser og gemmer, fjernes hjælpen helt. Klik på **Gem** for at anvende teksterne.

Brugerne ser en fases hjælp som et infoikon ved siden af fasen på livscyklustidslinjen på hvert kort, som forbliver synligt, mens livscyklussen redigeres. Teksterne gælder for alle korttyper. Gemningen registreres i **Sikkerheds- og administrationsloggen**.

<div id="kortlayout-editor" markdown="1">

## Kortlayout-editor { #card-layout-editor }

</div>

For hver korttype styrer afsnittet **Layout** i typepanelet, hvordan kortdetaljesiden er struktureret:

- **Sektionsrækkefølge** — Træk sektioner (Beskrivelse, EOL, Livscyklus, Hierarki, Tags, Relationer og brugerdefinerede sektioner) for at omarrangere dem
- **Synlighed** — Skjul sektioner, der ikke er relevante for en type. Sektionen **End of Life** er undtagelsen fra «vist, medmindre skjult»: Den vises som standard kun på Applications og IT Components og er skjult på alle andre typer, også brugerdefinerede, indtil du slår den til. Dens kontakt afgør også, om typen indgår i End of Life-rapporteringen — se [End of life på andre korttyper](eol.md#end-of-life-pa-andre-korttyper)
- **Standardudvidelse** — Vælg, om hver sektion starter udvidet eller sammenklappet
- **Skjult fra filtre** — På en brugerdefineret sektion, og på sektionen Beskrivelse når den har egne felter, holder denne kontakt sektionens felter ude af filterblokkene i rapporterne, PPM-tavlen og webportalernes filterdialog. De vises ikke som standard, men enhver kan stadig tilføje dem med **Tilføj filter** (se [Filtrering af en rapports kort](../guide/reports.md#add-filter)). Brug den til sektioner med mange felter, der sjældent filtreres på, fx dem en udvidelse bidrager med. Den ændrer kun, hvilke filterrækker der vises: felterne kan stadig farve og gruppere en rapport
- **Kolonnelayout** — Indstil 1 eller 2 kolonner pr. brugerdefineret sektion
- **Flyt felter mellem afsnit** — Brug et felts **flyt**-handling (ved siden af knapperne rediger og slet) til at flytte det til et andet afsnit, mens dets konfiguration bevares

## Ressourcer

Fanen **Ressourcer** administrerer de to lister, der tilbydes på hver karts **Ressourcer**-fane:

- **Linktyper** — kategorien for et dokumentlink (f.eks. *Dokumentation*, *Kontrakt*, *Sikkerhed*). Hver linktype har også et **ikon**, der vises ved siden af linket.
- **Filkategorier** — kategorien, der tildeles en uploadet filvedhæftning.

For hver liste kan du:

- **Tilføje en post** — med en nøgle (en identifikator med små bogstaver, der gemmes på kort og er låst efter oprettelse), en visningsetiket og — for linktyper — et ikon.
- **Redigere** etiket, ikon, sorteringsrækkefølge og oversættelser pr. sprog for enhver post, inklusive de indbyggede.
- **Aktivere / deaktivere** en post med kontakten — deaktiverede poster forsvinder fra vælgeren, men eksisterende værdier på kort bevares.
- **Slette** en brugerdefineret post — indbyggede poster kan ikke slettes, kun deaktiveres.

En indbygget **Kontrakt**-linktype er aktiveret som standard. Begge lister indgår i **Workspace-overførsel**, så dine tilpasninger klones mellem instanser.
