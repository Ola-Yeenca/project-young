from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse

from apps.events.models import Event
from apps.sales import stats
from apps.sales.models import EventDay

from . import factories as f
from .base import HOYTestCase

User = get_user_model()


class StudioTicketsTests(HOYTestCase):
    def setUp(self):
        self.valencia, self.lagos = f.city("Valencia"), f.city("Lagos")
        self.night = f.event(self.valencia, title="Afrobeats Night", sold_percent=40)
        self.old = f.event(self.valencia, title="Summer Closing", days=-20)
        self.lagos_night = f.event(self.lagos, title="HOY Live Lagos")
        EventDay.objects.create(event=self.night, day=stats.city_today(self.night), views=120, buy_clicks=18)
        self.boss = User.objects.create_superuser("boss", "boss@hoy.example", "a-long-password-1")

    def test_anonymous_is_sent_to_login(self):
        for url in (reverse("studio:tickets"), reverse("studio:ticket_event", args=[self.night.pk])):
            r = self.client.get(url)
            self.assertRedirects(r, reverse("studio:login") + f"?next={url}", fetch_redirect_response=False)

    def test_staff_need_the_view_permission(self):
        intern = User.objects.create_user("intern", password="a-long-password-1", is_staff=True)
        self.client.force_login(intern)
        self.assertEqual(self.client.get(reverse("studio:tickets")).status_code, 403)
        self.assertEqual(self.client.get(reverse("studio:ticket_event", args=[self.night.pk])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("studio:overview")), reverse("studio:tickets"))
        intern.user_permissions.add(Permission.objects.get(codename="view_eventday"))
        intern = User.objects.get(pk=intern.pk)
        self.client.force_login(intern)
        self.assertEqual(self.client.get(reverse("studio:tickets")).status_code, 200)

    def test_hoy_team_group_can_open_tickets(self):
        from django.contrib.auth.models import Group

        from apps.core.roles import TEAM_GROUP, sync_team_group

        sync_team_group()
        member = User.objects.create_user("crew", password="a-long-password-1", is_staff=True)
        member.groups.add(Group.objects.get(name=TEAM_GROUP))
        self.client.force_login(member)
        self.assertEqual(self.client.get(reverse("studio:tickets")).status_code, 200)
        self.assertContains(self.client.get(reverse("studio:overview")), reverse("studio:tickets"))

    def test_list_shows_upcoming_then_recent_past_with_numbers(self):
        self.client.force_login(self.boss)
        r = self.client.get(reverse("studio:tickets"))
        self.assertContains(r, "Fourvenues sales aren't connected yet")
        html = r.content.decode()
        self.assertLess(html.index("Afrobeats Night"), html.index("Summer Closing"))
        self.assertIn("<b>120</b><small>views</small>", html)
        self.assertIn("<b>15%</b>", html)
        self.assertIn("40%", html)
        self.assertIn(reverse("studio:ticket_event", args=[self.night.pk]), html)

    def test_past_events_older_than_sixty_days_drop_off(self):
        f.event(self.valencia, title="Ancient Night", days=-90)
        self.client.force_login(self.boss)
        self.assertNotContains(self.client.get(reverse("studio:tickets")), "Ancient Night")

    def test_empty_state(self):
        EventDay.objects.all().delete()
        Event.objects.all().delete()
        self.client.force_login(self.boss)
        self.assertContains(self.client.get(reverse("studio:tickets")), "No events to count yet")

    def test_event_page_has_kpis_chart_and_buyers_placeholder(self):
        self.client.force_login(self.boss)
        r = self.client.get(reverse("studio:ticket_event", args=[self.night.pk]))
        self.assertContains(r, "Afrobeats Night")
        self.assertContains(r, 'class="bars"')
        self.assertContains(r, "View as table")
        self.assertContains(r, "utm_campaign")
        self.assertContains(r, self.night.slug)
        self.assertContains(r, "Buyer names and emails will appear here once Fourvenues is connected.")
        self.assertContains(r, reverse("studio:event_edit", args=[self.night.pk]))
        self.assertContains(r, "Open ticket page")

    def test_event_page_with_no_counts_yet(self):
        self.client.force_login(self.boss)
        r = self.client.get(reverse("studio:ticket_event", args=[self.old.pk]))
        self.assertContains(r, "No views yet")
        self.assertContains(r, "No views or Buy clicks in this period.")

    def test_city_scope_hides_other_cities(self):
        self.client.force_login(self.boss)
        self.client.get(reverse("studio:scope", args=["lagos"]))
        r = self.client.get(reverse("studio:tickets"))
        self.assertContains(r, "HOY Live Lagos")
        self.assertNotContains(r, "Afrobeats Night")
        self.assertEqual(self.client.get(reverse("studio:ticket_event", args=[self.night.pk])).status_code, 404)

    def test_event_form_links_to_tickets(self):
        self.client.force_login(self.boss)
        r = self.client.get(reverse("studio:event_edit", args=[self.night.pk]))
        self.assertContains(r, reverse("studio:ticket_event", args=[self.night.pk]))
        self.assertNotContains(self.client.get(reverse("studio:event_new")), "View tickets")

    def test_deleting_an_event_removes_its_counts(self):
        self.client.force_login(self.boss)
        r = self.client.post(reverse("studio:event_edit", args=[self.night.pk]), {"action": "delete"}, follow=True)
        self.assertContains(r, "Deleted Afrobeats Night.")
        self.assertFalse(Event.objects.filter(pk=self.night.pk).exists())
        self.assertFalse(EventDay.objects.filter(event_id=self.night.pk).exists())

    def test_chart_has_thirty_days_and_monday_labels(self):
        from apps.studio import charts

        days = stats.daily(self.night)
        chart = charts.day_bars(days)
        self.assertEqual(len(chart["cols"]), 30)
        self.assertEqual(chart["top"], 120)
        self.assertEqual(chart["cols"][-1]["vh"], chart["height"])
        quiet = charts.day_bars([{**d, "views": 0, "buy_clicks": 0} for d in days])
        self.assertEqual(quiet["top"], 0)
        self.assertTrue(all(c["vh"] == 0 and c["kh"] == 0 for c in quiet["cols"]))
        labelled = [c for c in chart["cols"] if c["label"]]
        self.assertTrue(labelled and all(c["date"].weekday() == 0 for c in labelled))


class OverviewTicketsCardTests(HOYTestCase):
    def setUp(self):
        valencia = f.city("Valencia")
        self.night = f.event(valencia, title="Afrobeats Night")
        EventDay.objects.create(event=self.night, day=stats.city_today(self.night), views=7, buy_clicks=1)
        self.client.force_login(User.objects.create_superuser("boss", "boss@hoy.example", "a-long-password-1"))

    def test_tickets_card_replaces_recent_activity(self):
        html = self.client.get(reverse("studio:overview")).content.decode()
        self.assertNotIn("Recent activity", html)
        self.assertIn("Open tickets", html)
        self.assertIn(reverse("studio:ticket_event", args=[self.night.pk]), html)
        self.assertIn("<b>7</b><small>views</small>", html)
        self.assertIn("<b>1</b><small>Buy click</small>", html)

    def test_copy_counts_read_naturally(self):
        html = self.client.get(reverse("studio:overview")).content.decode()
        self.assertIn('<span class="tag">1 event</span>', html)
        self.assertNotIn(">1 events<", html)
        self.assertIn("<small>event</small>", html)
        self.assertIn("1 live<", html)
        self.assertNotIn("0 draft", html)
        self.assertIn('<span class="delta flat">No change</span>', html)
