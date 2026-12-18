# Project Master List (PML)

Åbn **Projektstyring → Projektliste** fra hovednavigationen for at følge initiativkort, budgetter, risici, opgaver og tidslinjer. Det åbner det eksisterende Project Master List-arbejdsområde med statusrapporter, økonomiopfølgning og Gantt-visninger.

Startsiden har to faner: **Realiseringsomkostninger**, den første og den, den åbner på, og **Portefølje**, tavlen over initiativer. Et link til `/ppm` uden fane, eller med en fane den ikke kender, åbner Realiseringsomkostninger; porteføljetavlen ligger på `/ppm?tab=portfolio`.

!!! note
    PML-modulet kan slås til eller fra af en administrator i [Indstillinger](../admin/settings.md). Når det er slået fra, skjules PML-navigation og -funktioner.

## Realiseringsomkostninger {: #build-cost }

![PML-rapport Realiseringsomkostninger](../assets/img/da/107_ppm_build_cost.png)

**Realiseringsomkostninger** viser, hvad initiativporteføljen koster, fordelt på Leverandør, med det ERP-beløb der er bogført på den. Det er den samme rapport som posten **Realiseringsomkostninger** i menuen **Rapporter**, som åbner den på `/reports/build-cost` (posten er skjult, når PML er slået fra). Rapporten **Driftsomkostninger** i samme menu dækker kun applikationer og IT-komponenter; de to stemmer bevidst ikke overens, fordi Realiseringsomkostninger rapporterer pr. initiativ.

Rapporten viser **kun de initiativer, hvis omkostninger du kan se**, og kun aktive: et arkiveret initiativ tælles ikke med. Hvert initiativ tæller kun **sine egne** linjer. Et overordnet initiativ lægger ikke de underordnede initiativer sammen, og siden siger det under kortene. Hver total er summen af de initiativer, rapporten viser. Hvis du ikke kan se omkostninger for noget initiativ, viser rapporten *Ingen initiativer at rapportere om.* og siger intet om adgang.

### Værktøjslinje

- **Alle kort** — indsnævrer rapporten til de initiativer, du vælger. Deres underordnede initiativer medtages også.
- **Time Travel** — regnskabsåret, med det aktuelle valgt fra start. Det tilbyder de år, der har linjer (se [Regnskabsår](#build-cost-fiscal-years)).
- **Filtre** — initiativets felter og relaterede kort, som på porteføljetavlen, med **Medtag underkort**. Tags tilbydes ikke. Filtrene anvendes af serveren, så et tal og den liste det summerer altid stemmer overens.

Brug titellinjen til at udskrive rapporten eller gemme den som en gemt rapport.

### Regnskabsår {: #build-cost-fiscal-years }

Hver linje hører til det år, den er dateret i: en budgetlinje til sit regnskabsår, en omkostningslinje og dens ERP-beløb til sin dato. Et initiativ tæller i det valgte år, når det har en linje i det år. Budget og omkostninger blandes aldrig på tværs af år i ét tal. Regnskabsår starter i den måned, der er sat under [Indstillinger](../admin/settings.md#fiscal-year-start).

- **Omkostningsposter uden dato** hører til intet år. Deres sum vises i en note: *Omkostningsposter uden dato: …, uden for alle regnskabsår*.
- **Prognoseåret** (det aktuelle regnskabsår + 1) tilbydes også. Omkostninger og ERP viser nul dér, og en note siger det.

### Indsnævring efter Leverandør

Filteret **Leverandør** indsnævrer linjerne, ikke kun initiativerne. Med en leverandør valgt beholder rapporten de initiativer, der er knyttet til den, og tæller kun den leverandørs linjer, så totalen læses som *hvor meget der går til denne leverandør*. Hver omkostningspost har en **effektiv leverandør**: sin egen eller ellers budgetlinjens leverandør, som er den overordnede leverandør.

- En budgetlinje tæller, når dens leverandør er en af de valgte leverandører.
- En omkostningslinje og dens ERP-beløb tæller, når leverandøren på dens budgetlinje, eller dens effektive leverandør, er en af de valgte leverandører.

Så med en **overordnet** leverandør valgt tæller dens budgetlinjer, og det samme gør omkostningslinjerne for den leverandør og dens underleverandører. Med en **underordnet** leverandør valgt tæller den leverandørs omkostningslinjer, men ingen budgetlinje, fordi budgettet holdes af den overordnede leverandør. I det tilfælde siger en note på siden det: den underordnede leverandør vises uden budget, og Budget brugt og Initiativer over budget vises så uden budget. En leverandør, du ikke kan læse, vises som *Ikke angivet* og matcher intet. Alle andre filtre vælger initiativer og beholder alle deres linjer.

### KPI-felter

| Felt | Betydning |
|------|---------|
| **Initiativer** | Antallet af initiativer i rapporten |
| **Tildelt budget** | Budgetlinjer for året |
| **Samlede tildelte omkostninger** | Faktiske omkostninger på omkostningslinjerne |
| **ERP i alt** | ERP-beløb på omkostningslinjer dateret i året |
| **Budget brugt** | Omkostninger ÷ budget, i procent. Med et budget på 0 vises *n/a* |
| **Resterende budget** | Budget − omkostninger |
| **Initiativer over budget** | Initiativer, hvis omkostninger er større end deres budget. Med et budget på 0 tæller et initiativ med en vilkårlig omkostning som over budget |

En anden række giver et **earned value-estimat** for hele porteføljen: **CPI**, **EAC** og **Afvigelse ved afslutning**, med de samme formler som et initiativs fane **Budget & omkostninger**. Hvert felt har et **(i)** med formlen, et eksempel og antallet af udeladte initiativer. Porteføljens CPI er summen af earned value divideret med summen af omkostninger, over de initiativer der har en færdiggørelse (0 % medregnet), en omkostning og et budget; EAC og afvigelse ved afslutning bruger budgettet for præcis de samme initiativer. Rækken dækker rapportens initiativer med mindst én talt linje i et hvilket som helst år, og bruger samlede livstidstal, så den følger ikke regnskabsåret. Hvert initiativ tæller kun sine egne linjer, så et programs CPI her kan afvige fra det på dets side. Uden noget at beregne, eller med en CPI på 0, viser et felt *n/a*.

### Diagrammer

Visningen **Diagrammer** har tre diagrammer. Hvert diagrams undertitel nævner det spørgsmål, det besvarer.

- **Hvor omkostningerne går hen, efter overordnet Leverandør** (donut) — de samlede omkostninger, opdelt efter leverandøren på budgetlinjen. En omkostning uden leverandør og en leverandør, du ikke kan læse, havner under *Ikke angivet*, så udsnittene summerer til de samlede omkostninger.
- **Hvilke leverandører der får pengene** (søjler, sorteret) — de samlede omkostninger hver effektiv leverandør modtager. De seks største leverandører vises, resten samles som *Andre*.
- **Budget, omkostninger og ERP pr. initiativ** (søjler, fuld bredde) — de ti initiativer med de højeste omkostninger, med deres budget, omkostninger og ERP-beløb side om side.

Klik på et punkt i et diagrams forklaring for at skjule eller vise dets serie; totalerne følger de viste serier.

Klik på et udsnit af en donut, en søjle i leverandørdiagrammet eller en søjle i initiativdiagrammet for at indsnævre [initiativlisten](#build-cost-list) nedenfor til de initiativer, der ligger bag.

**Kreditnotaer.** En omkostningslinjes faktiske omkostning kan være negativ. Felterne og søjlerne bruger nettobeløbene. En donut udelader alle udsnit, hvis netto er nul eller derunder, og en note under den lister disse udsnit med deres beløb.

### Radarvisning {: #build-cost-radar }

Ved siden af **Diagrammer** viser **Radarvisning** den samme rapport som to radarer, den ene over den anden. **Tabel** åbner [tabelvisningen](#build-cost-table). Hver akse er én værdi af det felt, du vælger, og den ydre ring er skalaen.

![Radarvisning af realiseringsomkostninger](../assets/img/da/108_ppm_build_cost_radar.png)

**Hvor pengene går hen** (den første radar) sammenligner akserne efter det mål, du vælger:

- **Radiale akser** — akserne. Vælg et initiativfelt med enkeltværdier, **Leverandør** eller **Organisation**.
- **Mål** — antallet af initiativer, **Budget**, **Omkostninger** eller **ERP**-beløbet.
- **Serier** — de farvede polygoner. Vælg **Kategori** eller et valgfelt, eller et beregnet tekstfelt, på budget- og omkostningslinjerne. Hver serie stables på sin akse. Klik på et punkt i forklaringen for at skjule eller vise det; akserne følger de synlige serier.
- **Skala** — **Total** (målet summeret over alle akser) eller **Delsum** (den største akse).

**Hvordan det er fordelt** (den anden radar) bruger det samme mål og de samme stablede polygoner med sine egne serier:

- **Radiale akser** og **Mål** — delt med den første radar: ændrer du en af dem i en af radarerne, ændres den i begge.
- **Serier** — de farvede polygoner. Vælg et af de felter, der tilbydes til akserne (samme liste som Radiale akser).
- **Skala** — sin egen, **Total** eller **Delsum**.

Klik på et akselnavn, et polygon eller en søjle i en radar for at indsnævre [initiativlisten](#build-cost-list) nedenfor til de initiativer, der ligger bag.

Under hver radar nævner **Min** og **Max** den laveste og den højeste akse med dens værdi, og **spredningen** er maksimum divideret med minimum. Kun akser over nul læses; akser ved nul eller derunder listes under radaren. Når ingen akse er over nul, viser spredningen *n/a*.

**Tællereglerne**

- **Leverandør**-akser bruger hver linjes leverandør, som ved indsnævringen efter Leverandør ovenfor: en budgetlinje tæller på sin egen leverandør, og en omkostningslinje og dens ERP-beløb på deres effektive leverandør. Intet tælles to gange, så akserne summerer til målet.
- **Organisation**-akser placerer hvert initiativ under én organisation, den første den er knyttet til.
- **Antal initiativer** tæller et initiativ én gang i hver serie, hvor det har en linje. Et initiativ med linjer i to serier tæller i begge, så den stablede total kan være højere end antallet af initiativer.
- En omkostningslinje tager værdierne fra sin budgetlinje, og dens ERP-beløb tager værdierne fra sin omkostningslinje. En serie efter omkostningspost lægger budgetlinjerne under *Ikke angivet*.

Med færre end tre akser kan en radar ikke tegnes, så grupperede søjler erstatter den, med samme forklaring og samme Min og Max.

Visningen og vælgerne for de to radarer gemmes sammen med rapporten, så en gemt rapport åbnes i samme visning. Et felt, der ikke længere findes, falder tilbage til sin standardværdi. Valget i forklaringen gemmes ikke.

### Initiativliste {: #build-cost-list }

Under diagrammerne og radarerne viser en liste rapportens initiativer med deres **Budget**, **Omkostninger** og **ERP** for året samt deres datoer. Navnet linker til kortet. Klik på et element i et diagram eller en radar for at filtrere listen: en chip angiver valget, og dens **×** fjerner det. Klik igen på det samme element, eller skift visning, for også at fjerne det. Valget gemmes ikke med rapporten.

### Tabelvisning {: #build-cost-table }

**Tabel** viser rapportens initiativer, ét pr. række, med **Navn**, **ID** og alle felterne på korttypen Initiativ, i samme rækkefølge som kortsiden. Omkostningsfelter vises kun, hvis du må se omkostninger. Tabellen kan rulles sidelæns. Visningen gemmes med rapporten, og **Nulstil** vender tilbage til Diagrammer.

!!! tip
    Et projekts plan (arbejdspakker, milepæle, opgaver og afhængigheder, med deres eksterne referencer), statusrapporter, risici og opgavekommentarer kan også læses og vedligeholdes fra en AI-assistent via [MCP-serveren](../admin/mcp.md#available-capabilities) med de samme tilladelser, `ppm.view` / `ppm.manage`. Hver ændring vises først som en forhåndsvisning; arbejdspakker, opgaver, rapporter og risici slettes kun her.

## Portefølje-dashboard

![PML Portefølje-dashboard](../assets/img/da/40_ppm_portfolio.png)

Fanen **Portefølje** (`/ppm?tab=portfolio`) er PML's hovedtavle. Den tilbyder:

- **KPI-linje** — Antallet af initiativer, deres samlede budget (hvor omkostninger vises for dig) og hvor mange der er På sporet, I fare og Ude af spor i tidsplanen. Tallene følger porteføljen: søgningen, den valgte undertype og sektionen **Filtre** indsnævrer dem til de initiativer, du ser på
- **Gantt-oversigt** — Tidslinjebjælker, der viser hvert initiativs start- og slutdatoer, med RAG-sundhedsindikatorer
- **Datoer-kolonnen** — Ved siden af hvert initiativ en linje **Plan** med dens kvartaler og en linje **Faktisk** med dens faktiske start- og slutdato, hver indledt af en prik i farven på dens Gantt-bjælke. Linjen **Faktisk** vises kun, når initiativet har faktiske datoer, og de vises for dig. Kolonnen **PM** står til højre, før **Rapport**.

### Gruppering og filtrering

Brug værktøjslinjen til at:

- **Gruppere efter** en hvilken som helst relateret korttype (f.eks. Organization, Platform) for at se initiativer grupperet efter forretningsenhed eller teknologiplatform. Et initiativ, der er relateret til flere kort af den type — f.eks. to Applications — vises i hver af deres grupper og tæller med i hver gruppes totaler; KPI-linjen tæller det stadig kun én gang
- **Gruppere efter** en undertype af Initiativ (f.eks. Program), vist i en anden sektion af samme menu, for at se hvert program med alle initiativer under det (se nedenfor)
- **Filtrere efter undertype** (Idea, Program, Project, Epic)
- **Søge** efter initiativnavn
- **Vise hierarki** for at indlejre initiativerne i hver gruppe under deres overordnede initiativ (se nedenfor)
- **Undergruppere efter undertype** for at opdele hver gruppe efter undertype (se nedenfor)

Disse indstillinger gemmes i URL'en, så opdatering af siden bibeholder din nuværende visning, og et link, du deler, åbner den samme portefølje. Porteføljen husker også sin søgning, gruppering, undertype, hierarkiindstillinger og filtre i din browser og gendanner dem, når du vender tilbage — fra PML-menuen eller med tilbage-pilen efter at have åbnet et initiativ. Et link, der har sine egne indstillinger med, åbner med dem, og de bliver de huskede. Ikonet **Nulstil til standarder** i titellinjen sætter porteføljen tilbage til standardindstillingerne.

#### Sektionen Filtre

Under værktøjslinjen ligger sektionen **Filtre**, der er foldet sammen første gang du åbner porteføljen, så porteføljen forbliver synlig, og derefter som du sidst forlod den; mens den er foldet sammen, viser en chip i dens overskrift, hvor mange filtre der er aktive. Fold den ud for at indsnævre porteføljen med de samme filtre som rapporterne:

- **Relaterede kort** — beholder de initiativer, der er knyttet til de kort, du vælger, for eksempel en Organisation eller en Applikation. **Medtag underkort** beholder også de initiativer, der er knyttet til kortene under et valgt kort i dets hierarki
- **Tags** — beholder de initiativer, der har de tags, du vælger
- **Felter** — beholder de initiativer, hvis egne felter (attributterne for korttypen Initiativ) matcher de værdier, du vælger Felter i en sektion, som en administrator har markeret **Skjult fra filtre**, vises ikke, men **Tilføj filter**-chippen i enden af rækken lister dem, med søgning på felt- eller sektionsnavn; et tilføjet felt har en **×**-knap, der fjerner det og dets værdier. **Tilføj filter** tilbyder også tekst-, tal- og datofelter — en kode, der indeholder noget tekst, et budget mellem to beløb, et datointerval — og omkostningsfelter til dem, der må se omkostninger (se [Tilføjelse af felter at filtrere på](reports.md#add-filter))
- **Interessenter** — beholder de initiativer, hvor en interessentrolle varetages af en af de personer, du vælger (ét valgfelt pr. rolle; **(tom)** beholder de initiativer, hvor ingen har rollen). Det vises kun for personer, der må se, hvem der er tildelt et kort, og læser dagens tildelinger (se [Filtrering efter interessenter](reports.md#stakeholder-filter)). Et porteføljelink med et interessentfilter viser alle initiativer for en læser uden den tilladelse: filteret ignoreres for vedkommende

Aktive filtre gemmes i URL'en og huskes sammen med resten af porteføljen, så et link, du deler, åbner den samme portefølje, og de står i parameterlinjen på en udskrift eller eksport. De felter, du har tilføjet, følger med i linket og huskes også. **Ryd alle** tømmer værdierne i sektionen Filtre, beholder de tilføjede felter og lader resten af værktøjslinjen være, som den er; **Nulstil til standarder** fjerner også de tilføjede felter.

#### Vis initiativhierarkiet

Når nogle initiativer i porteføljen har et overordnet initiativ, der også er i porteføljen, tilbyder værktøjslinjen **Vis hierarki**. Når det er slået til, viser hver gruppe sine initiativer som et træ: et underordnet initiativ står indrykket under sit overordnede, pilen foran et overordnet initiativs navn folder dets undertræ sammen eller ud, og hver række viser sin undertype, så hvert niveaus rolle (for eksempel Program → Project → Epic) forbliver synlig. **Visningsdybde** begrænser træet til de første niveauer (*Niveau 1*, *Niveau 2*, … eller *Alle niveauer*).

Grupperingen kommer stadig først: hierarkiet indlejres **inden for hver gruppe**, så et initiativ, hvis overordnede hører til en anden gruppe, vises som en række på øverste niveau i sin egen gruppe. Filtrene anvendes først, og træet viser det, der er tilbage: når søgningen eller undertypefilteret udelader et overordnet initiativ, rykker dets underordnede op på øverste niveau i stedet for, at det overordnede bevares som kontekst.

![PML-portefølje med hierarkiet vist](../assets/img/da/101_ppm_portfolio_hierarchy.png)

#### Undergruppér efter undertype

**Undergruppér efter undertype** deler hver gruppe op i én undergruppe pr. undertype i den rækkefølge, undertyperne er defineret på Initiative-typen, med initiativer uden undertype til sidst. Hver undergruppe har sin egen overskrift, kan foldes sammen for sig og har sin egen totallinje; gruppens totaler dækker stadig alle dens initiativer. Kontakten er ikke tilgængelig, mens hierarkiet vises, fordi træet allerede spænder over undertyperne.

#### Gruppér efter en undertype af Initiativ

Menuen **Gruppér efter** har to sektioner: **Relaterede korttyper** og **Initiativ-undertyper**, de undertyper der er defineret på typen Initiativ. Vælger du en undertype — f.eks. **Program** — viser tavlen én gruppe pr. program-initiativ. Programmet navngiver sin gruppe og er **kun dens overskrift, aldrig en række**; gruppen rummer **alle initiativer under det, i enhver dybde** og uanset undertype, så et program under et andet program er en række i det øverste programs gruppe.

Gruppens bundlinje træder i stedet for totalrækken: Den bærer undertypens navn og viser programmets **egne** budget, realiserede tal og datoer eller — hvor det ingen egne har — tallene **afledt** af initiativerne under det, tegnet med kontur, stiplet og i kursiv som beskrevet under *Summér tal op til overordnede initiativer*. Initiativer uden noget program over sig vises under **Ugrupperet**. Et mellemliggende initiativ, som du ikke kan se, som er arkiveret, eller som en portal ikke udgiver, **bryder kæden**: Det, der ligger under det, grupperes ikke længere under programmet ovenover. **Vis hierarki** vises kun, når noget er indlejret under et programs direkte børn, og undertypefilteret tilbyder ikke den grupperende undertype, fordi dens initiativer er overskrifter og ikke rækker.

#### Summér tal op til overordnede initiativer

Hvert initiativ viser sine egne tal, når det har nogen: et overordnet initiativs CapEx- og OpEx-bjælker dækker de budget- og omkostningslinjer, der er registreret på det selv, og dets Gantt-bjælke dets egne start- og slutdatoer. Et overordnet initiativ **uden egne budgetlinjer** viser i stedet budgettet for initiativerne under det, og et **uden egne omkostningslinjer** deres realiserede tal; i begge tilfælde tegnes bjælken **omridset** med kursive tal, og dens værktøjstip angiver, hvilken halvdel der kommer nedefra. Et initiativ **uden hverken start- eller slutdato** spænder fra den tidligste start til den seneste slutning under det, tegnet som en **stiplet** bjælke med kursive kvartaler. Et værktøjstip fortæller i begge tilfælde, hvor mange initiativer det dækker. De tre regler er uafhængige af hinanden — et program, der har budgettet, mens dets projekter registrerer forbruget, viser sit eget budget over for deres realiserede tal, og et program kan have egne datoer og alligevel vise sine projekters omkostninger — og én budgetlinje, én omkostningslinje eller én dato på det overordnede initiativ er nok til at skifte den del tilbage til dets egne tal. Kun de initiativer, du kan se, tæller med, og på en portal kun dem, portalen udgiver. Gruppetotalerne og KPI-linjen lægger fortsat kun registrerede linjer sammen, så hvert tal tælles én gang.

De afledte tal findes kun på PML-tavlen og på initiativets egne faner **Oversigt** og **Budget og omkostninger**. Hvis du vil have en sammenlagt total med i inventaret, rapporter eller en portal, skal du definere et beregnet felt, der lægger hvert niveaus eget budget til de underordnedes totaler — se [Summér PML-tal op gennem initiativhierarkiet](../admin/calculations.md#rolling-ppm-figures-up-the-initiative-hierarchy). En PML-ændring på et underordnet initiativ kører beregningerne igen for alle initiativer over det, så det overordnedes total flytter sig med det samme.

### Udskrivning og eksport

Porteføljen tilbyder de samme handlinger i titellinjen som rapporterne:

- **Udskriv / Gem som PDF** — printerikonet udskriver porteføljen, som den ser ud på skærmen. Fanebjælken, filterværktøjslinjen og pop op-vinduer ved museover udelades, den aktive gruppering, undertype og søgning samt filtrene i sektionen Filtre udskrives som en kompakt parameterlinje, og tidslinjegitteret beskæres ikke længere, så alle kolonner er med på siden. Når hierarkiet eller undergrupperingen er slået til, nævner parameterlinjen også det, med visningsdybden.
- **Eksportér til PowerPoint (.pptx)** — fra **⋮**-menuen. Det første dias indeholder titlen, tidsstemplet for genereringen og de aktive filtre sammen med porteføljen i præsentationskvalitet; lange porteføljer fortsætter på flere dias og opdeles kun mellem initiativer — aldrig midt i en række, en gruppeoverskrift eller en totallinje.
- **Eksportér til Excel (.xlsx)** — også fra **⋮**-menuen. Én række pr. initiativ med gruppe, undertype, projektleder, start- og slutdato, de tre sundhedsvurderinger, planlagt og faktisk CapEx/OpEx samt datoen for den seneste statusrapport. Rækkerne følger rækkefølgen på skærmen; mens hierarkiet vises, angiver en kolonne **Overordnet** hvert initiativs overordnede initiativ. Tre kolonner, **Budget fra**, **Omkostninger fra** og **Datoer fra**, angiver, om en rækkes budget, realiserede tal og datoer er dens egne eller summen af initiativerne under den. Når tavlen er grupperet efter en undertype af Initiativ, er det grupperende initiativ **den første række i sin gruppe**, med de tal dets bundlinje viser.

## Initiativ-detaljevisning

Faktisk start og faktisk slut er indbyggede felter på initiativkortet. Du kan ændre eller rydde værdierne. En administrator kan ændre etiketter og placering i Metamodel. Feltdefinitionerne kan ikke slettes.

Klik på et initiativ for at åbne dets detaljeside med syv faner:

### Overview-fane

![PML Initiativ-overblik](../assets/img/da/41_ppm_overview.png)

Overblikket viser et resumé af initiativets sundhed og økonomi i én kolonne i denne rækkefølge:

- **Beskrivelse** — Vises, når initiativet har en
- **Tidslinje** — planlagte og faktiske datoer og to spor på samme kvartalsskala, med ringen **Fuldførelse** ved siden af datoerne
- **Sundhedsoversigt** — Rapportdatoen, indikatorerne for tid, omkostning og omfang og tre tekster (resumé, resultater, næste skridt) fra den seneste statusrapport, afhængigt af synlighedstilladelser. **Administrer** åbner statusrapport-editoren til en ny rapport
- **Risikostyring** — De aktive risici (åbne og under afbødning): felter, en donut efter scoreinterval, hvis forklaring du klikker på for at skjule eller vise et interval, et diagram efter status og et kompakt varmekort. **Administrer** åbner popup'en **Administrer** på fanen **Risici**
- **Økonomi** — Budget vs. omkostninger for i alt, CapEx og OpEx, med afvigelsen (omkostninger minus budget: grøn under budgettet, gul over); vises for læsere, der må se omkostninger

Knapperne **Administrer** kræver PML-administrationstilladelsen og redigeringsrettigheder på kortet. Sidens tilbagepil, i overskriften og på en telefon, fører tilbage til fanen **Portefølje**.

- **Tal nedefra** — Når initiativet ikke har egne budgetlinjer, viser dets samlede budget, dets budgetbjælker og variansen i stedet budgettet for initiativerne under det: i kursiv, markeret med en ↳-pil, med budgetsporet omridset og et værktøjstip, der fortæller, hvor mange initiativer de dækker. Når det ikke har egne omkostningslinjer, kommer dets realiserede tal nedefra på samme måde, med forbrugsbjælkerne omridset. De to sider afgøres hver for sig, og den første egne linje skifter den side tilbage til initiativets egne tal.
- **Under dette initiativ** — Når initiativet har initiativer under sig, viser en linje under budgetbjælkerne, hvor mange der er, deres samlede budget og faktiske forbrug samt det tidsrum, deres datoer spænder over. Den vises ved siden af initiativets egne tal og lægges aldrig til dem. Når både budgettet og de realiserede tal allerede kommer nedefra, beholder linjen kun antallet og tidsrummet.

### Statusrapporter-fane

![PML Statusrapporter](../assets/img/da/42_ppm_status_reports.png)

Månedlige statusrapporter sporer projektsundhed over tid. Hver rapport indeholder:

| Felt | Beskrivelse |
|------|-------------|
| **Rapport-dato** | Datoen for rapporteringsperioden |
| **Tidsplan-sundhed** | On Track, At Risk eller Off Track |
| **Omkostnings-sundhed** | On Track, At Risk eller Off Track |
| **Scope-sundhed** | On Track, At Risk eller Off Track |
| **Resumé** | Ledelsesresumé af aktuel status |
| **Resultater** | Hvad der blev opnået i denne periode |
| **Næste skridt** | Planlagte aktiviteter for næste periode |

Hver af de tre tekster er begrænset til 250 tegn. Editoren viser en tæller og afviser mere.

### Budget og omkostninger-fane

![PML Budget og omkostninger](../assets/img/da/43_ppm_budget_costs.png)

**Planlagt budget** viser hver budgetlinje med kolonnerne **Regnskabsår**, **Kategori** (CapEx eller OpEx) og **Leverandør**. Tabellerne ruller sidelæns, når de er bredere end siden. Fold en budgetlinje ud for at se dens **Omkostningsposter**. Fold en omkostningspost ud for at se **Faktisk faktureret**. Regnskabsårets start følger [Indstillinger](../admin/settings.md#fiscal-year-start).

Indtast budget-, omkostnings-, ERP- og fakturabeløb uden moms. En omkostningspost har et Planlagt, et Faktisk og et ERP-beløb, hver i sin egen kolonne. Brug Faktisk faktureret til at registrere allerede udstedte fakturaer.

- Tabellerne for budget, omkostningsposter og fakturaer tilbyder kun oprettelse, redigering og sletning.
- Opret en omkostningspost fra budgetlinjen. Ældre rækker uden budget står under **Omkostninger uden budget**.
- Registrér fakturadato, dokumentreference og beløb. Dækker en faktura flere omkostningsposter, registrerer du den relevante del under hver post.
- En omkostningspost viser faktisk omkostning, faktureret beløb og rest til fakturering. Resten er faktisk omkostning minus faktureret beløb og kan være negativ. Budgettet summerer sine tilknyttede poster. Delsummer grupperer budgetlinjer efter regnskabsår og kategori.
- Budgettet, de faktiske omkostninger og diagrammerne bruger de registrerede budget- og omkostningsbeløb. Når du registrerer en faktura, ændres faktureringstallene, mens budget- og omkostningsbeløbene bevares.

Hvis administratoren har konfigureret en leverandør på budgettet, vises den i kolonnen **Leverandør**, og omkostningsposten arver den og kan vælge en tilladt direkte underleverandør. Feltet gentages ikke blandt de supplerende felter. Se [Konfigurér budget og omkostninger](../admin/settings.md#pml-budget-costs) for supplerende og beregnede felter.

Hvis initiativet ikke har egne budget- eller omkostningsposter, kan det pågældende tal komme fra synlige underordnede initiativer. Budget og omkostning vurderes uafhængigt, og afledte rækker viser en streg for tilknyttede omkostninger og fakturering. Budget- og omkostningstotalerne opdaterer `costBudget`, `costActual` og `costErp` (**Omkostninger ERP**) på initiativkortet automatisk. Når initiativet har egne omkostningsposter, beregnes felterne automatisk og er skrivebeskyttede på kortet.

#### Totaler

En bjælke øverst på fanen opsummerer initiativets penge over hele dets levetid:

- **Samlet budget** og **Samlede omkostninger** — beløbene registreret under Planlagt budget og Omkostningsposter. Klik på **Samlet budget** for at se budget, omkostninger og afvigelse opdelt på **CapEx** og **OpEx**.
- **Afvigelse** — omkostninger minus budget, med dens procentdel af budgettet. Den er grøn, så længe omkostningerne er under budgettet, og gul over det. Oversigten og initiativrapporten viser samme tal.
- **Faktureret i alt** og **Resterende at fakturere** — det, der er faktureret, og de omkostninger, der endnu ikke er faktureret, hver som procent af Samlede omkostninger. De tæller alle omkostningsposter med, også omkostninger uden budget, så de kan være højere end sumlinjen under Planlagt budget.

En anden række giver et **estimat af earned value**, opbygget af initiativets færdiggørelse (dets arbejdspakker) og totalerne ovenfor. Hvert felt har et **(i)** med formlen og et gennemregnet eksempel ud fra initiativets egne tal:

- **EV** (earned value) = Færdiggørelse × Budget
- **CPI** (omkostningsydelse) = EV ÷ Omkostninger. Under 1 er forbruget foran det udførte arbejde; over 1 er det bagud.
- **EAC** (estimat ved færdiggørelse) = Budget ÷ CPI
- **Afvigelse ved færdiggørelse** = EAC − Budget. Positiv betyder en forventet overskridelse (gul), negativ en forventet besparelse (grøn). Den har samme fortegn som Afvigelse; klassisk earned value management skriver den den modsatte vej.

Det er estimater: Færdiggørelse er ikke en regnskabsmæssig værdi, og de bruger totaler for hele levetiden, så de følger ikke regnskabsåret. Uden arbejdspakker, omkostninger eller budget viser felterne **n/a**.

#### Omkostninger efter Leverandør

Under bjælken viser tre diagrammer, hvor pengene går hen:

- **Hvor går omkostningerne hen, efter overordnet Leverandør** — en ring med Samlede omkostninger efter budgetlinjens Leverandør. De seks største har hver deres segment, resten samles under **Andre**; midten viser summen af de synlige segmenter.
- **Hvilke Leverandører får pengene** — søjler med Samlede omkostninger efter Leverandøren for hver omkostningspost (underleverandøren, når en er valgt), farvet ligesom deres overordnede Leverandør i ringen. De ti største har hver sin søjle.
- **Faktureres der i takt med forbruget?** — en søjle **Omkostninger** og en søjle **Faktureret**, hver stablet efter Leverandør, over for en stiplet linje ved Samlet budget. En faktura tæller for Leverandøren på sin omkostningspost.

Klik på en forklaringspost for at skjule eller vise den pågældende Leverandør; totalerne følger det, der vises. En omkostning uden Leverandør vises som **Ikke angivet**, og en Leverandør, du ikke må se, som **Leverandør ikke synlig** uden navn, så diagrammerne stadig summer til Samlede omkostninger. En Leverandør, hvis nettoomkostning er nul eller negativ (for eksempel efter en kreditnota), står opført under diagrammet i stedet for at blive tegnet. Når der ikke er konfigureret en Leverandør for budgetter, erstattes de to første diagrammer af en note.

Når initiativet ikke har egne omkostningsposter, og dets omkostninger kommer fra underliggende initiativer, bruger Faktureret i alt og de tre diagrammer også deres fakturaer og Leverandører.

Bjælken og diagrammerne vises også i pop-op-vinduet **Administrer**, som kortsiden åbner ved omkostningerne.

### Risikostyring-fane

![PML Risikostyring](../assets/img/da/44_ppm_risk_management.png)

Risikoregistret sporer initiativets risici. Hver risiko har:

| Felt | Beskrivelse |
|------|-------------|
| **Titel** | Kort beskrivelse af risikoen |
| **Beskrivelse** | Den fulde beskrivelse af risikoen |
| **Sandsynlighed** | Sandsynlighedsscore (1–5) |
| **Virkning** | Virkningsscore (1–5) |
| **Risikoscore** | Auto-beregnet som sandsynlighed × virkning |
| **Status** | Open, Mitigating, Mitigated, Closed eller Accepted |
| **Afhjælpning** | Planlagte afhjælpningshandlinger |
| **Ejer** | Bruger ansvarlig for at håndtere risikoen |

En oversigtsbjælke over gitteret tæller **Risici i alt**, de risici, der er **Åben**, og **Høje risici**.

#### Risikogitteret

Risiciene vises i et gitter, der er bygget som [Inventory](inventory.md) og [Risikoregistret](risks.md#register-gitter). Tekst bliver aldrig afkortet: hver række viser risikoens titel med fed skrift med dens **fulde beskrivelse** nedenunder samt den **fulde afbødning**, ombrudt over så mange linjer, som der er brug for. Webadresser i beskrivelsen og afbødningen er klikbare.

| Kolonne | Viser |
|---------|-------|
| **Risiko** | Titlen med beskrivelsen nedenunder |
| **Risikoscore** | Scoren som en farvet chip med *sandsynlighed × konsekvens* ved siden af (for eksempel **20** *4 × 5*) |
| **Status** | Status-chippen |
| **Ejer** | Risikoejeren eller en tankestreg |
| **Afbødning** | Den planlagte afbødning eller en tankestreg |
| *(knapper)* | **Redigér** og **Slet** |

**Sandsynlighed** og **Konsekvens** findes også som separate kolonner; de er skjult som standard — slå dem til i fanen **Kolonner** i filterpanelet.

- **Sortér** — klik på en kolonneoverskrift. Indtil du vælger din egen sortering, kommer den højeste score først.
- **Filtrér en kolonne** — brug overskriftsfiltrene som i de andre gitre.
- **Frys en kolonne** — klik på nålen i dens overskrift for at holde den ved venstre kant, mens du ruller til siden; klik igen for at frigive den.
- **Omarrangér kolonner** — træk en kolonneoverskrift.
- **Tilpas en kolonnes bredde** — træk i højre kant af en overskrift, eller dobbeltklik på den for at tilpasse indholdet; **Nulstil** → **Nulstil bredder** under fanen **Kolonner** sætter alle kolonner tilbage til standardbredden. En celle, hvis tekst er afskåret, viser hele teksten, når du holder musen over den; kolonnerne **Risiko**, **Ejer** og **Afbødning** ombryder i stedet teksten.
- **Cellemenu** — højreklik på en celle (langt tryk på en berøringsenhed) for den samme cellemenu som i de andre gitre.

#### Filterpanel

Panelet til venstre har to faner:

- **Filtre**
    - **Søg** — matcher titel, beskrivelse, afbødning og ejer.
    - **Status** — markér en eller flere status-chips.
    - **Risikoscore** — scoreniveauerne **Høj** (15 eller derover), **Mellem** (6 til 14) og **Lav** (under 6).
    - **Ejer** — de ejere, der findes på listen, plus **Ingen ejer**.
    - **Ryd alle filtre** nulstiller alle filtre på én gang.
- **Kolonner** — listen **Kolonnerækkefølge** (træk en række for at flytte en kolonne, brug dens nål til at fryse den, **Nulstil rækkefølge** for at gendanne standardrækkefølgen) og listen **Synlige kolonner** til at vise eller skjule kolonner, med **Vælg alle** for at vise alle kolonner. Risiko-kolonnen og knapperne vises altid. Så snart de synlige kolonner afviger fra standarden, vender **Nulstil** tilbage til den: alle kolonner undtagen Sandsynlighed og Konsekvens.

Panelet kan foldes sammen til en smal skinne, der viser, hvor mange filtre der er aktive, og dets kant kan trækkes for at ændre bredden. På en telefon er panelet en skuffe, der åbnes med filterknappen i værktøjslinjen.

#### Værktøjslinje

Værktøjslinjen viser, hvor mange risici der er på listen, og tilbyder:

- **Gruppér efter** — gruppér rækkerne efter **Status**, **Ejer** eller **Scoreniveau**.
- **Eksportér** — download de risici, der vises lige nu, som en `.xlsx` (se nedenfor).
- **Importér** — indlæs risici fra en `.xlsx` (se nedenfor).
- **Tilføj risiko** — åbn dialogen for at registrere en ny risiko.

Sortering, frosne kolonner, kolonnerækkefølge, kolonnebredder, synlige kolonner, panelbredde og gruppering huskes i din browser.

#### Eksport af risici til Excel

**Eksportér** downloader de risici, gitteret viser lige nu — efter panelets filtre og i gitterets rækkefølge — som en `.xlsx` med én række pr. risiko og kolonnerne **Risiko-ID**, **Risikotitel**, **Beskrivelse**, **Sandsynlighed**, **Konsekvens**, **Risikoscore**, **Status**, **Ejer** og **Afbødning**. Filen er også en gyldig importfil: eksportér, redigér i Excel, og importér den igen.

#### Import af risici fra Excel {: #importing-risks }

**Importér** indlæser en `.xlsx` for at tilføje eller opdatere initiativets risici. **Download skabelon** i dialogen giver en projektmappe med de rigtige overskrifter og en eksempelrække.

- En række med et **Risiko-ID** fra en eksport **opdaterer** den pågældende risiko, og kun de felter, der er ændret.
- En række **uden Risiko-ID** **opretter** en ny risiko.
- Et Risiko-ID, som initiativet ikke har, eller et, der bruges to gange i filen, **afviser** rækken.
- Risici, der mangler i filen, lades i fred: **importen sletter aldrig**.

Før noget skrives, viser en forhåndsvisning hver række som **Ny**, **Opdatering** (med de felter, der ændres), **Uændret** eller **Afvist** (med årsagen) og tæller advarslerne. Afviste rækker springes over; knappen importerer de øvrige ændringer. Et resultat viser derefter, hvor mange risici der blev oprettet, opdateret og mislykkedes.

| Kolonne | Regel |
|---------|-------|
| **Risikotitel** | Påkrævet |
| **Sandsynlighed**, **Konsekvens** | Et heltal fra 1 til 5. Tom betyder 3 på en ny række og lader værdien være uændret ved en opdatering |
| **Status** | Åben, Under afbødning, Afbødet, Lukket eller Accepteret. Tom betyder Åben på en ny række og lader status være uændret ved en opdatering |
| **Ejer** | Matches på e-mail og derefter på navn. En ejer, der ikke matcher nogen eller matcher flere personer, giver en advarsel: rækken importeres stadig, og ejeren forbliver uændret |
| **Beskrivelse**, **Afbødning**, **Ejer** | En tom celle rydder feltet ved en opdatering |
| **Risikoscore**, enhver anden kolonne | Ignoreres — scoren beregnes altid |

Kolonner genkendes på deres overskrift på dit sprog eller på engelsk. En kolonne, som filen udelader, forbliver uændret på alle de risici, den opdaterer.

### Tasks-fane

![PML Opgavetavle](../assets/img/da/45_ppm_task_board.png)

Opgavestyringen understøtter både **Kanban-tavle**- og **liste**-visninger med fire status-kolonner:

- **To Do** — Opgaver, der endnu ikke er startet
- **In Progress** — Opgaver der aktuelt arbejdes på
- **Done** — Fuldførte opgaver
- **Blocked** — Opgaver der ikke kan fortsætte

Opgaver kan filtreres og grupperes efter Work Breakdown Structure (WBS)-element. Ved gruppering vises hver arbejdspakke som en gruppe — også en, der endnu ikke indeholder opgaver; den viser et hint og en **Tilføj opgave**-knap, som åbner opgavedialogen med den pakke forvalgt. Milepæle vises først, når de indeholder en opgave. Træk og slip kort mellem kolonner for at opdatere status. Hver opgave understøtter:

- En beskrivelse, hvis felt i opgavedialogen vokser, mens du skriver — op til 16 linjer, derefter ruller det
- Prioritetsniveauer (Critical, High, Medium, Low)
- Tildelt (med notifikation ved tildeling)
- Start- og forfaldsdatoer
- Tags til kategorisering
- Kommentarer til diskussion
- En **ekstern reference** (se nedenfor)

#### Ekstern reference {: #external-reference }

Teams opbevarer ofte projektstrukturen her og den detaljerede udførelse i et andet værktøj — Jira, Microsoft Planner, Azure DevOps eller lignende. En opgave eller en arbejdspakke kan pege på det element, der følger den dér: udfyld i dens dialog **Eksternt link** med elementets webadresse (den skal starte med `http://` eller `https://`) og eventuelt **Visningsnavn** med en kort etiket som `PROJ-123`. Et visningsnavn kræver et link; for at fjerne referencen skal du rydde begge felter (hvis du kun rydder linket, ryddes navnet også). Så længe linket er gyldigt, åbner knappen for enden af feltet det i en ny fane.

Referencen vises som et link, der åbner i en ny fane: på en opgaves kort på tavlen og i kolonnen **Reference** i [Gantt-diagrammet](#gantt-tab) — visningsnavnet, når der er et, ellers et linkikon (hold musen over det for at se adressen). Et klik åbner elementet uden at åbne opgaven.

Linket åbner det eksterne element i en ny fane. Turbo EA læser eller opdaterer ikke elementet. Linket indgår ikke i den udskrevne [initiativrapport](#initiative-report) eller i webportaler.

Visningsfiltre (visningstilstand, WBS-filter, gruppér-efter-skifter) vedvarer i URL'en på tværs af sideopdateringer.

### Gantt-fane {: #gantt-tab }

![PML Gantt-diagram](../assets/img/da/46_ppm_gantt.png)

Gantt-diagrammet visualiserer projekttidslinjen med:

- **Arbejdspakker (WBS)** — Hierarkiske arbejdsbrydningsstruktur-elementer med start-/slutdatoer
- **Opgaver** — Individuelle opgavebjælker linket til arbejdspakker
- **Milepæle** — Nøgledatoer markeret med diamant-indikatorer
- **Fremgangsbjælker** — Visuel fuldførelsesprocent. En opgave har ingen procent i sig selv: dens fyld følger dens status — **To Do (0%)**, **In Progress (50%)**, **Done (100%)**. Klik på procent-chippen på en opgave for at åbne en skyder, hvis tre stop er mærket med disse tilstande; vælger du et stop, ændres status, og det samme sker, når du trækker i fyldet på opgavens bjælke. En blad-arbejdspakke har en fri skyder i trin af 5%. Arbejdspakker med underordnede arbejdspakker **eller opgaver** viser en skrivebeskyttet chip, hvis værdi rulles automatisk op fra undertræet.
- **Kvartals-mærker** — Tidslinjegitter til orientering

Interager med Gantt-diagrammet ved hjælp af:

- **Klik på en kolonneoverskrift** (Titel, %, Ansvarlig, Startdato, Slutdato eller Reference) for at sortere listen efter den: stigende ved første klik, faldende ved andet og tilbage til den planlagte rækkefølge ved tredje. En pil ved siden af overskriften viser den aktive sortering. Elementer sorteres blandt deres søskende, så en indlejret arbejdspakke eller opgave bliver under sit overordnede element. Elementer uden ansvarlig, uden egen dato eller uden ekstern reference kommer sidst begge veje, og **+**-rækken bliver nederst. Reference sorteres efter det, kolonnen viser: visningsnavnet eller, hvis der ikke er noget, adressen. Valget huskes i din browser. På en telefon, hvor kun Titel og % vises, kan kun de to sorteres
- **Klik på et link i kolonnen Reference** for at åbne arbejdspakkens eller opgavens [eksterne reference](#external-reference) i en ny fane. Klikket åbner hverken elementets dialog eller starter et træk. Kolonnen vises ikke på en telefon
- **Træk** bjælker for at om-planlægge elementer
- **Træk en række i opgavelisten** for at omarrangere den: slip den over eller under en anden række for at placere den dér, eller på en arbejdspakke for at flytte den ind i den, til sidst. Slippes den lige under en åben arbejdspakke, bliver den pakkens første element; slippes den på en opgave, kommer den lige efter den opgave. Arbejdspakker bliver altid over de opgaver, der har samme overordnede, så en opgave, der slippes ved siden af en arbejdspakke, havner øverst blandt den overordnedes opgaver. En milepæl kan ikke indeholde andre elementer. Mens listen er sorteret efter en kolonneoverskrift, skal du først rydde sorteringen.
- **Skift størrelse** af bjælkeenderne for at ændre varighed (1-dags granularitet)
- **Højreklik** for kontekstmenu (rediger, tilføj opgave, markér udført, slet)
- **Today-knap** for at rulle til den aktuelle dato
- **View scale-vælger** — vælg mellem Day, Week, Month, Quarter og Year-skalaer; valget huskes i din browser
- **Zoom ind / Zoom ud-knapper** — gå gennem de samme fem skalaer ét hak ad gangen
- **Træk prikken på højre kant af én bjælke over på prikken på venstre kant af en anden** for at oprette en finish-to-start-afhængighedspil. Afhængigheder virker mellem enhver kombination af arbejdspakker og opgaver. Cyklusser afvises automatisk. **Dobbeltklik på en pil** for at fjerne den.
- **+-rækken** nederst på listen spørger, hvad der skal oprettes — en arbejdspakke, en milepæl eller en opgave — så en opgave, der indtastes dér, havner på Tasks-fanen.

### Card Details-fane

Den sidste fane viser den fulde kortdetaljevisning, inklusive alle standardsektioner (beskrivelse, livscyklus, egenskaber, relationer, interessenter, kommentarer, historik).

I **Omkostninger og tidslinje** kommer **Tidslinje** først, med **Fuldførelse** ved siden af de tilladte planlagte og faktiske datoer. **Budget** og **Faktiske omkostninger** står side om side med én **Samlet budget**-bjælke, for læsere, der må se omkostninger. **Sundhedsoversigt** og **Risikostyring** følger, som på fanen Overview. Se [Initiativoversigt](card-details.md#initiative-summary-initiative-cards).

### Initiativrapport {: #initiative-report }

![PML-initiativrapport](../assets/img/da/103_ppm_initiative_report.png)

Udskriften indeholder synlige planlagte og faktiske datoer samt det udfoldede hierarki med budget, omkostningsposter og fakturaer. Delsummer efter regnskabsår og initiativets faktureringstotal vises efter brugerens tilladelser.

Knappen **Rapport** i initiativets overskrift, ved siden af undertype-chippen (et ikon på en telefon), åbner **Initiativrapport**: én skrivebeskyttet side, der samler det, fanerne viser, opsat som de andre rapporter, med initiativets navn som titel og en tilbagepil til at vende tilbage til initiativet. Chippene **Afsnit** på værktøjslinjen viser eller skjuler hvert afsnit; første gang vises alle, og dit valg huskes i din browser:

| Afsnit | Hvad det viser |
|--------|----------------|
| **Oversigt** | Felter for **Samlet budget**, **Samlede omkostninger**, **Afvigelse** (omkostninger minus budget) og **Fuldførelse**; **Sundhedsoversigt** med de tre vurderinger fra den seneste statusrapport i farve og i ord, rapportdatoen og teksterne; bjælkerne under **Økonomi** for i alt, CapEx og OpEx; kortet **Tidslinje** med synlige planlagte og faktiske datoer, undertype og initiativstatus; og beskrivelsen. Tal hentet fra de underliggende initiativer er markeret med en note, der forklarer dem |
| **Statusrapporter** | Den seneste rapport i sin helhed med dens vurderinger og derefter de tidligere rapporter i en tabel med dato, rapportør og sundhedsvurderinger |
| **Budget og omkostninger** | Den samme totalbjælke som fanen (Samlet budget, Samlede omkostninger, Afvigelse, Faktureret i alt, Resterende at fakturere og estimatet af earned value) med CapEx-/OpEx-tabellen under, og de tre diagrammer **Omkostninger efter Leverandør** med alle forklaringsposter vist; derefter det udfoldede hierarki **Planlagt budget → Omkostningsposter → Faktisk faktureret** med delsummer pr. regnskabsår |
| **Risikostyring** | Felter for **Risici i alt**, **Åben** og **Høje risici**; **Risikovarmekort** over sandsynlighed mod konsekvens, hvor hver celle er farvet efter scoreinterval og viser, hvor mange risici den rummer, ved siden af en optælling **Efter status**; derefter hver risiko med sin score (og sandsynlighed × konsekvens), status, ejer, fuld beskrivelse og fuld afbødning, højeste score først |
| **Opgaver og tidsplan** | En tabel over arbejdspakker, hver med sine opgaver under sig, og derefter opgaverne uden arbejdspakke, ved siden af en tidslinje på en kvartalsskala: en bjælke for hver arbejdspakke udfyldt efter dens fuldførelse, en bjælke for hver opgave i dens statusfarve, en rombe for en milepæl (som i Gantt-diagrammet), en prik for et element med kun én dato og en linje for i dag, når den falder inden for intervallet. Hver række viser også sin fremdrift eller status og sin prioritet, og en signaturforklaring forklarer markeringerne |

For at udskrive rapporten eller gemme den som PDF skal du bruge knappen **Udskriv / gem som PDF** i titellinjen, som på alle rapporter; den åbner browserens udskriftsdialog eller udskriftsarket i Safari på en iPhone eller iPad, hvor du også kan gemme som PDF. Siden udskrives i liggende format uden værktøjslinjen og appens navigation, med diagrammerne i udskriftsstørrelse, og en linje under titlen angiver undertype, initiativstatus, start- og slutdato og hvornår rapporten blev udskrevet. Et afsnit uden registreringer siger det.

For at bruge rapporten i en præsentation skal du vælge **Eksportér til PowerPoint (.pptx)** i **⋮**-menuen i titellinjen. Præsentationen starter med en titelslide med initiativets navn, datoen for genereringen samt dets undertype, status og start- og slutdato. Derefter følger hvert afsnit, der vises på siden, på sin egen slide med afsnittets navn som overskrift, som et billede af afsnittet, sådan som du ser det; et langt afsnit fortsætter på flere slides (»Budget og omkostninger — Side 2 / 3«), og en tabel, der fortsætter, gentager sin overskriftsrække. Præsentationen følger chippene **Afsnit**: et afsnit, du har skjult, eller et afsnit uden registreringer, udelades. Mens præsentationen bygges, viser menuknappen en spinner; hvis eksporten mislykkes, vises en besked om det, og du kan prøve igen.

For at uddele en **risikorapport** skal du kun vise **Risikostyring**.

## Work Breakdown Structure (WBS)

WBS'en tilbyder en hierarkisk nedbrydning af projektets scope:

- **Arbejdspakker** — Logiske grupperinger af opgaver med start-/slutdatoer og fuldførelses­sporing
- **Milepæle** — Betydelige hændelser eller fuldførelsespunkter
- **Hierarki** — Forældre-barn-relationer mellem WBS-elementer
- **Ekstern reference** — Et valgfrit link til det element, der følger arbejdspakken i et andet værktøj som Jira eller Planner, med et valgfrit visningsnavn; angives i arbejdspakkens dialog og vises i Gantts kolonne Reference. Kun et link, aldrig synkroniseret; se [Ekstern reference](#external-reference)
- **Auto-fuldførelse** — Fuldførelse beregnes automatisk ud fra opgaverne i en arbejdspakkes undertræ: hver opgave tæller som 0% (To Do, Blocked), 50% (In Progress) eller 100% (Done), vægtet efter dens varighed i dage (én dag, når en dato mangler), hvorefter den rulles rekursivt op til forældre-elementer. En arbejdspakke uden opgaver noget sted under sig beholder den værdi, der er indtastet manuelt. Gennemsnittet af arbejdspakkerne på øverste niveau er initiativets samlede fremdrift — tallet på Overview-fanen og variablen `ppm.completion`, som et [beregnet felt](../admin/calculations.md#ppm-data-on-initiative-cards) kan vise på kortet og i en portal

## Kortdetalje-integration

Når PML er aktiveret, viser **Initiative**-kort en **PML**-fane som den sidste fane i [kortdetaljevisningen](card-details.md). Klikker du på denne fane, navigeres direkte til PML Initiativ-detaljevisningen (Overview-fane). Dette giver et hurtigt indgangspunkt fra ethvert Initiative-kort til dets fulde PML-projektside.

Omvendt viser **Card Details**-fanen inden i PML Initiativ-detaljevisningen standardkortdetaljesektionerne uden PML-fanen, hvilket undgår cirkulær navigation.

## Tilladelser { #permissions }

| Tilladelse | Beskrivelse |
|------------|-------------|
| `ppm.view` | Se PML-dashboardet, Gantt-diagram og initiativrapporter samt læse initiativkort. Givet til alle roller som standard |
| `ppm.manage` | Opret og administrer statusrapporter, opgaver, budgetter, omkostningsposter, risici og WBS-elementer, på de initiativer hvor kortets tilladelser nedenfor også tillader det. Gives til rollerne Admin og PPM Manager |
| `reports.ppm_dashboard` | Se PML-portefølje-dashboardet. Givet til alle roller som standard |

Der gælder to lag. App-tilladelsen åbner en funktion; korttilladelsen angiver, på hvilke initiativer den gælder. Et kort, du ikke kan læse, findes ikke for dig.

- **Administrér** statusrapporter, risici, opgaver og Gantt kræver `ppm.manage` **og** redigeringsrettigheder på kortet (`inventory.edit` eller en interessentrolle med **card.edit**).
- Omkostninger (budgetlinjer, omkostningsposter, fakturaer) skrives med `ppm.manage` **og** rettigheder til at redigere omkostninger på kortet (`costs.edit` eller en interessentrolle med **card.edit_costs**), og omkostningerne skal kunne ses.
- En bruger uden adgang til omkostninger (`costs.view` eller en interessentrolle med **card.view_costs**) ser **ingen beløb** på initiativet: rækker, beskrivelser, år, leverandører og datoer består, mens beløb, totaler, subtotaler, sammenlægninger og beregnede eller numeriske brugerdefinerede værdier udelades. Fanen **Budget og omkostninger** er skjult uden besked, og porteføljen viser ingen tal. Rapporten Realiseringsomkostninger viser kun initiativer, hvis omkostninger du kan se.
- Fakturaruterne svarer »ikke fundet« (404) til en bruger uden adgang til omkostninger.
- Moderering (redigering eller sletning) af andres kommentarer kræver redigeringsrettigheder på kortet.
- Knapperne Administrér på initiativet følger disse rettigheder, og omkostningsknappen **Administrér** på kortsiden kræver `ppm.manage` og rettigheder til at redigere omkostninger: En bruger, der kun ser omkostninger, ser den ikke.

| Funktion | Nødvendige tilladelser |
|---|---|
| Se kortet (generelle data) | `card.view` |
| Se kortets omkostninger | `card.view` + `view_costs` |
| Se PML uden omkostninger (statusrapporter, risici, opgaver, Gantt) | `card.view` + `ppm.view` |
| Se PML-omkostninger (budget, omkostningsposter, fakturaer, beløb) | `card.view` + `view_costs` + `ppm.view` |
| Redigere kortdata | `card.view` + `card.edit` |
| Redigere PML uden omkostninger | `card.view` + `card.edit` + `ppm.view` + `ppm.manage` |
| Redigere PML-omkostninger | `card.view` + `view_costs` + `edit_costs` + `ppm.view` + `ppm.manage` |
| Bygge omkostningsrapport | `ppm.view`; viser kun kort med `card.view` + `view_costs` |
| Åbne PML-siderne | `ppm.view` |

`view_costs` er `costs.view` eller **card.view_costs**; `edit_costs` er `costs.edit` eller **card.edit_costs**. For Applikationer og IT-komponenter redigeres de årlige omkostningsposter med `card.view` + `view_costs` + `edit_costs`, uden PML-tilladelse.

Interessentrollen **Omkostningscontroller** læser initiativet og dets statusrapporter, risici og Gantt og redigerer kun omkostningerne; giv dens indehavere approllen **PPM Manager**. En Ansvarlig eller IT-projektleder administrerer fortsat initiativet og dets omkostninger. **På budget** i den beskyttede tidslinje kræver også omkostningssynlighed.
