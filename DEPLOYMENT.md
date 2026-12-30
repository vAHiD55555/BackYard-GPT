# KataBump Deployment

1. Deploy this repository as a Python 3.10+ service.
2. Startup command: `python app.py`.
3. Bind to `0.0.0.0`; listen on the platform-provided `PORT` (default 8080).
4. Attach persistent storage and set `BACKYARD_DATA_DIR` to its mount path.
5. Configure secrets in the host environment panel, never in Git:
   - `BACKYARD_ADMIN_TOKEN`
   - `KAI_API_TOKEN`
   - `MARKET_DATA_TOKEN` (separate trusted quote publisher)
   - `GEMINI_API_KEY`
   - `CLOUDFLARE_ACCOUNT_ID`
   - `CLOUDFLARE_API_TOKEN`
6. Put HTTPS in front of the service before allowing remote access.
7. Verify `/healthz`, open `/`, authenticate as admin, and confirm PAPER ONLY.
8. Add a trusted market-data adapter using `POST /api/market/quotes` and `MARKET_DATA_TOKEN`. Quotes older than 45 seconds are rejected.
9. Restart and verify that SQLite balance, positions, events and both ledgers persist.

Never expose an unauthenticated dashboard. Never configure exchange trading keys. KataBump storage persistence and port rules must be confirmed against the actual plan before deployment.
