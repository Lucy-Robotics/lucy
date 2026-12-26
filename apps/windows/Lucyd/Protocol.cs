using System.Text.Json;
using System.Text.Json.Serialization;

namespace Lucy.Lucyd;

public enum UnitState { Inactive, Activating, Active, Deactivating, Failed }

public enum UnitJob { Start, Stop, Restart }

public enum UnitKind { Service, Oneshot, Target, Timer }

public sealed record Unit
{
    public required string Name { get; init; }
    public UnitKind Kind { get; init; }
    public UnitState State { get; init; }
    public bool Template { get; init; }
    public string? InstanceOf { get; init; }
    public UnitJob? Job { get; init; }
    public string? Unavailable { get; init; }
    public IReadOnlyList<string> Tags { get; init; } = Array.Empty<string>();
    public IReadOnlyList<UnitArgument> Args { get; init; } = Array.Empty<UnitArgument>();

    public string? Instance => Name.IndexOf('@') is >= 0 and var at ? Name[(at + 1)..] : null;
    public bool IsPresent => Job != null || State != UnitState.Inactive;
    public bool IsLive => Job != null || State is not (UnitState.Inactive or UnitState.Failed);
    public bool IsStopping => Job == UnitJob.Stop || State == UnitState.Deactivating;
    public bool IsLoading => !IsStopping && (Job != null || State == UnitState.Activating);
}

public sealed record UnitArgument
{
    public required string Name { get; init; }
    public string? ModuleType { get; init; }
    public string? Default { get; init; }
}

public sealed record Module
{
    public required string Id { get; init; }
    public string? Name { get; init; }
    public required string ModuleType { get; init; }
    public IReadOnlyList<Unit> Units { get; init; } = Array.Empty<Unit>();
}

public sealed record InstancePort(string Unit, int Port);

public sealed record RunningInstance
{
    public required string Instance { get; init; }
    public IReadOnlyList<string> Args { get; init; } = Array.Empty<string>();
    public IReadOnlyList<InstancePort> Ports { get; init; } = Array.Empty<InstancePort>();
}

public sealed record UnitChange(string Unit, UnitState State, UnitJob? Job, string? Reason);

public sealed class LucydException : Exception
{
    public LucydException(string message) : base(message) { }
}

public sealed class ProtocolMismatchException : Exception
{
    public ProtocolMismatchException(int daemon, int client)
        : base($"lucyd speaks protocol {daemon}, Lucy.exe speaks {client}. Run Update.") { }
}

internal static class Wire
{
    public const int ProtocolVersion = 2;

    public static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
        Converters = { new JsonStringEnumConverter(JsonNamingPolicy.SnakeCaseLower) },
    };
}
