# Criar a sua própria extensão

Utilize um pacote interno assinado para adicionar funcionalidades a esta instância. Por predefinição, o acesso à Loja e à Comunidade está desativado. Uma extensão que inclua código de backend é executada no processo da aplicação. Analise o código-fonte e as permissões solicitadas antes de confiar em quem assinou o pacote.

## Preparar um pacote interno

Comece pelo [projeto de exemplo](https://github.com/TommasoChi/turbo-ea/tree/main/examples/extensions/local-hello). Escolha um novo identificador que comece por `local-`. Mantenha o identificador e a chave de assinatura nas atualizações futuras. Não altere o nome de um pacote instalado nem reutilize o identificador de outro publicador.

Execute estes comandos a partir da raiz do repositório num ambiente de desenvolvimento isolado. O exemplo utiliza Python 3.12 e o pacote `cryptography`.

```bash
python scripts/extension-tools/teax.py keygen
```

Gere o par de chaves uma única vez. Guarde a chave privada num ficheiro seguro fora do repositório. No backend de teste, registe apenas a chave pública em `EXTENSION_LOCAL_PUBLIC_KEYS`. Nunca inclua uma chave privada numa imagem, num pacote, numa captura de ecrã ou num commit.

## Verificar, compilar e assinar

Defina `SIGNING_KEY_FILE` com o caminho do ficheiro que contém a chave privada. Se utilizar uma cópia do exemplo, ajuste o diretório de origem e o nome do ficheiro de saída.

```bash
SRC=examples/extensions/local-hello
python scripts/extension-tools/teax.py lint "$SRC"
python -m pip wheel --no-deps -w "$SRC/wheels" "$SRC/backend"
python scripts/extension-tools/teax.py pack "$SRC" --key-file "$SIGNING_KEY_FILE" --out local-hello-1.0.0.teax
```

## Instalar e testar

1. Na instância isolada, abra **Admin → Extensões → Instaladas**. Selecione o ficheiro assinado e examine a pré-visualização.
2. Antes da instalação, verifique o identificador, a versão, as permissões e as alterações aos dados existentes. Se o pacote incluir código de backend, reinicie apenas o backend de teste.
3. Atribua a permissão `ext.local-hello.view` a uma função de teste. Verifique a página com e sem essa permissão. Nas atualizações, confirme que as definições e os dados existentes permanecem intactos.

Consulte [Confiança e instalação](extensions.md#self-built-extensions) e a [referência para programadores](https://github.com/TommasoChi/turbo-ea/blob/main/scripts/extension-tools/AUTHORING.md) para obter informações sobre o manifesto, o SDK de backend 1.23, o SDK de interface 1.48, as pontes de API e a resolução de problemas.

## Publicar na biblioteca da comunidade {: #publishing-to-the-community-library }

A publicação é opcional e independente da instalação interna. A biblioteca pública disponibiliza cada versão 48 horas após a sua aceitação. Um administrador tem de ativar explicitamente o catálogo. Um pacote de dados só pode adicionar dados permitidos. Para utilizar o código de um publicador, tem de indicar separadamente que confia nesse publicador. Consulte [Biblioteca da comunidade](extensions.md#community-library).

Assine as extensões completas com a sua própria chave. O identificador `local-<publisher>--<name>` associa o pacote ao publicador. Peça ao operador para registar `<publisher>=<key>` em `EXTENSION_LOCAL_PUBLIC_KEYS` ou, se as autorizações na página estiverem ativas, partilhe a impressão digital por um canal independente. O administrador verifica-a antes de [confiar no publicador](extensions.md#trusting-a-publisher). A autorização e a instalação exigem decisões separadas.

Se a verificação da assinatura falhar, verifique a configuração Community, a chave e a impressão digital. A retirada pode impedir a distribuição pelo catálogo. Remover a confiança impede novas instalações e atualizações com essa chave. No reinício, o backend volta a verificar as assinaturas e mantém os dados das extensões que não consegue carregar.
