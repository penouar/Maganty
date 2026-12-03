import os
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://maganty:maganty@localhost:5432/maganty"
    jwt_secret: str = "dev-secret-change-me"
    bcrypt_rounds: int = 12
    access_minutes: int = 15  # short-lived access token; the refresh token (httpOnly cookie) renews it
    refresh_days: int = 30  # sliding: every refresh rotates the token and restarts the 30 days
    refresh_reuse_grace_seconds: int = 30  # two tabs refreshing at once is not an attack
    login_max_failures: int = 5  # per account, then locked
    lockout_minutes: int = 15
    rate_login_per_ip: int = 30  # attempts per 5 minutes per IP address (in-memory, per process)
    rate_register_per_ip: int = 10  # per hour
    rate_forgot_per_ip: int = 5  # per hour
    reset_token_minutes: int = 30
    public_base_url: str = "http://localhost:8000"
    seed_demo_data: bool = True

    # AI model
    model_provider: str = "mock"  # mock | anthropic
    anthropic_api_key: str = ""
    model_name: str = "claude-sonnet-5-5"
    model_effort: str = "low"  # low | medium | high: lower = faster (PRD: recommendation within 5 s)
    model_timeout_seconds: float = 8.0  # per call; also capped by what is left of the 90 s check-in
    model_max_tokens: int = 2048
    # Anthropic server-side refusal fallback (beta) on models that support it - see README; false = off
    model_server_fallback: bool = True
    timezone: str = "Africa/Casablanca"  # for "time of day" sent to the model

    # Personal baseline (pending clinical review)
    baseline_days: int = 14
    baseline_min_readings: int = 5

    log_format: str = "text"  # text | json (one JSON object per line)
    log_level: str = "INFO"

    # development | staging | production. Production always switches the developer tools off.
    app_env: str = "development"
    # Developer tools: watch simulator (/dev), skip waiting, reset, call log. The emergency call is ALWAYS simulated.
    dev_tools: bool = False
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
    speech_pause_max_seconds: int = 30  # total pause of the countdown while speaking, per check-in
    voice_min_confidence: float = 0.5  # below this a spoken answer counts as "not sure"
    approval_timeout_seconds: int = 15
    cancel_window_seconds: int = 10
    caregiver_confirm_seconds: int = 120
    call_max_tries: int = 3
    call_retry_seconds: int = 10
    false_alarm_cooldown_seconds: int = 300
    sse_heartbeat_seconds: int = 15

    # Phase F - reminders (pending clinical review: how long before a dose counts as missed, when to tell caregivers)
    reminder_missed_minutes: int = 60      # a dose not confirmed within this time (after "Later" too) is missed
    reminder_snooze_minutes: int = 30      # "Later"
    missed_doses_alert: int = 2            # this many missed doses in a row -> the caregivers are told (in-app)
    restriction_reminder_time: str = "09:00"  # daily reminder of the plan's restrictions (local time)
    # Phase F - implausible readings are measured again before anything happens (pending clinical review)
    implausible_hr_low: int = 30
    implausible_hr_high: int = 220
    implausible_spo2: int = 70
    implausible_jump_bpm: int = 60         # vs a reading less than 15 s earlier
    remeasure_window_seconds: int = 60     # a second odd reading inside this window starts the check-in anyway
    stale_reading_seconds: int = 120       # a reading sent late (offline queue) older than this is stored, not acted on
    offline_max_hours: int = 24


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


    @property
    def dev_tools_enabled(self) -> bool:
        return self.dev_tools and self.app_env != "production"

    @property
    def demo_enabled(self) -> bool:
        """Demo accounts (known password, one-tap login) never exist in production mode."""
        return self.seed_demo_data and self.app_env != "production"

    @property
    def cookie_secure(self) -> bool:
        return self.app_env != "development"

    @property
    def show_reset_link(self) -> bool:
        """Class version of 'forgot password': no email provider yet, so outside production the reset link is
        shown on screen. In production it is never shown or logged (it would let anyone reset any account)."""
        return self.app_env != "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
