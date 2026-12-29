namespace Lucy.Core;

/// <summary>Downloads Lucy already built, as installer/install.sh does: its packages, then a light clone of the commit they were built from.</summary>
public static class PrebuiltLucy
{
    private static string Release => Environment.GetEnvironmentVariable("LUCY_RELEASE") ?? AppPaths.RepoWebUrl + "/releases/latest/download";

    /// <summary>Can run again in the same folder after an interruption. Returns whether it is complete.</summary>
    public static async Task<bool> DownloadAsync(Workspace ws, string pixi, Action<string> log, CancellationToken ct)
    {
        var packages = Path.GetDirectoryName(ws.PackagesManifest)!;
        Directory.CreateDirectory(packages);
        var archive = Path.Combine(packages, "archive");
        if (!await RunAsync(SystemTool("curl"), "-fsSL", $"{Release}/lucy-prebuilt.tar.gz", "-o", archive)
            || !await RunAsync(SystemTool("tar"), "-xzf", archive, "-C", packages)) return false;
        File.Delete(archive);
        foreach (var command in CloneCommands((await File.ReadAllTextAsync(Path.Combine(packages, "commit"), ct)).Trim()))
            if (!await RunAsync(pixi, new[] { "exec", "--spec", "git", "git", "-C", ws.Root }.Concat(command).ToArray())) return false;
        return true;

        async Task<bool> RunAsync(string file, params string[] arguments) =>
            (await ProcessRunner.RunAsync(file, arguments, ws.Root, ws.CreateEnvironment(), log, ct)).Ok;
    }

    internal static IEnumerable<string[]> CloneCommands(string commit) => new[]
    {
        new[] { "init", "--quiet", "--initial-branch", AppPaths.DefaultBranch },
        // Else the Git of the computer and that of the packages could each see every file as changed.
        new[] { "config", "core.autocrlf", "false" },
        new[] { "config", "remote.origin.url", AppPaths.RepoUrl },
        new[] { "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*" },
        new[] { "config", $"branch.{AppPaths.DefaultBranch}.remote", "origin" },
        new[] { "config", $"branch.{AppPaths.DefaultBranch}.merge", $"refs/heads/{AppPaths.DefaultBranch}" },
        new[] { "fetch", "--quiet", "--depth", "1", "origin", commit },
        new[] { "reset", "--quiet", "--hard", "FETCH_HEAD" },
    };

    private static string SystemTool(string name) => Path.Combine(Environment.SystemDirectory, name + ".exe");
}
