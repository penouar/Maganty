import os
import secrets
from functools import lru_cache

from pydantic import field_validator, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://maganty:maganty@localhost:5432/maganty"
    jwt_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(48))
    bcrypt_rounds: int = 12
    jwt_minutes: int = 60 * 12
    public_base_url: str = "http://localhost:8000"
    seed_demo_data: bool = True

    # AI model
    model_provider: str = "mock"  # mock | anthropic
    anthropic_api_key: str = ""
    model_name: str = ""

    # Providers
    simulate_providers: bool = True
    enable_global_demo_tools: bool = False
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    emergency_demo_number: str = ""
    allow_real_emergency_calls: bool = False
    # demo helper: make the first N simulated call attempts fail to show retries
    sim_call_failures: int = 0

    # Thresholds (SRD FR1) - configurable because they need a doctor's review
    hr_high: int = 120
    hr_low: int = 40
    hr_sustain_seconds: int = 30
    spo2_low: int = 92

    # Agent limits (System Design section 4)
    max_questions: int = 5
    max_steps: int = 20
    max_check_in_seconds: int = 90
    answer_timeout_seconds: int = 15
    speech_pause_max_seconds: int = 30  # voice: the no-answer countdown pauses while the patient speaks, max 30 s per check-in
    approval_timeout_seconds: int = 15
    cancel_window_seconds: int = 10
    caregiver_confirm_seconds: int = 120
    call_max_tries: int = 3
    call_retry_seconds: int = 10
    false_alarm_cooldown_seconds: int = 300
    simulated_delivery_seconds: int = 3


    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, v: str) -> str:
        # Hosts like Render give "postgres://..." or "postgresql://..."; SQLAlchemy async needs the asyncpg driver.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+asyncpg://" + v[len(prefix):]
        return v

    @field_validator("public_base_url")
    @classmethod
    def _render_url(cls, v: str) -> str:
        # On Render, use the service's public https URL for the links in SMS messages.
        ext = os.environ.get("RENDER_EXTERNAL_URL")
        return ext.rstrip("/") if ext and v.startswith("http://localhost") else v.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
