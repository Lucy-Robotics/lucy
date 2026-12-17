using Lucy.Core;
using Xunit;

namespace Lucy.Tests;

public class ExeUpdateTests
{
    private const string Sha = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

    private static string ReleaseJson(string tag, string asset, string? digest)
    {
        var digestField = digest == null ? "" : $", \"digest\": \"{digest}\"";
        return $"{{\"tag_name\": \"{tag}\", \"assets\": [{{\"name\": \"notes.txt\", \"browser_download_url\": \"https://x/notes.txt\"}}, "
             + $"{{\"name\": \"{asset}\", \"browser_download_url\": \"https://x/{asset}\"{digestField}}}]}}";
    }

    [Fact]
    public void TheLatestReleaseGivesItsVersionLucyExeUrlAndSha256()
    {
        var release = ExeUpdate.PickRelease(ReleaseJson("v0.4.0", "Lucy.exe", "sha256:" + Sha));
        Assert.Equal(new ExeUpdate.Release(new Version(0, 4, 0), "https://x/Lucy.exe", Sha), release);
    }

    [Fact]
    public void AReleaseWithoutLucyExeOrItsSha256IsNotInstalled()
    {
        Assert.Null(ExeUpdate.PickRelease(ReleaseJson("v0.4.0", "Other.exe", "sha256:" + Sha)));
        Assert.Null(ExeUpdate.PickRelease(ReleaseJson("v0.4.0", "Lucy.exe", null)));
    }

    [Theory]
    [InlineData("0.4.0", "0.3.2", true)]
    [InlineData("0.4.0", "0.4.0-dev+1a2b3c", true)]
    [InlineData("0.4.0", "0.4.0", false)]
    [InlineData("0.4.0", "0.4.0+1a2b3c", false)]
    [InlineData("0.4.0", "0.5.0-dev", false)]
    public void OnlyANewerReleaseReplacesTheRunningLucyExe(string release, string running, bool newer) =>
        Assert.Equal(newer, ExeUpdate.IsNewer(Version.Parse(release), running));
}
