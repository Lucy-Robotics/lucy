# Lucy CLI

This package provides a command-line interface for interacting with Lucy.

It is an optional module of the Lucy repo (`modules/features/cli`, package `lucy_cli`).

## Installation

`python3 workspace/install.py` builds it with the rest of the repo. To rebuild only this package, from the repo root:

```bash
pixi run colcon build --symlink-install --packages-select lucy_cli
```

## Usage

The main command provided by this package is `tui`, which launches a textual user interface.

To run the TUI, with core running: enable **Lucy CLI** in the launcher (`python3 workspace/Lucy.py`), or from the repo root:
```bash
pixi run lucy-cli          # same as: ros2 run lucy_cli tui
```

## For Developers

For more information on the development of this package, please see the [developer documentation](developer.md).

## License

This project is licensed under the GPL-3.0 License. See the root [LICENSE](../../../LICENSE).
