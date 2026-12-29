using Lucy.Lucyd;

namespace Lucy.Launcher;

public sealed class RobotStack
{
    private static readonly TimeSpan StopPatience = TimeSpan.FromSeconds(60);
    private const string StillStopping = "Still stopping…";

    private readonly DaemonLink _link;
    private readonly SemaphoreSlim _gate = new(1, 1);

    public RobotStack(DaemonLink link) => _link = link;

    public RobotChoice? Last { get; set; }
    public RobotChoice? Pending { get; private set; }
    public event Action? PendingChanged;

    public LaunchBoard Board => new(_link.State, Pending);

    public Task SwitchAsync(string? backend, string? robot) => ExclusivelyAsync(() => SwitchToAsync(backend, robot));

    public Task StopAsync(Func<Unit, bool> which) => ExclusivelyAsync(async () =>
    {
        var stacks = Board.Stacks().Where(which).ToList();
        await StopUnitsAsync(stacks.Concat(ToolsOf(stacks)));
    });

    public Task StartToolAsync(string tool) => ExclusivelyAsync(async () =>
    {
        if (!Board.Stacks().Any(stack => stack.IsLive)) await SwitchToAsync(null, null);
        var stack = Board.Stacks().FirstOrDefault(known => known.IsLive)
                    ?? throw new LucydException("The robot did not start");
        await _link.StartAsync(tool + stack.Instance);
    });

    public Task StopToolAsync(string tool) => ExclusivelyAsync(async () =>
    {
        foreach (var unit in Board.RobotTools().Where(unit => unit.InstanceOf == tool))
            await _link.StopAsync(unit.Name);
    });

    private async Task SwitchToAsync(string? backend, string? robot)
    {
        var board = Board;
        var target = Choose(board, backend, robot);
        var wanted = board.Stacks().FirstOrDefault(stack => stack.InstanceOf == target.Backend && board.RobotOf(stack) == target.Robot);
        var others = board.Stacks().Where(stack => stack != wanted).ToList();
        var tools = ToolsOf(others).ToList();
        string started;
        SetPending(others.Count > 0 ? target : null);
        try
        {
            await StopUnitsAsync(others.Concat(tools));
            started = await StartStackAsync(target, wanted);
        }
        finally { SetPending(null); }
        foreach (var tool in tools.Select(tool => tool.InstanceOf!).Distinct())
            await _link.StartAsync(tool + started[(started.IndexOf('@') + 1)..]);
    }

    private RobotChoice Choose(LaunchBoard board, string? backend, string? robot)
    {
        var robots = board.Robots();
        var current = board.Stacks().FirstOrDefault();
        robot ??= current != null ? board.RobotOf(current) : null;
        robot ??= Last != null && robots.Contains(Last.Robot) ? Last.Robot : null;
        if (robot == null && backend == Catalog.Hardware && robots.Count > 1) throw new LucydException("Select a robot first");
        robot ??= robots.Contains(Catalog.DefaultRobot) ? Catalog.DefaultRobot : robots.FirstOrDefault();
        if (robot == null) throw new LucydException("No robot module is installed");

        var backends = board.UnitsOf(LaunchSection.Backend).Select(unit => unit.Name)
            .Where(name => Catalog.UnsupportedOnWindows(name) == null).ToList();
        // The real robot may move: it only starts from its own row, or stays the backend while it runs.
        var simulated = backends.Where(name => name != Catalog.Hardware).ToList();
        backend ??= board.RunningRobot() is { } running && backends.Contains(running.Backend) ? running.Backend : null;
        backend ??= Last != null && simulated.Contains(Last.Backend) ? Last.Backend : simulated.FirstOrDefault();
        if (backend == null && backends.Contains(Catalog.Hardware)) throw new LucydException("Select Hardware to start the real robot");
        if (backend == null || !backends.Contains(backend)) throw new LucydException("No backend that runs on Windows is installed");
        return new RobotChoice(backend, robot);
    }

    private Task<string> StartStackAsync(RobotChoice target, Unit? running) => running is { IsLive: true }
        ? _link.StartAsync(running.Name)
        : _link.StartAsync(target.Backend, RobotArguments.For(_link.State.Find(target.Backend)!, target.Robot));

    private IEnumerable<Unit> ToolsOf(IReadOnlyCollection<Unit> stacks)
    {
        var instances = stacks.Select(stack => stack.Instance).ToHashSet();
        return Board.RobotTools().Where(tool => instances.Contains(tool.Instance));
    }

    private async Task StopUnitsAsync(IEnumerable<Unit> units)
    {
        var stopped = units.DistinctBy(unit => unit.Name).ToList();
        if (stopped.Count == 0) return;
        await KeepPanelAsync();
        foreach (var unit in stopped) await _link.StopAsync(unit.Name);
        var wasLive = stopped.ToDictionary(unit => unit.Name, unit => unit.IsLive);
        var instances = stopped.Select(unit => unit.Instance).ToHashSet();
        bool IsStillUp(Unit unit) => wasLive.TryGetValue(unit.Name, out var live)
            ? live ? unit.IsLive : unit.IsPresent
            : instances.Contains(unit.Instance) && unit.IsStopping;
        bool AllStopped(DaemonState state) => !state.Units.Values.Any(IsStillUp);
        var deadline = DateTime.UtcNow + StopPatience;
        do
        {
            var left = deadline - DateTime.UtcNow;
            if (left <= TimeSpan.Zero || !await _link.WaitAsync(AllStopped, left))
                throw new LucydException("The robot is still stopping, try again in a moment");
            await _link.RefreshAsync();
        } while (!AllStopped(_link.State));
    }

    private async Task KeepPanelAsync()
    {
        var state = _link.State;
        if (state.Find(Catalog.Panel) is { IsLive: true, IsStopping: false } && state.Find(Catalog.PanelSession) is { IsPresent: false })
            await _link.StartAsync(Catalog.PanelSession);
    }

    private void SetPending(RobotChoice? pending)
    {
        if (Pending == pending) return;
        Pending = pending;
        PendingChanged?.Invoke();
    }

    private async Task ExclusivelyAsync(Func<Task> operation)
    {
        if (!await _gate.WaitAsync(0)) throw new LucydException(StillStopping);
        try { await operation(); }
        finally { _gate.Release(); }
    }
}
