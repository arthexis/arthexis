"""Owner-confirmed retirement requests; credentials remain on the collector."""
from django.http import Http404, HttpResponseNotAllowed
from django.shortcuts import redirect

from apps.configuration.codec import ConfigurationError
from apps.demand import retirement_queue
from apps.demand.retirement import assigned_systems
from apps.demand.models import Repository, RepositoryRetirement
from apps.governance.services import GovernanceConflict, local_operation
from arthexis.admin_site import render_operation


def view(request, repository_id):
    if request.method not in ("GET", "POST"):
        return HttpResponseNotAllowed(["GET", "POST"])
    with local_operation(actor=request.user, operation="repository.retirement.inspect",
                         resource=f"repository:{repository_id}"):
        repo = Repository.objects.filter(pk=repository_id, provider="github-inventory-v1").first()
        if repo is None:
            raise Http404
        targets = assigned_systems(repo)
        attempt = RepositoryRetirement.objects.filter(repository=repo).first()
        plan = None if attempt or repo.enabled or repo.status == "retired" else retirement_queue.plan(repo)
    status, error = 200, None
    if request.method == "POST":
        try:
            if request.POST.get("phase") != "confirm":
                raise ConfigurationError("Invalid retirement phase.")
            retirement_queue.request(actor=request.user, repository_id=repo.pk,
                expected_digest=request.POST.get("digest"), confirmation=request.POST.get("confirmation"))
            return redirect("admin:workbench-retirement", repository_id=repo.pk)
        except (ConfigurationError, GovernanceConflict):
            status, error = 409, "Retirement blocked or plan changed. Review before retrying."
    return render_operation(request, "admin/workbench_retirement.html", {
        "title": "Repository retirement", "repository": repo, "attempt": attempt,
        "targets": targets, "plan": plan, "error": error,
    }, status=status)
