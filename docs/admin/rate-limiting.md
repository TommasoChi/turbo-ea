# Backend rate limiting

Turbo EA limits selected API requests by IP address by default. Keep
`RATELIMIT_ENABLED=true` unless an external policy already protects every
path to the backend. The switch applies to all built-in SlowAPI quotas at
once. It cannot exempt one IP address or select a per-user mode.

## Where requests are counted

```text
Browser  -> edge Nginx -> backend API -> SlowAPI on selected routes
MCP user -> edge Nginx -> MCP server -> backend API -> same route checks
```

The MCP server normally calls the backend directly. An API gateway in
front of Nginx can therefore miss the second hop. A service mesh must also
have an explicit policy before it can take over these checks.

Each backend process keeps its own counters in memory. A counter uses the
client key and the actual request path, without the query string. A new
resource ID in the path can have a separate counter. Methods with the same
limit on the same path can share one. The first counted request starts a
one-minute window. A restart clears the counters. Multiple workers or
replicas do not share a single quota.

### Which IP address counts?

- By default the backend uses its immediate network peer. When
  `TRUST_PROXY_HEADERS=true` and `X-Real-IP` contains a valid, different
  address, the key combines the peer and that address.
- Bundled Nginx overwrites `X-Real-IP`. If another proxy sits in front,
  set `NGINX_TRUSTED_PROXIES` only to the addresses or CIDR ranges of
  trusted proxies. Check the client addresses in the [audit log](audit-log.md).
- Keep the backend private. If clients reach it directly, set
  `TRUST_PROXY_HEADERS=false` so that clients cannot choose the forwarded
  address used for counting.

For example, two employees behind one office NAT can share the ten login
requests allowed per minute. If one makes six requests and the other makes
four through the same proxy and backend process, the next request in that
window receives HTTP 429. Successful requests also count. Direct MCP calls
can share the MCP server's address in the same way.

## Built-in quotas

The following limits apply per minute to the listed operations. Other
operations do not automatically inherit a default quota.

| Area | Requests per minute |
|---|---|
| Authentication | 5 each for registration, forgot password and password reset. 10 for login. 20 for the SSO callback. |
| Public diagrams and portals | 20 for each SSO callback. Portal reads allow 240 for cards, 60 for the portfolio or process map and 120 for a process flow. |
| MCP sessions | 120 to create, 600 to refresh and 60 to revoke. These limits cover session operations only. |
| Automations | 60 for rule changes, clearing holds and using templates. 30 for runs, test runs, settings and webhook secret changes. |
| Custom languages | 30 for the catalogue, 10 for installation or translation and 600 for the bundle. |
| Extensions | 30 for the community catalogue and 10 for each installation route. |
| Surveys | 60 for responses and each cost or licence preview. |

When a quota is exhausted the backend returns HTTP 429. Pause until the
window resets. Clients should not rely on a `Retry-After` header. Check
whether the response came from the backend or an external proxy before
changing a limit.

## Configuration examples

### Docker Compose

For a standalone installation, keep the default in the deployment's `.env`.

```dotenv
RATELIMIT_ENABLED=true
```

To delegate enforcement after verifying external coverage, set
`RATELIMIT_ENABLED=false` and recreate the backend with the updated
environment. In a disposable development checkout, run
`python dev/compose.py up` from that checkout. Restarting an existing
container alone does not apply a changed Compose environment.

### Helm

To delegate enforcement to a configured gateway or service mesh, use a
boolean in your [Kubernetes](kubernetes.md) values file.

```yaml
backend:
  rateLimitEnabled: false
```

Remove duplicate `RATELIMIT_ENABLED` entries from `backend.extraEnv`.
Apply the values on the next Helm upgrade. The equivalent override is
`--set backend.rateLimitEnabled=false`.

## Verify the change and roll back

1. In an isolated environment, verify that different client addresses
   appear as expected and list any clients that bypass the edge proxy.
2. With the built-in limits still enabled, check the external policy on
   both browser and direct service paths. Include login, password recovery
   and MCP sessions. Use test accounts and verify the source of HTTP 429
   in the relevant logs.
3. Disable the backend quotas only after those checks pass. Confirm that
   external enforcement still works. If any path is uncovered, restore
   `true` and recreate or roll out the backend.

The switch leaves failed-login account lockouts and the separate extension
write-batch limit (`EXTENSION_MAX_BATCHES_PER_MINUTE`) in place. The
published OpenAPI contract still lists possible HTTP 429 responses in both
configurations.
