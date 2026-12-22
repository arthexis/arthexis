# EH-04C — operation catalog and parity

Issue #691. Initial read-side increment; not complete operational parity.

The unregistered MCP fixture now derives its tool declarations and dispatch
from a closed versioned catalog. The catalog advertises exact input schemas,
a bounded object result contract, permissions, principal binding, effect and
receipt policy, and known manual coverage. Discovery is not an approval or a
grant. All calls still require the trusted fixture owner, current namespace and
epoch, and the existing audited domain services. No arbitrary model, SQL, shell,
or dynamic handler selection is available.

The unregistered fixture retains redacted context export and checking,
skill discovery and retrieval, catalog discovery, and package list and detail.

Under #839, workflow design and comparison, monitor list and detail,
simulated infrastructure and plan detail, inbox and search are no longer
fixture tools. The owner can still inspect evidence through existing links.
The installed MCP provider and its ReleaseTrain operations are independent
of this fixture. Use GitHub Actions and GWay Remote for real deployments.
