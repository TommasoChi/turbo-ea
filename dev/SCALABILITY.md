# Horizontal scalability and high availability

[Architecture overview](ARCHITECTURE.md#architecture-overview) · Design analysis · December 2026

**Keep one backend in production today.** The proxy can route traffic to two replicas. A shared database alone cannot deliver a live update to a browser connected to another process. This assessment is based on the repository configuration. The two-replica scenarios below still need runtime verification.

## Will NGINX use a second backend?

| Change | Where new API requests go |
| --- | --- |
| Add a replica of the Compose service `backend` | Both replicas are eligible once Docker DNS returns both addresses to NGINX. |
| Add a separate service named `backend2` with its own address only | Requests continue to go to `backend`. NGINX has no route to the new name. |
| Deploy the current Helm chart | The Kubernetes Service has one backend replica. The chart rejects `backend.replicaCount`. |
| Future chart with two ready backend pods | The Service can distribute new connections to both matching pods. |

The [NGINX entrypoint](../Dockerfile) resolves `backend:8000` at request time in the default [Compose configuration](../docker-compose.yml). It caches DNS answers for 30 seconds. After expiry, the next lookup can pick up a new address without a proxy restart. NGINX uses round robin across the resolved addresses without session affinity. Consecutive requests from one browser can reach different replicas, with no guaranteed A-B-A-B sequence. An open event stream stays on its original backend until it disconnects. See [NGINX proxy_pass](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass).

In Helm, the [proxy](../charts/turbo-ea/templates/nginx-deployment.yaml) targets a [Kubernetes Service](../charts/turbo-ea/templates/backend-service.yaml). The [Deployment](../charts/turbo-ea/templates/backend-deployment.yaml) fixes the replica count at one and uses `Recreate`. The [values schema](../charts/turbo-ea/values.schema.json) enforces that limit.

## Current deployment

```mermaid
flowchart LR
    U[Browsers] --> N[NGINX]
    N -->|API and live events| A[Backend A]
    A --> DB[(PostgreSQL)]
    A --> F[App data volume]
    A --> M[Local event subscribers, permission cache and counters]
```

## What breaks if we simply add a replica?

```mermaid
sequenceDiagram
    participant M as Mario
    participant A as Backend A
    participant P as PostgreSQL
    participant B as Backend B
    participant L as Luigi
    M->>A: Open a live event stream
    L->>B: Save a card
    B->>P: Commit the change
    P-->>B: Commit succeeds
    B-->>L: Confirm the save
    Note over A,B: Only B sees the local event
    M->>A: Refresh the card
    A->>P: Read the saved card
    P-->>A: Updated values
    A-->>M: Show the change
```

The proxy is omitted here to show which process holds each connection. Mario can read the saved values on refresh even if his live view missed the update.

## Proposed two-replica architecture

```mermaid
flowchart TB
    U[Browsers] --> N[NGINX]
    N --> R[Compose DNS targets or Kubernetes Service]
    R --> A[Backend A]
    R --> B[Backend B]
    A --> DB[(PostgreSQL)]
    B --> DB
    A <--> E[Shared events and permission invalidations]
    B <--> E
    A --> S[Shared counters and file storage]
    B --> S
    J[Coordinated background jobs] --> DB
```

The boxes describe responsibilities. Technology choices remain open. Two backend processes can improve application availability, but the proxy, database, storage and coordination services each need their own recovery plan.

| Area | Evidence today | Work before enabling a second replica |
| --- | --- | --- |
| Startup | A [PostgreSQL advisory lock](../backend/app/services/startup_lock.py) serializes migrations and seeding. | Retain the lock and test overlapping starts. Its scope ends before normal request handling. |
| Live updates | The [event bus](../backend/app/services/event_bus.py) holds subscribers in process memory. | Relay committed events across replicas and preserve visibility checks for each subscriber. |
| Authorization | The [permission service](../backend/app/services/permission_service.py) caches permissions locally. | Invalidate stale decisions across processes and verify revocation on both. |
| Request limits | The [limiter](../backend/app/core/rate_limit.py) maintains local counters. | Share counters and verify client identity through the proxy. |
| Scheduled jobs | Each [application startup](../backend/app/main.py) starts background loops. | Check each job for existing coordination, duplicate effects and recovery after interruption. |
| Files and extensions | Helm mounts a [ReadWriteOnce volume](../charts/turbo-ea/README.md) at `/app/data`. | Verify access across nodes, concurrent writes and consistent extension versions. |
| Database capacity | Each process has its own connection pool. | Budget connections across all replicas and measure headroom under load. |

## Acceptance tests

Use a disposable, isolated stack with synthetic data. Never run these experiments against the protected instance. Record the responding replica for each request in test logs.

| Test | Expected evidence |
| --- | --- |
| Add B while A serves requests | After DNS refresh, new requests reach both A and B without an NGINX restart. Record the actual discovery delay. |
| Write through B while subscribed to A | An authorized browser sees the committed change without a manual refresh. A rollback sends nothing. |
| Revoke permissions through B | A denies the next protected read and sends no further restricted events to the revoked user. |
| Alternate requests between A and B | With the limiter enabled, the configured threshold applies across both. The [standard test fixture](../backend/tests/conftest.py) disables the limiter. |
| Start both replicas and trigger the same scheduled work | Initialization completes safely and each logical job produces one intended result. |
| Upload through A and read through B | The same authorized user retrieves identical bytes. Both replicas use the same extension version. |
| Stop A during traffic | B serves new requests after routing converges. Clients reconnect and recover missed state. Record errors and recovery time. |
| Compare one and two replicas under the same load | Record throughput, error rate, p95 latency and peak database connections before deciding to scale. |
