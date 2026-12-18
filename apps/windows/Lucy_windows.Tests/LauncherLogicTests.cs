using Lucy.Core;
using Lucy.Launcher;

namespace Lucy.Tests;

public class ConfigTests
{
    [Fact]
    public void ParsesEveryPackageAndField()
    {
        var c = TestData.Configs();
        Assert.Equal(12, c.Count);
        var core = c.Single(p => p.Id == "core");
        Assert.True(core.IsCore);
        Assert.Equal(4, core.ReadinessStages.Count);
        Assert.Equal(150, core.ReadinessTimeout);
        var robot = c.Single(p => p.Id == "robot_so_arm101");
        Assert.Equal("so_arm101_urdf", robot.RequiresPkg);
        Assert.True(robot.DefaultOn);
        Assert.False(c.Single(p => p.Id == "robot_inmoov").DefaultOn);
        Assert.True(c.Single(p => p.Id == "headless").Subitem);
        Assert.Equal("Ctrl-B W", c.Single(p => p.Id == "lucy_cli").NavHint);
        Assert.Equal(30, c.Single(p => p.Id == "rviz").ReadinessTimeout);
    }

    [Fact]
    public void ParsesTheRealWorkspaceConfigWhenPresent()
    {
        const string real = @"C:\Dev\lucy_ws\config\launcher_config.json";
        if (!File.Exists(real)) return;
        var c = LauncherConfigLoader.Parse(File.ReadAllText(real));
        Assert.Contains(c, p => p.Id == "core");
        Assert.Contains(c, p => p.Id == "control_panel");
    }

    [Fact]
    public void LegacyComplexCommandIsParsed()
    {
        var c = LauncherConfigLoader.Parse("""{"packages":[{"id":"x","name":"X","type":"tool","command":{"start":"a","stop":"b","is_running":"c"}}]}""");
        Assert.True(c[0].IsComplex);
        Assert.Equal("a", c[0].ComplexStart);
        Assert.Equal("b", c[0].ComplexStop);
    }

    [Fact]
    public void LocalConfigOverridesTrackedFile()
    {
        var dir = Directory.CreateTempSubdirectory("lucytest").FullName;
        var cfg = Path.Combine(dir, "launcher", "config");
        Directory.CreateDirectory(cfg);
        File.WriteAllText(Path.Combine(cfg, "launcher_config.json"), """{"packages":[{"id":"a","name":"A","type":"tool"}]}""");
        var ws = new Workspace(dir);
        Assert.Equal("a", LauncherConfigLoader.Load(ws).Single().Id);
        File.WriteAllText(Path.Combine(cfg, "launcher_config.json.local"), """{"packages":[{"id":"b","name":"B","type":"tool"}]}""");
        Assert.Equal("b", LauncherConfigLoader.Load(ws).Single().Id);
    }

    [Fact]
    public void PackagesOfModulesNotInstalledAreHidden()
    {
        var dir = Directory.CreateTempSubdirectory("lucytest").FullName;
        var ws = new Workspace(dir);
        var gazebo = new PackageConfig { Id = "gazebo", Name = "Gazebo", Type = "modifier", RequiresModule = "gazebo" };
        var env = new Dictionary<string, string>();
        Assert.True(LauncherConfigLoader.IsVisible(gazebo, false, ws, env));
        Directory.CreateDirectory(Path.Combine(dir, ".lucy"));
        File.WriteAllText(ws.InstalledModules, """{"modules":["core","hardware"]}""");
        Assert.False(LauncherConfigLoader.IsVisible(gazebo, false, ws, env));
        File.WriteAllText(ws.InstalledModules, """{"modules":["core","gazebo"]}""");
        Assert.True(LauncherConfigLoader.IsVisible(gazebo, false, ws, env));
    }
}

public class SelectionTests
{
    [Fact]
    public void EnablingPullsInDependencies()
    {
        var s = TestData.State();
        s.Toggle("rviz");
        Assert.True(s.Get("rviz")!.Selected);
        Assert.True(s.Get("core")!.Selected);
    }

    [Fact]
    public void EnablingClearsConflicts()
    {
        var s = TestData.State();
        Assert.True(s.Get("robot_so_arm101")!.Selected); // default_on
        s.Toggle("robot_inmoov");
        Assert.True(s.Get("robot_inmoov")!.Selected);
        Assert.False(s.Get("robot_so_arm101")!.Selected);
    }

    private static SelectionState BackendState() => new(LauncherConfigLoader.Parse("""
        {"packages":[
          {"id":"emulator","name":"E","type":"modifier","choice":"backend"},
          {"id":"hardware","name":"H","type":"modifier","choice":"backend"},
          {"id":"other","name":"O","type":"tool"}]}
        """).Select(c => new PackageItem(c, null)));

    [Fact]
    public void EnablingABackendClearsTheOtherOne()
    {
        var s = BackendState();
        s.Toggle("other");
        s.Toggle("hardware");
        s.Toggle("emulator");
        Assert.True(s.Get("emulator")!.Selected);
        Assert.False(s.Get("hardware")!.Selected);
        Assert.True(s.Get("other")!.Selected);
    }

    [Fact]
    public void RestoringTwoBackendsDropsHardware()
    {
        var s = BackendState();
        s.RestoreSelection(new HashSet<string> { "hardware", "emulator" });
        Assert.True(s.Get("emulator")!.Selected);
        Assert.False(s.Get("hardware")!.Selected);
    }

    [Fact]
    public void StoppingCoreDropsItsInterfacesButKeepsItsOptionsOff()
    {
        var s = TestData.State();
        s.Toggle("rviz");
        s.Toggle("lucy_cli");
        s.Toggle("core");
        Assert.False(s.Get("core")!.Selected);
        Assert.True(s.Get("rviz")!.Selected);
        Assert.False(s.Get("rviz")!.On);
        Assert.False(s.Get("lucy_cli")!.Selected);
    }

    [Fact]
    public void ClickingABackendStartsCoreWithIt()
    {
        var s = TestData.State();
        Assert.True(s.Get("hardware")!.CanEnable);
        s.Toggle("hardware");
        Assert.True(s.Get("core")!.Selected);
        Assert.True(s.Get("hardware")!.On);
        Assert.False(s.Get("emulator")!.On);
    }

    [Fact]
    public void ClickingTheRunningBackendStopsCoreAndKeepsTheChoice()
    {
        var s = TestData.State();
        s.Toggle("hardware");
        s.Toggle("hardware");
        Assert.False(s.Get("core")!.Selected);
        Assert.True(s.Get("hardware")!.Selected);
        Assert.False(s.Get("hardware")!.On);
        Assert.False(s.Get("emulator")!.Selected);
        Assert.True(s.Get("robot_so_arm101")!.Selected);
    }

    [Fact]
    public void ABackendWaitsForCoreToFinishStopping()
    {
        var s = TestData.State();
        s.Get("core")!.StopRequestedAt = DateTime.Now;
        Assert.Equal("Still stopping…", s.Toggle("hardware"));
        Assert.False(s.Get("core")!.Selected);
    }

    [Fact]
    public void StartingCoreAloneTicksTheFirstBackend()
    {
        var s = TestData.State();
        s.Get("emulator")!.Selected = false;
        s.Toggle("core");
        s.Settle();
        s.RefreshCanEnable();
        Assert.True(s.Get("emulator")!.On);
    }

    [Fact]
    public void ClickingTheRunningRobotStopsCoreAndClickingItAgainStartsIt()
    {
        var s = TestData.State();
        s.Toggle("core");
        s.Settle();
        Assert.Null(s.Toggle("robot_so_arm101"));
        Assert.False(s.Get("core")!.Selected);
        Assert.True(s.Get("robot_so_arm101")!.Selected);
        Assert.False(s.Get("robot_so_arm101")!.On);
        Assert.True(s.Get("robot_so_arm101")!.CanEnable);
        Assert.Null(s.Toggle("robot_so_arm101"));
        Assert.True(s.Get("core")!.Selected);
        Assert.True(s.Get("robot_so_arm101")!.On);
    }

    [Fact]
    public void GazeboAndItsDependentsAreRefusedOnWindows()
    {
        var s = TestData.State();
        Assert.NotNull(s.Toggle("gazebo"));
        Assert.False(s.Get("gazebo")!.Selected);
        Assert.NotNull(s.Toggle("headless"));
        Assert.False(s.Get("headless")!.Selected);
    }

    [Fact]
    public void StillStoppingBlocksReEnable()
    {
        var s = TestData.State();
        s.Get("control_panel")!.StopRequestedAt = DateTime.Now;
        Assert.Equal("Still stopping…", s.Toggle("control_panel"));
    }

    [Fact]
    public void RestoreSelectionKeepsOneRobotAndDropsUnsupported()
    {
        var s = TestData.State();
        s.RestoreSelection(new HashSet<string> { "core", "robot_so_arm101", "gazebo", "control_panel" });
        Assert.True(s.Get("core")!.Selected);
        Assert.True(s.Get("robot_so_arm101")!.Selected);
        Assert.False(s.Get("robot_inmoov")!.Selected);
        Assert.False(s.Get("gazebo")!.Selected);
        Assert.True(s.Get("control_panel")!.Selected);
    }

    [Fact]
    public void DefaultRobotIsSo101()
    {
        var s = TestData.State();
        s.Get("robot_so_arm101")!.Selected = false;
        s.Get("core")!.Selected = true;
        s.DefaultRobotSelection();
        Assert.True(s.Get("robot_so_arm101")!.Selected);
    }

    [Fact]
    public void SectionsFollowTuiOrder()
    {
        var sections = TestData.State().Sections();
        Assert.Equal(new[] { "Backend", "Robot", "Interfaces", "Tools" }, sections.Select(x => x.Section));
        Assert.Equal(new[] { "emulator", "gazebo", "headless", "hardware" }, sections[0].Items.Select(i => i.Id));
        Assert.Equal(1, sections[0].Items.Single(i => i.Id == "headless").IndentLevel);
        Assert.Equal(0, sections[1].Items.Single(i => i.Id == "robot_so_arm101").IndentLevel);
        Assert.Contains(sections[3].Items, i => i.Id == "rviz");
    }
}

public class CommandMapperTests
{
    private const string Pixi = @"C:\pixi\pixi.exe";

    [Fact]
    public void CoreGoesThroughPixiLucyLaunchWithRobotAsEnv()
    {
        var c = TestData.Configs();
        var core = c.Single(p => p.Id == "core");
        var mods = c.Where(p => p.Id is "robot_so_arm101" or "rviz" or "hardware");
        var plan = WindowsCommandMapper.ForCore(core, mods, Pixi);
        Assert.Equal(Pixi, plan.FileName);
        Assert.Equal(new[] { "run", "--", "python", "launcher/scripts/pixi_lucy_launch.py", "rviz:=true", "backend:=hardware" }, plan.Arguments);
        Assert.Equal("so_arm101_urdf", plan.ExtraEnv["LUCY_ROBOT_PACKAGE"]);
        Assert.Equal(ConsoleMode.Captured, plan.Mode);
    }

    [Fact]
    public void PlansRunInTheInstalledPixiEnvironment()
    {
        var plan = WindowsCommandMapper.ForPackage(TestData.Configs().Single(p => p.Id == "control_panel"), Pixi);
        Assert.Equal(new[] { "run", "-e", "minimal", "panel-dev" }, WindowsCommandMapper.InEnvironment(plan, "minimal").Arguments);
        Assert.Equal(new[] { "run", "-e", "full", "panel-dev" }, WindowsCommandMapper.InEnvironment(plan, "full").Arguments);
    }

    [Fact]
    public void PixiCommandsRunAsIs()
    {
        var plan = WindowsCommandMapper.ForPackage(TestData.Configs().Single(p => p.Id == "control_panel"), Pixi);
        Assert.Equal(new[] { "run", "panel-dev" }, plan.Arguments);
        Assert.Equal(ConsoleMode.Captured, plan.Mode);
    }

    [Fact]
    public void InteractiveInterfacesGetTheirOwnWindow()
    {
        var plan = WindowsCommandMapper.ForPackage(TestData.Configs().Single(p => p.Id == "lucy_cli"), Pixi);
        Assert.Equal(new[] { "run", "--", "ros2", "run", "lucy_cli", "tui" }, plan.Arguments);
        Assert.Equal(ConsoleMode.NewWindow, plan.Mode);
    }

    [Fact]
    public void ConsoleBecomesPixiShell()
    {
        var plan = WindowsCommandMapper.ForPackage(TestData.Configs().Single(p => p.Id == "console"), Pixi);
        Assert.Equal(new[] { "shell" }, plan.Arguments);
        Assert.Equal(ConsoleMode.NewWindow, plan.Mode);
    }

    [Fact]
    public void ToolsPauseOnExitInTheirWindow()
    {
        var plan = WindowsCommandMapper.ForPackage(TestData.Configs().Single(p => p.Id == "rqt"), Pixi);
        Assert.EndsWith("cmd.exe", plan.FileName);
        Assert.Contains("run -- rqt", plan.RawArguments);
        Assert.Contains("press any key", plan.RawArguments);
    }

    [Fact]
    public void CommandWinOverrideWins()
    {
        var c = LauncherConfigLoader.Parse("""{"packages":[{"id":"x","name":"X","type":"interface","command":"bash foo.sh","command_win":"pixi run foo"}]}""");
        Assert.Equal(new[] { "run", "foo" }, WindowsCommandMapper.ForPackage(c[0], Pixi).Arguments);
    }

    [Fact]
    public void GazeboIsUnsupported()
    {
        var g = TestData.Configs().Single(p => p.Id == "gazebo");
        Assert.NotNull(WindowsCommandMapper.UnsupportedReason(g));
        Assert.Null(WindowsCommandMapper.UnsupportedReason(TestData.Configs().Single(p => p.Id == "rviz")));
    }
}
