# Security Policy

Turbo EA is self-hosted Enterprise Architecture software. A vulnerability in it can affect the privacy and integrity of operators' architecture data, including credentials stored in admin settings (SSO secrets, SMTP passwords, ServiceNow credentials). Please report potential issues responsibly via the channel below.

## Supported versions

AREA supports the latest minor line of its newest release. Security fixes ship as patches on that line. Older minor lines receive no backports.

## Reporting a vulnerability

**Do not open a public issue for security vulnerabilities.** Use GitHub's private vulnerability advisories:

> **[Open a private security advisory →](https://github.com/TommasoChi/turbo-ea/security/advisories/new)**

Include:

- A description of the issue and its impact.
- Steps or a minimal reproducer.
- The Turbo EA version (`/VERSION` or `GET /api/health`) and deployment shape (bundled compose, external Postgres, dev mode).
- Any logs you can share (with secrets redacted).

If you can't use GitHub Advisories for some reason, reach out via the contact details on the maintainer's GitHub profile.

## Response expectations

We aim to meet the following response times.

- **Acknowledgement:** within 7 days.
- **Mitigation guidance or fix plan:** within 30 days where feasible.
- **Disclosure:** coordinated. We coordinate publication with the patch release and credit the reporter unless they decline.

## Advisories and CVE requests

Prepare an advisory for each confirmed product vulnerability. Publishing an advisory and requesting a CVE each require explicit Owner authorisation. Agents may draft both. They must never publish an advisory or request a CVE automatically. Reporter credit is independent of the CVE decision.

- Request a CVE when a released version, in a default or documented configuration, directly discloses or changes data across an enforced boundary. These boundaries include sign-in, permissions, card visibility and the scope of a published portal.
- Use an advisory alone for inference through counts, order or response times without direct disclosure, residual cases of previously fixed and announced weaknesses, or hardening without a demonstrated boundary crossing.
- If an applicable CVE already exists, cite it and document the affected AREA versions and remediation.
- For issues shared with upstream, coordinate privately before disclosure and agree who will request an identifier when needed. Avoid duplicate requests.
- AREA handles triage, correction and coordinated disclosure for issues specific to the fork under the same criteria.
- For deployment-only configuration issues, follow internal security procedures. Reassess the issue if the documented product configuration is affected.

The numbering authority decides whether to assign a CVE.

## Out of scope

The following are operator responsibilities, not vulnerabilities in Turbo EA itself:

- Misconfigurations of self-hosted deployments — weak `SECRET_KEY`, exposed Postgres, missing TLS termination, default credentials left unchanged.
- Reports against demo/seed data deployments (`SEED_DEMO=true`) — those credentials are public by design.
- Findings in transitive dependencies that don't affect Turbo EA usage paths (we still appreciate the heads-up — please file as a normal issue or discussion if it's not exploitable).
- Social engineering, physical attacks, denial-of-service through resource exhaustion against under-provisioned deployments.

## Supply chain

Released container images on GHCR are signed with [cosign](https://github.com/sigstore/cosign) keyless OIDC and carry a buildkit-generated SPDX SBOM as an OCI referrer. See [`docs/admin/supply-chain.md`](docs/admin/supply-chain.md) for verification commands.
