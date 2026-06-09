# Security Policy

TradePilot is designed to run locally. Please treat local configuration and database files as private.

## Sensitive Data

Do not commit:

- `.env` or `.env.*` files containing API keys, tokens, passwords, model-provider credentials, or account assumptions.
- DuckDB files under `data/`.
- Logs that may contain stock records, request traces, errors, or local paths.
- Screenshots that show real trades, account balances, broker pages, personal notes, or private watchlists.

## Reporting Security Issues

If you find a security issue, please open a private report if the repository host supports it. If private reporting is unavailable, open an issue with a minimal description and avoid posting secrets, exploit details, or private data publicly.

## Local Secrets

Use `.env.example` as the template, then put real values in `.env` only. Rotate any token immediately if it was ever committed or shared.

## Trading Data

Trade records and local databases are personal financial data. They are intentionally ignored by Git. Before publishing forks, demos, screenshots, or bug reports, remove or anonymize trade history, position costs, quantities, account size, and free-form notes.
