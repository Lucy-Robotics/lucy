using Lucy.Core;

namespace Lucy.Launcher;

/// <summary>
/// Finds Lucy processes tied to a workspace that is about to be removed.
/// </summary>
public static class StackGuard
{
    private const int RosLogRetentionDays = 7;

    private static readonly string[] NodeMarkers =
    {
        "lucy-api", "rviz2", "robot_state_publisher", "ros2_control_node",
        "config_pipeline_node", "client_registry_node", "parameter_bridge",
        "joint_state_publisher",
    };

    /// <summary>A program of the stack started from this workspace, by its Windows command line.</summary>
    public static bool IsLucyOrphan(ProcessSnapshot p, string workspaceRoot, int selfPid)
    {
        if (p.Id == selfPid) return false;
        var cmd = p.CommandLine;
        if (string.IsNullOrEmpty(cmd)) return false;
        if (cmd.Contains("Lucy.py")) return false;
        if (p.Name.Equals("Lucy", StringComparison.OrdinalIgnoreCase)) return false;

        var norm = cmd.Replace('\\', '/');
        var lower = norm.ToLowerInvariant();
        var signature = lower.Contains("gz sim")
                        || NodeMarkers.Any(m => norm.Contains(m))
                        || (norm.Contains("spawner") && norm.Contains("controller_manager"))
                        || lower.Contains("vite");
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

    /// <summary>Drop ~/.ros/log entries older than 7 days.</summary>
    public static void PruneRosLogs()
    {
        try
        {
            var dir = Path.Combine(ShellEnv.UserProfile, ".ros", "log");
            if (!Directory.Exists(dir)) return;
            var cutoff = DateTime.Now.AddDays(-RosLogRetentionDays);
            foreach (var d in new DirectoryInfo(dir).EnumerateFileSystemInfos())
            {
                if (d.Name == "latest" || d.LastWriteTime >= cutoff) continue;
                try
                {
                    if (d is DirectoryInfo di) di.Delete(true); else d.Delete();
                }
                catch { /* in use */ }
            }
        }
        catch (Exception ex) { Log.Warn($"ros log prune: {ex.Message}"); }
    }
}
