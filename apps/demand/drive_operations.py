"""Closed Drive operation contracts shared by manual and fixture callers."""
from copy import deepcopy
from dataclasses import dataclass
from uuid import UUID

from django.db import transaction

from apps.configuration.codec import ConfigurationError, canonical_json

from . import drive_contract as contract, drives, release_train_drive, release_train_mcp, issue_drive_source, issue_drives
from .product_operations import _validate
from .product_results import BOOLEAN, HASH, ID, NULL_ID, STRING, array, nullable, obj

UUID_TEXT = {"type": "string", "format": "uuid", "maxLength": 36}
SEQUENCE = {"type": "integer", "minimum": 0, "maximum": contract.MAX_REVISION}
VERSION = {"type": "integer", "enum": [1]}


def text(maximum):
    return {"type": "string", "maxLength": maximum}


def choice(values):
    return {"type": "string", "enum": sorted(values)}


CONTEXT_IDS = {"story_revision_id": ID, "product_revision_id": ID, "workflow_instance_id": ID}
PINS = obj(**CONTEXT_IDS, workflow_version=ID, workflow_step=text(80),
           baseline_digest=HASH, gate_set_digest=HASH, policy_digest=HASH, owner_epoch=ID)
HANDOFF = obj(**PINS["properties"], schema_version=VERSION, drive_id=UUID_TEXT,
              attempt_id=UUID_TEXT, expires_at=ID)
REPORT = obj(schema_version=VERSION, command_id=UUID_TEXT, handoff_digest=HASH,
             summary=text(1000), decision_summary=text(1000), blockers=array(text(240), 16),
             criterion_observations=array(obj(criterion_index={"type": "integer", "minimum": 0, "maximum": 63},
                                              observation=choice(contract.OBSERVATIONS), summary=text(240)), 64),
             evidence_refs=array(obj(kind=choice(contract.EVIDENCE_KINDS), id=ID), 32),
             next_action=choice(contract.NEXT_ACTIONS))
CHECKPOINT = obj(drive_id=UUID_TEXT, sequence=ID, checkpoint_id=ID, report=REPORT,
                 digest=HASH, state=choice(("blocked", "awaiting_review", "awaiting_continuation")),
                 verification=choice(("unverified",)), acceptance=choice(("not_evaluated",)), inspect_path=text(240), continue_prompt=text(1000))
ABANDONMENT = obj(abandonment_id=ID, attempt_id=UUID_TEXT, reason=text(240),
                  state=choice(("abandoned",)), chat_status=choice(("unknown",)))
ATTEMPT = obj(sequence=ID, handoff=HANDOFF, handoff_digest=HASH,
              checkpoint=nullable(CHECKPOINT), abandonment=nullable(ABANDONMENT))

CONTINUATION = obj(schema_version=VERSION, handoff_digest=HASH, policy_digest=HASH,
    action=choice((*drives._CONTINUATION_STEPS, "inspect_existing_work", "review_changed_context",
                   "review_expired_handoff", "review_abandoned_handoff", "stop",
                   "resolve_blockers", "prepare_next_handoff", "review_checkpoint", "review_acceptance")),
    binding_digest=nullable(HASH), manifest_digest=nullable(HASH), inspection_digest=nullable(HASH),
    component=nullable(text(80)), expected_head=nullable(text(40)), expected_base=nullable(text(40)),
    observed_merge=nullable(text(40)), evidence_digest=nullable(HASH),
    execution_authorized=BOOLEAN, digest=HASH)
INSPECT = obj(**ATTEMPT["properties"], drive_id=UUID_TEXT, context_current=BOOLEAN,
              handoff_expired=BOOLEAN, chat_status=choice(("unknown",)), continuation=CONTINUATION)
# Existing v1 inspection receipts without the additive advisory remain valid.
INSPECT["required"].remove("continuation")


LOCATOR = dict(drive_id=UUID_TEXT, attempt_id=UUID_TEXT, handoff_digest=HASH)
TRAIN_EVIDENCE = dict(evidence_id=ID, evidence_digest=HASH, inspection_id=ID, inspection_digest=HASH)
EFFECT_FIELDS = dict(component=text(80), phase=choice(("merge", "deployment")),
                     target=text(64), request_id=text(32), revision=text(40))
EFFECT = obj(**EFFECT_FIELDS, binding_digest=HASH, effect_id=ID, effect_digest=HASH,
             status=choice(("merge_observed", "revision_changed", "reconcile_required",
                            "terminal_success", "terminal_failure")),
             observed_merge_commit=nullable(text(40)), receipt_id=NULL_ID, receipt_digest=nullable(HASH),
             retry_authorized=BOOLEAN, execution_authorized=BOOLEAN, activation_verified=BOOLEAN)


@dataclass(frozen=True)
class Operation:
    name: str
    handler: object
    inputs: dict
    outputs: dict
    permission: str
    write: bool = False

    def declaration(self):
        """Describe capability, not an execution or authorization grant."""
        return {"id": self.name, "permission": self.permission,
                "input_schema": deepcopy(self.inputs), "result_schema": deepcopy(self.outputs),
                "effect": "local_write" if self.write else "read_with_local_audit",
                "principal": "bound_fixture_owner",
                "precondition": "current_owner_epoch_and_namespace",
                "receipt_policy": "exact_command_uuid_digest_epoch" if self.write else "local_audit",
                "manual_path": "admin:demand-drive-operations", "coverage": "shared_service",
                "availability": "explicit_unregistered_drive_fixture"}


ISSUE_SOURCE = obj(id=ID, repository_id=ID, number=ID, title=text(256), state=choice(("open", "closed")),
                   updated_at=text(40), body=text(16000))
ISSUE_LOCATOR = dict(locator=text(240), source_digest=HASH)
ISSUE_PROVENANCE = obj(locator=text(240), source_digest=HASH, source_revision=text(40),
                       execution_mode=choice(("automatic",)))
CONTEXT_RESULT = obj(handoff=HANDOFF, handoff_digest=HASH,
    product=obj(key=text(80), name=text(160)),
    story=obj(key=text(80), title=text(160), outcome=text(4000), criteria=array(text(500), 64),
              constraints=array(text(500), 64)), workflow=obj(step=text(80), version=ID),
    previous_checkpoint=nullable(CHECKPOINT), execution_authorized=BOOLEAN, quality_gates_evaluated=BOOLEAN,
    issue_source=ISSUE_PROVENANCE)
CONTEXT_RESULT["required"].remove("issue_source")

OPERATIONS = (
    Operation("arthexis_drive_issue_lookup", issue_drive_source.lookup, obj(locator=text(240)),
              obj(status=choice(("pending", "open", "closed", "missing")), request_id=UUID_TEXT,
                  source=nullable(ISSUE_SOURCE), source_digest=nullable(HASH)), "drive.issue.lookup", True),
    Operation("arthexis_drive_issue_preview", issue_drives.preview, obj(**ISSUE_LOCATOR),
              obj(source_digest=HASH, source=ISSUE_SOURCE, product_revision_ids=array(ID, 100),
                  story_revision_id=NULL_ID, workflow_instance_id=NULL_ID,
                  unresolved=array(STRING, 10), execution_authorized=BOOLEAN), "drive.issue.preview"),
    Operation("arthexis_drive_issue_start", issue_drives.start,
              obj(**ISSUE_LOCATOR, product_revision_id=NULL_ID, feature_id=NULL_ID,
                  criteria=array(text(500), 64), constraints=array(text(500), 64),
                  execution_mode=choice(("automatic",)), command_id=UUID_TEXT),
              obj(pins=PINS, context_digest=HASH, drive_id=nullable(UUID_TEXT),
                  sequence=SEQUENCE, pending_checkpoint=BOOLEAN), "drive.issue.start", True),

    Operation("arthexis_drive_preview", drives.preview, obj(**CONTEXT_IDS),
              obj(pins=PINS, context_digest=HASH, drive_id=nullable(UUID_TEXT),
                  sequence=SEQUENCE, pending_checkpoint=BOOLEAN), "drive.preview"),
    Operation("arthexis_drive_prepare", drives.prepare,
              obj(**CONTEXT_IDS, expected_context_digest=HASH, expected_sequence=SEQUENCE,
                  command_id=UUID_TEXT, ttl_seconds={"type": "integer", "minimum": 60, "maximum": 86400}),
              obj(drive_id=UUID_TEXT, sequence=ID, handoff=HANDOFF, handoff_digest=HASH, prompt=STRING),
              "drive.prepare", True),
    Operation("arthexis_drive_context", drives.context,
              obj(drive_id=UUID_TEXT, attempt_id=UUID_TEXT, handoff_digest=HASH),
              CONTEXT_RESULT, "drive.context"),
    Operation("arthexis_drive_checkpoint", drives.record_checkpoint,
              obj(attempt_id=UUID_TEXT, report=REPORT), CHECKPOINT, "drive.checkpoint", True),
    Operation("arthexis_drive_inspect", drives.inspect, obj(drive_id=UUID_TEXT),
              INSPECT, "drive.inspect"),
    Operation("arthexis_drive_history", drives.history,
              obj(drive_id=UUID_TEXT, after_sequence=SEQUENCE,
                  limit={"type": "integer", "minimum": 1, "maximum": 3}),
              obj(drive_id=UUID_TEXT, attempts=array(ATTEMPT, 3), next_cursor=NULL_ID),
              "drive.history"),
    Operation("arthexis_drive_release_train_declare", release_train_mcp.declare,
              obj(command_id=UUID_TEXT, document=release_train_mcp.MANIFEST),
              release_train_mcp.DECLARATION, "release.train.declare", True),
    Operation("arthexis_drive_release_train_describe", release_train_mcp.describe,
              obj(key=text(80)), release_train_mcp.DESCRIPTION, "release.train.describe"),
    Operation("arthexis_drive_release_train_inspect", release_train_mcp.inspect,
              obj(key=text(80), expected_manifest_digest=HASH, checks=release_train_mcp.CHECK_OBSERVATIONS),
              release_train_mcp.INSPECTION, "release.train.inspect", True),
    Operation("arthexis_drive_release_train_binding_preview", release_train_drive.binding_preview,
              obj(story_revision_id=ID),
              obj(story_revision_id=ID, link_set_id=ID, link_set_digest=HASH, owner_epoch=ID,
                  workflow_instance_ids=array(ID, 100), binding_id=NULL_ID, train_key=nullable(text(80)),
                  manifest_digest=nullable(HASH), binding_digest=nullable(HASH), execution_authorized=BOOLEAN),
              "drive.release_train.binding_preview"),
    Operation("arthexis_drive_release_train_bind", release_train_drive.bind,
              obj(story_revision_id=ID, link_set_id=ID, train_key=text(80),
                  expected_manifest_digest=HASH, command_id=UUID_TEXT),
              obj(story_revision_id=ID, link_set_id=ID, train_id=ID, manifest_digest=HASH,
                  binding_id=ID, binding_digest=HASH), "drive.release_train.bind", True),
    Operation("arthexis_drive_release_train_context", drives.release_train_context,
              obj(drive_id=UUID_TEXT, attempt_id=UUID_TEXT, handoff_digest=HASH),
              obj(handoff_digest=HASH, train_key=text(80), manifest_digest=HASH, binding_digest=HASH,
                  inspection_id=NULL_ID, inspection_digest=nullable(HASH),
                  components=array(obj(key=text(80), repository=text(200), number=ID,
                      head=text(40), base=text(40), depends_on=array(obj(key=text(80),
                      requires=choice(("merge", "activation"))), 32),
                      source=STRING, ci=STRING, blockers=array(STRING, 64),
                      merge_commit=nullable(text(40)), activation_targets=array(text(64), 8),
                      activation_verified=BOOLEAN, activation_evidence=array(obj(target=text(64),
                      observation_id=ID, digest=HASH, observed_at=text(40), revision=text(40),
                      runtime_state=choice(("healthy", "not_applicable"))), 8), next_step=choice(("reconcile_existing_effect",
                      "review_new_manifest", "verify_dependencies", "verify_runtime_activation",
                      "reconcile_native_deployment", "verify_native_merge_admission",
                      "refresh_or_review_evidence", "activation_observed", "review_native_failure"))), 32),
                  next_action=choice(("review_new_manifest", "refresh_or_review_evidence",
                                      "verify_native_admission_and_transition", "reconcile_existing_effects", "activation_observed")), execution_authorized=BOOLEAN),
              "drive.release_train.context"),
    Operation("arthexis_drive_release_train_checkpoint", drives.release_train_checkpoint,
              obj(attempt_id=UUID_TEXT, report=REPORT, inspection_id=ID, inspection_digest=HASH),
              obj(checkpoint=CHECKPOINT, **TRAIN_EVIDENCE), "drive.release_train.checkpoint", True),
    Operation("arthexis_drive_release_train_checkpoint_reference", drives.release_train_checkpoint_reference,
              obj(**LOCATOR), obj(**TRAIN_EVIDENCE), "drive.release_train.checkpoint_reference"),
    Operation("arthexis_drive_release_train_track_effect", drives.release_train_track_effect,
              obj(**LOCATOR, **EFFECT_FIELDS, command_id=UUID_TEXT), EFFECT, "drive.release_train.track", True),
    Operation("arthexis_drive_release_train_prepare_merge", drives.release_train_prepare_merge,
              obj(**LOCATOR, component=text(80), command_id=UUID_TEXT),
              obj(effect=EFFECT, native_request=nullable(obj(repository_full_name=text(200),
                  pr_number=ID, expected_head_sha=text(40), expected_base_sha=text(40))),
                  next_action=choice(("verify_native_admission", "reconcile_existing_effect")),
                  execution_authorized=BOOLEAN), "drive.release_train.prepare_merge", True),
    Operation("arthexis_drive_release_train_reconcile", drives.release_train_reconcile,
              obj(**LOCATOR), obj(binding_digest=HASH, effects=array(EFFECT, 32), execution_authorized=BOOLEAN),
              "drive.release_train.reconcile"),
    Operation("arthexis_drive_release_train_refresh", drives.release_train_refresh,
              obj(**LOCATOR), obj(binding_digest=HASH, tickets=array(obj(repository_id=ID, refresh_id=UUID_TEXT), 32),
                                   execution_authorized=BOOLEAN), "drive.release_train.refresh", True),
    Operation("arthexis_drive_abandon", drives.abandon,
              obj(attempt_id=UUID_TEXT, reason=text(240), command_id=UUID_TEXT),
              ABANDONMENT, "drive.abandon", True),
)
BY_NAME = {operation.name: operation for operation in OPERATIONS}


def call(*, actor, operation, arguments):
    """Dispatch only typed, owner-admitted operations; validate before committing."""
    if type(operation) is not str or operation not in BY_NAME:
        raise ConfigurationError("Unknown drive operation.")
    op = BY_NAME[operation]
    canonical_json(arguments)
    _validate(arguments, op.inputs)
    values = dict(arguments)
    for key in ("command_id", "drive_id", "attempt_id"):
        if key in values:
            values[key] = UUID(contract._uuid(values[key]))
    with transaction.atomic():
        result = op.handler(actor=actor, **values)
        canonical_json(result)
        _validate(result, op.outputs)
        return result
