# EH-04C — operation catalog and parity

Issue #691. Initial read-side increment; not complete operational parity.

The unregistered MCP fixture now derives its tool declarations and dispatch
from a closed versioned catalog. The catalog advertises exact input schemas,
a bounded object result contract, permissions, principal binding, effect and
receipt policy, and known manual coverage. Discovery is not an approval or a
grant. All calls still require the trusted fixture owner, current namespace and
epoch, and the existing audited domain services. No arbitrary model, SQL, shell,
or dynamic handler selection is available.

Covered shared-service paths:

- Redacted context export: existing manual context download.
- Workflow draft/layout inspection: existing manual designer.
- Workflow semantic diff: existing manual designer against a published revision.

Context checking, exact skill listing/retrieval and catalog discovery are now
available through the owner-only Admin capability inventory (#708), using the
same closed read dispatch. The core fixture has a manual path for every
registered operation; this is not complete domain coverage. The catalog's
complete flag remains false. See [the acceptance inventory](admin-control-plane.md). Read operations may create local governance
audit events; they never dispatch work or change business records.

Remaining #691 work includes precise per-operation result schemas and revision/
receipt semantics, manual and CLI catalog access, configuration authoring,
workflow commands and approvals, demand, package, deployment, recovery, product,
incident and federation operations as implemented. Mutation adapters must bind
precise owner approvals, idempotent receipt identity and expected versions,
and share the existing domain services with manual paths. Scoped delegation,
revocation and lost-response tests and the complete coverage manifest are
required before acceptance. Real principal binding and installed GWay
registration remain separate review gates; no provider activation, deployment,
or live execution is authorized here.
