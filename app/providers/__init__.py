"""Emergency call provider (context diagram). Release 1: SIMULATED only - no real call to 15 is ever made.
SMS was removed in phase 1: caregivers are notified in the app (see app/notify.py)."""
import itertools
from dataclasses import dataclass
from typing import Protocol

from ..config import Settings, get_settings


@dataclass
class CallResult:
    ok: bool
    sid: str | None
    error: str | None = None
    to: str | None = None


class Provider(Protocol):
    async def place_call(self, to: str, spoken_message: str) -> CallResult: ...


_sim_counter = itertools.count(1)


class SimulatedProvider:
    """Nothing leaves the machine. Keeps an outbox of calls so the demo UI / tests can show them.
    SIM_CALL_FAILURES=n makes the first n call attempts fail (demo of the 3 tries + fallback)."""

    outbox: list[dict] = []
    _call_attempts = 0

    def __init__(self, settings: Settings):
        self.settings = settings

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


_provider: Provider | None = None


def get_provider() -> Provider:
    global _provider
    if _provider is None:
        _provider = SimulatedProvider(get_settings())
    return _provider


def set_provider(p: Provider | None):
    global _provider
    _provider = p
