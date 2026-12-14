from uuid import uuid4

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.configuration.codec import ConfigurationError
from apps.demand import dependency_graph as graph, products, strategic_links, strategy
from apps.demand.models import DependencySnapshot, ProductComponent, Repository, StrategicRevision
from apps.governance.services import GovernanceConflict, bootstrap_owner
from tests.apps.demand.test_strategy import _args

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    user = django_user_model.objects.create_superuser(username="graph-owner")
    bootstrap_owner(actor=user)
    return user


def stamp():
    return timezone.now().isoformat().replace("+00:00", "Z")


def evidence(time, source="fixture_declaration", revision="a"*40):
    return {"source": source, "source_revision": revision, "version_constraint": "fixture-v1",
            "scope": "build", "observed_at": time, "locator": "fixture manifest",
            "confidence": {"fixture_declaration": "declared", "fixture_inference": "inferred",
                           "owner_assertion": "owner_confirmed"}[source]}


def edge(a, b, time, kind="manifest"):
    return {"consumer": f"repository:{a.pk}", "supplier": f"repository:{b.pk}", "kind": kind,
            "evidence": evidence(time)}


def cover(repo, time, status="observed"):
    return {"repository_id": repo.pk, "status": status, "source_revision": "a"*40 if status == "observed" else None,
            "observed_at": time, "reason": "fixture coverage"}


def test_complete_census_cycle_impact_and_history(owner):
    Repository.objects.bulk_create([Repository(external_id=i+1, name=f"fixture/repo-{i}", enabled=i != 5)
                                    for i in range(350)])
    repos = list(Repository.objects.order_by("pk"))
    a, b, c, d, missing, disabled = repos[:6]
    time = stamp()
    coverage = [cover(a, time), cover(b, time), cover(c, time), cover(d, time, "inaccessible"),
                cover(missing, time, "missing"), cover(disabled, time, "archived")]
    edges = [edge(a, b, time), edge(b, c, time, "api"), edge(c, a, time, "runtime")]
    products.revise(actor=owner, key="service", expected_revision=0, name="Service", lifecycle="active",
                    components=[{"key": "core", "repository_id": a.pk}], metadata={}, command_id=uuid4())
    component = ProductComponent.objects.get()
    initiative = strategy.revise(**_args(owner, "initiative", "initiative"))
    investment = strategy.revise(**_args(owner, "investment", "investment", initiative["item_id"]))
    feature = strategy.revise(**_args(owner, "feature", "feature", investment["item_id"]))
    strategic_links.replace(actor=owner, key="feature", revision=1, expected_link_revision=0,
                            links=[{"kind": "component", "target_id": component.pk}],
                            reason="Reviewed component", command_id=uuid4())
    feature_revision = StrategicRevision.objects.get(item_id=feature["item_id"])
    args = dict(actor=owner, expected_number=0, command_id=uuid4(), coverage=coverage, edges=edges)
    first = graph.capture(**args)
    assert first["node_count"] == 354 and first["edge_count"] == 5
    assert first == graph.capture(**{**args, "edges": list(reversed(edges))})
    assert not first["global_census_verified"]
    snapshot = first["snapshot_id"]
    rows, offset = [], 0
    while offset is not None:
        page = graph.inspect(actor=owner, snapshot_id=snapshot, section="coverage", offset=offset, limit=100)
        rows.extend(page["items"])
        offset = page["next_cursor"]
    assert len(rows) == 350 and len({n["key"] for n in rows}) == 350
    by_id = {row["native_id"]: row["observation"]["coverage"] for row in rows}
    assert by_id[d.pk] == "inaccessible" and by_id[missing.pk] == "missing"
    assert by_id[disabled.pk] == "disabled" and by_id[repos[-1].pk] == "unknown"
    cycle = graph.cycles(actor=owner, snapshot_id=snapshot)
    assert cycle["cyclic_component_count"] == 1 and cycle["total"] == 3
    downstream = graph.impact(actor=owner, snapshot_id=snapshot, root=f"repository:{b.pk}", direction="downstream")
    keys = {item["key"] for item in downstream["items"]}
    assert f"strategy:{feature_revision.pk}" in keys
    assert f"repository:{repos[-1].pk}" not in keys
    upstream = graph.impact(actor=owner, snapshot_id=snapshot, root=f"repository:{a.pk}", direction="upstream")
    assert upstream["total"] == 2
    second = graph.capture(**{**args, "expected_number": 1, "command_id": uuid4(), "edges": []})
    assert second["digest"] != first["digest"]
    assert graph.cycles(actor=owner, snapshot_id=second["snapshot_id"])["total"] == 0
    assert graph.cycles(actor=owner, snapshot_id=snapshot)["total"] == 3
    assert len(graph.list_snapshots(actor=owner)["snapshots"]) == 2


def test_fail_closed_and_owner_scope(owner, django_user_model, monkeypatch):
    a = Repository.objects.create(external_id=11, name="fixture/a")
    b = Repository.objects.create(external_id=22, name="fixture/b")
    time = stamp()
    args = dict(actor=owner, expected_number=0, command_id=uuid4(), coverage=[cover(a, time)], edges=[edge(a,b,time)])
    with pytest.raises(ConfigurationError):
        graph.capture(**{**args, "coverage": []})
    assert DependencySnapshot.objects.count() == 0
    result = graph.capture(**args)
    with pytest.raises(GovernanceConflict):
        graph.capture(**{**args, "edges": []})
    other = django_user_model.objects.create_superuser(username="not-owner")
    with pytest.raises(PermissionDenied):
        graph.inspect(actor=other, snapshot_id=result["snapshot_id"], section="nodes")
    monkeypatch.setattr(graph, "MAX_NODES", 1)
    with pytest.raises(ConfigurationError):
        graph.capture(**{**args, "expected_number": 1, "command_id": uuid4()})
    assert DependencySnapshot.objects.count() == 1


def test_static_extraction_and_incremental_freshness(owner):
    from datetime import timedelta
    from apps.demand import dependency_extract

    a = Repository.objects.create(external_id=11, name="fixture/a")
    b = Repository.objects.create(external_id=22, name="fixture/b")
    c = Repository.objects.create(external_id=33, name="fixture/c")
    old = (timezone.now() - timedelta(days=8)).isoformat().replace("+00:00", "Z")
    now = stamp()
    extracted = dependency_extract.extract(actor=owner, repository_id=a.pk, source_revision="a"*40,
        observed_at=old, files=[
            {"path": "requirements.txt", "content": "b @ git+https://github.com/fixture/b.git@v1\nexternal>=2\n"},
            {"path": "package.json", "content": '{"dependencies":{"c":"git+https://github.com/fixture/c.git#main"}}'},
            {"path": "unsupported.sh", "content": "exit 99"},
        ])
    assert extracted["coverage"]["status"] == "partial"
    assert extracted["unresolved_declarations"] == 1 and extracted["unsupported_files"] == 1
    assert {e["supplier"] for e in extracted["edges"]} == {f"repository:{b.pk}", f"repository:{c.pk}"}
    first = graph.capture(actor=owner, expected_number=0, command_id=uuid4(),
        coverage=[extracted["coverage"], cover(b, now)], edges=extracted["edges"] + [edge(b,c,now)])
    view = graph.confidence_impact(actor=owner, snapshot_id=first["snapshot_id"],
                                   root=f"repository:{a.pk}", direction="upstream")
    assert {item["confidence"] for item in view["items"]} == {"stale_or_unavailable"}
    args = dict(actor=owner, base_snapshot_id=first["snapshot_id"], command_id=uuid4(),
                coverage=[cover(b, now)], edges=[])
    second = graph.incremental(**args)
    assert graph.incremental(**args) == second
    assert second["edge_count"] == 2
    assert second["freshness_days"] == 7
    assert graph.inspect(actor=owner, snapshot_id=first["snapshot_id"], section="edges")["total"] == 3
    view = graph.confidence_impact(actor=owner, snapshot_id=second["snapshot_id"],
                                   root=f"repository:{a.pk}", direction="upstream")
    assert {item["confidence"] for item in view["items"]} == {"stale_or_unavailable"}
    with pytest.raises(GovernanceConflict):
        graph.incremental(**{**args, "command_id": uuid4()})
    third = graph.incremental(actor=owner, base_snapshot_id=second["snapshot_id"], command_id=uuid4(),
                              coverage=[cover(b, now)], edges=[], freshness_days=30)
    assert third["freshness_days"] == 30
    view = graph.confidence_impact(actor=owner, snapshot_id=third["snapshot_id"],
                                   root=f"repository:{a.pk}", direction="upstream")
    assert {item["confidence"] for item in view["items"]} == {"declared"}


def test_strongest_path_not_shortest_weak_path(owner):
    a,b,c = [Repository.objects.create(external_id=i, name=f"fixture/{i}") for i in range(1,4)]
    time = stamp()
    weak = edge(a,c,time)
    weak["evidence"] = evidence(time, "fixture_inference")
    result = graph.capture(actor=owner, expected_number=0, command_id=uuid4(),
                           coverage=[cover(r,time) for r in (a,b,c)], edges=[weak,edge(a,b,time),edge(b,c,time)])
    impact = graph.confidence_impact(actor=owner, snapshot_id=result["snapshot_id"],
                                     root=f"repository:{a.pk}", direction="upstream")
    target = next(item for item in impact["items"] if item["key"] == f"repository:{c.pk}")
    assert target["confidence"] == "declared" and target["distance"] == 2


def test_static_lockfile_go_and_python_import_adapters(owner):
    from apps.demand import dependency_extract
    a = Repository.objects.create(external_id=1, name="fixture/a")
    b = Repository.objects.create(external_id=2, name="fixture/b")
    result = dependency_extract.extract(actor=owner, repository_id=a.pk, source_revision="a"*40,
        observed_at=stamp(), module_map={"library": "https://github.com/fixture/b"}, files=[
            {"path": "package-lock.json", "content": '{"packages":{"":{"name":"a"},"node_modules/b":{"resolved":"git+https://github.com/fixture/b.git#abc"}}}'},
            {"path": "go.mod", "content": "module example.com/a\nrequire github.com/fixture/b v1.2.3\n"},
            {"path": "source.py", "content": "import library\nimport unknown\nraise RuntimeError('must never execute')"},
        ])
    assert result["supported_files"] == 3 and result["unresolved_declarations"] == 1
    assert {edge["kind"] for edge in result["edges"]} == {"manifest", "lockfile", "import"}
    assert all(edge["supplier"] == f"repository:{b.pk}" for edge in result["edges"])
    assert next(edge for edge in result["edges"] if edge["kind"] == "import")["evidence"]["confidence"] == "inferred"
    assert result["gaps"] == [{"path": "source.py", "index": 2, "reason": "unresolved_or_ambiguous_identity"}]


def test_inventory_only_architecture_evidence(owner, django_user_model):
    from apps.demand import dependency_extract

    a, b = [Repository.objects.create(provider="github-inventory-v1", external_id=i,
            name=f"example/repo-{i}", enabled=False, status="inventory-only") for i in (1, 2)]
    disabled = Repository.objects.create(external_id=3, name="example/disabled", enabled=False)
    archived = Repository.objects.create(provider="github-inventory-v1", external_id=4,
        name="example/archived", enabled=False, status="archived")
    args = dict(actor=owner, repository_id=a.pk, source_revision="a"*40, observed_at=stamp(),
                files=[{"path": "pyproject.toml", "content": '[project]\ndependencies=["repo @ git+https://github.com/example/repo-2.git@v1"]\n'}])
    result = dependency_extract.extract(**args)
    assert result["coverage"]["status"] == "partial"
    assert result["edges"][0]["supplier"] == f"repository:{b.pk}"
    assert result["edges"][0]["evidence"]["source_revision"] == "a"*40
    for blocked in (disabled, archived):
        with pytest.raises(ConfigurationError):
            dependency_extract.extract(**{**args, "repository_id": blocked.pk})
    other = django_user_model.objects.create_superuser(username="architecture-nonowner")
    with pytest.raises(PermissionDenied):
        dependency_extract.extract(**{**args, "actor": other})
    captured = graph.capture(actor=owner, expected_number=0, command_id=uuid4(),
        coverage=[result["coverage"]], edges=result["edges"])
    view = graph.confidence_impact(actor=owner, snapshot_id=captured["snapshot_id"],
        root=f"repository:{a.pk}", direction="upstream")
    assert view["root_coverage"] == "partial"
    assert view["items"][0]["confidence"] == "declared"
    assert not Repository.objects.filter(pk__in=[a.pk,b.pk,disabled.pk,archived.pk], enabled=True).exists()
