using System.Windows;
using System.Windows.Forms;
using Lucy.Core;

namespace Lucy.Views;

public sealed class TrayPresence : IDisposable
{
    private readonly Window _window;
    private readonly NotifyIcon _icon;

    public TrayPresence(Window window, Func<string> panelUrl, Action quit)
    {
        _window = window;
        Menu = new ContextMenuStrip();
        Menu.Items.Add("Open Lucy", null, (_, _) => Restore());
        PanelEntry = Menu.Items.Add("Open the control panel", null, (_, _) => Integration.OpenUrl(panelUrl()));
        Menu.Items.Add(new ToolStripSeparator());
        Menu.Items.Add("Stop everything and quit", null, (_, _) => quit());
        Menu.Opening += (_, _) => PanelEntry.Enabled = panelUrl().Length > 0;

        using var logo = typeof(TrayPresence).Assembly.GetManifestResourceStream("logo.ico")!;
        _icon = new NotifyIcon { Text = "Lucy", Icon = new System.Drawing.Icon(logo), ContextMenuStrip = Menu };
        _icon.MouseClick += (_, e) => { if (e.Button == MouseButtons.Left) Restore(); };
    }

    internal ContextMenuStrip Menu { get; }
    internal ToolStripItem PanelEntry { get; }
    internal bool IconVisible => _icon.Visible;

    public void Hide()
    {
        _icon.Visible = true;
        _window.Hide();
    }

    public void Restore()
    {
        _window.Show();
        if (_window.WindowState == WindowState.Minimized) SystemCommands.RestoreWindow(_window);
        _window.Activate();
        _icon.Visible = false;
    }

    public void Dispose()
    {
        _icon.Dispose();
        Menu.Dispose();
    }
}
