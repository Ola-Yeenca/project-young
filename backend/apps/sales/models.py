from django.db import models

from apps.events.models import Event


class EventDay(models.Model):
    """How many people saw an event and clicked Buy on one day in the event's city.

    Counts only: no address, device id or cookie value is kept.
    """

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="days")
    day = models.DateField()
    views = models.PositiveIntegerField(default=0)
    buy_clicks = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ("-day",)
        constraints = [models.UniqueConstraint(fields=["event", "day"], name="one_event_day")]

    def __str__(self):
        return f"{self.event} · {self.day:%d %b %Y}"
