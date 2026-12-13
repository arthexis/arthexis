"""Owner-governed current focus, independent of publication and provider admission."""

from uuid import UUID

from apps.configuration.codec import ConfigurationError, digest
from apps.governance.models import OwnerState
from apps.governance.services import GovernanceConflict, authorize, local_operation

from .models import CurrentFocus, IssueLink, PackagePull, Repository, Reservation
from .tetradic_focus import MAX_FOCUS, SUITS, FocusSelection, _valid_name, focus_geometry, public_focus_context


def _positive(value):
    return type(value) is int and 0 < value < 2**53


def _normalize(document):
    if type(document) is not list or len(document) > MAX_FOCUS:
        raise ConfigurationError("Bounded current focus list required.")
    result = []
    seen = set()
    for item in document:
        if (type(item) is not dict or item.keys() != {
                "repository_id", "polarity", "weight", "public", "demand_id"}
                or not _positive(item["repository_id"])
                or type(item["polarity"]) is not str or item["polarity"] not in SUITS
                or type(item["weight"]) is not int or not 1 <= item["weight"] <= 100
                or type(item["public"]) is not bool
                or (item["demand_id"] is not None and not _positive(item["demand_id"]))
                or item["repository_id"] in seen):
            raise ConfigurationError("Invalid or duplicate focus declaration.")
        seen.add(item["repository_id"])
        result.append(dict(item))
    return sorted(result, key=lambda item: item["repository_id"])


def _linked(demand_id, repository_id):
    return (
        IssueLink.objects.filter(demand_id=demand_id, issue__repository_id=repository_id).exists()
        or PackagePull.objects.filter(
            line__package__demand_id=demand_id, pull__repository_id=repository_id,
        ).exists()
    )


def _active(item):
    demand_id = item["demand_id"]
    return demand_id is None or (
        Reservation.objects.filter(demand_id=demand_id, released_at__isnull=True).exists()
        and _linked(demand_id, item["repository_id"])
    )


def _view(row, epoch):
    if row is None:
        return {"version": 0, "document": [], "current_epoch": True}
    return {"version": row.version, "document": row.document,
            "current_epoch": row.owner_epoch == epoch}


def inspect(*, actor):
    auth = authorize(actor=actor, operation="focus.inspect", resource="focus")
    return _view(CurrentFocus.objects.filter(pk=1).first(), auth.owner_epoch)


def replace(*, actor, expected_version, command_id, document):
    """Replace the only current declaration, serialized with owner recovery.

    An optional demand binding follows the actual active reservation. An unbound
    entry is an explicit owner declaration, not an inferred active workstream.
    Only the last command is replayable; older commands are fenced by version.
    """
    if (type(expected_version) is not int or not 0 <= expected_version < 2**31-1
            or type(command_id) is not UUID):
        raise ConfigurationError("Exact version and command UUID required.")
    normalized = _normalize(document)
    fingerprint = digest({"expected_version": expected_version, "document": normalized})
    with local_operation(actor=actor, operation="focus.replace", resource="focus") as auth:
        row = CurrentFocus.objects.filter(pk=1).first()
        if row is not None and row.command_id == command_id:
            if (row.request_digest != fingerprint or row.actor_id != auth.actor_id
                    or row.owner_epoch != auth.owner_epoch):
                raise GovernanceConflict("Current focus command conflicts.")
            return _view(row, auth.owner_epoch)
        if expected_version != (row.version if row else 0):
            raise GovernanceConflict("Current focus changed.")
        resolved = []
        names = set()
        for item in normalized:
            repo = Repository.objects.filter(pk=item["repository_id"], enabled=True).first()
            if repo is None or not _valid_name(repo.name):
                raise ConfigurationError("Focus repository unavailable.")
            if repo.name.casefold() in names:
                raise ConfigurationError("Duplicate focus repository name.")
            names.add(repo.name.casefold())
            if item["demand_id"] is not None and not _active(item):
                raise ConfigurationError("Focus demand must be reserved and linked.")
            resolved.append({**item, "provider": repo.provider,
                             "external_id": repo.external_id, "full_name": repo.name})
        row, _ = CurrentFocus.objects.update_or_create(pk=1, defaults={
            "version": expected_version + 1, "document": resolved,
            "actor_id": auth.actor_id, "owner_epoch": auth.owner_epoch,
            "command_id": command_id, "request_digest": fingerprint,
        })
        return _view(row, auth.owner_epoch)


def _current_entries(row):
    if row is None:
        return []
    state = OwnerState.objects.filter(pk=1, owner__is_active=True, owner__is_superuser=True).first()
    if state is None or row.owner_epoch != state.epoch or row.actor_id != state.owner_id:
        return []
    entries = []
    for item in row.document:
        if not _active(item):
            continue
        if Repository.objects.filter(
            pk=item["repository_id"], enabled=True, provider=item["provider"],
            external_id=item["external_id"], name=item["full_name"],
        ).exists():
            entries.append(item)
    return entries


def public_context(*, evidence, now):
    """Trusted server-side evidence only; no endpoint or provider calls here.

    The real GitHub namespace is explicit. Fixture registrations must never
    become public through matching numeric IDs.
    """
    row = CurrentFocus.objects.filter(pk=1).first()
    items = _current_entries(row)
    selections = [
        FocusSelection(item["external_id"], item["full_name"], item["polarity"], item["weight"])
        for item in items if item["public"] and item["provider"] == "github"
    ]
    return public_focus_context(selections, evidence, now=now)


def owner_context(*, actor):
    """Private projection with contextual repository links; never cache publicly."""
    auth = authorize(actor=actor, operation="focus.inspect", resource="focus")
    row = CurrentFocus.objects.filter(pk=1).first()
    entries = _current_entries(row) if row and row.owner_epoch == auth.owner_epoch else []
    # Use local registry IDs for layout, not cross-provider external IDs.
    selections = [
        FocusSelection(item["repository_id"], item["full_name"], item["polarity"], item["weight"])
        for item in entries
    ]
    context = focus_geometry(selections)
    by_url = {point["href"]: point for point in context["points"]}
    menus = []
    for item in entries:
        # Only known GitHub namespaces receive GitHub links.
        url = "https://github.com/" + item["full_name"]
        if item["provider"] != "github":
            for point in context["points"]:
                if point.get("href") == url:
                    point.pop("href", None)
            continue
        if url not in by_url:
            continue
        menus.append({
            "label": item["full_name"],
            "links": [
                {"label": label, "href": url + suffix}
                for label, suffix in (
                    ("GitHub", ""), ("Issues", "/issues"), ("Pull requests", "/pulls"),
                    ("Actions", "/actions"), ("Releases", "/releases"),
                )
            ],
        })
    return {**context, "menus": menus, "selection": _view(row, auth.owner_epoch)}
