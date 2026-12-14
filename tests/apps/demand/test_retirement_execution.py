from contextlib import contextmanager
from uuid import uuid4

import pytest

from apps.demand import products, retirement, retirement_execution as service
from apps.demand.models import Repository, RepositoryRetirement
from apps.governance.services import GovernanceConflict
from tests.apps.demand.test_retirement import catalog, inventory

pytestmark = pytest.mark.django_db(transaction=True)


class DisposableProvider:
    def __init__(self, repo):
        self.repo = {"id": repo.external_id, "name": repo.name}
        self.nodes = ["first", "offline"]
        self.rows = [("first", True, []), ("offline", True, [])]
        self.deletes = 0
        self.deleted = False
        self.interrupt = False

    @contextmanager
    def guard(self, identity):
        yield self

    def tracked_nodes(self):
        return self.nodes

    def inventory(self):
        return inventory(*self.rows)

    def identity(self):
        return self.repo

    def delete_exact(self, identity):
        assert RepositoryRetirement.objects.get().state == "uncertain"
        self.deletes += 1
        self.deleted = True
        if self.interrupt:
            raise OSError("simulated transport interruption")

    def verify_deleted(self, identity):
        return {**self.repo, "deleted": self.deleted}


def args(catalog, provider):
    owner, repo = catalog
    snapshot = provider.inventory()
    plan = retirement.preview(actor=owner, repository_id=repo.pk, inventory=snapshot)
    return dict(actor=owner, repository_id=repo.pk, command_id=uuid4(), inventory=snapshot,
                expected_digest=plan["digest"], provider=provider)


def test_delete_and_catalog_reconcile(catalog):
    owner, repo = catalog
    other = Repository.objects.create(external_id=102, name="owner/public")
    products.revise(actor=owner,key="application",expected_revision=1,command_id=uuid4(),
        name="Application",lifecycle="active",metadata={},components=[
            {"key":"archive","repository_id":repo.pk},{"key":"public","repository_id":other.pk}])
    provider = DisposableProvider(repo)
    options = args(catalog,provider)
    row = service.execute(**options)
    assert row.state == "completed" and provider.deletes == 1
    repo.refresh_from_db()
    assert repo.status == "retired"
    assert len(products.describe(actor=owner,key="application",revision=2)["components"]) == 2
    assert products.describe(actor=owner,key="application")["components"] == [
        {"key":"public","repository_id":other.pk}]
    with pytest.raises(GovernanceConflict):
        service.execute(**options)
    assert service.reconcile(actor=owner,command_id=row.command_id,provider=provider).pk == row.pk
    assert provider.deletes == 1


def test_uncertain_never_repeats_delete(catalog):
    owner, repo = catalog
    provider = DisposableProvider(repo)
    provider.interrupt = True
    options = args(catalog,provider)
    with pytest.raises(OSError):
        service.execute(**options)
    assert RepositoryRetirement.objects.get().state == "uncertain"
    with pytest.raises(GovernanceConflict):
        service.execute(**options)
    assert service.reconcile(actor=owner,command_id=options["command_id"],provider=provider).state == "completed"
    assert provider.deletes == 1


@pytest.mark.parametrize("change", ["identity", "coverage", "deployed"])
def test_fresh_provider_gate(catalog, change):
    _, repo = catalog
    provider = DisposableProvider(repo)
    options = args(catalog,provider)
    if change == "identity":
        provider.repo["id"] += 1
    elif change == "coverage":
        provider.nodes.append("watchtower")
    else:
        provider.rows[0] = ("first", True, [repo.external_id])
    with pytest.raises(GovernanceConflict):
        service.execute(**options)
    assert provider.deletes == 0 and not RepositoryRetirement.objects.exists()


def test_unconfirmed_delete_cannot_finalize(catalog):
    owner, repo = catalog
    provider = DisposableProvider(repo)
    options = args(catalog,provider)
    provider.verify_deleted = lambda identity: {**identity, "deleted": False}
    with pytest.raises(GovernanceConflict):
        service.execute(**options)
    repo.refresh_from_db()
    assert repo.status == "inventory-only"
    assert RepositoryRetirement.objects.get().state == "uncertain"
    assert products.describe(actor=owner,key="application")["components"]
