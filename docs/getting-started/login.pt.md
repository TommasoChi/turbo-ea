# Acessando a Plataforma

## Fazendo Login

![Tela de Login](../assets/img/pt/24_login.png)

Ao acessar a plataforma, a tela de login é exibida, onde você deve inserir seu endereço de e-mail e senha.

**Passos para fazer login:**

1. Abra seu navegador web e insira a URL da plataforma
2. No campo **E-mail**, digite seu endereço de e-mail registrado
3. No campo **Senha**, digite sua senha
4. Clique no botão **Entrar**

**Nota importante:** O primeiro usuário a se registrar na plataforma recebe automaticamente o papel de **Administrador**, que permite configurar todo o sistema.

## Fazendo Login com SSO (Single Sign-On)

Se sua organização configurou SSO, um botão **Entrar com [Provedor]** aparece na página de login abaixo do formulário de senha. O rótulo do botão mostra o nome do provedor configurado (ex.: "Entrar com Microsoft", "Entrar com Okta", "Entrar com SSO").

**Passos para fazer login com SSO:**

1. Abra seu navegador web e insira a URL da plataforma
2. Clique no botão **Entrar com [Provedor]**
3. Você será redirecionado para a página de login do seu provedor de identidade (ex.: Microsoft Entra ID, Google Workspace, Okta ou o provedor OIDC da sua organização)
4. Autentique-se com suas credenciais corporativas
5. Após autenticação bem-sucedida, você é redirecionado de volta ao Turbo EA e conectado automaticamente

**Observações:**

- Se sua conta ainda não existe no Turbo EA, ela será criada automaticamente no primeiro login SSO (se o auto-registro estiver habilitado) ou vinculada a um convite pré-criado
- Se um administrador já convidou você por e-mail, seu login SSO será vinculado a essa conta e você herdará o papel pré-atribuído
- Usuários SSO ainda podem ter uma senha local definida como alternativa, se configurado pelo administrador

## Registrando Novos Usuários

Se esta é a primeira vez que você acessa a plataforma, pode se registrar clicando em "Cadastrar-se". Administradores também podem convidar usuários pelo painel de administração (veja [Usuários e Papéis](../admin/users.md)).

## Navegar na aplicação

Após iniciar sessão, a navegação principal segue esta ordem:

| Menu | Conteúdo |
|---|---|
| **Painel** | O seu painel e espaço de trabalho |
| **Inventário** | Fichas de todo o metamodelo |
| **Relatórios** | Relatórios, com **Custos e licenças** a agrupar **Custo de desenvolvimento**, **Custo operacional**, **Licenciamento** e **Fim de vida** |
| **Arquitetura → Negócio** | **Cadeia de valor**, **Percurso do cliente**, **Gestão de processos de negócio** e **Diagrama de negócio** |
| **Arquitetura → Aplicações** | **Data Modeller**, **Fluxo de dados**, extensões de aplicações instaladas como **What-if Analysis** e **Diagrama de aplicação** |
| **Arquitetura → Tecnologia** | **Diagrama de tecnologia** |
| **Arquitetura → Diagramas** | A galeria geral de diagramas |
| **Gestão de projetos → Lista de projetos** | O espaço existente da Lista principal de projetos |
| **Governação** | **Arquitetura empresarial**, **Risco** e **Conformidade**, além das extensões de governação instaladas |

![Menu de navegação Arquitetura](../assets/img/pt/109_navegacao_arquitetura.png)

**Percurso do cliente** abre uma página em construção. **Fluxo de dados** também continua em desenvolvimento. What-if Analysis aparece apenas quando a extensão está instalada e disponível para a sua função. Os menus e respetivos conteúdos dependem das suas permissões e dos módulos ativados; um grupo vazio é ocultado.

No computador, abra um menu e os seus submenus para aceder a uma página. Em ecrãs menores, use o painel de navegação e expanda os mesmos grupos. **Tarefas** continua a ser uma entrada de serviço; **Admin**, definições da conta, pesquisa e notificações mantêm as suas posições. Em **Governação**, **Arquitetura empresarial** abre a secção existente de governação com princípios e decisões; Risco e Conformidade abrem diretamente as respetivas secções.

## Alterando o Idioma

A plataforma suporta oito idiomas. Para alterar o idioma:

1. Clique no ícone do seu perfil (canto superior direito)
2. Selecione **Idioma**
3. Escolha o idioma desejado:
   - English
   - Español
   - Français
   - Deutsch
   - Italiano
   - Português
   - 中文 (Chinese)
   - Русский (Russian)
