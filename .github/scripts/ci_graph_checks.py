from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urlparse

from ci_lucyd import START_TIMEOUT_S, api_port, wait_for
from ci_stack import ROOT, CheckFailed, Ros, log
from ci_websocket import WebSocket

DESCRIPTION = "/robot_description"
SETTLE_S = 3.0


def check_one_latched_description(ros: Ros) -> None:
    from rclpy.qos import DurabilityPolicy

    wait_for(DESCRIPTION, lambda: ros.description, START_TIMEOUT_S)
    time.sleep(SETTLE_S)
    publishers = ros.node.get_publishers_info_by_topic(DESCRIPTION)
    if len(publishers) != 1:
        raise CheckFailed(f"{DESCRIPTION} has {len(publishers)} publishers: {[p.node_name for p in publishers]}")
    if publishers[0].qos_profile.durability != DurabilityPolicy.TRANSIENT_LOCAL:
        raise CheckFailed(f"{DESCRIPTION} is not latched: a panel opened later would show no robot")
    log(f"one latched publisher of {DESCRIPTION}")


def check_meshes_resolve_locally(urdf: str) -> None:
    refs = {mesh.get("filename", "") for mesh in ET.fromstring(urdf).iter("mesh")}
    if not refs:
        raise CheckFailed("the URDF names no mesh")
    for ref in sorted(refs):
        if ref.startswith("package://"):
            continue
        path = mesh_path(ref)
        # Only the GLBs ship; same lookup as lucy_config_pipeline's glb_beside.
        glb = path.parent / "full" / f"{path.name}.glb"
        if not path.is_absolute() or not (path.exists() or glb.is_file()):
            raise CheckFailed(f"the URDF names a mesh that does not exist here: {ref}")
        if ROOT.resolve() not in path.resolve().parents:
            raise CheckFailed(f"the URDF names a mesh outside {ROOT}: {ref}")
    log(f"all {len(refs)} meshes of the URDF are in the workspace")


def mesh_path(ref: str) -> Path:
    if not ref.startswith("file://"):
        return Path(ref)
    path = unquote(urlparse(ref).path)
    has_drive = path[2:3] == ":"
    return Path(path[1:] if has_drive else path)


def check_controllers(ros: Ros) -> None:
    from controller_manager_msgs.srv import ListControllers

    client = ros.node.create_client(ListControllers, "/controller_manager/list_controllers")
    if not client.wait_for_service(timeout_sec=START_TIMEOUT_S):
        raise CheckFailed("no controller manager")
    answer = client.call_async(ListControllers.Request())
    wait_for("the list of controllers", answer.done)
    states = {controller.name: controller.state for controller in answer.result().controller}
    if not states or set(states.values()) != {"active"}:
        raise CheckFailed(f"controllers not active: {states}")
    log(f"active controllers: {', '.join(sorted(states))}")


def check_config_services(ros: Ros) -> None:
    wait_for(
        "a /config/ service",
        lambda: any(name.startswith("/config/") for name, _ in ros.node.get_service_names_and_types()),
        START_TIMEOUT_S,
    )
    log("the config pipeline serves /config/")


def check_description_reaches_the_panel(instance: str) -> None:
    port = api_port(instance)
    connection = WebSocket("127.0.0.1", port, "/ros", timeout=30.0)
    connection.send_text(json.dumps({"op": "subscribe", "topic": DESCRIPTION, "type": "std_msgs/msg/String"}))
    try:
        while (raw := connection.receive_text()) is not None:
            message = json.loads(raw)
            if message.get("topic") == DESCRIPTION and message.get("msg", {}).get("data"):
                log(f"the URDF reached a WebSocket client on port {port}")
                return
    except (TimeoutError, ConnectionError):
        pass
    finally:
        connection.close()
    raise CheckFailed("lucy_api sent no URDF to a WebSocket client: the 3D view would stay empty")
