# Software-first sustainability (#756)

Arthexis is primarily a multi-project software development control plane.
Language models and human owners coordinate the same projects using typed,
governed operations. The strategic portfolio and dependency snapshots already
provide the planning boundary; do not create a parallel portfolio or scheduler.
GWay remains the infrastructure authority, including node and execution
capabilities. A funding estimate is not a capacity reservation.

Energy commerce is a sustaining business, not the core purpose. Other
commercial businesses may fund the same infrastructure. CSMS owns technical
charging operations and Reports owns historical metering evidence. Neither
grants spending authority to Arthexis.

## Implemented: portfolio sustainability preview v1

Use arthexis_portfolio_sustainability_preview through the existing portfolio
Admin operations page, confirmed owner portfolio CLI or isolated portfolio MCP
fixture. It binds a verified sealed portfolio snapshot and returns a digest of
the advisory scenario. The inputs are manually declared, not verified balances.
All amounts are MXN integer cents; null means unknown. Use a single consistent
as-of cash pool with disjoint reserves and commitments. The inputs are:

- settled_unspent_cash: remaining cash from settled collections, not sales
  bookings, credit balances, gross historical receipts or pending payments;
- energy_delivery_reserve: cash reserved for all unfulfilled energy obligations;
- refund_reserve: additional refund/chargeback reserve not counted above;
- other_obligations: remaining taxes, supplier and operating obligations not
  included in another reserve or infrastructure cost line;
- prior_commitments: funds already earmarked outside the listed unpaid costs;
- infrastructure: 1–100 distinct unpaid cost lines with opaque, non-sensitive
  references and category (hosting, compute, inference, storage, connectivity,
  other). References must identify unique obligations within the scenario.

Do not include an already committed invoice again in infrastructure. Amounts
must be translated to MXN outside this preview with recorded rate evidence.
The preview deducts the reserves and commitments, floors available cash at zero,
reports reserve shortfall separately, and caps potential funding at the sum of
unpaid infrastructure costs. Coverage is floor(available * 10000 / due), in
basis points; zero due has no meaningful ratio. Any missing amount makes all
derived amounts unknown. There is no verification of external evidence,
payment, balance mutation, funding allocation, or automatic procurement.
A digest binds inputs and results but is not a financial receipt or proof of
cash ownership. No live MCP endpoint or credential is activated.

## Next increments

1. Verified payment receipts and commercial credit issuance: explicit currency,
   provider-scoped stable identifiers, idempotency, refunds, outstanding customer
   obligations, atomic accounting reconciliation. Do not confuse kWh with cash.
2. Verified energy consumption evidence from Reports and authorized commercial
   account binding, settlement without raw RFID, protocol frames or charger models.
3. Verified infrastructure invoice/cost evidence from existing providers, mapping
   to logical nodes, installations and portfolio needs. Preserve unknown costs.
4. Owner-approved funding intents against unencumbered cash, with transaction
   fencing, durable external receipts, reconciliation and independent accounting.
   Pay infrastructure providers via supported monetary rails, not arbitrary
   transfer of energy credits. No automatic spending before explicit policy,
   provider contracts and acceptance tests.

Existing OCPP retirement, owner governance, immutable migration evidence and
provider authority boundaries remain mandatory.

## Purchase receipt fixture (next increment)

The new EnergyPurchaseReceipt seals an owner-attested external settlement
identity (provider, merchant, payment ID), evidence digest, exact account,
tariff, amount and energy quantity. MXN cents and 0.0001 kWh units are
integers; the declared price must match the active tariff exactly and
the multiplication must equal the settled amount without rounding.
One transaction records the receipt, creates one linked ledger entry and
increments the existing account balance. Duplicate payment identities,
conflicting command replay, stale tariffs and unauthorized owners are
rejected. Exact replay returns the existing receipt without a second credit.
Admin and an explicitly constructed EnergyFixtureProvider share the typed
operations and existing exact owner approval mechanism.

This is a disposable test fixture, NOT provider-verified payment intake.
ENERGY_PURCHASE_FIXTURE_ENABLED is false by default and is enabled only by
test overrides. Do not enable it in production. No provider API, checkout,
payment credential, webhook, refund, invoice payment or automatic funding
is implemented. A digest supplied by an owner is not proof of settlement.
Receipt-aware offline archival recovery is described below. Preserve the
original capture; do not treat the rehearsal as a live financial cutover.
Production activation requires verified provider identity and settlement,
refund and chargeback handling, receipt-aware recovery and reconciliation.

### Offline purchase custody

Native captures containing purchase evidence use native-fixture-2-to-2-v5.
Captures without purchases retain v4; existing accepted plans and their
digests are not rewritten. Every reserved purchase ledger row must match
one immutable receipt, including exact monetary and energy quantities,
provider-scoped payment key, original command, actor, epoch and namespace.
Missing, duplicate or inconsistent evidence rejects the capture. Recovery
preserves the receipt as a historical reference and restores the account
and ledger inactive, not a live receipt or an active payment authority.
Subsequent exports carry the same original evidence through verified
receipt lineage. A restored payment key prevents issuing the same credit
again. This is archival recovery, not a production financial cutover or
proof of a bank settlement. The fixture remains disabled; external
payment verification and refunds still require implementation.

### Authenticated payment reconciliation fixture

The owner-only arthexis_energy_payment_reconcile operation accepts a
canonical, HMAC-SHA256 authenticated fixture statement, using a merchant-
and provider-scoped key configured outside the operation. The statement
binds the original purchase identity, account, tariff, price, energy and
amount. Fixture keys are never passed by the caller. Statements must be
recent (at most 300 seconds old or 30 seconds ahead of the local clock).
The fixture is disabled by default; no real provider or payment credential
is configured. Authentication here proves only possession of a trusted
fixture key, not an independent bank or payment-provider settlement.

Cumulative captured, refunded and charged-back cents are non-overlapping
posted amounts. The statement must agree with the purchase amount and
status. Pending, failed and disputed statements do not yield available
settled cash. For settled and posted reversal states the remaining
settled cents are a point-in-time observation, not free cash or funding
authority. The nominal reversed energy uses the original tariff with
no rounding; an inexact conversion returns null. There is no assumption
that the credits of a particular purchase remain unconsumed, even if
the current account balance is positive. No balance, payment, receipt
or ledger mutation is made; only the existing local governance audit
records the operation. Admin and MCP fixture return the same result.

Actual provider verification, durable reversal receipts and allocation
of unconsumed credits, debt or refund liability must be implemented before
live sales. Do not use this fixture to issue money or energy credits
or pay infrastructure providers.

### Posted reversal receipts (fixture)

The owner-approved arthexis_energy_reversal_record operation records
posted refunds and chargebacks for an existing local purchase. It requires
the authenticated, recent fixture statement, exact command UUID and
expected previous receipt identity (null for the first reversal).
Only increasing, non-overlapping cumulative posted amounts and strictly
advancing observation timestamps are accepted. An exact replay within
the authentication window returns the original receipt; inspection is
available afterward without resubmitting a signature. Stale commands,
duplicate cumulative amounts, contradictory histories, open disputes and
unposted states do not create another movement.

A single atomic transaction inserts an immutable EnergyReversalReceipt
and a compensating LedgerEntry with negative MXN equal to the incremental
posted reversal and zero kWh. It does not send a refund, create a new
payment, or assert a customer debt. The previous receipt digest, original
purchase digest, complete statement and incremental monetary amounts are
retained. The original purchase is never edited. Allocation of nominal
reversed energy remains explicitly unresolved: a positive account balance
does not establish which purchase remains unconsumed. No credit is
automatically removed, and the nominal exposure is not a collectible debt
or spendable cash. Before activation, allocation and any resulting
liability need actual consumption evidence and a commercial policy.

The record operation remains disabled by default and shares the existing
owner approval boundary in Admin and MCP fixtures. Reversal-aware archival recovery preserves compensating receipts and
reserved ledger rows without reactivating refund authority. Preserve
original database backups.
No live payment provider or automatic spending is enabled.


### Reversal custody and consumption boundary

Native recovery v6 applies only when reversal evidence is present; v4
and purchase-only v5 retain their exact historical plan identities.
Every reversal must link the original purchase namespace, its original
receipt and previous reversal digest, a uniquely identified command,
and one negative-MXN, zero-kWh ledger movement. Validate the cumulative
posted amounts, chronological chain and original price again offline.
Restore all financial movements with inactive accounts and immutable
historical references, not live purchase or reversal receipts. Missing,
duplicated, inconsistent or unlinked evidence is rejected. The same
evidence is carried forward through validated historical lineage. This
does not prove payment-provider settlement or authorize a cutover.

Consumption integration must use the Reports provider boundary, not a
copy of OCPP protocol entities. Reviewed Reports main
5bf43f8a15517a84cbf22c6f3d39bbfc0fc69152:
the read-only /api/v1/transactions endpoint exposes paginated warehouse
transactions, and the warehouse identifies records by source, charger
and transaction identity. This is not a commercial account or purchase
allocation contract. The next slice needs a stable opaque source-scoped
session reference, finalized exact energy, evidence revision/freshness,
and independently authorized account attribution, then an explicit
allocation policy across credit purchases. Missing attribution or
consumption evidence is unresolved, never zero. No raw RFID, protocol
payload, charger model, live provider access or automatic debit is
introduced by this increment.

### Commercial consumption attribution fixture

An EnergyConsumptionReceipt binds two independently authenticated
fixture documents. The Reports-side document contains a source identifier,
opaque 64-hex session reference, evidence revision, finalized status,
exact energy in 0.0001 kWh units, end time and fresh observation time.
The commercial attribution binds the exact report digest to an active
local account ID and key and the current owner context namespace.
Separate configured HMAC keys and domain-separated signatures prevent
one fixture authority from substituting for the other. No raw RFID,
charger object or protocol message is accepted.

Owner-approved arthexis_energy_consumption_record records one immutable
receipt per source-scoped session; exact command replay is idempotent
within the evidence freshness window. A corrected report or changed
attribution requires reconciliation rather than a second receipt.
arthexis_energy_consumption_inspect reads the historical receipt through
the same owner boundary. Neither operation deducts energy or creates
a financial movement. Unknown consumption is not zero; explicit finalized
zero energy is legitimate. No live Reports or commercial attribution
adapter is configured. The fixture is disabled by default. Consumption-aware archival recovery is described below. Preserve the
original database backup.

Next: determine a verified allocation of consumed units against purchase
receipts, then account for posted reversals without double allocation.

### Credit allocation preview

The owner-only arthexis_energy_allocation_preview operation evaluates
one active account using its local purchase, reversal, consumption
and ledger receipts. It rejects inconsistent balances or unclassified
ledger movements. Each fixture collection is bounded at 100 rows;
no truncation or incomplete pagination is silently accepted.

The provisional fifo-finalized-reserve-reversals-v1 policy reserves
all posted nominal reversal quantities before allocating consumption
to the oldest eligible purchase, in finalized session order.
Equal-second purchase and session timestamps do not establish
precedence; later purchases cannot cover earlier finalized sessions.
An inexact monetary-to-energy reversal conversion blocks the entire
purchase lot rather than rounding. This is an advisory conservative
scenario, not historical proof: actual session start times, effective
reversal times and completeness of external data are not established.
A later reversal may change this preview, and the calculation does
not determine refund eligibility, collectible debt or actual credit
allocation. No ledger or credit mutation occurs.

The result distinguishes issued, allocated, remaining, blocked,
reserved and unallocated energy. Remaining face value at the
original purchase prices is rounded upward to a whole MXN cent
and is not a supply cost or a financial reserve. Net posted cents
are not cash available to spend. Delivery reserve and spendable
cash stay null until verified supply costs, obligations and cash
evidence exist. The digest binds the preview, including receipt
identities and their digests, and is not an authorization.
Admin and MCP fixture share the same service. No real settlement
or funding action is enabled.

### Energy-funded portfolio scenario

arthexis_portfolio_energy_funding_preview connects the existing portfolio
coverage calculation to a provisional supply reserve. It requires one
cost line per local commercial account, including inactive accounts;
missing or duplicate account coverage fails closed. Each line declares
a bounded opaque cost reference, all-in marginal supply price in
0.0001 MXN/kWh, and accrued unpaid supply obligations in MXN cents.
These are scenario inputs, not supplier invoices verified by Arthexis.

Future delivery exposure is issued energy minus provisionally allocated
consumption. This includes credits blocked or reserved for reversals,
because the recorded monetary compensation has not cancelled the energy
entitlement. Multiply exposure by the declared supply rate and round
up to a whole cent. Add unpaid supply costs for energy already delivered,
including any unallocated consumption. Do not include those costs again
in other obligations, or include existing infrastructure costs twice.
Unknown rates or unpaid amounts propagate null to the derived reserve
and funding ceiling. All local account history must pass the allocation
ledger checks. Archived or unsupported histories cannot silently vanish.

The operation uses the existing sealed portfolio snapshot and current
allocation digests, then computes the existing funding scenario with the
derived reserve. Cash must still be independently declared as settled
unspent cash; net posted credit sales are not cash available to spend.
The full result remains advisory: neither completeness of external
consumption nor supplier costs, payment balances or liabilities have
been independently verified. No payment, allocation, credit cancellation
or infrastructure spending is authorized. Admin, CLI and MCP fixtures
share the operation; no additional database model is needed.


### Consumption archival custody

Native recovery v7 preserves attributed consumption as immutable historical
references, never as active settlement receipts. Versions v4 through v6
remain unchanged for captures without consumption. The mapping independently
checks original namespace, account key and ID, source-scoped session key,
report revision, finalized energy, attribution digest and receipt digest.
Inherited references must be carried forward unchanged. A restored session
cannot be recorded a second time, and an account with archived consumption
cannot enter the local allocation preview before explicit reconciliation.
No external signature is re-attested during offline recovery. The original
source capture remains the authority for its recorded evidence.

### Authenticated financial evidence fixture

The owner-only arthexis_portfolio_financial_evidence_preview operation
adds two independently authenticated statements to the energy funding
scenario. The cash authority attests settled unspent cash and other
declared obligations. The cost authority attests account supply costs,
infrastructure liabilities and the current allocation digests. Both
statements bind the owner namespace, sealed portfolio snapshot, MXN,
cash pool and common observation cutoff. The fixture accepts a cutoff
at most 300 seconds old and observation timestamps at most 30 seconds
ahead. Domain-separated HMAC-SHA256 authentication uses distinct
configured role/provider/pool keys, not caller-provided keys.
Duplicate cost references across supply and infrastructure are rejected.
Null amounts remain unknown. The result binds both statements and the
underlying funding digest, without authorizing spending.

The fixture is disabled by default. Authentication proves only possession
of configured fixture keys, not independent bank or supplier verification.
The observation cutoff does not establish completeness or historical
settlement, and different references alone cannot prove invoices are
disjoint. Odoo Contadigital offers read-only invoice retrieval, but an
invoice is not proof of an unpaid balance or available bank cash. A real
adapter must establish those facts and authoritative allocation evidence
before the preview can become a verified funding decision. No live
financial access, automatic payment or new persistent money ledger is
introduced here.

### Live invoice metadata (owner-local)

The invoice_evidence management command reads the installed
/usr/local/bin/contadigital provider on an authorized host. It uses
the existing credential and company-membership boundary, never accepts
credentials or URLs, and only calls bounded read-only search. The
operator must supply the current owner ID and epoch and explicitly
confirm local operation. Date ranges are limited to 31 days and 20
records. The projection retains source-scoped opaque invoice references,
provider invoice ID, normalized status/type and exact MXN gross cents;
foreign or unsupported currency amounts and all unpaid balances remain
unknown. Names, RFCs, email, links and document contents are not returned.
A successful empty or limited search does not establish completeness.

Example (on gway-001, with an appropriate local owner database):
manage.py invoice_evidence --owner-id ID --owner-epoch EPOCH
--confirm-local-operator --company-id ID --from DD-MM-YYYY
--to DD-MM-YYYY --direction R --limit 20

This is an actual provider read, not a fixture. It is not yet a live
Workbench/MCP operation on the remote Arthexis host: that host has no
established ContaDigital credential/runtime route. Gross invoices are
not outstanding payables, payment settlement or bank cash. Before
feeding verified cost coverage, establish a source for unpaid balances,
commercial cost attribution and reconciliation of duplicate obligations.
No new secrets, write operations, deployment or payment authority.

### Native Odoo accounting evidence (owner-local)

The accounting_evidence command reuses /usr/local/bin/odoo-domain
and the existing HTTPS read-only Odoo credential and ACL boundary.
It requires explicit local owner confirmation, current owner epoch,
Odoo company ID (not the ContaDigital company ID), evidence kind
(payables or liquidity) and a limit of at most 20 rows.
Payables project posted vendor bills, receipts and credit notes with
positive residual amounts; credit notes are distinguished, never
silently netted. Liquidity projects posted cash-account journal lines
in company currency. Exact MXN cents are retained; unsupported
currencies remain unknown. No names, credentials or account labels
are returned. Provider I/O runs outside the local owner transaction;
the owner epoch and namespace are rechecked before returning and
auditing the result. The invoice reader uses the same pattern.

These bounded reads are observations, not proof of completeness.
A residual is not necessarily a payable available for disbursement,
and a journal line balance is not a reconciled bank balance. Both
aggregate outstanding payables and settled unspent cash remain null.
Do not feed these values into a verified funding decision until
company coverage, settlement and cost attribution are established.
The existing local diagnostic for Gelectriic Solutions found Odoo
company 1 (distinct from ContaDigital 7072), no posted vendor moves
and no posted liquidity lines. This is not proof of zero obligations
or zero bank cash outside Odoo. No new simulator, credentials, payment
authority or remote Arthexis host integration is introduced.

### Owner-relayed financial evidence review

The fixed Arthexis owner-bound MCP socket can additionally review a
bounded normalized invoice or accounting observation collected on
gway-001. The existing authorized local operator and GWay execution
receipt remain the source path. A caller retrieves a successful
source receipt, then forwards the exact canonical observation JSON
and opaque request ID to arthexis_financial_evidence_review.
No credential, shell, network client or source database is moved to
the canonical ABB service. The receiver verifies the closed observation
shape, digest, freshness (300 seconds), row scope and count, exact
currency amounts, and mandatory unknown/false settlement flags.
The relay accepts at most five rows and 2800 ASCII JSON characters
per observation, subject also to the existing GWay transport budget.

The existing authenticated owner association and epoch govern the
review. The result binds the current owner namespace, source digest
and claimed request ID; the local governance audit resource records
both identifiers. No invoice content or additional financial ledger
is persisted by this review. A caller-supplied receipt identifier and
digest are not an independent proof of the source or receipt ownership:
the provenance is explicitly owner_relayed and origin_verified is
false. This is an operator-mediated bridge, not an automatic trusted
cross-node fetch. A successful review does not establish complete
liabilities, bank settlement, or permission to spend.

Release requires the GWay exact-route allowlist and discovery smoke
to accept the reviewed eight-tool catalog while retaining the exact
seven-tool legacy catalog during the guarded upgrade. The canonical
Arthexis socket remains AF_UNIX-only. After deployment, perform a
fresh real source read and relay its complete canonical result under
the actual authenticated owner; verify its audit digest on ABB.

### Gateway-owned source receipt verification

arthexis_financial_evidence_verify accepts only the source request ID
in the public tool schema and requires gway:execute because it reads an
owned execution receipt. Watchtower verifies the original exact fixed
financial CLI command on gway-001 and reads the correlated complete,
fresh successful receipt through its existing authenticated result
path. It alone inserts the normalized canonical observation in the
private owner-bound request to ABB. Arbitrary command output and
caller-supplied documents cannot take that public path. The existing
review operation remains explicitly owner_relayed and unverified.

The receiver checks the same observation invariants and records a
distinct portfolio.financial_relay.verify audit event under the current
owner epoch. gateway_owned_receipt / origin_verified denotes trusted
gateway receipt provenance, not independently complete books, bank
settlement, or supplier liability allocation. Both aggregate balances
remain null, spending_authorized false. No financial write or new
credentials are involved. The trusted Watchtower/relay administrative
boundary remains unchanged; the receiver is not a defense against
already-authorized infrastructure shell administrators.

Requires companion GWay #1040 and guarded receiver/gateway rollout.
