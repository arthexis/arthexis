# External workflow observations (P0, #755)

ExternalExecution binds a provider/node/task to a committed wait occurrence and a
repository explicitly associated through a current strategic link set. It does
not create ActionIntent, Execution, FixtureReceipt, provider grants or workflow
transitions. A retry is a new provider task identity. An individual failure
does not abandon the initiative. Use the workflow monitor to preview and confirm
owner-attested normalized JSON. The existing workflow-detail MCP operation reads
the same projection; its browser transport observes committed SQL, not a live
AgentOps connection.

Schema v1: exact keys shown in tests/apps/workflows/test_external_observations.py.
Provider gway-agentops, provenance owner-attested-agentops-v1. The repository ID
is the GitHub repository numeric identity from the inventory, not a pull ID.
captured_at is the actual observation time; source_time is the provider's
last-update timestamp. The freshness window is five minutes from capture.
Unreachable/unknown/conflicting capture has no source state, metrics or receipt;
the previous known state remains visible. A terminal receipt remains historical
even when its observation is stale. No raw logs, paths, or arbitrary messages.
Use enumerated diagnostic codes; owner diagnosis is not a provider claim.

A repeated identical document replays its immutable receipt, older/conflicting
captures are rejected, and terminal producer facts cannot regress. The
projection is bounded (16 bindings, 256 observations per binding, latest eight
history entries). It never estimates percent complete. New bindings require
a current reviewed repository + workflow association; repository stays disabled.

No authenticated background poller or write MCP operation is enabled in P0.
A separate follow-up must establish a scoped authenticated read-only adapter,
bounded collection, producer timestamp/receipt verification, and generation
migration mapping. Until then native generation export fails closed on populated
external observation tables rather than dropping them. Ordinary SQLite
migrations retain records. No automatic dispatch, retry, merge or TV deployment.


For a real AgentOps compute task, obtain task_status using the existing
authenticated read-only GWay tool outside Arthexis, then call
`normalize_task_status(status=..., node=..., task_id=..., repository_id=...,
repository=..., captured_at=...)`. The helper verifies task/repository identity,
producer receipt hash using the AgentOps encoding, cleanup evidence, and
timestamps, and discards all non-allowlisted fields. It is not an authentication
mechanism: the owner confirms provenance and the normalized document before
import. Failed/cancelled tasks may lack a process exit code (e.g. preflight).
An old unavailable capture is stale too, while its availability remains in history.
