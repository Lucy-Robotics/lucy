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
        Assert.True(StackGuard.IsLucyOrphan(P(@"C:\Lucy\install\lib\lucy_planner\lucy-planner.exe"), root, 1));
        Assert.True(StackGuard.IsLucyOrphan(P(@"node C:\Lucy\control_panel\node_modules\vite\bin\vite.js"), root, 1));
        Assert.False(StackGuard.IsLucyOrphan(P(@"node C:\Lucy\docs\vite.js"), root, 1));
        Assert.False(StackGuard.IsLucyOrphan(P(@"C:\Lucy\.pixi\envs\default\python.exe -m launcher"), root, 1));
        Assert.False(StackGuard.IsLucyOrphan(P(@"notepad C:\Lucy\README.md"), root, 1));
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

    [Fact]
    public void AWorkspaceInTheFolderOfTheAppIsKept()
    {
        var lines = Integration.CleanupScript(42, Array.Empty<string>());
        Assert.Contains($"rmdir \"{AppPaths.DataDir}\"", lines); // Only when empty.
        Assert.DoesNotContain($"rmdir /s /q \"{AppPaths.DataDir}\"", lines);
    }

    [Fact]
    public void TheOldExeGoesWithoutTheWorkspaceBesideIt()
    {
        var dir = Directory.CreateTempSubdirectory("lucylegacy").FullName;
        var exe = Path.Combine(dir, "Lucy.exe");
        var mine = Path.Combine(dir, "pixi.toml");
        File.WriteAllText(exe, "");
        File.WriteAllText(mine, "");
        Integration.DeleteExe(exe);
        Assert.False(File.Exists(exe));
        Assert.True(File.Exists(mine));

        File.Delete(mine);
        File.WriteAllText(exe, "");
        Integration.DeleteExe(exe);
        Assert.False(Directory.Exists(dir));
    }

    [Fact]
    public void ThePlanOfTheScriptIsRead()
    {
        var plan = UninstallPlan.Parse("{\"work\": [\"mine.txt\"], \"data\": \"C:\\\\Users\\\\me\\\\.local\\\\share\\\\lucy\"}\r\n");
        Assert.Equal(new[] { "mine.txt" }, plan.Work);
        Assert.Equal(@"C:\Users\me\.local\share\lucy", plan.Data);
        Assert.Null(UninstallPlan.Parse("{\"work\": [], \"data\": null}").Data);
    }

    [Fact]
    public async Task AWorkspaceThatItsScriptCannotCheckIsKept()
    {
        var dir = Directory.CreateTempSubdirectory("lucyuninst").FullName;
        Assert.Empty((await UninstallScript.PlanAsync(new Workspace(dir))).Work); // older than the script
        Directory.CreateDirectory(Path.Combine(dir, "installer"));
        File.WriteAllText(Path.Combine(dir, "installer", "uninstall.py"), "raise SystemExit('git failed')");
        if ((await Tooling.FindPythonAsync()).Found)
            Assert.NotEmpty((await UninstallScript.PlanAsync(new Workspace(dir))).Work);
    }
}
