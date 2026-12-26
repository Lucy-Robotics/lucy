using System.Collections.ObjectModel;
using System.Windows.Threading;
using Lucy.Core;
using Lucy.Lucyd;

namespace Lucy.Launcher;

public sealed class UnitLogs
{
    private readonly Workspace _ws;
    private readonly ObservableCollection<Session> _sessions;
    private readonly Dictionary<Session, UnitLogTail> _tails = new();
    private readonly DispatcherTimer _timer = new(DispatcherPriority.Background) { Interval = TimeSpan.FromMilliseconds(500) };
    private bool _reading;

    public UnitLogs(Workspace ws, ObservableCollection<Session> sessions)
    {
        _ws = ws;
        _sessions = sessions;
        _timer.Tick += async (_, _) => await ReadAsync();
    }

    public bool Follows(Session session) => _tails.ContainsKey(session);

    public void Show(DaemonState state)
    {
        foreach (var session in _tails.Keys) session.IsAlive = state.Find(session.Id) is { IsLive: true };
        foreach (var unit in state.Units.Values.OrderBy(unit => unit.Name, StringComparer.Ordinal))
            if (unit is { IsPresent: true, Kind: UnitKind.Service or UnitKind.Oneshot } && _tails.Keys.All(session => session.Id != unit.Name))
                Add(unit);
        _timer.Start();
    }

    public void Forget(Func<Session, bool> which)
    {
        foreach (var session in _tails.Keys.Where(which).ToList())
        {
            _tails.Remove(session);
            _sessions.Remove(session);
            session.Log.Stop();
        }
    }

    public void Stop()
    {
        _timer.Stop();
        foreach (var session in _tails.Keys) session.IsAlive = false;
    }

    private void Add(Unit unit)
    {
        var session = new Session(unit.Name, unit.Name, ConsoleMode.Captured) { IsAlive = unit.IsLive };
        _tails[session] = new UnitLogTail(Path.Combine(_ws.LucydRunDir, "logs", $"{unit.Name}.log"));
        _sessions.Add(session);
    }

    private async Task ReadAsync()
    {
        if (_reading) return;
        _reading = true;
        try
        {
            var tails = _tails.ToList();
            await Task.Run(() =>
            {
                foreach (var (session, tail) in tails)
                    foreach (var line in tail.ReadNew()) session.Log.Append(line);
            });
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { Log.Warn($"unit log: {ex.Message}"); }
        finally { _reading = false; }
    }
}
