from uuid import UUID, uuid4

import pytest
from django.core.exceptions import PermissionDenied

from apps.configuration.codec import ConfigurationError
from apps.governance.services import GovernanceConflict, bootstrap_owner, recover_owner_locally
from apps.integrations import federation
from apps.integrations.models import FederationIdentity, PeerConsent

pytestmark = pytest.mark.django_db


def test_local_identity_and_consent(django_user_model):
    owner = django_user_model.objects.create_superuser(username="federation-owner")
    other = django_user_model.objects.create_superuser(username="federation-other")
    bootstrap_owner(actor=owner)
    assert federation.identity(actor=owner) == {"instance_id": None, "initialized": False,
        "exchange_available": False, "transport_available": False, "external_writes": False}
    with pytest.raises(PermissionDenied):
        federation.initialize(actor=other, command_id=uuid4())
    command = uuid4()
    identity = federation.initialize(actor=owner, command_id=command)
    assert federation.initialize(actor=owner, command_id=command) == identity
    assert FederationIdentity.objects.count() == 1
    with pytest.raises(GovernanceConflict):
        federation.initialize(actor=owner, command_id=uuid4())
    local = UUID(identity["instance_id"])
    peer = uuid4()
    args = dict(actor=owner, instance_id=local, peer_id=peer, expected_number=0,
                status="proposed", inbound=["product_projection"], outbound=[], command_id=uuid4())
    for changes in ({"peer_id": local}, {"instance_id": uuid4()}, {"inbound": ["workspace"]}):
        with pytest.raises(ConfigurationError):
            federation.consent(**{**args, **changes})
    with pytest.raises(PermissionDenied):
        federation.consent(**{**args, "actor": other})
    proposed = federation.consent(**args)
    assert federation.consent(**args) == proposed
    assert not proposed["reciprocal_verified"] and not proposed["exchange_available"]
    with pytest.raises(GovernanceConflict):
        federation.consent(**{**args, "outbound": ["product_projection"]})
    with pytest.raises(GovernanceConflict):
        federation.consent(**{**args, "command_id": uuid4()})
    revoke = {**args, "expected_number": 1, "status": "revoked", "inbound": [], "command_id": uuid4()}
    revoked = federation.consent(**revoke)
    assert federation.consent(**revoke) == revoked
    assert federation.history(actor=owner, peer_id=peer, limit=1)["next_cursor"] == 1
    assert federation.history(actor=owner, peer_id=peer, after_number=1)["revisions"][0]["status"] == "revoked"
    with pytest.raises(ConfigurationError):
        PeerConsent.objects.update(status="proposed")
    recover_owner_locally(owner_id=other.pk, expected_epoch=1)
    assert federation.identity(actor=other) == identity
    with pytest.raises(PermissionDenied):
        federation.consent(**args)
    with pytest.raises(GovernanceConflict):
        federation.consent(**{**revoke, "actor": other})
    assert not any(row["current_authority"] for row in federation.history(actor=other, peer_id=peer)["revisions"])
    assert not federation.identity(actor=other)["external_writes"]
