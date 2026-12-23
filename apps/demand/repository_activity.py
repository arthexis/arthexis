"""Owner-imported GitHub observations, not execution or merge authority."""
from datetime import timedelta

from django.db.models import OuterRef, Subquery
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.services import local_operation
from .models import ProductRevision, ProductComponent, Repository, RepositoryActivity, RepositoryDeployment
from .products import COMPONENT_ROLES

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


def catalog(*, actor):
    with local_operation(actor=actor, operation="repository.activity.list", resource="catalog"):
        latest = ProductRevision.objects.filter(product_id=OuterRef("product_id")).order_by("-number")
        revisions = list(ProductRevision.objects.filter(
            id=Subquery(latest.values("id")[:1])).select_related("product").order_by("product_id")[:201])
        components = ProductComponent.objects.filter(revision__in=revisions[:200]).select_related("repository")
        groups = {}
        for component in components:
            groups.setdefault(component.revision_id, {}).setdefault(component.repository_id, []).append(component)
        ids = {pk for repos in groups.values() for pk in repos}
        tail = RepositoryActivity.objects.filter(repository_id=OuterRef("repository_id")).order_by("-captured_at", "-pk")
        snapshots = {r.repository_id:r for r in RepositoryActivity.objects.filter(
            repository_id__in=ids, id=Subquery(tail.values("id")[:1]))}
        def deployment_tails(success_only=False):
            query = RepositoryDeployment.objects.filter(repository_id__in=ids)
            if success_only:
                query = query.filter(succeeded=True)
            tail = query.filter(repository_id=OuterRef("repository_id")).order_by("-finished_at", "-pk")
            return {r.repository_id:r.document for r in query.filter(id=Subquery(tail.values("id")[:1]))}

        attempts = deployment_tails()
        deployments = deployment_tails(success_only=True)
        result = []
        now = timezone.now()
        for rev in revisions[:200]:
            rows = []
            for aliases in groups.get(rev.pk, {}).values():
                aliases.sort(key=lambda c: c.key)
                repo = aliases[0].repository
                item = snapshots.get(repo.pk)
                classifications = [{"key": c.key, "role": c.role, "purpose": c.purpose} for c in aliases]
                rank = min((COMPONENT_ROLES.index(c.role) if c.role in COMPONENT_ROLES else len(COMPONENT_ROLES))
                           for c in aliases)
                rows.append({"repository_id":repo.pk, "retirement_available":repo.provider=="github-inventory-v1", "name":repo.name, "data":item.document if item else None,
                             "classifications": classifications, "role_rank": rank,
                             "stale":bool(item and now-item.captured_at > FRESHNESS),
                             "deployment":deployments.get(repo.pk), "attempt":attempts.get(repo.pk)})
            rows.sort(key=lambda r: (r["role_rank"], r["name"].lower()))
            known = [r for r in rows if r["data"]]
            merges = [r["data"]["last_merge"] for r in known if r["data"]["last_merge"]]
            successful = [r["deployment"] for r in rows if r["deployment"]]
            attempted = [r["attempt"] for r in rows if r["attempt"]]
            last_deploy = max(successful, key=lambda d: _date(d["finished_at"]), default=None)
            last_attempt = max(attempted, key=lambda d: _date(d["finished_at"]), default=None)
            result.append({"key":rev.product.key,"name":rev.name,"lifecycle":rev.lifecycle,
                "repositories":rows,"coverage":len(known),"total":len(rows),
                "open_prs":sum(r["data"]["open_prs"] for r in known) if known else None,
                "open_issues":sum(r["data"]["open_issues"] for r in known) if known else None,
                "last_merge":max(merges,key=_date) if merges else None,
                "complete": 0 < len(known) == len(rows) and all(
                    r["data"]["merge_complete"] for r in known
                ),
                "stale":any(r["stale"] for r in known),
                "last_deploy":last_deploy, "last_attempt":last_attempt,
                "deployment_coverage":len(attempted)})
        return {"products":result,"truncated":len(revisions)>200}

def view(request):
    from django import forms
    from django.core.paginator import Paginator
    from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
    from arthexis.admin_site import render_operation
    from arthexis.navigation_query import navigation_query

    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])

    class Filter(forms.Form):
        q = forms.CharField(required=False, max_length=80, label="Product / repository")
        lifecycle = forms.ChoiceField(required=False, choices=[
            ("active","Active"),("all","All"),("planned","Planned"),
            ("maintenance","Maintenance"),("retired","Retired")])
        work = forms.ChoiceField(required=False, choices=[
            ("all","All"),("prs","Has open PRs"),("issues","Has open issues"),("none","No open work")])
        deployment = forms.ChoiceField(required=False, choices=[
            ("all","All"),("known","Successful deploy recorded"),("unknown","No successful receipt"),
            ("failed","Latest attempt failed")])
        freshness = forms.ChoiceField(required=False, choices=[
            ("all","All"),("fresh","Complete and fresh"),("stale","Stale"),("partial","Partial / missing")])
        sort = forms.ChoiceField(required=False, choices=[
            ("merge","Last merge"),("deploy","Last successful deploy"),("prs","Open PRs"),
            ("issues","Open issues"),("name","Product name")])
        direction = forms.ChoiceField(required=False, choices=[("desc","Descending"),("asc","Ascending")])

    defaults = {"q":"","lifecycle":"active","work":"all","deployment":"all",
                "freshness":"all","sort":"merge","direction":"desc"}
    fields = set(defaults) | {"page"}
    try:
        query = navigation_query(request.GET, fields)
    except ConfigurationError:
        return HttpResponseBadRequest("Invalid product filters.")
    values = {**defaults, **{k:query[k] for k in defaults if k in query}}
    form = Filter(values)
    if not form.is_valid():
        return HttpResponseBadRequest("Invalid product filters.")
    f = {k:form.cleaned_data[k] or defaults[k] for k in defaults}
    snapshot = catalog(actor=request.user)
    term = f["q"].casefold()

    def matches(row):
        if term and not any(term in v.casefold() for v in [row["name"], row["key"]]+[r["name"] for r in row["repositories"]]):
            return False
        if f["lifecycle"]!="all" and row["lifecycle"]!=f["lifecycle"]:
            return False
        work = f["work"]
        if (work=="prs" and not row["open_prs"]) or (work=="issues" and not row["open_issues"]):
            return False
        if work=="none" and (row["coverage"]!=row["total"] or row["stale"] or row["open_prs"]!=0 or row["open_issues"]!=0):
            return False
        dep = f["deployment"]
        if (dep=="known" and not row["last_deploy"]) or (dep=="unknown" and row["last_deploy"]):
            return False
        if dep=="failed" and (not row["last_attempt"] or row["last_attempt"]["state"]!="failed"):
            return False
        fresh = f["freshness"]
        return (fresh=="all" or fresh=="fresh" and row["complete"] and not row["stale"]
                or fresh=="stale" and row["stale"] or fresh=="partial" and not row["complete"])

    def sort_value(row):
        key = f["sort"]
        if key=="name":
            return row["name"].casefold()
        if key=="merge":
            return _date(row["last_merge"]) if row["last_merge"] else None
        if key=="deploy":
            return _date(row["last_deploy"]["finished_at"]) if row["last_deploy"] else None
        return row["open_"+key]

    rows = sorted((r for r in snapshot["products"] if matches(r)),key=lambda r:r["key"])
    known = [r for r in rows if sort_value(r) is not None]
    unknown = [r for r in rows if sort_value(r) is None]
    page = Paginator(sorted(known,key=sort_value,reverse=f["direction"]=="desc")+unknown,25).get_page(query.get("page",1))
    from urllib.parse import urlencode
    return render_operation(request, "admin/workbench_products.html", {
        "title":"Product catalog", "snapshot":snapshot, "page":page,
        "filter_form":form, "filter_query":urlencode(f),
    })
