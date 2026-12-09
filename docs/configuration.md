# Configuration foundation (EH-01A)

Scope: issue #667; architectural RFC #666. Static Django application
`apps.configuration`; no web/MCP exposure, agent dispatch, external providers,
workflow execution, deployment or private Emoveo source.

## Contract v1

Canonical encoding is UTF-8 JSON, sorted keys, compact separators, no floats,
portable integers within +/- (2^53 - 1), strict duplicate-key rejection,
bounded bytes/nodes/depth. SHA-256 covers canonical bytes. YAML import accepts
a safe JSON-scalar subset, forbids aliases/anchors/tags and multiple documents;
export emits JSON-compatible YAML with YAML-sensitive Unicode scalars escaped (the digest is always computed over canonical JSON). No executable
tags or dynamic imports. Schema version 1 only; unknown versions fail closed.

Example:

```yaml
schema_version: 1
kind: record
label: Software change
fields:
  - id: title
    type: string
    required: true
  - id: priority
    type: integer
    default: 1
```

Field IDs are stable ASCII identifiers. Scalar kinds: string, integer, boolean,
decimal (canonical decimal string), date (ISO date), datetime (canonical UTC
Z string). Optional absent values are omitted; explicit null is not a scalar.
Relations are single-valued, explicitly target a published definition key and
revision number, and are stored as relational links to records of that exact
revision. Relations cannot have defaults. Native extension kind
`node_extension` uses an explicit Node foreign key and uniqueness per
definition/node; ordinary records use kind `record`. No changes to Node's
native fields. Other native model targets and multi-value relations are
future scoped increments. A referenced node cannot be deleted while an
extension exists.

## Service boundary

Internal services in `apps.configuration.services` require the explicitly
selected active primary Django superuser or a scoped grant for supported record
operations. See [governance](governance.md). Review/publish are owner-only and
may be performed by the same owner. There is no new permission assignment, endpoint or gateway
scope. Actor identity must come from a trusted authenticated caller; future
MCP/web adapters must apply domain authorization and context filtering.
Use service functions rather than direct ORM mutation.

Create definition -> edit draft with expected version -> review exact digest ->
publish exact reviewed draft with expected version. Each transition uses CAS
and a transaction; an edit invalidates review. Publication inserts an immutable
revision and pinned dependencies; it never executes configuration. Historical
records remain on their original revision. v1 allows additive compatible fields,
requires defaults for newly required scalars, and rejects removed IDs, changed
types, kind or relation targets. Revision migration is deliberately deferred.
Normal ORM update/delete on published revisions is rejected; arbitrary SQL,
database administrator access and unsupported direct model mutations are outside
this service contract, not an adversarial isolation guarantee.

Create/update record uses full replacement of scalar values and relation map,
validates types and targets, and atomically stores links. No deletion or
revision-migration API. Expected version is mandatory on mutations of existing
records. SQLite contention becomes a conflict; refresh and explicitly retry
only a new intended configuration edit. No provider operations occur.

## Verification and rollback

Run focused tests under tests/apps/configuration/, Django checks,
makemigrations --check --dry-run, and normal repository CI. Concurrency test
migrates a disposable file-backed SQLite database and races independent
connections. No production data, services or credentials. The additive
migration creates configuration tables only; no seed or changes to existing
records. Leave migration unapplied until deployment is separately approved;
after accepted data exists, preserve it and disable access rather than
destructively reversing history.
