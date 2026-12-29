using Lucy.Core;
using Lucy.Launcher;
using Xunit.Abstractions;

namespace Lucy.Tests;

/// <summary>
/// Drives lucyd through the launcher against a built workspace. Opt-in:
///   set LUCY_E2E=C:\path\to\lucy_ws   then   dotnet test --filter EndToEnd
/// </summary>
public class EndToEndTests
{
    private readonly ITestOutputHelper _out;
    public EndToEndTests(ITestOutputHelper output) => _out = output;

    [Fact]
    public void EndToEnd_RobotAndControlPanel_StartReadyAndStopClean()
    {
        var root = Environment.GetEnvironmentVariable("LUCY_E2E");
        if (string.IsNullOrEmpty(root)) return;
        var ws = new Workspace(root);
        Assert.True(ws.IsInstalled, "workspace must be built");

        LucydLauncherTests.OnDispatcher(async () =>
        {
            var launcher = new LucydLauncher(ws);
            launcher.Message += (message, _) => _out.WriteLine("message: " + message);
            launcher.Failed += error => _out.WriteLine("failed: " + error);
            await launcher.StartAsync();
            Assert.True(launcher.IsConnected);

            LaunchStatus Status(string id) => launcher.Item(id)?.Status ?? LaunchStatus.Stopped;
            if (Status(Catalog.Panel) == LaunchStatus.Stopped) await launcher.ToggleAsync(launcher.Item(Catalog.Panel)!);
            if (Status(Catalog.Emulator) == LaunchStatus.Stopped) await launcher.ToggleAsync(launcher.Item(Catalog.DefaultRobot)!);
            var deadline = DateTime.Now.AddMinutes(4);
            while (DateTime.Now < deadline && (Status(Catalog.Emulator) == LaunchStatus.Loading || Status(Catalog.Panel) == LaunchStatus.Loading))
                await Task.Delay(1000);
            var (robot, panel) = (Status(Catalog.Emulator), Status(Catalog.Panel));
            foreach (var session in launcher.Sessions)
            {
                _out.WriteLine($"---- {session.Title}");
                foreach (var line in session.Log.AllText().Split('\n').TakeLast(25)) _out.WriteLine("   " + line.TrimEnd());
            }

            await launcher.StopAsync();
            launcher.Release();
            var orphans = StackGuard.FindOrphans(ws);
            foreach (var orphan in orphans) _out.WriteLine($"orphan {orphan.Id} {orphan.CommandLine}");

            Assert.Empty(orphans);
            Assert.Equal(LaunchStatus.Running, panel);
            Assert.Equal(LaunchStatus.Running, robot);
        });
    }
}
