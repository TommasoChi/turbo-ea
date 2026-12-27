# Diagramas ArchiMate

O editor **ArchiMate** desenha diagramas [ArchiMate 3](https://pubs.opengroup.org/architecture/archimate3-doc/) sobre as suas fichas: coloca elementos da notação padrão (Business Process, Application Component, Node, etc.), liga-os com as relações que a linguagem permite e, se quiser, liga cada elemento a uma ficha do seu inventário. Um diagrama é guardado como um **ArchiMate Model Exchange File** (o formato XML do The Open Group, versão 3.1), pelo que pode ser trocado com outras ferramentas ArchiMate.

O módulo está desativado por predefinição. Quando está ativado, as suas permissões determinam que diagramas pode abrir ou editar. A publicação e a incorporação não estão disponíveis.

A primeira linha mostra o nome do diagrama, **Cores dos cards**, **Mostrar no card** e **Sincronizar**. A segunda contém as ferramentas de desenho, o zoom, a exportação SVG e o painel de propriedades. **Grelha de pontos** mostra ou oculta a grelha de fundo. O navegador memoriza esta escolha para cada diagrama.

## Ativar o módulo

1. Abra **Admin → Configurações** e procure o cartão **Diagramas ArchiMate** (junto aos outros interruptores de módulos).
2. Ative-o. O cartão mostra **ArchiMate está ativado**.
3. Pode desativá-lo em qualquer altura. Os diagramas são mantidos; enquanto o módulo estiver desativado as páginas ficam inacessíveis e quem seguir uma ligação direta vê o marcador padrão de «módulo desativado».

## Abrir um diagrama

Enquanto o módulo estiver ativado, os diagramas ArchiMate são criados e abertos a partir da página **Diagramas** e do separador **Recursos** de qualquer card que referenciem. `/admin/architectureStudio` continua a ser a lista dos seus diagramas ArchiMate, onde pode criá-los, abri-los e eliminá-los; é preciso uma permissão em pelo menos uma camada ArchiMate e o módulo ativado. No editor, **Voltar** regressa à página de onde veio.


### Verificar a versão do ArchiMate

Junto ao nome do diagrama aparece **ArchiMate 3.2**. Esta etiqueta identifica as regras de modelação do diagrama e aparece também numa vista filtrada só de leitura. Os diagramas existentes usam 3.2. A versão mantém-se fixa após a criação, mesmo que um administrador mude de catálogo. O formato XML de troca continua a ser 3.1.

![ArchiMate 3.2](../assets/img/pt/122_archimate_editor_versao.png)

## O seu primeiro diagrama

Para partir de uma paisagem existente, abra o [relatório de dependências](reports.md) ou a secção Dependências de um card. **Criar diagrama ArchiMate nativo** utiliza os cards e relacionamentos revistos e abre-os no editor nas posições da vista de dependências. Uma forma escolhida durante a criação aplica-se apenas a este diagrama. Alterações posteriores dos mapeamentos mantêm intactas as formas e os relacionamentos guardados.

Ao criar um diagrama nativo a partir da galeria, do Architecture Studio, de um entregável ou das dependências, **Versão do ArchiMate** começa em **3.2**. **4.0** está desativada até o editor 4.0 estar disponível.

![ArchiMate 3.2 / 4.0](../assets/img/pt/121_archimate_criar_versao.png)

1. No Architecture Studio, selecione **Novo diagrama ArchiMate**, introduza um **Nome**, mantenha **3.2** e escolha um [ponto de vista](#viewpoints). Escolha o modelo **vazio** ou um dos seus exemplos para abrir o editor.
2. **Largue elementos.** A paleta lista os tipos de elemento agrupados por camada (Estratégia, Negócio, Aplicação, Tecnologia, Física, Motivação, Implementação e migração, Outros). Arraste uma entrada para a área de desenho ou use o teclado: posicione-se numa entrada e prima **Enter** ou **Space** para largar o elemento no centro da área visível. Um elemento novo abre logo o seu nome para edição.
3. **Desenhe uma relação.** Selecione um elemento: o painel de contexto à volta dele oferece entradas **Desenhar** *relação*. Escolha uma e clique no elemento de destino. Só podem ser ligados os pares que a tabela de relações do ArchiMate permite: uma entrada só é oferecida se a linguagem admitir essa relação a partir deste elemento para pelo menos um tipo de elemento, e um destino que a tabela não permita é recusado. Selecione uma ligação para alterar o seu **tipo de acesso** (em Access) ou a sua direção (em Association).
4. **Ligue um elemento a uma ficha.** Selecione o elemento e use o painel de contexto:
    - **Ligar a uma ficha** abre um seletor limitado aos tipos de ficha que correspondem a este tipo de elemento (consulte [O mapeamento](#mapping)).
    - **Criar uma ficha** pede um tipo de ficha e um nome, cria a ficha e liga-a num só passo.
    - **Abrir a ficha ligada** e **Desligar a ficha** aparecem quando há uma ficha ligada.

    As ligações são sempre explícitas. Largar um elemento **nunca** cria uma ficha, e remover um elemento do diagrama (**Remover do diagrama**) **nunca** elimina uma ficha. Ao guardar, o conjunto de fichas a que o diagrama está ligado é sincronizado, tal como nos outros diagramas.
5. **Guarde.** O editor guarda sozinho três segundos após a última alteração; o botão **Guardar** guarda de imediato. O estado mostra *A guardar…*, *Guardado* ou *Alterações por guardar*.

!!! warning "Uma gravação falhada permanece visível"
    Se uma gravação falhar, o erro permanece visível com um botão **Tentar novamente**, o diagrama continua marcado como não guardado e nada é descartado em silêncio. Sair da página (fechar o separador, usar o botão Voltar do navegador ou abrir outra página da aplicação) com alterações por guardar ou falhadas pede primeiro confirmação.

## Formatar formas e relações

Selecione uma forma e abra as suas propriedades. **Cor do contorno** altera o contorno independentemente do preenchimento. Em **Texto**, escolha um tipo de letra, um tamanho de 8 a 48 px e uma cor de texto. Combine os alinhamentos horizontal e vertical para posicionar o nome. O editor mantém o nome completo mesmo quando só cabe uma parte. Cada ocorrência do mesmo elemento pode ter o seu próprio estilo.

![Propriedades do objeto com contorno, cor do texto e alinhamento](../assets/img/pt/118_archimate_estilo_objeto.png)

Selecione uma relação para definir a **Cor da linha**, incluindo a ponta da seta. Arraste o nome para mover o texto sem mover a linha ou as suas extremidades. Prima **Esc** para cancelar o arrastamento. Quando o nome tem o foco, use as setas para o mover em pequenos passos. Faça duplo clique para o editar.

Clique com o botão direito na linha ou no nome e escolha **Horizontal** ou **Vertical**. As mesmas opções aparecem no painel de propriedades após um clique. Uma relação sem nome precisa primeiro de um nome. **Centrar nome** remove o deslocamento mantendo a orientação. **Reta** e **Ortogonal** alteram apenas o percurso.

![Propriedades da relação com um nome vertical deslocado](../assets/img/pt/119_archimate_nome_relacao.png)

Quando seleciona várias formas ou relações, **Misto** indica valores diferentes. Apenas as definições alteradas são aplicadas à seleção. **Repor estilo** restaura o aspeto predefinido, mantendo o percurso e o nome local.

## Rever alterações do inventário com a sincronização

Use **Sincronizar** para comparar o diagrama guardado com o inventário e os mapeamentos atuais. O editor guarda primeiro as alterações pendentes e suspende a edição durante a revisão. Uma forma ou linha esbatida pode indicar uma ligação em falta ou uma diferença. Se a verificação do inventário falhar, escolha **Repetir verificação do inventário** antes de decidir as alterações.

A revisão abre com todas as propostas desmarcadas. Selecione as alterações pretendidas.

| Grupo | O que acontece ao confirmar |
|---|---|
| Inventário → diagrama | **Atualizar nome** copia o nome atual do card para a forma selecionada. O card e as outras ocorrências mantêm os seus nomes. |
| Mapeamento → diagrama | Atualiza uma forma ou relação de acordo com o mapeamento atual. Escolha um tipo compatível quando solicitado. Uma alteração estrutural partilhada com outra vista pode ser bloqueada. |
| Diagrama → inventário | Associa uma linha a uma relação existente ou cria uma relação permitida entre cards associados. Verifique a direção no inventário e os atributos obrigatórios. |

![Revisão da sincronização com propostas separadas para diagrama e inventário](../assets/img/pt/116_archimate_sync_revisao.png)

**Desassociar referência** mantém a linha no diagrama e deixa intacta a relação do inventário. **Manter apenas no diagrama** exclui uma linha não associada da sincronização. Para a reconsiderar mais tarde, selecione a linha e escolha **Incluir na sincronização**.

Escolha **Resumo** para verificar quantas alterações do diagrama, associações e novas relações de inventário serão aplicadas. **Voltar** mantém a sua seleção. **Cancelar** sai da revisão antes do envio. **Confirmar** aplica a seleção em conjunto. Se outro utilizador guardou uma revisão diferente, reveja-a antes de tentar novamente.

![Confirmação do número de alterações, associações e novas relações](../assets/img/pt/117_archimate_sync_confirmacao.png)

!!! warning "Desfazer altera apenas o desenho"
    Desfazer restaura o diagrama anterior. As relações criadas no inventário permanecem. Se um envio perder a ligação, a edição fica bloqueada até se conhecer o resultado. Use **Tentar novamente** para verificar o mesmo envio.

### Permissões dos cards

O resumo do card associado é só de leitura. Escolha **Abrir o card associado** para o editar com as suas permissões habituais. Quem pode editar o diagrama mas apenas ler um card pode ainda atualizar o nome numa forma. Criar uma relação no inventário exige uma permissão separada.

Se um card referenciado no modelo ficar indisponível, o diagrama abre como vista filtrada só de leitura. Os itens ocultos e as respetivas ligações são omitidos. Uma associação existente apenas na base de dados, fora do modelo, não bloqueia por si só a edição.

![Diagrama filtrado com o conteúdo disponível para quem o consulta](../assets/img/pt/120_archimate_vista_filtrada.png)

## Pontos de vista {#viewpoints}

Um **ponto de vista** (viewpoint) é uma seleção predefinida de tipos de elemento e de relação do ArchiMate, adequada a um público ou a uma preocupação. Cada diagrama ArchiMate é criado num ponto de vista, e é este que decide os tipos de elemento que a paleta oferece.

- **Escolher um.** O seletor lista o catálogo. Escolha um ponto de vista e, depois, o seu modelo **em branco** ou um dos seus **exemplos** (um diagrama já pronto). O modelo passa a ser o conteúdo do diagrama desde o primeiro guardar.
- **Fichas ligadas.** O campo **Fichas ligadas** do seletor oferece as fichas cujo tipo de ficha corresponde a um elemento que o ponto de vista permite. Cada ficha selecionada é desenhada como um nó desse elemento no modelo.
- **A paleta.** O editor oferece apenas os tipos de elemento que o ponto de vista permite, mais a camada **Outros** (Grouping, Location e as junções), que todos os pontos de vista mantêm. Um diagrama criado antes de existirem pontos de vista não tem nenhum e oferece a paleta completa.

O catálogo gere-se em **Admin → Metamodelo → Architecture Studio → Catálogo de vistas**. Cada linha mostra o ícone, o nome, a camada, os domínios, se é integrado ou personalizado, o estado e o número de objetos permitidos. Os pontos de vista ocultos mantêm-se na lista, esbatidos.

- **Os pontos de vista integrados** não podem ser eliminados. **Eliminar** oculta-os, e o ícone do olho repõe-nos.
- **Os pontos de vista personalizados** podem ser eliminados, exceto se um diagrama os usar: nesse caso o servidor recusa e indica quantos diagramas os usam.
- **Os domínios** (negócio, aplicação, tecnologia) decidem em que um dos três separadores ArchiMate é oferecido um ponto de vista. Um ponto de vista pode estar em mais do que um. A **camada** é uma única classificação, apresentada no catálogo.
- **Os objetos permitidos** são os Objetos empresariais que o ponto de vista desenha (veja [Objetos empresariais](#enterprise-objects)).
- **Os exemplos** são carregados como ficheiro `.archimate` do Archi ou como XML ArchiMate Exchange. Cada ficheiro é validado primeiro: um ficheiro com problemas é recusado, e a janela lista os problemas.

![O catálogo de pontos de vista do ArchiMate](../assets/img/pt/110_admin_archimate_pontos_de_vista.png)

O [servidor MCP](../admin/mcp.md) expõe o mesmo catálogo aos assistentes, através de `list_viewpoints`.

## Objetos empresariais {#enterprise-objects}

Um **Objeto empresarial** (Enterprise Object) é um tipo de elemento que o editor pode desenhar. O registo tem dois tipos:

- Os objetos **padrão** são os tipos de elemento do formato de troca do The Open Group. Os nomes são fixos e podem ser ocultados. **Grouping** está bloqueado: não pode ser editado e não tem mapeamentos de fichas.
- Os objetos **personalizados** são acrescentados por um administrador com **Novo objeto de arquitetura**. Cada um precisa de uma chave que não seja um nome de elemento do ArchiMate, de um nome e, opcionalmente, de uma descrição, ícone, cor, camada e aspeto (passivo, comportamento ou ativo). Um objeto personalizado é desenhado como uma caixa genérica com o seu nome.

Os objetos empresariais não podem ser eliminados: oculte-os. Um objeto oculto sai da paleta de desenho e mantém-se na lista de administração.

Os **mapeamentos de fichas** ligam tipos de ficha a objetos. Em **Admin → Metamodelo → Architecture Studio → Mapeamento de fichas**, abra uma linha com **Editar mapeamentos de fichas**, acrescente um **Tipo de ficha** e, se quiser, um dos seus subtipos (**Todos os subtipos** se não escolher nenhum), e remova um mapeamento com o respetivo botão. O seletor de ligações do editor só oferece as fichas cujo tipo de ficha corresponde ao elemento. Um objeto bloqueado não tem controlo de mapeamento.

Para a [Layered Dependency View](reports.md#layered-dependency-view-vista-de-dependencias-em-camadas), abra **Editar mapeamentos de fichas**, escolha **Forma predefinida** junto ao tipo ou subtipo de card, selecione um objeto e clique em **Guardar predefinição**. Um único objeto elegível é utilizado automaticamente. Se vários objetos corresponderem, escolher uma predefinição mantém os outros mapeamentos disponíveis. Se vários objetos corresponderem e guardar **Sem predefinição**, o card mantém a notação padrão até um administrador escolher uma forma. Um mapeamento exato do subtipo prevalece sobre o de todos os subtipos, mesmo quando os seus objetos estão ocultos.

!!! note "Objetos personalizados num ficheiro Exchange"
    Um objeto empresarial personalizado é guardado no ficheiro Exchange como uma **Nota** (um Label), por isso regressa como uma simples nota com o seu nome. O seu tipo, ícone e cor não são preservados. Veja [Limitações conhecidas](#known-limits).

## O mapeamento {#mapping}

O **mapeamento** (mapping) indica a que conceito do ArchiMate corresponde um tipo de ficha, um subtipo ou um tipo de relação do Turbo EA. O editor lê-o para decidir que fichas podem ser ligadas a que elemento. Os tipos de ficha e os subtipos chegam a um elemento através dos mapeamentos dos seus [objetos empresariais](#enterprise-objects). Cada tipo de relação traz uma relação do ArchiMate; uma relação traz ainda um **indicador de direção** (quando ativo, a relação ArchiMate é desenhada da ficha de destino para a ficha de origem; por exemplo, «Organização *usa* Aplicação» é uma relação *Serving* do ArchiMate da aplicação para a organização) e, em Access, um **tipo de acesso**.

!!! note
    A tabela mostra as formas preferidas nas novas instalações. As atualizações mantêm os mapeamentos e as preferências existentes. Em **Admin → Metamodelo**, **Tipos de cartão** e **Architecture Studio → Mapeamento de fichas** partilham a mesma forma preferida para todos os subtipos ou para um subtipo específico. Consulte [Mapeamento do ArchiMate](../admin/metamodel.md#archimate-mapping) para um exemplo e [Cor do tipo](../admin/metamodel.md#type-color) para a pré-visualização da paleta. Os mapeamentos de tipos de relação editam-se em **Admin → Metamodelo → Relações**, no diálogo de edição do tipo de relação (veja [Mapeamento do ArchiMate](../admin/metamodel.md#archimate-mapping)). Use **Sincronizar** para rever uma relação desenhada antes de a associar ao inventário ou criar uma relação.

Os nomes dos elementos e das relações são os do formato de troca do The Open Group. Um subtipo sem mapeamento próprio herda a forma do respetivo tipo de card. As alternativas originais continuam disponíveis para criar ligações, incluindo `Assessment` para Marco de valor, `Grouping` para Plataforma e `BusinessActor` para Organização. Uma ficha de um subtipo pode ser ligada aos elementos mapeados para o seu subtipo e aos mapeados para o seu tipo de ficha.

### Tipos de ficha e subtipos

| Tipo de ficha | Elemento ArchiMate |
|---|---|
| Objetivo | `Goal` |
| Objetivo › Objetivo de negócio | `Goal` |
| Objetivo › Marco de valor | `Value` |
| Plataforma | `TechnologyService` |
| Plataforma › Digital | `ApplicationCollaboration` |
| Plataforma › Técnica | `TechnologyService` |
| Iniciativa | `WorkPackage` |
| Organização | `Stakeholder` |
| Organização › Unidade de negócio | `BusinessActor` |
| Organização › Cliente | `BusinessActor` |
| Organização › Entidade legal | `BusinessActor` |
| Organização › Região | `Location` |
| Capacidade de negócio | `Capability` |
| Contexto de negócio | `BusinessService` |
| Contexto de negócio › Processo | `BusinessProcess` |
| Contexto de negócio › Cadeia de valor | `ValueStream` |
| Contexto de negócio › Jornada do cliente | `BusinessProcess` |
| Contexto de negócio › Produto de negócio | `Product` |
| Contexto de negócio › Capacidade ESG | `Capability` |
| Processo de negócio | `BusinessProcess` |
| Processo de negócio › Categoria de processo | `BusinessFunction` |
| Processo de negócio › Grupo de processos | `BusinessFunction` |
| Aplicação | `ApplicationComponent` |
| Interface | `ApplicationInterface` |
| Objeto de dados | `BusinessObject` |
| Componente de TI | `Node` |
| Componente de TI › Software | `SystemSoftware` |
| Componente de TI › Hardware | `Device` |
| Componente de TI › SaaS | `TechnologyService` |
| Componente de TI › PaaS | `TechnologyService` |
| Componente de TI › IaaS | `TechnologyService` |
| Componente de TI › Serviço | `TechnologyService` |
| Componente de TI › Modelo de IA | `SystemSoftware` |
| Categoria tecnológica | `Grouping` |
| Fornecedor | `BusinessActor` |

### Tipos de relação

Numa relação Access, `crud` significa que o tipo de acesso segue os indicadores Create/Read/Update/Delete da própria relação: só leitura dá Read, qualquer criação, atualização ou eliminação dá Write, ambas dão Read/Write e nenhuma dá Access simples. As relações «sucede a» existem para cada tipo de ficha que as tem e correspondem a Association, exceto a de Business Context, que tem uma linha própria na tabela.

| Relação | Relação ArchiMate | Nota |
|---|---|---|
| Objetivo → Capacidade de negócio, *melhora* | `Association` | — |
| Plataforma → Objetivo, *suporta* | `Influence` | — |
| Plataforma → Aplicação, *executa* | `Aggregation` | — |
| Plataforma → Componente de TI, *implementa* | `Aggregation` | — |
| Iniciativa → Objetivo, *suporta* | `Influence` | — |
| Iniciativa → Plataforma, *afeta* | `Association` | — |
| Iniciativa → Capacidade de negócio, *melhora* | `Association` | — |
| Iniciativa → Aplicação, *afeta* | `Association` | — |
| Iniciativa → Interface, *afeta* | `Association` | — |
| Iniciativa → Objeto de dados, *afeta* | `Association` | — |
| Iniciativa → Componente de TI, *afeta* | `Association` | — |
| Organização → Objetivo, *possui* | `Association` | — |
| Organização → Iniciativa, *possui* | `Assignment` | — |
| Organização → Contexto de negócio, *possui* | `Association` | — |
| Organização → Aplicação, *utiliza* | `Serving` | desenhada do destino para a origem |
| Organização → Componente de TI, *possui* | `Association` | — |
| Aplicação → Capacidade de negócio, *suporta* | `Realization` | — |
| Aplicação → Contexto de negócio, *suporta* | `Association` | — |
| Aplicação → Interface, *fornece / consome* | `Association` | — |
| Aplicação → Objeto de dados, *CRUD* | `Access` | tipo de acesso a partir dos indicadores CRUD |
| Aplicação → Componente de TI, *utiliza* | `Serving` | desenhada do destino para a origem |
| Componente de TI → Categoria tecnológica, *pertence a* | `Aggregation` | desenhada do destino para a origem |
| Componente de TI → Plataforma, *implementa* | `Aggregation` | desenhada do destino para a origem |
| Interface → Objeto de dados, *transfere* | `Association` | — |
| Interface → Componente de TI, *utiliza* | `Association` | — |
| Fornecedor → Iniciativa, *suporta* | `Association` | — |
| Fornecedor → Aplicação, *oferece* | `Association` | — |
| Fornecedor → Componente de TI, *oferece* | `Association` | — |
| Contexto de negócio → Capacidade de negócio, *está associado a* | `Association` | — |
| Processo de negócio → Capacidade de negócio, *suporta* | `Realization` | — |
| Processo de negócio → Aplicação, *é suportado por* | `Serving` | desenhada do destino para a origem |
| Processo de negócio → Objeto de dados, *utiliza* | `Access` | tipo de acesso a partir dos indicadores CRUD |
| Processo de negócio → Componente de TI, *utiliza* | `Serving` | desenhada do destino para a origem |
| Processo de negócio → Processo de negócio, *depende de* | `Association` | — |
| Processo de negócio → Processo de negócio, *invoca* | `Triggering` | — |
| Processo de negócio → Organização, *pertence a* | `Assignment` | desenhada do destino para a origem |
| Processo de negócio → Iniciativa, *é afetado por* | `Association` | — |
| Processo de negócio → Objetivo, *suporta* | `Influence` | — |
| Processo de negócio → Contexto de negócio, *realiza* | `Realization` | — |
| Objetivo → Contexto de negócio, *é objetivo para* | `Association` | — |
| Objeto de dados → Objeto de dados, *relaciona-se com* | `Association` | — |
| Contexto de negócio → Contexto de negócio, *sucede a* | `Triggering` | desenhada do destino para a origem |

Clique com o botão direito num conector e escolha **Reto** ou **Ortogonal**. O traçado mantém-se ao mover um nó e ao guardar e voltar a abrir o diagrama.

## O ficheiro Exchange {#exchange-file}

A barra de ferramentas oferece **Exportar como ficheiro Exchange** e **Importar um ficheiro Exchange**, além de **Exportar como SVG** para obter uma imagem.

- **Exportar** transfere o diagrama como ArchiMate Model Exchange File (`.xml`, formato 3.1).
- **Importar** substitui todo o conteúdo do diagrama aberto, após uma confirmação (**Substituir o diagrama?**). Os diagramas criados com outras ferramentas (como o Archi) podem ser lidos se seguirem o formato do The Open Group.
- O XML nativo de ArchiMate Exchange admite no máximo **10 MiB** (10 485 760 bytes UTF-8) para todas as vistas do ficheiro. A importação, a validação, a pré-visualização e a aplicação da sincronização têm o mesmo limite. São recusados ficheiros com declarações DOCTYPE ou de entidades.
- Os [diagramas DrawIO](diagrams.md) usam outro formato mesmo com a notação ArchiMate.

**O que não é mantido ao importar:**

- **Pastas** (a secção `organizations`): são descartadas e o editor avisa-o.
- **Notas, grupos e ligações simples** vindos de outras ferramentas: as etiquetas e os contentores sem um elemento por trás, e as ligações sem relação, são ignorados.
- **Tipos de propriedade diferentes de string**: cada definição de propriedade é lida como cadeia de texto.
- **Outros idiomas de um nome**: só se mantém um nome por elemento, relação e vista.
- Outras ferramentas podem ignorar as definições de texto por ocorrência, os nomes locais e as posições das etiquetas de relação do Turbo EA. O Turbo EA preserva-os nos seus próprios ficheiros Exchange.

## Verificar o modelo

O botão **Verificar o modelo** na barra de ferramentas envia o diagrama atual ao servidor, que o valida segundo as regras de troca do The Open Group e lista cada problema encontrado (no máximo 100). Cada mensagem tem um código; o símbolo `…` representa o nome ou o identificador em causa:

| Code | Mensagem |
|---|---|
| `too_large` | O modelo XML em UTF-8 ultrapassa os 10 MiB. |
| `xml_invalid` | O modelo não é um XML bem formado. |
| `dtd_forbidden` | As declarações DOCTYPE e de entidade não são permitidas. |
| `wrong_root` | O elemento raiz não é um modelo ArchiMate. |
| `missing_identifier` | Um elemento, uma relação ou um nó do diagrama não tem identificador. |
| `unknown_element_type` | Tipo de elemento desconhecido: … |
| `unknown_relationship_type` | Tipo de relação desconhecido: … |
| `unknown_access_type` | Tipo de acesso desconhecido em … |
| `duplicate_identifier` | Identificador duplicado: … |
| `dangling_source` | A relação … parte de algo que não existe. |
| `dangling_target` | A relação … termina em algo que não existe. |
| `relationship_not_allowed` | O ArchiMate não permite a relação …: nem entre estes dois elementos, nem de uma relação para si própria. |
| `dangling_element_ref` | O nó do diagrama … mostra um elemento que não existe. |
| `dangling_relationship_ref` | A ligação do diagrama … mostra uma relação que não existe. |
| `connection_endpoint_mismatch` | A ligação do diagrama … não une os nós da sua relação. |

A verificação de relações também recusa uma relação que aponte para outra relação, a menos que seja uma Association, Aggregation ou Composition. Se não houver nada a assinalar, a caixa de diálogo diz **Nenhum problema encontrado.**

## Atalhos de teclado

Prima **Atalhos de teclado** na barra de ferramentas para ver a lista. Clique primeiro na área de desenho para que tenha o foco.

| Ação | Atalho |
|------|--------|
| Anular | `Ctrl+Z` |
| Refazer | `Ctrl+Y` / `Ctrl+Shift+Z` |
| Copiar | `Ctrl+C` |
| Colar | `Ctrl+V` |
| Eliminar | `Delete` / `Backspace` |
| Mudar o nome | `F2` / `Enter` |
| Selecionar tudo | `Ctrl+A` |
| Aumentar | `Ctrl++` |
| Reduzir | `Ctrl+-` |
| Ajustar ao ecrã | `Ctrl+0` |

Na paleta, `Enter` ou `Space` numa entrada com foco larga esse elemento.

## Limites conhecidos {#known-limits}

- **Edita-se uma só vista por ficheiro.** Se um ficheiro importado tiver várias vistas, a primeira é editada e as outras são mantidas intactas ao guardar.
- **As relações entre relações** (uma Association, Aggregation ou Composition que aponta para outra relação) são lidas e escritas e o verificador aceita-as, mas não são desenhadas.
- **Desenhar uma relação exige o rato.** O teclado pode largar elementos, mas não ligá-los.
- **As colocações com o teclado empilham-se.** Cada elemento largado com `Enter` ou `Space` fica no centro da área visível, pelo que as colocações sucessivas se sobrepõem até as mover.
- **Ainda sem publicação.** Os diagramas ArchiMate não podem ser publicados nem incorporados; pode abri-los em **Diagramas**, no Architecture Studio ou num card associado.
- **As junções (junctions) não têm etiqueta.** Uma junção And ou Or é um simples ponto.
- Os administradores editam os [mapeamentos de tipos de relação](#mapping) no metamodelo. As pastas são descartadas na importação (veja [O ficheiro Exchange](#exchange-file)), e um objeto empresarial personalizado é guardado como nota simples (veja [Objetos empresariais](#enterprise-objects)).

---

ArchiMate® é uma marca registada do The Open Group. O Turbo EA desenha a notação ArchiMate e não é certificado pelo The Open Group.
