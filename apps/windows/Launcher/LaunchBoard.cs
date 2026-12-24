using Lucy.Lucyd;

namespace Lucy.Launcher;

public enum LaunchStatus { Stopped, Loading, Running, Stopping, Crashed }

public sealed record RobotChoice(string Backend, string Robot);

public sealed record RowState(bool On, LaunchStatus Status, string Stage = "")
{
    public static readonly RowState Off = new(false, LaunchStatus.Stopped);
}

public sealed record LaunchBoard(DaemonState State, RobotChoice? Pending = null)
{
    public IReadOnlyList<Unit> UnitsOf(LaunchSection section) => State.Units.Values
        .Where(unit => unit.InstanceOf == null && unit.Unavailable == null && unit.Tags.Count > 0)
        .Where(unit => Catalog.SectionOf(unit) == section)
        .OrderBy(unit => Catalog.UnitRank(unit.Name)).ThenBy(unit => unit.Name, StringComparer.Ordinal)
        .ToList();

    public IReadOnlyList<string> Robots()
    {
        var types = State.Units.Values
            .Where(unit => unit.Template && unit.Tags.Count > 0 && unit.ArgModuleType != null)
            .Select(unit => unit.ArgModuleType!).ToHashSet();
        return State.Modules.Where(module => types.Contains(module.ModuleType)).Select(module => module.Id)
            .OrderBy(RobotLabel, StringComparer.Ordinal).ToList();
    }

    public string RobotLabel(string robot) =>
        State.Modules.FirstOrDefault(module => module.Id == robot)?.Name ?? Catalog.RobotLabel(robot);

    public IReadOnlyList<Unit> Stacks() => UnitsOf(LaunchSection.Backend)
        .SelectMany(State.InstancesOf).Where(unit => unit.IsPresent)
        .OrderByDescending(unit => unit.IsLive).ToList();

    public IReadOnlyList<Unit> RobotTools() => UnitsOf(LaunchSection.Tools)
        .Where(tool => tool.Template).SelectMany(State.InstancesOf).Where(unit => unit.IsPresent).ToList();

    public string RobotOf(Unit stack) => State.RobotOf(stack.Instance ?? "");

    public RobotChoice? RunningRobot() => Stacks().FirstOrDefault(stack => stack.IsLive) is { } stack
        ? new RobotChoice(stack.InstanceOf!, RobotOf(stack))
        : null;

    public RowState UnitRow(string name)
    {
        if (Pending != null && Pending.Backend == name) return new RowState(true, LaunchStatus.Stopping);
        if (State.Find(name) is not { } unit) return RowState.Off;
        var present = unit.Template ? State.InstancesOf(unit).Where(known => known.IsPresent) : new[] { unit };
        return RowOf(present.OrderByDescending(known => known.IsLive).FirstOrDefault());
    }

    public RowState RobotRow(string robot)
    {
        if (Pending != null && Pending.Robot == robot) return new RowState(true, LaunchStatus.Stopping);
        return RowOf(Stacks().FirstOrDefault(stack => RobotOf(stack) == robot)) with { Stage = "" };
    }

    private RowState RowOf(Unit? unit)
    {
        if (unit is not { IsPresent: true }) return RowState.Off;
        if (unit.IsStopping) return new RowState(false, LaunchStatus.Stopping);
        if (unit.IsLoading) return new RowState(true, LaunchStatus.Loading, StageOf(unit));
        return new RowState(true, unit.State == UnitState.Failed ? LaunchStatus.Crashed : LaunchStatus.Running);
    }

    private string StageOf(Unit stack)
    {
        if (stack.Instance is not { } instance) return "";
        var stages = State.Units.Values
            .Where(unit => unit.Instance == instance && unit.IsPresent)
            .Select(unit => (Stage: Catalog.Stage(unit.Name), unit.IsLoading))
            .Where(entry => entry.Stage != null)
            .OrderBy(entry => entry.Stage!.Value.Rank)
            .ToList();
        var waiting = stages.FindIndex(entry => entry.IsLoading);
        return waiting < 0 ? "" : $"{waiting + 1}/{stages.Count} {stages[waiting].Stage!.Value.Label}...";
    }
}
