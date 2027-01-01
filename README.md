# BackYard-GPT

Mobile-first, paper-only multi-agent trading harness. Kai9000 is the trader, Gemini is the permanent supervisor, Cloudflare Workers AI is an on-demand third opinion, and BackYard Core owns execution permission.

## Safety

- PAPER ONLY: no exchange trading API, wallet, withdrawal, or live-order integration.
- Starting virtual equity: USD 100.
- No order without a fresh trusted market quote, valid stop-loss, position sizing and risk checks.
- Gemini supervision is intended to be continuous; missing or stale supervision must block new entries.
- Cloudflare advisor is invoked only by an authorized human and cannot execute orders.
- Never give Kai the admin token or model-provider secrets.

## Run

Python 3.10+; standard library only.

```sh
export BACKYARD_ADMIN_TOKEN='use-a-long-random-secret'
export KAI_API_TOKEN='use-a-different-long-random-secret'
export MARKET_DATA_TOKEN='a-third-independent-secret'
export GEMINI_API_KEY='your-gemini-key'
python app.py
```

Open `/` over HTTPS. Store SQLite data on persistent storage. Configure `BACKYARD_DATA_DIR` and `PORT` as needed.

## Kai9000 entry

Configure Kai as an authenticated HTTP/MCP client:
- Base URL: `https://YOUR-KATABUMP-DOMAIN`
- Header: `Authorization: Bearer $KAI_API_TOKEN`
- `GET /api/kai/status`
- `POST /api/kai/orders`

A separate trusted market-data adapter publishes quotes to `POST /api/market/quotes` using `MARKET_DATA_TOKEN`. Kai must not receive this token. Quotes are rejected after 45 seconds; a quote crossing an open stop automatically closes that simulated position.

Order JSON: `symbol`, `side` (`LONG`/`SHORT`), `qty`, `stop_loss`, optional `source`, optional `client_order_id`.

Kai connects directly through the Streamable HTTP MCP endpoint at `https://backyard2535.fadehost.app/mcp` with `Authorization: Bearer <KAI_API_TOKEN>`. In Kai, open Settings → Tools → MCP Servers → Add MCP Server, add that URL and header, enable it, then refresh tools.

## API

Admin: `GET /api/status`, `/api/logs`, `/api/ledger`; `POST /api/quotes`, `/api/supervisor/check`, `/api/advisor/consult`, `/api/positions/close`, `/api/system/unlock`.

Kai MCP: `POST /mcp` (seven restricted tools); REST fallback: `GET /api/kai/status`, `POST /api/kai/orders`. Market adapter: `POST /api/market/quotes`.

`/healthz` is public. All other API routes require Bearer auth.

## Daily reports and model training

- Authenticated `GET /api/reports/daily` generates and archives a Markdown report under `BACKYARD_DATA_DIR/reports/` (UTC date; optional `?date=YYYY-MM-DD`).
- `GET /api/reports/daily/export?date=YYYY-MM-DD` downloads the Markdown report.
- `GET /api/training/dataset` and `/api/training/dataset/export` expose closed paper outcomes as candidate examples marked `needs_review`.
- Rotating agents must read `MODEL_WELCOME.md`; the evidence-first evaluation/training protocol is in `REPORTING_AND_TRAINING.md`.
- Market quote ticks and periodic equity marks are recorded for daily movement summaries. Reports are also archived automatically at UTC day rollover while the process remains running.

## Current limitations

Market data is not automatically fetched. An independently trusted market adapter must publish bid/ask quotes; orders without fresh quotes are rejected. The current simulator does not yet model funding, partial fills, realistic slippage, liquidation, or venue-specific XAUUSD sessions. This is an early paper-trading prototype, not a production-certified system; validate it before unattended tests. No live trading.