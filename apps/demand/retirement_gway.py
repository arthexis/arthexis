"""Project scoped GWay observations into a non-authoritative retirement preview."""
from apps.configuration.codec import ConfigurationError
from .retirement import assigned_systems, preview


def preview_report(*, actor, repository, report):
    if (type(report) is not dict or report.get("schema") != "gway-remote/repository-retirement/v1"
            or report.get("repository") != repository.name
            or type(report.get("repository_id")) is not int
            or report["repository_id"] != repository.external_id
            or report.get("scope") != "repository_assigned_systems"
            or report.get("identity_verified") is not True
            or report.get("deletion_authority") is not False
            or type(report.get("nodes")) is not list or type(report.get("blockers")) is not list):
        raise ConfigurationError("Invalid GWay retirement evidence.")
    rows = []
    for row in report["nodes"]:
        if (type(row) is not dict or type(row.get("node")) is not str
                or row.get("declaration") not in ("matched", "invalid", "no_match", "unavailable")
                or row.get("installed") != "unknown" or row.get("pending") != "unknown"
                or row.get("complete") is not False):
            raise ConfigurationError("Unrecognized GWay retirement evidence.")
        rows.append({"node": row["node"], "complete": False,
                     "repository_ids": [repository.external_id] if row["declaration"] == "matched" else []})
    if sorted(r["node"] for r in rows) != assigned_systems(repository):
        raise ConfigurationError("Assigned systems changed; collect fresh GWay evidence.")
    plan = preview(actor=actor, repository_id=repository.pk,
                   inventory={"captured_at": report.get("captured_at"), "nodes": rows})
    return {"plan": plan, "provider_blockers": report["blockers"], "deletion_authority": False}
