"""Owner-imported GitHub observations, not execution or merge authority."""
from datetime import timedelta

from django.db.models import OuterRef, Subquery
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation
from .models import ProductRevision, ProductComponent, Repository, RepositoryActivity

FIELDS = {"external_id", "name", "captured_at", "default_branch", "main_exists",
          "open_prs", "open_issues", "last_merge", "last_merge_pr", "merge_complete"}
MAX_ROWS = 200
FRESHNESS = timedelta(hours=24)


def _date(value):
    try:
        result = parse_datetime(value) if isinstance(value, str) else None
    except ValueError:
        result = None
    if result is None or timezone.is_naive(result):
        raise ConfigurationError("Timestamp with offset required.")
    return result


def ingest(*, actor, rows):
    if type(rows) is not list or not 1 <= len(rows) <= MAX_ROWS:
        raise ConfigurationError("Invalid activity batch.")
    seen = set()
    with local_operation(actor=actor, operation="repository.activity.import", resource="catalog") as auth:
        for row in rows:
            if type(row) is not dict or row.keys() != FIELDS:
                raise ConfigurationError("Invalid activity fields.")
            ext = row["external_id"]
            if type(ext) is not int or not 1 <= ext <= 2**53-1 or ext in seen:
                raise ConfigurationError("Invalid or duplicate repository identity.")
            seen.add(ext)
            repo = Repository.objects.filter(provider="github-inventory-v1", external_id=ext,
                                             name=row["name"], enabled=False).first()
            if repo is None:
                raise ConfigurationError("Repository identity not in imported inventory.")
            captured = _date(row["captured_at"])
            if captured > timezone.now() + timedelta(minutes=5):
                raise ConfigurationError("Future capture time.")
            for k in ("open_prs", "open_issues"):
                if type(row[k]) is not int or not 0 <= row[k] <= 2**31-1:
                    raise ConfigurationError("Invalid count.")
            if type(row["main_exists"]) is not bool or type(row["merge_complete"]) is not bool:
                raise ConfigurationError("Invalid merge coverage.")
            branch = row["default_branch"]
            if branch is not None and (type(branch) is not str or not 1 <= len(branch) <= 255):
                raise ConfigurationError("Invalid default branch.")
            stamp, number = row["last_merge"], row["last_merge_pr"]
            if (stamp is None) != (number is None):
                raise ConfigurationError("Invalid merge evidence.")
            if stamp is not None and (_date(stamp) > captured or type(number) is not int or not 1 <= number <= 2**31-1):
                raise ConfigurationError("Invalid merge evidence.")
            fingerprint = digest(row)
            prior = RepositoryActivity.objects.filter(repository=repo, captured_at=captured).first()
            if prior:
                if prior.digest != fingerprint:
                    raise ConfigurationError("Conflicting capture.")
                continue
            RepositoryActivity.objects.create(repository=repo, captured_at=captured, document=row,
                digest=fingerprint, actor_id=auth.actor_id, owner_epoch=auth.owner_epoch)
    return {"repositories": len(seen)}


def catalog(*, actor, after_id=0):
    if type(after_id) is not int or not 0 <= after_id <= 2**53-1:
        raise ConfigurationError("Invalid cursor.")
    with local_operation(actor=actor, operation="repository.activity.list", resource="catalog"):
        latest = ProductRevision.objects.filter(product_id=OuterRef("product_id")).order_by("-number")
        revisions = list(ProductRevision.objects.filter(product_id__gt=after_id,
            id=Subquery(latest.values("id")[:1])).select_related("product").order_by("product_id")[:51])
        components = ProductComponent.objects.filter(revision__in=revisions[:50]).select_related("repository")
        groups = {}
        for component in components:
            groups.setdefault(component.revision_id, {})[component.repository_id] = component.repository
        ids = {pk for repos in groups.values() for pk in repos}
        tail = RepositoryActivity.objects.filter(repository_id=OuterRef("repository_id")).order_by("-captured_at", "-pk")
        snapshots = {r.repository_id:r for r in RepositoryActivity.objects.filter(
            repository_id__in=ids, id=Subquery(tail.values("id")[:1]))}
        result = []
        now = timezone.now()
        for rev in revisions[:50]:
            rows = []
            for repo in sorted(groups.get(rev.pk, {}).values(), key=lambda r:r.name.lower()):
                item = snapshots.get(repo.pk)
                rows.append({"name":repo.name, "data":item.document if item else None,
                             "stale":bool(item and now-item.captured_at > FRESHNESS)})
            known = [r for r in rows if r["data"]]
            merges = [r["data"]["last_merge"] for r in known if r["data"]["last_merge"]]
            result.append({"key":rev.product.key,"name":rev.name,"lifecycle":rev.lifecycle,
                "repositories":rows,"coverage":len(known),"total":len(rows),
                "open_prs":sum(r["data"]["open_prs"] for r in known) if known else None,
                "open_issues":sum(r["data"]["open_issues"] for r in known) if known else None,
                "last_merge":max(merges,key=_date) if merges else None,
                "complete":len(known)==len(rows) and all(r["data"]["merge_complete"] for r in known),
                "stale":any(r["stale"] for r in known)})
        return {"products":result,"next_cursor":revisions[49].product_id if len(revisions)>50 else None}


def view(request):
    from django import forms
    from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    class Filter(forms.Form):
        after_id = forms.IntegerField(required=False, min_value=0, max_value=2**53-1)

    form = Filter(request.GET)
    if not form.is_valid():
        return HttpResponseBadRequest("Invalid product page.")
    return render_operation(request, "admin/workbench_products.html", {
        "title": "Product catalog",
        "snapshot": catalog(actor=request.user, after_id=form.cleaned_data["after_id"] or 0),
    })
