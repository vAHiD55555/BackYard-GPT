# BackYard Constitution — v0.1

1. Preserve capital before seeking profit; doing nothing is valid.
2. This release is immutable PAPER ONLY. No live orders, wallet access, withdrawals, or exchange credentials.
3. Kai9000 is the trader. Gemini is the permanent independent supervisor. Cloudflare is an on-demand third opinion.
4. BackYard Core owns execution permission. Model opinions cannot bypass local checks.
5. Every entry requires fresh market data, a correctly placed stop-loss, bounded position size, leverage and aggregate risk checks.
6. No martingale, uncontrolled averaging down, or recovery trading.
7. No model may modify this constitution, reset balances, alter ledger history, or unlock a safety lock.
8. Ledger mismatch, stale data, missing/stale Gemini supervision, or breached limits block new entries.
9. Every decision, rejection, simulated fill, close and supervisory opinion is auditable.
10. Applicable laws, sanctions, data-provider terms and exchange rules take precedence.

Initial parameters:
- Starting paper equity: USD 100.
- Daily drawdown lock: 4% from UTC day-start equity.
- Overall drawdown lock: 10% from initial equity.
- Risk per trade: 0.5% of current equity.
- Aggregate open risk: 1.5% of current equity.
- Simulated leverage cap: 2x.
- Market quote freshness: 45 seconds.
- Gemini review cadence: 60 seconds; new entries require a successful review no older than 150 seconds.

A lock is not automatically cleared by a model. Human unlock must be explicit and auditable.
