# Operator Guide

This guide is the starting point for operator-facing procedures in Arthexis.

## Availability

Use the public health endpoint to confirm that the deployed application is responding:

```text
https://arthexis.com/health/
```

A successful response is:

```json
{"status": "ok"}
```

## Charging operations

Use [OCPP CSMS](https://github.com/arthexis/ocpp-csms) for charger state,
protocol actions and recovery, and [OCPP Reports](https://github.com/arthexis/ocpp-reports)
for historical transactions and reports. Arthexis has no charger management
commands or protocol endpoints. Its workbench retains commercial energy
accounts and ledger evidence.

## Legacy satellite migration

For cross-major field migration from a legacy satellite, use the
[legacy satellite migration rehearsal and cutover procedure](legacy-satellite-migration.md).
It defines the single `rehearse` command, hard GO/NO-GO gates, immutable evidence
bundle, final `--cutover` no-missed-writes proof, retention policy, and the exact
handoff consumed by #278.

## Documentation navigation

Operator documentation uses ordinary Markdown links. Linking another repository Markdown file from this guide makes that document part of the public Markdown site; unlinked Markdown files remain unavailable over HTTP.

Return to the [Arthexis overview](constellation.md).
