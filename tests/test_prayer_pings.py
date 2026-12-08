"""Issue #81: /pingme storage and the scheduler DM hook."""
from __future__ import annotations

import asyncio
from datetime import datetime, time
from unittest.mock import patch

import pytz

from bot.prayer_scheduler import PrayerScheduler
from db.database import Database
from db.models import PrayerType
from db.prayers import ping_recipients, set_prayer_ping, upsert_schedule


def test_ping_store_and_scheduler_fire():
    with Database(":memory:") as db:
        set_prayer_ping(db, "g", "u1", "all", 10)
        set_prayer_ping(db, "g", "u1", "christian", 10)  # overlap: u1 holds both rows
        set_prayer_ping(db, "g", "u2", "christian", 10)
        assert sorted(ping_recipients(db, "g", "christian", 10)) == ["u1", "u2"]  # u1 once
        assert ping_recipients(db, "g", "sufi", 10) == ["u1"]
        set_prayer_ping(db, "g", "u2", "christian", 10, enabled=False)
        assert ping_recipients(db, "g", "christian", 10) == ["u1"]
        set_prayer_ping(db, "g", "u1", "all", 10, enabled=False)  # clears u1's christian row too
        assert ping_recipients(db, "g", "christian", 10) == []
        assert ping_recipients(db, "g", "sufi", 10) == []

        upsert_schedule(db, "g", 0, PrayerType.CHRISTIAN, time(12, 5))
        pings: list[int] = []

        async def on_ping(_guild_id, _prayer_type, minutes):
            pings.append(minutes)

        async def play(*_args):
            return True

        scheduler = PrayerScheduler(db, play, "g")
        scheduler.on_ping = on_ping
        for hhmm in ((11, 35), (11, 36), (11, 50), (11, 55), (12, 0), (12, 0)):
            with patch("bot.prayer_scheduler.datetime") as mock_dt:
                mock_dt.now.return_value = datetime(2024, 1, 1, *hhmm, tzinfo=pytz.utc)  # Monday
                asyncio.run(scheduler._check_and_play())
        assert pings == [30, 15, 10, 5]
