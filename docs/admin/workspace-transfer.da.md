# Overførsel af arbejdsområde

Workspace Transfer (**Admin → Indstillinger → Migration → Workspace Transfer**) flytter indhold mellem Turbo EA-instanser. Brug det til at overføre et arbejdsområde fra Test til Produktion og bevare hvert miljøs egne forbindelser og adgangsindstillinger for gemte rapporter og visninger.

![Overførsel af arbejdsområde](../assets/img/da/58_workspace_transfer.png)

## Hvad overføres, og hvad forbliver lokalt { #what-moves-and-what-stays-local }

| Område | Overføres i ZIP-filen | Forbliver i hvert miljø |
|---|---|---|
| Arbejdsområdets data | Korttyper, kort, relationer, omkostninger, licenser, diagrammer, dashboards samt understøttede moduldata og vedhæftninger | Favoritter for kort og diagrammer, auditlog og KPI-historik |
| Gemte rapporter og inventarvisninger | Indhold og ejerreference for offentlige eller delte elementer. Nye kopier er private med OData slået fra. | Private elementer, synlighed, modtagere, redigeringstilladelser, standardvisninger og OData-publicering |
| Brugere | E-mail, visningsnavn og rolle til at forbinde ejerskab og tildelinger | Adgangskoder og SSO-identiteter |
| Arbejdsområdets indstillinger | Valuta, regnskabskalender, datoformat, branding, aktiverede sprog, typer af AI-forslag og indstillingen for porteføljeindsigt | SSO og rolletilknytninger, e-mail, AI-udbyderindstillinger, MCP, selvregistrering samt ServiceNow-forbindelser og -tilknytninger |
| Lokal drift | — | Legitimationsoplysninger, udvidelseshemmeligheder, markører for planlagte jobs samt opdaterings- og udvidelsesmeddelelser |

Admin- og Ops-eksporter følger samme regler. Når en rapport eller visning allerede findes på målet, bevares den lokale adgang. De samme udelukkelser gælder ved import af ældre ZIP-filer. Følg [backupvejledningen](operations.md#backups) for fuld gendannelse.

[Diagram over overførsel af arbejdsområde](../superpowers/specs/2026-12-11-workspace-transfer-local-data-design.md#what-travels)

## Hvad er inkluderet

ZIP-pakken indeholder en Excel-projektmappe med et ark pr. område og en `assets/`-mappe med filer som vedhæftninger og diagrammer.

- **Metamodel** — korttyper og relationstyper, inklusive alle brugerdefinerede felter, undertyper, sektioner og oversættelser.
- **Konfiguration** — roller, per-type-interessentroller, tag-grupper og tags, beregnede felter, EA-principper og compliance-regulativer.
- **Indstillinger** — valuta, datoformat, login-branding, aktiverede sprog, korttyper med AI-forslag og indstillingen for porteføljeindsigt.
- **Brugere** — e-mail, visningsnavn, rolle og aktiv-flag (bruges til at genlinke ejerskab og tildelinger på målet). Ingen adgangskoder eller SSO-identiteter.
- **Omkostningsposter** — kataloget over omkostningsposter (nøgler, etiketter, oversættelser, arkiveringsflag) og hver applikations eller IT-komponents omkostningsposter pr. regnskabsår.
- **Licensmålinger og -typer** — arkene `LicenseMetrics` og `LicenseTypes` (typerne for hver måling) samt licensantallene for hver applikation eller IT-komponent pr. regnskabsår i `CardLicenses`. En pakke skrevet, før licensmålinger fandtes, konverteres ved import: målingerne og hver types måling udledes af kortdataene i pakken, og det gamle felt *Licensmodel* kasseres. En pakke med de nye ark, der importeres i en ældre instans, afvises ikke, men den ældre instans ignorerer dem.
- **Inventar** — hvert kort (med dets hierarki, livscyklus og egenskaber), kort-tags og relationer.
- **Kort-kontekst** — interessenter, dokumentlinks, kommentarer, todos og filvedhæftninger.
- **Moduldata** — BPM (procesdiagrammer, elementer, flowversioner, vurderinger), PML (statusrapporter, planlagte budgetter, omkostningsposter, fakturaer, risici, opgaver, WBS, afhængigheder), GRC-risikoregisteret (risici, afhjælpningsopgaver og forekomster, kortlinks), GRC-compliance-fund med deres analysekørsler, arkitekturbeslutninger med links til fritegnede diagrammer og Statements of Architecture Work med billeder i teksten, fritegnede diagrammer, webportaler og spørgeundersøgelser.
- **Automatiseringsregler** — [reglerne](automations.md) under **Admin > Automatiseringer**, hvor de kort, personer, roller og tags de nævner peger på deres kopier på destinationen. Hver regel ankommer **sat på pause**, uanset hvad den var på kilden. En regel, der allerede findes på destinationen, lades være, som den er. En regel, der nævner noget, destinationen ikke har, eller kalder en vært, destinationen ikke tillader, optages på listen over ting, der skal rettes, og kan ikke slås til, før du retter det. Den fulde adresse på en webhook følger med i filen: behandl pakken derefter.
- **Offentlige og delte rapporter og inventarvisninger** — indhold og ejerreference overføres. Nye kopier er private. Eksisterende kopier beholder målets adgangsindstillinger.
- **Aktiver** — binære filvedhæftninger, billeder i beslutnings- og SoAW-tekst, diagram- og BPMN-XML samt logoet/favicon rejser som separate filer inde i bundtets `assets/`-mappe.

Afsnittet **Diagrammer** indeholder også det gemte diagram **Forretningsobjekters relationer**. Importen bevarer knudernes placeringer, når kort og relationer får nye id'er på målinstansen. Kladder bliver i editorens browser, og fjernelser fra lageret, der står i kø, bliver i den oprindelige redigeringssession.

Arket **StakeholderRoles** indeholder indstillingen **Påkrævet** i `is_required`. En ældre pakke uden kolonnen bevarer indstillingen for en tilsvarende rolle på målet. En ny importeret rolle er valgfri. Kortimport kan efterlade påkrævede roller tomme, og kvalitetsoversigten viser manglerne.

## Hvad er aldrig inkluderet

Korttyper medtager deres godkendelseskrav. Draw.io 4.0-tilknytninger omfatter tilsidesættelser for undertyper, relationsretning og Access-tilstand. Studio 3.2-viewpoints, Enterprise Objects og foretrukne former forbliver på destinationen. En udeladt lokal undertype med tilknytning bevares. Draw.io-revisionshistorik og native indsendelseskvitteringer forbliver lokale.

Hver instans beholder følgende data. Import ignorerer dem også, når en ældre pakke indeholder dem.

- **Personlige valg** — favoritter for kort og diagrammer, private gemte rapporter og private inventarvisninger.
- **Adgang til rapporter og visninger** — synlighed, modtagere, redigeringstilladelser, standardvisninger og OData-publicering forbliver på hver instans. Nye visninger har OData slået fra.
- **Adgang og forbindelser** — single sign-on og katalogets rolletilknytninger, selvregistrering, MCP-kontakten, AI-udbyderforbindelsen, alle e-mailindstillinger inklusive den offentlige URL i udgående beskeder samt ServiceNow-forbindelser og -tilknytninger.
- **Automatiseringstilstand** — indstillingerne for Automatiseringer, de tilladte webhook-værter, signeringshemmelighederne, aktivitetsloggen og de kort, hver regel allerede har handlet på.
- **Legitimationsoplysninger og driftstilstand** — adgangskoder, API-nøgler, udvidelseshemmeligheder, markører for planlagte jobs samt opdaterings- og udvidelsesmeddelelser.
- **TurboLens-analyseresultater** (leverandøranalyser, dubletklynger, moderniseringsvurderinger og gemte arkitekturvurderinger) og dashboardets KPI-historik forbliver lokale. Kør analyserne igen på målet. Compliance-fund overføres.
- **Browserens lokale tilstand** overføres ikke. Inventargitterets midlertidige kolonnerækkefølge ligger i browserens lokale lager. Et kolonnelayout i en offentlig eller delt visning følger med visningen.

## Eksport

1. Åbn **Admin → Indstillinger → Migrering → Overførsel af arbejdsområde**.
2. (Valgfrit) markér **Inkludér arkiverede kort** for at tilføje arkiveret inventar til bundtet.
3. Klik på **Eksportér bundt**. Din browser downloader `workspace_export_<timestamp>.zip`.

## Import

1. På **mål**-instansen skal du åbne **Admin → Indstillinger → Migrering → Overførsel af arbejdsområde**.
2. Under **Importér arbejdsområde** skal du klikke på **Vælg bundt…** og vælge den `.zip`, du eksporterede.
3. Turbo EA parser bundtet og viser en **dry-run-forhåndsvisning** — en tabel per sektion over, hvor mange entiteter der ville blive oprettet, opdateret, sprunget over eller er i konflikt. Intet skrives endnu.
4. Gennemgå forhåndsvisningen, og klik derefter på **Anvend import**.

Hvis serveren genstarter, mens en import er i gang, skal du lade siden være åben, mens den opretter forbindelse igen og kontrollerer overførslens status. Hvis den melder, at importen blev afbrudt, skal du gennemgå målinstansens arbejdsområde, klikke på **Kassér** og uploade filen igen for at få en ny forhåndsvisning.

Import er **idempotent**: metamodel og konfiguration matches efter nøgle, kort efter ekstern id eller efter type + hierarkisti, og brugere efter e-mail. Genimport af samme bundt er sikkert — allerede tilstedeværende entiteter springes over i stedet for at blive dublerede. Eksisterende indbyggede metamodel-typer bevarer deres identitet; kun deres redigerbare skema fusioneres. Det gælder også arkiverede kort i bundtet: de genkendes i stedet for at blive oprettet igen.

Første gang et gemt diagram for **Forretningsobjekters relationer** importeres, kan det bruges på en målinstans, hvor diagrammet aldrig har været gemt. Hvis målinstansen allerede har et gemt diagram, også et tomt diagram, bevarer importen målinstansens diagram og placeringer. Se under **Referencer** efter forretningsobjekter eller relationer, der ikke kunne matches ved importen. Hvis målinstansen allerede har en anden master for et forretningsobjekt, vises konflikten i resultaterne under **Relationer**, og den nye relation bevarer sine CRUD-indstillinger.

### Sådan læses forhåndsvisningen

- **Oversprungne rækker.** En række kan springes over, fordi de samme data allerede findes, eller fordi dataene forbliver lokale. Udvid en sektion for at se årsager og eventuelle konflikter eller fejl.
- **Versionsadvisering.** Forhåndsvisningen viser, hvilken Turbo EA-version bundtet blev eksporteret fra, og advarer, når den afviger fra den importerende instans. Advarslen er kun vejledende — importen kører stadig — men at eksportere og importere på samme version er den sikreste vej.
- **Referencer følger kortene.** Kort, relationer og tags får nye interne id'er på målet. Alt, der henviser til dem — kort og relationer tegnet på et diagram, et procesforløbs tilknyttede kort og kaldte processer, en gemt rapports omfang og filtre, en undersøgelses målgruppe og svar, tagfilteret på en portal eller gemt visning, en opgaves link — oversættes til målets id'er. Fold en sektion ud for at se opdelingen **Referencer**. En post talt som *ikke i pakken* peger på et kort, der blev arkiveret eller slettet i kilden, og efterlades uændret; markér **Inkludér arkiverede kort** ved eksport for at tage arkiverede kort og alt, der er knyttet til dem, med.
- Pakken overfører planlagt budget, omkostningsposter og fakturaregistreringer sammen med deres links, brugerdefinerede felter og tidslinjetilknytning. Forhåndsvisningen viser rækker uden en gyldig overordnet post og inkompatible datotilknytninger. Ældre omkostningsposter uden budget kan stadig tildeles. En gentagen import springer identiske rækker over og rapporterer forskelle. Fakturabeløb og dokumentreferencer bevarer præcision og format.
- **Bundter fra en tidligere version.** Et bundt eksporteret før Turbo EA 2.158.13 indeholder ingen interne id'er. Dets diagrammer genforbindes efter korttype og navn, og de kort, hvert diagram er knyttet til, bruges til at skelne mellem to kort med samme navn; en figur, der stadig matcher flere kort, efterlades uændret og nævnes i meddelelserne. De øvrige referencer i et sådant bundt kan ikke oversættes, så eksportér om muligt igen fra en kilde med 2.158.13 eller nyere.
- **Reparation af en tidligere import.** Hvis du importerede et bundt med en tidligere version, og dets diagrammer nu viser deres kort som slettede, så importér det samme bundt igen. Rækker, der stadig er præcis, som den første import efterlod dem, repareres og tælles som *Rækker fra en tidligere import repareret*; alt, der er redigeret siden, røres ikke.

## Efter import

- Konfigurér login, e-mail og AI-forbindelser på en ny instans, og vælg, om MCP og selvregistrering skal aktiveres.
- Eksisterende konti beholder deres roller. Nye konti bruger den ønskede aktive rolle eller Viewer som reserve. Hvis ingen aktiv reserverolle findes, springes den berørte konto over og rapporteres. Importen bevarer destinationens system- og arkivstatus for Viewer.
- Brugere, der endnu ikke findes på målet, oprettes **deaktiveret**, fordi adgangskoder ikke overføres. Forhåndsvisning og importresultat viser antallet; aktivér dem efter behov under **Admin → Brugere**.
- **Ejerskab følger brugerens e-mailadresse.** Kontrollér den tilsvarende konto for tildelte opgaver og nye private kopier af offentlige eller delte rapporter og visninger. Brugernes eksisterende favoritter, private rapporter og private visninger bevares på målet.

## Start forfra

Der findes ingen indbygget »fortryd import«. For at nulstille en målinstans og importere forfra skal du genstarte den én gang med `RESET_DB=true` (dropper og genopretter alle tabeller og seeder derefter igen) og derefter sætte den tilbage til `RESET_DB=false` **før** næste genstart, så du ikke sletter de netop importerede data.

## Tilladelser

Overførsel af arbejdsområde er bevogtet af to dedikerede tilladelser, begge tildelt administratorer:

- `admin.export_workspace` — eksportér bundtet.
- `admin.import_workspace` — forhåndsvis og anvend en import.

Kun Admin kan importere ændringer til **Organization**-diagrammet, dets interessenttilknytninger eller positionsroller. Workspace Transfer overfører markeringer af positionsroller og status for forældreløse grene. Hvis en bundle ikke indeholder markeringen for en positionsrolle, importeres rollen med markeringen slået fra. En import kan hverken genforbinde en suspenderet gren til synlighedsarv eller ændre aktiveringen af synlighedskegler i destinationen. Når synlighedskegler er tilgængelige, kan Admin genoptage arv for en forældreløs gren ved udtrykkeligt at knytte den til en gyldig aktiv overordnet node i diagrammet.
