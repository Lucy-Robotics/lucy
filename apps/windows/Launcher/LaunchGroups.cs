using Lucy.Core;

namespace Lucy.Launcher;

public static class LaunchGroups
{
    public static IReadOnlyList<LaunchGroup> Build(LaunchBoard board, IEnumerable<RosTool> tools, Func<LaunchSection, string, Func<Task>> toggle)
    {
        var installed = tools.ToList();
        return Enum.GetValues<LaunchSection>()
            .Select(section => new LaunchGroup(Catalog.Title(section), Rows(section).ToList()))
            .Where(group => group.Items.Count > 0).ToList();

        IEnumerable<LaunchItem> Rows(LaunchSection section)
        {
            var rows = section == LaunchSection.Robot
                ? board.Robots().Select(robot => new LaunchItem(robot, Catalog.RobotLabel(robot), toggle(section, robot)))
                : board.UnitsOf(section).Select(unit => new LaunchItem(unit.Name, Catalog.UnitLabel(unit.Name), toggle(section, unit.Name))
                {
                    UnsupportedReason = Catalog.UnsupportedOnWindows(unit.Name),
                });
            return rows.Concat(installed.Where(tool => tool.Section == section)
                .Select(tool => new LaunchItem(tool.Id, tool.Name, toggle(section, tool.Id))
                {
                    Hint = tool.Mode == ConsoleMode.NewWindow ? "opens in its own window" : "",
                }));
        }
    }

    public static bool HaveSameRows(IEnumerable<LaunchGroup> shown, IEnumerable<LaunchGroup> wanted) =>
        Ids(shown).SequenceEqual(Ids(wanted));

    private static IEnumerable<string> Ids(IEnumerable<LaunchGroup> groups) =>
        groups.SelectMany(group => group.Items.Select(item => $"{group.Title}/{item.Id}"));
}
