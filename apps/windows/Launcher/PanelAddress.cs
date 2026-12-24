using Lucy.Core;

namespace Lucy.Launcher;

public sealed record PanelAddress(int Port, string Scheme)
{
    public string Url => $"{Scheme}://localhost:{Port}";

    public static PanelAddress Configured(Workspace ws, IDictionary<string, string> env) => From(PortResolver.Resolve(ws, env, _ => false));

    public static PanelAddress Free(Workspace ws, IDictionary<string, string> env) => From(PortResolver.Resolve(ws, env));

    private static PanelAddress From(PortResolver.Result ports) => new(ports.HostPort, ports.Scheme);
}
