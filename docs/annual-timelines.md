# Timeline and campaign design review

Schema only. No new public endpoint, query semantics, content or live configuration.
The number identifies a timeline within an owner epoch. It never orders
changes. Reserve zero for documented history, represented by absence of an
overlay. The designer supplied the inclusive map range 1 through 98472.
A campaign has its own random UUIDv4 and may share a timeline with any
number of campaigns. Neither identifier grants access. Legacy campaigns
receive distinct UUIDs in a staged migration and remain unassigned until
the owner selects their setting. Preserve the existing integer primary keys,
campaign-specific review history and links. Back up identity mappings and
settings before rollback, which drops those new fields.

Timeline.setting holds shared private context. It is not published prose.
No inference from Reinos, CEM, a card, or the size of a number. Play revisions
stay attached only to the individual campaign. All existing reads still
check the owner and epoch before selecting a campaign. Use save(), never
bulk inserts, to enforce the cross-table scope check. Before opening a write
API, bind the owner and epoch under the existing governance lock, resolve
the timeline in that scope and validate both again on read.

## Decisions to review

* Keep the public date switch display-only. In the private desk resolve the
  selected campaign first and derive its timeline. This avoids an enumeration
  API and never copies an identifier into source links.
* Alternatively allow a numeric drift selector for explicitly released public
  settings only. Parse once server-side, reject duplicates and out-of-range
  input and never enumerate private campaigns. A separate authenticated
  campaign selector must match the authorized timeline. Return indistinguishable
  responses for absent and unauthorized records. Do not expose UUIDs to
  public HTML, APIs, analytics or referrers. Avoid query logs at every hop.
* Keep the documented original separate from any reviewed setting or play.
  Consider alternative snapshots side by side for incompatible edits, or an
  explicit editorial choice of one variant. Do not merge prose automatically.
  Decide highlighting separately from campaign identification.

## Optional edge policy for a future lookup endpoint

In Nginx http context, allocate a dedicated zone keyed by the trusted real
client address, for example limit_req_zone $binary_remote_addr zone=annual_lookup:10m rate=3r/s.
Use limit_req zone=annual_lookup burst=20 nodelay and limit_req_status 429
only in the separate lookup location. Start with limit_req_dry_run on,
measure legitimate rapid navigation and shared networks, then tune before
enforcement. Do not limit the newspaper, fonts or ordinary static reads
with this rule. Use URI-only logs without arguments or Referer and strip
query strings from upstream logs. Private responses need no-store and
no-referrer. Rate limits do not replace authorization.
