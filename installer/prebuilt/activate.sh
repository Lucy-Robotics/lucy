# Sourced by conda and Pixi when they activate an environment that holds the lucy package.
export LUCY_ROOT="$CONDA_PREFIX/share/lucy"
export LUCY_WORKSPACE="$LUCY_ROOT"
export LUCY_PANEL_DIR="$LUCY_ROOT/panel"
export VITE_CAN_ADD_MODULES=false
if [ "$(uname -s)" = Darwin ]; then
  export RMW_IMPLEMENTATION=${LUCY_RMW:-rmw_cyclonedds_cpp}
fi
. "$LUCY_ROOT/dds_env.sh"
