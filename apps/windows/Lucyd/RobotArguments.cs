namespace Lucy.Lucyd;

public static class RobotArguments
{
    public static IReadOnlyList<string> For(Unit template, string robot)
    {
        var count = template.Args.ToList().FindLastIndex(arg => arg.ModuleType != null) + 1;
        return template.Args.Take(count).Select(arg => arg.ModuleType != null ? robot : arg.Default ?? "").ToList();
    }

    public static int PositionIn(Unit template) =>
        Math.Max(template.Args.ToList().FindIndex(arg => arg.ModuleType != null), 0);
}
