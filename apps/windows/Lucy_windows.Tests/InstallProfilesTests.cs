using Lucy.Core;
using Xunit;

namespace Lucy.Tests;

public class InstallProfilesTests
{
    private static Workspace TempWorkspace() => new(Directory.CreateTempSubdirectory("lucyprofiles").FullName);

    [Fact]
    public void ProfilesComeFromTheCheckoutCatalog()
    {
        var ws = TempWorkspace();
        Directory.CreateDirectory(Path.Combine(ws.Root, "installer"));
        File.WriteAllText(Path.Combine(ws.Root, "installer", "modules.json"),
            """{"modules": {}, "profiles": {"minimal": ["core"], "default": ["core", "hardware"]}}""");
        Assert.Equal(new[] { "minimal", "default" }, InstallProfiles.Of(ws));
    }

    [Fact]
    public void WithoutACatalogTheFixedListIsOffered() =>
        Assert.Equal(InstallProfiles.BeforeClone, InstallProfiles.Of(TempWorkspace()));

    [Fact]
    public void SavedProfileIsReadBackAndKeepsTheOtherFields()
    {
        var ws = TempWorkspace();
        Assert.Equal(InstallProfiles.Default, InstallProfiles.Installed(ws));
        Integration.WriteInstallProfile(ws, "aes/latest", false);
        InstallProfiles.Save(ws, "full");
        Assert.Equal("full", InstallProfiles.Installed(ws));
        Assert.Contains("aes/latest", File.ReadAllText(ws.InstallProfile));
    }
}
