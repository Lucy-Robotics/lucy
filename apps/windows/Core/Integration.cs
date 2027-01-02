using System.Diagnostics;
using System.Text.Json;
using Microsoft.Win32;

namespace Lucy.Core;

/// <summary>Uninstall.</summary>
public static class Integration
{
    private const string LegacyUninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Lucy";

    public static string Version =>
        typeof(Integration).Assembly.GetName().Version?.ToString(3) ?? "1.0.0";

    public static void RemoveLegacyInstall()
    {
        RemoveLegacyEntries();
        try { if (File.Exists(AppPaths.LegacyExe)) DeleteExe(AppPaths.LegacyExe); }
        catch (Exception ex) { Log.Warn(ex.Message); }
    }

    /// <summary>Its folder goes only once empty: install.py advises to put the workspace there.</summary>
    internal static void DeleteExe(string exe)
    {
        File.Delete(exe);
        var folder = Path.GetDirectoryName(exe)!;
        if (!Directory.EnumerateFileSystemEntries(folder).Any()) Directory.Delete(folder);
    }

    private static void RemoveLegacyEntries()
    {
        try { if (PointsToLegacyExe(AppPaths.StartMenuShortcut)) File.Delete(AppPaths.StartMenuShortcut); }
        catch (Exception ex) { Log.Warn(ex.Message); }
        try { Registry.CurrentUser.DeleteSubKeyTree(LegacyUninstallKey, throwOnMissingSubKey: false); }
        catch (Exception ex) { Log.Warn(ex.Message); }
    }

    private static bool PointsToLegacyExe(string shortcut)
    {
        if (!File.Exists(shortcut) || Type.GetTypeFromProgID("WScript.Shell") is not { } type) return false;
        dynamic shell = Activator.CreateInstance(type)!;
        try
        {
            string target = shell.CreateShortcut(shortcut).TargetPath;
            return string.Equals(Path.GetFullPath(target), Path.GetFullPath(AppPaths.LegacyExe), StringComparison.OrdinalIgnoreCase);
        }
        finally { System.Runtime.InteropServices.Marshal.FinalReleaseComObject(shell); }
    }

    public static void ForgetSettings()
    {
        try { File.Delete(AppPaths.SettingsFile); } catch (Exception ex) { Log.Warn(ex.Message); }
    }

    /// <summary>config/install.profile.json — written by the previous installer too; kept for tooling.</summary>
    public static void WriteInstallProfile(Workspace ws, string branch, bool dev)
    {
        Directory.CreateDirectory(ws.ConfigDir);
        var profile = new Dictionary<string, object?>
        {
            ["installer"] = "Lucy.exe",
            ["installer_version"] = Version,
            ["workspace"] = ws.Root,
            ["branch"] = branch,
            ["developer"] = dev,
            ["installed_at"] = DateTime.UtcNow.ToString("o"),
        };
        File.WriteAllText(ws.InstallProfile, JsonSerializer.Serialize(profile, new JsonSerializerOptions { WriteIndented = true }));
    }

    /// <summary>The workspace is only deleted on request.</summary>
    internal const string CleanupScriptPrefix = "lucy-uninstall-";

    public static bool UninstallInProgress() =>
        Process.GetProcessesByName("cmd").Any(p =>
            ProcessInspector.GetCommandLine(p.Id)?.Contains(CleanupScriptPrefix, StringComparison.OrdinalIgnoreCase) == true);

    public static void Uninstall(string? workspaceToDelete)
    {
        RemoveLegacyInstall();
        ForgetSettings();

        var dirs = new List<string>();
        if (!string.IsNullOrEmpty(workspaceToDelete) && IsSafeToDelete(workspaceToDelete))
            dirs.Add(Path.GetFullPath(workspaceToDelete));
        if (Directory.Exists(Log.Directory))
            dirs.Add(Log.Directory);
        var updateExe = AppUpdate.UpdateExePath;
        if (dirs.Count == 0 && updateExe == null) return;

        // The running exe cannot delete itself (nor a folder it runs from): a detached script waits
        // for this process to exit, removes the folders, then deletes itself.
        var pid = System.Environment.ProcessId;
        var script = Path.Combine(Path.GetTempPath(), $"{CleanupScriptPrefix}{pid}.cmd");
        File.WriteAllLines(script, CleanupScript(pid, dirs, updateExe));
        Log.Info($"uninstall: removing {string.Join(", ", dirs)} after exit");
        Process.Start(new ProcessStartInfo("cmd.exe", $"/d /c \"\"{script}\"\"")
        {
            CreateNoWindow = true,
            UseShellExecute = false,
            WorkingDirectory = Path.GetTempPath(),
        });
    }

    /// <summary>Batch script: wait for <paramref name="pid"/> to exit, remove <paramref name="dirs"/>, delete itself.</summary>
    internal static List<string> CleanupScript(int pid, IEnumerable<string> dirs, string? updateExe = null)
    {
        var lines = new List<string>
        {
            "@echo off",
            ":wait",
            // Full System32 paths: a PATH containing Git's usr\bin would otherwise pick up Unix find.
            $@"""%SystemRoot%\System32\tasklist.exe"" /FI ""PID eq {pid}"" /NH 2>nul | ""%SystemRoot%\System32\find.exe"" "" {pid} "" >nul && (""%SystemRoot%\System32\PING.EXE"" -n 2 127.0.0.1 >nul & goto wait)",
        };
        if (updateExe != null) lines.Add($"\"{updateExe}\" --uninstall --silent");
        lines.AddRange(dirs.Select(d => $"rmdir /s /q \"{d}\""));
        lines.Add($"rmdir \"{AppPaths.DataDir}\""); // Without /s: a workspace can be in it.
        lines.Add("(goto) 2>nul & del \"%~f0\"");
        return lines;
    }

    /// <summary>
    /// Delete a folder tree with rd /s /q: removes read-only files (git objects) and deletes
    /// junctions/symlinks without following them. True when the folder is gone.
    /// </summary>
    public static async Task<bool> DeleteTreeAsync(string folder)
    {
        if (!Directory.Exists(folder)) return true;
        var r = await ProcessRunner.RunAsync(Path.Combine(System.Environment.SystemDirectory, "cmd.exe"),
            new[] { "/d", "/c", "rd", "/s", "/q", folder }, Path.GetTempPath());
        if (Directory.Exists(folder))
        {
            Log.Warn($"could not fully remove {folder}: {r.Output.Trim()}");
            return false;
        }
        return true;
    }

    /// <summary>Only ever delete something that is really a lucy_ws checkout, never a drive root.</summary>
    internal static bool IsSafeToDelete(string path)
    {
        try
        {
            var full = Path.TrimEndingDirectorySeparator(Path.GetFullPath(path));
            if (!Directory.Exists(full)) return false;
            var root = Path.TrimEndingDirectorySeparator(Path.GetPathRoot(full) ?? "");
            if (root.Equals(full, StringComparison.OrdinalIgnoreCase)) return false;
            return new Workspace(full).IsCheckout;
        }
        catch { return false; }
    }

    public static void OpenUrl(string url)
    {
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
        catch (Exception ex) { Log.Warn($"could not open {url}: {ex.Message}"); }
    }

    public static void OpenFolder(string path)
    {
        try { Process.Start(new ProcessStartInfo("explorer.exe", $"\"{path}\"") { UseShellExecute = true }); }
        catch (Exception ex) { Log.Warn($"could not open {path}: {ex.Message}"); }
    }
}
