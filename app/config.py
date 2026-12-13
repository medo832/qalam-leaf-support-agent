"""Loads settings from .env so the rest of the app reads them from one place."""

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

# Put the .env values into os.environ. Pydantic AI reads GROQ_API_KEY and
# GOOGLE_API_KEY from there automatically when it creates a model.
load_dotenv()


class Settings(BaseSettings):
    # Gmail
    google_client_id: str = "" # Deafult value 
    google_client_secret: str = ""
    google_refresh_token: str = ""

    # Database
    database_url: str = ""

    # Free LLM providers
    groq_api_key: str = ""
    google_api_key: str = ""

    # Models, written as "provider:model-name"
    classifier_model: str = "groq:openai/gpt-oss-20b"
    agent_model: str = "groq:openai/gpt-oss-120b"
    fallback_model: str = ""

    # Poller
    poll_interval_seconds: int = 50

    # Dashboard
    dashboard_username: str = "admin"
    dashboard_password: str = ""


settings = Settings()
