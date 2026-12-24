# Transferência de workspace

A Transferência de workspace (**Administração → Configurações → Migração → Transferência de workspace**) move conteúdo entre instâncias Turbo EA. Use-a para promover um workspace de Teste para Produção, mantendo as ligações e definições de acesso a relatórios e vistas de cada ambiente.

![Transferência de workspace](../assets/img/pt/58_transferencia_workspace.png)

## O que é transferido e o que permanece local {#what-moves-and-what-stays-local}

| Área | Transferido no ZIP | Permanece em cada ambiente |
|---|---|---|
| Dados do workspace | Tipos de card, cards, relações, custos, licenças, diagramas, painéis, dados dos módulos suportados e anexos | Favoritos de cards e diagramas, registo de auditoria e histórico de KPI |
| Relatórios guardados e vistas do inventário | Conteúdo e referência ao proprietário de itens públicos ou partilhados. As novas cópias são privadas, com OData desativado. | Itens privados, visibilidade, destinatários, permissões de edição, escolhas de vista predefinida e publicação OData |
| Utilizadores | Email, nome apresentado e função para associar propriedade e atribuições | Palavras-passe e identidades SSO |
| Preferências do workspace | Moeda, calendário fiscal, formato de data, imagem, idiomas ativos, tipos de sugestões de IA e definição de análise do portefólio | SSO e mapeamentos de funções, email, fornecedor de IA, MCP, registo autónomo e ligações e mapeamentos ServiceNow |
| Operações locais | — | Credenciais, segredos de extensões, indicadores de tarefas agendadas e avisos de atualizações e extensões |

As exportações de Admin e Ops aplicam a mesma política. Quando um relatório ou vista já existe no destino, o seu acesso local é mantido. Os ZIP antigos seguem as mesmas exclusões na importação. Para recuperação completa siga o [procedimento de backup](operations.md#backups).

[Diagrama de transferência de workspace](../superpowers/specs/2026-12-11-workspace-transfer-local-data-design.md#what-travels)


## O que está incluído

O pacote ZIP contém um livro Excel com uma folha por domínio e uma pasta `assets/` para ficheiros como anexos e diagramas:

- **Metamodelo** — tipos de card e tipos de relação, incluindo todos os campos personalizados, subtipos, seções e traduções.
- **Configuração** — papéis, papéis de partes interessadas por tipo, grupos de tags e tags, campos calculados, princípios de EA e regulamentos de conformidade.
- **Definições do espaço de trabalho** — moeda, formato de data, imagem de início de sessão, idiomas ativos, tipos de card que oferecem sugestões de IA e ativação das análises do portefólio.
- **Usuários** — e-mail, nome de exibição, papel e flag de ativo (usados para revincular propriedade e atribuições no destino). Sem senhas ou identidades SSO.
- **Itens de custo** — o catálogo de itens de custo (chaves, rótulos, traduções, indicador de arquivamento) e os itens de custo de cada Aplicação ou Componente de TI por ano fiscal.
- **Métricas e tipos de licença** — as folhas `LicenseMetrics` e `LicenseTypes` (os tipos de cada métrica), e as quantidades de licenças de cada Aplicação ou Componente de TI por ano fiscal em `CardLicenses`. Um pacote escrito antes de existirem as métricas de licença é convertido na importação: as métricas e a métrica de cada tipo são deduzidas dos dados dos cards no pacote, e o antigo campo *Modelo de licenciamento* é descartado. Um pacote com as novas folhas importado numa instância mais antiga não é recusado, mas a instância mais antiga ignora-as.
- **Inventário** — cada card (com sua hierarquia, ciclo de vida e atributos), tags de card e relações.
- **Contexto do card** — partes interessadas, links de documentos, comentários, tarefas e anexos de arquivo.
- **Dados dos módulos** — BPM (diagramas de processo, elementos, versões de fluxo e avaliações), PML (relatórios de estado, orçamentos previstos, itens de custo, faturas, riscos, tarefas, WBS e dependências), registo de riscos GRC (riscos, tarefas e ocorrências de mitigação e ligações a cards), constatações de conformidade GRC (e análises associadas), decisões de arquitetura (com ligações a diagramas livres), Statements of Architecture Work (com imagens), diagramas livres, portais web e inquéritos.
- **Regras de automação** — as [regras](automations.md) de **Admin > Automatizações**, com os cards, pessoas, funções e etiquetas que mencionam apontados para as suas cópias no destino. Cada regra chega **em pausa**, seja qual for o seu estado na origem. Uma regra que já existe no destino fica como está. Uma regra que menciona algo que o destino não tem, ou que chama um host que o destino não permite, aparece na lista de itens a corrigir e não pode ser ativada enquanto não for corrigida. O endereço completo de um webhook viaja no ficheiro: trate o pacote em conformidade.
- **Relatórios e vistas do inventário públicos ou partilhados** — o pacote contém o conteúdo e a referência ao proprietário. As novas cópias são privadas. As cópias existentes mantêm as definições de acesso do destino.
- **Assets** — anexos de arquivo binários, imagens no texto de decisões e SoAW, XML de diagramas e BPMN, e o logo/favicon viajam como arquivos separados dentro da pasta `assets/` do pacote.

A secção **Diagramas** também inclui o desenho guardado de **Relações entre objetos de negócio**. A importação conserva as posições dos nós quando os cards e as relações recebem novos IDs no destino. Os rascunhos ficam no navegador de quem edita o desenho. As remoções do inventário em fila ficam na sessão de edição original.

A folha **StakeholderRoles** inclui a definição **Obrigatório** em `is_required`. Um pacote antigo sem a coluna preserva a definição do papel correspondente no destino. Um papel novo importado desse pacote começa opcional. A importação pode deixar papéis obrigatórios vazios e o detalhe da qualidade indica essas falhas.

## O que nunca está incluído

Os tipos de ficha incluem os respetivos requisitos de aprovação. Os mapeamentos Draw.io 4.0 incluem substituições de subtipo, direção da relação e modo Access. Os viewpoints Studio 3.2, Enterprise Objects e formas preferidas permanecem no destino. Um subtipo local mapeado mas omitido é preservado. O histórico de revisões Draw.io e os recibos de submissão nativos permanecem locais.

Cada instância conserva os seguintes dados, mesmo ao importar ficheiros antigos.

- **Preferências pessoais** — cartões e diagramas favoritos, relatórios privados e vistas privadas do inventário.
- **Acesso a relatórios e vistas** — visibilidade, destinatários, permissões de edição, escolhas de vista predefinida e publicação OData permanecem em cada instância. As novas vistas têm OData desativado.
- **Acesso e ligações** — SSO, funções de diretório, registo autónomo, MCP, fornecedor de IA, email e URL público, ligações e mapeamentos ServiceNow.
- **Estado das automatizações** — as definições de Automatizações, os hosts de webhook permitidos, os segredos de assinatura, o registo de atividade e os cards que cada regra já tratou.
- **Credenciais e estado operacional** — palavras-passe, chaves API, segredos de extensões, indicadores de tarefas agendadas e avisos de atualizações e extensões.


- **Os resultados de análise do TurboLens** (análise de fornecedores, clusters de duplicatas, avaliações de modernização, avaliações de arquitetura salvas) e o histórico de KPIs do dashboard são locais à instância — execute novamente as análises no destino. As descobertas de conformidade são a exceção e são transferidas.
- **Estado local do navegador** — não é transferido: a ordem ocasional das colunas da grelha do inventário fica no navegador, não na base de dados. A disposição guardada numa vista pública ou partilhada acompanha a vista.

## Exportando

1. Abra **Administração → Configurações → Migração → Transferência de workspace**.
2. (Opcional) marque **Incluir cards arquivados** para adicionar o inventário arquivado ao pacote.
3. Clique em **Exportar pacote**. Seu navegador baixa `workspace_export_<timestamp>.zip`.

## Importando

1. Na instância de **destino**, abra **Administração → Configurações → Migração → Transferência de workspace**.
2. Em **Importar workspace**, clique em **Escolher pacote…** e selecione o `.zip` que você exportou.
3. O Turbo EA analisa o pacote e exibe uma **pré-visualização em dry-run** — uma tabela por seção mostrando quantas entidades seriam criadas, atualizadas, ignoradas ou estão em conflito. Nada é gravado ainda.
4. Revise a pré-visualização e então clique em **Aplicar importação**.

Se o servidor reiniciar durante uma importação, mantenha a página aberta enquanto restabelece a ligação e verifica o estado da transferência. Se indicar que a importação foi interrompida, reveja a área de trabalho de destino, clique em **Descartar** e carregue novamente o ficheiro para obter uma nova pré-visualização.

A importação é **idempotente**: metamodelo e configuração são correspondidos por chave, cards por external id ou por tipo + caminho de hierarquia, e usuários por e-mail. Reimportar o mesmo pacote é seguro — entidades já presentes são ignoradas em vez de duplicadas. Tipos de metamodelo built-in existentes mantêm sua identidade; apenas seu schema editável é mesclado. Isso também vale para os cards arquivados incluídos no pacote: eles são reconhecidos em vez de criados novamente.

O desenho guardado de **Relações entre objetos de negócio** pode ser importado para um destino que ainda não tenha guardado um desenho. Se já houver um desenho guardado no destino, mesmo que esteja vazio, a importação mantém o desenho e as posições do destino. Consulte o detalhe **Referências** para identificar os objetos de negócio ou as associações que a importação não conseguiu resolver. Se um objeto de negócio já tiver outra aplicação mestre no destino, a secção **Relações** dos resultados indica o conflito e a nova associação conserva as suas definições CRUD.

### Lendo a pré-visualização

- **Linhas ignoradas.** Uma linha pode ser ignorada porque os mesmos dados já existem ou porque permanecem locais. Abra uma secção para ver os motivos e eventuais mensagens de conflito ou erro.
- **Aviso de versão.** A pré-visualização mostra de qual versão do Turbo EA o pacote foi exportado e avisa quando ela difere da instância que está importando. O aviso é apenas informativo — a importação é executada mesmo assim — mas exportar e importar na mesma versão é o caminho mais seguro.
- **As referências acompanham os cards.** Cards, relações e etiquetas recebem novos IDs internos no destino. Tudo o que os referencia — os cards e relações desenhados num diagrama, os cards vinculados e os processos chamados de um fluxo de processo, o escopo e os filtros de um relatório salvo, os destinatários e respostas de uma pesquisa, o filtro de etiquetas de um portal ou de uma visualização salva, o link de uma tarefa — é traduzido para os IDs do destino. Expanda uma seção para ver o detalhamento **Referências**. Uma entrada contada como *não incluída no pacote* aponta para um card arquivado ou excluído na origem e é mantida como estava; marque **Incluir cards arquivados** ao exportar para levar os cards arquivados e tudo o que está vinculado a eles.
- O pacote PML preserva orçamento, itens de custo e registos de faturação, respetivas associações, configuração de campos e mapeamento do cronograma. A pré-visualização apresenta linhas sem pai resolvido e mapeamentos incompatíveis. É possível atribuir os itens antigos sem orçamento. Uma nova importação ignora as linhas idênticas e comunica diferenças. São preservados a precisão dos montantes e o formato das referências.
- **Pacotes de uma versão anterior.** Um pacote exportado antes do Turbo EA 2.158.13 não contém IDs internos. Seus diagramas são religados por tipo de card e nome, usando os cards vinculados a cada diagrama para distinguir dois cards com o mesmo nome; uma forma que ainda corresponde a vários cards é mantida inalterada e citada nas mensagens. As demais referências de um pacote assim não podem ser traduzidas: se possível, exporte novamente de uma origem com a 2.158.13 ou posterior.
- **Reparar uma importação anterior.** Se você importou um pacote com uma versão anterior e os diagramas agora mostram seus cards como excluídos, importe o mesmo pacote novamente. As linhas que continuam exatamente como a primeira importação as deixou são reparadas e contadas como *Linhas de uma importação anterior reparadas*; o que foi editado desde então não é alterado.

## Após importar

- Numa nova instância configure SSO, email e IA e escolha se ativa MCP e o registo autónomo.
- As contas existentes mantêm os seus papéis. As novas usam o papel ativo solicitado ou, em alternativa, Viewer. Se não existir alternativa ativa, a conta afetada é ignorada e comunicada. A importação preserva os estados de sistema e arquivo de Viewer no destino.
- Os usuários que o destino ainda não tem são criados **desativados**, porque as senhas nunca são transferidas. A pré-visualização e o resultado da importação indicam quantos são; ative-os em **Administração → Usuários** conforme necessário.
- **A propriedade segue o endereço de email do utilizador.** Verifique a conta correspondente para as tarefas atribuídas e as novas cópias privadas de relatórios e vistas públicos ou partilhados. Cada utilizador mantém no destino os favoritos, relatórios privados e vistas privadas existentes.


## Começando do zero

Não há um «desfazer importação» embutido. Para redefinir uma instância de destino e reimportar do zero, reinicie-a uma vez com `RESET_DB=true` (apaga e recria todas as tabelas e depois refaz o seed), e então volte para `RESET_DB=false` **antes** da próxima reinicialização para não apagar os dados recém-importados.

## Permissões

A Transferência de workspace é controlada por duas permissões dedicadas, ambas concedidas aos administradores:

- `admin.export_workspace` — exportar o pacote.
- `admin.import_workspace` — pré-visualizar e aplicar uma importação.

Só Admin pode importar alterações ao organograma de **Organization**, às respetivas atribuições de partes interessadas ou aos papéis de posição. O Workspace Transfer transporta as marcas de papel de posição e o estado dos ramos órfãos. Se um bundle não incluir a marca de um papel, este é importado com a marca desativada. Uma importação não pode voltar a ligar um ramo suspenso para herança de visibilidade nem alterar a ativação dos cones de visibilidade no destino. Quando os cones estiverem disponíveis, Admin pode retomar a herança de um ramo órfão voltando a ligá-lo explicitamente a um pai ativo válido no organograma.
