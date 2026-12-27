using System.Collections.Concurrent;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace Lucy.Tests;

internal sealed class FakeLucyd : IDisposable
{
    private readonly TcpListener _listener = new(IPAddress.Loopback, 0);
    private readonly SortedDictionary<string, JsonObject> _units = new(StringComparer.Ordinal);
    private readonly Dictionary<string, string[]> _instances = new();
    private readonly ConcurrentQueue<string> _commands = new();
    private StreamWriter? _writer;

    public FakeLucyd()
    {
        foreach (var backend in new[] { "lucy.emulator@", "lucy.hardware@", "lucy.simulation@" }) Add(backend, "robot", robotArg: true);
        Add("ros_gui.rviz@", "tools", robotArg: true);
        Add("control_panel.dev", "tools");
        Add("control_panel.session", null);
        _listener.Start();
        _ = Task.Run(ServeAsync);
    }

    public string Workspace { get; init; } = Path.GetTempPath();
    public int Protocol { get; init; } = 2;
    public bool HoldsStops { get; set; }
    public IPEndPoint Address => (IPEndPoint)_listener.LocalEndpoint;
    public IReadOnlyList<string> Commands => _commands.ToArray();

    public void Set(string unit, string state, string? job = null)
    {
        lock (_units)
        {
            var isNew = !_units.ContainsKey(unit);
            if (isNew) AddInstance(unit);
            _units[unit]["state"] = state;
            if (job == null) _units[unit].Remove("job"); else _units[unit]["job"] = job;
            Send(new JsonObject { ["type"] = "event", ["event"] = "state", ["unit"] = unit, ["state"] = state, ["job"] = job });
        }
    }

    public void Run(string unit, params string[] args)
    {
        lock (_units)
        {
            _instances[InstanceIn(unit)] = args;
            Set(unit, "active");
        }
    }

    public void Declare(string template, params JsonObject[] args)
    {
        lock (_units) _units[template]["args"] = new JsonArray(args);
    }

    public static JsonObject RobotArg() => new() { ["name"] = "robot", ["module_type"] = "robot" };

    public void Drop() => _writer?.Dispose();

    private void Add(string name, string? tag, bool robotArg = false)
    {
        var unit = new JsonObject { ["name"] = name, ["module"] = "m", ["kind"] = "target", ["state"] = "inactive", ["template"] = name.EndsWith('@') };
        if (tag != null) unit["tags"] = new JsonArray(tag);
        if (robotArg) unit["args"] = new JsonArray(RobotArg());
        _units[name] = unit;
    }

    private void AddInstance(string unit)
    {
        Add(unit, null);
        _units[unit]["template"] = false;
        _units[unit]["instance_of"] = unit[..(unit.IndexOf('@') + 1)];
        _instances.TryAdd(InstanceIn(unit), Array.Empty<string>());
    }

    private static string InstanceIn(string unit) => unit[(unit.IndexOf('@') + 1)..];

    private string Start(string unit, string[] args)
    {
        if (unit.EndsWith('@')) unit += args[RobotPositionIn(unit)];
        if (!unit.Contains('@')) Set(unit, "active");
        else Run(unit, args.Length > 0 ? args : _instances.GetValueOrDefault(InstanceIn(unit)) ?? new[] { InstanceIn(unit) });
        return unit;
    }

    private int RobotPositionIn(string template) =>
        _units[template]["args"]!.AsArray().TakeWhile(arg => arg!["module_type"] == null).Count();

    private async Task ServeAsync()
    {
        using var client = await _listener.AcceptTcpClientAsync();
        using var reader = new StreamReader(client.GetStream(), Encoding.UTF8);
        _writer = new StreamWriter(client.GetStream(), new UTF8Encoding(false)) { NewLine = "\n", AutoFlush = true };
        try
        {
            while (await reader.ReadLineAsync() is { } line) Answer(JsonDocument.Parse(line).RootElement);
        }
        catch (Exception ex) when (ex is IOException or ObjectDisposedException) { }
    }

    private void Answer(JsonElement request)
    {
        var command = request.GetProperty("cmd").GetString()!;
        var unit = request.TryGetProperty("unit", out var named) ? named.GetString()! : "";
        var args = request.TryGetProperty("args", out var given) ? given.Deserialize<string[]>()! : Array.Empty<string>();
        if (command is "start" or "stop" or "shutdown") _commands.Enqueue($"{command} {unit} {string.Join(' ', args)}".Trim());
        lock (_units)
        {
            var reply = new JsonObject { ["kind"] = "done" };
            switch (command)
            {
                case "hello":
                    reply = new JsonObject { ["kind"] = "hello", ["daemon_version"] = "1", ["proto"] = Protocol, ["workspace"] = Workspace, ["phase"] = "running" };
                    break;
                case "list":
                    reply = new JsonObject { ["kind"] = "modules", ["modules"] = Modules() };
                    break;
                case "instances":
                    reply = new JsonObject { ["kind"] = "instances", ["instances"] = Instances() };
                    break;
                case "start":
                    reply = new JsonObject { ["kind"] = "started", ["unit"] = Start(unit, args) };
                    break;
                case "stop":
                    if (HoldsStops) Set(unit, "active", "stop"); else Set(unit, "inactive");
                    break;
            }
            Send(new JsonObject { ["type"] = "response", ["id"] = request.GetProperty("id").GetInt64(), ["reply"] = reply });
        }
        if (command == "shutdown") Drop();
    }

    private JsonArray Modules()
    {
        var modules = new JsonArray(new JsonObject
        {
            ["id"] = "m", ["module_type"] = "core", ["path"] = "m",
            ["units"] = new JsonArray(_units.Values.Select(unit => unit.DeepClone()).ToArray()),
        });
        foreach (var robot in new[] { "inmoov_urdf", "so_arm101_urdf" })
        {
            var module = new JsonObject { ["id"] = robot, ["module_type"] = "robot", ["path"] = robot, ["units"] = new JsonArray() };
            if (robot == "so_arm101_urdf") module["name"] = "SO-ARM101";
            modules.Add(module);
        }
        return modules;
    }

    private JsonArray Instances() => new(_instances
        .Select(entry => (JsonNode)new JsonObject { ["instance"] = entry.Key, ["args"] = JsonSerializer.SerializeToNode(entry.Value) }).ToArray());

    private void Send(JsonObject message) => _writer?.WriteLine(message.ToJsonString());

    public void Dispose()
    {
        _writer?.Dispose();
        _listener.Stop();
    }
}
