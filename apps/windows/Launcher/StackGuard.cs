using Lucy.Core;

namespace Lucy.Launcher;

/// <summary>
/// Finds Lucy processes tied to a workspace that is about to be removed.
/// </summary>
public static class StackGuard
{
    private static readonly string[] NodeMarkers =
    {
        "lucy-api", "lucy-planner", "lucy.launch.py", "rviz2", "robot_state_publisher", "ros2_control_node",
        "config_pipeline_node", "client_registry_node", "parameter_bridge", "control_supervisor_node",
        "joint_state_publisher", "joint_command_echo",
    };

    /// <summary>process.py _matches_orphan_signature + _in_lucy_workspace, for a Windows command line.</summary>
    public static bool IsLucyOrphan(ProcessSnapshot p, string workspaceRoot, int selfPid)
    {
        if (p.Id == selfPid) return false;
        var cmd = p.CommandLine;
        if (string.IsNullOrEmpty(cmd)) return false;
        if (cmd.Contains("launcher.py") || cmd.Contains("Lucy.py") || cmd.Contains("-m launcher")) return false;
        if (p.Name.Equals("Lucy", StringComparison.OrdinalIgnoreCase)) return false;

        var norm = cmd.Replace('\\', '/');
        var lower = norm.ToLowerInvariant();
        var signature = lower.Contains("gz sim")
                        || NodeMarkers.Any(m => norm.Contains(m))
                        || (norm.Contains("spawner") && norm.Contains("controller_manager"))
                        || lower.Contains("vite")
                        || lower.Contains("pixi_lucy_launch.py");
        if (!signature) return false;

        var root = workspaceRoot.Replace('\\', '/').TrimEnd('/').ToLowerInvariant();
        var exe = p.ExecutablePath.Replace('\\', '/').ToLowerInvariant();
        var inWorkspace = lower.Contains(root + "/") || exe.StartsWith(root + "/");
        if (!inWorkspace) return false;
        if (lower.Contains("vite")) return lower.Contains(root + "/control_panel");
        return true;
    }

    public static List<ProcessSnapshot> FindOrphans(Workspace ws)
    {
        var self = Environment.ProcessId;
        return ProcessInspector.SnapshotAll()
            .Where(p => IsLucyOrphan(p, ws.Root, self))
            .ToList();
    }
}
