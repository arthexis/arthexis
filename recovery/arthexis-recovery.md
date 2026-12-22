# Offline reference verification

Build group-arthexis-recovery.py with the Box offline release tool.
Use independently measured references from both selected SQLite snapshots
under an owner-defined consistency boundary. Key references by opaque
SHA-256 IDs and pin content with SHA-256. Supply a single trusted isolated
binary stream per distinct payload. Shared references must agree.
Compare the full restored projection with the separately protected capture.
No database import, legacy migration or live Django operation is performed.
