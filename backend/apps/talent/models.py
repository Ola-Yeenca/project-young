from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import City, MediaBase, TimeStampedModel


class TalentQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_published=True, city__is_active=True)

    def featured(self):
        return self.published().filter(is_featured=True).order_by("featured_order", "name")


class Talent(TimeStampedModel):
    class Category(models.TextChoices):
        DJ = "dj", "DJ"
        VOCALIST = "vocalist", "Vocalist / singer"
        BAND = "band", "Live band"
        DANCE = "dance", "Dance crew"
        HOST = "host", "Host / MC"
        COMEDY = "comedy", "Comedian"
        OTHER = "other", "Other"

    # The site groups categories into the three filters shown on the line-up.
    GROUPS = {"dj": "DJs", "vocalist": "Live", "band": "Live", "dance": "Live", "host": "Hosts", "comedy": "Hosts", "other": "Live"}

    name = models.CharField(max_length=120, help_text="Artist or stage name.")
    slug = models.SlugField(max_length=120, unique=True)
    city = models.ForeignKey(City, on_delete=models.PROTECT, related_name="talent", help_text="Home base.")
    category = models.CharField(max_length=20, choices=Category.choices)
    genre = models.CharField(max_length=120, blank=True, help_text="Genre or speciality, e.g. Afrobeats, Amapiano.")
    bio = models.TextField(help_text="Short biography, two or three sentences.")
    previous_work = models.TextField(blank=True, help_text="One item per line: residencies, headline shows, brands.")
    photo = models.ImageField(upload_to="talent/", help_text="Main professional photo. Portrait works best.")
    booking_available = models.BooleanField(default=True)
    travels = models.BooleanField(default=True, help_text="Available for bookings outside the home city.")
    set_length = models.CharField(max_length=60, blank=True, help_text="Usual set or show length, e.g. “60–120 min”.")
    fee_from = models.DecimalField(
        max_digits=8,
        decimal_places=0,
        null=True,
        blank=True,
        help_text="Public guide price in the home city's currency, shown as “From €800”. Leave blank to show “Fee on request”.",
    )
    tech_needs = models.TextField(blank=True, help_text="Shown on the site. Short, e.g. “2× CDJ-3000, DJM-900NXS2, booth monitor”.")
    travel_cities = models.CharField(
        max_length=255, blank=True, help_text="Cities they travel to, comma separated. Shown only when they travel."
    )
    rider_notes = models.TextField(blank=True, help_text="Team only, never shown on the site: hospitality, contacts, payment terms.")

    spotify_url = models.URLField(blank=True)
    apple_music_url = models.URLField(blank=True)
    soundcloud_url = models.URLField(blank=True)
    youtube_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)
    website_url = models.URLField(blank=True)

    is_published = models.BooleanField(default=False)
    is_featured = models.BooleanField(default=False, help_text="Show on the homepage line-up.")
    featured_order = models.PositiveSmallIntegerField(default=0, help_text="Lower numbers show first.")

    objects = TalentQuerySet.as_manager()

    class Meta:
        ordering = ("name",)
        verbose_name_plural = "talent"

    def __str__(self):
        return self.name

    @property
    def group(self):
        return self.GROUPS.get(self.category, "Live")

    @property
    def previous_work_list(self):
        return [line.strip() for line in self.previous_work.splitlines() if line.strip()]

    @property
    def travel_cities_list(self):
        return [name.strip() for name in self.travel_cities.split(",") if name.strip()]

    @property
    def fee_label(self):
        """“From €800”, or None when there is no public guide price."""
        if self.fee_from is None:
            return None
        return f"From {self.city.currency_symbol}{self.fee_from:,.0f}"

    @property
    def links(self):
        names = {
            "spotify_url": "Spotify",
            "apple_music_url": "Apple Music",
            "soundcloud_url": "SoundCloud",
            "youtube_url": "YouTube",
            "instagram_url": "Instagram",
            "tiktok_url": "TikTok",
            "website_url": "Website",
        }
        return [{"label": label, "url": getattr(self, field)} for field, label in names.items() if getattr(self, field)]


class TalentMedia(MediaBase):
    talent = models.ForeignKey(Talent, on_delete=models.CASCADE, related_name="media")

    class Meta(MediaBase.Meta):
        verbose_name = "photo or video"
        verbose_name_plural = "photos and videos"

    def __str__(self):
        return self.caption or f"{self.get_kind_display()} {self.pk}"


class TalentBlock(TimeStampedModel):
    """Dates the team has blocked out for an artist: holidays, other agencies' bookings, studio time."""

    talent = models.ForeignKey(Talent, on_delete=models.CASCADE, related_name="blocks")
    start = models.DateField()
    end = models.DateField(help_text="Last blocked day. Same as the start for a single day.")
    note = models.CharField(max_length=200, blank=True, help_text="Team only, e.g. “Holiday” or “Booked direct by a festival”.")

    class Meta:
        ordering = ("start", "end")
        verbose_name = "blocked dates"
        verbose_name_plural = "blocked dates"

    def __str__(self):
        when = f"{self.start:%d %b %Y}" if self.start == self.end else f"{self.start:%d %b} – {self.end:%d %b %Y}"
        return f"{self.talent} · {when}" if self.talent_id else when

    def clean(self):
        super().clean()
        if self.start and self.end and self.end < self.start:
            raise ValidationError({"end": "The last day can't be before the first day."})
