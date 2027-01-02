using System.Text.Json;
using Lucy.Core;

namespace Lucy.Launcher;

public static class LastRobot
{
    private const string FormerMock = "lucy.emulator@";
    private static readonly JsonSerializerOptions Json = new() { PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower, WriteIndented = true };

    private static string FileOf(string workspace) => Path.Combine(workspace, ".lucy", "tui.json");

    public static RobotChoice? Load(string workspace)
    {
        try
        {
            return File.Exists(FileOf(workspace))
                ? JsonSerializer.Deserialize<RobotChoice>(File.ReadAllText(FileOf(workspace)).Replace(FormerMock, Catalog.Mock), Json)
                : null;
        }
        catch (Exception ex) when (ex is IOException or JsonException or UnauthorizedAccessException)
        {
            Log.Warn($"could not read the last robot: {ex.Message}");
            return null;
        }
    }

    public static void Save(string workspace, RobotChoice choice)
    {
        try { File.WriteAllText(FileOf(workspace), JsonSerializer.Serialize(choice, Json) + "\n"); }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            Log.Warn($"could not save the last robot: {ex.Message}");
        }
    }

    public static string? WhyNotRestartable(RobotChoice last, LaunchBoard board)
    {
        if (Catalog.UnsupportedOnWindows(last.Backend) != null)
            return $"{board.RobotLabel(last.Robot)} last ran on {Catalog.UnitLabel(last.Backend)}, which Windows does not start";
        if (board.UnitsOf(LaunchSection.Backend).All(unit => unit.Name != last.Backend))
            return $"{Catalog.UnitLabel(last.Backend)} is no longer installed";
        if (!board.Robots().Contains(last.Robot)) return $"{board.RobotLabel(last.Robot)} is no longer installed";
        return last.Backend == Catalog.Hardware ? $"Select Hardware to start {board.RobotLabel(last.Robot)} again" : null;
    }
}
