using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace Lucy.Lucyd;

public sealed class LucydClient : IDisposable
{
    private readonly TcpClient _tcp;
    private readonly StreamWriter _writer;
    private readonly SemaphoreSlim _writing = new(1, 1);
    private readonly ConcurrentDictionary<long, TaskCompletionSource<JsonElement>> _pending = new();
    private readonly TaskCompletionSource _closed = new(TaskCreationOptions.RunContinuationsAsynchronously);
    private long _lastId;

    private LucydClient(TcpClient tcp)
    {
        _tcp = tcp;
        _writer = new StreamWriter(tcp.GetStream(), new UTF8Encoding(false)) { NewLine = "\n", AutoFlush = true };
    }

    public event Action<IReadOnlyList<Module>>? ModulesListed;
    public event Action<IReadOnlyList<RunningInstance>>? InstancesListed;
    public event Action<UnitChange>? UnitChanged;
    public event Action? Reloaded;

    public Task Closed => _closed.Task;

    public static async Task<LucydClient> ConnectAsync(IPEndPoint address, CancellationToken ct)
    {
        var tcp = new TcpClient(address.AddressFamily) { NoDelay = true };
        try { await tcp.ConnectAsync(address, ct).ConfigureAwait(false); }
        catch { tcp.Dispose(); throw; }
        return new LucydClient(tcp);
    }

    public void Listen() => _ = Task.Run(ReadAsync);

    public async Task<string> HelloAsync()
    {
        var reply = await RequestAsync(new { cmd = "hello", proto = Wire.ProtocolVersion }).ConfigureAwait(false);
        var version = reply.GetProperty("proto").GetInt32();
        if (version != Wire.ProtocolVersion) throw new ProtocolMismatchException(version, Wire.ProtocolVersion);
        return reply.GetProperty("workspace").GetString() ?? "";
    }

    public Task SubscribeAsync() => RequestAsync(new { cmd = "subscribe" });
    public Task ListAsync() => RequestAsync(new { cmd = "list" });
    public Task InstancesAsync() => RequestAsync(new { cmd = "instances" });

    public async Task<string> StartAsync(string unit, IReadOnlyList<string> args)
    {
        var reply = await RequestAsync(new { cmd = "start", unit, args }).ConfigureAwait(false);
        return reply.GetProperty("unit").GetString()!;
    }

    public Task StopAsync(string unit) => RequestAsync(new { cmd = "stop", unit });
    public Task ShutdownAsync() => RequestAsync(new { cmd = "shutdown" });

    private async Task<JsonElement> RequestAsync<T>(T command)
    {
        var id = Interlocked.Increment(ref _lastId);
        var request = JsonSerializer.SerializeToNode(command, Wire.Json)!.AsObject();
        request["id"] = id;
        var answer = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);
        _pending[id] = answer;
        if (Closed.IsCompleted) FailPending();
        await _writing.WaitAsync().ConfigureAwait(false);
        try { await _writer.WriteLineAsync(request.ToJsonString()).ConfigureAwait(false); }
        catch (Exception ex) when (ex is IOException or ObjectDisposedException)
        {
            _pending.TryRemove(id, out _);
            throw new LucydException("the connection to lucyd was lost");
        }
        finally { _writing.Release(); }
        return await answer.Task.ConfigureAwait(false);
    }

    private async Task ReadAsync()
    {
        try
        {
            using var reader = new StreamReader(_tcp.GetStream(), Encoding.UTF8);
            while (await reader.ReadLineAsync().ConfigureAwait(false) is { } line)
                if (line.Length > 0) Receive(line);
        }
        catch (Exception ex) when (ex is IOException or ObjectDisposedException) { }
        catch (Exception ex) { Core.Log.Error("unreadable message from lucyd", ex); }
        finally
        {
            _tcp.Dispose();
            _closed.TrySetResult();
            FailPending();
        }
    }

    private void Receive(string line)
    {
        using var document = JsonDocument.Parse(line);
        var message = document.RootElement;
        if (message.GetProperty("type").GetString() == "event") ReceiveEvent(message);
        else ReceiveResponse(message);
    }

    private void ReceiveEvent(JsonElement message)
    {
        switch (message.GetProperty("event").GetString())
        {
            case "state": UnitChanged?.Invoke(message.Deserialize<UnitChange>(Wire.Json)!); break;
            case "reloaded": Reloaded?.Invoke(); break;
        }
    }

    private void ReceiveResponse(JsonElement message)
    {
        _pending.TryRemove(message.GetProperty("id").GetInt64(), out var answer);
        if (message.TryGetProperty("error", out var error))
        {
            answer?.TrySetException(new LucydException(error.GetString() ?? "lucyd refused the command"));
            return;
        }
        var reply = message.GetProperty("reply").Clone();
        switch (reply.GetProperty("kind").GetString())
        {
            case "modules": ModulesListed?.Invoke(reply.GetProperty("modules").Deserialize<Module[]>(Wire.Json)!); break;
            case "instances": InstancesListed?.Invoke(reply.GetProperty("instances").Deserialize<RunningInstance[]>(Wire.Json)!); break;
        }
        answer?.TrySetResult(reply);
    }

    private void FailPending()
    {
        foreach (var id in _pending.Keys)
            if (_pending.TryRemove(id, out var answer))
                answer.TrySetException(new LucydException("the connection to lucyd was lost"));
    }

    public void Dispose() => _tcp.Dispose();
}
