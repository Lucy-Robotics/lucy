#!/usr/bin/env bash
# Usage: build_image.sh <lucy conda package for linux-aarch64> <output>
set -euo pipefail

UBUNTU_URL=https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-arm64.tar.gz
UBUNTU_SHA256=a91d5a93010193712d346d761372b7c9db6dfcf093893161c64ca107f05914f2
PREFIX=/opt/lucy

here="$(cd "$(dirname "$0")" && pwd)"
package="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
output="$2"
work="$(mktemp -d)"
trap 'chmod -R u+w "$work" && rm -rf "$work"' EXIT

curl -fsSL -o "$work/ubuntu.tar.gz" "$UBUNTU_URL"
echo "$UBUNTU_SHA256  $work/ubuntu.tar.gz" | sha256sum -c -
mkdir "$work/root"
tar -xzf "$work/ubuntu.tar.gz" -C "$work/root" --exclude='dev/*'

mkdir "$work/channel"
mkdir "$work/channel/linux-aarch64"
cp "$package" "$work/channel/linux-aarch64/"
pixi exec --spec rattler-index==0.34.12 rattler-index fs "$work/channel"
pixi exec --spec micromamba==2.10.0 micromamba create --yes --no-rc --root-prefix "$work/mamba" \
  --platform linux-aarch64 --prefix "$work/root$PREFIX" --relocate-prefix "$PREFIX" \
  -c "file://$work/channel" -c https://prefix.dev/robostack-jazzy -c https://prefix.dev/conda-forge lucy

(cd "$work/root$PREFIX" && rm -rf include share/doc share/man && find lib -name "*.a" -delete)
# The package runs the files of the clone: those of the modules it holds, and an empty manifest that says so.
lucy="$work/root$PREFIX/share/lucy"
git -C "$here/../../.." archive HEAD installer launcher control_panel/module.toml control_panel/serve.py \
  modules ':!modules/robots/inmoov*' ':!modules/robots/robocar*' | tar -x -C "$lucy"
mkdir -p "$lucy/.lucy/packages"
touch "$lucy/.lucy/packages/pixi.toml"
(cd "$lucy/installer" && python3 -c 'import module_selection as m; c = m.catalog(); m.save(m.ROOT, m.profile("default", c), c)')
install -m755 "$here/start" "$work/root$PREFIX/start"
tar -C "$work/root" --hard-dereference --owner=0 --group=0 -cf - . | gzip -9 > "$output"
