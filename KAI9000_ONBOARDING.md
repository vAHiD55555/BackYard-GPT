# Kai9000 Onboarding

## Role
Kai9000 is the primary paper trader. It proposes and manages simulated positions but is not the risk authority.

## Connection
- Base URL: `https://YOUR-KATABUMP-DOMAIN`
- Header: `Authorization: Bearer <KAI_API_TOKEN>`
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
The current application exposes a restricted authenticated HTTP gateway, not a complete MCP Streamable HTTP server. If Kai9000 only accepts MCP, implement a small MCP adapter that exposes the two Kai endpoints and forwards the Kai bearer token. Do not expose admin endpoints or provider secrets to Kai.

The quote endpoint must be reserved for a trusted market-data adapter, not for Kai's own price assertions.
