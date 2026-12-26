# Limites de pedidos do backend

O Turbo EA limita certos pedidos API por IP. Mantenha `RATELIMIT_ENABLED=true` até uma política externa proteger todos os acessos ao backend. A opção afeta todas as quotas SlowAPI integradas, sem exceções por IP nem modo por utilizador.

## Onde se contam os pedidos

```text
Browser  -> edge Nginx -> backend API -> SlowAPI on selected routes
MCP user -> edge Nginx -> MCP server -> backend API -> same route checks
```

O servidor MCP contacta normalmente o backend diretamente. Uma gateway API antes do Nginx pode ignorar esse segundo percurso. Uma malha de serviços também precisa de uma política explícita para assumir os controlos.

Cada processo do backend conta em memória por chave do cliente e caminho real sem a cadeia de consulta. Outro ID de recurso no caminho pode ter um contador separado. Métodos com o mesmo caminho e limite podem partilhá-lo. O primeiro pedido contado inicia uma janela de um minuto. Reiniciar limpa os contadores. Processos e réplicas têm quotas separadas.

### Qual IP conta?

- Por predefinição conta a origem da ligação direta. Com `TRUST_PROXY_HEADERS=true` e um endereço válido diferente em `X-Real-IP`, a chave combina ambos os endereços.
- O Nginx incluído substitui `X-Real-IP`. Com outro proxy à frente, inclua em `NGINX_TRUSTED_PROXIES` apenas endereços ou intervalos CIDR de proxies de confiança. Confira os endereços no [registo de auditoria](audit-log.md).
- Mantenha o backend privado. Em acesso direto, `TRUST_PROXY_HEADERS=false` impede o cliente de escolher o endereço encaminhado para a contagem.

Dois funcionários atrás do mesmo NAT podem partilhar dez pedidos de início de sessão por minuto. Após seis e quatro pedidos pelo mesmo proxy e processo do backend, o seguinte nessa janela recebe HTTP 429. Os pedidos bem-sucedidos também contam. As chamadas diretas MCP podem partilhar assim o IP do servidor MCP.

## Quotas integradas

As restantes operações não herdam automaticamente uma quota predefinida.

| Área | Pedidos por minuto |
|---|---|
| Autenticação | 5 por operação para registo, esquecimento e reposição da palavra-passe. 10 para início de sessão. 20 para callback SSO. |
| Diagramas e portais públicos | 20 por callback SSO. No portal, 240 leituras de cartões, 60 de portefólio ou mapa de processos e 120 de fluxo de processo. |
| Sessões MCP | 120 criações, 600 renovações e 60 revogações. Apenas operações de sessão. |
| Automações | 60 para alterar regras, remover suspensões e usar modelos. 30 para execuções, testes, definições e alterações de segredos de webhook. |
| Idiomas personalizados | 30 para catálogo, 10 para instalação ou tradução e 600 para o pacote. |
| Extensões | 30 para o catálogo comunitário e 10 por rota de instalação. |
| Inquéritos | 60 para respostas e cada pré-visualização de custos ou licenças. |

Ao esgotar a quota o backend devolve HTTP 429. Aguarde a janela seguinte sem depender do cabeçalho `Retry-After`. Verifique se a resposta veio do backend ou de um proxy externo antes de mudar o limite.

## Exemplos de configuração

### Docker Compose

Numa instalação autónoma mantenha o valor predefinido no ficheiro `.env` da implementação.

```dotenv
RATELIMIT_ENABLED=true
```

Verificada a cobertura externa, delegue com `RATELIMIT_ENABLED=false` e recrie o backend com o ambiente atualizado. Numa cópia de desenvolvimento temporária execute `python dev/compose.py up` nessa pasta. Reiniciar o contentor não aplica alterações do ambiente Compose.

### Helm

Para delegar numa gateway ou malha de serviços configurada use um booleano no ficheiro de valores de [Kubernetes](kubernetes.md).

```yaml
backend:
  rateLimitEnabled: false
```

Remova duplicados de `RATELIMIT_ENABLED` em `backend.extraEnv`. Aplique os valores na próxima atualização Helm. A opção equivalente é `--set backend.rateLimitEnabled=false`.

## Verificação e reversão

1. Num ambiente isolado confira os diferentes endereços dos clientes e liste os que contornam o proxy de entrada.
2. Com os limites integrados ativos verifique a política externa no navegador e entre serviços. Inclua início de sessão, recuperação da palavra-passe e sessões MCP. Use contas de teste e confirme a origem de HTTP 429 nos registos.
3. Desative as quotas internas só após os controlos passarem. Confirme a aplicação da política externa. Se algum caminho ficar desprotegido, reponha `true` e recrie ou volte a implementar o backend.

Continuam ativos o bloqueio de contas por falhas de autenticação e o limite separado de lotes de escrita das extensões (`EXTENSION_MAX_BATCHES_PER_MINUTE`). O contrato OpenAPI publicado inclui possíveis respostas HTTP 429 em ambas as configurações.
