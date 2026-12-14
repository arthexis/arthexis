"""Read-only retirement status; no live fenced provider is configured."""
from django.http import Http404, HttpResponseNotAllowed

from apps.demand.retirement import assigned_systems
from apps.demand.models import Repository, RepositoryRetirement
from apps.governance.services import local_operation
from arthexis.admin_site import render_operation


def view(request, repository_id):
    if request.method != "GET":
        return HttpResponseNotAllowed(["GET"])
    with local_operation(actor=request.user, operation="repository.retirement.inspect",
                         resource=f"repository:{repository_id}"):
        repo = Repository.objects.filter(pk=repository_id, provider="github-inventory-v1").first()
        if repo is None:
            raise Http404
        targets = assigned_systems(repo)
        attempt = RepositoryRetirement.objects.filter(repository=repo).first()
    return render_operation(request, "admin/workbench_retirement.html", {
        "title": "Repository retirement", "repository": repo, "attempt": attempt, "targets": targets,
    })
