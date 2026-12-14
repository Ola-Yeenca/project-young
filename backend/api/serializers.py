import re
from zoneinfo import ZoneInfo

from django.utils import timezone
from rest_framework import serializers

from apps.community.models import INTERESTS, Member
from apps.core.models import FAQ, City, MusicStyle, SiteSettings, Venue
from apps.crowd import taste
from apps.crowd.models import TasteAnswer
from apps.enquiries.models import BookingEnquiry, ContactEnquiry
from apps.events.models import Event
from apps.gallery.models import Album, AlbumItem
from apps.radio.models import Track
from apps.shop.models import Product
from apps.talent import availability
from apps.talent.models import Talent
from apps.ticketing.client import local_enabled


def file_url(request, field):
    if not field:
        return None
    url = field.url
    return request.build_absolute_uri(url) if request and url.startswith("/") else url


class CitySerializer(serializers.ModelSerializer):
    currency_symbol = serializers.CharField(read_only=True)
    deck_video = serializers.SerializerMethodField()
    deck_poster = serializers.SerializerMethodField()

    class Meta:
        model = City
        fields = (
            "name",
            "slug",
            "country",
            "currency",
            "currency_symbol",
            "timezone",
            "ticket_provider",
            "whatsapp_number",
            "instagram_url",
            "deck_video",
            "deck_poster",
        )

    def get_deck_video(self, obj):
        return file_url(self.context.get("request"), obj.deck_video)

    def get_deck_poster(self, obj):
        return file_url(self.context.get("request"), obj.deck_poster)


class CityRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = City
        fields = ("name", "slug")


class VenueSerializer(serializers.ModelSerializer):
    class Meta:
        model = Venue
        fields = ("name", "slug", "address", "map_url")


class MediaSerializer(serializers.Serializer):
    kind = serializers.CharField()
    image = serializers.SerializerMethodField()
    video_url = serializers.URLField()
    caption = serializers.CharField()

    def get_image(self, obj):
        return file_url(self.context.get("request"), obj.image)


class TalentRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Talent
        fields = ("name", "slug")


class EventSerializer(serializers.ModelSerializer):
    city = CityRefSerializer()
    venue = VenueSerializer()
    poster = serializers.SerializerMethodField()
    local = serializers.SerializerMethodField()
    lineup = serializers.SerializerMethodField()
    ticket_provider = serializers.CharField(source="provider")
    currency = serializers.CharField(source="city.currency")
    currency_symbol = serializers.CharField(source="city.currency_symbol")
    is_free = serializers.BooleanField()
    is_cancelled = serializers.SerializerMethodField()
    music_style_label = serializers.SerializerMethodField()
    checkout_url = serializers.SerializerMethodField()
    ticketing_mode = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = (
            "title",
            "slug",
            "city",
            "venue",
            "kind",
            "starts_at",
            "ends_at",
            "local",
            "poster",
            "poster_alt",
            "poster_fit",
            "caption",
            "description",
            "lineup",
            "music_style",
            "music_style_label",
            "bpm",
            "ticket_url",
            "checkout_url",
            "ticketing_mode",
            "ticket_provider",
            "price_from",
            "currency",
            "currency_symbol",
            "is_free",
            "sold_out",
            "sold_percent",
            "age_restriction",
            "is_featured",
            "is_cancelled",
        )

    def get_poster(self, obj):
        return file_url(self.context.get("request"), obj.poster)

    def get_checkout_url(self, obj):
        if not local_enabled() or obj.status != Event.Status.PUBLISHED or obj.is_past:
            return ""
        mapping = getattr(obj, "ticketing_mapping", None)
        return f"/tickets/{obj.slug}/" if mapping and mapping.enabled and mapping.commerce_event_id else ""

    def get_ticketing_mode(self, obj):
        return "simulation" if self.get_checkout_url(obj) else ""

    def get_local(self, obj):
        start = timezone.localtime(obj.starts_at, ZoneInfo(obj.city.timezone))
        return {"date": start.strftime("%a %d %b"), "time": start.strftime("%H:%M"), "timezone": obj.city.timezone}

    def get_lineup(self, obj):
        talent = [{"name": t.name, "slug": t.slug} for t in obj.lineup.all() if t.is_published]
        extra = [{"name": n.strip(), "slug": None} for n in obj.lineup_extra.split(",") if n.strip()]
        return talent + extra

    def get_music_style_label(self, obj):
        if not hasattr(self, "_music_labels"):
            shared = self.context.get("music_labels")
            if shared is not None:
                self._music_labels = shared
            else:
                self._music_labels = dict(Event.Style.choices)
                self._music_labels.update(MusicStyle.objects.values_list("slug", "name"))
        return self._music_labels.get(obj.music_style, obj.music_style)

    def get_is_cancelled(self, obj):
        return obj.status == Event.Status.CANCELLED


class TalentListSerializer(serializers.ModelSerializer):
    city = CityRefSerializer()
    photo = serializers.SerializerMethodField()
    group = serializers.CharField()

    class Meta:
        model = Talent
        fields = ("name", "slug", "city", "category", "group", "genre", "photo", "booking_available", "is_featured")

    def get_photo(self, obj):
        return file_url(self.context.get("request"), obj.photo)


class TalentDetailSerializer(TalentListSerializer):
    previous_work = serializers.ListField(source="previous_work_list", child=serializers.CharField())
    links = serializers.ListField(child=serializers.DictField())
    media = MediaSerializer(many=True)
    upcoming_events = serializers.SerializerMethodField()
    fee = serializers.CharField(source="fee_label", allow_null=True)
    travel_cities = serializers.SerializerMethodField()
    unavailable = serializers.SerializerMethodField()

    class Meta(TalentListSerializer.Meta):
        # Public. Never add rider_notes, blocks or anything from enquiries here.
        fields = TalentListSerializer.Meta.fields + (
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
        )

    def get_travel_cities(self, obj):
        return obj.travel_cities_list if obj.travels else []

    def get_unavailable(self, obj):
        """Taken dates only, today to 120 days ahead: never why, or for whom."""
        return availability.unavailable(obj)

    def get_upcoming_events(self, obj):
        events = Event.objects.upcoming().filter(lineup=obj).select_related("city")
        return [{"title": e.title, "slug": e.slug, "starts_at": e.starts_at, "city": e.city.slug} for e in events]


class AlbumListSerializer(serializers.ModelSerializer):
    city = CityRefSerializer()
    event = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    event_title = serializers.CharField(source="event.title", default=None, read_only=True)
    cover = serializers.SerializerMethodField()
    item_count = serializers.SerializerMethodField()

    class Meta:
        model = Album
        fields = ("title", "slug", "city", "event", "event_title", "date", "cover", "item_count")

    def get_cover(self, obj):
        image = obj.cover
        if not image:
            image = next((item.image for item in obj.published_items if item.image), None)
        return file_url(self.context.get("request"), image)

    def get_item_count(self, obj):
        return len(obj.published_items)


class AlbumItemSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()

    class Meta:
        model = AlbumItem
        fields = ("id", "kind", "image", "video_url", "caption", "alt", "order", "views", "downloads")

    def get_image(self, obj):
        return file_url(self.context.get("request"), obj.image)


class AlbumDetailSerializer(AlbumListSerializer):
    items = AlbumItemSerializer(source="published_items", many=True)

    class Meta(AlbumListSerializer.Meta):
        fields = AlbumListSerializer.Meta.fields + ("items",)


class ProductSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    variants = serializers.SerializerMethodField()
    prices = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ("name", "slug", "description", "material", "fit", "image", "images", "variants", "prices")

    def get_image(self, obj):
        return file_url(self.context.get("request"), obj.image)

    def get_images(self, obj):
        request = self.context.get("request")
        return [{"url": file_url(request, i.image), "alt": i.alt} for i in obj.images.all()]

    def get_variants(self, obj):
        return [{"label": v.label, "in_stock": v.in_stock} for v in obj.variants.all()]

    def get_prices(self, obj):
        city = self.context.get("city")
        prices = [p for p in obj.prices.all() if p.is_available and (city is None or p.city_id == city.id)]
        return [
            {
                "city": p.city.slug,
                "amount": str(p.amount),
                "currency": p.city.currency,
                "currency_symbol": p.city.currency_symbol,
                "checkout_url": p.checkout_url,
            }
            for p in prices
        ]


class FAQSerializer(serializers.ModelSerializer):
    class Meta:
        model = FAQ
        fields = ("category", "question", "answer")


class SiteSettingsSerializer(serializers.ModelSerializer):
    deck_video = serializers.SerializerMethodField()
    deck_poster = serializers.SerializerMethodField()

    class Meta:
        model = SiteSettings
        fields = (
            "tagline",
            "intro",
            "about",
            "vision",
            "community",
            "business_enabled",
            "instagram_url",
            "tiktok_url",
            "youtube_url",
            "show_powered_by",
            "legal_name",
            "tax_id",
            "legal_address",
            "registry_details",
            "privacy_email",
            "deck_video",
            "deck_poster",
        )

    def get_deck_video(self, obj):
        return file_url(self.context.get("request"), obj.deck_video)

    def get_deck_poster(self, obj):
        return file_url(self.context.get("request"), obj.deck_poster)


# ---------- enquiries ----------


class EnquiryCreateMixin(serializers.Serializer):
    website = serializers.CharField(required=False, allow_blank=True, write_only=True, help_text="Leave empty. Spam trap.")
    city = serializers.SlugRelatedField(slug_field="slug", queryset=City.objects.filter(is_active=True), required=False, allow_null=True)
    privacy_accepted = serializers.BooleanField()

    def validate_privacy_accepted(self, value):
        if not value:
            raise serializers.ValidationError("Please accept the privacy policy so we can store your details.")
        return value

    def validate(self, attrs):
        if attrs.get("website"):
            raise serializers.ValidationError("We couldn't send this form.")
        if not attrs.get("email") and not attrs.get("phone"):
            raise serializers.ValidationError({"email": "Give an email address or a phone number so we can reply."})
        attrs.pop("website", None)
        return attrs


class BookingEnquiryCreateSerializer(EnquiryCreateMixin, serializers.ModelSerializer):
    talent = serializers.SlugRelatedField(slug_field="slug", queryset=Talent.objects.published(), required=False, allow_null=True)
    reference = serializers.CharField(read_only=True)

    class Meta:
        model = BookingEnquiry
        fields = (
            "reference",
            "talent",
            "city",
            "client_name",
            "company",
            "email",
            "phone",
            "event_date",
            "event_location",
            "event_type",
            "expected_audience",
            "message",
            "privacy_accepted",
            "website",
        )

    def validate_event_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("The event date is in the past.")
        return value

    def create(self, validated_data):
        talent = validated_data.get("talent")
        if talent and not validated_data.get("city"):
            validated_data["city"] = talent.city
        return super().create(validated_data)


class ContactEnquiryCreateSerializer(EnquiryCreateMixin, serializers.ModelSerializer):
    reference = serializers.CharField(read_only=True)

    class Meta:
        model = ContactEnquiry
        fields = ("reference", "category", "city", "name", "email", "phone", "subject", "message", "privacy_accepted", "website")


# ---------- radio ----------


class TrackSerializer(serializers.ModelSerializer):
    city = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    url = serializers.SerializerMethodField()

    class Meta:
        model = Track
        fields = ("title", "artist", "genre", "city", "url")

    def get_url(self, obj):
        return file_url(self.context.get("request"), obj.file)


# ---------- community ----------

INSTAGRAM = re.compile(r"^[A-Za-z0-9._]{1,30}$")


class CommunityJoinSerializer(serializers.Serializer):
    """Joining twice with the same email updates the member, so the response never says who is already on the list."""

    name = serializers.CharField(max_length=120)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True)
    city = serializers.SlugRelatedField(slug_field="slug", queryset=City.objects.filter(is_active=True), required=False, allow_null=True)
    instagram = serializers.CharField(max_length=80, required=False, allow_blank=True)
    channel = serializers.ChoiceField(choices=Member.Channel.choices, default=Member.Channel.EMAIL)
    interests = serializers.ListField(child=serializers.ChoiceField(choices=list(INTERESTS)), required=False)
    consent = serializers.BooleanField()
    website = serializers.CharField(required=False, allow_blank=True, write_only=True, help_text="Leave empty. Spam trap.")

    def validate_consent(self, value):
        if not value:
            raise serializers.ValidationError("Tick the box so we're allowed to message you.")
        return value

    def validate_instagram(self, value):
        handle = re.sub(r"^(https?://)?(www\.)?instagram\.com/", "", value.strip()).strip("/").lstrip("@")
        if handle and not INSTAGRAM.match(handle):
            raise serializers.ValidationError("That doesn't look like an Instagram handle.")
        return handle

    def validate(self, attrs):
        if attrs.get("website"):
            raise serializers.ValidationError("We couldn't send this form.")
        if attrs["channel"] != Member.Channel.EMAIL and not attrs.get("phone"):
            raise serializers.ValidationError({"phone": "Add a WhatsApp number, or choose email only."})
        return attrs

    def create(self, validated_data):
        picked = set(validated_data.get("interests", []))
        fields = {
            "name": validated_data["name"],
            "phone": validated_data.get("phone", ""),
            "city": validated_data.get("city"),
            "instagram": validated_data.get("instagram", ""),
            "channel": validated_data["channel"],
            **{key: key in picked for key in INTERESTS},
            "consent_at": timezone.now(),
            "unsubscribed_at": None,
        }
        member, _ = Member.objects.update_or_create(
            email__iexact=validated_data["email"], defaults=fields, create_defaults={"email": validated_data["email"], **fields}
        )
        return member


# ---------- crowd taste ----------


class TasteAnswerSerializer(serializers.Serializer):
    """One guest's answer. Needs `options` (allowed genre slugs) in the context."""

    token = serializers.RegexField(
        r"^[A-Za-z0-9_-]{16,64}$",
        help_text="Random id the browser keeps for its answers.",
        error_messages={"invalid": "We couldn't save your answer. Reload the page and try again."},
    )
    source = serializers.ChoiceField(choices=TasteAnswer.Source.choices)
    genres = serializers.ListField(
        child=serializers.CharField(max_length=120),
        required=False,
        max_length=taste.MAX_GENRES,
        error_messages={"max_length": f"Pick up to {taste.MAX_GENRES} genres."},
    )
    artist = serializers.CharField(max_length=80, required=False, allow_blank=True)
    song = serializers.CharField(max_length=120, required=False, allow_blank=True)
    website = serializers.CharField(required=False, allow_blank=True, write_only=True, help_text="Leave empty. Spam trap.")

    def validate_genres(self, value):
        allowed = self.context["options"]
        picked = list(dict.fromkeys(value))
        if any(slug not in allowed for slug in picked):
            raise serializers.ValidationError("Pick genres from the list.")
        return picked

    def validate_artist(self, value):
        return " ".join(value.split())

    def validate_song(self, value):
        return " ".join(value.split())

    def validate(self, attrs):
        if attrs.get("website"):
            raise serializers.ValidationError("We couldn't save your answer.")
        if not (attrs.get("genres") or attrs.get("artist") or attrs.get("song")):
            raise serializers.ValidationError("Pick a genre, or tell us an artist or a song.")
        return attrs
