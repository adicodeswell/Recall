# Recall Backend

Source-grounded active recall and conceptual diagnostic FastAPI backend.

## Phase 0 Setup

1. Copy `.env.example` to `.env` and configure settings as needed.
2. Sync dependencies with `uv sync`.
3. Run the development server:
   ```bash
   uv run uvicorn app.main:app --reload
   ```
4. Run tests:
   ```bash
   uv run pytest
   ```
