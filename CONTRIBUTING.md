# Contributing

Thanks for considering a contribution to TradePilot.

## Project Scope

TradePilot focuses on local trading discipline, risk checks, watchlist comparison, position review, and journaling. It does not connect to broker accounts, place orders, or provide guaranteed trading signals.

Good contributions include:

- More reliable provider adapters.
- Clearer risk controls and diagnostics.
- UI improvements that make repeated review faster.
- Tests for scoring, trade records, providers, and API routes.
- Documentation that helps users run the project safely.

Please avoid contributions that:

- Add automated order placement.
- Hard-code personal tokens, accounts, holdings, or transaction data.
- Present outputs as investment advice or guaranteed recommendations.
- Depend on data usage that violates a provider's terms.

## Development Checks

Before opening a pull request, run:

```powershell
uv run python -m compileall tradepilot scripts
cd frontend
npm run build
```

## Privacy

When submitting issues or pull requests, remove private positions, transaction records, account equity, API keys, local paths, and screenshots of real trade history.
