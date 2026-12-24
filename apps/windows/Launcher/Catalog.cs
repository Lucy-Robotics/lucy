using Lucy.Lucyd;

namespace Lucy.Launcher;

public enum LaunchSection { Backend, Robot, Interfaces, Tools }

public static class Catalog
{
    public const string Emulator = "lucy.emulator@";
    public const string Simulation = "lucy.simulation@";
    public const string Hardware = "lucy.hardware@";
    public const string Panel = "control_panel.dev";
    public const string PanelSession = "control_panel.session";
    public const string DefaultRobot = "so_arm101_urdf";

    private static readonly (string Id, string Label)[] Units =
    {
        (Emulator, "Emulator"),
        (Simulation, "Gazebo"),
        (Hardware, "Hardware"),
        (Panel, "Control Panel"),
        ("ros_gui.rviz@", "Visualizer (RViz)"),
        ("navigation.nav@", "Navigation"),
        ("oak_camera.camera@", "OAK Camera"),
    };

    private static readonly (string Id, string Label)[] Robots =
    {
        ("inmoov_urdf", "InMoov"),
        ("so_arm101_urdf", "SO-ARM101 12 V"),
        ("so_arm101_7v4_urdf", "SO-ARM101 7.4 V"),
        ("inmoov_i2_urdf", "InMoov i2"),
        ("robocar_urdf", "Robocar"),
    };

    private static readonly (string Id, string Label)[] Stages =
    {
        ("core.api", "Starting the Universal API"),
        ("core.config", "Starting config services"),
        ("core.rsp", "Building robot model"),
        ("control", "Starting controller manager"),
        ("bridge", "Starting bridges"),
        ("controllers", "Activating controllers"),
    };

    public static string Title(LaunchSection section) =>
        section == LaunchSection.Interfaces ? "Control Interfaces" : section.ToString();

    public static string UnitLabel(string unit) => Label(Units, unit) ?? unit.TrimEnd('@');
    public static string RobotLabel(string robot) => Label(Robots, robot) ?? robot;
    public static int UnitRank(string unit) => Rank(Units, unit);
    public static int RobotRank(string robot) => Rank(Robots, robot);

    public static LaunchSection SectionOf(Unit unit) =>
        unit.Name == Panel ? LaunchSection.Interfaces
        : unit.Tags.Contains("robot") ? LaunchSection.Backend
        : LaunchSection.Tools;

    public static string? UnsupportedOnWindows(string unit) => unit switch
    {
        Hardware => "Windows is for visualisation only: drive a real robot from Linux",
        Simulation => "Gazebo is not supported on Windows yet: use the Control Panel 3D view",
        _ => null,
    };

    public static (int Rank, string Label)? Stage(string unit)
    {
        var template = unit.Split('@')[0];
        if (Label(Stages, template) is { } exact) return (Rank(Stages, template), exact);
        var name = template[(template.IndexOf('.') + 1)..];
        if (name.StartsWith("bridge_", StringComparison.Ordinal)) name = "bridge";
        return Label(Stages, name) is { } label ? (Rank(Stages, name), label) : null;
    }

    private static string? Label((string Id, string Label)[] table, string id) =>
        table.FirstOrDefault(entry => entry.Id == id).Label;

    private static int Rank((string Id, string Label)[] table, string id) =>
        Array.FindIndex(table, entry => entry.Id == id) is >= 0 and var rank ? rank : table.Length;
}
