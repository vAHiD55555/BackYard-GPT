# Kai9000 Onboarding

## Role
Kai9000 is the primary paper trader. It proposes and manages simulated positions but is not the risk authority.

## Connection
In Kai Android/Web app, open **Settings → Tools → MCP Servers → Add MCP Server**:
- Name: `BackYard-GPT`
- URL: `https://backyard2535.fadehost.app/mcp`
- Custom header: `Authorization` = `Bearer <KAI_API_TOKEN>`
- Enable the server and refresh its tool list.

Kai should discover: `get_account_status`, `get_risk_status`, `get_open_positions`, `get_recent_trades`, `get_signal_trust`, `submit_paper_order`, and `close_paper_position`.

The restricted REST endpoints remain available for diagnostics:
- Status: `GET /api/kai/status`
- Submit simulated order: `POST /api/kai/orders`

Example:
```json
{
  "symbol": "BTCUSDT",
  "side": "LONG",
  "qty": "0.00001",
  "stop_loss": "65000",
  "source": "kai9000",
  "client_order_id": "kai-paper-0001"
}
```

Allowed symbols: BTCUSDT, ETHUSDT, SOLUSDT, XAUUSD. Allowed sides: LONG, SHORT. A fresh quote, valid stop, size, leverage, aggregate risk and fresh Gemini review are mandatory.

## Important integration boundary
The application now exposes an authenticated MCP Streamable HTTP endpoint at `/mcp`. Kai's MCP client sends initialize, notifications/initialized, tools/list and tools/call. Only the seven whitelisted tools are exposed. Do not give Kai the admin token, market-data token, Gemini key or Cloudflare token.

Kai cannot publish prices. A separate trusted market-data adapter uses `POST /api/market/quotes` with `MARKET_DATA_TOKEN`; never give this token to Kai.
