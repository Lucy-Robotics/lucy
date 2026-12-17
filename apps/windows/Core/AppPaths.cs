namespace Lucy.Core;

public static class AppPaths
{
    public const string AppName = "Lucy";
    public const string DefaultWorkspace = @"C:\Lucy";
    public const string RepoWebUrl = "https://github.com/Lucy-Robotics/lucy";
    public const string RepoUrl = RepoWebUrl + ".git";
    public const string RepoUrlSsh = "git@github.com:Lucy-Robotics/lucy.git";
    public const string DefaultBranch = "master";
    public const string WebsiteUrl = "https://lucy-robotics.com";

    public static string DataDir { get; } = Path.Combine(ShellEnv.LocalAppData, AppName);
    public static string SettingsFile => Path.Combine(DataDir, "settings.json");
    public static string LegacyExeDir => Path.Combine(ShellEnv.LocalAppData, "Programs", AppName);
    public static string LegacyExe => Path.Combine(LegacyExeDir, "Lucy.exe");
    public static string StartMenuDir => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs));
    public static string StartMenuShortcut => Path.Combine(StartMenuDir, "Lucy.lnk");

    public static string CurrentExe => Environment.ProcessPath ?? Path.Combine(AppContext.BaseDirectory, "Lucy.exe");
}
