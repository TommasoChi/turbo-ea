# Automatizações

As **Automatizações** (**Admin > Automatizações**) permitem a um administrador escrever **regras** que mantêm o inventário em ordem sem que ninguém tenha de se lembrar: *quando* acontece algo a um cartão, *se* o cartão tem um determinado aspeto, *então* faz-se algo em relação a isso.

![Automatizações: a lista de regras](../assets/img/pt/124_admin_automatizacoes.png)

## O que é uma regra

Uma regra diz respeito a um tipo de cartão e tem três partes:

| Parte | Pergunta a que responde | Exemplo |
|-------|-------------------------|---------|
| **Quando** | O que inicia a regra? | Uma Aplicação é atualizada |
| **Se** | A que cartões se aplica? | Ninguém é Responsável técnico |
| **Então** | O que deve acontecer? | Registar um risco e criar uma tarefa |

A página mostra cada regra como uma frase em linguagem simples, para que possa perceber o que ela faz sem a abrir.

Exemplos do que as regras são usadas para:

- Criar uma tarefa para a pessoa que criou uma Aplicação sem capacidade de negócio
- Registar um risco para uma Aplicação ativa sem Responsável técnico
- Redigir uma decisão quando uma Aplicação entra na sua fase de retirada
- Etiquetar todos os cartões que não foram revistos há um ano

## Quem pode fazer o quê

Três permissões, definidas em **Admin > Utilizadores e funções**:

| Permissão | O que permite |
|-----------|---------------|
| `automations.view` | Ver as regras e a página **Atividade** |
| `automations.manage` | Criar, editar, testar, ativar, executar e eliminar regras; alterar as definições |
| `automations.grant_roles` | Escrever regras que atribuem ou removem um papel de parte interessada |

Por predefinição, apenas a função **Admin** as tem.

!!! warning "Uma regra pode alterar qualquer cartão que corresponda"
    Uma regra atua com a autoridade do sistema, e não com a da pessoa que a escreveu. Quem tiver `automations.manage` pode, portanto, escrever uma regra que altere cartões que só consegue ler, ou que nem sequer consegue ver. Atribua esta permissão apenas a pessoas em quem confia para todo o inventário. `automations.grant_roles` é separada, porque um papel de parte interessada dá a quem o recebe permissões sobre o cartão.

Uma regra continua a executar-se quando o autor perde a permissão ou sai: a permissão decide quem pode escrever regras, e não se uma regra guardada é executada.

Uma regra pode indicar um cartão específico, por exemplo o cartão pai para onde mover um cartão. Quando abre uma regra que indica um cartão que não tem permissão para ler, o editor mostra **Um cartão que não consegue ver** no seu lugar, sem o nome do cartão. Pode deixá-lo como está ou substituí-lo por um cartão que consiga ler.

Criar, editar, ativar ou desativar e eliminar uma regra fica registado no [registo de segurança e administração](audit-log.md). A entrada de uma edição indica quem alterou que regra e que parte dela: o gatilho, uma condição, uma ação, a ordem das ações ou uma opção. Não lista os valores antigos e novos.

## Criar uma regra

1. Abra **Admin > Automatizações** e clique em **Nova regra**
2. Dê um nome à regra
3. Preencha os três passos: **Quando**, **Se**, **Então**
4. Clique em **Guardar**

Uma regra nova é guardada **Em pausa**. Não faz nada até a ativar.

![Automatizações: uma regra aberta no editor](../assets/img/pt/125_admin_automatizacoes_editor.png)

Junto aos passos, **Por palavras simples** mostra a frase que a regra representa e uma lista do que ainda há a corrigir. Clique num item da lista para ir ao respetivo campo. Uma regra com algo por corrigir pode ser guardada, mas não pode ser ativada.

### 1 · Quando

Escolha o **tipo de cartão** e depois o que inicia a regra:

| Começa | Significado |
|--------|-------------|
| **Quando o cartão é criado** | É criado um cartão deste tipo |
| **Quando o cartão é atualizado** | Um cartão deste tipo é alterado. Pode restringi-lo a uma alteração de campos específicos |
| **Quando o cartão é arquivado** | Um cartão deste tipo é arquivado |
| **Quando o cartão é restaurado** | Um cartão arquivado deste tipo é restaurado |
| **Quando é adicionada uma relação** | É adicionada a um cartão deste tipo uma relação do tipo escolhido |
| **Quando é removida uma relação** | É removida de um cartão deste tipo uma relação do tipo escolhido |
| **Quando uma tarefa é concluída** | Uma tarefa ligada a um cartão deste tipo é marcada como feita |
| **De acordo com um agendamento** | A horas fixas: de hora em hora, diariamente, semanalmente, mensalmente ou trimestralmente |

Para um agendamento, escolhe a frequência e a hora, e o editor mostra a próxima execução no seu próprio fuso horário e em UTC. **Avançado** mostra a expressão subjacente de cinco campos para os casos que o formulário não cobre. Os agendamentos são executados em UTC.

Alterar o tipo de cartão limpa as condições e as ações, porque dependem dos campos do tipo. O editor pergunta antes de o fazer.

### 2 · Se

As condições decidem a que cartões a regra se aplica. Uma regra sem condições aplica-se a todos os cartões do tipo.

- Cada condição compara uma característica do cartão com um valor: um campo, o ciclo de vida, o subtipo, o estado de aprovação, a qualidade dos dados, um papel de parte interessada (*não tem ninguém*, *tem alguém*), uma relação (*não tem nenhuma*, *tem pelo menos*), etiquetas, a data de fim de vida, ou há quanto tempo o cartão foi alterado.
- As condições são combinadas com **Todas estas** ou **Qualquer uma destas**.
- **Adicionar grupo** aninha um segundo conjunto de condições dentro do primeiro, por exemplo *todas estas: estado é Aprovado, e qualquer uma destas: A ou B*. Os grupos aninham-se até um nível.

### 3 · Então

As ações são executadas pela ordem apresentada; use as setas para as reordenar. Uma regra pode ter até 25.

| Ação | O que faz |
|------|-----------|
| **Definir um campo** | Escreve um valor num dos campos do cartão |
| **Limpar um campo** | Esvazia um campo |
| **Definir uma data do ciclo de vida** | Define a data de uma fase do ciclo de vida |
| **Definir o subtipo** | Altera o subtipo do cartão |
| **Definir o cartão pai** | Move o cartão para baixo de outro cartão |
| **Definir o nome** | Renomeia o cartão |
| **Definir a descrição** | Substitui a descrição |
| **Definir etiquetas** | Adiciona ou remove etiquetas |
| **Criar um cartão relacionado** | Cria um novo cartão e relaciona-o com este |
| **Ligar uma relação** | Relaciona o cartão com um cartão existente |
| **Arquivar o cartão** | Arquiva o cartão |
| **Atribuir um papel de parte interessada** | Dá a uma pessoa um papel no cartão (requer `automations.grant_roles`) |
| **Remover um papel de parte interessada** | Retira a uma pessoa um papel (requer `automations.grant_roles`) |
| **Criar uma tarefa** | Cria uma tarefa ligada ao cartão, para uma pessoa que indique ou para quem tenha um papel |
| **Registar um risco** | Cria um risco no Registo de riscos, ligado ao cartão |
| **Atualizar um risco** | Altera o risco que esta regra registou antes para o mesmo cartão |
| **Redigir uma decisão** | Cria uma decisão de arquitetura como rascunho. Uma regra nunca assina uma decisão |
| **Notificar pessoas** | Envia uma notificação às pessoas que escolher (ver [Notificar pessoas](#notificar-pessoas)) |
| **Parar** | Termina a regra aqui para este cartão |

Textos como o título de uma tarefa podem conter marcadores como `{{card.name}}`, que são preenchidos com os valores do cartão quando a regra atua. Um marcador de um campo de custo fica vazio, porque o texto pode ser lido por pessoas que não podem ver os custos.

Quando uma ação precisa de uma pessoa, pode indicar um utilizador ou apontar para alguém que o cartão já conhece: quem criou o cartão, quem o alterou por último, ou os titulares de um papel de parte interessada. Quando se verifica que não há ninguém, a **pessoa de recurso** das definições ocupa o seu lugar.

### Notificar pessoas

**Notificar pessoas** recebe um ou mais destinatários, um título e uma mensagem. Um destinatário pode ser um utilizador indicado ou alguém que o cartão já conhece, como os titulares de um papel de interessado.

![Automatizações: a ação Notificar pessoas](../assets/img/pt/128_admin_automatizacoes_notificar.png)

Uma regra não sobrecarrega as pessoas:

- Quando uma regra corre sobre muitos cartões de uma vez (uma programação, a verificação noturna, **Executar agora**), cada pessoa recebe **uma** notificação que lista os cartões.
- Quando uma regra reage às alterações à medida que acontecem, a primeira notificação é enviada de imediato. O que chegar nos minutos seguintes fica retido e é enviado em conjunto como um único **resumo**. A duração é definida na opção **Agrupar notificações durante**. Assim, uma importação que altere 300 cartões envia primeiro uma notificação e depois um resumo por período, nunca 300.

Um resumo abre os seus detalhes na aplicação: a regra e uma etiqueta por cartão. Usa-se o **título do resumo** da ação; pode conter `{{rule.name}}`, `{{count}}` e `{{cards}}`.

Uma pessoa só é informada sobre os cartões que pode ler: um cartão que não pode ler fica fora do resumo, e não é enviada uma notificação apenas sobre esses cartões. Um resumo já entregue sai da lista dessa pessoa quando, mais tarde, um dos seus cartões é eliminado ou ocultado. Uma notificação nunca nomeia outro cartão, por isso não são aqui oferecidos os marcadores para as duas extremidades de uma relação. Cada pessoa decide, nas suas [preferências de notificação](../guide/notifications.md#preferencias-de-notificacao), se o **Aviso de automatização** chega ao sino, à caixa de entrada ou a nenhum dos dois; o correio eletrónico está desativado por predefinição.

### Outras opções

- **Atuar uma vez por cartão** — a regra atua num cartão uma vez e depois deixa-o em paz, até o cartão deixar de corresponder às condições. Quando voltar a corresponder mais tarde, a regra volta a atuar. Está ativa por predefinição e é o que impede uma regra de criar a mesma tarefa sempre que um cartão é editado.
- **Verificar novamente todas as noites** — para regras que se iniciam quando um cartão é criado ou atualizado: todas as noites às 03:00 UTC a regra também verifica todos os cartões do tipo. Use-a para condições que se tornam verdadeiras com o tempo e não através de uma edição, como *fim de vida dentro de 90 dias*.
- **Descrição** — uma nota para os colegas sobre a razão de existir da regra.

## Modelos

O separador **Modelos** oferece regras prontas a usar, agrupadas por finalidade: governação, ciclo de vida, qualidade dos dados e entrega. **Usar este modelo** cria a regra, em pausa, e abre-a no editor para a ajustar antes de a ativar. Os textos das suas tarefas, riscos e notificações estão escritos na língua da sua conta.

![Automatizações: a página Modelos](../assets/img/pt/127_admin_automatizacoes_modelos.png)

Um modelo que este espaço de trabalho não consegue executar indica o que falta, por exemplo um tipo de cartão, um campo ou um papel de interessado que foi removido.

## Teste

O **teste** mostra o que a regra *faria*, e não escreve nada: primeiro os totais (*atualizaria 3 cartões, registaria 2 riscos*), depois cartão a cartão. Pode testar uma regra antes de a guardar.

Um teste iniciado por si abrange apenas os cartões que consegue ler. Não envia notificações e não atrasa uma execução agendada nem o **Executar agora** da mesma regra.

## Ativar uma regra

Use o interruptor na lista, ou **Ativar** no editor. O Turbo EA oferece-se para **testá-la primeiro**; essa é a opção recomendada para uma regra nova.

A partir daí a regra executa-se sozinha: quando o seu evento acontece, ou à hora agendada. Desativá-la devolve-a a **Em pausa**; nada do que já fez é desfeito.

## Executar agora

**Executar agora** faz uma regra verificar imediatamente todos os cartões do seu tipo. A regra tem de estar ativa. Antes de começar, o Turbo EA indica o que vai fazer e pergunta se deve **incluir os cartões em que já atuou**.

Tal como um teste, uma execução iniciada por si abrange apenas os cartões que consegue ler. As execuções agendadas e as iniciadas por um evento abrangem todos os cartões.

## Deixar voltar a atuar

**Deixar voltar a atuar** (no menu **⋮** da regra) faz a regra esquecer em que cartões já atuou. Use-o depois de alterar o que uma regra faz, quando quer aplicar a nova versão aos cartões que a antiga já tinha tratado.

## Atividade

O separador **Atividade** lista o que as regras fizeram: quando, que regra, que cartão, o que iniciou a execução, o resultado e um resumo. Filtre por regra, resultado ou cartão; abra uma linha para ver o detalhe de cada ação.

![Automatizações: a página Atividade](../assets/img/pt/126_admin_automatizacoes_atividade.png)

Só vê as execuções em cartões que consegue ler. Uma execução falhada indica o motivo, e a respetiva regra aparece em **Precisa de atenção** na lista de regras. Um resumo tem uma linha própria (*Resumo enviado a 3 pessoas sobre 12 cartões*); é apresentado às pessoas que podem ler todos os cartões.

A atividade guarda os últimos 90 dias. As linhas mais antigas são eliminadas; as alterações em si permanecem no **histórico** de cada cartão.

Um cartão em que as regras atuaram mostra uma etiqueta no cabeçalho, por exemplo **3 execuções de automatização**, colorida conforme o último resultado. Abre a atividade filtrada por esse cartão.

### Desfazer o que uma regra fez

Tudo o que uma execução alterou fica agrupado como uma única entrada no [Registo de auditoria](audit-log.md), com o nome da regra. Cada linha em Atividade liga-se a essa entrada. **Repor** nessa entrada desfaz as alterações da execução a cartões, relações, etiquetas, partes interessadas, riscos, decisões e tarefas que ainda estejam abertas.

No separador **Histórico** de um cartão, uma alteração feita por uma regra aparece como **Automatização: _nome da regra_**.

## O que inicia regras e o que não inicia

Uma regra reage a uma alteração seja quem for que a faça: uma pessoa na aplicação, uma importação de Excel, uma importação de catálogo, a sincronização com o ServiceNow, um assistente de IA através do servidor MCP, ou um programa através da API.

As **alterações próprias de uma regra nunca iniciam regras**, nem ela própria nem outra. Isto impede que as regras se desencadeiem umas às outras num ciclo. Se precisar que aconteçam duas coisas, coloque as duas ações numa só regra.

## O que a alteração de uma regra desencadeia

Uma alteração feita por uma regra é uma alteração normal ao cartão:

- os campos calculados que dependem dela são recalculados
- a pontuação de qualidade dos dados é atualizada
- as pessoas que seguem o cartão são notificadas, como o seriam para qualquer outra alteração
- um cartão que alguém tem aberto é atualizado, e indica que a alteração foi feita por uma automatização
- um cartão aprovado passa a **Avariado**, como acontece após qualquer edição

## O que uma regra não pode fazer

- **Alterar um cartão de Organização.** Os cartões de Organização só podem ser alterados por um administrador, e uma regra não é uma pessoa. O editor avisa quando escolhe Organização como tipo de cartão; uma execução num cartão desses é registada como falhada.
- **Definir uma data que o calendário do projeto controla.** As datas de iniciativas mapeadas para o calendário PPM só são alteradas a partir do plano do projeto.
- **Assinar, substituir ou revogar uma decisão.** Uma regra apenas redige.
- **Retirar uma notificação.** Repor uma execução não retira as notificações já enviadas por causa dela.

## Definições

O separador **Definições** (requer `automations.manage`):

| Definição | Significado | Predefinição |
|-----------|-------------|--------------|
| **Pessoa de recurso** | Quem recebe uma tarefa, uma notificação, um papel ou a responsabilidade por um risco quando a regra não indica ninguém | Nenhuma |
| **Cartões por análise agendada** | Uma execução agendada lê, no máximo, este número de cartões de um tipo antes de parar (100 a 20 000) | 2 000 |
| **Agrupar notificações durante (minutos)** | Minutos durante os quais as notificações seguintes da mesma regra para a mesma pessoa ficam retidas e são enviadas como um único resumo (0 a 1.440). Com 0, cada uma é enviada de imediato | 15 |

As definições pertencem a esta instância: uma [transferência do espaço de trabalho](workspace-transfer.md) não as transporta.

## Bom saber

- **Os eventos podem perder-se.** Uma regra reage a uma alteração em poucos segundos, mas se o servidor reiniciar nesse momento o evento perde-se. Ative **Verificar novamente todas as noites** para regras que não podem perder nenhum cartão.
- **Um único processo de backend.** As automatizações mantêm a fila de eventos e as execuções em curso na memória do backend. Foram concebidas para uma instalação com um único processo de backend, como as restantes funcionalidades em tempo real do Turbo EA.
- **Um teste longo ou Executar agora é esquecido após um reinício.** A página indica então que perdeu o rasto da execução; não fica nada a meio que uma nova execução não retomasse.
- **As regras criadas a partir de dados de demonstração estão em pausa.** Uma instância de demonstração contém algumas regras de exemplo; nenhuma atua até as ativar.
