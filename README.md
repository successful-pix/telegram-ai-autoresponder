# Telegram AI Autoresponder

A cloud-hosted Telegram userbot with multilingual replies, conversation history, and ON/OFF controls through a Supabase-connected dashboard.

## AI engine

The worker uses the **OpenAI Responses API**. It does not run Ollama or any other local model server.

Default model: `gpt-6-luna`

You can override the model by setting `OPENAI_MODEL` in Railway.

## Architecture

- **Telegram / Pyrogram** — receives and sends private messages.
- **OpenAI API** — generates conversational replies in the cloud.
- **Supabase** — stores dashboard settings, status, and synced messages.
- **Railway** — runs the always-on Python worker.
- **Vercel** — hosts the Next.js administration dashboard.

Your Windows computer does not need to stay on after the worker is deployed to Railway.

## Required environment variables

Configure these in Railway's service variables. Never commit secrets to GitHub.

- `TELEGRAM_API_ID`
- `TELEGRAM_API_HASH`
- `TELEGRAM_PHONE`
- `SESSION_STRING` — recommended for cloud deployment; use the existing authenticated Pyrogram session string.
- `OPENAI_API_KEY`
- `OPENAI_MODEL` — optional; defaults to `gpt-6-luna`.
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

Optional voice features:

- `DEEPGRAM_API_KEY` — incoming voice transcription.
- `VOICE_REPLY_ENABLED` — enable generated voice replies.
- `TTS_VOICE` — default voice name.

Optional tuning:

- `CONTEXT_WINDOW=6`
- `MAX_MESSAGES_PER_SESSION=6`

See `.env.example` for the complete variable template.

## Deploy the worker to Railway

1. Create or open the Railway project and connect this GitHub repository.
2. Deploy the repository root using the included `Dockerfile`.
3. Add all required variables listed above in the Railway service's Variables tab.
4. Make sure the Telegram session is supplied through `SESSION_STRING`, or attach a persistent Railway volume at `/app/data` and restore the existing session file there.
5. Keep automatic replies OFF in the dashboard while checking the deployment and logs.
6. Confirm the worker reports a heartbeat in the dashboard before enabling replies.

Do not run two workers using the same Telegram account/session at the same time.

## Dashboard

The Next.js dashboard is in `web/` and can be deployed to Vercel. Configure its existing Supabase public URL and anon key environment variables in Vercel. The worker uses the Supabase service-role key only in Railway; never expose it to the browser.

The dashboard controls the worker through the `bot_settings` and `bot_commands` tables. The worker fails closed: automatic replies remain disabled unless the dashboard setting is explicitly ON.

## Conversation history

The worker keeps a local SQLite working history and syncs each user/assistant message to Supabase for the dashboard. For persistence of SQLite counters/history across Railway restarts, attach a Railway volume at `/app/data`. Supabase retains the synced message records independently.

## Install for development

Python 3.11+ is required. Install dependencies with:

```bash
python -m pip install -r requirements.txt
```

For local development, set the same environment variables in a private `.env` file. No Ollama installation or local model process is needed.

## Security

- Keep `OPENAI_API_KEY`, `SESSION_STRING`, `TELEGRAM_API_HASH`, and `SUPABASE_SERVICE_ROLE_KEY` private.
- Do not upload `.env`, Telegram session files, or database files to GitHub.
- OpenAI requests use `store=False`; the application's own conversation history remains in its configured storage.
