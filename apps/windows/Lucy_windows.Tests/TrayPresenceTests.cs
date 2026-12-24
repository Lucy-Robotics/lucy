using System.Windows;
using Lucy.Views;

namespace Lucy.Tests;

public class TrayPresenceTests
{
    [Fact]
    public void Hide_ShowsTheIconOnly_AndRestoreBringsTheWindowBack() => OnStaThread(() =>
    {
        var window = OffScreenWindow();
        using var tray = new TrayPresence(window, () => "", () => { });
        window.Show();

        tray.Hide();
        Assert.False(window.IsVisible);
        Assert.True(tray.IconVisible);

        tray.Restore();
        Assert.True(window.IsVisible);
        Assert.False(tray.IconVisible);
        window.Close();
    });

    [Fact]
    public void AMinimizedWindow_ComesBackVisible() => OnStaThread(() =>
    {
        var window = OffScreenWindow();
        using var tray = new TrayPresence(window, () => "", () => { });
        window.Show();
        window.WindowState = WindowState.Minimized;
        tray.Hide();

        tray.Restore();
        RenderTests.Pump(TimeSpan.FromMilliseconds(200));
        Assert.Equal(WindowState.Normal, window.WindowState);
        window.Close();
    });

    [Fact]
    public void ThePanelEntry_IsEnabledOnlyWhileThePanelRuns() => OnStaThread(() =>
    {
        var url = "";
        using var tray = new TrayPresence(OffScreenWindow(), () => url, () => { });
        Assert.False(IsPanelEntryEnabledOnOpening(tray));
        url = "http://localhost:4004";
        Assert.True(IsPanelEntryEnabledOnOpening(tray));
    });

    [Fact]
    public void TheLastEntry_StopsEverythingAndQuits() => OnStaThread(() =>
    {
        var quits = 0;
        using var tray = new TrayPresence(OffScreenWindow(), () => "", () => quits++);
        tray.Menu.Items[^1].PerformClick();
        Assert.Equal(1, quits);
    });

    private static bool IsPanelEntryEnabledOnOpening(TrayPresence tray)
    {
        tray.Menu.Show(-20000, -20000);
        tray.Menu.Close();
        return tray.PanelEntry.Enabled;
    }

    private static Window OffScreenWindow() => new() { Left = -20000, Top = -20000, ShowActivated = false, ShowInTaskbar = false };

    private static void OnStaThread(Action body)
    {
        Exception? error = null;
        var thread = new Thread(() =>
        {
            try { body(); }
            catch (Exception ex) { error = ex; }
        });
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        thread.Join();
        if (error != null) System.Runtime.ExceptionServices.ExceptionDispatchInfo.Capture(error).Throw();
    }
}
