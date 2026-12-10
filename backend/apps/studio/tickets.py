"""Studio Tickets: how many people saw each event on the site and clicked Buy.

Fourvenues sales and buyer lists slot in here once Fourvenues gives us an API key.
"""

from datetime import timedelta

from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from apps.events.models import Event
from apps.sales import stats

from . import charts
from .access import scoped, studio_view
from .views import _when

STILL_ON = timedelta(hours=6)  # same cut-off as the public site's "upcoming"
PAST_WINDOW = timedelta(days=60)


def _rows(events, now):
    totals = stats.event_totals(events)
    return [{"e": e, "when": _when(e, now), **totals[e.pk]} for e in events]


@studio_view("sales.view_eventday")
def overview(request):
    now = timezone.now()
    events = scoped(Event.objects.select_related("city", "venue"), request)
    upcoming = list(events.filter(starts_at__gte=now - STILL_ON).order_by("starts_at"))
    past = list(events.filter(starts_at__lt=now - STILL_ON, starts_at__gte=now - PAST_WINDOW).order_by("-starts_at"))
    ctx = {"nav": "tickets", "upcoming": _rows(upcoming, now), "past": _rows(past, now)}
    return render(request, "studio/tickets.html", ctx)


@studio_view("sales.view_eventday")
def event(request, pk):
    event = get_object_or_404(scoped(Event.objects.select_related("city", "venue"), request), pk=pk)
    days = stats.daily(event)
    month = {"views": sum(d["views"] for d in days), "buy_clicks": sum(d["buy_clicks"] for d in days)}
    ctx = {
        "nav": "tickets",
        "event": event,
        "when": _when(event, timezone.now()),
        "total": stats.event_totals([event])[event.pk],
        "month": month,
        "days": days,
        "chart": charts.day_bars(days),
        "ticket_link": event.ticket_url if event.has_usable_ticket_link else "",
    }
    return render(request, "studio/ticket_event.html", ctx)
