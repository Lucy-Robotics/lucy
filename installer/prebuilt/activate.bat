@rem Called by conda and Pixi when they activate an environment that holds the lucy package.
@set "LUCY_ROOT=%CONDA_PREFIX%\Library\share\lucy"
@set "LUCY_WORKSPACE=%LUCY_ROOT%"
@set "LUCY_PANEL_DIR=%LUCY_ROOT%\panel"
@set "VITE_CAN_ADD_MODULES=false"
@set "RMW_IMPLEMENTATION=rmw_cyclonedds_cpp"
@set "CYCLONEDDS_URI=<CycloneDDS><Domain id="any"><General><Interfaces><NetworkInterface address="127.0.0.1" multicast="true"/></Interfaces><AllowMulticast>true</AllowMulticast></General></Domain></CycloneDDS>"
