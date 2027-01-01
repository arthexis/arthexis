# Migration entries

Keep this directory free of historical replay lists. For each declared store
transition use <revision>/<store>/main.yml under this directory. Declare
source, target and gates in release.yml and keep reviewed SQL local.
No runner or database operation is supplied. Verify backups, writer fencing
and recovery separately before any live use.
