# Contributing to ScoutSSD

Thank you for your interest in contributing! Here are some guidelines to get started.

## Development Setup

1. Fork the repository and clone your fork
2. Copy `.env.example` to `.env` and fill in your values
3. Run `docker compose up -d` to start PostgreSQL
4. Run `./scripts/setup.sh` to initialize the database schema

## Code Style

- **Python:** Follow PEP 8. Use type hints. Keep functions focused.
- **TypeScript/React:** Follow the existing ESLint config. Use functional components with hooks.
- **Shell scripts:** Use `set -euo pipefail`. Prefer environment variables over hardcoded paths.
- **Tests:** Write tests for new functionality. Run existing tests before submitting PRs.

## Pull Request Process

1. Create a feature branch from `main`
2. Make your changes with clear, descriptive commits
3. Add tests for any new functionality
4. Ensure all existing tests pass
5. Submit a PR with a description of what changed and why

## Security

**Never commit real API keys, passwords, or personal data.** The `.env` file is gitignored. If you accidentally commit a secret, see [SECURITY.md](SECURITY.md) for reporting instructions.

## Questions?

Open an issue on GitHub for bugs, feature requests, or questions.
