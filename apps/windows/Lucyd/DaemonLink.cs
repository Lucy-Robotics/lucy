using System.Net;

namespace Lucy.Lucyd;

public sealed class DaemonLink : IDisposable
{
    private readonly LucydClient _client;
    private readonly object _gate = new();
    private volatile DaemonState _state = DaemonState.Empty;
    private bool _refreshing;
    private bool _refreshAgain;

    private DaemonLink(LucydClient client)
    {
        _client = client;
        client.ModulesListed += modules => Update(state => state.WithModules(modules));
        client.InstancesListed += instances => Update(state => state with { Instances = instances });
        client.UnitChanged += Receive;
        client.Reloaded += RefreshSoon;
    }

    public DaemonState State => _state;
    public Task Closed => _client.Closed;
    public event Action? Changed;

    public static async Task<DaemonLink> OpenAsync(IPEndPoint address, string workspace, TimeSpan patience)
    {
        using var timeout = new CancellationTokenSource(patience);
        var client = await LucydClient.ConnectAsync(address, timeout.Token).ConfigureAwait(false);
        try
        {
            var link = new DaemonLink(client);
            client.Listen();
            var served = await client.HelloAsync().WaitAsync(timeout.Token).ConfigureAwait(false);
            if (!WorkspacePath.AreSame(served, workspace)) throw new OtherWorkspaceException(served);
            await client.SubscribeAsync().ConfigureAwait(false);
            await link.RefreshAsync().ConfigureAwait(false);
            return link;
        }
        catch { client.Dispose(); throw; }
    }

    public async Task<string> StartAsync(string unit, IReadOnlyList<string>? args = null)
    {
        var started = await _client.StartAsync(unit, args ?? Array.Empty<string>()).ConfigureAwait(false);
        await RefreshAsync().ConfigureAwait(false);
        return started;
    }

    public async Task StopAsync(string unit)
    {
        await _client.StopAsync(unit).ConfigureAwait(false);
        await RefreshAsync().ConfigureAwait(false);
    }

    public Task ShutdownAsync() => _client.ShutdownAsync();

    public Task RefreshAsync() => Task.WhenAll(_client.InstancesAsync(), _client.ListAsync());

    public async Task<bool> WaitAsync(Func<DaemonState, bool> reached, TimeSpan patience)
    {
        var done = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        void Check() { if (reached(State)) done.TrySetResult(); }
        Changed += Check;
        try
        {
            Check();
            var first = await Task.WhenAny(done.Task, Closed, Task.Delay(patience)).ConfigureAwait(false);
            if (first == Closed) throw new LucydException("the connection to lucyd was lost");
            return done.Task.IsCompleted;
        }
        finally { Changed -= Check; }
    }

    private void Receive(UnitChange change)
    {
        if (State.With(change) is { } known) Update(_ => known);
        else RefreshSoon();
    }

    private void Update(Func<DaemonState, DaemonState> change)
    {
        _state = change(_state);
        Changed?.Invoke();
    }

    private void RefreshSoon()
    {
        lock (_gate)
        {
            _refreshAgain = true;
            if (_refreshing) return;
            _refreshing = true;
        }
        _ = Task.Run(RefreshUntilCurrentAsync);
    }

    private async Task RefreshUntilCurrentAsync()
    {
        while (true)
        {
            lock (_gate)
            {
                if (!_refreshAgain) { _refreshing = false; return; }
                _refreshAgain = false;
            }
            try { await RefreshAsync().ConfigureAwait(false); }
            catch (LucydException ex) { Core.Log.Warn($"lucyd refresh failed: {ex.Message}"); }
        }
    }

    public void Dispose() => _client.Dispose();
}
