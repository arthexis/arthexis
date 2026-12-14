# Product component classification

A component is a revision-pinned association between a product and a repository.
The same repository can have different roles in different products.

Classified component mappings include both role and purpose in addition to the
existing key and repository_id. Roles: core (primary product capability),
supporting (support or infrastructure), optional (situational feature).
Purpose is nonblank plain text, at most 240 characters. Older mappings omit
both fields and are shown as unclassified; their original request digests and
replay contracts remain unchanged. Classifying a product creates a new revision.

Catalog repository rows remain deduplicated for activity and receipt coverage.
All alias classifications are shown, and rows are ordered by the most central
declared role. Roles do not declare dependencies, required deployment targets,
or actual runtime state.

## GWay classification (initial proposed mapping)

Apply through the normal product.revise operation after release, preserving
the existing component keys, repository IDs, product metadata and history.
Require the existing eight mappings exactly; do not silently add or remove
repositories.

| Component | Role | Purpose |
| --- | --- | --- |
| gway-remote | core | Watchtower, remote execution and managed-node coordination |
| gway-repo | supporting | Repository intelligence and GitHub integration |
| gway-bastion | supporting | Physical bastion security and SSH/USB access helpers |
| gway-lcd-sound | optional | Host-local LCD display, audio and GPIO notifications |
| gway-ap-kiosk | optional | Local Wi-Fi access point, onboarding portal and HDMI kiosk |
| gway-epaper | optional | Paper-like local display feed |
| gway-rfid | optional | Generic RFID hardware access and normalized tag observations |
| gway-webos-tv | optional | webOS TV control, navigation and screenshots |

Classification is based on the respective repository READMEs, not on live
installation evidence. Other products remain unclassified until reviewed.
