using System.Text.Json.Nodes;
using Lucy.Launcher;
using Lucy.Lucyd;

namespace Lucy.Tests;

public class RobotStackTests
{
    private const string EmulatedArm = "lucy.emulator@so_arm101_urdf";
    private static readonly TimeSpan Patience = TimeSpan.FromSeconds(10);

    private static Task<DaemonLink> LinkTo(FakeLucyd lucyd) => DaemonLink.OpenAsync(lucyd.Address, lucyd.Workspace, Patience);

    [Fact]
    public async Task WithNothingChosen_TheEmulatorStartsWithTheDefaultRobot()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        await new RobotStack(link).SwitchAsync(null, null);
        Assert.Equal(new[] { $"start {Catalog.Emulator} so_arm101_urdf" }, lucyd.Commands);
    }

    [Fact]
    public async Task TheLastRobot_IsPreferredToTheDefaultOne()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link) { Last = new RobotChoice(Catalog.Hardware, "inmoov_urdf") };
        await stack.SwitchAsync(null, null);
        Assert.Equal(new[] { $"start {Catalog.Emulator} inmoov_urdf" }, lucyd.Commands);
    }

    [Fact]
    public async Task ChangingRobot_StartsTheNewOneOnlyOnceTheOldOneHasStopped()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link);
        await stack.SwitchAsync(null, "so_arm101_urdf");
        lucyd.HoldsStops = true;

        var change = stack.SwitchAsync(null, "inmoov_urdf");
        Assert.True(await link.WaitAsync(state => state.Find(EmulatedArm)!.IsStopping, Patience));
        await Task.Delay(200);
        Assert.DoesNotContain(lucyd.Commands, command => command.Contains("inmoov"));
        Assert.Equal(LaunchStatus.Stopping, stack.Board.RobotRow("inmoov_urdf").Status);
        await Assert.ThrowsAsync<LucydException>(() => stack.SwitchAsync(null, "so_arm101_urdf"));

        lucyd.Set(EmulatedArm, "inactive");
        await change.WaitAsync(Patience);
        Assert.Equal($"start {Catalog.Emulator} inmoov_urdf", lucyd.Commands[^1]);
        Assert.Equal(LaunchStatus.Running, stack.Board.RobotRow("inmoov_urdf").Status);
        Assert.False(stack.Board.RobotRow("so_arm101_urdf").On);
    }

    [Fact]
    public async Task ARobotThatFailsWhileStopping_DoesNotBlockTheNextOne()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link);
        await stack.SwitchAsync(null, "so_arm101_urdf");
        lucyd.HoldsStops = true;
        var change = stack.SwitchAsync(null, "inmoov_urdf");
        Assert.True(await link.WaitAsync(state => state.Find(EmulatedArm)!.IsStopping, Patience));
        lucyd.Set(EmulatedArm, "failed");
        await change.WaitAsync(Patience);
        Assert.True(stack.Board.RobotRow("inmoov_urdf").On);
    }

    [Fact]
    public async Task ChangingRobot_MovesItsToolsAndKeepsThePanel()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link);
        await link.StartAsync(Catalog.Panel);
        await stack.StartToolAsync("ros_gui.rviz@");
        await stack.SwitchAsync(null, "inmoov_urdf");
        Assert.Equal(new[]
        {
            "start control_panel.dev",
            $"start {Catalog.Emulator} so_arm101_urdf",
            "start ros_gui.rviz@so_arm101_urdf",
            "start control_panel.session",
            $"stop {EmulatedArm}",
            "stop ros_gui.rviz@so_arm101_urdf",
            $"start {Catalog.Emulator} inmoov_urdf",
            "start ros_gui.rviz@inmoov_urdf",
        }, lucyd.Commands);
    }

    [Fact]
    public async Task ARobotRunningUnderAnotherInstanceName_IsNotStartedTwice()
    {
        using var lucyd = new FakeLucyd();
        lucyd.Run("lucy.emulator@left", "so_arm101_urdf");
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link);
        Assert.True(stack.Board.RobotRow("so_arm101_urdf").On);
        await stack.SwitchAsync(null, "so_arm101_urdf");
        await stack.StartToolAsync("ros_gui.rviz@");
        Assert.Equal(new[] { "start lucy.emulator@left", "start ros_gui.rviz@left" }, lucyd.Commands);
    }

    [Fact]
    public async Task ARobotDeclaredAfterAnotherArgument_StartsWithTheDefaultOfThatArgument()
    {
        using var lucyd = new FakeLucyd();
        lucyd.Declare(Catalog.Emulator,
            new JsonObject { ["name"] = "world", ["choices"] = new JsonArray("cube", "empty"), ["default"] = "empty" },
            FakeLucyd.RobotArg(),
            new JsonObject { ["name"] = "speed", ["default"] = "1" });
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link);
        await stack.SwitchAsync(null, "inmoov_urdf");
        Assert.Equal(new[] { $"start {Catalog.Emulator} empty inmoov_urdf" }, lucyd.Commands);
        Assert.Equal(new RobotChoice(Catalog.Emulator, "inmoov_urdf"), stack.Board.RunningRobot());
    }

    [Fact]
    public async Task Gazebo_IsNeverStarted()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        await Assert.ThrowsAsync<LucydException>(() => new RobotStack(link).SwitchAsync(Catalog.Simulation, "so_arm101_urdf"));
        Assert.Empty(lucyd.Commands);
    }

    [Fact]
    public async Task TheRealRobot_StartsFromItsOwnRowOnly()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link);
        await Assert.ThrowsAsync<LucydException>(() => stack.SwitchAsync(Catalog.Hardware, null));
        Assert.Empty(lucyd.Commands);

        stack.Last = new RobotChoice(Catalog.Hardware, "so_arm101_urdf");
        await stack.SwitchAsync(Catalog.Hardware, null);
        Assert.Equal(new[] { $"start {Catalog.Hardware} so_arm101_urdf" }, lucyd.Commands);

        await stack.StopAsync(_ => true);
        await stack.SwitchAsync(null, "so_arm101_urdf");
        Assert.Equal($"start {Catalog.Emulator} so_arm101_urdf", lucyd.Commands[^1]);
    }

    [Fact]
    public async Task ATool_NeverStartsTheRealRobot()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link) { Last = new RobotChoice(Catalog.Hardware, "so_arm101_urdf") };
        await stack.StartToolAsync("ros_gui.rviz@");
        Assert.Equal($"start {Catalog.Emulator} so_arm101_urdf", lucyd.Commands[0]);
    }

    [Fact]
    public async Task ALostConnection_EndsTheChangeInsteadOfHanging()
    {
        using var lucyd = new FakeLucyd();
        using var link = await LinkTo(lucyd);
        var stack = new RobotStack(link);
        await stack.SwitchAsync(null, "so_arm101_urdf");
        lucyd.HoldsStops = true;
        var change = stack.SwitchAsync(null, "inmoov_urdf");
        Assert.True(await link.WaitAsync(state => state.Find(EmulatedArm)!.IsStopping, Patience));
        lucyd.Drop();
        await Assert.ThrowsAsync<LucydException>(() => change.WaitAsync(Patience));
    }

    [Fact]
    public async Task ALucydOfAnotherProtocol_AsksForAnUpdate()
    {
        using var lucyd = new FakeLucyd { Protocol = 1 };
        var refused = await Assert.ThrowsAsync<ProtocolMismatchException>(() => LinkTo(lucyd));
        Assert.Contains("Run Update", refused.Message);
    }

    [Fact]
    public async Task ALucydOfAnotherWorkspace_IsRefused()
    {
        using var lucyd = new FakeLucyd();
        await Assert.ThrowsAsync<OtherWorkspaceException>(() =>
            DaemonLink.OpenAsync(lucyd.Address, Path.Combine(lucyd.Workspace, "other"), Patience));
    }
}
