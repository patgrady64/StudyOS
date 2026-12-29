"""Scheduled lecture times are stored in their original IANA time zone."""
from datetime import date, datetime, timedelta, timezone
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


def occurrences(record, until, interval=1, weekdays=None):
    """Expand a bounded weekly schedule into independently editable lectures."""
    first = date.fromisoformat(record['day'])
    last = date.fromisoformat(until)
    if interval not in (1, 2) or last < first or (last-first).days > 366:
        raise ValueError('Choose an end date within one year of the first lecture.')
    days = set(weekdays if weekdays is not None else [first.weekday()])
    if not days or not days <= set(range(7)):
        raise ValueError('Select at least one weekday.')
    anchor = first - timedelta(days=first.weekday())
    result = []
    current = first
    while current <= last:
        if current.weekday() in days and ((current-anchor).days//7)%interval == 0:
            item = dict(record, day=current.isoformat())
            validate(item)
            result.append(item)
        current += timedelta(days=1)
    if not result:
        raise ValueError('No lectures fall within the selected dates.')
    return result
