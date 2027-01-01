"""Build pre-retirement issue histories for tests only."""
from uuid import UUID, uuid4, uuid5
from apps.configuration.codec import ConfigurationError, digest
from apps.configuration import services as config
from apps.configuration.models import Definition, Revision
from apps.governance.services import GovernanceConflict, local_operation
from apps.workflows import definitions, services
from apps.workflows.models import WorkflowDefinition, WorkflowRevision
from apps.demand import drives, issue_drive_source as sources, products, strategy, strategic_links
from apps.demand.models import IssueDriveBinding, ProductRevision, StrategicItem, StrategicRevision

KEY = "github-issue-drive-v1"
SUBJECT = {"schema_version": 1, "kind": "record", "fields": [{"id": "ready", "type": "boolean"}]}
GRAPH = {"schema_version": 1, "subject": {"definition": KEY, "revision": 1},
         "start": "work", "steps": {
             "work": {"kind": "wait", "edges": {"continue": {"target": "done"}}},
             "done": {"kind": "terminal", "result": "success"}}}


def lookup(*, actor, locator):
    """Queue an exact source read or return its current owner-scoped revision."""
    with local_operation(actor=actor, operation="drive.issue.lookup", resource="catalog") as auth:
        repo, number = sources.repository(locator)
        row = sources.IssueDriveSourceRequest.objects.filter(repository=repo, number=number).first()
        now = sources.timezone.now()
        if (not row or row.owner_epoch != auth.owner_epoch or
                row.status != "pending" and sources._metadata_changed(row) or
                now - row.requested_at > sources.MAX_AGE and
                (row.captured_at is None or now - row.captured_at > sources.MAX_AGE)):
            row, _ = sources.IssueDriveSourceRequest.objects.update_or_create(repository=repo, number=number,
                defaults=dict(request_id=uuid4(), requested_at=now, owner_epoch=auth.owner_epoch,
                              status="pending", captured_at=None, source=None))
        return {"status": row.status, "request_id": str(row.request_id),
                "source": row.source.document if row.source_id else None,
                "source_digest": row.source.digest if row.source_id else None}


def _candidates(repo):
    return [r for r in ProductRevision.objects.filter(components__repository=repo)
            .exclude(lifecycle="retired").select_related("product").distinct()
            if r.product.revisions.order_by("-number").first().pk == r.pk]


def preview(*, actor, locator, source_digest):
    """Review native source, product candidates and unresolved owner decisions."""
    with local_operation(actor=actor, operation="drive.issue.preview", resource="catalog") as auth:
        source = sources.require_source(locator, source_digest, auth.owner_epoch)
        prior = IssueDriveBinding.objects.filter(source__repository=source.repository,
            source__number=source.number).order_by("-pk").first()
        return {"source_digest": source.digest, "source": source.document,
                "product_revision_ids": [r.pk for r in _candidates(source.repository)],
                "story_revision_id": prior.story_revision_id if prior else None,
                "workflow_instance_id": prior.workflow_id if prior else None,
                "unresolved": ["Review explicit acceptance criteria and constraints.",
                               "Select product if ambiguous; optionally select an existing feature."],
                "execution_authorized": False}


def _workflow(actor, command_id):
    schema = Revision.objects.filter(definition__key=KEY, number=1).first()
    if schema is None:
        if Definition.objects.filter(key=KEY).exists():
            raise ConfigurationError("Reserved issue subject definition conflicts.")
        draft = config.create_definition(actor=actor, key=KEY, document=SUBJECT)
        draft = config.review_draft(actor=actor, definition_id=draft.pk, expected_version=draft.version)
        schema = config.publish_draft(actor=actor, definition_id=draft.pk, expected_version=draft.version)
    revision = WorkflowRevision.objects.filter(definition__key=KEY, number=1).first()
    if revision is None:
        if WorkflowDefinition.objects.filter(key=KEY).exists():
            raise ConfigurationError("Reserved issue workflow definition conflicts.")
        draft = definitions.create_definition(actor=actor, key=KEY, graph=GRAPH)
        draft = definitions.review_draft(actor=actor, definition_id=draft.pk, expected_version=draft.version)
        revision = definitions.publish_draft(actor=actor, definition_id=draft.pk, expected_version=draft.version)
    if schema.document != SUBJECT or revision.graph != GRAPH or revision.subject_revision_id != schema.pk:
        raise ConfigurationError("Reserved issue workflow contract changed.")
    subject = config.create_record(actor=actor, revision_id=schema.pk, values={"ready": True}, relations={})
    return services.start(actor=actor, revision_id=revision.pk, subject_id=subject.pk,
                          expected_subject_version=subject.version, command_id=uuid5(command_id, "workflow")).instance


def _product(actor, source, selected, command_id):
    candidates = _candidates(source.repository)
    if selected is not None:
        candidates = [r for r in candidates if r.pk == selected]
        if not candidates:
            raise ConfigurationError("Product is outside issue scope.")
    if len(candidates) > 1:
        raise ConfigurationError("Select an explicit product.")
    if candidates:
        return candidates[0]
    key = f"github-repo-{source.repository.external_id}"
    products.revise(actor=actor, key=key, expected_revision=0, command_id=uuid5(command_id, "product"),
                    name=source.repository.name, lifecycle="active", metadata={},
                    components=[{"key": "repository", "repository_id": source.repository_id}])
    return ProductRevision.objects.get(product__key=key, number=1)


def _feature(actor, product, selected, command_id):
    if selected is not None:
        feature = StrategicItem.objects.filter(pk=selected, kind="feature").first()
        latest = feature.revisions.order_by("-number").first() if feature else None
        if not latest or latest.lifecycle == "archived" or not latest.product_links.filter(
                product_revision__product=product.product).exists():
            raise ConfigurationError("Feature is outside product scope.")
        return feature.pk
    parent = None
    for kind in ("initiative", "investment", "feature"):
        key = f"github-product-{product.product_id}-{kind}"
        existing = StrategicItem.objects.filter(key=key, kind=kind, parent_id=parent).first()
        if existing:
            parent = existing.pk
            continue
        result = strategy.revise(actor=actor, key=key, kind=kind, parent_id=parent, expected_revision=0,
            title=f"GitHub work: {kind}", outcome="Track selected GitHub work.",
            criteria=[], constraints=[], lifecycle="in_progress", product_revision_ids=[product.pk],
            command_id=uuid5(command_id, kind))
        parent = result["item_id"]
    return parent


def _bind(actor, epoch, source, prior, selected, feature_id, criteria, constraints, command_id, request):
    if prior:
        selected = selected or prior.product.revisions.order_by("-number").first().pk
        feature_id = feature_id or prior.story_revision.item.parent_id
    product = _product(actor, source, selected, command_id)
    feature = _feature(actor, product, feature_id, command_id)
    key = f"github-issue-{source.external_id}"
    if prior and (prior.product_id != product.product_id or prior.story_revision.item.parent_id != feature):
        raise GovernanceConflict("Issue mapping cannot change product or feature.")
    if not prior and StrategicItem.objects.filter(key=key).exists():
        raise GovernanceConflict("Reserved story identity already exists.")
    workflow = prior.workflow if prior else _workflow(actor, command_id)
    outcome = source.document["body"].strip()
    if not outcome or len(outcome) > 4000:
        raise ConfigurationError("Issue outcome missing or exceeds Story budget.")
    result = strategy.revise(actor=actor, key=key, kind="story", parent_id=feature,
        expected_revision=prior.story_revision.number if prior else 0,
        title=source.document["title"], outcome=outcome, criteria=criteria,
        constraints=constraints, lifecycle="in_progress", product_revision_ids=[product.pk],
        command_id=uuid5(command_id, "story"))
    story = StrategicRevision.objects.get(item_id=result["item_id"], number=result["revision"])
    strategic_links.replace(actor=actor, key=key, revision=story.number, expected_link_revision=0,
        links=[{"kind": "workflow", "target_id": workflow.pk}], reason="Selected GitHub issue source",
        command_id=uuid5(command_id, "links"))
    return IssueDriveBinding.objects.create(source=source, story_revision=story, workflow=workflow,
        product=product.product, owner_epoch=epoch, command_id=command_id, digest=request)


def start(*, actor, locator, source_digest, product_revision_id, feature_id, criteria,
          constraints, execution_mode, command_id):
    """Create or reuse governed context; prepare one ordinary Drive handoff."""
    if type(command_id) is not UUID or not command_id.int:
        raise ConfigurationError("Exact nonzero command UUID required.")
    if execution_mode != "automatic":
        raise ConfigurationError("Only automatic execution mode is admitted.")
    with local_operation(actor=actor, operation="drive.issue.start", resource="catalog") as auth:
        source = sources.require_source(locator, source_digest, auth.owner_epoch)
        request = digest({"source": source.digest, "product": product_revision_id, "feature": feature_id,
                          "criteria": criteria, "constraints": constraints, "execution_mode": execution_mode})
        replay = IssueDriveBinding.objects.filter(command_id=command_id).first()
        if replay and (replay.digest != request or replay.owner_epoch != auth.owner_epoch):
            raise GovernanceConflict("Issue Drive command conflicts.")
        prior = IssueDriveBinding.objects.filter(source__repository=source.repository,
            source__number=source.number).order_by("-pk").first()
        if prior and prior.owner_epoch != auth.owner_epoch:
            raise GovernanceConflict("Issue Drive belongs to a superseded owner.")
        if prior and prior.source_id == source.pk:
            if prior.digest != request:
                raise GovernanceConflict("Issue mapping already exists; inspect existing Drive.")
            binding = prior
        else:
            binding = _bind(actor, auth.owner_epoch, source, prior, product_revision_id,
                            feature_id, criteria, constraints, command_id, request)
        ids = dict(story_revision_id=binding.story_revision_id,
                   product_revision_id=binding.story_revision.product_links.get().product_revision_id,
                   workflow_instance_id=binding.workflow_id)
        view = drives.preview(actor=actor, **ids)
        if view["drive_id"]:
            return view
        drives.prepare(actor=actor, **ids, expected_context_digest=view["context_digest"],
                       expected_sequence=0, command_id=uuid5(command_id, "handoff"), ttl_seconds=86400)
        return drives.preview(actor=actor, **ids)
