using System.Windows.Threading;
using Lucy.Core;
using Lucy.Launcher;
using Lucy.Lucyd;

namespace Lucy.Tests;

public class LucydLauncherTests
{
    private const string MockArm = "lucy.mock@so_arm101_urdf";

    [Fact]
    public void ByDefault_ThePanelAndTheLastMockRobotStart() => WithLauncher(async (launcher, lucyd) =>
    {
        await launcher.StartAsync();
        Assert.Equal(new[] { "start control_panel.session", $"start {Catalog.Mock} inmoov_urdf" }, lucyd.Commands);
    }, last: new RobotChoice(Catalog.Mock, "inmoov_urdf"));

    [Fact]
    public void ALastRobotSavedOnTheEmulator_StartsOnTheMock() => WithLauncher(async (launcher, lucyd) =>
    {
        await launcher.StartAsync();
        Assert.Contains($"start {Catalog.Mock} inmoov_urdf", lucyd.Commands);
    }, last: new RobotChoice("lucy.emulator@", "inmoov_urdf"));

    [Fact]
    public void ALastRobotOnHardware_IsNotStartedAndTheReasonIsShown() => WithLauncher(async (launcher, lucyd) =>
    {
        var messages = new List<string>();
        launcher.Message += (message, _) => messages.Add(message);
        await launcher.StartAsync();
        Assert.Equal(new[] { "start control_panel.session" }, lucyd.Commands);
        Assert.Contains("Hardware", Assert.Single(messages));
    }, last: new RobotChoice(Catalog.Hardware, "inmoov_urdf"));

    [Fact]
    public void ARobot_ShowsTheNameLucydGivesIt() => WithLauncher(async (launcher, _) =>
    {
        await launcher.StartAsync();
        Assert.Equal("SO-ARM101", launcher.Item("so_arm101_urdf")!.Name);
        Assert.Equal("inmoov", launcher.Item("inmoov_urdf")!.Name);
    });

    [Fact]
    public void InDeveloperMode_NothingStarts() => WithLauncher(async (launcher, lucyd) =>
    {
        await launcher.StartAsync();
        Assert.True(launcher.IsConnected);
        Assert.Empty(lucyd.Commands);
    }, last: new RobotChoice(Catalog.Mock, "inmoov_urdf"), dev: true);

    [Fact]
    public void ARobotAlreadyRunning_IsKeptAndRemembered() => WithLauncher(async (launcher, lucyd) =>
    {
        lucyd.Set(MockArm, "active");
        await launcher.StartAsync();
        Assert.DoesNotContain(lucyd.Commands, command => command.Contains("inmoov_urdf"));
        Assert.True(launcher.Item("so_arm101_urdf")!.On);
        Assert.Equal("so_arm101_urdf", LastRobot.Load(launcher.Ws.Root)!.Robot);
    }, last: new RobotChoice(Catalog.Mock, "inmoov_urdf"));

    [Fact]
    public void ClickingARunningRobot_StopsItAndLeavesThePanel() => WithLauncher(async (launcher, lucyd) =>
    {
        await launcher.StartAsync();
        await launcher.ToggleAsync(launcher.Item("so_arm101_urdf")!);
        await launcher.ToggleAsync(launcher.Item("so_arm101_urdf")!);
        Assert.Equal($"stop {MockArm}", lucyd.Commands[^1]);
        Assert.DoesNotContain(lucyd.Commands, command => command.StartsWith("stop control_panel"));
    });

    [Fact]
    public void Quitting_ShutsLucydDown() => WithLauncher(async (launcher, lucyd) =>
    {
        await launcher.StartAsync();
        await launcher.StopAsync();
        Assert.Equal("shutdown", lucyd.Commands[^1]);
        Assert.False(launcher.IsConnected);
        Assert.Empty(launcher.Groups);
    });

    [Fact]
    public void AnAddressLeftByAnotherWorkspace_IsForgotten() => OnDispatcher(async () =>
    {
        using var other = new FakeLucyd();
        var ws = new Workspace(Directory.CreateTempSubdirectory("lucystale").FullName);
        Directory.CreateDirectory(ws.LucydRunDir);
        File.WriteAllText(ws.LucydAddressFile, other.Address.ToString());
        Assert.Null(await LucydDaemon.TryAttachAsync(ws));
        Assert.False(File.Exists(ws.LucydAddressFile));
    });

    private static void WithLauncher(Func<LucydLauncher, FakeLucyd, Task> body, RobotChoice? last = null, bool dev = false)
    {
        var root = Directory.CreateTempSubdirectory("lucylaunch").FullName;
        Directory.CreateDirectory(Path.Combine(root, ".lucy", "run"));
        File.WriteAllText(Path.Combine(root, ".env"), $"DEV={(dev ? "true" : "false")}\n");
        if (last != null) LastRobot.Save(root, last);
        using var lucyd = new FakeLucyd { Workspace = root };
        File.WriteAllText(Path.Combine(root, ".lucy", "run", "lucyd.addr"), lucyd.Address + "\n");
        OnDispatcher(async () =>
        {
            var launcher = new LucydLauncher(new Workspace(root));
            try { await body(launcher, lucyd); }
            finally { launcher.Release(); }
        });
    }

    internal static void OnDispatcher(Func<Task> body)
    {
        Exception? error = null;
        var thread = new Thread(() =>
        {
            var dispatcher = Dispatcher.CurrentDispatcher;
            dispatcher.BeginInvoke(async () =>
            {
                try { await body(); }
                catch (Exception ex) { error = ex; }
                finally { dispatcher.InvokeShutdown(); }
            });
            Dispatcher.Run();
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        if (error != null) System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(error).Throw();
    }
}
