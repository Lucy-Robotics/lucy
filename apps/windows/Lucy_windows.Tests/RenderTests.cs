using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Lucy.Core;
using Lucy.Launcher;
using Lucy.Views;

namespace Lucy.Tests;

/// <summary>
/// Renders the real windows off-screen to PNG for visual review. Opt-in:
///   set LUCY_RENDER=C:\some\output\dir   then   dotnet test --filter Render
/// Uses a fake workspace with DEV=true, so nothing is started.
/// </summary>
public class RenderTests
{
    [Fact]
    public void Render_Screens()
    {
        var outDir = Environment.GetEnvironmentVariable("LUCY_RENDER");
        if (string.IsNullOrEmpty(outDir)) return;
        Directory.CreateDirectory(outDir);

        var wsDir = Directory.CreateTempSubdirectory("lucyrender").FullName;
        Directory.CreateDirectory(Path.Combine(wsDir, "launcher", "config"));
        File.WriteAllText(Path.Combine(wsDir, "launcher", "config", "launcher_config.json"), TestData.LauncherConfig);
        Directory.CreateDirectory(Path.Combine(wsDir, "install", "share", "inmoov_urdf"));
        File.WriteAllText(Path.Combine(wsDir, "install", "setup.bat"), "");
        File.WriteAllText(Path.Combine(wsDir, ".env"), "DEV=true\n");

        Exception? error = null;
        var t = new Thread(() =>
        {
            try
            {
                // A plain Application with Lucy's theme: constructing Lucy.App would run its startup.
                var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
                foreach (var dict in new[] { "Theme/Tokens.xaml", "Theme/Controls.xaml" })
                    app.Resources.MergedDictionaries.Add(new ResourceDictionary { Source = new Uri($"pack://application:,,,/Lucy;component/{dict}") });

                var shell = new ShellViewModel();
                var win = new MainWindow(shell) { Left = -20000, Top = -20000, ShowActivated = false, ShowInTaskbar = false };

                shell.ShowInstaller(InstallMode.Install, null);
                win.Show();
                Save(win, Path.Combine(outDir, "1-installer-setup.png"));

                var inst = (InstallViewModel)shell.Page!;
                inst.Phase = InstallPhase.Running;
                inst.Steps.Add(new InstallStep("a", "Check prerequisites", 1) { State = StepState.Done });
                inst.Steps.Add(new InstallStep("b", "Git", 1) { State = StepState.Skipped, Detail = "2.47.1" });
                inst.Steps.Add(new InstallStep("c", "pixi (package manager)", 1) { State = StepState.Done, Detail = "0.80.0" });
                inst.Steps.Add(new InstallStep("d", "Create the pixi environment (ROS 2 Jazzy)", 1) { State = StepState.Running });
                inst.Steps.Add(new InstallStep("e", "Build the ROS workspace (colcon)", 1));
                inst.Progress = 46;
                inst.Status = "Creating the pixi environment — this downloads several GB...";
                for (var i = 0; i < 30; i++) inst.Log.Append($"Pixi install (RoboStack Jazzy) ... package {i} downloaded");
                inst.Log.Flush();
                Save(win, Path.Combine(outDir, "2-installer-progress.png"));

                using var lucyd = new FakeLucyd { Workspace = wsDir };
                Directory.CreateDirectory(Path.Combine(wsDir, ".lucy", "run"));
                File.WriteAllText(Path.Combine(wsDir, ".lucy", "run", "lucyd.addr"), lucyd.Address.ToString());
                shell.ShowLauncher(new Workspace(wsDir));
                var vm = (LauncherViewModel)shell.Page!;
                Pump(TimeSpan.FromSeconds(3));
                Assert.True(vm.Loaded, vm.LoadError);
                lucyd.Set("control_panel.dev", "active");
                lucyd.Set("lucy.emulator@so_arm101_urdf", "activating");
                lucyd.Set("ros_gui.rviz@so_arm101_urdf", "failed");
                Pump(TimeSpan.FromSeconds(1));
                Assert.Equal(LaunchStatus.Loading, vm.Launcher.Item("so_arm101_urdf")!.Status);
                Assert.True(vm.Launcher.Item(Catalog.Hardware)!.IsSupported);
                Assert.False(vm.Launcher.Item(Catalog.Simulation)!.IsSupported);
                Save(win, Path.Combine(outDir, "3-launcher.png"));

                shell.Overlay = "Stopping all processes...";
                Save(win, Path.Combine(outDir, "4-overlay.png"));
                shell.Overlay = null;

                var dlg = DialogWindow.Create("Uninstall Lucy", "Remove Lucy from this computer?",
                    "This removes the app, its Start Menu shortcut and settings.", false, 1, new[] { "Remove app only", "Remove all", "Cancel" });
                dlg.Owner = null;
                dlg.WindowStartupLocation = WindowStartupLocation.Manual;
                dlg.Left = -20000; dlg.Top = -20000; dlg.ShowActivated = false;
                dlg.Show();
                Save(dlg, Path.Combine(outDir, "5-dialog.png"));
                dlg.Close();

                vm.Launcher.Release();
                win.ForceClose();
                Pump(TimeSpan.FromMilliseconds(300));
                app.Shutdown();
            }
            catch (Exception ex) { error = ex; }
        });
        t.SetApartmentState(ApartmentState.STA);
        t.Start();
        t.Join();
        if (error != null) System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(error).Throw();
    }

    internal static void Pump(TimeSpan duration)
    {
        var end = DateTime.Now + duration;
        while (DateTime.Now < end)
        {
            var frame = new DispatcherFrame();
            Dispatcher.CurrentDispatcher.BeginInvoke(DispatcherPriority.Background, new Action(() => frame.Continue = false));
            Dispatcher.PushFrame(frame);
            Thread.Sleep(30);
        }
    }

    internal static void Save(Window win, string path)
    {
        Pump(TimeSpan.FromMilliseconds(700));
        var root = (FrameworkElement)win.Content;
        var w = (int)Math.Ceiling(root.ActualWidth);
        var h = (int)Math.Ceiling(root.ActualHeight);
        var bmp = new RenderTargetBitmap(w, h, 96, 96, PixelFormats.Pbgra32);
        bmp.Render(root);
        var enc = new PngBitmapEncoder();
        enc.Frames.Add(BitmapFrame.Create(bmp));
        using var fs = File.Create(path);
        enc.Save(fs);
    }
}
