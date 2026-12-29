using Lucy.Core;
using Lucy.Launcher;

namespace Lucy.Tests;

public class DotEnvTests
{
    [Fact]
    public void DevModeRoundTripMatchesLucyPy()
    {
        var path = Path.Combine(Directory.CreateTempSubdirectory("lucyenv").FullName, ".env");
        Assert.False(DotEnv.GetDevMode(path));
        File.WriteAllText(path, "PORT_API=9180\n# comment\n");
        DotEnv.SetDevMode(path, true);
        Assert.True(DotEnv.GetDevMode(path));
        Assert.Equal("9180", DotEnv.Read(path)["PORT_API"]);
        DotEnv.SetDevMode(path, false);
        Assert.False(DotEnv.GetDevMode(path));
        Assert.Single(File.ReadAllLines(path), l => l.StartsWith("DEV="));
    }

    [Fact]
    public void QuotesAreStripped()
    {
        var path = Path.Combine(Directory.CreateTempSubdirectory("lucyenv").FullName, ".env");
        File.WriteAllText(path, "A=\"x y\"\nB='z'\nexport C=1\n");
        var env = DotEnv.Read(path);
        Assert.Equal("x y", env["A"]);
        Assert.Equal("z", env["B"]);
        Assert.Equal("1", env["C"]);
    }
}

public class CommandLineTests
{
    [Theory]
    [InlineData("plain", "plain")]
    [InlineData("with space", "\"with space\"")]
    [InlineData("a\"b", "\"a\\\"b\"")]
    [InlineData(@"C:\dir with space\", "\"C:\\dir with space\\\\\"")]
    [InlineData("", "\"\"")]
    public void QuotesLikeCommandLineToArgv(string input, string expected) => Assert.Equal(expected, CommandLine.Quote(input));
}

public class PanelAddressTests
{
    [Fact]
    public void SkipsBusyPortsAndReadsPanelEnv()
    {
        var ws = new Workspace(Directory.CreateTempSubdirectory("lucyports").FullName);
        Directory.CreateDirectory(ws.ControlPanelDir);
        File.WriteAllText(Path.Combine(ws.ControlPanelDir, ".env"), "VITE_PORT=5000\nVITE_HTTPS=true\n");
        var panel = PanelAddress.Configured(ws);
        Assert.Equal("https://localhost:5000", panel.Url);
        Assert.Equal("https://localhost:5002", panel.OnFreePort(port => port is 5000 or 5001).Url);
    }

    [Fact]
    public void DefaultsTo4004Http()
    {
        var ws = new Workspace(Directory.CreateTempSubdirectory("lucyports").FullName);
        Assert.Equal("http://localhost:4004", PanelAddress.Configured(ws).Url);
    }
}

public class StackGuardTests
{
    [Fact]
    public void MatchesOnlyStackProcessesOfThisWorkspace()
    {
        var root = @"C:\Lucy";
        ProcessSnapshot P(string cmd, string exe = "") => new(42, "python", cmd, exe);
        Assert.True(StackGuard.IsLucyOrphan(P(@"C:\Lucy\install\lib\lucy_api\lucy-api.exe"), root, 1));
        Assert.False(StackGuard.IsLucyOrphan(P(@"C:\Other\install\lib\lucy_api\lucy-api.exe"), root, 1));
        Assert.True(StackGuard.IsLucyOrphan(P(@"node C:\Lucy\control_panel\node_modules\vite\bin\vite.js"), root, 1));
        Assert.False(StackGuard.IsLucyOrphan(P(@"node C:\Lucy\docs\vite.js"), root, 1));
        Assert.False(StackGuard.IsLucyOrphan(P(@"C:\Lucy\.pixi\envs\default\python.exe -m launcher"), root, 1));
        Assert.False(StackGuard.IsLucyOrphan(P(@"notepad C:\Lucy\README.md"), root, 1));
    }
}

public class WorkspaceTests
{
    private static Workspace WithPackages()
    {
        var ws = new Workspace(Directory.CreateTempSubdirectory("lucypackages").FullName);
        Directory.CreateDirectory(Path.GetDirectoryName(ws.PackagesManifest)!);
        File.WriteAllText(ws.PackagesManifest, "");
        return ws;
    }

    [Fact]
    public void WithPackages_EveryCommandRunsInThem()
    {
        var ws = WithPackages();
        Assert.Equal(new[] { "run", "--locked", "--manifest-path", ws.PackagesManifest, "python", "a.py" }, ws.PythonOfPackages("a.py"));
        Assert.Equal(new[] { "shell", "--locked", "--manifest-path", ws.PackagesManifest }, ws.PixiArguments("shell"));
        File.Delete(ws.PackagesManifest);
        Assert.Equal(new[] { "run", "-e", "full" }, ws.PixiArguments("run"));
    }

    [Fact]
    public void WithPackages_AnInterruptedInstallIsNotComplete()
    {
        var ws = WithPackages();
        Assert.False(ws.IsInstalled);
        File.WriteAllText(Path.Combine(ws.Root, ".lucy", "compiled.json"), "{}");
        Assert.True(ws.IsInstalled);
    }

    [Fact]
    public async Task ADownloadStartedAgain_GivesTheSameClone()
    {
        var git = Lucy.Core.ShellEnv.Which("git");
        if (git == null) return;
        var root = Directory.CreateTempSubdirectory("lucyclone").FullName;
        for (var i = 0; i < 2; i++)
            foreach (var command in PrebuiltLucy.CloneCommands("abc").Where(c => c[0] is "init" or "config"))
                Assert.True((await ProcessRunner.CaptureAsync(git, command, root)).Ok, string.Join(" ", command));
        Assert.Equal(AppPaths.RepoUrl, (await ProcessRunner.CaptureAsync(git, new[] { "remote", "get-url", "origin" }, root)).Output.Trim());
    }
}

public class UninstallTests
{
    [Fact]
    public void OnlyCheckoutsAreDeletable()
    {
        var dir = Directory.CreateTempSubdirectory("lucyuninst").FullName;
        Assert.False(Integration.IsSafeToDelete(dir));            // plain folder
        File.WriteAllText(Path.Combine(dir, "pixi.toml"), "");
        File.WriteAllText(Path.Combine(dir, "install.py"), "");
        Assert.False(Integration.IsSafeToDelete(dir));            // pixi.toml + install.py is not enough
        Directory.CreateDirectory(Path.Combine(dir, "launcher", "config"));
        File.WriteAllText(Path.Combine(dir, "launcher", "config", "launcher_config.json"), "");
        Assert.True(Integration.IsSafeToDelete(dir));             // lucy checkout
        Assert.True(Integration.IsSafeToDelete(dir + "\\"));
        Assert.False(Integration.IsSafeToDelete(@"C:\"));
        Assert.False(Integration.IsSafeToDelete(Path.Combine(dir, "missing")));
    }
}
