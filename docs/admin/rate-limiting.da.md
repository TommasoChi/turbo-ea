# Grænser for anmodninger til backend

Turbo EA begrænser som standard visse API-kald pr. IP-adresse. Behold `RATELIMIT_ENABLED=true`, indtil en ekstern politik beskytter alle veje til backend. Indstillingen styrer alle indbyggede SlowAPI-kvoter samlet uden undtagelser for enkelte IP-adresser eller tælling pr. bruger.

## Hvor anmodninger tælles

```text
Browser  -> edge Nginx -> backend API -> SlowAPI on selected routes
MCP user -> edge Nginx -> MCP server -> backend API -> same route checks
```

MCP-serveren kalder normalt backend direkte. En API-gateway foran Nginx kan derfor overse andet led. Et service mesh kræver også en udtrykkelig politik for at overtage kontrollen.

Hver backend-proces tæller i hukommelsen efter klientnøgle og faktisk sti uden forespørgselsstreng. Et andet ressource-id i stien kan få sin egen tæller. Metoder med samme sti og grænse kan dele tæller. Første talte anmodning starter et vindue på ét minut. Genstart nulstiller tællerne. Arbejdsprocesser og replikaer har separate kvoter.

### Hvilken IP-adresse tæller?

- Som standard bruges den direkte netværkspart. Med `TRUST_PROXY_HEADERS=true` og en gyldig, anden adresse i `X-Real-IP` kombinerer nøglen begge adresser.
- Den medfølgende Nginx overskriver `X-Real-IP`. Står en anden proxy foran, skal `NGINX_TRUSTED_PROXIES` kun indeholde adresser eller CIDR-intervaller for betroede proxyer. Kontrollér klientadresserne i [revisionsloggen](audit-log.md).
- Hold backend privat. Ved direkte adgang forhindrer `TRUST_PROXY_HEADERS=false` klienterne i at vælge den videresendte adresse til optælling.

To ansatte bag samme kontor-NAT kan dele ti loginanmodninger i minuttet. Efter henholdsvis seks og fire via samme proxy og backend-proces modtager den næste i vinduet HTTP 429. Vellykkede anmodninger tæller også. Direkte MCP-kald kan tilsvarende dele MCP-serverens adresse.

## Indbyggede kvoter

Andre handlinger arver ikke automatisk en standardkvote.

| Område | Anmodninger pr. minut |
|---|---|
| Godkendelse | 5 hver til registrering, glemt adgangskode og nulstilling. 10 til login. 20 til SSO-callback. |
| Offentlige diagrammer og portaler | 20 pr. SSO-callback. Portallæsninger tillader 240 for kort, 60 for portefølje eller proceskort og 120 for et procesflow. |
| MCP-sessioner | 120 oprettelser, 600 fornyelser og 60 tilbagekaldelser. Kun sessionshandlinger. |
| Automatiseringer | 60 til regelændringer, ophævelse af pauser og brug af skabeloner. 30 til kørsler, prøvekørsler, indstillinger og ændringer af webhook-hemmeligheder. |
| Brugerdefinerede sprog | 30 til kataloget, 10 til installation eller oversættelse og 600 til pakken. |
| Udvidelser | 30 til fællesskabskataloget og 10 pr. installationsrute. |
| Undersøgelser | 60 til svar og hver forhåndsvisning af omkostninger eller licenser. |

Når kvoten er opbrugt, svarer backend med HTTP 429. Vent på næste vindue uden at stole på headeren `Retry-After`. Kontrollér før en ændring, om svaret kom fra backend eller en ekstern proxy.

## Konfigurationseksempler

### Docker Compose

Ved selvstændig installation beholdes standarden i installationens `.env`.

```dotenv
RATELIMIT_ENABLED=true
```

Efter kontrol af ekstern dækning kan du delegere med `RATELIMIT_ENABLED=false` og genskabe backend med det opdaterede miljø. Kør `python dev/compose.py up` fra et midlertidigt udviklingscheckout. En genstart af containeren anvender ikke ændringer i Compose-miljøet.

### Helm

Brug en boolesk værdi i værdifilen til [Kubernetes](kubernetes.md) for at delegere til en konfigureret gateway eller et service mesh.

```yaml
backend:
  rateLimitEnabled: false
```

Fjern dubletter af `RATELIMIT_ENABLED` fra `backend.extraEnv`. Anvend værdierne ved næste Helm-opgradering. Den tilsvarende indstilling er `--set backend.rateLimitEnabled=false`.

## Kontrollér og rul tilbage

1. Kontrollér forskellige klientadresser i et isoleret miljø, og registrer klienter, der omgår den ydre proxy.
2. Med interne grænser aktive skal du kontrollere den eksterne politik i browseren og ved direkte servicekald. Medtag login, gendannelse af adgangskode og MCP-sessioner. Brug testkonti og kontrollér kilden til HTTP 429 i logfilerne.
3. Slå først backend-kvoter fra efter vellykket kontrol. Bekræft, at den eksterne politik stadig virker. Ved manglende dækning skal du gendanne `true` og genskabe eller udrulle backend igen.

Kontolåsning efter mislykkede loginforsøg og den særskilte grænse for udvidelsers skrivebatch (`EXTENSION_MAX_BATCHES_PER_MINUTE`) forbliver aktive. Den udgivne OpenAPI-kontrakt viser mulige HTTP 429-svar i begge konfigurationer.
