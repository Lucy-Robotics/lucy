using Lucy.Core;

namespace Lucy.Tests;

public class AppUpdateTests
{
    [Theory]
    [InlineData("master", AppUpdate.StableChannel)]
    [InlineData("dev", AppUpdate.DevChannel)]
    [InlineData("aes/latest", AppUpdate.DevChannel)]
    [InlineData(null, AppUpdate.DevChannel)]
    public void OnlyMasterFollowsTheStableReleases(string? branch, string channel) =>
        Assert.Equal(channel, AppUpdate.ChannelFor(branch));

    [Fact]
    public void AnAppNotInstalledByVelopackHasNoUpdateExe() =>
        Assert.Null(AppUpdate.UpdateExePath);

    [Fact]
    public void UninstallRunsVelopackBeforeRemovingTheWorkspace()
    {
        var lines = Integration.CleanupScript(42, new[] { @"C:\Lucy" }, @"C:\Users\me\AppData\Local\LucyRobotics.Lucy\Update.exe");
        var uninstall = lines.FindIndex(l => l == "\"C:\\Users\\me\\AppData\\Local\\LucyRobotics.Lucy\\Update.exe\" --uninstall --silent");
        var rmdir = lines.FindIndex(l => l == "rmdir /s /q \"C:\\Lucy\"");
        Assert.InRange(uninstall, 0, rmdir - 1);
    }

    [Fact]
    public void UninstallWithoutVelopackOnlyRemovesTheFolders() =>
        Assert.DoesNotContain(Integration.CleanupScript(42, new[] { @"C:\Lucy" }), l => l.Contains("--uninstall"));
}

public class GitBranchesTests
{
    [Fact]
    public void LsRemoteHeadsBecomeBranchNames()
    {
        var output = "a1\trefs/heads/master\nb2\trefs/heads/aes/latest\r\nc3\trefs/heads/dev\n\n";
        Assert.Equal(new[] { "master", "aes/latest", "dev" }, GitBranches.ParseLsRemote(output));
    }

    [Fact]
    public void MasterThenDevComeFirstAndDuplicatesGo() =>
        Assert.Equal(new[] { "master", "dev", "aes/latest", "cma/ci" },
            GitBranches.Ordered(new[] { "cma/ci", "dev", "aes/latest", "master", "dev" }));

    [Fact]
    public void SwitchingTracksTheBranchOfASingleBranchClone()
    {
        var steps = GitBranches.SwitchArgs(@"C:\Lucy", "dev");
        Assert.Equal(new[] { "-C", @"C:\Lucy", "remote", "set-branches", "--add", "origin", "dev" }, steps[0]);
        Assert.Equal(new[] { "-C", @"C:\Lucy", "fetch", "origin", "dev" }, steps[1]);
        Assert.Equal(new[] { "-C", @"C:\Lucy", "switch", "dev" }, steps[2]);
    }
}
