"""Phone / notification provider (context diagram). Simulated by default, Twilio when
SIMULATE_PROVIDERS=false."""
import asyncio
import itertools
from dataclasses import dataclass
from typing import Protocol

from ..config import Settings, get_settings


@dataclass
class SendResult:
    ok: bool
    sid: str | None
    status: str  # sent | failed
    error: str | None = None


@dataclass
class CallResult:
    ok: bool
    sid: str | None
    error: str | None = None
    to: str | None = None


class Provider(Protocol):
    async def send_message(self, to: str, body: str) -> SendResult: ...
    async def place_call(self, to: str, spoken_message: str) -> CallResult: ...


_sim_counter = itertools.count(1)


class SimulatedProvider:
    """Nothing leaves the machine. Keeps an outbox so the demo UI / tests can show it."""

    outbox: list[dict] = []
    _call_attempts = 0

    def __init__(self, settings: Settings):
        self.settings = settings

    async def send_message(self, to: str, body: str) -> SendResult:
        sid = f"SIM{next(_sim_counter):06d}"
        SimulatedProvider.outbox.append({"type": "sms", "to": to, "body": body, "sid": sid})
        return SendResult(True, sid, "sent")

    async def place_call(self, to: str, spoken_message: str) -> CallResult:
        SimulatedProvider._call_attempts += 1
        n = SimulatedProvider._call_attempts
        if n <= self.settings.sim_call_failures:
            SimulatedProvider.outbox.append({"type": "call", "to": to, "body": spoken_message, "error": "simulated failure"})
            return CallResult(False, None, "simulated failure", to)
        sid = f"SIMCALL{next(_sim_counter):06d}"
        SimulatedProvider.outbox.append({"type": "call", "to": to, "body": spoken_message, "sid": sid})
        return CallResult(True, sid, None, to)

    @classmethod
    def reset(cls):
        cls.outbox = []
        cls._call_attempts = 0


class TwilioProvider:
    def __init__(self, settings: Settings):
        from twilio.rest import Client

        self.settings = settings
        self.client = Client(settings.twilio_account_sid, settings.twilio_auth_token)

    async def send_message(self, to: str, body: str) -> SendResult:
        def _send():
            kwargs = {"to": to, "from_": self.settings.twilio_from_number, "body": body}
            if self.settings.public_base_url.startswith("https://"):
                kwargs["status_callback"] = f"{self.settings.public_base_url}/webhooks/twilio/sms-status"
            return self.client.messages.create(**kwargs)

        try:
            m = await asyncio.to_thread(_send)
            return SendResult(True, m.sid, "sent")
        except Exception as e:  # network / invalid number / trial restrictions
            return SendResult(False, None, "failed", str(e))

    async def place_call(self, to: str, spoken_message: str) -> CallResult:
        from xml.sax.saxutils import escape

        twiml = f"<Response><Say language='en-US'>{escape(spoken_message)}</Say></Response>"

        def _call():
            return self.client.calls.create(to=to, from_=self.settings.twilio_from_number, twiml=twiml)

        try:
            c = await asyncio.to_thread(_call)
            return CallResult(True, c.sid, None, to)
        except Exception as e:
            return CallResult(False, None, str(e), to)


_provider: Provider | None = None


def get_provider() -> Provider:
    global _provider
    if _provider is None:
        s = get_settings()
        if s.simulate_providers or not (s.twilio_account_sid and s.twilio_auth_token and s.twilio_from_number):
            _provider = SimulatedProvider(s)
        else:
            _provider = TwilioProvider(s)
    return _provider


def set_provider(p: Provider | None):
    global _provider
    _provider = p


def resolve_call_target(emergency_number: str, s: Settings) -> tuple[str, bool]:
    """Safety switch: never dial the real emergency number unless explicitly allowed.
    Returns (number_to_dial, is_real_emergency_number)."""
    if s.emergency_demo_number:
        return s.emergency_demo_number, False
    if s.allow_real_emergency_calls:
        return emergency_number, True
    return emergency_number, False  # will only be dialled by the simulator
