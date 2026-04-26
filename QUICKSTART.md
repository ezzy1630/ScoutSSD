# ScoutScholar - Quick Start Guide

Autonomy-first scholarship discovery, verification, preparation, and human-gated submission system.

## Prerequisites

- macOS with Apple Silicon
- Docker Desktop
- Python 3.11+
- Node.js 18+ for the dashboard

## Step-by-Step Setup

### 1. Configure Environment

```bash
cp .env.example .env
```

Edit `.env` and fill in your keys:
- `GOOGLE_API_KEY` - Get from https://aistudio.google.com/apikey
- `OPENROUTER_API_KEY` - Get from https://openrouter.ai/keys
- `OBSIDIAN_API_KEY` - From the Obsidian Local REST API plugin
- `SCOUTSCHOLAR_OPERATOR_TOKEN` - Shared secret for dashboard/API control routes

### 2. Set Up Obsidian

1. Open Obsidian and create a vault pointing to `obsidian-vault/` in this repo
2. Settings -> Community Plugins -> Browse -> search "Local REST API"
3. Install and enable it
4. Copy the API key from plugin settings into `.env` as `OBSIDIAN_API_KEY`
5. Fill in your profile at `obsidian-vault/00-Profile/profile-summary.md`
6. Add past essays to `obsidian-vault/01-Essays/` for voice profiling

### 3. Download the Local AI Model

```bash
./scripts/download-model.sh
```

This downloads Phi-4 14B MLX 4-bit to `mlx-models/`.

### 4. Start Docker Services

```bash
docker compose up -d
```

This starts PostgreSQL, n8n, Browser-Use, and the dashboard.

### 5. Start the MLX Model Server

```bash
./scripts/start-mlx.sh
```

This serves the local model at `http://localhost:8080`.

### 6. Install Dashboard Dependencies

```bash
cd dashboard
npm install
npm run dev
```

Dashboard runs at `http://localhost:3001`.

### 7. Import n8n Workflows

1. Open n8n at `http://localhost:5678`
2. Complete the setup wizard
3. Import the workflows from `n8n-workflows/`
4. Configure PostgreSQL credentials in n8n:
   - Host: `postgres`
   - Port: `5432`
   - Database: `scoutscholar`
   - User: `scoutscholar`
   - Password: from `.env`
5. Activate the workflows

### 8. Run Voice Profiler

1. Add 2-5 past essays to `obsidian-vault/01-Essays/` as `.md` files
2. In n8n, open the `voice_profiler` workflow
3. Click "Test workflow"
4. Check `obsidian-vault/03-VoiceProfile/voice-profile.json`

The profiler uses GPT-4o and requires `OPENAI_API_KEY` in `.env`.

## Verification

```bash
docker compose ps
curl http://localhost:8001/health
curl http://localhost:8080/v1/models
curl http://localhost:3001
```

## Daily Operation

1. The browser-use supervisor discovers and refreshes scholarship sources.
2. The system verifies a real application target instead of trusting a listing page.
3. No-essay verified items can enter the batch-approval lane.
4. Essay-bearing or higher-attention items enter the individual review lane.
5. Auto-submit only uses verified live application targets.

## Safety Defaults

- Auto-submit is disabled by default
- Listing pages and aggregator category pages are not treated as verified application targets
- Max 8 submissions per day
- 4-hour gap between submissions to the same platform
- Every form is screenshotted before submission
- All drafts go to Obsidian for review first

## Cutover Reset

After major orchestration changes, clear old runtime data before trusting new results:

```bash
./scripts/reset_operational_data.sh
```

This resets scholarships, preparations, drafts, submissions, source sessions, and runtime state while preserving the Obsidian profile and essay corpus.

## Files Reference

| Path | Description |
|------|-------------|
| `.env` | Your secrets and config |
| `docker-compose.yml` | Docker service definitions |
| `db/init.sql` | PostgreSQL schema |
| `browser-use/` | Browser automation service |
| `dashboard/` | Next.js dashboard |
| `n8n-workflows/` | Importable workflow JSON files |
| `obsidian-vault/` | Scholarship knowledge base |
| `mlx-models/` | Local AI model files |
| `source_configs/` | Scraper source configurations |
| `scripts/` | Setup and helper scripts |
| `logs/` | Runtime logs |
