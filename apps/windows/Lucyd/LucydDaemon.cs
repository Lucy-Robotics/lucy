using System.Net;
using System.Net.Sockets;
using Lucy.Core;
using Lucy.Launcher;

namespace Lucy.Lucyd;

public sealed class LucydDaemon
{
    private const int DefaultPort = 7420;
    private const int PortsTried = 50;
    private static readonly TimeSpan AttachPatience = TimeSpan.FromSeconds(3);
    private static readonly TimeSpan BuildPatience = TimeSpan.FromMinutes(15);
    private static readonly TimeSpan ShutdownPatience = TimeSpan.FromSeconds(40);
    private static readonly TimeSpan ExitPatience = TimeSpan.FromSeconds(5);

    private readonly Workspace _ws;
    private IPEndPoint? _address;

    public LucydDaemon(Workspace ws) => _ws = ws;

    public Session Output { get; } = new("lucyd", "lucyd", ConsoleMode.Captured);
    public bool IsOwned => Output.TreeAlive;

    public static async Task<DaemonLink?> TryAttachAsync(Workspace ws)
    {
        try
        {
            return IPEndPoint.TryParse((await File.ReadAllTextAsync(ws.LucydAddressFile)).Trim(), out var address)
                ? await DaemonLink.OpenAsync(address, ws.Root, AttachPatience)
                : null;
        }
        catch (OtherWorkspaceException ex)
        {
            Log.Warn($"stale lucyd address removed: {ex.Message}");
            File.Delete(ws.LucydAddressFile);
            return null;
        }
        catch (Exception ex) when (IsNotAnswering(ex)) { return null; }
    }

    public async Task<DaemonLink> StartAsync(IReadOnlyDictionary<string, string> environment, CancellationToken ct)
    {
        var port = FirstFreePort(DefaultPort);
        _address = new IPEndPoint(IPAddress.Loopback, port);
        var env = new Dictionary<string, string>(environment, StringComparer.OrdinalIgnoreCase)
        {
            ["LUCY_WORKSPACE"] = _ws.Root,
            ["LUCYD_LISTEN"] = _address.ToString(),
            ["LUCYD_WS_LISTEN"] = new IPEndPoint(IPAddress.Loopback, FirstFreePort(port + 1)).ToString(),
        };
        var pixi = Tooling.PixiPath() ?? throw new InvalidOperationException("pixi was not found. Run Update to reinstall it.");
        var spec = new ProcessSpec
        {
            FileName = pixi,
            Arguments = new[] { "run", "-e", _ws.PixiEnvironment, "lucyd" },
            WorkingDirectory = _ws.Root,
            Environment = env,
        };
        Output.DisposeProcess();
        Output.Start(spec, spec.ToString());
        return await ReconnectAsync(ct);
    }

    public async Task<DaemonLink> ReconnectAsync(CancellationToken ct)
    {
        var deadline = DateTime.UtcNow + BuildPatience;
        while (Output.Process is { HasExited: false } && _address != null && DateTime.UtcNow < deadline)
        {
            try { return await DaemonLink.OpenAsync(_address, _ws.Root, AttachPatience); }
            catch (Exception ex) when (IsNotAnswering(ex)) { }
            await Task.Delay(500, ct);
        }
        throw new LucydException("lucyd stopped, see its log tab");
    }

    public async Task StopAsync(DaemonLink? link)
    {
        if (link != null) await ShutDownAsync(link);
        if (Output.Process is not { } process) return;
        if (link != null) await Task.WhenAny(process.Completion, Task.Delay(ExitPatience));
        await Output.StopAsync(ExitPatience);
        Output.DisposeProcess();
    }

    public static async Task StopExistingAsync(Workspace ws)
    {
        using var link = await TryAttachAsync(ws);
        if (link != null) await ShutDownAsync(link);
    }

    private static async Task ShutDownAsync(DaemonLink link)
    {
        try
        {
            await link.ShutdownAsync().WaitAsync(ShutdownPatience);
            await link.Closed.WaitAsync(ExitPatience);
        }
        catch (Exception ex) when (ex is LucydException or TimeoutException) { Log.Warn($"lucyd shutdown: {ex.Message}"); }
    }

    private static bool IsNotAnswering(Exception ex) =>
        ex is IOException or SocketException or OperationCanceledException or TimeoutException or LucydException or UnauthorizedAccessException;

    private static int FirstFreePort(int first) =>
        Enumerable.Range(first, PortsTried).FirstOrDefault(port => !PortResolver.IsPortInUse(port), first);
}
