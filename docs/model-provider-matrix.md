# Model Provider Matrix

ScoutScholar uses a cloud-primary routing policy for Browser-Use agents and scrape-time extraction.

| Use case | Budget tier | Primary | Fallbacks | Local fallback |
| --- | --- | --- | --- | --- |
| Browser-Use agent tasks | cheap | `modelstudio/qwen3.5-plus` | `google/gemini-2.5-flash`, `minimax/MiniMax-M2.7` | `mlx/<MLX_MODEL_NAME>` when `SCOUTSCHOLAR_LOCAL_LLM_ENABLED=true` |
| Generic extraction / lighter prompts | cheap | `modelstudio/qwen-turbo` | `google/gemini-2.5-flash-lite` | `mlx/<MLX_MODEL_NAME>` when enabled |

## Environment

- `MODEL_PROVIDER` optionally biases the preferred provider when multiple configured providers are available.
- `MODELSTUDIO_API_KEY` enables the ModelStudio OpenAI-compatible endpoint.
- `GEMINI_API_KEY` enables Gemini direct API fallback.
- `MINIMAX_API_KEY` enables the MiniMax OpenAI-compatible endpoint.
- `SCOUTSCHOLAR_LOCAL_LLM_ENABLED=false` disables the MLX fallback entirely.

## Notes

- Cloud providers are attempted before local MLX by default.
- Browser-Use wrappers use `ChatOpenAI` for OpenAI-compatible providers and `ChatGoogle` for Gemini.
- Scrape-time HTTP extraction uses the same provider order for deterministic fallback behavior.
