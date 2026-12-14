"""Booking details, availability and the line between what the team sees and what the site shows."""

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.roles import TEAM_GROUP, sync_team_group
from apps.enquiries.models import BookingEnquiry
from apps.events.models import Event
from apps.talent import availability
from apps.talent.models import TalentBlock

from . import factories as f
from .base import HOYTestCase

User = get_user_model()

RIDER = "RIDER-SECRET green room, 6 towels"
BLOCK_NOTE = "BLOCK-SECRET other agency"
CLIENT = "CLIENT-SECRET Ltd"
CLIENT_EMAIL = "client-secret@example.com"
NOTES = "NOTES-SECRET quote 1,200"


def enquiry(talent, day, status=BookingEnquiry.Status.HOLD, **kw):
    defaults = dict(
        client_name="Ada",
        email="ada@example.com",
        event_location="Lekki",
        event_type="private",
        expected_audience="lt100",
    )
    defaults.update(kw)
    return BookingEnquiry.objects.create(talent=talent, event_date=day, status=status, **defaults)


def local_event(talent, day, hour=22, title="Afrobeats Night", hours=None, **kw):
    """A published event starting at ``hour`` on ``day`` in the talent's city, optionally lasting ``hours``."""
    city = talent.city
    starts = datetime(day.year, day.month, day.day, hour, 0, tzinfo=ZoneInfo(city.timezone))
    slug = f"{title.lower().replace(' ', '-')}-{day:%m%d}-{hour}"
    ends = starts + timedelta(hours=hours) if hours else None
    e = f.event(city, f.venue(city, f"Venue {slug}"), title=title, starts_at=starts, ends_at=ends, slug=slug, **kw)
    e.lineup.add(talent)
    return e


class AvailabilityTests(HOYTestCase):
    def setUp(self):
        self.vlc = f.city("Valencia")
        self.dj = f.talent(self.vlc, "DJ Tolu")
        self.today = availability.home_today(self.dj)

    def day(self, n):
        return self.today + timedelta(days=n)

    def test_merges_events_bookings_and_blocks_with_reasons(self):
        e = local_event(self.dj, self.day(3), title="Sunset Session")
        hold = enquiry(self.dj, self.day(5), client_name="Bola")
        won = enquiry(self.dj, self.day(5), status=BookingEnquiry.Status.WON, client_name="Chi")
        block = TalentBlock.objects.create(talent=self.dj, start=self.day(8), end=self.day(10), note="Holiday")

        taken = availability.taken_dates(self.dj, self.today, 30)

        self.assertEqual(list(taken), [self.day(3), self.day(5), self.day(8), self.day(9), self.day(10)])
        self.assertEqual(taken[self.day(3)], [availability.Reason("event", "Sunset Session", e.pk)])
        self.assertEqual([r.pk for r in taken[self.day(5)]], [hold.pk, won.pk])
        self.assertIn("Bola", taken[self.day(5)][0].label)
        self.assertIn(hold.reference, taken[self.day(5)][0].label)
        self.assertEqual(taken[self.day(9)], [availability.Reason("blocked", "Holiday", block.pk)])

    def test_cancelled_and_draft_events_and_open_or_lost_enquiries_do_not_count(self):
        local_event(self.dj, self.day(2), title="Called Off", status=Event.Status.CANCELLED)
        local_event(self.dj, self.day(3), title="Still Draft", status=Event.Status.DRAFT)
        other = f.talent(self.vlc, "MC Nene", category="host")
        local_event(other, self.day(4), title="Not Theirs")
        for i, status in enumerate(["new", "in_progress", "waiting", "quoted", "lost", "closed", "spam"]):
            enquiry(self.dj, self.day(6 + i), status=status)
        self.assertEqual(availability.taken_dates(self.dj, self.today, 30), {})

    def test_event_counts_on_its_local_start_date_only(self):
        lagos = f.city("Lagos")
        dj = f.talent(lagos, "DJ Kayz")
        today = availability.home_today(dj)
        day = today + timedelta(days=4)
        # 00:30 in Lagos is 23:30 UTC the day before: only the local date counts.
        e = local_event(dj, day, hour=0, title="Late Start")
        self.assertNotEqual(e.starts_at.astimezone(ZoneInfo("UTC")).date(), day)
        # Runs past midnight: the next morning stays free.
        local_event(dj, day + timedelta(days=2), hour=23, title="All Nighter", hours=7)
        self.assertEqual(list(availability.taken_dates(dj, today, 30)), [day, day + timedelta(days=2)])

    def test_window_edges(self):
        TalentBlock.objects.create(talent=self.dj, start=self.day(-5), end=self.day(1), note="Before")
        TalentBlock.objects.create(talent=self.dj, start=self.day(9), end=self.day(15), note="After")
        enquiry(self.dj, self.day(-1))
        enquiry(self.dj, self.day(10))
        local_event(self.dj, self.day(10), title="Too Late")
        taken = availability.taken_dates(self.dj, self.today, 10)  # today to day 9
        self.assertEqual(list(taken), [self.day(0), self.day(1), self.day(9)])

    def test_exclude_enquiry(self):
        e = enquiry(self.dj, self.day(5))
        self.assertEqual(availability.taken_dates(self.dj, self.day(5), 1, exclude_enquiry=e.pk), {})

    def test_block_end_cannot_be_before_start(self):
        with self.assertRaises(ValidationError):
            TalentBlock(talent=self.dj, start=self.day(5), end=self.day(4)).full_clean()
        TalentBlock(talent=self.dj, start=self.day(5), end=self.day(5)).full_clean()

    def test_few_queries(self):
        for n in range(5):
            local_event(self.dj, self.day(n + 1), title=f"Night {n}")
            enquiry(self.dj, self.day(n + 10))
            TalentBlock.objects.create(talent=self.dj, start=self.day(n + 20), end=self.day(n + 20))
        with self.assertNumQueries(3):
            availability.taken_dates(self.dj, self.today, 60)


class TalentAPIPrivacyTests(HOYTestCase):
    def setUp(self):
        self.api = APIClient()
        self.vlc = f.city("Valencia")
        self.dj = f.talent(
            self.vlc,
            "DJ Tolu",
            set_length="60–120 min",
            fee_from=Decimal("1200"),
            tech_needs="2× CDJ-3000, DJM-900NXS2",
            travel_cities="Madrid, Lisbon , ,London",
            travels=True,
            rider_notes=RIDER,
        )
        self.today = availability.home_today(self.dj)

    def day(self, n):
        return self.today + timedelta(days=n)

    def detail(self):
        r = self.api.get("/api/v1/talent/dj-tolu/")
        self.assertEqual(r.status_code, 200)
        return r

    def test_booking_details_are_public(self):
        d = self.detail().json()
        self.assertEqual(d["set_length"], "60–120 min")
        self.assertEqual(d["fee"], "From €1,200")
        self.assertEqual(d["tech_needs"], "2× CDJ-3000, DJM-900NXS2")
        self.assertEqual(d["travel_cities"], ["Madrid", "Lisbon", "London"])

    def test_fee_on_request_and_no_travel_list_when_they_dont_travel(self):
        self.dj.fee_from = None
        self.dj.travels = False
        self.dj.save()
        d = self.detail().json()
        self.assertIsNone(d["fee"])
        self.assertEqual(d["travel_cities"], [])

    def test_fee_uses_home_city_currency(self):
        lagos = f.city("Lagos")
        f.talent(lagos, "DJ Kayz", fee_from=Decimal("500000"))
        self.assertEqual(self.api.get("/api/v1/talent/dj-kayz/").json()["fee"], "From ₦500,000")

    def test_unavailable_lists_dates_from_all_three_sources_and_nothing_else(self):
        local_event(self.dj, self.day(2))
        local_event(self.dj, self.day(3), title="Called Off", status=Event.Status.CANCELLED)
        enquiry(self.dj, self.day(4), client_name=CLIENT, email=CLIENT_EMAIL, internal_notes=NOTES, company=CLIENT)
        enquiry(self.dj, self.day(5), status=BookingEnquiry.Status.WON, client_name=CLIENT)
        enquiry(self.dj, self.day(6), status=BookingEnquiry.Status.NEW, client_name=CLIENT)
        enquiry(self.dj, self.day(7), status=BookingEnquiry.Status.LOST, client_name=CLIENT)
        enquiry(self.dj, self.day(125), client_name=CLIENT)
        TalentBlock.objects.create(talent=self.dj, start=self.day(-3), end=self.day(0), note=BLOCK_NOTE)
        TalentBlock.objects.create(talent=self.dj, start=self.day(119), end=self.day(130), note=BLOCK_NOTE)

        d = self.detail().json()
        expected = [self.day(n).isoformat() for n in (0, 2, 4, 5, 119, 120)]
        self.assertEqual(d["unavailable"], expected)

    def test_internal_fields_never_reach_the_api(self):
        e = enquiry(self.dj, self.day(4), client_name=CLIENT, email=CLIENT_EMAIL, internal_notes=NOTES, company=CLIENT)
        TalentBlock.objects.create(talent=self.dj, start=self.day(8), end=self.day(9), note=BLOCK_NOTE)
        local_event(self.dj, self.day(2), title="Sunset Session")

        for url in ("/api/v1/talent/", "/api/v1/talent/dj-tolu/", "/api/v1/talent/?city=valencia&group=DJs"):
            body = self.api.get(url).content.decode()
            for secret in (RIDER, "RIDER-SECRET", BLOCK_NOTE, "BLOCK-SECRET", CLIENT, CLIENT_EMAIL, NOTES, e.reference):
                self.assertNotIn(secret, body, f"{secret!r} leaked in {url}")
            for word in ("rider", "block", "enquir", "reason", "client", "note"):
                self.assertNotIn(word, body.lower(), f"{word!r} appears in {url}")

        d = self.detail().json()
        self.assertEqual(
            set(d),
            {
                "name",
                "slug",
                "city",
                "category",
                "group",
                "genre",
                "photo",
                "booking_available",
                "is_featured",
                "bio",
                "previous_work",
                "travels",
                "links",
                "media",
                "upcoming_events",
                "set_length",
                "fee",
                "tech_needs",
                "travel_cities",
                "unavailable",
            },
        )
        self.assertTrue(all(isinstance(day, str) for day in d["unavailable"]))


class StudioAvailabilityTests(HOYTestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser("boss", "boss@hoy.example", "a-long-password-1")
        self.client.force_login(self.boss)
        self.vlc = f.city("Valencia")
        self.dj = f.talent(self.vlc, "DJ Tolu")
        self.today = availability.home_today(self.dj)
        self.add_url = reverse("studio:talent_block_add", args=[self.dj.pk])
        self.edit_url = reverse("studio:talent_edit", args=[self.dj.pk])

    def day(self, n):
        return self.today + timedelta(days=n)

    def block_data(self, start, end, note="Holiday", **extra):
        return {"block-start": start.isoformat(), "block-end": end.isoformat(), "block-note": note, **extra}

    def test_add_block_logs_and_returns_to_the_panel(self):
        r = self.client.post(self.add_url, self.block_data(self.day(3), self.day(5)))
        self.assertRedirects(r, self.edit_url + "#availability", fetch_redirect_response=False)
        block = TalentBlock.objects.get(talent=self.dj)
        self.assertEqual((block.start, block.end, block.note), (self.day(3), self.day(5), "Holiday"))
        self.assertTrue(LogEntry.objects.filter(object_id=str(self.dj.pk), change_message__startswith="blocked").exists())

    def test_add_block_rejects_reversed_dates_and_offsite_back_links(self):
        r = self.client.post(self.add_url, self.block_data(self.day(5), self.day(3), back="https://evil.example/"))
        self.assertRedirects(r, self.edit_url + "#availability", fetch_redirect_response=False)
        self.assertFalse(TalentBlock.objects.exists())
        self.assertIn("The last day can't be before the first day.", [str(m) for m in get_messages(r.wsgi_request)])

    def test_add_block_keeps_a_local_back_link(self):
        r = self.client.post(self.add_url, self.block_data(self.day(1), self.day(1), back="/studio/talent/"))
        self.assertRedirects(r, "/studio/talent/", fetch_redirect_response=False)

    def test_add_block_is_post_only(self):
        self.assertEqual(self.client.get(self.add_url).status_code, 405)

    def test_remove_block(self):
        block = TalentBlock.objects.create(talent=self.dj, start=self.day(2), end=self.day(2))
        url = reverse("studio:talent_block_delete", args=[self.dj.pk, block.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        r = self.client.post(url, {"back": "//evil.example/"})
        self.assertRedirects(r, self.edit_url + "#availability", fetch_redirect_response=False)
        self.assertFalse(TalentBlock.objects.exists())
        self.assertTrue(LogEntry.objects.filter(object_id=str(self.dj.pk), change_message__startswith="unblocked").exists())

    def test_remove_block_is_scoped_to_the_talent(self):
        other = f.talent(self.vlc, "MC Nene", category="host")
        block = TalentBlock.objects.create(talent=other, start=self.day(2), end=self.day(2))
        r = self.client.post(reverse("studio:talent_block_delete", args=[self.dj.pk, block.pk]))
        self.assertEqual(r.status_code, 404)
        self.assertTrue(TalentBlock.objects.filter(pk=block.pk).exists())

    def test_block_needs_talent_permission(self):
        intern = User.objects.create_user("intern", password="a-long-password-1", is_staff=True)
        self.client.force_login(intern)
        self.assertEqual(self.client.post(self.add_url, self.block_data(self.day(1), self.day(1))).status_code, 403)
        block = TalentBlock.objects.create(talent=self.dj, start=self.day(2), end=self.day(2))
        self.assertEqual(self.client.post(reverse("studio:talent_block_delete", args=[self.dj.pk, block.pk])).status_code, 403)
        self.assertTrue(TalentBlock.objects.filter(pk=block.pk).exists())
        self.client.logout()
        r = self.client.post(self.add_url, self.block_data(self.day(1), self.day(1)))
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r["Location"])

    def test_team_group_can_manage_blocks(self):
        sync_team_group()
        group = Group.objects.get(name=TEAM_GROUP)
        codenames = set(group.permissions.values_list("codename", flat=True))
        self.assertTrue({"add_talentblock", "change_talentblock", "delete_talentblock", "view_talentblock"} <= codenames)
        ada = User.objects.create_user("ada", password="a-long-password-1", is_staff=True)
        ada.groups.add(group)
        self.client.force_login(ada)
        self.client.post(self.add_url, self.block_data(self.day(1), self.day(2)))
        self.assertTrue(TalentBlock.objects.filter(talent=self.dj).exists())

    def test_panel_shows_all_three_sources_with_links(self):
        e = local_event(self.dj, self.day(3), title="Sunset Session")
        hold = enquiry(self.dj, self.day(5), client_name="Bola")
        block = TalentBlock.objects.create(talent=self.dj, start=self.day(8), end=self.day(10), note="Holiday")
        enquiry(self.dj, self.day(6), status=BookingEnquiry.Status.LOST, client_name="Lost Client")
        # Past the window the site shows: the panel stops at the same place.
        TalentBlock.objects.create(talent=self.dj, start=self.day(130), end=self.day(130), note="Too far")
        TalentBlock.objects.create(talent=self.dj, start=self.day(100), end=self.day(100), note="Shown on the site")

        page = self.client.get(self.edit_url).content.decode()
        html = page[page.index('id="availability"') : page.index("Block these dates")]
        self.assertIn("Sunset Session", html)
        self.assertIn(reverse("studio:event_edit", args=[e.pk]), html)
        self.assertIn(f"{hold.reference} · Bola", html)
        self.assertIn(f"open=bk-{hold.pk}", html)
        self.assertIn("Holiday", html)
        self.assertIn(reverse("studio:talent_block_delete", args=[self.dj.pk, block.pk]), html)
        self.assertNotIn("Lost Client", html)
        self.assertNotIn("Too far", html)
        self.assertIn("Shown on the site", html)
        # One row for the three blocked days.
        self.assertEqual(html.count(reverse("studio:talent_block_delete", args=[self.dj.pk, block.pk])), 1)

    def test_new_talent_page_has_no_panel(self):
        html = self.client.get(reverse("studio:talent_new")).content.decode()
        self.assertNotIn('id="availability"', html)
        self.assertIn("Booking details", html)
        self.assertIn("Team only — never shown on the site", html)

    def test_booking_details_save_from_studio(self):
        data = {
            "name": "DJ Tolu",
            "slug": "dj-tolu",
            "city": self.vlc.pk,
            "category": "dj",
            "genre": "Afrobeats",
            "bio": "Bio.",
            "travels": "on",
            "booking_available": "on",
            "set_length": "90 min",
            "fee_from": "800",
            "tech_needs": "CDJs",
            "travel_cities": "Madrid, Lisbon",
            "rider_notes": RIDER,
            "featured_order": "0",
        }
        r = self.client.post(self.edit_url, data)
        self.assertRedirects(r, self.edit_url, fetch_redirect_response=False)
        self.dj.refresh_from_db()
        self.assertEqual((self.dj.set_length, self.dj.fee_from, self.dj.rider_notes), ("90 min", Decimal("800"), RIDER))
        self.assertEqual(self.dj.fee_label, "From €800")


class EnquiryClashTests(HOYTestCase):
    def setUp(self):
        self.boss = User.objects.create_superuser("boss", "boss@hoy.example", "a-long-password-1")
        self.client.force_login(self.boss)
        self.vlc = f.city("Valencia")
        self.dj = f.talent(self.vlc, "DJ Tolu")
        self.date = availability.home_today(self.dj) + timedelta(days=12)

    def page(self, e):
        return self.client.get(reverse("studio:enquiries") + f"?status=all&open=bk-{e.pk}").content.decode()

    def test_warns_when_the_act_is_already_taken(self):
        ev = local_event(self.dj, self.date, title="Sunset Session")
        held = enquiry(self.dj, self.date, client_name="Bola")
        TalentBlock.objects.create(talent=self.dj, start=self.date, end=self.date, note="Studio time")
        new = enquiry(self.dj, self.date, status=BookingEnquiry.Status.NEW, client_name="Chi")
        html = self.page(new)
        self.assertIn("DJ Tolu is already taken on", html)
        self.assertIn("Sunset Session", html)
        self.assertIn(reverse("studio:event_edit", args=[ev.pk]), html)
        self.assertIn(f"{held.reference} · Bola", html)
        self.assertIn("Studio time", html)

    def test_no_warning_from_the_enquiry_itself_or_on_a_free_day(self):
        held = enquiry(self.dj, self.date, client_name="Bola")
        self.assertNotIn("is already taken on", self.page(held))
        other_day = enquiry(self.dj, self.date + timedelta(days=1), status=BookingEnquiry.Status.NEW)
        self.assertNotIn("is already taken on", self.page(other_day))
        no_act = enquiry(None, self.date, status=BookingEnquiry.Status.NEW)
        self.assertNotIn("is already taken on", self.page(no_act))

    def test_new_statuses_show_in_tabs_badges_and_open_list(self):
        quoted = enquiry(self.dj, self.date, status=BookingEnquiry.Status.QUOTED, client_name="Quoted Client")
        enquiry(self.dj, self.date + timedelta(days=1), client_name="Held Client")
        html = self.client.get(reverse("studio:enquiries")).content.decode()
        self.assertIn("Quoted Client", html)
        self.assertIn("Held Client", html)
        self.assertIn('class="pill warn">Quote sent', html)
        self.assertIn('class="pill hold">Date on hold', html)
        self.assertIn(">Quoted <span>1</span>", html)
        self.assertIn(">On hold <span>1</span>", html)
        page = self.page(quoted)
        self.assertIn('value="quoted"', page)
        self.assertIn('value="hold"', page)

    def test_open_enquiry_keeps_the_chosen_status_tab(self):
        e = enquiry(self.dj, self.date, status=BookingEnquiry.Status.NEW)
        html = self.page(e)  # opened from ?status=all
        self.assertIn('href="?status=all" class="on"', html)
        self.assertIn('href="?status=new" class=""', html)

    def test_step_bar_shows_hold_progress(self):
        e = enquiry(self.dj, self.date)
        steps = self.page(e).split('class="steps"')[1].split("</div></div>")[0]
        self.assertEqual(steps.count("step done"), 4)  # new, in progress, quote sent, date on hold

    def test_status_can_be_set_to_hold(self):
        e = enquiry(self.dj, self.date, status=BookingEnquiry.Status.QUOTED)
        self.client.post(reverse("studio:enquiry_update", args=[f"bk-{e.pk}"]), {"status": "hold"})
        e.refresh_from_db()
        self.assertEqual(e.status, "hold")
        self.assertEqual(e.get_status_display(), "Date on hold")
