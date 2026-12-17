using Velopack;
using Velopack.Locators;
using Velopack.Sources;

namespace Lucy.Core;

public static class AppUpdate
{
    public const string StableChannel = "stable";
    public const string DevChannel = "dev";

    public static string ChannelFor(string? branch) => branch == AppPaths.DefaultBranch ? StableChannel : DevChannel;

    public static string? UpdateExePath =>
        VelopackLocator.IsCurrentSet && !VelopackLocator.Current.IsPortable ? VelopackLocator.Current.UpdateExePath : null;

    private static string? InstalledChannel => VelopackLocator.IsCurrentSet ? VelopackLocator.Current.Channel : null;

    private static UpdateManager Manager(string? branch)
    {
        var channel = ChannelFor(branch);
        return new UpdateManager(new GithubSource(AppPaths.RepoWebUrl, null, prerelease: true),
            new UpdateOptions { ExplicitChannel = channel, AllowVersionDowngrade = channel != InstalledChannel });
    }

    public static async Task<UpdateInfo?> CheckAsync(string? branch)
    {
        var manager = Manager(branch);
        if (!manager.IsInstalled) return null;
        return await manager.CheckForUpdatesAsync();
    }

    public static Task DownloadAsync(string? branch, UpdateInfo update, Action<int>? progress = null) =>
        Manager(branch).DownloadUpdatesAsync(update, progress);

    public static void ApplyAndRestart(string? branch, UpdateInfo update) =>
        Manager(branch).ApplyUpdatesAndRestart(update.TargetFullRelease);
}
