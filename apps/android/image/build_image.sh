#!/usr/bin/env bash
# Usage: build_image.sh <folder of the conda packages of Lucy for linux-aarch64> <output>
set -euo pipefail

UBUNTU_URL=https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-arm64.tar.gz
UBUNTU_SHA256=a91d5a93010193712d346d761372b7c9db6dfcf093893161c64ca107f05914f2
PREFIX=/opt/lucy

here="$(cd "$(dirname "$0")" && pwd)"
packages="$1"
output="$2"
work="$(mktemp -d)"
trap 'chmod -R u+w "$work" && rm -rf "$work"' EXIT

curl -fsSL -o "$work/ubuntu.tar.gz" "$UBUNTU_URL"
echo "$UBUNTU_SHA256  $work/ubuntu.tar.gz" | sha256sum -c -
mkdir "$work/root"
tar -xzf "$work/ubuntu.tar.gz" -C "$work/root" --exclude='dev/*'

mkdir -p "$work/channel/linux-aarch64"
cp "$packages"/lucy-[0-9]*.conda "$packages"/lucy-mujoco-*.conda "$work/channel/linux-aarch64/"
pixi exec --spec rattler-index==0.34.12 rattler-index fs "$work/channel"
pixi exec --spec micromamba==2.10.0 micromamba create --yes --no-rc --root-prefix "$work/mamba" \
  --platform linux-aarch64 --prefix "$work/root$PREFIX" --relocate-prefix "$PREFIX" \
  -c "file://$work/channel" -c https://prefix.dev/robostack-jazzy -c https://prefix.dev/conda-forge lucy lucy-mujoco "libblas=*=*netlib"

mkdir "$work/panel"
cp "$here/../../../control_panel/package.json" "$here/../../../control_panel/yarn.lock" "$work/panel/"
pixi exec --spec "nodejs=22" --spec "yarn=1" bash -c 'cd "$0" && yarn --silent install --production --pure-lockfile --ignore-scripts >&2 && yarn --silent licenses generate-disclaimer --production' \
  "$work/panel" > "$work/panel.txt"
python3 "$here/licenses.py" "$work/root" "$work/mamba/pkgs" "$work/panel.txt" "$here/../../../LICENSE"
python3 "$here/prune.py" "$work/root"
# The package runs the files of the clone: those of the modules it holds, and an empty manifest that says so.
lucy="$work/root$PREFIX/share/lucy"
(cd "$here/../../.." && git ls-files -z installer launcher control_panel/module.toml control_panel/serve.py \
  modules ':!modules/robots/inmoov*' ':!modules/robots/robocar*' | tar --null -T - -c) | tar -x -C "$lucy"
mkdir -p "$lucy/.lucy/packages"
touch "$lucy/.lucy/packages/pixi.toml"
(cd "$lucy/installer" && python3 -c 'import module_selection as m; c = m.catalog(); m.save(m.ROOT, [*(i for i in m.profile("default", c) if i != "teleop_hand"), "mujoco"], c)')
unit_that_changes_the_modules='^\[units."change@"\]'
sed -i "/$unit_that_changes_the_modules/,\$d" "$lucy/modules/lucy/module.toml"
touch "$lucy/.lucy/headless"
LUCY_CACHE_DIR="$lucy/cache" PYTHONPATH="$lucy/modules/core/config_generator" pixi exec --spec "python>=3.14" --spec pyyaml python -c \
  'import sys; from pathlib import Path; from lucy_config_generator.sim_meshes import ensure_sim_meshes as get; get("so_arm101_urdf", Path(sys.argv[1]))' \
  "$lucy/modules/robots/so_arm101_urdf"
install -m755 "$here/start" "$work/root$PREFIX/start"
mv "$work/root$PREFIX/bin/ros2" "$work/root$PREFIX/bin/ros2cli"
install -m755 "$here/ros2" "$work/root$PREFIX/bin/ros2"
tar -C "$work/root" --hard-dereference --owner=0 --group=0 -cf - . | xz --arm64 --lzma2=preset=9e,dict=32MiB > "$output"
