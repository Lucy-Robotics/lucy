using System.Collections.Immutable;

namespace Lucy.Lucyd;

public sealed record DaemonState(
    IReadOnlyList<Module> Modules,
    ImmutableDictionary<string, Unit> Units,
    IReadOnlyList<RunningInstance> Instances)
{
    public static readonly DaemonState Empty = new(
        Array.Empty<Module>(), ImmutableDictionary<string, Unit>.Empty, Array.Empty<RunningInstance>());

    public DaemonState WithModules(IReadOnlyList<Module> modules) => this with
    {
        Modules = modules,
        Units = modules.SelectMany(module => module.Units).ToImmutableDictionary(unit => unit.Name),
    };

    public DaemonState? With(UnitChange change) => Find(change.Unit) is { } unit
        ? this with { Units = Units.SetItem(unit.Name, unit with { State = change.State, Job = change.Job }) }
        : null;

    public Unit? Find(string name) => Units.GetValueOrDefault(name);

    public IEnumerable<Unit> InstancesOf(Unit template) => Units.Values
        .Where(unit => unit.InstanceOf == template.Name)
        .OrderBy(unit => unit.Name, StringComparer.Ordinal);

    public string RobotOf(string instance) =>
        Instances.FirstOrDefault(known => known.Instance == instance)?.Arg ?? instance;
}
