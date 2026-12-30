# Configuration

| Variable | Required | Default |
|---|---|---|
| `BACKYARD_ADMIN_TOKEN` | Yes | none |
| `KAI_API_TOKEN` | Yes | none |
| `MARKET_DATA_TOKEN` | Yes for quotes | none |
| `GEMINI_API_KEY` | Required for entries | disabled |
| `GEMINI_MODEL` | No | `gemini-2.5-flash` |
| `CLOUDFLARE_ACCOUNT_ID` | Optional | disabled |
| `CLOUDFLARE_API_TOKEN` | Optional | disabled |
| `CLOUDFLARE_MODEL` | No | `@cf/meta/llama-3.1-8b-instruct` |
| `BACKYARD_DATA_DIR` | No | `./data` |
| `MAX_DAILY_DRAWDOWN` | No | `0.04` |
| `MAX_OVERALL_DRAWDOWN` | No | `0.10` |
| `MAX_TRADE_RISK` | No | `0.005` |
| `MAX_TOTAL_OPEN_RISK` | No | `0.015` |
| `MAX_LEVERAGE` | No | `2` |
| `PORT` | No | `8080` |

Use unique high-entropy tokens. Never commit secrets or place the admin token in Kai's configuration.
