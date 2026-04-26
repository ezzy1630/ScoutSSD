# ScoutScholar Obsidian Vault

## Structure
- `00-Profile/` — Your student profile summary (used by AI for essay generation)
- `01-Essays/` — Past essays (used to build your voice profile)
- `02-Scholarships/` — Scholarship notes managed by the pipeline
  - `Active/` — Currently being processed
  - `Submitted/` — Already submitted
  - `Awarded/` — Won!
  - `Rejected/` — Not selected
- `03-VoiceProfile/` — AI-generated voice profile (auto-created)
- `04-Templates/` — Note templates

## Setup
1. Fill in `00-Profile/profile-summary.md` with your real information
2. Add past essays to `01-Essays/` following the template format
3. The pipeline will create scholarship notes in `02-Scholarships/Active/`

## Obsidian Plugin Required
Install the **Local REST API** community plugin:
1. Open Obsidian → Settings → Community Plugins → Browse
2. Search "Local REST API"
3. Install and enable
4. Copy the API key from plugin settings
5. Add the key to your `.env` file as `OBSIDIAN_API_KEY`
