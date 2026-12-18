# Lista principal de projetos (PML)

Abra **Gestão de projetos → Lista de projetos** na navegação principal para acompanhar fichas de iniciativas, orçamentos, riscos, tarefas e prazos. Abre-se o espaço existente da Lista principal de projetos, com relatórios de estado, acompanhamento financeiro e vistas Gantt.

A página inicial tem dois separadores: **Custo de construção**, o primeiro e aquele em que abre, e **Portfólio**, o painel das iniciativas. Uma ligação para `/ppm` sem separador, ou com um separador desconhecido, abre o Custo de construção; o painel Portfólio está em `/ppm?tab=portfolio`.

!!! note
    O módulo PML pode ser habilitado ou desabilitado por um administrador nas [Configurações](../admin/settings.md). Quando desabilitado, a navegação e funcionalidades do PML ficam ocultas.

## Custo de construção {: #build-cost }

![Relatório PML de custo de implementação](../assets/img/pt/107_ppm_custo_implementacao.png)

**Custo de construção** mostra quanto custa o portfólio de iniciativas, repartido por Fornecedor, com o montante ERP registado. É o mesmo relatório da entrada **Custo de construção** do menu **Relatórios**, que o abre em `/reports/build-cost` (a entrada fica oculta quando o PML está desativado). O relatório **Custos de operação** do mesmo menu abrange apenas Aplicações e Componentes de TI; os dois não coincidem de propósito, porque o Custo de construção agrupa por iniciativa.

O relatório lista **apenas as iniciativas cujos custos pode ver**, e só as ativas: uma iniciativa arquivada não é contada. Cada iniciativa conta apenas as **suas próprias** linhas. Uma iniciativa pai não soma as iniciativas abaixo dela, e a página indica-o sob os cartões de totais. Cada total é a soma das iniciativas que o relatório lista. Se não vir os custos de nenhuma iniciativa, o relatório mostra *Não há iniciativas para reportar.* e nada diz sobre o acesso.

### Barra de ferramentas

- **Todos os cards** — restringe o relatório às iniciativas que escolher. As suas iniciativas filhas também são incluídas.
- **Time Travel** — o ano fiscal, com o atual selecionado inicialmente. Oferece os anos que têm linhas (ver [Anos fiscais](#build-cost-fiscal-years)).
- **Filtros** — os campos da Iniciativa e os cards relacionados, como no painel do Portfólio, com **Incluir sub-cards**. As etiquetas não são oferecidas. Os filtros são aplicados pelo servidor, pelo que um valor e a lista que o soma estão sempre em concordância.

Use a barra de título para imprimir o relatório ou guardá-lo como relatório guardado.

### Anos fiscais {: #build-cost-fiscal-years }

Cada linha pertence ao ano em que tem data: uma linha de orçamento ao seu ano fiscal, uma linha de custo e o seu montante ERP à sua data. Uma iniciativa conta no ano escolhido quando tem alguma linha nesse ano. Orçamento e custo nunca se misturam entre anos num mesmo valor. Os anos fiscais começam no mês definido nas [Definições](../admin/settings.md#fiscal-year-start).

- **Itens de custo sem data** não pertencem a nenhum ano. O seu total aparece numa nota: *Itens de custo sem data: …, fora de qualquer ano fiscal*.
- **O ano de previsão** (o ano fiscal atual + 1) também é oferecido. Custo e ERP mostram zero aí, e uma nota o indica.

### Restrição por Fornecedor

O filtro **Fornecedor** restringe as linhas, não apenas as iniciativas. Com um Fornecedor escolhido, o relatório mantém as iniciativas ligadas a ele e conta apenas as linhas desse Fornecedor, de modo que o total se lê como *quanto vai para este Fornecedor*. Cada item de custo tem um **Fornecedor efetivo**: o próprio ou, na sua falta, o da linha de orçamento, que é o Fornecedor pai.

- Uma linha de orçamento conta quando o seu Fornecedor é um dos Fornecedores escolhidos.
- Uma linha de custo e o seu montante ERP contam quando o Fornecedor da sua linha de orçamento, ou o seu Fornecedor efetivo, é um dos Fornecedores escolhidos.

Assim, com um Fornecedor **pai** escolhido, contam as suas linhas de orçamento, e também as linhas de custo desse Fornecedor e dos seus filhos. Com um Fornecedor **filho** escolhido, contam as linhas de custo desse Fornecedor, mas nenhuma linha de orçamento, porque o orçamento pertence ao Fornecedor pai. Nesse caso, uma nota na página assinala-o: o Fornecedor filho aparece sem orçamento, e Orçamento utilizado e Iniciativas acima do orçamento aparecem então sem orçamento. Um Fornecedor que não pode ler é apresentado como *Não especificado* e não corresponde a nada. Todos os outros filtros selecionam iniciativas e mantêm todas as suas linhas.

### Cartões de indicadores

| Cartão | Significado |
|------|---------|
| **Iniciativas** | O número de iniciativas no relatório |
| **Orçamento atribuído** | Linhas de orçamento do ano |
| **Custo total atribuído** | Custo real das linhas de custo |
| **ERP total** | Montantes ERP das linhas de custo datadas do ano |
| **Orçamento utilizado** | Custo ÷ orçamento, em percentagem. Com um orçamento de 0 mostra *n/d* |
| **Orçamento restante** | Orçamento − custo |
| **Iniciativas acima do orçamento** | Iniciativas cujo custo é superior ao seu orçamento. Com um orçamento de 0, uma iniciativa com qualquer custo conta como acima do orçamento |

Uma segunda linha fornece uma **estimativa de valor adquirido** para todo o portfólio: **CPI**, **EAC** e **Variância à conclusão**, com as mesmas fórmulas do separador **Orçamento e custos** de uma iniciativa. Cada cartão tem um **(i)** com a fórmula, um exemplo resolvido e o número de iniciativas excluídas. O CPI do portfólio é a soma do valor adquirido dividida pela soma dos custos, sobre as iniciativas que têm uma Conclusão (0 % incluído), um custo e um orçamento; o EAC e a variância à conclusão usam o orçamento dessas mesmas iniciativas. A linha abrange as iniciativas do relatório que têm pelo menos uma linha contada em qualquer ano, e usa totais acumulados, pelo que não segue o ano fiscal. Cada iniciativa conta apenas as suas próprias linhas, pelo que o CPI de um programa aqui pode diferir do que aparece na sua página. Sem nada para calcular, ou com um CPI de 0, um cartão mostra *n/d*.

### Gráficos

A vista **Gráficos** tem três gráficos. O subtítulo de cada gráfico indica a pergunta a que responde.

- **Para onde vai o custo, por Fornecedor pai** (anel) — o custo total, repartido pelo Fornecedor da linha de orçamento. Um custo sem Fornecedor, e um Fornecedor que não pode ler, vão para *Não especificado*, de modo que as fatias somam o custo total.
- **Que Fornecedores recebem o dinheiro** (barras, ordenadas) — o custo total que cada Fornecedor efetivo recebe. São mostrados os seis maiores Fornecedores, e os restantes são agrupados como *Outros*.
- **Orçamento, custo e ERP por iniciativa** (barras, largura total) — as dez iniciativas com maior custo, com os seus montantes de orçamento, custo e ERP lado a lado.

Clique numa entrada da legenda de um gráfico para ocultar ou mostrar a sua série; os totais seguem as séries visíveis.

Clique numa fatia de um anel, numa barra do gráfico de Fornecedores ou numa barra do gráfico de iniciativas para restringir a [lista de iniciativas](#build-cost-list) abaixo às iniciativas por detrás.

**Notas de crédito.** O custo real de uma linha de custo pode ser negativo. Os cartões e as barras usam os montantes líquidos. Um anel omite cada fatia cujo líquido é zero ou inferior, e uma nota por baixo lista essas fatias com os seus montantes.

### Vista radar {: #build-cost-radar }

Ao lado de **Gráficos**, a **Vista radar** mostra o mesmo relatório como dois radares, um por cima do outro. **Tabela** abre a [vista Tabela](#build-cost-table). Cada eixo é um valor do campo que escolher, e o anel exterior é a escala.

![Vista radar do custo de implementação](../assets/img/pt/108_ppm_custo_implementacao_radar.png)

**Para onde vai o dinheiro** (o primeiro radar) compara os eixos pela medida que escolher:

- **Eixos radiais** — os eixos. Escolha um campo da Iniciativa com valores únicos, **Fornecedor** ou **Organização**.
- **Medida** — o número de iniciativas, o montante de **Orçamento**, de **Custo** ou de **ERP**.
- **Séries** — os polígonos coloridos. Escolha **Categoria** ou um campo de seleção, ou um campo calculado de texto, das linhas de orçamento e de custo. Cada série é empilhada no seu eixo. Clique numa entrada da legenda para a ocultar ou mostrar; os eixos seguem as séries visíveis.
- **Escala** — **Total** (a medida somada em todos os eixos) ou **Subtotal** (o eixo maior).

**Como está distribuído** (o segundo radar) usa a mesma medida e os mesmos polígonos empilhados, com as suas próprias séries:

- **Eixos radiais** e **Medida** — partilhados com o primeiro radar: alterar um dos dois em qualquer dos radares altera-os nos dois.
- **Séries** — os polígonos coloridos. Escolha um dos campos oferecidos para os eixos (a mesma lista de Eixos radiais).
- **Escala** — a sua própria, **Total** ou **Subtotal**.

Clique num nome de eixo, num polígono ou numa barra de um radar para restringir a [lista de iniciativas](#build-cost-list) abaixo às iniciativas por detrás.

Sob cada radar, **Mín.** e **Máx.** indicam o eixo mais baixo e o mais alto com o seu valor, e a **dispersão** é o máximo dividido pelo mínimo. Só são lidos os eixos acima de zero; os eixos em zero ou abaixo são listados sob o radar. Quando nenhum eixo está acima de zero, a dispersão mostra *n/d*.

**Regras de contagem**

- Os eixos **Fornecedor** usam o Fornecedor de cada linha, como na restrição por Fornecedor acima: uma linha de orçamento conta no seu próprio Fornecedor, e uma linha de custo e o seu montante ERP no seu Fornecedor efetivo. Nada é contado duas vezes, pelo que os eixos somam a medida.
- Os eixos **Organização** colocam cada iniciativa sob uma só Organização, a primeira a que está ligada.
- **Número de iniciativas** conta uma iniciativa uma vez em cada série em que tem uma linha. Uma iniciativa com linhas em duas séries conta em ambas, pelo que o total empilhado pode ser superior ao número de iniciativas.
- Uma linha de custo toma os valores da sua linha de orçamento, e o seu montante ERP toma os valores da sua linha de custo. Uma série por item de custo coloca as linhas de orçamento em *Não especificado*.

Se houver menos de três eixos, não é possível desenhar um radar, pelo que barras agrupadas o substituem, com a mesma legenda e os mesmos Mín. e Máx.

A vista e os seletores dos dois radares são guardados com o relatório, pelo que um relatório guardado reabre na mesma vista. Um campo que já não existe volta ao valor predefinido. A seleção da legenda não é guardada.

### Lista de iniciativas {: #build-cost-list }

Sob os gráficos e os radares, uma lista mostra as iniciativas do relatório com o seu **Orçamento**, o seu **Custo** e o seu **ERP** do ano, e as suas datas. O nome liga ao card. Clique num elemento de um gráfico ou de um radar para filtrar a lista: um chip indica a seleção, e o seu **×** a limpa. Clique novamente no mesmo elemento, ou mude de vista, para também a limpar. A seleção não é guardada com o relatório.

### Vista Tabela {: #build-cost-table }

**Tabela** lista as iniciativas do relatório, uma por linha, com **Nome**, **ID** e todos os campos do tipo de card Iniciativa, pela ordem da página do card. Os campos de custo só aparecem se puder ver os custos. A tabela desloca-se lateralmente. A vista é guardada com o relatório, e **Repor** volta aos Gráficos.

!!! tip
    O plano de um projeto (pacotes de trabalho, marcos, tarefas e dependências, com as suas referências externas), os relatórios de status, os riscos e os comentários de tarefas também podem ser lidos e mantidos a partir de um assistente de IA por meio do [servidor MCP](../admin/mcp.md#available-capabilities), com as mesmas permissões `ppm.view` / `ppm.manage`. Cada alteração é primeiro pré-visualizada; pacotes de trabalho, tarefas, relatórios e riscos só são excluídos aqui.

## Painel do Portfólio

![Painel do Portfólio PML](../assets/img/pt/40_ppm_portfolio.png)

O separador **Portfólio** (`/ppm?tab=portfolio`) é o painel principal do PML. Oferece:

- **Barra de KPIs** — O número de iniciativas, o orçamento total delas (quando os custos lhe são mostrados) e quantas estão No caminho, Em risco e Fora do caminho no cronograma. Os valores acompanham o portfólio: a pesquisa, o subtipo escolhido e a secção **Filtros** restringem-nos às iniciativas que você está consultando
- O portefólio interno mostra **Plano** e **Real** na mesma escala trimestral. Uma única data aparece como marcador. As datas exatas são visíveis de acordo com as permissões. O portefólio público mostra o plano.
- **Coluna Datas** — Ao lado de cada iniciativa, uma linha **Plano** com os seus trimestres e uma linha **Real** com as datas reais de início e de fim, cada uma precedida por um ponto na cor da sua barra do Gantt. A linha **Real** aparece apenas quando a iniciativa tem datas reais e estas lhe são mostradas. A coluna **GP** fica à direita, antes de **Relatório**.

### Agrupamento e filtragem

Use a barra de ferramentas para:

- **Agrupar por** qualquer tipo de card relacionado (ex., Organização, Plataforma). Uma iniciativa relacionada a vários cards desse tipo — por exemplo, duas Aplicações — é listada em cada um dos respetivos grupos e conta nos totais de cada grupo; a barra de KPIs continua a contá-la apenas uma vez
- **Agrupar por** um subtipo de iniciativa (ex., Programa), listado numa segunda secção do mesmo menu, para ver cada programa com todas as iniciativas abaixo dele (veja abaixo)
- **Filtrar por subtipo** (Ideia, Programa, Projeto, Épico)
- **Pesquisar** por nome de iniciativa
- **Mostrar hierarquia** para aninhar as iniciativas de cada grupo sob a iniciativa pai (veja abaixo)
- **Subagrupar por subtipo** para dividir cada grupo por subtipo (veja abaixo)

Estas definições são mantidas na URL, então atualizar a página preserva a sua visualização atual, e um link que você partilhar abre o mesmo portfólio. O portfólio também memoriza no seu navegador a pesquisa, o agrupamento, o subtipo, as definições de hierarquia e os filtros, e restaura-os quando você volta — a partir do menu PML, ou com a seta de voltar depois de abrir uma iniciativa. Um link que traz definições próprias abre com essas, e elas passam a ser as memorizadas. O ícone **Redefinir padrões** na barra de título repõe o portfólio nas suas predefinições.

#### A secção Filtros

Abaixo da barra de ferramentas fica uma secção **Filtros**, recolhida na primeira vez que você abre o portfólio para que este continue à vista e, depois, tal como a deixou da última vez; enquanto está recolhida, um chip no cabeçalho indica quantos filtros estão ativos. Expanda-a para restringir o portfólio, com os mesmos filtros dos relatórios:

- **Cards relacionados** — mantém as iniciativas ligadas aos cards que você escolher, por exemplo uma Organização ou uma Aplicação. **Incluir subcartões** mantém também as iniciativas ligadas aos cards situados abaixo de um card escolhido na hierarquia dele
- **Etiquetas** — mantém as iniciativas que têm as etiquetas que você escolher
- **Campos** — mantém as iniciativas cujos próprios campos (os atributos do tipo Iniciativa) correspondem aos valores que você escolher Os campos de uma seção que um administrador marcou como **Oculto dos filtros** não são mostrados, mas o chip **Adicionar filtro** no fim da linha lista-os, com pesquisa por nome de campo ou de seção; um campo adicionado tem um botão **×** que o remove com os seus valores. **Adicionar filtro** oferece também campos de texto, número e data — um código que contém algum texto, um orçamento entre dois montantes, um intervalo de datas — e campos de custo para quem pode ver custos (ver [Adicionar campos para filtrar](reports.md#add-filter))
- **Partes interessadas** — mantém as iniciativas em que um papel de parte interessada é ocupado por uma das pessoas que você escolher (uma seleção por papel; **(vazio)** mantém as iniciativas em que ninguém ocupa o papel). Só é mostrado a quem pode ver quem está atribuído a um cartão e lê as atribuições de hoje (consulte [Filtrar por partes interessadas](reports.md#stakeholder-filter)). Um link do portfólio com um filtro de partes interessadas mostra todas as iniciativas a um leitor sem essa permissão: o filtro é ignorado para ele

Os filtros ativos são mantidos na URL e memorizados com o resto do portfólio, de modo que um link que você partilhar abre o mesmo portfólio, e são listados na linha de parâmetros de uma impressão ou exportação. Os campos que adicionou viajam no link e também são memorizados. **Limpar tudo** esvazia os valores da secção Filtros, mantém os campos adicionados e deixa o resto da barra de ferramentas como está; **Redefinir padrões** também remove os campos adicionados.

#### Mostrar a hierarquia de iniciativas

Quando algumas iniciativas do portfólio têm uma iniciativa pai que também está no portfólio, a barra de ferramentas oferece **Mostrar hierarquia**. Ao ativá-la, cada grupo lista suas iniciativas como uma árvore: uma iniciativa filha aparece recuada sob a iniciativa pai, a seta antes do nome de uma iniciativa pai recolhe ou expande sua subárvore, e cada linha mostra seu subtipo, para que o papel de cada nível (por exemplo Programa → Projeto → Épico) continue visível. **Profundidade de exibição** limita a árvore aos seus primeiros níveis (*Nível 1*, *Nível 2*, … ou *Todos os níveis*).

O agrupamento continua sendo o principal: a hierarquia é montada **dentro de cada grupo**, então uma iniciativa cuja iniciativa pai pertence a outro grupo aparece como linha de primeiro nível do seu próprio grupo. Os filtros são aplicados primeiro e a árvore mostra o que resta: quando a pesquisa ou o filtro de subtipo deixam uma iniciativa pai de fora, as filhas dela sobem para o primeiro nível, em vez de a iniciativa pai ser mantida como contexto.

![Portfólio PML com a hierarquia exibida](../assets/img/pt/101_ppm_portfolio_hierarquia.png)

#### Subagrupar por subtipo

**Subagrupar por subtipo** divide cada grupo em um subgrupo por subtipo, na ordem em que os subtipos estão definidos no tipo Iniciativa, com as iniciativas sem subtipo por último. Cada subgrupo tem seu próprio cabeçalho, pode ser recolhido separadamente e tem sua própria linha de totais; os totais do grupo continuam abrangendo todas as suas iniciativas. A chave fica indisponível enquanto a hierarquia é exibida, porque a árvore já abrange todos os subtipos.

#### Agrupar por um subtipo de iniciativa

O menu **Agrupar por** tem duas secções: **Tipos de cartão relacionados** e **Subtipos de iniciativa**, os subtipos definidos no tipo Iniciativa. Ao escolher um subtipo — por exemplo **Programa** — o painel mostra um grupo por cada iniciativa do tipo Programa. O programa dá nome ao seu grupo e é **apenas o seu cabeçalho, nunca uma linha**; o grupo contém **todas as iniciativas abaixo dele, em qualquer profundidade** e de qualquer subtipo, pelo que um programa aninhado sob outro programa é uma linha no grupo do programa mais acima.

A linha final do grupo substitui a linha de totais: leva o nome do subtipo e mostra o orçamento, o realizado e as datas **próprios** do programa ou, quando não os tem, os valores **derivados** das iniciativas abaixo dele, desenhados com contorno, tracejado e em itálico como descrito em *Consolidar valores nas iniciativas pai*. As iniciativas sem nenhum programa acima delas aparecem em **Sem grupo**. Uma iniciativa intermédia que não pode ver, que está arquivada ou que um portal não publica **quebra a cadeia**: o que está abaixo dela deixa de ser agrupado sob o programa acima. **Mostrar hierarquia** só aparece quando algo está aninhado abaixo dos filhos diretos de um programa, e o filtro de subtipo não oferece o subtipo de agrupamento, porque as suas iniciativas são cabeçalhos e não linhas.

#### Consolidar valores nas iniciativas pai

Cada iniciativa mostra os próprios valores sempre que os tiver: as barras de CapEx e OpEx de uma iniciativa pai cobrem as linhas de orçamento e de custo registradas nela, e a barra de Gantt as próprias datas de início e término. Uma iniciativa pai **sem linhas de orçamento próprias** mostra, em vez disso, o orçamento das iniciativas abaixo dela, e uma **sem linhas de custo próprias** o realizado delas; em ambos os casos a barra é desenhada **contornada** com valores em itálico, e a dica de ferramenta indica qual metade vem de baixo. Uma iniciativa pai **sem data de início nem de término** abrange do início mais cedo ao término mais tardio abaixo dela, desenhada como uma barra **tracejada** com trimestres em itálico. Uma dica de ferramenta informa, em cada caso, quantas iniciativas estão incluídas. As três regras são independentes — um programa que detém o orçamento enquanto os projetos registram o gasto mostra o próprio orçamento diante do realizado deles, e um programa pode ter datas próprias e ainda assim mostrar os custos dos projetos — e basta registrar uma linha de orçamento, uma linha de custo ou uma data na iniciativa pai para que essa parte volte aos valores próprios. Só contam as iniciativas que você pode ver e, em um portal, as que o portal publica. Os totais de grupo e a barra de KPIs continuam somando apenas as linhas registradas, de modo que cada valor é contado uma única vez.

Os valores derivados existem apenas no quadro de PML e nas abas **Visão geral** e **Orçamento e custos** da própria iniciativa. Para levar um total consolidado ao inventário, aos relatórios ou a um portal, defina um campo calculado que some o orçamento próprio de cada nível aos totais das filhas — veja [Consolidar valores de PML ao longo da hierarquia de iniciativas](../admin/calculations.md#rolling-ppm-figures-up-the-initiative-hierarchy). Uma alteração de PML em uma filha executa novamente os cálculos de todas as iniciativas acima dela, de modo que o total da iniciativa pai é atualizado na hora.

### Impressão e exportação

O portfólio oferece as mesmas ações na barra de título que os relatórios:

- **Imprimir / Salvar como PDF** — o ícone de impressora imprime o portfólio como ele aparece na tela. A barra de abas, a barra de filtros e os balões exibidos ao passar o mouse são ocultados, o agrupamento, o subtipo e a busca ativos e os filtros da secção Filtros são impressos como uma linha compacta de parâmetros, e a grade de cronograma deixa de ser cortada, para que todas as colunas caibam na página. Quando a hierarquia ou o subagrupamento estão ativados, a linha de parâmetros também os indica, com a profundidade de exibição.
- **Exportar para PowerPoint (.pptx)** — pelo menu **⋮**. O primeiro slide traz o título, o carimbo de data/hora de geração e os filtros ativos junto com o portfólio em qualidade de apresentação; portfólios longos continuam em outros slides, divididos apenas entre iniciativas — nunca no meio de uma linha, de um cabeçalho de grupo ou de uma linha de totais.
- **Exportar para Excel (.xlsx)** — também pelo menu **⋮**. Uma linha por iniciativa com seu grupo, subtipo, gerente de projeto, datas de início e término, os três indicadores de saúde, CapEx/OpEx planejado e realizado, e a data do último relatório de status. As linhas seguem a ordem da tela; enquanto a hierarquia é exibida, uma coluna **Pai** indica a iniciativa pai de cada iniciativa. Três colunas, **Origem do orçamento**, **Origem dos custos** e **Origem das datas**, indicam se o orçamento, o realizado e as datas de uma linha são os próprios ou o total das iniciativas abaixo dela. Quando o painel está agrupado por um subtipo de iniciativa, a iniciativa que agrupa é a **primeira linha do seu grupo**, com os valores que a sua linha final mostra.

## Visão Detalhada da Iniciativa

**Início real** e **Fim real** são campos incorporados no cartão da iniciativa. Os valores podem ser editados ou limpos. Os administradores podem alterar os nomes e a posição no metamodelo. As definições estão protegidas contra eliminação.

Clique em qualquer iniciativa para abrir sua página de detalhes com sete abas:

### Aba Visão Geral

![Aba Visão Geral PML](../assets/img/pt/41_ppm_visao_geral.png)

A visão geral mostra um resumo da saúde e finanças da iniciativa, numa coluna por esta ordem:

- **Descrição** — Mostrada quando a iniciativa tem uma
- **Linha do tempo** — Datas planeadas e reais e duas faixas na mesma escala trimestral, com o anel de **Conclusão** junto às datas
- **Resumo de saúde** — A data do relatório, os indicadores de prazo, custo e escopo e três textos (resumo, realizações, próximos passos) do último relatório de estado, conforme as permissões de visibilidade. **Gerir** abre o editor de relatórios de estado para um novo relatório
- **Gestão de riscos** — Os riscos ativos (abertos e em mitigação): mosaicos, um anel por faixa de pontuação cuja legenda se clica para ocultar ou mostrar uma faixa, um gráfico por estado e um mapa de calor compacto. **Gerir** abre a janela **Gerir** no separador **Riscos**
- **Finanças** — Orçamento vs. custo para o total, CapEx e OpEx, com a variância (custo menos orçamento: verde abaixo do orçamento, âmbar acima); mostradas aos leitores que podem ver custos

Os botões **Gerir** exigem a permissão de gestão PML e direitos de edição no card. A seta de voltar da página, no cabeçalho e num telemóvel, regressa ao separador **Portfólio**.

- **Valores vindos de baixo** — Quando a iniciativa não tem linhas de orçamento próprias, o orçamento total, as barras de orçamento e a variação mostram, em vez disso, o orçamento das iniciativas abaixo dela: em itálico, marcados com uma seta ↳, com a faixa do orçamento contornada e uma dica de ferramenta que indica quantas iniciativas abrangem. Quando não tem linhas de custo próprias, o realizado vem de baixo da mesma forma, com as barras de gasto contornadas. Os dois lados são decididos separadamente, e registrar uma primeira linha própria faz esse lado voltar aos valores próprios da iniciativa.
- **Abaixo desta iniciativa** — Quando a iniciativa tem iniciativas abaixo dela, uma linha sob as barras de orçamento indica quantas são, o orçamento e o gasto real somados e o período coberto pelas datas delas. Ela aparece ao lado dos valores próprios da iniciativa e nunca é somada a eles. Quando o orçamento e o realizado já vêm ambos de baixo, a linha mantém apenas a quantidade e o período das datas.

### Aba Relatórios de Status

![Relatórios de Status PML](../assets/img/pt/42_ppm_relatorios_estado.png)

Relatórios de status mensais acompanham a saúde do projeto ao longo do tempo. Cada relatório inclui:

| Campo | Descrição |
|-------|-----------|
| **Data do relatório** | A data do período de reporte |
| **Saúde do cronograma** | No Caminho, Em Risco ou Fora do Caminho |
| **Saúde dos custos** | No Caminho, Em Risco ou Fora do Caminho |
| **Saúde do escopo** | No Caminho, Em Risco ou Fora do Caminho |
| **Resumo** | Resumo executivo do status atual |
| **Realizações** | O que foi alcançado neste período |
| **Próximos passos** | Atividades planejadas para o próximo período |

Cada um dos três textos é limitado a 250 caracteres. O editor mostra um contador e recusa mais.

### Aba Orçamento e Custos

![Orçamento e Custos PML](../assets/img/pt/43_ppm_orcamento_custos.png)

O **Orçamento planeado** apresenta cada linha com as colunas **Ano fiscal**, **Categoria** (CapEx ou OpEx) e **Fornecedor**. As tabelas deslocam-se lateralmente quando são mais largas do que a página. Expanda uma linha para ver os **Itens de custo** e um item para ver a **Faturação efetiva**. O início do exercício segue as [definições](../admin/settings.md#fiscal-year-start).

Introduza os montantes de orçamento, custos, ERP e faturas sem IVA. Um item de custo tem um montante Planeado, um Real e um ERP, cada um na sua coluna. A faturação efetiva regista faturas já emitidas.

- As tabelas de orçamento, itens de custo e faturas oferecem apenas criar, editar e eliminar.
- Adicione um item de custo a partir da respetiva linha do orçamento. As linhas antigas sem orçamento estão listadas em **Custos sem orçamento**.
- Registe a data, referência e montante da fatura. Se uma fatura cobrir vários itens, registe a respetiva parcela em cada um.
- O item mostra o custo real, o montante faturado e o saldo a faturar. O saldo é o custo real menos o montante faturado e pode ser negativo. O orçamento soma os itens associados com subtotais por exercício e categoria.
- O orçamento, os custos reais e os gráficos usam os montantes registados no orçamento e nos itens de custo. Registar uma fatura altera apenas a faturação.

Se configurado, o fornecedor da linha do orçamento aparece na coluna **Fornecedor** e é herdado pelo item de custo, que pode escolher um fornecedor filho direto autorizado. O campo não é repetido entre os campos adicionais. Consulte [Configurar orçamento e custos](../admin/settings.md#pml-budget-costs) sobre os campos adicionais e calculados.

Quando a iniciativa não tem orçamento ou custos próprios, o valor correspondente pode vir de iniciativas descendentes visíveis. Os dois lados são independentes, e as linhas derivadas mostram um traço para custos relacionados e faturação. Os totais atualizam `costBudget`, `costActual` e `costErp` (**Custo ERP**) no cartão. Se existirem itens de custo PML, os campos são de leitura apenas.

#### Totais

Uma faixa no topo da aba resume o dinheiro da iniciativa ao longo de toda a sua vida:

- **Orçamento total** e **Custo total** — os montantes registados em Orçamento planeado e Itens de custo. Clique em **Orçamento total** para ver orçamento, custo e variância divididos por **CapEx** e **OpEx**.
- **Variância** — custo menos orçamento, com a sua percentagem do orçamento. Fica verde enquanto o custo estiver abaixo do orçamento e âmbar acima dele. A Visão geral e o Relatório da iniciativa mostram o mesmo valor.
- **Total faturado** e **Por faturar** — o que foi faturado e o custo ainda não faturado, cada um como percentagem do Custo total. Contam todos os itens de custo, incluindo os custos sem orçamento, pelo que podem ser superiores ao rodapé de Orçamento planeado.

Uma segunda linha apresenta uma **estimativa de valor adquirido**, construída a partir da Conclusão da iniciativa (os seus pacotes de trabalho) e dos totais acima. Cada mosaico tem um **(i)** com a fórmula e um exemplo resolvido com os valores da própria iniciativa:

- **EV** (valor adquirido) = Conclusão × Orçamento
- **CPI** (desempenho de custo) = EV ÷ Custo. Abaixo de 1, a despesa está à frente do trabalho realizado; acima de 1, está atrás.
- **EAC** (estimativa até à conclusão) = Orçamento ÷ CPI
- **Variância até à conclusão** = EAC − Orçamento. Positivo significa um excesso previsto (âmbar), negativo uma poupança prevista (verde). Tem o mesmo sinal da Variância; a gestão clássica do valor adquirido escreve-a ao contrário.

São estimativas: a Conclusão não é um valor contabilístico e usam totais de toda a vida do projeto, pelo que não seguem o ano fiscal. Sem pacotes de trabalho, sem custo ou sem orçamento, os mosaicos mostram **n/d**.

#### Custo por Fornecedor

Abaixo da faixa, três gráficos mostram para onde vai o dinheiro:

- **Para onde vai o custo, por Fornecedor pai** — uma rosca com o Custo total por Fornecedor da linha orçamental. Os seis maiores têm a sua própria fatia; o resto é agrupado como **Outros**; o centro mostra o total das fatias visíveis.
- **Que Fornecedores recebem o dinheiro** — barras do Custo total pelo Fornecedor de cada item de custo (o Fornecedor filho, quando um é selecionado), com a cor do seu Fornecedor pai na rosca. Os dez maiores têm barra própria.
- **Faturamos à medida que gastamos?** — uma barra **Custo** e uma barra **Faturado**, cada uma empilhada por Fornecedor, face a uma linha tracejada no Orçamento total. Uma fatura conta para o Fornecedor do seu item de custo.

Clique numa entrada da legenda para ocultar ou mostrar esse Fornecedor; os totais acompanham o que está visível. Um custo sem Fornecedor é mostrado como **Não especificado**, e um Fornecedor que não pode ver como **Fornecedor não visível**, sem o nome, para que os gráficos continuem a somar o Custo total. Um Fornecedor cujo custo líquido é zero ou negativo (por exemplo, após uma nota de crédito) é listado sob o gráfico em vez de desenhado. Quando não está configurado nenhum Fornecedor para os orçamentos, os dois primeiros gráficos são substituídos por uma nota.

Quando a iniciativa não tem itens de custo próprios e o seu custo vem das iniciativas subordinadas, o Total faturado e os três gráficos usam também as suas faturas e Fornecedores.

A faixa e os gráficos aparecem também no popup **Gerir** que a página do card abre nos custos.

### Aba Gestão de Riscos

![Gestão de Riscos PML](../assets/img/pt/44_ppm_gestao_riscos.png)

O registo de riscos acompanha os riscos da iniciativa. Cada risco tem:

| Campo | Descrição |
|-------|-----------|
| **Título** | Breve descrição do risco |
| **Descrição** | O risco por extenso |
| **Probabilidade** | Pontuação de probabilidade (1–5) |
| **Impacto** | Pontuação de impacto (1–5) |
| **Pontuação de risco** | Calculada automaticamente como probabilidade × impacto |
| **Status** | Aberto, Mitigando, Mitigado, Fechado ou Aceito |
| **Mitigação** | Ações de mitigação planejadas |
| **Responsável** | Usuário responsável pelo gerenciamento do risco |

Uma faixa de resumo acima da grelha conta o **Total de riscos**, os que estão em estado **Aberto** e os **Riscos elevados**.

#### A grelha de riscos

Os riscos são listados numa grelha construída como o [Inventário](inventory.md) e o [Registo de riscos](risks.md#grelha-do-registo). O texto nunca é cortado: cada linha mostra o título do risco a negrito com a sua **descrição completa** por baixo, e a **mitigação completa**, que ocupam tantas linhas quantas forem necessárias. Os endereços web na descrição e na mitigação são clicáveis.

| Coluna | Mostra |
|--------|--------|
| **Risco** | O título, com a descrição por baixo |
| **Pontuação de risco** | A pontuação como chip colorido, com *probabilidade × impacto* ao lado (por exemplo **20** *4 × 5*) |
| **Estado** | O chip do estado |
| **Responsável** | O responsável pelo risco, ou um traço |
| **Mitigação** | A mitigação planeada, ou um traço |
| *(botões)* | **Editar** e **Excluir** |

**Probabilidade** e **Impacto** também estão disponíveis como colunas separadas; estão ocultas por predefinição — ative-as no separador **Colunas** do painel de filtros.

- **Ordenar** — clique no cabeçalho de uma coluna. Até escolher uma ordenação própria, a pontuação mais alta aparece primeiro.
- **Filtrar uma coluna** — use os filtros dos cabeçalhos, como nas outras grelhas.
- **Fixar uma coluna** — clique no pino do respetivo cabeçalho para a manter na margem esquerda enquanto desloca a tabela lateralmente; clique novamente para a libertar.
- **Reordenar colunas** — arraste o cabeçalho de uma coluna.
- **Redimensionar uma coluna** — arraste o limite direito de um cabeçalho ou faça duplo clique nele para ajustar ao conteúdo; **Redefinir** → **Repor larguras** no separador **Colunas** devolve todas as colunas à largura predefinida. Uma célula cujo texto está cortado mostra-o por inteiro ao passar o cursor; as colunas **Risco**, **Responsável** e **Mitigação** quebram o texto em várias linhas.
- **Menu da célula** — clique com o botão direito numa célula (toque prolongado num dispositivo tátil) para o mesmo menu de célula das outras grelhas.

#### Painel de filtros

O painel à esquerda tem dois separadores:

- **Filtros**
    - **Pesquisar** — procura no título, na descrição, na mitigação e no responsável.
    - **Estado** — assinale um ou mais chips de estado.
    - **Pontuação de risco** — as faixas de pontuação **Alto** (15 ou mais), **Médio** (de 6 a 14) e **Baixo** (abaixo de 6).
    - **Responsável** — os responsáveis presentes na lista, mais **Sem responsável**.
    - **Limpar todos os filtros** repõe todos os filtros de uma só vez.
- **Colunas** — a lista **Ordem das colunas** (arraste uma linha para mover uma coluna, use o seu pino para a fixar, **Repor ordem** para restaurar a ordem predefinida) e a lista **Colunas visíveis** para mostrar ou ocultar colunas, com **Selecionar tudo** para mostrar todas as colunas. A coluna Risco e os botões são sempre mostrados. Quando as colunas visíveis diferem das predefinidas, **Redefinir** volta a elas: todas as colunas exceto Probabilidade e Impacto.

O painel recolhe-se numa barra estreita, que mostra quantos filtros estão ativos, e a sua margem pode ser arrastada para o redimensionar. Num telemóvel o painel é uma gaveta, aberta com o botão de filtros na barra de ferramentas.

#### Barra de ferramentas

A barra de ferramentas mostra quantos riscos estão listados e oferece:

- **Agrupar por** — agrupa as linhas por **Estado**, **Responsável** ou **Faixa de pontuação**.
- **Exportar** — transfere os riscos atualmente mostrados como `.xlsx` (ver abaixo).
- **Importar** — carrega riscos a partir de um `.xlsx` (ver abaixo).
- **Adicionar risco** — abre a caixa de diálogo para registar um novo risco.

A ordenação, as colunas fixadas, a ordem das colunas, a largura das colunas, as colunas visíveis, a largura do painel e o agrupamento são memorizados no seu navegador.

#### Exportar riscos para Excel

**Exportar** transfere os riscos que a grelha mostra nesse momento — após os filtros do painel, pela ordem da grelha — como `.xlsx` com uma linha por risco e as colunas **ID do risco**, **Título do risco**, **Descrição**, **Probabilidade**, **Impacto**, **Pontuação de risco**, **Estado**, **Responsável** e **Mitigação**. O ficheiro é também um ficheiro de importação válido: exporte, edite no Excel e importe-o novamente.

#### Importar riscos a partir do Excel {: #importing-risks }

**Importar** carrega um `.xlsx` para adicionar ou atualizar os riscos da iniciativa. **Descarregar modelo** na caixa de diálogo fornece um livro com os cabeçalhos corretos e uma linha de exemplo.

- Uma linha com um **ID do risco** proveniente de uma exportação **atualiza** esse risco, e apenas os campos que mudaram.
- Uma linha **sem ID do risco** **cria** um novo risco.
- Um ID do risco que a iniciativa não tem, ou um usado duas vezes no ficheiro, **rejeita** a linha.
- Os riscos ausentes do ficheiro ficam como estão: **a importação nunca elimina**.

Antes de algo ser escrito, uma pré-visualização lista cada linha como **Novo**, **Atualização** (com os campos que mudam), **Sem alterações** ou **Rejeitado** (com o motivo), e conta os avisos. As linhas rejeitadas são ignoradas; o botão importa as restantes alterações. Um resultado mostra depois quantos riscos foram criados, atualizados e falharam.

| Coluna | Regra |
|--------|-------|
| **Título do risco** | Obrigatório |
| **Probabilidade**, **Impacto** | Um número inteiro de 1 a 5. Vazio significa 3 numa linha nova e deixa o valor inalterado numa atualização |
| **Estado** | Aberto, Em mitigação, Mitigado, Fechado ou Aceito. Vazio significa Aberto numa linha nova e deixa o estado inalterado numa atualização |
| **Responsável** | Associado por e-mail e depois por nome. Um responsável que não corresponde a ninguém, ou a várias pessoas, gera um aviso: a linha é importada na mesma e o responsável fica inalterado |
| **Descrição**, **Mitigação**, **Responsável** | Uma célula vazia limpa o campo numa atualização |
| **Pontuação de risco**, qualquer outra coluna | Ignorada — a pontuação é sempre calculada |

As colunas são reconhecidas pelo seu cabeçalho no seu idioma ou em inglês. Uma coluna que o ficheiro omite fica inalterada em todos os riscos que atualiza.

### Aba Tarefas

![Quadro de Tarefas PML](../assets/img/pt/45_ppm_quadro_tarefas.png)

O gerenciador de tarefas suporta as visualizações **quadro Kanban** e **lista** com quatro colunas de status:

- **A fazer** — Tarefas ainda não iniciadas
- **Em progresso** — Tarefas sendo trabalhadas atualmente
- **Concluído** — Tarefas concluídas
- **Bloqueado** — Tarefas que não podem prosseguir

As tarefas podem ser filtradas e agrupadas por item da Estrutura Analítica do Projeto (EAP/WBS). Quando agrupadas, cada pacote de trabalho aparece como um grupo — inclusive um que ainda não contém tarefas, que mostra uma dica e um botão **Adicionar tarefa** que abre o diálogo de tarefa com esse pacote pré-selecionado. Os marcos aparecem apenas quando contêm uma tarefa. Arraste e solte cards entre as colunas para atualizar o status. Cada tarefa suporta:

- Uma descrição, cujo campo na caixa de diálogo da tarefa cresce enquanto você digita — até 16 linhas, depois rola
- Níveis de prioridade (Crítica, Alta, Média, Baixa)
- Responsável (com notificação na atribuição)
- Datas de início e de vencimento
- Tags para categorização
- Comentários para discussão
- Uma **referência externa** (veja abaixo)

#### Referência externa {: #external-reference }

As equipas costumam manter aqui a estrutura do projeto e a execução detalhada noutra ferramenta — Jira, Microsoft Planner, Azure DevOps ou semelhante. Uma tarefa ou um pacote de trabalho pode apontar para o item que o acompanha lá: no seu diálogo, preencha **Ligação externa** com o endereço web do item (tem de começar por `http://` ou `https://`) e, opcionalmente, **Nome de apresentação** com uma etiqueta curta como `PROJ-123`. Um nome de apresentação requer uma ligação; para remover a referência, limpe ambos os campos (limpar apenas a ligação também apaga o nome). Enquanto a ligação for válida, o botão no fim do campo abre-a num novo separador.

A referência é mostrada como uma ligação que abre num novo separador: no cartão de uma tarefa no quadro e na coluna **Referência** do [diagrama de Gantt](#gantt-tab) — o nome de apresentação, quando existe, ou um ícone de ligação (passe o rato para ver o endereço). Clicar abre o item sem abrir a tarefa.

É apenas uma ligação: o Turbo EA não se liga à outra ferramenta, não lê nem atualiza o item e não cria nada lá. Não faz parte do [relatório da iniciativa](#initiative-report) impresso e não é publicada num portal web. É diferente da extensão [Jira Todo Sync](../extensions/jira-todos.md), que espelha tarefas pendentes no Jira.

Os filtros de exibição (modo de visualização, filtro WBS, alternância de agrupamento) são mantidos na URL entre atualizações de página.

### Aba Gantt {: #gantt-tab }

![Diagrama de Gantt PML](../assets/img/pt/46_ppm_gantt.png)

O diagrama de Gantt visualiza o cronograma do projeto com:

- **Pacotes de trabalho (WBS)** — Itens hierárquicos da estrutura analítica do projeto com datas de início/fim
- **Tarefas** — Barras de tarefas individuais vinculadas a pacotes de trabalho
- **Marcos** — Datas-chave marcadas com indicadores de diamante
- **Barras de progresso** — Porcentagem de conclusão visual. Uma tarefa não tem porcentagem própria: seu preenchimento segue o status — **A fazer (0%)**, **Em progresso (50%)**, **Concluído (100%)**. Clique no chip de porcentagem de uma tarefa para abrir um controle deslizante cujas três posições levam o nome desses status; escolher uma posição muda o status, e arrastar o preenchimento na barra da tarefa faz o mesmo. Um pacote de trabalho folha tem um controle deslizante livre em passos de 5%. Os pacotes de trabalho que têm pacotes de trabalho filhos **ou tarefas** exibem um chip somente leitura cujo valor é calculado automaticamente a partir da subárvore.
- **Marcas trimestrais** — Grade de cronograma para orientação

Interaja com o diagrama de Gantt:

- **Clique no cabeçalho de uma coluna** (Título, %, Responsável, Data de início, Data de término ou Referência) para ordenar a lista por ela: crescente no primeiro clique, decrescente no segundo e de volta à ordem planeada no terceiro. Uma seta junto ao cabeçalho mostra a ordenação ativa. Os itens são ordenados entre os seus irmãos, pelo que um pacote de trabalho ou uma tarefa aninhados ficam sob o seu pai. Os itens sem responsável, sem data própria ou sem referência externa ficam no fim nos dois sentidos, e a linha **+** fica em baixo. Referência ordena pelo que a coluna mostra: o nome de apresentação ou, quando não há, o endereço. A escolha é lembrada no seu navegador. Num telemóvel, onde só se mostram Título e %, só essas duas podem ser ordenadas
- **Clique numa ligação na coluna Referência** para abrir a [referência externa](#external-reference) do pacote de trabalho ou da tarefa num novo separador. O clique não abre o diálogo do item nem inicia um arrastamento. A coluna não é mostrada num telemóvel
- **Arraste uma linha da lista de tarefas** para a reordenar: solte-a acima ou abaixo de outra linha para a colocar aí, ou sobre um pacote de trabalho para a mover para dentro, no fim. Se for solta logo abaixo de um pacote de trabalho aberto, passa a ser o primeiro item desse pacote; se for solta sobre uma tarefa, fica logo a seguir a essa tarefa. Os pacotes de trabalho ficam sempre acima das tarefas que partilham o mesmo pai, pelo que uma tarefa solta junto a um pacote de trabalho vai para o topo das tarefas desse pai. Um marco não pode conter outros elementos. Enquanto a lista estiver ordenada pelo cabeçalho de uma coluna, remova primeiro a ordenação.
- **Seletor de escala** — Escolha entre Dia, Semana, Mês, Trimestre e Ano; a escolha é lembrada no seu navegador
- **Botões de zoom +/−** — Avance um nível por vez nas mesmas cinco escalas
- **Pontos nas extremidades das barras** — Arraste do ponto direito de uma barra até o ponto esquerdo de outra para criar uma dependência «finish-to-start». Funciona entre pacotes de trabalho e tarefas em qualquer combinação. Os ciclos são rejeitados automaticamente. **Dê um clique duplo em uma seta** para removê-la.
- **A linha +** no fim da lista pergunta o que criar — um pacote de trabalho, um marco ou uma tarefa — de modo que uma tarefa digitada ali vai parar na aba Tarefas.

### Aba Detalhes do Card

A última aba mostra a visualização completa de detalhes do card, incluindo todas as seções padrão.

Em **Custos e cronograma**, a **Linha do tempo** vem primeiro, com a **Conclusão** junto às datas planeadas e reais permitidas. **Orçamento** e **Custo real** ficam lado a lado com uma barra de **Orçamento total**, para os leitores que podem ver custos. O **Resumo de saúde** e a **Gestão de riscos** seguem, como na aba Visão Geral. Consulte [Resumo da iniciativa](card-details.md#initiative-summary-initiative-cards).

### Relatório da iniciativa { #initiative-report }

![Relatório da iniciativa PML](../assets/img/pt/103_ppm_relatorio_iniciativa.png)

A impressão mostra datas planeadas e reais visíveis, a hierarquia expandida e subtotais por exercício. O total faturado da iniciativa aparece de acordo com as permissões.

O botão **Relatório** no cabeçalho da iniciativa, ao lado do chip do subtipo (um ícone num telemóvel), abre o **Relatório da iniciativa**: uma única página só de leitura que reúne o que os separadores mostram, organizada como os outros relatórios, com o nome da iniciativa como título e uma seta para voltar à iniciativa. Os chips **Secções** na barra de ferramentas mostram ou ocultam cada secção; da primeira vez são todas mostradas, e a sua escolha é memorizada no navegador:

| Secção | O que mostra |
|--------|--------------|
| **Visão geral** | Mosaicos para **Orçamento total**, **Custo total**, **Variância** (custo menos orçamento) e **Conclusão**; o **Resumo de saúde** com os três indicadores do relatório de estado mais recente, a cores e por extenso, a data do relatório e os textos; as barras de **Finanças** para o total, CapEx e OpEx; o cartão **Linha do tempo** com as datas de início e de fim, o subtipo e o estado da iniciativa; e a descrição. Os valores obtidos das iniciativas subordinadas são assinalados, com uma nota que os explica |
| **Relatórios de estado** | O relatório mais recente completo, com os seus indicadores, e, depois, os relatórios anteriores numa tabela com data, relator e indicadores de saúde |
| **Orçamento e custos** | A mesma faixa de totais da aba (Orçamento total, Custo total, Variância, Total faturado, Por faturar e a estimativa de valor adquirido), com a tabela CapEx / OpEx por baixo, e os três gráficos **Custo por Fornecedor** com todas as entradas da legenda; depois a hierarquia expandida **Orçamento planeado → Itens de custo → Faturação efetiva**, com subtotais por exercício |
| **Gestão de riscos** | Mosaicos para **Total de riscos**, **Aberto** e **Riscos elevados**; o **Mapa de calor dos riscos** de probabilidade face ao impacto, com cada célula colorida por faixa de pontuação e a indicar quantos riscos contém, ao lado de uma contagem **Por estado**; depois, cada risco com a pontuação (e probabilidade × impacto), o estado, o responsável, a descrição completa e a mitigação completa, da pontuação mais alta para a mais baixa |
| **Tarefas e cronograma** | Uma tabela de pacotes de trabalho, cada um com as suas tarefas por baixo, seguidos das tarefas sem pacote de trabalho, ao lado de uma linha temporal numa escala trimestral: uma barra para cada pacote de trabalho preenchida até à sua conclusão, uma barra para cada tarefa na cor do seu estado, um losango para um marco (como no diagrama de Gantt), um ponto para um item com apenas uma data e uma linha para hoje quando cai dentro do intervalo. Cada linha mostra também o progresso ou o estado e a prioridade, e uma legenda explica os símbolos |

Para imprimir o relatório ou guardá-lo como PDF, use o botão **Imprimir / Salvar como PDF** na barra de título, como em todos os relatórios; abre a caixa de diálogo de impressão do navegador, ou a folha de impressão do Safari num iPhone ou iPad, onde também pode guardar como PDF. A página é impressa na horizontal, sem a barra de ferramentas nem a navegação da aplicação, com os gráficos em tamanho de impressão, e uma linha por baixo do título indica o subtipo, o estado da iniciativa, as datas de início e de fim e quando o relatório foi impresso. Uma secção sem nada registado indica-o.

Para levar o relatório para uma apresentação, escolha **Exportar para PowerPoint (.pptx)** no menu **⋮** da barra de título. A apresentação abre com um diapositivo de título com o nome da iniciativa, a data em que foi gerada e o seu subtipo, estado e datas de início e de fim. Cada secção mostrada na página segue num diapositivo próprio, encabeçado pelo nome da secção, como uma imagem da secção tal como a vê; uma secção longa continua em diapositivos seguintes («Orçamento e custos — Página 2 / 3»), e uma tabela que continua repete a sua linha de cabeçalho. A apresentação segue os chips **Secções**: uma secção que ocultou, ou uma sem nada registado, fica de fora. Enquanto a apresentação é gerada, o botão do menu mostra um indicador de carregamento; se a exportação falhar, uma mensagem indica-o e pode tentar novamente.

Para distribuir um **relatório de riscos**, mostre apenas **Gestão de riscos**.

## Estrutura Analítica do Projeto (EAP / WBS)

A EAP fornece uma decomposição hierárquica do escopo do projeto:

- **Pacotes de trabalho** — Agrupamentos lógicos de tarefas com datas de início/fim e acompanhamento de conclusão
- **Marcos** — Eventos significativos ou pontos de conclusão
- **Hierarquia** — Relações pai-filho entre itens da EAP
- **Referência externa** — Uma ligação opcional para o item que acompanha o pacote de trabalho noutra ferramenta como o Jira ou o Planner, com um nome de apresentação opcional; definida no diálogo do pacote de trabalho e mostrada na coluna Referência do Gantt. Apenas uma ligação, nunca sincronizada; veja [Referência externa](#external-reference)
- **Auto-conclusão** — A conclusão é calculada automaticamente a partir das tarefas na subárvore de um pacote de trabalho: cada tarefa conta como 0% (A fazer, Bloqueado), 50% (Em progresso) ou 100% (Concluído), ponderada pela sua duração em dias (um dia quando falta uma data), e depois acumulada recursivamente até os itens pai. Um pacote de trabalho sem nenhuma tarefa abaixo dele mantém o valor digitado à mão. A média dos pacotes de trabalho de nível superior é o progresso geral da iniciativa — o número da aba Visão Geral e a variável `ppm.completion` que um [campo calculado](../admin/calculations.md#ppm-data-on-initiative-cards) pode mostrar no card e em um portal

## Integração com os detalhes do card

Quando o PML está ativado, os cards de **Iniciativa** exibem uma aba **PML** como última aba na [visualização de detalhes do card](card-details.md). Ao clicar nesta aba, você é direcionado diretamente à visualização detalhada PML da iniciativa (aba Visão Geral). Isso fornece um ponto de acesso rápido de qualquer card de Iniciativa à sua página completa do projeto PML.

Por outro lado, a aba **Detalhes do Card** dentro da visualização detalhada PML da iniciativa mostra as seções padrão do card sem a aba PML, evitando navegação circular.

## Permissões { #permissions }

| Permissão | Descrição |
|-----------|-----------|
| `ppm.view` | Visualizar o painel PML, diagrama de Gantt e relatórios de iniciativas, e ler os cartões de iniciativa. Concedido a todos os papéis por padrão |
| `ppm.manage` | Criar e gerir relatórios de estado, tarefas, orçamentos, itens de custo, riscos e elementos WBS, nas iniciativas em que as permissões de cartão abaixo também o permitam. Concedido aos papéis Admin e PPM Manager |
| `reports.ppm_dashboard` | Visualizar o painel do portfólio PML. Concedido a todos os papéis por padrão |

Aplicam-se duas camadas. A permissão da aplicação abre uma função; a permissão do cartão diz em que iniciativas se aplica. Um cartão que não pode ler não existe para si.

- **Gerir** relatórios de estado, riscos, tarefas e o Gantt exige `ppm.manage` **e** direitos de edição no cartão (`inventory.edit` ou um papel de parte interessada com **card.edit**).
- Os custos (linhas de orçamento, itens de custo, faturas) escrevem-se com `ppm.manage` **e** direitos de edição de custos no cartão (`costs.edit` ou um papel de parte interessada com **card.edit_costs**), e os custos têm de ser visíveis.
- Um utilizador sem acesso aos custos (`costs.view`, ou um papel de parte interessada com **card.view_costs**) não vê **nenhum montante** na iniciativa: as linhas, descrições, anos, fornecedores e datas permanecem, enquanto os montantes, totais, subtotais, agregações e valores personalizados calculados ou numéricos são omitidos. O separador **Orçamento e custos** fica oculto, sem mensagem, e o portefólio não mostra valores. O relatório Custo de construção lista apenas as iniciativas cujos custos pode ver.
- As rotas de faturas respondem «não encontrado» (404) a um utilizador sem acesso aos custos.
- Moderar (editar ou eliminar) os comentários de outras pessoas exige direitos de edição no cartão.
- Os botões Gerir da iniciativa seguem estes direitos, e o botão **Gerir** dos custos na página do cartão exige `ppm.manage` e direitos de edição de custos: um utilizador que apenas vê os custos não o vê.

| Função | Permissões necessárias |
|---|---|
| Ver o cartão (dados gerais) | `card.view` |
| Ver os custos do cartão | `card.view` + `view_costs` |
| Ver o PML sem custos (relatórios de estado, riscos, tarefas, Gantt) | `card.view` + `ppm.view` |
| Ver os custos do PML (orçamento, itens de custo, faturas, montantes) | `card.view` + `view_costs` + `ppm.view` |
| Editar os dados do cartão | `card.view` + `card.edit` |
| Editar o PML sem custos | `card.view` + `card.edit` + `ppm.view` + `ppm.manage` |
| Editar os custos do PML | `card.view` + `view_costs` + `edit_costs` + `ppm.view` + `ppm.manage` |
| Produzir o relatório de custos | `ppm.view`; lista apenas cartões com `card.view` + `view_costs` |
| Abrir as páginas do PML | `ppm.view` |

`view_costs` é `costs.view` ou **card.view_costs**; `edit_costs` é `costs.edit` ou **card.edit_costs**. Nas Aplicações e Componentes de TI, os itens de custo anuais editam-se com `card.view` + `view_costs` + `edit_costs`, sem permissão PML.

O papel de parte interessada **Controlador de custos** lê a iniciativa e os seus relatórios de estado, riscos e Gantt, e edita apenas os custos; atribua aos seus titulares o papel da aplicação **PPM Manager**. Um Responsável ou um Gerente de projeto TI continua a gerir a iniciativa e os seus custos. **No orçamento** na Cronologia protegida também exige visibilidade dos custos.
