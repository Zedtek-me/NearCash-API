from django.db import models
from django.contrib.contenttypes.models import ContentType
from django.contrib.contenttypes.fields import GenericForeignKey
from .constants import (
    READ, UNREAD, OUTGOING_EVENT_ENUMS,
    OUTGOING_EVENT_STATUSES
)


from interfaces.models.base import BaseModel

from apps.auths.models import User


class Notification(BaseModel):
    STATUSES = (
        (READ, READ), (UNREAD, UNREAD)
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    object_id = models.PositiveIntegerField(null=True)
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE, null=True)
    content_object = GenericForeignKey("content_type", "object_id")
    status = models.CharField(
        choices=STATUSES, default=UNREAD, null=True, blank=True
    )

    def __repr__(self):
        return f"Notification(title={self.title})"

    def __str__(self):
        return f"{self.title}"

    class Meta(BaseModel.Meta):
        verbose_name = "Notification"
        verbose_name_plural = "Notifications"
        db_table = "notifications"
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
        ]


class FirebaseDevice(BaseModel):
    PLATFORMS = (("web", "Web"), ("android", "Android"), ("ios", "iOS"))

    user = models.ForeignKey(
        to="auths.User", on_delete=models.CASCADE, null=True
    )
    installation_id = models.CharField(max_length=255, null=True, blank=True, unique=True)
    platform = models.CharField(max_length=20, choices=PLATFORMS, null=True, blank=True)
    token = models.CharField(
        max_length=255, null=True, blank=True
    )

    class Meta(BaseModel.Meta):
        db_table = "firebase_device"
        verbose_name = "firebase_device"
        verbose_name_plural = "firebase_devices"
        ordering = [ "-last_updated" ]


    @classmethod
    def fetch_user_fids(
        cls, user: User,
        platform: str | None = None,
        exclude_ids: list[str | int] | None = list(),
        id_count: int = 500
    ) -> list:
        """
        returns the registered fids belonging to the
        given user
        """
        user_fids = cls.objects.filter(user=user).exclude(
            installation_id__in=exclude_ids
        )
        if platform:
            user_fids = user_fids.filter(platform__iexact=platform)
        user_fids = user_fids[:id_count]
        return (
            list(
                user_fids.values_list(
                    "installation_id", flat=True
                )
            )
        )


class OutGoingEvent(BaseModel):
    """records and tracks outgoing events from nearcash"""
    event_name = models.CharField(
        max_length=255, null=True, blank=True,
        choices=OUTGOING_EVENT_ENUMS
    )
    trxn = models.ForeignKey(
        to="wallet.Transaction", null=True,
        on_delete=models.SET_NULL,
        help_text="Transaction that triggers the event"
    )
    client = models.ForeignKey(
        to="auths.User", on_delete=models.SET_NULL, null=True
    )
    business =  models.ForeignKey(
        to="core.Business", on_delete=models.SET_NULL, null=True
    )
    status = models.CharField(
        max_length=255, choices=OUTGOING_EVENT_STATUSES,
        default="pending_ack"
    )
    event_data = models.JSONField(
        null=True, default=dict
    )

    class Meta(BaseModel.Meta):
        db_table = "outgoing_events"
        verbose_name = "outgoing event"
        verbose_name_plural = "outgoing events"
        ordering = ["-last_updated", "-date_created"]
        constraints = [
            models.UniqueConstraint(
                fields=["trxn", "event_name"],
                name="unique_trxn_event"
            )
        ]
