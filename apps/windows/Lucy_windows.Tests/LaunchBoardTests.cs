using Lucy.Launcher;
using Lucy.Lucyd;

namespace Lucy.Tests;

public class LaunchBoardTests
{
    private static Unit Template(string name, string tag) => new() { Name = name, Template = true, Tags = new[] { tag }, Args = new[] { new UnitArgument { Name = "robot", ModuleType = "robot" } } };

    private static Unit Running(string name, UnitState state, UnitJob? job = null) =>
        new() { Name = name, InstanceOf = name[..(name.IndexOf('@') + 1)], State = state, Job = job };

    private static LaunchBoard Board(params Unit[] units) => new(DaemonState.Empty.WithModules(new[]
    {
        new Module { Id = "lucy", ModuleType = "core", Units = units.Append(Template(Catalog.Hardware, "robot")).Append(Template(Catalog.Emulator, "robot")).ToArray() },
        new Module { Id = "robocar_urdf", ModuleType = "robot" },
        new Module { Id = "inmoov_urdf", ModuleType = "robot" },
        new Module { Id = "docs", ModuleType = "addon" },
    }));

    [Fact]
    public void RowsFollowTheOrderOfTheTerminalLauncher()
    {
        var board = Board(Template("oak_camera.camera@", "tools"), Template("ros_gui.rviz@", "tools"));
        Assert.Equal(new[] { Catalog.Emulator, Catalog.Hardware }, board.UnitsOf(LaunchSection.Backend).Select(unit => unit.Name));
        Assert.Equal(new[] { "ros_gui.rviz@", "oak_camera.camera@" }, board.UnitsOf(LaunchSection.Tools).Select(unit => unit.Name));
        Assert.Equal(new[] { "inmoov_urdf", "robocar_urdf" }, board.Robots());
    }

    [Theory]
    [InlineData("so_arm101_urdf", "so_arm101")]
    [InlineData("my_robot", "my_robot")]
    public void ARobotWithoutAName_IsNamedAfterItsModule(string module, string label) => Assert.Equal(label, Board().RobotLabel(module));

    [Fact]
    public void UnitsOfModulesNotInstalled_AreHidden()
    {
        var board = Board(Template("ros_gui.rviz@", "tools") with { Unavailable = "needs module `ros_gui`" });
        Assert.Empty(board.UnitsOf(LaunchSection.Tools));
    }

    [Theory]
    [InlineData(UnitState.Active, null, true, LaunchStatus.Running)]
    [InlineData(UnitState.Inactive, UnitJob.Start, true, LaunchStatus.Loading)]
    [InlineData(UnitState.Activating, null, true, LaunchStatus.Loading)]
    [InlineData(UnitState.Active, UnitJob.Stop, false, LaunchStatus.Stopping)]
    [InlineData(UnitState.Deactivating, null, false, LaunchStatus.Stopping)]
    [InlineData(UnitState.Failed, null, true, LaunchStatus.Crashed)]
    [InlineData(UnitState.Inactive, null, false, LaunchStatus.Stopped)]
    public void TheBackendAndItsRobot_ShareTheStateOfTheStack(UnitState state, UnitJob? job, bool on, LaunchStatus status)
    {
        var board = Board(Running("lucy.emulator@inmoov_urdf", state, job));
        Assert.Equal(new RowState(on, status), board.UnitRow(Catalog.Emulator));
        Assert.Equal(new RowState(on, status), board.RobotRow("inmoov_urdf"));
        Assert.Equal(RowState.Off, board.RobotRow("robocar_urdf"));
    }

    [Fact]
    public void ALoadingBackend_NamesTheStageItWaitsFor()
    {
        var board = Board(
            Running("lucy.emulator@inmoov_urdf", UnitState.Activating),
            Running("core.api@inmoov_urdf", UnitState.Active),
            Running("core.rsp@inmoov_urdf", UnitState.Activating),
            Running("emulator.controllers@inmoov_urdf", UnitState.Inactive, UnitJob.Start));
        Assert.Equal("2/3 Building robot model...", board.UnitRow(Catalog.Emulator).Stage);
    }
}
