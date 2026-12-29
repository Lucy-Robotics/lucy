using System.Collections.ObjectModel;
using Lucy.Core;
using Lucy.Mvvm;

namespace Lucy.Launcher;

public sealed record TaskStep(string File, string[] Arguments, IReadOnlyDictionary<string, string>? Environment = null);

public sealed class TaskRunner : ObservableObject
{
    private static readonly TimeSpan StopGrace = TimeSpan.FromSeconds(4);

    private readonly Workspace _ws;
    private readonly ObservableCollection<Session> _sessions;
    private Session? _current;

    public TaskRunner(Workspace ws, ObservableCollection<Session> sessions)
    {
        _ws = ws;
        _sessions = sessions;
    }

    private bool _isBusy;
    public bool IsBusy { get => _isBusy; private set => Set(ref _isBusy, value); }

    public event Action<Session>? Started;

    public async Task<bool> RunAsync(string id, string title, IEnumerable<TaskStep> steps)
    {
        if (IsBusy) return false;
        IsBusy = true;
        var session = _sessions.FirstOrDefault(known => known.Id == id);
        if (session == null) _sessions.Add(session = new Session(id, title, ConsoleMode.Captured));
        _current = session;
        Started?.Invoke(session);
        try
        {
            foreach (var step in steps)
                if (!await RunAsync(session, title, step)) return false;
            session.Log.AppendTimestamped($"{title} complete.");
            return true;
        }
        catch (Exception ex)
        {
            session.Log.AppendTimestamped($"{title} failed: {ex.Message}");
            Log.Error($"{title} failed", ex);
            return false;
        }
        finally
        {
            session.DisposeProcess();
            _current = null;
            IsBusy = false;
        }
    }

    public Task StopAsync() => _current?.StopAsync(StopGrace) ?? Task.CompletedTask;

    private async Task<bool> RunAsync(Session session, string title, TaskStep step)
    {
        var environment = _ws.CreateEnvironment(step.Environment?.ToDictionary(entry => entry.Key, entry => entry.Value));
        var spec = new ProcessSpec { FileName = step.File, Arguments = step.Arguments, WorkingDirectory = _ws.Root, Environment = environment };
        session.DisposeProcess();
        session.Start(spec, spec.ToString());
        var code = await session.Process!.Completion;
        if (session.StopRequested) return false;
        if (code != 0) session.Log.AppendTimestamped($"{title} failed (exit code {code}).");
        return code == 0;
    }
}
