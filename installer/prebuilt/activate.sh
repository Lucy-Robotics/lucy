# The packages run the files of the clone, then what is compiled over them.
LUCY_ROOT=$(cd "$PIXI_PROJECT_ROOT/../.." && pwd)
export LUCY_ROOT LUCY_WORKSPACE="$LUCY_ROOT"
. "$LUCY_ROOT/launcher/scripts/dds_env.sh"
if [ -f "$LUCY_ROOT/install/local_setup.bash" ]; then
  . "$LUCY_ROOT/install/local_setup.bash"
fi
