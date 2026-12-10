"""Views and Buy clicks per event, as counted by the public site. Counts only, nothing identifying."""

from datetime import timedelta

from django.db.models import F, Sum
from django.utils import timezone

from apps.events.timezones import to_city_wall_time

from .models import EventDay

FIELDS = ("views", "buy_clicks")


def city_today(event):
    """Today's date in the event's own city."""
    return to_city_wall_time(timezone.now(), event.city).date()


def count(event, field):
    """Add one to today's views or buy_clicks for the event."""
    row, _ = EventDay.objects.get_or_create(event=event, day=city_today(event))
    EventDay.objects.filter(pk=row.pk).update(**{field: F(field) + 1})


def rate(views, clicks):
    """Buy clicks per view as a 0–100 whole number, or None before anyone has seen the event.

    Views count once per browser session and clicks count every click, so it is capped at 100.
    """
    if not views:
        return None
    return min(100, round(clicks / views * 100))


def event_totals(events, days=None):
    """{event_id: {"views", "buy_clicks", "rate"}} for every event, optionally over the last `days` days."""
    rows = EventDay.objects.filter(event__in=events)
    if days:
        rows = rows.filter(day__gt=timezone.localdate() - timedelta(days=days))
    sums = {r["event"]: r for r in rows.values("event").annotate(views=Sum("views"), buy_clicks=Sum("buy_clicks"))}
    out = {}
    for e in events:
        r = sums.get(e.pk, {"views": 0, "buy_clicks": 0})
        out[e.pk] = {"views": r["views"], "buy_clicks": r["buy_clicks"], "rate": rate(r["views"], r["buy_clicks"])}
    return out


def daily(event, days=30):
    """The last `days` days up to today in the event's city, oldest first, with quiet days as zeros."""
    end = city_today(event)
    start = end - timedelta(days=days - 1)
    found = {d.day: d for d in event.days.filter(day__gte=start, day__lte=end)}
    out = []
    for i in range(days):
        day = start + timedelta(days=i)
        hit = found.get(day)
        out.append({"date": day, "views": hit.views if hit else 0, "buy_clicks": hit.buy_clicks if hit else 0})
    return out
