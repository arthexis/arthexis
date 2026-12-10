# EH-06B — authorized deployment fixture adapter

Issue #678. Closed fictional GWay route discovery and two typed actions
fixture.gway.deploy and fixture.gway.rollback reuse the existing workflow
execution ledger and independent dispatch fixture provider. No Ansible
invocation, network, actual GWay calls, SSH fallback, retired privilege,
credential, provider registration or deployment. Live availability is
always false; #688/#689/#690 remain mandatory gates, not inferred authority.

One exact target per execution. A selected request wait occurrence and active
procedural reservation, current approved plan, exact revision, route, catalog
and variables digest are required. The existing approval/claim/fence/
possible-delivery boundary applies. The fixture provider independently checks
current scope, owner epoch, plan evidence and approved target in its serialized
admission transaction. No retry or failover after possible delivery. Missing
receipts are uncertain. Terminal reports are never installation evidence.

Explicit decision preview and decide require a reconciled terminal admitted
receipt and an independent fresh probe observed strictly after that receipt.
Acceptance requires succeeded, exact desired activation and healthy runtime.
No installation/health inferred from successful simulated Ansible.
Offline or inconclusive probes block acceptance. Rollout requires current
canary acceptance for the exact same package, pull, revision, catalog,
operation and vars, with only the remaining fictional secondary target.
Evidence change or expiry requires a new decision; historical decisions
remain immutable. Canary acceptance never approves rollout automatically.

Rollback is a separate explicit evidence-bound owner decision. Only an
original deployment with a verified prior activated revision and observed
changed active revision can authorize rollback. No rollback to unknown or
unavailable release, no recursive rollback, no implicit invocation. A new
wait occurrence, execution approval, claim and independent provider admission
are required; duplicate assignment identity is retained. Rollback success
also requires separate post-execution acceptance; no rollback receipt implies
actual restoration. A failed or uncertain execution is not automatically
retried. Source-owned tests simulate receipts and probes only. No production
migration. Shared services remain intended for #691 manual/MCP parity.

Later possible delivery on the same target invalidates earlier acceptance or rollback decisions. The provider's own pending rollback invocation is excluded only when validating its exact source rollback decision. A demoted owner cannot pass independent fixture admission.
