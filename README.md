# SOL SYSTEM DASHBOARD — V5 PRO upgrade

Separate Flask dashboard project. It does not import or run the Discord bot.

## Features
- Dark charcoal and SOL gold responsive dashboard UI.
- Discord OAuth2 login (`identify guilds`), state validation, session cookie flags, logout, and CSRF validation for state-changing routes.
- Discord guild list filtered in the UI to users with Manage Server or Administrator permission.
- Backend-only bot API key; authenticated config endpoint for bot polling.
- JSON configuration persistence with atomic file replacement and basic input validation.
- Health endpoint at `/health`; optional bot status polling from `BOT_STATUS_URL`.
- Searchable command toggle list.

## Setup
1. Create a Discord application in the Discord Developer Portal.
2. Under OAuth2, add the exact redirect URI: `https://YOUR-DASHBOARD-HOST/oauth/callback`.
3. Set environment variables from `.env.example`: `FLASK_SECRET_KEY`, `BOT_API_KEY`, `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, `DISCORD_REDIRECT_URI`, `CONFIG_FILE`, and `BOT_STATUS_URL`.
4. Use the same `BOT_API_KEY` value in the bot service.
5. Install: `pip install -r requirements.txt`.
6. Local run: `python app.py`. Production: `gunicorn app:app --bind 0.0.0.0:$PORT`.

## Render deployment
- Create a separate **Web Service** from this directory.
- Runtime: Docker (Dockerfile included) or Python.
- Build command for Python: `pip install -r requirements.txt`.
- Start command: `gunicorn app:app --bind 0.0.0.0:$PORT`.
- Attach a persistent disk and set `CONFIG_FILE` to a path on it, e.g. `/var/data/settings.json`.
- Set `COOKIE_SECURE=true` on HTTPS production hosts.
- Configure OAuth redirect URI to match the deployed URL exactly.

## API
- `GET /health` — public dashboard health check.
- `GET /api/bot/config` — bot-only configuration endpoint; requires `X-BOT-KEY`.
- `POST /save` — authenticated dashboard session, JSON body, and `X-CSRF-Token` header.
- `GET /api/bot/status` — authenticated proxy to `BOT_STATUS_URL/health`.

## Important limitations
- The supplied baseline config is global to this bot installation. OAuth guild selection is authorization-aware for display, but per-guild settings and bot-side guild-scoped configuration are not implemented yet.
- Several module toggles are retained for compatibility but do not activate missing bot modules. Specifically: raid protection, leveling, economy, music, reaction roles, giveaways, suggestions, custom commands, and temporary voice channels require implementation before production use.
- Dashboard settings are not a substitute for checking actual Discord role/channel permissions. Bot commands enforce Discord permission decorators where implemented.
- OAuth access tokens are used only during callback to fetch the user and guild list; this version does not store refresh tokens or implement revocation.
