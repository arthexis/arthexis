# Admin control-plane acceptance inventory

The designated owner uses the customized Django Admin. The inventory at
`/admin/capabilities/` displays exact shared core fixture contracts and the
registered manual product, strategic and dependency catalogs. Future separately
merged catalogs are discovered from their registered service-backed Admin classes,
not by importing providers or enumerating arbitrary callables. This is not a
complete operation census and does not imply live MCP availability.

| Surface | Admission and placement |
| --- | --- |
| Root README and linked Markdown | Public static documentation; GET/HEAD only, no database projections |
| Root and OCPP health | Existing health endpoints, not lifecycle ingress |
| OCPP WebSocket | Existing charger protocol and independent admission; unchanged |
| Demand workspace | Owner Admin workspace, shared services |
| Workflow designer and commands | Owner Admin workspace, service-level approval and version fences |
| Workflow monitor WebSocket | Admin path; fresh session, origin and owner epoch checks |
| Context export/check, skills and core fixture catalog | Owner Admin and shared unregistered fixture read services |
| Product, strategic and dependency records | Read-only registered identities, exact shared local operation forms and separate fixture capabilities |
| Native Admin evidence | Owner-only inspection; generic mutation disabled |
| Owner bootstrap/recovery, generation and restore | Reviewed trusted offline entrypoints; no remote exposure |
| Fleet / GWay | Separate authority; no Admin or fixture dispatch is granted by this inventory |

## Remaining acceptance

Configuration definition/record operations, governance delegations/accounts,
package review, fixture deployment plan approval and recovery diagnostics now
have bounded owner adapters (see below). Complete domain/CLI parity, uncertain
provider receipt reconciliation, incident/fleet evidence and scoped public
projections still need reviewed adapters and acceptance. Enumerate service operations
with stable typed contracts before exposing them; do not add generic ORM
mutations or treat a catalog entry as approval. The default fixture remains
incomplete; provider activation remains a separate authorization boundary.

Portfolio (#713 / PR #719) retains its own domain implementation and tests.
The Admin inventory can enumerate its service-backed manual catalog after
integration; full portfolio MCP census acceptance belongs to #713.


## Governed local operation adapters

The owner-only `admin:owner-operations` route (currently `/workbench/operations/`)
and the explicitly constructed, unregistered
`OwnerFixtureProvider` share a closed operation set: configuration authoring
and records, local delegation/account association, package creation and exact
review/acceptance, fixture deployment preview/freeze/approval/observation, and
redacted recovery diagnostics. Each write requires a separately confirmed
command UUID and argument digest bound to the current owner epoch and database
namespace. The approval expires in fifteen minutes. Successful domain changes
and immutable local receipts commit in one transaction. Lost responses can
be reconciled through the current-owner receipt read without replay or renewal.
The receipt reports local service completion, never external dispatch.

The two additive governance tables are local authority/receipt evidence.
Ordinary SQLite backups preserve them; new-generation imports must never
reactivate these approvals or reuse their namespace. Retained-generation receipt
archive/reference mapping requires separate acceptance before any generation
transition. No credential-reference mutation, owner recovery, restoration,
rollback, resume, external evidence ingestion, Ansible or provider execution is
exposed. Read schemas with domain-owned variable documents remain bounded
object contracts; fuller typed read-result projections and CLI parity remain.
