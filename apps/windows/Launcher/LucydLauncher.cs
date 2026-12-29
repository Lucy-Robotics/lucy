using System.Collections.ObjectModel;
using System.Windows.Threading;
using Lucy.Core;
using Lucy.Lucyd;
using Lucy.Mvvm;

namespace Lucy.Launcher;

public sealed record LaunchGroup(string Title, IReadOnlyList<LaunchItem> Items);

public sealed class LucydLauncher : ObservableObject
{
    private readonly Dispatcher _ui = Dispatcher.CurrentDispatcher;
    private readonly LucydDaemon _daemon;
    private readonly UnitLogs _logs;
    private readonly RosTools _tools;
    private DaemonLink? _link;
    private RobotStack? _stack;
    private CancellationTokenSource _running = new();
    private Task _starting = Task.CompletedTask;
    private PanelAddress _panel;

    public LucydLauncher(Workspace ws)
    {
        Ws = ws;
        _daemon = new LucydDaemon(ws);
        _logs = new UnitLogs(ws, Sessions);
        _tools = new RosTools(ws, Sessions);
        _tools.Changed += Refresh;
        _panel = PanelAddress.Configured(ws);
    }

    public Workspace Ws { get; }
    public ObservableCollection<Session> Sessions { get; } = new();
    public ObservableCollection<LaunchGroup> Groups { get; } = new();
    public string PanelUrl => _panel.Url;
    public bool IsPanelRunning => _link?.State.Find(Catalog.Panel)?.State == UnitState.Active;
    public bool AnyRunning => _tools.AnyOpen || _link?.State.Units.Values.Any(unit => unit.IsPresent) == true;
    public LaunchItem? Item(string id) => Groups.SelectMany(group => group.Items).FirstOrDefault(item => item.Id == id);
    public int? PortOf(string unit) => _link?.State.Instances.SelectMany(instance => instance.Ports)
        .FirstOrDefault(port => port.Unit.Split('@')[0] == unit)?.Port;

    public event Action<string, bool>? Message;
    public event Action<string>? Failed;

    private bool _isConnected;
    public bool IsConnected { get => _isConnected; private set => Set(ref _isConnected, value); }

    public Task StartAsync()
    {
        _running = new CancellationTokenSource();
        return _starting = StartAsync(_running.Token);
    }

    private async Task StartAsync(CancellationToken ct)
    {
        try
        {
            Use(await LucydDaemon.TryAttachAsync(Ws) ?? await StartDaemonAsync(ct));
            ct.ThrowIfCancellationRequested();
            if (!Ws.DevMode) await AutoStartAsync();
        }
        catch (OperationCanceledException) { }
        catch (Exception ex) { Fail(ex); }
    }

    public async Task StopAsync()
    {
        _running.Cancel();
        await _starting;
        await _tools.CloseAsync(_ => true);
        await _daemon.StopAsync(_link);
        Disconnect();
    }

    public void Kill()
    {
        _running.Cancel();
        foreach (var session in Sessions) session.Kill();
    }

    public void Release()
    {
        _logs.Stop();
        foreach (var session in Sessions) { session.DisposeProcess(); session.Log.Stop(); }
    }

    public Task ToggleAsync(LaunchItem item) => ReportAsync(item.Toggle);

    public Task StopRobotsAsync() => ReportAsync(async () =>
    {
        await _tools.CloseAsync(_ => true);
        if (_link == null || _stack == null) return;
        await _stack.StopAsync(_ => true);
        foreach (var name in new[] { Catalog.PanelSession, Catalog.Panel }) await StopIfPresentAsync(_link, name);
    });

    public bool CanStop(Session session) => _logs.Follows(session) ? session.IsAlive : session != _daemon.Output && session.TreeAlive;

    public Task StopSessionAsync(Session session) => ReportAsync(async () =>
    {
        if (_logs.Follows(session) && _link != null) await _link.StopAsync(session.Id);
        else await session.StopAsync(TimeSpan.FromSeconds(4));
    });

    public bool CanClose(Session session) => !session.IsAlive && !session.TreeAlive;

    public void Close(Session session)
    {
        if (!CanClose(session)) return;
        _logs.Forget(known => known == session);
        Sessions.Remove(session);
        if (session != _daemon.Output) session.Log.Stop();
    }

    private async Task<DaemonLink> StartDaemonAsync(CancellationToken ct)
    {
        ct.ThrowIfCancellationRequested();
        if (!Sessions.Contains(_daemon.Output)) Sessions.Insert(0, _daemon.Output);
        var env = Ws.CreateEnvironment();
        _panel = PanelAddress.Configured(Ws).OnFreePort();
        env["VITE_PORT"] = env["PORT_CONTROL_PANEL"] = _panel.Port.ToString(); // Vite, or the panel of the packages
        OnPropertyChanged(nameof(PanelUrl));
        return await _daemon.StartAsync(env, ct);
    }

    private void Use(DaemonLink link)
    {
        var stack = new RobotStack(link) { Last = LastRobot.Load(Ws.Root) };
        (_link, _stack) = (link, stack);
        link.Changed += () => _ui.BeginInvoke(Refresh);
        stack.PendingChanged += () => _ui.BeginInvoke(Refresh);
        IsConnected = true;
        Refresh();
        _ = WatchAsync(link, _running.Token);
    }

    private async Task WatchAsync(DaemonLink link, CancellationToken ct)
    {
        await link.Closed;
        if (ct.IsCancellationRequested || link != _link) return;
        Disconnect();
        Message?.Invoke("Connection to lucyd lost, reconnecting...", true);
        try
        {
            var next = _daemon.IsOwned ? await _daemon.ReconnectAsync(ct) : await LucydDaemon.TryAttachAsync(Ws);
            Use(next ?? throw new LucydException("lucyd stopped"));
        }
        catch (OperationCanceledException) { }
        catch (Exception ex) { Fail(ex); }
    }

    private void Disconnect()
    {
        _link?.Dispose();
        (_link, _stack) = (null, null);
        _logs.Stop();
        Groups.Clear();
        IsConnected = false;
    }

    private async Task AutoStartAsync()
    {
        if (_link is not { } link || _stack is not { } stack) return;
        await ReportAsync(() => StartPanelAsync(link));
        if (stack.Board.Stacks().Count > 0 || stack.Last is not { } last) return;
        if (LastRobot.WhyNotRestartable(last, stack.Board) is { } reason) Message?.Invoke(reason, true);
        else await ReportAsync(() => stack.SwitchAsync(last.Backend, last.Robot));
    }

    private static async Task StartPanelAsync(DaemonLink link)
    {
        var name = link.State.Find(Catalog.PanelSession) != null ? Catalog.PanelSession : Catalog.Panel;
        if (link.State.Find(name) != null) await link.StartAsync(name);
    }

    private static async Task StopIfPresentAsync(DaemonLink link, string name)
    {
        if (link.State.Find(name) is { IsPresent: true }) await link.StopAsync(name);
    }

    private void Refresh()
    {
        if (_link is not { } link || _stack is not { } stack) return;
        var board = stack.Board;
        RememberRobot(stack, board);
        var groups = LaunchGroups.Build(board, _tools.Installed, ToggleOf);
        if (!LaunchGroups.HaveSameRows(Groups, groups))
        {
            Groups.Clear();
            foreach (var group in groups) Groups.Add(group);
        }
        foreach (var group in Groups)
            foreach (var item in group.Items) Update(item, board);
        var instances = board.Stacks().Select(unit => unit.Instance).ToHashSet();
        _logs.Forget(session => session.Id.Contains('@') && instances.Count > 0
                                && !instances.Contains(session.Id[(session.Id.IndexOf('@') + 1)..])
                                && link.State.Find(session.Id) is not { IsPresent: true });
        _logs.Show(link.State);
        OnPropertyChanged(nameof(AnyRunning));
        OnPropertyChanged(nameof(IsPanelRunning));
    }

    private void Update(LaunchItem item, LaunchBoard board)
    {
        var tool = _tools.Installed.FirstOrDefault(known => known.Id == item.Id);
        item.State = tool != null ? _tools.IsOpen(tool) ? new RowState(true, LaunchStatus.Running) : RowState.Off
            : board.Robots().Contains(item.Id) ? board.RobotRow(item.Id)
            : board.UnitRow(item.Id);
        item.IsDimmed = tool is { NeedsRobot: true } && board.RunningRobot() == null;
        if (item.Id == Catalog.Panel) item.Url = PanelUrl;
    }

    private void RememberRobot(RobotStack stack, LaunchBoard board)
    {
        if (board.RunningRobot() is not { } running || running == stack.Last) return;
        stack.Last = running;
        LastRobot.Save(Ws.Root, running);
    }

    private Func<Task> ToggleOf(LaunchSection section, string id) => () =>
    {
        if (_link is not { } link || _stack is not { } stack) return Task.CompletedTask;
        if (_tools.Installed.FirstOrDefault(known => known.Id == id) is { } tool) return ToggleToolAsync(tool, stack);
        var row = section == LaunchSection.Robot ? stack.Board.RobotRow(id) : stack.Board.UnitRow(id);
        if (row.Status == LaunchStatus.Stopping) throw new LucydException("Still stopping…");
        var isTemplate = link.State.Find(id)?.Template == true;
        return (section, row.On) switch
        {
            (LaunchSection.Backend, false) => ChangeRobotAsync(() => stack.SwitchAsync(id, null)),
            (LaunchSection.Backend, true) => ChangeRobotAsync(() => stack.StopAsync(unit => unit.InstanceOf == id)),
            (LaunchSection.Robot, false) => ChangeRobotAsync(() => stack.SwitchAsync(null, id)),
            (LaunchSection.Robot, true) => ChangeRobotAsync(() => stack.StopAsync(unit => stack.Board.RobotOf(unit) == id)),
            (LaunchSection.Interfaces, false) => StartPanelAsync(link),
            (LaunchSection.Interfaces, true) => StopPanelAsync(link),
            (_, false) when isTemplate => stack.StartToolAsync(id),
            (_, true) when isTemplate => stack.StopToolAsync(id),
            (_, false) => link.StartAsync(id),
            (_, true) => link.StopAsync(id),
        };
    };

    private async Task ChangeRobotAsync(Func<Task> change)
    {
        await _tools.CloseAsync(tool => tool.NeedsRobot);
        await change();
    }

    private static async Task StopPanelAsync(DaemonLink link)
    {
        await StopIfPresentAsync(link, Catalog.PanelSession);
        await StopIfPresentAsync(link, Catalog.Panel);
    }

    private Task ToggleToolAsync(RosTool tool, RobotStack stack)
    {
        if (_tools.IsOpen(tool)) return _tools.CloseAsync(known => known == tool);
        _tools.Open(tool, stack.Board.Stacks().FirstOrDefault(unit => unit.IsLive)?.Instance);
        return Task.CompletedTask;
    }

    private async Task ReportAsync(Func<Task> action)
    {
        try { await action(); }
        catch (Exception ex)
        {
            Log.Warn($"launcher action failed: {ex}");
            Message?.Invoke(ex.Message, true);
        }
    }

    private void Fail(Exception ex)
    {
        Log.Error("lucyd failed", ex);
        Failed?.Invoke(ex.Message);
    }
}
