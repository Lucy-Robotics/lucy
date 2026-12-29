using System.Windows;
using Lucy.Launcher;
using Lucy.Views;

namespace Lucy.Tests;

internal static class LauncherDriver
{
    private static readonly TimeSpan StackTimeout = TimeSpan.FromMinutes(8);
    private static readonly TimeSpan LucydBuildTimeout = TimeSpan.FromMinutes(16);

    public static LauncherViewModel OpenLauncher(E2EContext ctx, ShellViewModel shell, InstallViewModel install)
    {
        install.OpenLauncherCommand.Execute(null);
        var launcher = (LauncherViewModel)shell.Page!;
        ctx.WaitUntil(() => launcher.Loaded || launcher.HasLoadError, LucydBuildTimeout, "lucyd to start");
        Assert.False(launcher.HasLoadError, $"{launcher.LoadError}\n{string.Join("\n", launcher.Sessions.Select(s => s.Log.AllText()))}");
        return launcher;
    }

    public static void StartRobotAndPanel(E2EContext ctx, LauncherViewModel launcher, Window win)
    {
        var lucyd = launcher.Launcher;
        lucyd.Message += (message, _) => ctx.Note("launcher: " + message);
        LaunchStatus Status(string id) => lucyd.Item(id)?.Status ?? LaunchStatus.Stopped;
        ctx.WaitUntil(() => Status(Catalog.Panel) != LaunchStatus.Stopped, TimeSpan.FromSeconds(30), "the control panel to start by itself");
        var click = lucyd.ToggleAsync(lucyd.Item(Catalog.DefaultRobot)!);
        ctx.WaitUntil(() => click.IsCompleted, TimeSpan.FromMinutes(1), "the robot start to be accepted");
        ctx.WaitUntil(() => (Status(Catalog.Emulator) == LaunchStatus.Running && Status(Catalog.Panel) == LaunchStatus.Running)
                            || Status(Catalog.Emulator) == LaunchStatus.Crashed || Status(Catalog.Panel) == LaunchStatus.Crashed,
            StackTimeout, "the robot and the control panel to run", throwOnTimeout: false);
        ctx.Shot(win, "5-launcher-running.png");
        ctx.Note($"launcher: robot={Status(Catalog.Emulator)}, control_panel={Status(Catalog.Panel)} at {launcher.ControlPanelUrl}");
        foreach (var s in launcher.Sessions) File.WriteAllText(ctx.ShotPath($"session-{s.Id}.log"), s.Log.AllText());
        Assert.Equal(LaunchStatus.Running, Status(Catalog.Emulator));
        Assert.Equal(LaunchStatus.Running, Status(Catalog.Panel));
    }

    public static void StopAll(E2EContext ctx, LauncherViewModel launcher)
    {
        var stop = launcher.Launcher.StopAsync();
        ctx.WaitUntil(() => stop.IsCompleted, TimeSpan.FromMinutes(2), "lucyd to stop", throwOnTimeout: false);
        launcher.Launcher.Release();
        var orphans = StackGuard.FindOrphans(launcher.Workspace);
        foreach (var o in orphans) ctx.Note($"orphan {o.Id} {o.CommandLine}");
    }
}
