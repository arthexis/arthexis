"""Local operator account provisioning; never silently replace an owner."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction

from apps.base.models import AdministratorSetup
from apps.governance.models import OwnerState
from apps.governance.services import bootstrap_owner


@transaction.atomic
def provision(username, email, *, initial_owner=False):
    validate_email(email)
    if not username or username != username.strip():
        raise ValidationError("Invalid administrator username.")
    U = get_user_model()
    names = list(U.objects.filter(username__iexact=username))
    emails = list(U.objects.filter(email__iexact=email))
    if names or emails:
        if len(names) != 1 or len(emails) != 1 or names[0].pk != emails[0].pk:
            raise ValidationError("Administrator identity conflicts with an existing account.")
        user = names[0]
        if (user.username != username or user.email != email or not user.is_active
                or not user.is_staff or not user.is_superuser):
            raise ValidationError("Existing administrator must be reconciled explicitly.")
        created = False
    else:
        if initial_owner and OwnerState.objects.exists():
            raise ValidationError("Existing owner; default account creation denied.")
        user = U(username=username, email=email, is_active=True, is_staff=True,
                 is_superuser=True)
        user.set_unusable_password()
        user.full_clean(exclude=["password"])
        user.save()
        created = True
    if initial_owner:
        state = OwnerState.objects.filter(pk=1).first()
        if state is None:
            bootstrap_owner(actor=user)
        elif state.owner_id != user.pk:
            raise ValidationError("Existing owner differs; explicit recovery required.")
    if not user.has_usable_password():
        AdministratorSetup.objects.get_or_create(user=user, defaults={"email": user.email})
    return user, created


@transaction.atomic
def provision_seed_owner(email):
    """Reconcile the persisted owner, not the historical bootstrap username.

    Only an uninitialized database selects the legacy bootstrap name. Keep the
    existing provision checks for unique email, canonical owner and active
    superuser; a mismatched deployment configuration fails closed.
    """
    state = OwnerState.objects.select_related("owner").filter(pk=1).first()
    username = state.owner.username if state is not None else "admin"
    return provision(username, email, initial_owner=True)
