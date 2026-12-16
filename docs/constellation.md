# Constellation

## Purpose

Arthexis Constellation is a Django-based, language-model-operable software
development control plane for synchronizing, coordinating and tracking multiple
projects. Owner-governed human and model operations share typed service contracts.
Commercial activities sustain the infrastructure rather than define the platform.
Energy sales are one such mechanism: Arthexis owns customer accounts, tariffs,
energy balances and ledger records, not the charging protocol.

See [software-first sustainability](software-sustainability.md) for the
funding boundary and implementation roadmap.

## Suite Features

- Multi-project portfolio, dependency tracking, demand, work estimates and coordination.
- Owner-governed software development, configuration, workflows and integrations.
- Commercial energy accounts and settlement records.
- Durable history and explicit operational receipts.
- [ReleaseTrain](release-trains.md) manifests for coordinated multi-repository delivery.
- Independent infrastructure management through GWay.

## Operational Capabilities

Charger protocol, registration, authorization, commands and live state belong
to [OCPP CSMS](https://github.com/arthexis/ocpp-csms). Historical sessions,
telemetry and exports belong to [OCPP Reports](https://github.com/arthexis/ocpp-reports).
Arthexis no longer exposes embedded charger HTTP/WebSocket routes, charger
management commands, technical Admin records or protocol maintenance jobs.
Legacy schema and reconciliation remain transitional until historical custody
and financial mappings are verified (#737).

## Role Architecture

Arthexis retains four node-role identities for topology and deployment modeling. They are configuration identities rather than automatic bundles of host features.

| Role | Intended place in a constellation |
| --- | --- |
| **Terminal** | A local or single-user Arthexis node. |
| **Control** | A node associated with local equipment or a focused operational task. |
| **Satellite** | An edge or remote node participating in a wider constellation. |
| **Watchtower** | A central or hosted node used for shared access and orchestration. |

Role-specific capabilities can be built on top of these identities without requiring the application model to dynamically install or remove Django apps.

## Quick Guide

### Installation

Arthexis requires **Python 3.12 or newer** and is tested on 3.12 and 3.13.
It can be installed directly or through [Gway](https://github.com/arthexis/gway).
The bundled installer uses an existing `.venv`, or creates one with `python3`
on `PATH`. If the selected interpreter is unsupported, it stops before modifying
the environment or database. For a new environment, provide Python with venv
support; for an existing unsupported environment, provision a supported replacement
without changing the data directory.

#### Option 1: Manual installation

Clone the repository and run the bundled installer:

```bash
git clone https://github.com/arthexis/arthexis.git
cd arthexis
./install.sh
```

The installer creates the local virtual environment, installs the pinned application requirements, prepares the database, applies migrations, and seeds required application state.

#### Option 2: Install with Gway

Install [Gway](https://github.com/arthexis/gway), then let it install and prepare Arthexis:

```bash
python -m pip install gway
gway install arthexis/arthexis
gway arthexis migrate --noinput
gway arthexis seed
```

Gway manages the project installation while Arthexis retains its own application and commercial behavior.

### Run locally


After installation, run the ASGI application with the project environment:

```bash
.venv/bin/daphne -b 127.0.0.1 -p 8888 arthexis.asgi:application
```

The default application endpoint is `127.0.0.1:8888`.

### Administration

The owner-governed Django workbench is available at `/workbench/`.
Commercial accounts, tariffs and ledger entries remain inspectable there.
Use the dedicated CSMS and Reports interfaces for technical charging records.

### Operator guidance

Start with the [Operator Guide](operator-guide.md) for deployment-health and operating notes that are appropriate to expose through the Markdown site.

## Support

Arthexis Constellation is actively maintained with operational guidance kept alongside the application source.

For professional services and commercial support, contact [tecnologia@gelectriic.com](mailto:tecnologia@gelectriic.com) or visit [Gelectriic](https://www.gelectriic.com/).
