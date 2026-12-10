# Security Policy

## Supported versions

LearningAgent is under active development and is **not** offered as a production-hosted service from this repository. Security fixes land on the `main` branch.

## Reporting a vulnerability

Please **do not** open a public issue with exploit details, secrets, or user data.

1. Prefer a private channel to the [Agile-Spark](https://github.com/Agile-Spark) maintainers, or open a high-level GitHub Issue without sensitive payloads and ask for a secure follow-up.
2. Include: affected component (`backend` / `frontend` / docs), impact, and reproduction steps you are comfortable sharing privately.
3. We will acknowledge and triage as capacity allows; there is currently no published SLA or bug bounty.

## Safe local development

- Never commit `.env`, API keys, E2B tokens, or production credentials.
- Keep `PERSISTENCE_STRICT=true` on the local full-stack path.
- Sandbox default is E2B; missing `E2B_API_KEY` must fail closed (`SANDBOX_UNAVAILABLE`), not fall back to unisolated execution.
- Treat cookies (`la_session`, `la_csrf`) and CSRF headers as part of the trust boundary for state-changing requests.
