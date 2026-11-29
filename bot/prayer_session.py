"""Ordered prayer session plan: opening prayers -> tradition recitation.

Pure data + pure functions. No discord, no asyncio, no DB.
"""
from __future__ import annotations

from dataclasses import dataclass

from db.models import PrayerType, PRAYER_AUDIO_MAP

#: The community recording that contains The Lord's Prayer ("Our Father") and
#: the two Hawkins prayers. It is BOTH the "Three Daily" slot's recitation and
#: the opener for every other tradition (owner decision, issue #53).
OPENER_FILENAME: str = PRAYER_AUDIO_MAP[PrayerType.THREE_DAILY]

#: Fixed meditative pause between the opening prayers and the recitation.
INTER_SECTION_PAUSE_SECONDS: int = 15

#: Hard cap for a single step wait (finish event + poll fallback).
SESSION_MAX_STEP_SECONDS: int = 3600

#: Watchdog allowance per recitation; the longest recording (Christian) is 11.7 min.
RECITATION_WINDOW_SECONDS: int = 720

#: Watchdog allowance for the opener (2:42 track + the 15 s pause).
OPENER_WINDOW_SECONDS: int = 300

#: Traditions that are preceded by the opening prayers.
OPENER_TRADITIONS: frozenset[PrayerType] = frozenset({
    PrayerType.BUDDHIST,
    PrayerType.CHRISTIAN,
    PrayerType.JEWISH,
    PrayerType.SUFI,
    PrayerType.VEDANTIC,
    PrayerType.THREE_DAILY,
})

#: Never preceded by the opener (owner rule: "all except the 91 psalm").
NO_OPENER_TYPES: frozenset[PrayerType] = frozenset({PrayerType.PSALM_91})

#: Allowed recitation repeats for /start (issue #79); 1 means play once.
REPEAT_CHOICES: tuple[int, ...] = (1, 2, 3, 4, 5)


@dataclass(frozen=True, slots=True)
class SessionStep:
    """One track in a session. `key` is stable for logs and tests."""
    key: str  # "opener" | "recitation"
    prayer_type: PrayerType
    filename: str
    title: str


def session_plan(
    prayer_type: PrayerType, *, with_opener: bool = True, repeat: int = 1
) -> tuple[SessionStep, ...]:
    """Return the ordered steps for one session.

    - psalm_91 is always alone (with_opener is ignored, never an error).
    - three_daily is the opener file once, never twice.
    - the other five traditions are opener -> recitation.
    - repeat (issue #79) plays the recitation 2-5 times; anything else means once.
    """
    if repeat not in REPEAT_CHOICES:
        repeat = 1
    recitation = SessionStep(
        key="recitation",
        prayer_type=prayer_type,
        filename=PRAYER_AUDIO_MAP[prayer_type],
        title=f"{prayer_type.value.title()} Prayer",
    )
    repeats = tuple(
        SessionStep(
            key=f"recitation-{n}",
            prayer_type=prayer_type,
            filename=PRAYER_AUDIO_MAP[prayer_type],
            title=f"{prayer_type.value.title()} Prayer",
        )
        for n in range(2, repeat + 1)
    )
    if prayer_type in NO_OPENER_TYPES or not with_opener:
        return (recitation,) + repeats
    if prayer_type is PrayerType.THREE_DAILY:
        return (SessionStep(
            key="opener",
            prayer_type=PrayerType.THREE_DAILY,
            filename=OPENER_FILENAME,
            title=f"{PrayerType.THREE_DAILY.value.title()} Prayer",
        ),) + repeats
    opener = SessionStep(
        key="opener",
        prayer_type=PrayerType.THREE_DAILY,
        filename=OPENER_FILENAME,
        title=f"{PrayerType.THREE_DAILY.value.title()} Prayer",
    )
    return (opener, recitation) + repeats


def session_expected_seconds(plan: tuple[SessionStep, ...]) -> int:
    """Wall-clock window a session needs (for the scheduler watchdog)."""
    recitations = [step for step in plan if step.key != "opener"]
    if not recitations:  # three_daily: the opener file is the whole session
        return RECITATION_WINDOW_SECONDS
    has_opener = len(recitations) < len(plan)
    return sum(
        RECITATION_WINDOW_SECONDS for _ in recitations
    ) + (OPENER_WINDOW_SECONDS if has_opener else 0)
