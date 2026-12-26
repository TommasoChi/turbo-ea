# ArchiMate-diagrammer

**ArchiMate**-editoren tegner [ArchiMate 3](https://pubs.opengroup.org/architecture/archimate3-doc/)-diagrammer oven på dine kort: du placerer elementer fra standardnotationen (Business Process, Application Component, Node osv.), forbinder dem med de relationer, som sproget tillader, og knytter om ønsket hvert element til et kort i din beholdning. Et diagram gemmes som en **ArchiMate Model Exchange File** (The Open Groups XML-format, version 3.1) og kan derfor udveksles med andre ArchiMate-værktøjer.

Modulet er som standard slået fra. Når det er slået til, bestemmer dine tilladelser, hvilke diagrammer du kan åbne eller redigere. Publicering og indlejring er ikke tilgængelige.

Den øverste række viser diagramnavnet, **Kortfarver**, **Vis på kort** og **Synkroniser**. Den anden række indeholder tegneværktøjer, zoom, SVG-eksport og egenskabspanelet. **Punktgitter** viser eller skjuler baggrundsgitteret. Browseren husker dit valg for hvert diagram.

## Slå modulet til

1. Åbn **Admin → Indstillinger** og find kortet **ArchiMate-diagrammer** (ved siden af de øvrige modulkontakter).
2. Slå det til. Kortet viser **ArchiMate er slået til**.
3. Du kan slå det fra igen når som helst. Diagrammerne bevares; mens modulet er slået fra, kan siderne ikke nås, og den, der følger et direkte link, ser den almindelige pladsholder for "modul deaktiveret".

## Åbn et diagram

Mens modulet er slået til, oprettes og åbnes ArchiMate-diagrammer fra siden **Diagrammer** og fra fanen **Resources** på ethvert kort, de refererer til. `/admin/architectureStudio` er stadig listen over dine ArchiMate-diagrammer, hvor du kan oprette, åbne og slette dem; det kræver en tilladelse på mindst ét ArchiMate-lag og et slået-til modul. I editoren fører **Tilbage** til den side, du kom fra.


### Kontrollér ArchiMate-versionen

Ved siden af diagramnavnet står **ArchiMate 3.2**. Mærket angiver diagrammets modelleringsregler og vises også i en filtreret skrivebeskyttet visning. Eksisterende diagrammer bruger 3.2. Versionen er fast efter oprettelsen, også når en administrator skifter katalog. XML-udvekslingsformatet er fortsat 3.1.

![ArchiMate 3.2](../assets/img/da/archimate_editor_version.png)

## Dit første diagram

Åbn [afhængighedsrapporten](reports.md) eller et korts afsnit Afhængigheder for at tage udgangspunkt i et eksisterende landskab. **Opret indbygget ArchiMate-diagram** tager de gennemgåede kort og relationer og åbner dem i editoren på deres positioner fra afhængighedsvisningen. En form, du vælger under oprettelsen, gælder kun dette diagram. Senere ændringer i tilknytningerne ændrer ikke de gemte former og relationer.

Når du opretter et indbygget diagram fra galleriet, Architecture Studio, et leveranceelement eller afhængigheder, starter **ArchiMate-version** på **3.2**. **4.0** er deaktiveret, indtil 4.0-editoren er tilgængelig.

![ArchiMate 3.2 / 4.0](../assets/img/da/archimate_create_version.png)

1. Vælg **Nyt ArchiMate-diagram** i Architecture Studio, indtast et **Navn**, behold **3.2**, og vælg et [viewpoint](#viewpoints). Vælg den **tomme** skabelon eller et af eksemplerne for at åbne editoren.
2. **Placér elementer.** Paletten viser elementtyperne grupperet efter lag (Strategi, Forretning, Applikation, Teknologi, Fysisk, Motivation, Implementering og migrering, Andet). Træk en post hen på lærredet, eller brug tastaturet: gå til en post, og tryk på **Enter** eller **Space** for at placere elementet midt i det synlige område. Et nyt element åbner straks sit navn til redigering.
3. **Tegn en relation.** Markér et element: kontekstpanelet omkring det tilbyder poster af typen **Tegn** *relation*. Vælg en, og klik derefter på målelementet. Kun de par, som ArchiMate-relationstabellen tillader, kan forbindes: en post tilbydes kun, hvis sproget tillader den relation fra dette element til mindst én elementtype, og et mål, som tabellen ikke tillader, afvises. Markér en forbindelse for at ændre dens **adgangstype** (for Access) eller retning (for Association).
4. **Knyt et element til et kort.** Markér elementet, og brug kontekstpanelet:
    - **Knyt til et kort** åbner en vælger, der er begrænset til de korttyper, som svarer til denne elementtype (se [Mappingen](#mapping)).
    - **Opret et kort** spørger om en korttype og et navn, opretter kortet og knytter det i ét trin.
    - **Åbn det tilknyttede kort** og **Fjern tilknytningen til kortet** vises, når et kort er knyttet.

    Tilknytninger er altid eksplicitte. At placere et element opretter **aldrig** et kort, og at fjerne et element fra diagrammet (**Fjern fra diagrammet**) sletter **aldrig** et kort. Ved gemning synkroniseres den mængde kort, diagrammet er knyttet til, som for andre diagrammer.
5. **Gem.** Editoren gemmer af sig selv tre sekunder efter din sidste ændring; knappen **Gem** gemmer med det samme. Status viser *Gemmer…*, *Gemt* eller *Ugemte ændringer*.

!!! warning "En mislykket gemning forbliver synlig"
    Hvis en gemning mislykkes, forbliver fejlen synlig med en knap **Prøv igen**, diagrammet forbliver markeret som ugemt, og intet kasseres i det stille. Hvis du forlader siden (lukker fanen, bruger browserens Tilbage-knap eller åbner en anden side i appen), mens der er ugemte eller mislykkede ændringer, bliver du først bedt om bekræftelse.

## Formater former og relationer

Vælg en form, og åbn dens egenskaber. **Kantfarve** ændrer omridset uafhængigt af udfyldningen. Under **Tekst** kan du vælge skrifttype, størrelse fra 8 til 48 px og tekstfarve. Kombiner vandret og lodret justering for at placere navnet. Editoren bevarer hele navnet, selv om kun en del kan være der. Hver forekomst af samme element kan have sin egen stil.

![Objektegenskaber med kant, tekstfarve og justering](../assets/img/da/118_archimate_object_style.png)

Vælg en relation for at angive **Linjefarve**, inklusive pilespidsen. Træk navnet for at flytte teksten uden at flytte linjen eller dens endepunkter. Tryk på **Esc** for at annullere. Når navnet har fokus, kan du flytte det i små trin med piletasterne. Dobbeltklik for at redigere det.

Højreklik på linjen eller navnet, og vælg **Vandret** eller **Lodret**. De samme valg vises i egenskabspanelet efter et enkelt klik. En unavngiven relation skal først have et navn. **Centrer navn** fjerner forskydningen og bevarer retningen. **Lige** og **Ortogonal** ændrer kun linjeføringen.

![Relationsegenskaber med et flyttet lodret navn](../assets/img/da/119_archimate_relationship_name.png)

Når du vælger flere former eller relationer, viser **Blandet**, at værdierne er forskellige. Kun de indstillinger, du ændrer, anvendes på udvalget. **Nulstil stil** gendanner standardudseendet og bevarer linjeføringen og det lokale navn.

## Gennemgå lagerændringer med synkronisering

Brug **Synkroniser** til at sammenligne det gemte diagram med lageret og de aktuelle mappinger. Editoren gemmer først ventende ændringer og sætter redigering på pause under gennemgangen. En nedtonet form eller linje kan indikere et manglende link eller en forskel. Hvis lagerkontrollen mislykkes, skal du vælge **Prøv lagerkontrollen igen**, før du beslutter ændringerne.

Gennemgangen åbnes uden valgte forslag. Vælg de ændringer, du ønsker.

| Gruppe | Hvad sker der ved bekræftelse |
|---|---|
| Lager → diagram | **Opdater navn** kopierer kortets aktuelle navn til den valgte form. Kortet og andre forekomster beholder deres navne. |
| Mapping → diagram | Opdaterer en form eller relation efter den aktuelle mapping. Vælg en kompatibel type, når du bliver bedt om det. En strukturændring, der deles med en anden visning, kan blive blokeret. |
| Diagram → lager | Tilknytter en linje til en eksisterende relation eller opretter en tilladt relation mellem tilknyttede kort. Kontroller retningen i lageret og eventuelle påkrævede attributter. |

![Synkroniseringsgennemgang med separate forslag til diagram og lager](../assets/img/da/116_archimate_sync_review.png)

**Fjern reference** bevarer linjen i diagrammet og lader relationen i lageret være uændret. **Behold kun i diagrammet** udelukker en ikke-tilknyttet linje fra synkronisering. Hvis den senere skal overvejes igen, vælg linjen og **Medtag i synkronisering**.

Vælg **Oversigt** for at kontrollere antallet af diagramændringer, tilknytninger og nye relationer i lageret, der vil blive anvendt. **Tilbage** bevarer dit valg. **Annuller** afslutter gennemgangen før indsendelse. **Bekræft** anvender hele valget. Hvis en anden bruger har gemt en anden revision, skal du gennemgå den, før du prøver igen.

![Bekræftelse med antal ændringer, tilknytninger og nye relationer](../assets/img/da/117_archimate_sync_confirm.png)

!!! warning "Fortryd ændrer kun tegningen"
    Fortryd gendanner det forrige diagram. Relationer oprettet i lageret bliver der. Hvis forbindelsen til en indsendelse mistes, forbliver redigering låst, indtil resultatet kendes. Brug **Prøv igen** til at kontrollere samme indsendelse.

### Korttilladelser

Oversigten over det tilknyttede kort er skrivebeskyttet. Vælg **Åbn det tilknyttede kort** for at redigere kortet med dine sædvanlige tilladelser. En diagramredaktør, der kun kan læse et kort, kan stadig opdatere navnet på en form. Oprettelse af en relation i lageret kræver en separat tilladelse.

Hvis et kort, der refereres til i modellen, bliver utilgængeligt, åbnes diagrammet som en filtreret, skrivebeskyttet visning. Skjulte elementer og deres forbindelser udelades. En association, der kun findes i databasen uden for modellen, blokerer ikke i sig selv redigering.

![Filtreret diagram med det indhold, der er tilgængeligt for brugeren](../assets/img/da/120_archimate_filtered_view.png)

## Synsvinkler {#viewpoints}

En **synsvinkel** (viewpoint) er et foruddefineret udvalg af ArchiMate-element- og relationstyper til en målgruppe eller et hensyn. Hvert ArchiMate-diagram oprettes i en synsvinkel, og den afgør, hvilke elementtyper paletten tilbyder.

- **Vælg én.** Valget viser kataloget. Vælg en synsvinkel og derefter dens **tomme** startskabelon eller et af dens **eksempler** (et færdigt diagram). Skabelonen bliver diagrammets indhold ved den første lagring.
- **Tilknyttede kort.** Feltet **Tilknyttede kort** i valget tilbyder de kort, hvis korttype er knyttet til et element, som synsvinklen tillader. Hvert valgt kort tegnes i startskabelonen som en node af det element.
- **Paletten.** Editoren tilbyder kun de elementtyper, synsvinklen tillader, samt laget **Andet** (Grouping, Location og junctions), som alle synsvinkler beholder. Et diagram oprettet før synsvinklerne har ingen og tilbyder hele paletten.

Kataloget vedligeholdes under **Admin → Metamodel → Architecture Studio → Viewpoint-katalog**. Hver række viser ikonet, navnet, laget, domænerne, om den er indbygget eller brugerdefineret, status og antallet af tilladte objekter. Skjulte synsvinkler bliver stående i listen, nedtonet.

- **Indbyggede synsvinkler** kan ikke slettes. **Slet** skjuler dem, og øjenikonet gendanner dem.
- **Brugerdefinerede synsvinkler** kan slettes, medmindre et diagram bruger dem: serveren afviser så og oplyser, hvor mange diagrammer der bruger dem.
- **Domæner** (business, applikation, teknologi) afgør under hvilken af de tre ArchiMate-faner en synsvinkel tilbydes. En synsvinkel kan ligge under flere. **Laget** er en enkelt klassifikation, der vises i kataloget.
- **Tilladte objekter** er de Enterprise Objects, synsvinklen tegner (se [Enterprise Objects](#enterprise-objects)).
- **Eksempler** uploades som en Archi-fil `.archimate` eller som ArchiMate Exchange-XML. Hver fil valideres først: en fil med problemer afvises, og dialogen viser problemerne.

![ArchiMate-synsvinkelkataloget](../assets/img/da/110_admin_archimate_viewpoints.png)

[MCP-serveren](../admin/mcp.md) giver assistenter adgang til det samme katalog via `list_viewpoints`.

## Enterprise Objects {#enterprise-objects}

Et **Enterprise Object** er en elementtype, editoren kan tegne. Registret har to slags:

- **Standardobjekter** er elementtyperne i Open Groups udvekslingsformat. Deres navne er faste. Du kan skjule dem. **Grouping** er låst: den kan ikke redigeres og har ingen kortmapninger.
- **Brugerdefinerede objekter** tilføjes af en administrator med **Nyt arkitekturobjekt**. Hvert kræver en nøgle, der ikke er et ArchiMate-elementnavn, et navn og eventuelt en beskrivelse, et ikon, en farve, et lag og et aspekt (passivt, adfærd eller aktivt). Et brugerdefineret objekt tegnes som en generisk boks med sit navn.

Enterprise Objects kan ikke slettes: skjul dem i stedet. Et skjult objekt forsvinder fra tegnepaletten og bliver stående i administrationslisten.

**Kortmapninger** forbinder korttyper med objekter. Under **Admin → Metamodel → Architecture Studio → Kortmapping** åbnes en række med **Rediger kortkoblinger**, en **Korttype** tilføjes og eventuelt en af dens undertyper (**Alle undertyper**, hvis ingen vælges), og en mapning fjernes med dens fjernknap. Linkvælgeren i editoren tilbyder kun de kort, hvis korttype er mappet til elementet. Et låst objekt har ingen mappingkontrol.

For [Layered Dependency View](reports.md#lagdelt-afhngighedsvisning) skal du åbne **Rediger kortkoblinger**, vælge **Standardform** ud for korttypen eller undertypen, vælge et objekt og klikke på **Gem standard**. Et enkelt egnet objekt bruges automatisk. Når flere objekter matcher, forbliver de andre tilknytninger tilgængelige, hvis du vælger en standard. Hvis flere objekter matcher, og du gemmer **Ingen standard**, forbliver kortet i standardnotation, indtil en administrator vælger en form. En præcis undertypetilknytning har forrang for tilknytningen til alle undertyper, også når dens objekter er skjult.

!!! note "Brugerdefinerede objekter i en Exchange-fil"
    Et brugerdefineret Enterprise Object gemmes i Exchange-filen som en **Note** (en Label), så det kommer tilbage som en almindelig note med sit navn. Dets type, ikon og farve bevares ikke. Se [Kendte begrænsninger](#known-limits).

## Mappingen {#mapping}

**Mappingen** angiver, hvilket ArchiMate-begreb en korttype, undertype eller relationstype i Turbo EA svarer til. Editoren læser den for at afgøre, hvilke kort der kan knyttes til hvilket element. Korttyper og undertyper når et element via deres [Enterprise Objects](#enterprise-objects)-mapninger. Hver relationstype bærer en ArchiMate-relation; en relation bærer desuden et **retningsflag** (når det er sat, tegnes ArchiMate-relationen fra målkortet til kildekortet; for eksempel er "Organisation *bruger* Applikation" en ArchiMate-relation af typen *Serving* fra applikationen til organisationen) og, for Access, en **adgangstype**.

!!! note
    Tabellen viser de foretrukne former ved nye installationer. Ved opgradering bevares dine eksisterende mappinger og præferencer. Under **Admin → Metamodel** deler **Korttyper** og **Architecture Studio → Kortmapping** den foretrukne form for Alle eller en enkelt undertype. Se [ArchiMate-mapping](../admin/metamodel.da.md#archimate-mapping) for et eksempel og [Typefarve](../admin/metamodel.da.md#type-color) for forhåndsvisning af paletten. Relationstypemapninger redigeres under **Admin → Metamodel → Relationer** i relationstypens redigeringsdialog. Brug **Synkroniser** til at gennemgå en tegnet relation, før du tilknytter den til lageret eller opretter en relation.

Navnene på elementer og relationer er dem fra The Open Groups udvekslingsformat. En undertype uden egen mapping arver formen fra sin korttype. Du kan stadig knytte kort til de oprindelige alternativer, herunder `Assessment` for Værdiport, `Grouping` for Platform og `BusinessActor` for Organisation. Et kort af en undertype kan knyttes til de elementer, der er mappet til dens undertype, og til dem, der er mappet til dens korttype.

### Korttyper og undertyper

| Korttype | ArchiMate-element |
|---|---|
| Mål | `Goal` |
| Mål › Forretningsmål | `Goal` |
| Mål › Værdiport | `Value` |
| Platform | `TechnologyService` |
| Platform › Digital | `ApplicationCollaboration` |
| Platform › Teknisk | `TechnologyService` |
| Initiativ | `WorkPackage` |
| Organisation | `Stakeholder` |
| Organisation › Forretningsenhed | `BusinessActor` |
| Organisation › Kunde | `BusinessActor` |
| Organisation › Juridisk enhed | `BusinessActor` |
| Organisation › Region | `Location` |
| Forretningskompetence | `Capability` |
| Forretningskontekst | `BusinessService` |
| Forretningskontekst › Proces | `BusinessProcess` |
| Forretningskontekst › Værdistrøm | `ValueStream` |
| Forretningskontekst › Kunderejse | `BusinessProcess` |
| Forretningskontekst › Forretningsprodukt | `Product` |
| Forretningskontekst › ESG-kompetence | `Capability` |
| Forretningsproces | `BusinessProcess` |
| Forretningsproces › Proceskategori | `BusinessFunction` |
| Forretningsproces › Procesgruppe | `BusinessFunction` |
| Applikation | `ApplicationComponent` |
| Grænseflade | `ApplicationInterface` |
| Dataobjekt | `BusinessObject` |
| IT-komponent | `Node` |
| IT-komponent › Software | `SystemSoftware` |
| IT-komponent › Hardware | `Device` |
| IT-komponent › SaaS | `TechnologyService` |
| IT-komponent › PaaS | `TechnologyService` |
| IT-komponent › IaaS | `TechnologyService` |
| IT-komponent › Service | `TechnologyService` |
| IT-komponent › AI-model | `SystemSoftware` |
| Teknologikategori | `Grouping` |
| Udbyder | `BusinessActor` |

### Relationstyper

For en Access-relation betyder `crud`, at adgangstypen følger relationens egne Create/Read/Update/Delete-flag: kun læsning giver Read, enhver oprettelse, opdatering eller sletning giver Write, begge dele giver Read/Write, og ingen af dem giver almindelig Access. Relationer af typen "efterfølger" findes for hver korttype, der har dem, og svarer til Association, bortset fra den for Business Context, som har sin egen række i tabellen.

| Relation | ArchiMate-relation | Bemærkning |
|---|---|---|
| Mål → Forretningskompetence, *forbedrer* | `Association` | — |
| Platform → Mål, *understøtter* | `Influence` | — |
| Platform → Applikation, *kører* | `Aggregation` | — |
| Platform → IT-komponent, *implementerer* | `Aggregation` | — |
| Initiativ → Mål, *understøtter* | `Influence` | — |
| Initiativ → Platform, *påvirker* | `Association` | — |
| Initiativ → Forretningskompetence, *forbedrer* | `Association` | — |
| Initiativ → Applikation, *påvirker* | `Association` | — |
| Initiativ → Grænseflade, *påvirker* | `Association` | — |
| Initiativ → Dataobjekt, *påvirker* | `Association` | — |
| Initiativ → IT-komponent, *påvirker* | `Association` | — |
| Organisation → Mål, *ejer* | `Association` | — |
| Organisation → Initiativ, *ejer* | `Assignment` | — |
| Organisation → Forretningskontekst, *ejer* | `Association` | — |
| Organisation → Applikation, *bruger* | `Serving` | tegnet fra målet til kilden |
| Organisation → IT-komponent, *ejer* | `Association` | — |
| Applikation → Forretningskompetence, *understøtter* | `Realization` | — |
| Applikation → Forretningskontekst, *understøtter* | `Association` | — |
| Applikation → Grænseflade, *leverer / forbruger* | `Association` | — |
| Applikation → Dataobjekt, *CRUD* | `Access` | adgangstype ud fra CRUD-flagene |
| Applikation → IT-komponent, *bruger* | `Serving` | tegnet fra målet til kilden |
| IT-komponent → Teknologikategori, *tilhører* | `Aggregation` | tegnet fra målet til kilden |
| IT-komponent → Platform, *implementerer* | `Aggregation` | tegnet fra målet til kilden |
| Grænseflade → Dataobjekt, *overfører* | `Association` | — |
| Grænseflade → IT-komponent, *bruger* | `Association` | — |
| Udbyder → Initiativ, *understøtter* | `Association` | — |
| Udbyder → Applikation, *tilbyder* | `Association` | — |
| Udbyder → IT-komponent, *tilbyder* | `Association` | — |
| Forretningskontekst → Forretningskompetence, *er forbundet med* | `Association` | — |
| Forretningsproces → Forretningskompetence, *understøtter* | `Realization` | — |
| Forretningsproces → Applikation, *understøttes af* | `Serving` | tegnet fra målet til kilden |
| Forretningsproces → Dataobjekt, *bruger* | `Access` | adgangstype ud fra CRUD-flagene |
| Forretningsproces → IT-komponent, *bruger* | `Serving` | tegnet fra målet til kilden |
| Forretningsproces → Forretningsproces, *afhænger af* | `Association` | — |
| Forretningsproces → Forretningsproces, *kalder* | `Triggering` | — |
| Forretningsproces → Organisation, *ejes af* | `Assignment` | tegnet fra målet til kilden |
| Forretningsproces → Initiativ, *er påvirket af* | `Association` | — |
| Forretningsproces → Mål, *understøtter* | `Influence` | — |
| Forretningsproces → Forretningskontekst, *realiserer* | `Realization` | — |
| Mål → Forretningskontekst, *er mål for* | `Association` | — |
| Dataobjekt → Dataobjekt, *hænger sammen med* | `Association` | — |
| Forretningskontekst → Forretningskontekst, *efterfølger* | `Triggering` | tegnet fra målet til kilden |

Højreklik på en forbindelseslinje, og vælg **Lige** eller **Retvinklet**. Linjen beholder ruten, når du flytter en node, og når du gemmer og genåbner diagrammet.

## Exchange-filen {#exchange-file}

Værktøjslinjen tilbyder **Eksportér som Exchange-fil** og **Importér en Exchange-fil** samt **Eksportér som SVG** til et billede.

- **Eksport** henter diagrammet som en ArchiMate Model Exchange File (`.xml`, format 3.1).
- **Import** erstatter alt i det åbne diagram efter en bekræftelse (**Erstat diagrammet?**). Diagrammer lavet med andre værktøjer (som Archi) kan læses, hvis de følger The Open Groups format.
- Den oprindelige ArchiMate Exchange-XML må højst fylde **10 MiB** (10.485.760 UTF-8-byte) for alle visninger i filen tilsammen. Import, validering, forhåndsvisning og anvendelse af synkronisering har samme grænse. Filer med en DOCTYPE- eller entitetserklæring afvises.
- [DrawIO-diagrammer](diagrams.md) bruger et andet format, selv når du vælger ArchiMate-notation.

**Hvad der ikke bevares ved import:**

- **Mapper** (sektionen `organizations`): De kasseres, og editoren fortæller dig det.
- **Noter, grupper og almindelige forbindelser** fra andre værktøjer: Etiketter og beholdere uden et element bag sig samt forbindelser uden en relation ignoreres.
- **Egenskabstyper andre end string**: Hver egenskabsdefinition læses som en streng.
- **Andre sprog for et navn**: Der bevares kun ét navn pr. element, relation og visning.
- Andre værktøjer kan ignorere Turbo EAs tekstindstillinger pr. forekomst, lokale navne og placeringer af relationsetiketter. Turbo EA bevarer dem i sine egne Exchange-filer.

## Kontrollér modellen

Knappen **Kontrollér modellen** på værktøjslinjen sender det aktuelle diagram til serveren, som validerer det efter The Open Groups udvekslingsregler og viser hvert problem, den finder (højst 100). Hver meddelelse har en kode; tegnet `…` står for det berørte navn eller den berørte identifikator:

| Code | Meddelelse |
|---|---|
| `too_large` | Modellens XML fylder mere end 10 MiB i UTF-8. |
| `xml_invalid` | Modellen er ikke velformet XML. |
| `dtd_forbidden` | DOCTYPE- og entitetsdeklarationer er ikke tilladt. |
| `wrong_root` | Rodelementet er ikke en ArchiMate-model. |
| `missing_identifier` | Et element, en relation eller en diagramknude har ingen identifikator. |
| `unknown_element_type` | Ukendt elementtype: … |
| `unknown_relationship_type` | Ukendt relationstype: … |
| `unknown_access_type` | Ukendt adgangstype på … |
| `duplicate_identifier` | Dubleret identifikator: … |
| `dangling_source` | Relationen … starter fra noget, der ikke findes. |
| `dangling_target` | Relationen … ender ved noget, der ikke findes. |
| `relationship_not_allowed` | ArchiMate tillader ikke relationen …: hverken mellem disse to elementer eller fra en relation til sig selv. |
| `dangling_element_ref` | Diagramknuden … viser et element, der ikke findes. |
| `dangling_relationship_ref` | Diagramforbindelsen … viser en relation, der ikke findes. |
| `connection_endpoint_mismatch` | Diagramforbindelsen … forbinder ikke knuderne i sin relation. |

Relationskontrollen afviser også en relation, der peger på en anden relation, medmindre den er en Association, Aggregation eller Composition. Hvis der intet er at rapportere, står der i dialogen **Ingen problemer fundet.**

## Tastaturgenveje

Tryk på **Tastaturgenveje** på værktøjslinjen for at se listen. Klik først på lærredet, så det har fokus.

| Handling | Genvej |
|----------|--------|
| Fortryd | `Ctrl+Z` |
| Gentag | `Ctrl+Y` / `Ctrl+Shift+Z` |
| Kopiér | `Ctrl+C` |
| Indsæt | `Ctrl+V` |
| Slet | `Delete` / `Backspace` |
| Omdøb | `F2` / `Enter` |
| Markér alt | `Ctrl+A` |
| Zoom ind | `Ctrl++` |
| Zoom ud | `Ctrl+-` |
| Tilpas til skærmen | `Ctrl+0` |

På paletten placerer `Enter` eller `Space` på en post med fokus det pågældende element.

## Kendte begrænsninger {#known-limits}

- **Der redigeres én visning pr. fil.** Indeholder en importeret fil flere visninger, redigeres den første, og de øvrige bevares uændrede ved gemning.
- **Relationer mellem relationer** (en Association, Aggregation eller Composition, der peger på en anden relation) læses og skrives, og kontrollen accepterer dem, men de tegnes ikke.
- **Det kræver musen at tegne en relation.** Tastaturet kan placere elementer, men ikke forbinde dem.
- **Placeringer med tastaturet stables.** Hvert element, der placeres med `Enter` eller `Space`, havner midt i det synlige område, så efterfølgende placeringer overlapper, indtil du flytter dem.
- **Endnu ingen publicering.** ArchiMate-diagrammer kan ikke publiceres eller indlejres; du kan åbne dem fra **Diagrammer**, Architecture Studio eller et tilknyttet kort.
- **Samlingspunkter (junctions) har ingen etiket.** Et And- eller Or-samlingspunkt er blot en prik.
- Administratorer redigerer [relationstypemapninger](#mapping) i metamodellen. Mapper kasseres ved import (se [Exchange-filen](#exchange-file)), og et brugerdefineret Enterprise Object gemmes som en simpel note (se [Enterprise Objects](#enterprise-objects)).

---

ArchiMate® er et registreret varemærke tilhørende The Open Group. Turbo EA tegner ArchiMate-notationen og er ikke certificeret af The Open Group.
