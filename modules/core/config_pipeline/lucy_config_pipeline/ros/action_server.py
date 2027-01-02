from __future__ import annotations

import os
import threading

from lucy_config_store.store import ConfigStore
from lucy_msgs.action import ConfigurePipeline
from rclpy.action import ActionServer
from rclpy.action import CancelResponse
from rclpy.action import GoalResponse
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.node import Node
from std_srvs.srv import Trigger

from .lucyd_client import LucydClient, LucydError, stack_backend
from .pipeline_msgs import feedback_publisher
from .pipeline_msgs import request_from_goal
from .pipeline_msgs import result_to_msg
from .reload_client import make_lucyd_reload, make_reload
from .uptime_wait import make_wait_uptime
from ..core.pipeline.execute import run_pipeline
from ..core.pipeline.models import PipelinePaths
from ..core.pipeline.request import PipelineRequest


class PipelineActionServer(Node):
    _BUILD_TIMEOUT_SECONDS = int(
        os.environ.get("LUCY_PIPELINE_BUILD_TIMEOUT_SEC", "300")
    )
    _RELOAD_SERVICE = "/lucy_control/restart"
    _RELOAD_TIMEOUT_SECONDS = 15.0
    _RELOAD_RESTART_TIMEOUT_SECONDS = 90.0

    def __init__(
        self,
        *,
        paths: PipelinePaths,
        config_store: ConfigStore,
        launch_backend: str | None = None,
    ):
        super().__init__("lucy_config_pipeline")
        self._paths = paths
        self._store = config_store
        self._launch_backend = launch_backend
        self._busy_lock = threading.Lock()
        self._busy = False
        # The action's _execute callback blocks while waiting for the reload
        # service response. To avoid a single-callback-group deadlock (and the
        # related corruption from re-entering the executor via
        # spin_until_future_complete), give the action and the reload client
        # independent callback groups so the response can be dispatched on a
        # different thread while _execute is still running.
        self._action_cb_group = MutuallyExclusiveCallbackGroup()
        self._reload_cb_group = ReentrantCallbackGroup()
        self._reload_client = self.create_client(
            Trigger, self._RELOAD_SERVICE, callback_group=self._reload_cb_group
        )
        # Multi-robot (plan phase 5): when LUCY_LUCYD_UNIT is set, reload means
        # "lucyd restarts <backend>.stack@<instance>" instead of the legacy
        # Trigger service. "auto" finds the active *.stack@<LUCY_INSTANCE>.
        # Connected on the first reload, not here: config@ starts with robot@, so
        # stack@ may not be listed yet. Failing here killed the node and with it
        # /config/get.
        self._lucyd_unit = os.environ.get("LUCY_LUCYD_UNIT", "")
        self._lucyd: LucydClient | None = None
        self._action_server = ActionServer(
            self,
            ConfigurePipeline,
            "configure_pipeline",
            execute_callback=self._execute,
            goal_callback=self._goal_callback,
            cancel_callback=self._cancel_callback,
            callback_group=self._action_cb_group,
        )

    def _lucyd_client(self) -> LucydClient | None:
        """Return the lucyd client for reloads, connected on first use; None in legacy mode."""
        if not self._lucyd_unit:
            return None
        if self._lucyd is None:
            self._lucyd = self._connect_lucyd()
        return self._lucyd

    def _connect_lucyd(self) -> LucydClient:
        client = LucydClient.from_environment(os.environ.get("LUCY_WORKSPACE", "."))
        if self._lucyd_unit == "auto":
            instance = os.environ.get("LUCY_INSTANCE", "")
            try:
                self._lucyd_unit = client.find_stack_unit(instance)
            except LucydError:
                client.close()
                raise
        self.get_logger().info(f"reload via lucyd: restart {self._lucyd_unit}")
        return client

    def destroy_node(self) -> bool:
        self._action_server.destroy()
        if self._lucyd is not None:
            self._lucyd.close()
        return super().destroy_node()

    def _goal_callback(self, _goal_request: ConfigurePipeline.Goal) -> GoalResponse:
        with self._busy_lock:
            if self._busy:
                return GoalResponse.REJECT
            self._busy = True
            return GoalResponse.ACCEPT

    def _cancel_callback(self, _goal_handle) -> CancelResponse:
        return CancelResponse.ACCEPT

    def _make_reload(self, progress, cancelled):
        lucyd = self._lucyd_client()
        if lucyd is not None:
            if stack_backend(self._lucyd_unit) is None:
                raise LucydError(
                    f"LUCY_LUCYD_UNIT is {self._lucyd_unit!r}: a reload needs "
                    "<backend>.stack@<instance>, or auto to find it"
                )
            return make_lucyd_reload(
                lucyd, unit=self._lucyd_unit, progress=progress, cancelled=cancelled
            )
        return make_reload(
            self._reload_client,
            service=self._RELOAD_SERVICE,
            timeout_seconds=self._RELOAD_TIMEOUT_SECONDS,
            restart_timeout_seconds=self._RELOAD_RESTART_TIMEOUT_SECONDS,
            progress=progress,
            cancelled=cancelled,
        )

    def _active_backend(self, request: PipelineRequest) -> str | None:
        if not (request.dry_run or request.reloads):
            return None
        try:
            self._lucyd_client()
        except LucydError:
            if request.dry_run:
                return None
            raise
        if not self._lucyd_unit:
            return self._launch_backend
        return stack_backend(self._lucyd_unit)

    def _execute(self, goal_handle):
        try:
            progress = feedback_publisher(goal_handle)
            request = request_from_goal(goal_handle.request)

            def cancelled() -> bool:
                return goal_handle.is_cancel_requested or not self.context.ok()

            try:
                active_backend = self._active_backend(request)
                reload = (
                    self._make_reload(progress, cancelled) if request.reloads else None
                )
            except LucydError as error:
                goal_handle.abort()
                return ConfigurePipeline.Result(success=False, message=str(error))
            result = run_pipeline(
                request,
                paths=self._paths,
                config_store=self._store,
                progress=progress,
                reload=reload,
                wait_uptime=make_wait_uptime(self),
                build_timeout_seconds=self._BUILD_TIMEOUT_SECONDS,
                log_error=self.get_logger().error,
                cancelled=cancelled,
                active_backend=active_backend,
            )
            if result.success:
                goal_handle.succeed()
            elif result.cancelled:
                goal_handle.canceled()
            else:
                goal_handle.abort()
            return result_to_msg(result)
        finally:
            with self._busy_lock:
                self._busy = False
