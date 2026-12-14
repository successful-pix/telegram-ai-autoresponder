# Telegram AI Autoresponder

A Telegram userbot with conversation history, multilingual prompts, and ON/OFF controls through a Supabase-connected dashboard.

## AI engine

This project uses **Ollama running locally**. It does not require an OpenRouter API key or a paid AI API.

Default model: `qwen2.5:0.5b`

The computer running the Telegram worker must also be running Ollama. The default Ollama endpoint is `http://127.0.0.1:11434/v1`.

## Requirements

- Python 3.11+
- Telegram API credentials from https://my.telegram.org/apps
- Ollama installed locally
- Supabase URL and service-role key for dashboard controls

## Configure

Copy `.env.example` to `.env` and fill in your own Telegram and Supabase credentials. Never share the contents of `.env`.

Required settings:
- `TELEGRAM_API_ID`
- `TELEGRAM_API_HASH`
- `TELEGRAM_PHONE`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

AI settings (defaults shown):
- `OLLAMA_MODEL=qwen2.5:0.5b`
- `OLLAMA_BASE_URL=http://127.0.0.1:11434/v1`

Optional voice transcription:
- `DEEPGRAM_API_KEY` (leave empty to disable)

## Install and run locally

1. Install Ollama and download the model once:
   `ollama pull qwen2.5:0.5b`
2. Install Python dependencies:
   `python -m pip install -r requirements.txt`
3. Ensure Ollama is running:
   `ollama serve`
4. Start the Telegram worker only after the cloud worker has been stopped and the dashboard shows the bot is OFF:
   `python main.py`

Do not run the same Telegram account's worker in Railway and locally at the same time. Both workers may compete for the same Telegram session.

## Dashboard ON/OFF

The dashboard stores the enabled setting in Supabase. The worker checks that setting before processing messages and again before sending a delayed reply. Keep the bot OFF while testing.

## Important hosting note

Ollama at `127.0.0.1` is local to the computer where it runs. A Railway container cannot use the Ollama service on your Windows computer through this address. To use this no-API-key setup, run the Telegram worker on the Windows computer with Ollama installed; keep the dashboard hosted separately.

## Security

The Telegram session string and Supabase service-role key are secrets. Store them only in local environment variables or a protected hosting environment. Never commit them to GitHub.
