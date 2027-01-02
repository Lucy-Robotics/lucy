using System.Text.Json;

namespace Lucy.Core;

/// <summary>What the user has to know before the workspace is deleted.</summary>
public sealed record UninstallPlan(string[] Work, string? Data)
{
    public static readonly UninstallPlan Empty = new(Array.Empty<string>(), null);

    public static UninstallPlan Parse(string json) =>
        JsonSerializer.Deserialize<UninstallPlan>(json, new JsonSerializerOptions { PropertyNameCaseInsensitive = true })!;
}

/// <summary>installer/uninstall.py of the workspace, which `lucy uninstall` runs too: both remove the same things.</summary>
public static class UninstallScript
{
    /// <summary>A check that fails counts as work, so that the workspace is kept.</summary>
    public static async Task<UninstallPlan> PlanAsync(Workspace ws)
    {
        if (await RunAsync(ws, "plan") is not { } result) return UninstallPlan.Empty;
        try
        {
            if (result.Ok) return UninstallPlan.Parse(result.Output);
        }
        catch (JsonException ex) { Log.Warn(ex.Message); }
        Log.Warn($"uninstall plan: {result.Output}");
        return new UninstallPlan(new[] { "Git could not check it, see the logs" }, null);
    }

    public static async Task RemoveOutsideWorkspaceAsync(Workspace ws, bool withData)
    {
        var result = await RunAsync(ws, withData ? new[] { "home", "--data" } : new[] { "home" });
        if (result is { Ok: false }) throw new IOException(result.Output.Trim());
    }

    /// <summary>Null for a workspace older than the script, or whose install stopped before it had a Python.</summary>
    private static async Task<RunResult?> RunAsync(Workspace ws, params string[] arguments)
    {
        var script = Path.Combine(ws.Root, "installer", "uninstall.py");
        if (!File.Exists(script)) return null;
        var python = PythonOf(ws) ?? (await Tooling.FindPythonAsync()).Path;
        if (python == null) return null;
        return await ProcessRunner.CaptureAsync(python, arguments.Prepend(script), Path.GetTempPath(),
            ws.CreateEnvironment(), TimeSpan.FromMinutes(2));
    }

    private static string? PythonOf(Workspace ws) => new[]
    {
        Path.Combine(ws.Root, ".lucy", "packages", ".pixi", "envs", "default", "python.exe"),
        Path.Combine(ws.Root, ".pixi", "envs", ws.PixiEnvironment, "python.exe"),
    }.FirstOrDefault(File.Exists);
}
