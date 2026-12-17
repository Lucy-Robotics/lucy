using System.Net.Http;
using System.Reflection;
using System.Text.Json;

namespace Lucy.Core;

public static class ExeUpdate
{
    private const string LatestReleaseApi = "https://api.github.com/repos/Lucy-Robotics/lucy/releases/latest";

    public sealed record Release(Version Version, string Url, string Sha256);

    public static string CurrentVersion =>
        typeof(ExeUpdate).Assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion ?? "0.0.0";

    public static string OldExe => Path.Combine(Path.GetDirectoryName(AppPaths.CurrentExe)!, "Lucy.old.exe");

    internal static Release? PickRelease(string releaseJson)
    {
        using var doc = JsonDocument.Parse(releaseJson);
        var root = doc.RootElement;
        if (!Version.TryParse(root.GetProperty("tag_name").GetString()?.TrimStart('v'), out var version)) return null;
        foreach (var a in root.GetProperty("assets").EnumerateArray())
        {
            if (a.GetProperty("name").GetString() != "Lucy.exe") continue;
            if (!a.TryGetProperty("digest", out var d) || d.GetString() is not string digest || !digest.StartsWith("sha256:")) return null;
            return new Release(version, a.GetProperty("browser_download_url").GetString()!, digest["sha256:".Length..]);
        }
        return null;
    }

    internal static bool IsNewer(Version release, string current)
    {
        var core = current.Split('+')[0];
        if (!Version.TryParse(core.Split('-')[0], out var running)) return true;
        var order = release.CompareTo(running);
        return order > 0 || (order == 0 && core.Contains('-'));
    }

    public static async Task<Version?> ReplaceIfNewerAsync(Action<string> log, CancellationToken ct)
    {
        using var http = new HttpClient { Timeout = TimeSpan.FromMinutes(10) };
        http.DefaultRequestHeaders.UserAgent.ParseAdd("Lucy-windows");
        var release = PickRelease(await http.GetStringAsync(LatestReleaseApi, ct));
        if (release == null || !IsNewer(release.Version, CurrentVersion))
        {
            log($"Lucy.exe {CurrentVersion} is up to date.");
            return null;
        }

        var exe = AppPaths.CurrentExe;
        var next = exe + ".new";
        log($"Downloading Lucy.exe {release.Version}...");
        await GitInstaller.DownloadAsync(http, release.Url, next, log, ct);
        if (!(await GitInstaller.Sha256Async(next, ct)).Equals(release.Sha256, StringComparison.OrdinalIgnoreCase))
        {
            File.Delete(next);
            throw new InvalidOperationException($"checksum mismatch for Lucy.exe {release.Version}");
        }
        File.Move(exe, OldExe, overwrite: true);
        File.Move(next, exe);
        log($"Lucy.exe {release.Version} is installed.");
        return release.Version;
    }

    public static void RemoveOld()
    {
        try { File.Delete(OldExe); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
}
