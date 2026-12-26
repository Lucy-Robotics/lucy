# Contributing to Lucy

The [Lucy Robotics contributing guide](https://github.com/Lucy-Robotics/.github/blob/master/CONTRIBUTING.md) covers work packages in OpenProject, branches, commits, pull requests and reviews. This page adds what is specific to this repository.

## Issues

Issues live in OpenProject, not in GitHub. Search or create a work package at <https://projects.lucy-robotics.com>. A pull request links its work package in the `Ticket` section of its description.

## Setup

[Developer install](../docs/developer_lucy_packages.md#developer-install) and [Platform setup](../docs/developer_lucy_packages.md#platform-setup) install Lucy from source on Linux, macOS and Windows.

## Where things live

[Repository layout](../docs/developer_lucy_packages.md#repository-layout) lists the folders. Place a new file by what it does and who calls it: platform-only code in its platform folder, a module's scripts inside the module, CI-only scripts in `.github/scripts/`.

## Checks

Run what CI runs before you push. [Test](../docs/developer_lucy_packages.md#test) lists the commands and the pitfalls. Every job of `.github/workflows/ci.yml` must pass.

## Robot safety

Test on the emulator or in Gazebo (`backend:=emulator` or `backend:=gazebo`), never on a real robot. A change that can move the robot (limits, directions, pins, firmware) says so in its pull request.

See the [Code of Conduct](CODE_OF_CONDUCT.md).
