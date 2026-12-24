# Architecture index

Entry point for Lucy architecture documentation. Schematics first;
conventions for authors live beside them in the [guide](GUIDE.md).

## Schematics

| Doc | Content |
|-----|---------|
| [overview.md](overview.md) | **System**: repo folders + external UI (`control_panel` in the browser), MCU, peripherals |
| [lucyd.md](lucyd.md) | **lucyd** module daemon (POC): units, states, TCP protocol, TUI |
| [docs/core/architecture/](../core/architecture/README.md) | Core charts (pipeline, f32 SHM, USB CDC) |
| [modules/backends/hardware/docs/architecture/](../../modules/backends/hardware/docs/architecture/README.md) | Firmware charts (board crates, banks) |
| [control_panel/docs/architecture/overview.md](../../control_panel/docs/architecture/overview.md) | Control panel charts (UI container) |

Robot package `docs/hardware_mapping.md` stays **schema-only** (no duplicate system charts).

## Conventions

| Doc | Content |
|-----|---------|
| [GUIDE.md](GUIDE.md) | Mermaid + UML mapping, caption rules, keep-updated rules |

Use the guide when **writing or editing** schematics. Readers start from the
schematics table above.

## Keep-updated rules (summary)

Full rules are in [GUIDE.md](GUIDE.md). Short version:

1. System connectivity change → [overview.md](overview.md).
2. Package-internal flow → that package’s `docs/architecture/`.
3. Prefer editing an existing chart; one concern per diagram.
