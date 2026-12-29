# Sourced with ROOT set: the ROS tools started next see the robot lucyd runs.
# Without a robot, or with several, they keep the default RMW.
if [[ -f "${ROOT}/.lucy/run/lucyd.addr" ]]; then
  robot_env="$(cd "${ROOT}" && pixi run -q ${PIXI_ENVIRONMENT_NAME:+-e "$PIXI_ENVIRONMENT_NAME"} lucyctl -- env)" || robot_env=""
  eval "$robot_env"
fi
