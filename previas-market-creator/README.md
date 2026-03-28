# previas-market-creator

Automated prediction market creation for [Prévias](https://previas.com.br) — the Brazilian prediction market platform.

Creates ~15-20 markets per day by:
1. **Replicating** top-volume [Polymarket](https://polymarket.com) markets adapted for the Brazilian audience
2. **Creating original** markets based on Google Trends BR, RSS feeds, and sports news

## Architecture

Two independent GitHub Actions workflows:

| Workflow | Schedule | Timeout | What it does |
|----------|----------|---------|--------------|
| `generate.yml` | 9h BRT (daily) | 15 min | Collect ideas → Claude API → save pending proposals to Turso DB |
| `submit.yml` | Every 30 min (9h–18h) | 8 min | Claim next pending → Playwright → submit to Prévias form |

State persists in **Turso** (libSQL remote, free tier). Each job is idempotent with atomic proposal claiming.

## Setup

### 1. Prerequisites

- Python 3.11+
- A [Turso](https://turso.tech) account (free tier)
- Anthropic API key
- Prévias account with market creation privileges

### 2. Install

```bash
pip install -e ".[dev]"
playwright install chromium --with-deps
```

### 3. Configure

```bash
cp .env.example .env
# Fill in: PREVIAS_EMAIL, PREVIAS_PASSWORD, ANTHROPIC_API_KEY, TURSO_DATABASE_URL, TURSO_AUTH_TOKEN
```

### 4. Map the Prévias Form (REQUIRED before first run)

```bash
HEADLESS=false python scripts/inspect_form.py
```

This will log in, navigate to the form, and print all selectors.
Update `src/submitter/form_filler.py` → `FORM_SELECTORS` and document in `src/submitter/FORM_MAP.md`.

### 5. Test locally (dry run)

```bash
DRY_RUN=true python -m src.main_generate   # generates proposals, saves to DB
DRY_RUN=true python -m src.main_submit     # claims and logs (no actual submission)
```

### 6. GitHub Actions

Add these Secrets in your repo settings:

| Secret | Description |
|--------|-------------|
| `PREVIAS_EMAIL` | Your Prévias account email |
| `PREVIAS_PASSWORD` | Your Prévias account password |
| `ANTHROPIC_API_KEY` | Claude API key |
| `TURSO_DATABASE_URL` | `libsql://your-db.turso.io` |
| `TURSO_AUTH_TOKEN` | Turso auth token (rotate quarterly) |

### 7. Rollout

1. `DRY_RUN=true` — inspect proposals without submitting
2. `MARKETS_PER_DAY=3` — submit 3/day for a few days, verify quality
3. `MARKETS_PER_DAY=18` — full volume

## Development

```bash
make test    # run tests
make lint    # ruff check + format
make inspect # inspect Prévias form (HEADLESS=false)
```

## Project Structure

```
src/
├── config.py              # env var config
├── main_generate.py       # generate workflow entrypoint
├── main_submit.py         # submit workflow entrypoint
├── collectors/            # data sources (Polymarket, RSS, trends, sports)
├── generator/             # Claude API + Pydantic models
├── submitter/             # Playwright browser automation
├── db/                    # Turso client + schema + tracker
└── utils/                 # logging, notifications
scripts/
└── inspect_form.py        # discovers Prévias form selectors
```
