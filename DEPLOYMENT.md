# KataBump Deployment

1. Deploy this repository as a Python 3.10+ service.
2. Startup command: `python app.py`.
3. Bind to `0.0.0.0`; listen on the platform-provided `PORT` (default 8080).
4. Attach persistent storage and set `BACKYARD_DATA_DIR` to its mount path (default: repository-root `var/`). Do not rely on an ephemeral container filesystem.
5. Configure secrets in the host environment panel, never in Git:
   - `BACKYARD_ADMIN_TOKEN`
   - `KAI_API_TOKEN`
   - `MARKET_DATA_TOKEN` (separate trusted quote publisher)
   - `GEMINI_API_KEY`
   - `CLOUDFLARE_ACCOUNT_ID`
   - `CLOUDFLARE_API_TOKEN`
6. Create a root-level `.env` from `.env.example` and replace every placeholder with a unique secret. The app reads this file using Python standard library code; alternatively set the same variables in the host environment panel. Never commit the real `.env` file.
7. Put HTTPS in front of the service before allowing remote access.
8. Verify `/healthz`, open `/`, authenticate as admin, and confirm PAPER ONLY.
9. Add a trusted market-data adapter using `POST /api/market/quotes` and `MARKET_DATA_TOKEN`. Quotes older than 45 seconds are rejected.
10. Restart and verify that SQLite balance, positions, events and both ledgers persist. Confirm `var/logs/events.jsonl` continues across restarts.
11. Operational records are written to both SQLite (`var/backyard.sqlite3`, `events` table) and append-only JSONL (`var/logs/events.jsonl`). Daily Markdown reports are archived in `var/reports/YYYY-MM-DD.md`; quote ticks and periodic equity marks feed the daily market/capital summaries. Keep the whole `var/` tree on persistent storage. The journal includes startup/configuration warnings, HTTP mutations/errors, Kai MCP tool outcomes, paper fills/closes, quote updates, Gemini reviews/errors, supervisor heartbeats and risk locks. The dashboard shows recent events, runtime/storage telemetry, and download controls for daily reports and training candidates. Authenticated model onboarding is available at `/api/kai/welcome` for Kai and `/api/agents/welcome` for the administrator. Keep this directory on persistent storage and back it up with the SQLite database.

Never expose an unauthenticated dashboard. Never configure exchange trading keys. KataBump storage persistence and port rules must be confirmed against the actual plan before deployment.

Free plan reminder: KataBump's published free tier has 308 MB RAM, 716 MB disk and a four-day renewal cycle. Set reminders and keep off-host backups of the SQLite database; confirm the public HTTP port/domain mapping in your actual panel before exposing MCP.
