# OpenClaw Windows + WSL2 Setup

These steps prepare the Windows migration environment. They do not, by themselves, prove that the migration is complete.

1. Install OpenClaw inside WSL2 Ubuntu, not native Windows.
2. Run the ScoutScholar FastAPI service and Postgres so they are reachable on localhost from the same WSL2 environment.
3. Put `MODEL_PROVIDER=modelstudio`, `MODELSTUDIO_API_KEY`, and `SCOUTSCHOLAR_SESSION_KEY` in the WSL2 environment before running the prep scripts.
4. Use `docs/openclaw/windows-env-template.md`, `docs/openclaw/windows-canary-checklist.md`, `scripts/windows-preflight.sh`, and `scripts/check-openclaw-bridge.sh` on the Windows machine later as migration-prep artifacts.
5. Keep `SCOUTSCHOLAR_BUILD_MODE=true` and `SCOUTSCHOLAR_SAFE_MODE=true` until one authenticated application lane passes validation end to end on Windows.
6. Treat successful execution of these artifacts as preparation only; migration completion still requires a real Windows canary with operator sign-off.
