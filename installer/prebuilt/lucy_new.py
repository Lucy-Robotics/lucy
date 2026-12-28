"""lucy new: write an example module of the user, and load it into Lucy."""

import argparse
import sys

import running_lucy
import user_modules

import new_module  # user_modules adds its folder to the path

NEXT = {"robot": "Pick it in the robot menu of the Control Panel.", "addon": "It has a button in the Control Panel.",
        "program": "It starts with the robot, and shows in the 3D view."}


def main() -> int:
    parser = argparse.ArgumentParser(prog="lucy new", description=new_module.__doc__)
    new_module.add_arguments(parser)
    args = parser.parse_args()
    taken = user_modules.names_of_lucy() | {folder.name for folder in user_modules.folders()}
    try:
        folder = new_module.create(args.kind, args.name, user_modules.MODULES, taken)
    except ValueError as error:
        print(f"lucy: {error}", file=sys.stderr)
        return 1
    user_modules.load()
    if running_lucy.reload() and args.kind == "program":
        running_lucy.restart_simulated_robot()
    print(f"Created {folder}\n{NEXT[args.kind]}\nTo see it, and each change you save: lucy dev")
    return 0


if __name__ == "__main__":
    sys.exit(main())
