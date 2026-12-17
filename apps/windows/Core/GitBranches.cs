using System.Net.Http;
using System.Text.Json;

namespace Lucy.Core;

public static class GitBranches
{
    private const string HeadsPrefix = "refs/heads/";

    internal static IEnumerable<string> ParseLsRemote(string output) =>
        output.Split('\n')
            .Select(line => line.IndexOf(HeadsPrefix, StringComparison.Ordinal) is var i and >= 0 ? line[(i + HeadsPrefix.Length)..].Trim() : "")
            .Where(name => name.Length > 0);

    internal static List<string> Ordered(IEnumerable<string> branches) =>
        branches.Distinct()
            .OrderBy(b => b == AppPaths.DefaultBranch ? 0 : b == "dev" ? 1 : 2)
            .ThenBy(b => b, StringComparer.Ordinal)
            .ToList();

    public static async Task<List<string>> ListAsync()
    {
        var branches = new List<string>();
        var git = ShellEnv.Which("git");
        if (git != null)
        {
            var r = await ProcessRunner.CaptureAsync(git, new[] { "ls-remote", "--heads", AppPaths.RepoUrl }, timeout: TimeSpan.FromSeconds(30));
            branches.AddRange(ParseLsRemote(r.Output));
        }
        if (branches.Count == 0)
        {
            using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(20) };
            http.DefaultRequestHeaders.UserAgent.ParseAdd("Lucy-windows");
            var json = await http.GetStringAsync("https://api.github.com/repos/Lucy-Robotics/lucy/branches?per_page=100");
            using var doc = JsonDocument.Parse(json);
            branches.AddRange(doc.RootElement.EnumerateArray().Select(b => b.GetProperty("name").GetString()).OfType<string>());
        }
        return Ordered(branches);
    }

    public static async Task<string?> CurrentAsync(string workspace)
    {
        var git = ShellEnv.Which("git");
        if (git == null || !Directory.Exists(Path.Combine(workspace, ".git"))) return null;
        var r = await ProcessRunner.CaptureAsync(git, new[] { "-C", workspace, "rev-parse", "--abbrev-ref", "HEAD" }, timeout: TimeSpan.FromSeconds(10));
        var name = r.Output.Trim();
        return r.Ok && name.Length > 0 && name != "HEAD" ? name : null;
    }

    public static string[][] SwitchArgs(string workspace, string branch) => new[]
    {
        new[] { "-C", workspace, "remote", "set-branches", "--add", "origin", branch },
        new[] { "-C", workspace, "fetch", "origin", branch },
        new[] { "-C", workspace, "switch", branch },
    };
}
