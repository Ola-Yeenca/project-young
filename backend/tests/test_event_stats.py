from datetime import timedelta

from django.urls import reverse
from rest_framework.test import APIClient

from api.views import EventBuy, EventSeen
from apps.events.models import Event
from apps.sales import stats
from apps.sales.models import EventDay

from . import factories as f
from .base import HOYTestCase


class EventCountTests(HOYTestCase):
    def setUp(self):
        self.lagos = f.city("Lagos")
        self.event = f.event(self.lagos, title="Rooftop Sessions")
        self.api = APIClient()

    def post(self, name, slug=None):
        # sendBeacon posts text/plain; the body must never be parsed.
        return self.api.post(reverse(name, args=[slug or self.event.slug]), "ignored", content_type="text/plain")

    def test_seen_and_buy_count_today_in_the_city(self):
        for _ in range(2):
            self.assertEqual(self.post("event-seen").status_code, 204)
        self.assertEqual(self.post("event-buy").status_code, 204)
        day = EventDay.objects.get()
        self.assertEqual((day.event, day.day, day.views, day.buy_clicks), (self.event, stats.city_today(self.event), 2, 1))

    def test_unknown_and_unpublished_events_are_404(self):
        self.assertEqual(self.post("event-seen", "no-such-night").status_code, 404)
        self.event.status = Event.Status.DRAFT
        self.event.save()
        self.assertEqual(self.post("event-buy").status_code, 404)
        self.event.status = Event.Status.PUBLISHED
        self.event.save()
        self.lagos.is_active = False
        self.lagos.save()
        self.assertEqual(self.post("event-seen").status_code, 404)
        self.assertFalse(EventDay.objects.exists())

    def test_get_is_not_allowed(self):
        self.assertEqual(self.api.get(reverse("event-seen", args=[self.event.slug])).status_code, 405)
        self.assertEqual(self.api.get(reverse("event-buy", args=[self.event.slug])).status_code, 405)

    def test_throttle_scope(self):
        self.assertEqual(EventSeen.throttle_scope, "eventstats")
        self.assertEqual(EventBuy.throttle_scope, "eventstats")


class SalesStatsTests(HOYTestCase):
    def setUp(self):
        self.valencia = f.city("Valencia")
        self.event = f.event(self.valencia)
        self.quiet = f.event(self.valencia, title="Quiet Night")
        self.today = stats.city_today(self.event)

    def test_event_totals_rate(self):
        EventDay.objects.create(event=self.event, day=self.today, views=200, buy_clicks=30)
        EventDay.objects.create(event=self.event, day=self.today - timedelta(days=1), views=100, buy_clicks=3)
        totals = stats.event_totals([self.event, self.quiet])
        self.assertEqual(totals[self.event.pk], {"views": 300, "buy_clicks": 33, "rate": 11})
        self.assertEqual(totals[self.quiet.pk], {"views": 0, "buy_clicks": 0, "rate": None})

    def test_rate_is_none_without_views_and_capped(self):
        self.assertIsNone(stats.rate(0, 4))
        self.assertEqual(stats.rate(3, 1), 33)
        self.assertEqual(stats.rate(2, 5), 100)

    def test_daily_zero_fills_thirty_days(self):
        EventDay.objects.create(event=self.event, day=self.today, views=5, buy_clicks=2)
        EventDay.objects.create(event=self.event, day=self.today - timedelta(days=40), views=9, buy_clicks=9)
        days = stats.daily(self.event)
        self.assertEqual(len(days), 30)
        self.assertEqual(days[0]["date"], self.today - timedelta(days=29))
        self.assertEqual(days[-1], {"date": self.today, "views": 5, "buy_clicks": 2})
        self.assertEqual(sum(d["views"] for d in days), 5)
