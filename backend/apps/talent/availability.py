"""Which days an artist is already taken, from what the team already enters.

Three sources, three queries:

1. HOY events with the artist on the line-up (published, not cancelled, not drafts). An event counts on
   its start date in its own city, so a Saturday night running past midnight takes only the Saturday.
2. Booking enquiries for the artist that are on hold or confirmed.
3. Dates the team blocked out in Studio.

Reasons are for Studio only. The public API turns this into a plain list of dates.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.enquiries.models import BookingEnquiry
from apps.events.models import Event

EVENT, BOOKING, BLOCKED = "event", "booking", "blocked"


@dataclass(frozen=True)
class Reason:
    kind: str  # EVENT, BOOKING or BLOCKED
    label: str  # event title, enquiry reference and client, or the block's note (may be blank)
    pk: int  # of the event, the enquiry or the block, so Studio can link to it


def window(start, days):
    """The days from ``start`` for ``days`` days, first and last included."""
    return start, start + timedelta(days=days - 1)


def taken_dates(talent, start: date, days: int, exclude_enquiry=None) -> dict[date, list[Reason]]:
    first, last = window(start, days)
    taken: dict[date, list[Reason]] = {}

    def add(day, reason):
        if first <= day <= last:
            taken.setdefault(day, []).append(reason)

    # Widen by a day each side in UTC; the exact local date is checked per event.
    utc_from = timezone.make_aware(datetime.combine(first - timedelta(days=1), time.min), ZoneInfo("UTC"))
    utc_to = timezone.make_aware(datetime.combine(last + timedelta(days=2), time.min), ZoneInfo("UTC"))
    events = (
        Event.objects.filter(lineup=talent, status=Event.Status.PUBLISHED, starts_at__gte=utc_from, starts_at__lt=utc_to)
        .select_related("city")
        .order_by("starts_at")
    )
    for e in events:
        add(e.local_starts_at.date(), Reason(EVENT, e.title, e.pk))

    bookings = BookingEnquiry.objects.filter(
        talent=talent,
        status__in=[BookingEnquiry.Status.HOLD, BookingEnquiry.Status.WON],
        event_date__gte=first,
        event_date__lte=last,
    ).order_by("event_date", "pk")
    if exclude_enquiry is not None:
        bookings = bookings.exclude(pk=exclude_enquiry)
    for b in bookings:
        add(b.event_date, Reason(BOOKING, f"{b.reference} · {b.client_name} ({b.get_status_display().lower()})", b.pk))

    for block in talent.blocks.filter(start__lte=last, end__gte=first):
        day, until = max(block.start, first), min(block.end, last)
        while day <= until:
            add(day, Reason(BLOCKED, block.note, block.pk))
            day += timedelta(days=1)

    return dict(sorted(taken.items()))


def home_today(talent):
    """Today in the artist's home city."""
    return timezone.localdate(timezone=ZoneInfo(talent.city.timezone))


# How far ahead the site shows taken dates. Studio's panel uses the same window, so the team can see
# (and remove) everything the site marks as booked.
WINDOW_DAYS = 121


def unavailable(talent, days=WINDOW_DAYS):
    """Public: taken dates from today for ``days`` days, as ISO strings. Nothing else."""
    return [day.isoformat() for day in taken_dates(talent, home_today(talent), days)]
