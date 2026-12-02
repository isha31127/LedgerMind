# LedgerMind Backend Setup

## Prerequisites

- Python >= 3.12
- uv
- PostgreSQL

## Installation

From the backend directory:

    uv sync

## Environment Configuration

Copy the example environment file:

    Copy-Item .env.example .env

Update .env with your local PostgreSQL credentials.

## Verify Configuration

    uv run python -c "from app.core.config import settings; print(settings.app_name)"

## Export Dependencies

    uv export --format requirements.txt --no-hashes --no-emit-project --output-file requirements.txt
