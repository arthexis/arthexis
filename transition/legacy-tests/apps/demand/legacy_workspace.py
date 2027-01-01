"""Seed archived workspace state for readers and dispatch tests."""

from uuid import uuid4

from django.utils import timezone

from apps.configuration.codec import digest
from apps.demand.models import Reservation, WorkspaceEntry


def select(item, workflow_id):
    WorkspaceEntry.objects.create(demand=item, workflow_id=workflow_id)


def reserve(item):
    return Reservation.objects.create(demand=item, command_id=uuid4(), owner_epoch=1,
                                      request_digest=digest({"demand": item.pk}))


def release(reservation):
    reservation.released_at = timezone.now()
    reservation.save(update_fields=["released_at"])
