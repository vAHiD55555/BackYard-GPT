# Pre-deployment checklist

- [ ] Configure admin, Kai, and market-data bearer tokens independently.
- [ ] Configure Gemini API key and verify supervisor status is fresh.
- [ ] Configure Cloudflare only if on-demand third opinion is required.
- [ ] Confirm persistent SQLite storage on the host.
- [ ] Configure a trusted market-data adapter; never let Kai publish quotes.
- [ ] Confirm HTTPS before exposing dashboard or agent gateway.
- [ ] Verify PAPER ONLY and no exchange credentials.
- [ ] Run unit tests and inspect all failed workflow jobs.
- [ ] Test stop-loss auto-close, dual-ledger reconciliation, and restart recovery.
