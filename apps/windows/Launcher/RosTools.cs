using System.Collections.ObjectModel;
using Lucy.Core;

namespace Lucy.Launcher;

public sealed record RosTool(string Id, string Name, LaunchSection Section, string? Module, bool NeedsRobot, ConsoleMode Mode, params string[] Command);

public sealed class RosTools
{
    private static readonly TimeSpan CloseGrace = TimeSpan.FromSeconds(4);

    private static readonly RosTool[] All =
    {
        new("lucy_cli", "Lucy CLI", LaunchSection.Interfaces, "cli", true, ConsoleMode.NewWindow, "ros2", "run", "lucy_cli", "tui"),
        new("console", "Open Console", LaunchSection.Tools, null, false, ConsoleMode.NewWindow),
        new("rqt", "rqt GUI", LaunchSection.Tools, "ros_gui", true, ConsoleMode.Captured, "rqt"),
    };

    private readonly Workspace _ws;
    private readonly ObservableCollection<Session> _sessions;

    public RosTools(Workspace ws, ObservableCollection<Session> sessions)
    {
        _ws = ws;
        _sessions = sessions;
    }

    public event Action? Changed;

    public IEnumerable<RosTool> Installed => All.Where(tool => tool.Module == null || _ws.HasModule(tool.Module));

    public bool IsOpen(RosTool tool) => SessionOf(tool) is { TreeAlive: true };

    public bool AnyOpen => All.Any(IsOpen);

    public void Open(RosTool tool, string? instance)
    {
        if (tool.NeedsRobot && instance == null) throw new InvalidOperationException($"Start a robot before {tool.Name}");
        var pixi = Tooling.PixiPath() ?? throw new InvalidOperationException("pixi was not found. Run Update to reinstall it.");
        var session = SessionOf(tool);
        if (session == null)
        {
            session = new Session(tool.Id, tool.Name, tool.Mode);
            session.Exited += (_, _) => Changed?.Invoke();
            _sessions.Add(session);
        }
        session.DisposeProcess();
        var spec = new ProcessSpec
        {
            FileName = pixi,
            Arguments = Arguments(tool, _ws.PixiEnvironment),
            WorkingDirectory = _ws.Root,
            Environment = _ws.CreateEnvironment(instance == null ? null : RobotEnvironment(_ws, instance)),
            Mode = tool.Mode,
            Title = $"Lucy: {tool.Name}",
        };
        session.Start(spec, spec.ToString());
        Changed?.Invoke();
    }

    public async Task CloseAsync(Func<RosTool, bool> which)
    {
        await Task.WhenAll(All.Where(which).Select(SessionOf).OfType<Session>().Select(CloseAsync));
        Changed?.Invoke();
    }

    internal static string[] Arguments(RosTool tool, string environment) => tool.Command.Length == 0
        ? new[] { "shell", "-e", environment }
        : new[] { "run", "-e", environment, "--" }.Concat(tool.Command).ToArray();

    internal static Dictionary<string, string> RobotEnvironment(Workspace ws, string instance) => new()
    {
        ["RMW_IMPLEMENTATION"] = "rmw_zenoh_cpp",
        ["ZENOH_SESSION_CONFIG_URI"] = Path.Combine(ws.LucydRunDir, instance, "zenoh_client.json"),
    };

    private static async Task CloseAsync(Session session)
    {
        await session.StopAsync(CloseGrace);
        session.DisposeProcess();
    }

    private Session? SessionOf(RosTool tool) => _sessions.FirstOrDefault(session => session.Id == tool.Id);
}
