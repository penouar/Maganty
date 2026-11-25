from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://maganty:maganty@localhost:5432/maganty"
    jwt_secret: str = "dev-secret-change-me"
    bcrypt_rounds: int = 12
    jwt_minutes: int = 60 * 12
    public_base_url: str = "http://localhost:8000"
    seed_demo_data: bool = True

    # AI model
    model_provider: str = "mock"  # mock | anthropic
    anthropic_api_key: str = ""
    model_name: str = "claude-sonnet-5-5"

    # Providers
    simulate_providers: bool = True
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
    approval_timeout_seconds: int = 15
    cancel_window_seconds: int = 10
    caregiver_confirm_seconds: int = 120
    call_max_tries: int = 3
    call_retry_seconds: int = 10
    false_alarm_cooldown_seconds: int = 300
    simulated_delivery_seconds: int = 3


@lru_cache
def get_settings() -> Settings:
    return Settings()
