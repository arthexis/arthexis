import pytest
from django.core.management import call_command, CommandError

from apps.governance.models import OwnerState


@pytest.mark.django_db
def test_explicit_local_bootstrap_and_recovery(django_user_model):
    owner = django_user_model.objects.create_superuser(username="owner")
    second = django_user_model.objects.create_superuser(username="second")
    with pytest.raises(CommandError):
        call_command("governance_owner", owner.pk)
    call_command("governance_owner", owner.pk, confirm_local_operator=True)
    call_command("governance_owner", second.pk, recover_epoch=1, confirm_local_operator=True)
    state = OwnerState.objects.get(pk=1)
    assert state.owner_id == second.pk and state.epoch == 2
