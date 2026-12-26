# Automatizações

**Automatizações** (**Admin > Automatizações**) permite a um administrador escrever **regras** que mantêm o inventário em ordem sem que ninguém tenha de se lembrar: *quando* acontece algo a um cartão, *se* o cartão tem determinadas características, *então* faz-se algo a esse respeito.

![Automatizações: a lista de regras](../assets/img/pt/124_admin_automatizacoes.png)

## O que é uma regra

Uma regra refere-se a um tipo de cartão ou a [pesquisas](#regras-sobre-pesquisas), e tem três partes:

| Parte | Pergunta a que responde | Exemplo |
|-------|-------------------------|---------|
| **Quando** | O que inicia a regra? | Uma aplicação é atualizada |
| **Se** | A que cartões diz respeito? | Ninguém é Technical Owner |
| **Então** | O que deve acontecer? | Registar um risco e criar uma tarefa |

A página mostra cada regra como uma frase em linguagem simples, para que possa ler o que ela faz sem a abrir.

Exemplos de para que se usam as regras:

- Criar uma tarefa para a pessoa que criou uma aplicação sem capacidade de negócio
- Registar um risco para uma aplicação ativa que não tem Technical Owner
- Redigir uma decisão quando uma aplicação entra na fase de desativação
- Etiquetar todos os cartões que não foram revistos durante um ano
- Inquirir os responsáveis pelas aplicações críticas cuja qualidade de dados é baixa
- Lembrar as pessoas que não responderam a uma pesquisa

## Quem pode fazer o quê

Três permissões, definidas em **Admin > Usuários e papéis**:

| Permissão | O que permite |
|-----------|---------------|
| `automations.view` | Ver as regras e a página **Atividade** |
| `automations.manage` | Criar, editar, testar, ativar, executar e eliminar regras; alterar as definições |
| `automations.grant_roles` | Escrever regras que atribuem ou removem uma função de stakeholder, dando às pessoas as permissões sobre os cartões dessa função (incluindo o acesso a custos) |

Por predefinição, só a função **Admin** tem estas permissões.

!!! warning "Uma regra pode alterar qualquer cartão a que se aplique"
    Uma regra atua com a autoridade do sistema, e não com a autoridade da pessoa que a escreveu. Quem tem `automations.manage` pode, portanto, escrever uma regra que altere cartões que só pode ler. Conceda esta permissão apenas a pessoas em quem confia para todo o inventário. `automations.grant_roles` é separada, porque uma função de stakeholder dá à pessoa que a recebe permissões sobre o cartão.

Duas limitações aplicam-se a uma pessoa que tem `automations.manage` sem ver tudo:

- **Cartões ocultos.** Se a sua função oculta alguns cartões, pode ler regras, testá-las (exceto [as regras sobre pesquisas](#regras-sobre-pesquisas)), desativá-las e eliminá-las, mas não pode guardar uma regra, ativar uma, executar uma agora, deixar uma voltar a atuar nem alterar as definições: uma regra aplica-se a cada cartão do seu tipo, incluindo os que não pode ver.
- **Custos.** Uma condição sobre um campo de custo exige a permissão para ver custos. Uma ação que escreve num campo de custo exige também a permissão para alterar custos. Sem elas, pode ler essa regra, desativá-la ou eliminá-la, mas não pode guardá-la, testá-la, ativá-la nem executá-la.

Uma regra continua a funcionar quando o seu autor perde a permissão ou sai: a permissão decide quem pode escrever regras, não se uma regra guardada é executada. O mesmo se aplica quando, mais tarde, oculta cartões a uma função: as regras que os seus membros guardaram antes continuam ativas e são executadas em cada cartão. Reveja essas regras quando restringir uma função.

Uma regra pode indicar um cartão específico, por exemplo o pai sob o qual mover um cartão. Quando abre uma regra que indica um cartão que não tem permissão para ler, o editor mostra **Um cartão que não consegue ver** no seu lugar, sem o nome do cartão. Pode deixá-lo assim ou substituí-lo por um cartão que possa ler.

Uma regra que menciona um card ou uma pessoa eliminados desde então indica-o na lista de itens a corrigir e não pode ser ativada até os substituir. Um card arquivado e uma pessoa desativada continuam a contar como existentes.

A criação, a edição, a ativação ou desativação e a eliminação de uma regra ficam registadas no [registo de segurança e administração](audit-log.md). A entrada de uma alteração indica quem alterou que regra e que parte dela: o gatilho, uma condição, uma ação, a ordem das ações ou uma opção. Não lista os valores antigos nem os novos.

## Criar uma regra

1. Abra **Admin > Automatizações** e clique em **Nova regra**
2. Dê um nome à regra
3. Preencha os três passos: **Quando**, **Se**, **Então**
4. Clique em **Salvar**

Uma regra nova é guardada **Pausadas**. Não faz nada até a ativar.

![Automatizações: uma regra aberta no editor](../assets/img/pt/125_admin_automatizacoes_editor.png)

Ao lado dos passos, **Por palavras simples** mostra a frase que a regra representa e uma lista do que ainda falta corrigir. Clique num item da lista para ir ao respetivo campo. Uma regra com algo por corrigir pode ser guardada, mas não ativada.

### 1 · Quando

Em **Sobre**, escolha um tipo de cartão ou **Pesquisas** (veja [Regras sobre pesquisas](#regras-sobre-pesquisas)). Depois escolha o que inicia a regra:

| Inicia-se | Significado |
|-----------|-------------|
| **Ao criar** | É criado um cartão deste tipo |
| **Ao atualizar** | Um cartão deste tipo é alterado. Pode restringi-lo a uma alteração de campos específicos |
| **Ao arquivar** | Um cartão deste tipo é arquivado |
| **Ao restaurar** | Um cartão arquivado deste tipo é restaurado |
| **Quando é adicionada uma relação** | Uma relação do tipo escolhido é adicionada a um cartão deste tipo |
| **Quando é removida uma relação** | Uma relação do tipo escolhido é removida de um cartão deste tipo |
| **Quando uma tarefa é concluída** | Uma tarefa ligada a um cartão deste tipo é marcada como feita |
| **De acordo com um agendamento** | A horas fixas: de hora em hora, diariamente, semanalmente, mensalmente ou trimestralmente |

Para uma programação, escolhe a frequência e a hora, e o editor mostra a próxima execução no seu fuso horário e em UTC. **Avançado** mostra a expressão de cinco campos subjacente, para os casos que o formulário não cobre. As programações são executadas em UTC.

Alterar o tipo de cartão limpa as condições e as ações, porque dependem dos campos do tipo. O editor pergunta antes de o fazer.

### 2 · Se

As condições determinam a que cartões diz respeito a regra. Uma regra sem condições diz respeito a todos os cartões do tipo.

- Cada condição compara uma característica do cartão com um valor: um campo, o ciclo de vida, o subtipo, o estado de aprovação, a qualidade dos dados, uma função de stakeholder (*não tem ninguém*, *tem alguém*), uma relação (*não tem nenhuma*, *tem pelo menos uma*), etiquetas, a data de fim de vida ou há quanto tempo o cartão foi alterado.
- As condições combinam-se com **Todas estas** ou **Qualquer uma destas**.
- **Adicionar grupo** aninha um segundo conjunto de condições dentro do primeiro, por exemplo *todas estas: o estado é Aprovado, e qualquer uma destas: A ou B*. Os grupos aninham-se no máximo um nível.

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
| **Atualizar a descrição** | Substitui a descrição |
| **Alterar etiquetas** | Adiciona ou remove etiquetas |
| **Criar um cartão relacionado** | Cria um novo cartão e relaciona-o com este |
| **Adicionar uma relação** | Relaciona o cartão com um cartão existente |
| **Arquivar o cartão** | Arquiva o cartão |
| **Atribuir uma pessoa** | Dá a uma pessoa uma função no cartão (requer `automations.grant_roles`) |
| **Remover uma pessoa** | Retira uma função a uma pessoa (requer `automations.grant_roles`) |
| **Criar uma tarefa** | Cria uma tarefa ligada ao cartão, para uma pessoa que indique ou para quem tenha uma função |
| **Registar um risco** | Cria um risco no Risk Register, ligado ao cartão |
| **Atualizar um risco** | Altera o risco que esta regra registou antes para o mesmo cartão |
| **Redigir uma decisão** | Cria uma decisão de arquitetura como rascunho. Uma regra nunca assina uma decisão |
| **Notificar pessoas** | Envia uma notificação às pessoas que escolher (veja [Notificar pessoas](#notificar-pessoas)) |
| **Enviar uma pesquisa** | Pede aos titulares das funções de stakeholder que revejam campos dos cartões correspondentes (veja [Enviar uma pesquisa](#enviar-uma-pesquisa)). Apenas para uma regra executada segundo uma programação |
| **Lembrar as pessoas** | Lembra as pessoas que não responderam a uma pesquisa (veja [Regras sobre pesquisas](#regras-sobre-pesquisas)). Apenas para uma regra sobre pesquisas |
| **Chamar outro sistema (webhook)** | Envia o card para um endereço de outro sistema por HTTPS (veja [Chamar outro sistema](#chamar-outro-sistema)) |
| **Parar** | Termina a regra aqui, para este cartão |

Textos como o título de uma tarefa podem conter marcadores como `{{card.name}}`, que são preenchidos com os valores do cartão quando a regra atua. Um marcador para um campo de custo fica vazio, porque o texto pode ser lido por pessoas que não podem ver custos.

Quando uma ação precisa de uma pessoa, pode indicar um utilizador ou apontar para alguém que o cartão já conhece: quem criou o cartão, quem o alterou por último, ou os titulares de uma função de stakeholder. Se acontecer não haver ninguém, a **Pessoa de recurso** das definições toma o seu lugar.

### Notificar pessoas

**Notificar pessoas** recebe um ou mais destinatários, um título e uma mensagem. Um destinatário pode ser um utilizador que indique ou alguém que o cartão já conhece, como os titulares de uma função de stakeholder.

![Automatizações: a ação Notificar pessoas](../assets/img/pt/128_admin_automatizacoes_notificar.png)

Uma regra não inunda ninguém de notificações:

- Quando uma regra é executada sobre muitos cartões de uma vez (uma programação, a verificação noturna, **Executar agora**), cada pessoa recebe **uma** notificação que enumera os cartões.
- Quando uma regra reage às alterações à medida que acontecem, a primeira notificação é enviada de imediato. O que chega nos minutos seguintes é retido e enviado em conjunto como um único **resumo**. A duração é definida pela opção **Agrupar notificações durante (minutos)**. Uma importação que altera 300 cartões envia, portanto, primeiro uma notificação e depois um resumo por período, nunca 300.

Um resumo abre os seus detalhes na aplicação: a regra e um chip por cartão. Para isso usa-se o **Título do resumo** da ação; pode conter `{{rule.name}}`, `{{count}}` e `{{cards}}`.

Uma pessoa só é informada sobre cartões que pode ler: um cartão que não pode ler fica de fora do resumo, e não é enviada uma notificação que diga respeito apenas a esses cartões. Um resumo já entregue sai da lista dessa pessoa quando um dos seus cartões é mais tarde eliminado ou lhe fica oculto. Uma notificação nunca indica outro cartão, por isso não são oferecidos aqui os marcadores para as duas extremidades de uma relação. Cada pessoa decide, nas suas [preferências de notificação](../guide/notifications.md#preferencias-de-notificacao), se o **Aviso de automatização** chega ao sino, à caixa de entrada ou a nenhum dos dois; o e-mail está desativado por predefinição.

### Enviar uma pesquisa

**Enviar uma pesquisa** faz com que uma regra envie uma [pesquisa](surveys.md) sobre os cartões que corresponde, por exemplo todos os trimestres sobre as aplicações que não estão totalmente documentadas. É oferecida apenas a uma regra executada **De acordo com um agendamento**, e uma regra só pode tê-la uma vez. Uma regra destas pode ser executada no máximo uma vez por dia.

![Automatizações: a ação Enviar uma pesquisa](../assets/img/pt/129_admin_automatizacoes_pesquisa.png)

Preencha:

- **Nome da pesquisa**, **Mensagem** e **Descrição**. Podem usar o nome da regra e a data de hoje, mas nenhum valor de cartão nem contagens, porque o mesmo texto vai para todos.
- **Papéis a consultar**: as funções de stakeholder cujos titulares são inquiridos.
- **Campos a rever**: até 20 campos do tipo de cartão, cada um definido como **Confirmar** ou **Atualizar**. Os campos de custo não são oferecidos.

Uma execução envia **uma** pesquisa para todos os seus cartões, até 500. Cada pessoa é inquirida apenas sobre os cartões que pode abrir, e só se a sua conta estiver ativa e não tiver expirado. Cada pessoa recebe uma notificação, independentemente de quantos cartões lhe digam respeito. Um cartão para o qual não há ninguém a inquirir fica de fora. Quando não se pode inquirir ninguém sobre nenhum dos cartões correspondentes, não é enviada pesquisa alguma; com **Atuar uma vez por cartão** esses cartões contam como tratados e não são inquiridos mais tarde, até deixarem de corresponder às condições ou até usar **Deixar voltar a atuar**.

A pesquisa é uma pesquisa normal sem autor: acompanha as respostas, aplica-as e fecha-a em **Admin > Pesquisas**. Uma regra nunca fecha uma pesquisa nem aplica uma resposta.

**Mais de 500 cartões.** Os cartões para além dos primeiros 500 não são tocados: nenhuma ação da regra é executada sobre eles, e esperam pela execução seguinte. Uma regra com **Atuar uma vez por cartão** desativado encontra sempre os mesmos primeiros 500, por isso restrinja as suas condições.

**Quando a pesquisa não pode ser enviada.** A atividade indica o motivo. Com **Atuar uma vez por cartão** ativado, a execução seguinte envia a pesquisa e não repete nenhuma das outras ações da regra. Um cartão que, entretanto, já não corresponde às condições não é inquirido. Uma regra com **Atuar uma vez por cartão** desativado volta a executar todas as suas ações, como sempre.

!!! warning "Não deixe uma regra de pesquisa alterar o campo que as suas condições leem"
    Se outra ação da mesma regra já tiver retirado um cartão das condições próprias da regra (por exemplo, ao preencher o campo que a condição espera vazio) e a pesquisa depois falhar no envio, esse cartão **não** é inquirido. Pode, ainda assim, enviar uma pesquisa manualmente.

**Reverter** a execução no [registo de auditoria](audit-log.md) fecha a pesquisa e retira os pedidos a que ninguém ainda respondeu. As respostas já dadas mantêm-se. As notificações já enviadas não são retiradas.

### Chamar outro sistema

**Chamar outro sistema (webhook)** envia o card para um endereço de outro sistema, por exemplo uma ferramenta de compras ou um canal de chat, como `POST` HTTPS com um corpo JSON. Fica desativado até que um administrador indique os **hosts permitidos** em [Definições](#definicoes).

![Automatizações: a página de Definições com os hosts permitidos e os segredos de assinatura](../assets/img/pt/130_admin_automatizacoes_definicoes.png)

Preencha o **Endereço** e, se quiser, um **Segredo de assinatura**.

**Para onde pode ir uma chamada.**

- Apenas para um endereço `https://` cujo host esteja entre os hosts permitidos. A lista contém nomes de host sem porta: permitir um host permite todas as suas portas.
- Apenas para endereços públicos. Um host que resolve para um endereço privado, de loopback ou interno é recusado, para que uma regra não consiga alcançar os sistemas junto da Turbo EA.
- Apenas para um servidor cujo certificado é emitido por uma autoridade de certificação pública.
- Um redirecionamento não é seguido, e o outro sistema tem 10 segundos para responder. Qualquer resposta com estado 2xx conta como entregue; apenas o código de estado é lido.
- A chamada sai do servidor diretamente e ignora `HTTPS_PROXY`. Os webhooks, por isso, não funcionam num servidor que só alcança a Internet através de um proxy.

**O que é enviado.**

```json
{
  "rule": {"id": "…", "name": "New provider, tell another system"},
  "trigger": "card.created",
  "card": {
    "id": "…", "type": "Provider", "subtype": null, "name": "Example Supplier",
    "description": "…", "status": "ACTIVE", "approval_status": "DRAFT",
    "lifecycle": {}, "attributes": {}, "data_quality": 40,
    "created_at": "…", "updated_at": "…"
  },
  "changes": null,
  "fire_key": "…",
  "timestamp": "2026-01-15T09:30:00+00:00"
}
```

- `card` também inclui a referência e o alias. Nunca inclui valores de custo ou de licença, pessoas, o pai nem qualquer outro card. Uma regra sobre pesquisas envia `survey` em vez disso, com os valores que as suas condições conseguem ler.
- `changes` lista os campos alterados com o valor antigo e o novo quando a regra começou numa atualização, sem valores de custo e de licença; caso contrário é `null`.
- `trigger` é o que iniciou a regra; uma execução agendada, a verificação noturna e **Executar agora** enviam `schedule`.
- `fire_key` identifica a regra, o card e o momento em que correspondeu, para que duas chamadas possam levar a mesma. O outro sistema pode usá-la para reconhecer uma chamada que já recebeu.
- Um corpo com mais de 200 000 bytes leva apenas o id e o nome do card, sem alterações.

**Assinatura.** Com um segredo de assinatura, a chamada tem o cabeçalho `X-Signature-256`: `sha256=` seguido do HMAC-SHA256 do corpo bruto, com o segredo como chave. O outro sistema verifica-a assim:

```python
import hashlib, hmac

def is_from_turbo_ea(secret: str, raw_body: bytes, header: str) -> bool:
    digest = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, header)
```

Uma regra cujo segredo foi eliminado falha em vez de enviar uma chamada sem assinatura.

!!! warning "Uma chamada que falha não é repetida"
    Quando a chamada falha, o card continua a contar como tratado, a Atividade indica o motivo e as ações seguintes não são executadas: coloque o webhook **no fim**. Para o enviar novamente, use **Deixar voltar a atuar**, ou **Executar agora** com **Incluir cards em que já atuou**.

**Quando o outro sistema não responde.** Após três chamadas seguidas sem resposta, o host fica sem ser chamado durante cinco minutos, seja qual for a porta. Uma alteração feita nesse intervalo conta como chamada que falhou. Uma execução sobre muitos cards (um agendamento, a verificação noturna, **Executar agora**) para em vez disso, e os cards que não alcançou aguardam a execução seguinte; depois de **Executar agora** com **Incluir cards em que já atuou**, inicie-a de novo. Um host que responde, mas devagar, não fica sem ser chamado: cada card pode demorar até 10 segundos. Entretanto, esperam as regras iniciadas por uma alteração, e também as outras regras agendadas.

**Uma chamada por card.** Uma regra que reage a alterações faz uma chamada por cada card: pause-a antes de uma importação grande.

!!! warning "Não coloque uma palavra-passe no endereço"
    As pessoas que podem gerir regras veem o endereço completo, e uma [transferência de espaço de trabalho](workspace-transfer.md) leva-o no ficheiro. Quem só pode ver as regras vê apenas o host. Para provar a origem de uma chamada, use um segredo de assinatura. A Atividade mostra o host e o código de estado de uma chamada que falhou, nunca o texto da resposta.

### Outras opções

- **Atuar uma vez por cartão** — a regra atua sobre um cartão uma vez e depois deixa-o em paz até o cartão deixar de corresponder às condições. Quando voltar a corresponder mais tarde, a regra volta a atuar. Esta opção vem ativada por predefinição e é o que impede uma regra de criar a mesma tarefa sempre que um cartão é editado.
- **Verificar novamente todas as noites** — para regras que começam quando um cartão é criado ou atualizado: todas as noites às 03:00 UTC a regra verifica também todos os cartões do tipo. Use-a para condições que se tornam verdadeiras com o tempo e não através de uma edição, como *fim de vida dentro de 90 dias*.
- **Descrição** — uma nota para os colegas sobre a razão de existir da regra.

## Regras sobre pesquisas

Uma regra pode referir-se às próprias pesquisas em vez de a cartões: escolha **Pesquisas** em **Sobre**. Verifica cada pesquisa **ativa**, até 200 por execução, da mais recente para a mais antiga, e costuma ser usada para perseguir as pessoas que não responderam.

**Quem pode escrever uma.** Uma pessoa precisa de `automations.manage` e também de `surveys.manage`, e tem de poder ver todos os cartões. O mesmo é necessário para testar uma regra destas, ativá-la e executá-la agora, e para ver as suas linhas na Atividade. Desativá-la não exige `surveys.manage`. Uma regra sobre cartões que envia uma pesquisa também exige as duas permissões, mas não a visibilidade de todos os cartões.

Uma regra sobre pesquisas distingue-se de uma regra sobre cartões nestes pontos:

- Só é executada **De acordo com um agendamento**.
- As suas condições leem a pesquisa: o tipo de cartão de destino, os dias desde o envio, os pedidos enviados, as respostas recebidas e em falta, a conclusão em percentagem e o número de pessoas inquiridas.
- As suas ações são **Lembrar as pessoas**, **Notificar pessoas**, **Chamar outro sistema (webhook)** e **Parar**. Pode ter **Lembrar as pessoas** apenas uma vez.
- **Atuar uma vez por cartão** e **Verificar novamente todas as noites** não se aplicam.
- **Notificar pessoas** aceita apenas utilizadores indicados, e chega apenas a quem pode gerir pesquisas. Quando correspondem várias pesquisas, cada pessoa recebe um resumo.

### Lembrar as pessoas

**Lembrar as pessoas** recebe um título e uma mensagem, que podem usar o nome da regra, o número de pedidos em espera, os nomes das pesquisas e a data de hoje. Cada pessoa recebe **um** lembrete para todas as pesquisas correspondentes a que ainda deve uma resposta. Com um pedido abre o formulário de resposta; com vários abre **As minhas pesquisas**.

Dois limites controlam os lembretes:

- **Aguardar pelo menos (dias)**: quantos dias têm de ter passado desde o envio da pesquisa, ou desde o último lembrete. De 1 a 365; 7 por predefinição.
- **No máximo (por pessoa e pesquisa)**: de 1 a 20; 3 por predefinição.

Ambos são contados por pessoa e pesquisa **em todas as regras**, pelo que duas regras não podem lembrar a mesma pessoa duas vezes sobre a mesma pesquisa dentro do período de espera. Os dias são dias de calendário em UTC.

Lembra-se as pessoas apenas sobre cartões que podem abrir, e só com uma conta ativa. Uma execução considera no máximo 5.000 pedidos em espera; a execução seguinte prossegue com o resto. Um teste indica quantas pessoas seriam lembradas e não envia nada.

O tipo de notificação é **Lembrete de pesquisa** nas [preferências de notificação](../guide/notifications.md#preferencias-de-notificacao) de cada pessoa, com o e-mail ativado por predefinição.

## Modelos

O separador **Modelos** oferece regras prontas a usar, agrupadas por finalidade: governação, ciclo de vida, qualidade dos dados e entrega. **Usar este modelo** cria a regra, em pausa, e abre-a no editor para que a possa ajustar antes de a ativar. Os textos das suas tarefas, riscos e notificações são redigidos na sua língua.

Dois modelos de qualidade dos dados dizem respeito a pesquisas:

- **Atualização trimestral de dados**: no primeiro dia de cada trimestre, envia uma pesquisa sobre as aplicações que não estão totalmente documentadas. Repete-se todos os trimestres enquanto estiverem nessa situação. Usá-lo exige `surveys.manage`.
- **Lembrete semanal de pesquisa**: todas as segundas-feiras, lembra as pessoas que ainda devem uma resposta a uma pesquisa enviada há pelo menos uma semana, no máximo três vezes por pesquisa. Usá-lo exige `surveys.manage`.

Um modelo chama outro sistema:

- **Novo fornecedor, avisar outro sistema**: quando um fornecedor é criado, envia o seu card para outro sistema, como uma ferramenta de compras. O endereço é um marcador: defina o seu próprio, num host permitido, antes de ativar a regra.

![Automatizações: a página Modelos](../assets/img/pt/127_admin_automatizacoes_modelos.png)

Um modelo que este espaço de trabalho não consegue executar indica o que falta, por exemplo um tipo de cartão, um campo ou uma função de stakeholder que foi removida.

## Teste

O **Teste** mostra o que a regra *faria*, e não escreve nada: primeiro os totais (*atualizaria 3 cartões, registaria 2 riscos*), depois cartão o cartão. Pode testar uma regra antes de a guardar.

Para as pesquisas, indica também quantas seriam enviadas, a quantas pessoas sobre quantos cartões, ou quantas pessoas seriam lembradas.

Um teste iniciado por si abrange apenas os cartões que pode ler. Uma condição sobre relações conta apenas as relações com cartões que pode ler. Não envia qualquer notificação e não atrasa nem uma execução programada nem **Executar agora** da mesma regra.

## Ativar uma regra

Use o interruptor da lista ou **Ativar** no editor. A Turbo EA oferece a opção **Testar primeiro**; é a opção recomendada para uma regra nova.

A partir daí a regra executa-se sozinha: quando o seu evento ocorre, ou à hora programada. Desativá-la devolve-a a **Pausadas**; o que já fez não é desfeito.

## Executar agora

**Executar agora** faz com que uma regra verifique imediatamente todos os cartões do seu tipo. A regra tem de estar ativa. Antes de começar, a Turbo EA diz o que vai fazer e oferece a opção **Incluir os cartões em que já atuou**.

Executar agora abrange todos os cartões do tipo da regra e conta cada relação, como uma execução programada ou iniciada por um evento. Por isso não pode usá-lo quando a sua função oculta alguns cartões; um teste continua disponível.

## Deixar voltar a atuar

**Deixar voltar a atuar** (no menu **⋮** da regra) faz com que a regra esqueça em que cartões já atuou. Use-o depois de alterar o que faz uma regra, quando quiser aplicar a nova versão a cartões que a antiga já tinha tratado. Numa regra que envia uma pesquisa, isto exige também `surveys.manage`.

## Atividade

O separador **Atividade** lista o que as regras fizeram: quando, que regra, que cartão, o que iniciou a execução, o resultado e um resumo. Filtre por regra, resultado ou cartão; abra uma linha para ver o detalhe de cada ação.

![Automatizações: a página Atividade](../assets/img/pt/126_admin_automatizacoes_atividade.png)

As pesquisas e os lembretes têm linhas próprias: *Pesquisa enviada a 8 pessoas sobre 12 cartões* (ou *Ninguém a inquirir*), e *3 pessoas lembradas sobre 2 pesquisas* (ou *Ninguém a lembrar*). Se alguma não puder ser enviada, a linha indica o motivo. Com `surveys.manage`, uma linha sobre uma pesquisa liga aos seus resultados. As linhas de uma regra sobre pesquisas só são mostradas a pessoas com `surveys.manage` que podem ler todos os cartões.

Vê apenas as execuções sobre cartões que pode ler. Uma execução falhada indica o motivo, e a sua regra aparece em **Precisa de atenção** na lista de regras. Uma notificação de resumo tem uma linha própria (*Resumo enviado a 3 pessoas sobre 12 cartões*); é mostrada às pessoas que podem ler todos os cartões.

A Atividade guarda os últimos 90 dias. As linhas mais antigas são eliminadas; as alterações em si permanecem no **Histórico** de cada cartão.

Um cartão sobre o qual as regras atuaram mostra um chip no seu cabeçalho, por exemplo **3 execuções de automatização**, colorido pelo último resultado. Abre a Atividade filtrada nesse cartão.

### Desfazer o que uma regra fez

Tudo o que uma execução alterou fica agrupado numa única entrada do [registo de auditoria](audit-log.md), com o nome da regra. Cada linha da Atividade liga a essa entrada. **Reverter** nessa entrada anula as alterações da execução a cartões, relações, etiquetas, stakeholders, riscos, decisões e tarefas que ainda estejam abertas.

No separador **Histórico** de um cartão, uma alteração feita por uma regra é mostrada como **Automatização: _nome da regra_**.

## O que inicia regras e o que não inicia

Uma regra reage a uma alteração seja quem for que a faça: uma pessoa na aplicação, uma importação do Excel, uma importação de catálogo, a sincronização com o ServiceNow, um assistente de IA através do servidor MCP ou um programa através da API. Uma importação de espaço de trabalho e uma migração de plataforma também contam: cada cartão que criem inicia as regras que reagem a um cartão criado, por isso pause primeiro essas regras se não quiser que atuem sobre cartões importados.

As **alterações próprias de uma regra nunca iniciam regras** — nem a própria regra nem outra. Isto evita que as regras se desencadeiem umas às outras num ciclo. Se precisar de que aconteçam duas coisas, coloque as duas ações numa só regra.

## O que a alteração de uma regra desencadeia

Uma alteração feita por uma regra é uma alteração normal ao cartão:

- os campos calculados que dependem dele são recalculados
- a pontuação de qualidade dos dados é atualizada
- as pessoas que seguem o cartão são notificadas, como o seriam em qualquer outra alteração
- um cartão que alguém tem aberto é atualizado e indica que a alteração foi feita por uma automatização
- um cartão aprovado passa a **Avariado**, como depois de qualquer edição

## O que uma regra não pode fazer

- **Alterar um cartão de Organização.** Os cartões de Organização só podem ser alterados por um administrador, e uma regra não é uma pessoa. O editor avisa quando escolhe Organização como tipo de cartão; uma execução sobre esse cartão fica registada como falhada.
- **Definir uma data que a linha temporal do projeto gere.** As datas de iniciativas mapeadas na linha temporal do PPM só são alteradas a partir do plano do projeto.
- **Assinar, substituir ou revogar uma decisão.** Uma regra só redige rascunhos.
- **Fechar uma pesquisa ou aplicar as suas respostas.** Uma regra só envia pesquisas e lembretes.
- **Retirar uma notificação.** Desfazer uma execução não retira as notificações já enviadas por causa dela.
- **Anular uma chamada a outro sistema.** Reverter uma execução não avisa o outro sistema; o que ele fez com a chamada mantém-se.

## Definições

O separador **Definições** (requer `automations.manage`):

| Definição | Significado | Predefinição |
|-----------|-------------|--------------|
| **Pessoa de recurso** | Quem recebe uma tarefa, uma notificação, uma função ou a responsabilidade por um risco quando a regra não aponta para ninguém. Como esta pessoa pode receber funções, alterá-la exige também `automations.grant_roles` | Nenhuma |
| **Cartões por análise agendada** | O número máximo de cartões de um tipo que uma execução programada lê antes de parar (de 100 a 20.000) | 2.000 |
| **Agrupar notificações durante (minutos)** | Minutos durante os quais as notificações seguintes da mesma regra para a mesma pessoa ficam retidas e são enviadas como um único resumo (de 0 a 1.440). Com 0, cada uma é enviada de imediato | 15 |
| **Hosts permitidos** | Os hosts que um webhook pode chamar, em qualquer porta, até 50. Escreva cada nome sem esquema, porta ou caminho. Uma lista vazia mantém os webhooks desativados | Vazio |

Abaixo, **Segredos de assinatura** contém até 20 segredos com nome, com os quais uma regra pode assinar as suas chamadas de webhook. Um nome aceita letras minúsculas, dígitos, hífenes e sublinhados; um segredo tem entre 16 e 500 caracteres e nunca volta a ser mostrado depois de guardado. Guardar um com um nome existente substitui-o. Eliminar um faz falhar as regras que assinam com ele. Adicionar, substituir e eliminar um segredo fica registado no [registo de segurança e administração](audit-log.md), sem o valor.

As definições, os hosts permitidos e os segredos de assinatura pertencem a esta instância: uma [transferência de espaço de trabalho](workspace-transfer.md) não os inclui. Inclui, sim, as regras, que chegam em pausa.

## Bom saber

- **Os eventos podem perder-se.** Uma regra reage a uma alteração em poucos segundos, mas se o servidor reiniciar naquele momento exato, o evento perde-se. Ative **Verificar novamente todas as noites** para as regras que não podem perder nenhum cartão.
- **Um único processo de backend.** As automatizações mantêm a sua fila de eventos e os seus trabalhos em execução na memória do backend. Foram concebidas para uma implementação com um único processo de backend, como o resto das funcionalidades em tempo real da Turbo EA.
- **Um teste longo ou Executar agora é esquecido após um reinício.** A página indica então que perdeu o rasto da execução; não fica nada a meio que uma nova execução não retomaria.
- **As regras criadas a partir de dados de demonstração estão em pausa.** Uma instância de demonstração contém algumas regras de exemplo; nenhuma atua até as ativar.
