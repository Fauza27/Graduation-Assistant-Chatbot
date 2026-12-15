"""
Pytest configuration and fixtures
"""

import os

import pytest

# Unit tests must never write metrics, sessions, or chat history to the active
# Supabase project loaded from the developer's .env file.
os.environ["ENABLE_REQUEST_METRICS"] = "false"
os.environ["ENABLE_RESEARCH_REVIEW"] = "false"
os.environ["USE_DATABASE_SESSIONS"] = "false"


@pytest.fixture
def mock_settings():
    """Mock settings for testing"""
    from config.settings import Settings

    return Settings(
        _env_file=None,
        open_api_key="test-key",
        supabase_url="https://test.supabase.co",
        supabase_service_key="test-service-key",
        TELEGRAM_BOT_TOKEN="test-bot-token",
        ENVIRONMENT="development",
        retrieval_top_k=5,
        rerank_top_n=3,
    )
