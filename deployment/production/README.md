# Local installation and recovery

The transport acquires an approved root-owned checkout and a private staging directory,
writes the exact source revision to bundle/revision and supplies bundle/application
with the wheels matching application.lock (Ubuntu 24.04 x86-64, Python 3.12).
The host provides Ansible Core, systemd, the service account configuration and
private backup storage. Run deploy.sh install-local REVISION HOST under the
serialized arthexis-deployment unit. The launcher makes no network requests.
Only the transport should invoke the production path on ABB.

Check the active release, manifest, web process, timer, service account, free
space, private SQLite owner and standalone journal before admission. Keep the
configuration, customer data, before image, private-report.json, retained archive,
SHA256SUMS and preparation receipt local. Preserve the backup independently under
the owner's retention policy. Never put private evidence into CI or a PR.

Before the first web start, a failed selection restores the verified snapshot,
previous pointer and socket and checks prior health. The previous provider
manifest stays in place until the new private socket answers discovery.
A failed restoration or interrupted activation requires explicit reconciliation
of .activation-pending and its referenced evidence. Do not clear the marker or
reuse transition-v4. Verify the pointer, process cwd, database generation,
backup digest, enabled units and provider binding independently.

After a possible new write, keep both stores. Stop and inspect the current
release and resolve pending operations against their original UUIDs. Recover
forward, never overwrite the store with an earlier snapshot. If only provider
publication failed, verify the active revision and socket before using the
owner's provider reconciliation workflow. A repeated normal deployment must
observe the initial receipt without replaying the import.
