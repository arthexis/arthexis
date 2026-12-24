# Charging history and commercial custody (#737)

Arthexis retains financial records and immutable historical references.
CSMS owns protocol evidence and live operations. Reports owns normalized
sessions, telemetry and historical recovery. The source review below does
not establish that a particular database has been transferred.

## Predecessor inventory

The graph below uses the Django migration states at ocpp.0027, cards.0004
and energy.0003. The [frozen column list](../arthexis/reconciliation/legacy_ocpp_schema.py)
covers all 19 protocol tables. Each row lists outgoing foreign keys.
The [native reader](../arthexis/reconciliation/native_export.py) selects
12 historical kinds using the [field allowlist](../arthexis/reconciliation/generation_ocpp.py).
Five more tables contribute [auxiliary metadata](../arthexis/reconciliation/generation_auxiliary.py).
The other two contribute exclusion counts only. None restore operational models.

| Source models | Foreign keys | Historical treatment |
| --- | --- | --- |
| StationModel | None | Station description. Nonempty integration notes block export. |
| Charger | Node, StationModel | Identity and topology, without enrollment or connection secrets |
| Connector | Charger | Number and status |
| OcppTransaction | Charger, Connector, CustomerAccount | Session, exact energy, time and source account when present. Exclude tag. |
| MeterValue | OcppTransaction | Sample, units, multiplier and evidence fingerprint |
| Reservation | Charger, Connector | Historical reservation without tag |
| CertificateRecord, ChargerVariable, ChargingProfile | Charger | Metadata only. Exclude variable values and profile payloads. |
| NotificationRecord, MonitoringRecord, OperationalStatusRecord | Charger | Selected event and time fields |
| OcppPolicy | None | Auxiliary historical modes only |
| ProtocolOperation, ChargerTimelineProgress, CompatibilityEvidence, MeterReadingBatch | Charger | Auxiliary metadata without raw messages or replay authority |
| ChargerConnection, InboundProtocolRequest | Charger | Excluded. Preserve original evidence separately. |
| CardCredential | CustomerAccount, User | Source row and associations only. Exclude external credential, label and tag. |
| AuthorizationAttempt | CardCredential | Decision and timestamp without presented ID or reason |

The [energy and card fields](../arthexis/reconciliation/generation_energy.py)
preserve EnergyTariff, CustomerAccount (User, EnergyTariff) and LedgerEntry
(CustomerAccount). Restored tariffs and accounts are inactive and the local
user link is cleared. Account tags are excluded. Keep source namespace, key,
ID, exact kWh, nullable MXN, ledger source and external reference together.
A session without an account cannot be attributed by guessing from a charger,
a local row number or a user.

In the current graph, EnergyPurchaseReceipt references account, actor and
ledger. EnergyReversalReceipt references actor, ledger, purchase and optional
previous reversal. EnergyConsumptionReceipt references account and actor.
The [consumption fixture](../apps/energy/consumption.py) requires a finalized,
fresh source report and independent attribution bound to its digest, account
ID, key and namespace. It records provider_verified=false and does not debit
credit. Neither an archived session nor a displayed total authorizes settlement.

## Successor evidence and gaps

- [CSMS read contract](https://github.com/arthexis/ocpp-csms/blob/dba72bef1d3a277105f8f38b2ad6382d751e690d/docs/mcp-provider.md)
  exposes transaction_list and event_list for one charge point, up to 100
  rows per page with an exclusive before_id. Local IDs order metadata within
  that source. They cannot identify the same transaction across nodes.
- [Reports API v1](https://github.com/arthexis/ocpp-reports/blob/21c604720415db168c617db6f60ea9444a683142/src/ocpp_reports/api_v1.py)
  exposes paginated GET /api/v1/transactions with source and charger filters.
  Its item dictionaries do not guarantee the independent account attribution
  required above. Source diagnostics include freshness and are admin restricted.
  Missing access, incomplete pages, stale observations and unknown schemas
  leave coverage unverified. Never substitute zero consumption.
- Neither inspected interface establishes a complete predecessor export,
  an authoritative commercial account crosswalk or payment settlement.
  Arthexis needs no live provider for startup. Do not activate the fixture
  against these endpoints or query successor databases directly.

## Evidence needed before any cutover

1. Preserve the original capture and receipt lineage. Record the source
   namespace, digest, time range, per-kind counts and exclusions. Keep raw
   protocol material and credentials out of the commercial evidence.
2. Obtain successor acknowledgments for the same scope. Reconcile source,
   charger and session identities, gaps, duplicates, corrections, meter units
   and exact totals. Record unresolved rows separately and block retirement
   while coverage is uncertain.
3. Verify the independent account mapping, ledger quantities and financial
   receipts. Require separate review for production changes. The
   [migration guards](schema-generations.md#guarded-removal-of-the-protocol-schema)
   check local preconditions only. Never clear blockers to force an upgrade.

The [disposable rehearsal](../tests/apps/recovery/test_native_generation.py)
uses two distinct accounts, verifies the session and ledger across generations
and rejects a dangling account. It cannot establish real successor custody.
