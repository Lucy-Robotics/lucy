namespace Lucy.Core;

public sealed class SingleInstance : IDisposable
{
    private readonly Mutex _mutex;
    private readonly EventWaitHandle _reopen;
    private RegisteredWaitHandle? _waiting;

    public SingleInstance(string name = "Lucy.Windows")
    {
        _mutex = new Mutex(true, $@"Local\{name}.SingleInstance", out var first);
        _reopen = new EventWaitHandle(false, EventResetMode.AutoReset, $@"Local\{name}.Reopen");
        IsFirst = first;
    }

    public bool IsFirst { get; }

    public void ReopenFirst()
    {
        Native.AllowSetForegroundWindow(Native.ASFW_ANY);
        _reopen.Set();
    }

    public void OnReopen(Action reopen) =>
        _waiting = ThreadPool.RegisterWaitForSingleObject(_reopen, (_, _) => reopen(), null, Timeout.Infinite, executeOnlyOnce: false);

    public void Dispose()
    {
        _waiting?.Unregister(null);
        _reopen.Dispose();
        _mutex.Dispose();
    }
}
