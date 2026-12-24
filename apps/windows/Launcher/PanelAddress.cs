using Lucy.Core;

namespace Lucy.Launcher;

public sealed record PanelAddress(int Port, string Scheme)
{
    private const int DefaultPort = 4004;

    public string Url => $"{Scheme}://localhost:{Port}";

    public static PanelAddress Configured(Workspace ws)
    {
        var panel = DotEnv.Read(Path.Combine(ws.ControlPanelDir, ".env"));
        var port = panel.TryGetValue("VITE_PORT", out var value) && int.TryParse(value, out var configured) ? configured : DefaultPort;
        var isHttps = panel.TryGetValue("VITE_HTTPS", out var https) && https.Equals("true", StringComparison.OrdinalIgnoreCase);
        return new PanelAddress(port, isHttps ? "https" : "http");
    }

    public PanelAddress OnFreePort(Func<int, bool>? inUse = null) => this with { Port = LocalPorts.FirstFree(Port, inUse) };
}
