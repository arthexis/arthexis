"""Read-only architecture projection over sealed graph and product revisions."""
from django.http import Http404, HttpResponseBadRequest, HttpResponseNotAllowed

from apps.configuration.codec import ConfigurationError
from apps.governance.services import local_operation
from arthexis.admin_site import render_operation
from arthexis.navigation_query import navigation_query

from . import dependency_graph as graph
from .models import ProductRevision, DependencySnapshot, ReleaseInstallation
from .repository_deployment import target_receipts
from .architecture_diagram import diagram
from .products import COMPONENT_ROLES


def architecture(*, actor, key):
    with local_operation(actor=actor, operation="product.describe", resource=f"product:{key}"):
        revision = ProductRevision.objects.filter(product__key=key).select_related("product").order_by("-number").first()
        if revision is None:
            raise Http404("Unknown product.")
        components = list(revision.components.select_related("repository").order_by("key"))
        components.sort(key=lambda c: (COMPONENT_ROLES.index(c.role) if c.role in COMPONENT_ROLES
                                      else len(COMPONENT_ROLES), c.key))
        keys = {f"repository:{c.repository_id}" for c in components}
        latest = DependencySnapshot.objects.order_by("-number").first()
        coverage, relationships = {}, []
        if latest:
            # Verify the entire existing seal, then project only relevant repository edges.
            with local_operation(actor=actor, operation="dependency.inspect", resource="dependency:graph"):
                snapshot, nodes, edges = graph._load(latest.pk)
                by_key = {n["key"]: n for n in nodes}
                for k in keys:
                    if k in by_key:
                        node = by_key[k]
                        coverage[k] = {"status": graph._coverage_at(node, snapshot.created_at, snapshot.freshness_days),
                                       "extraction": node["observation"].get("extraction")}
                for edge in edges:
                    a,b = edge["consumer"],edge["supplier"]
                    if not (a.startswith("repository:") and b.startswith("repository:") and (a in keys or b in keys)):
                        continue
                    relationships.append({"consumer": by_key[a]["observation"]["name"],
                        "supplier": by_key[b]["observation"]["name"],
                        "consumer_key": a, "supplier_key": b, "kind": edge["kind"],
                        "external": a not in keys or b not in keys, "evidence": edge["evidence"],
                        "confidence": ("stale or unavailable", "inferred", "declared", "owner confirmed")[
                            graph._strength(edge, by_key, snapshot.created_at, snapshot.freshness_days)]})
        rows = [{"component": c, "coverage": coverage.get(f"repository:{c.repository_id}", {"status":"missing"})}
                for c in components]
        repo_ids = {c.repository_id for c in components}
        receipts = target_receipts(actor=actor, repository_ids=repo_ids)
        # Release intentions retain their original product revision, including historical ones.
        installations = list(ReleaseInstallation.objects.filter(artifact__release__product_id=revision.product_id)
                             .select_related("artifact__component__repository", "artifact__release__revision")
                             .order_by("target", "artifact_id", "pk")[:201])
        return {"revision": revision, "rows": rows, "snapshot": latest,
                "diagram": diagram(relationships, keys),
                "deployments": receipts,
                "unobserved_repositories": sorted({c.repository.name for c in components
                    if c.repository_id not in {r["repository_id"] for r in receipts}}),
                "installations": installations[:200], "installations_truncated": len(installations)>200,
                "relationships": relationships,
                "repository_count": len(keys), "coverage_count": sum(
                    bool(coverage.get(k, {}).get("extraction")) for k in keys)}


def view(request, key):
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    try:
        navigation_query(request.GET, set())
    except ConfigurationError:
        return HttpResponseBadRequest("Invalid architecture filters.")
    data = architecture(actor=request.user, key=key)
    return render_operation(request, "admin/workbench_product_architecture.html",
                            {"title": "Product architecture", **data})
