"""Scheduled lecture times are stored in their original IANA time zone."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit


def instant(record):
    wall = datetime.fromisoformat(record['day']+'T'+record['start'])
    if wall.tzinfo is not None:
        raise ValueError('Enter a local lecture time without an offset.')
    zone = ZoneInfo(record['zone'])
    candidates = {wall.replace(tzinfo=zone, fold=f).astimezone(timezone.utc) for f in (0,1)}
    valid = [t for t in candidates if t.astimezone(zone).replace(tzinfo=None)==wall]
    if len(valid)!=1:
        raise ValueError('This time is ambiguous or does not exist because of daylight saving. Choose another time or UTC.')
    return valid[0]


def validate(record):
    if not record['title'].strip():
        raise ValueError('Enter a lecture title.')
    instant(record)
    url = record['url']
    if url:
        parsed = urlsplit(url)
        if parsed.scheme not in ('http','https') or not parsed.hostname or any(c.isspace() for c in url):
            raise ValueError('Enter a valid HTTP or HTTPS lecture link.')


def upcoming(records, now=None):
    now = now or datetime.now(timezone.utc)
    return sorted((r for r in records if instant(r)>=now),key=instant)


def countdown(record, now=None):
    seconds = max(0,int((instant(record)-(now or datetime.now(timezone.utc))).total_seconds()))
    days, seconds = divmod(seconds,86400)
    hours, seconds = divmod(seconds,3600)
    minutes, seconds = divmod(seconds,60)
    return f'{days}d {hours:02}h {minutes:02}m {seconds:02}s'
