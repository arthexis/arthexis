# EH-01B: Declarative validation and typed sigils

Issue #668. No new migrations, routes, provider capabilities, credentials or
execution paths. Existing SigilRoot and GWay semantic resolution are retained.

## Record rules

Configuration v1 definitions may include optional rules, each with a stable ID,
field, operator and a literal value or explicit other-field dependency.
Operators are a closed registry: eq, ne, lt, le, gt, ge, one_of, length_max,
required_if. Definitions reject unknown keys, unknown fields, wrong operand
types and duplicate IDs. Comparisons use exact types (decimal strings compare
as decimals, UTC datetimes as instants). Optional missing operands skip
comparison; required_if makes a target required when the named scalar equals
the configured value. Defaults are applied before evaluation. Rules are
revision-pinned and enforced by the same create/update record validation
services. Violations contain stable rule/field IDs, not input values.
Field visible is a presentation hint, not permission. No arbitrary code,
SQL, callback, interpolation or dynamic import.

Example:
```yaml
schema_version: 1
kind: record
fields:
  - {id: minimum, type: integer, default: 1}
  - {id: maximum, type: integer, required: true}
rules:
  - {id: range, field: maximum, op: ge, other: minimum}
```

## Sigils

The resolver reads active SigilRoot metadata and accepts a trusted domain
Scope containing explicitly bound typed scalar values or explicit alias
references with source revisions. Exact references are case-sensitive
[ROOT.FIELD] (up to four segments); no traversal of model attributes,
arbitrary lookup or execution. Every alias hop must be in the allowed scope
and use a matching active root/context type. The active superuser needs no
extra roles; nonowners need view_sigilroot, user_safe roots and an explicit
server-derived allowlist. Visibility is not authorization. Sensitive bindings
fail closed even for owners; protected secret references are a later
separately authorized feature. Missing/forbidden values use the same
sanitized unavailable response. Cycle and hop limits, exact scalar type
validation and per-hop provenance apply. Preview uses the same resolver and
has no effects. No user-facing endpoint deserializes a Scope.

For action adapters, resolve_inputs accepts exact parameters represented
as {literal: value} or {sigil: "[ROOT.FIELD]"}, checks the registered parameter
types, rejects unresolved sigil-like text and returns typed values plus
provenance. It never dispatches anything. Future adapters must authorize the
resolved exact payload, verify freshness and retain evidence; this service
does not grant provider authority. The initial scope is trusted in-process
context assembly, not a persistent user-authored alias catalog or general
delegation system. Persisted configuration/operation adapters and complete
MCP/manual parity remain follow-up work under #683, #673 and #691.

Tests cover rule dependencies, typed comparisons, defaults, revision-pinned
record writes, alias chains, cycles, missing and forbidden values,
visibility vs permissions, redaction, deterministic preview and fail-closed
typed action inputs. No live effects.
