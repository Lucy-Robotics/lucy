using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace Lucy.Views;

public partial class LauncherView : UserControl
{
    public LauncherView()
    {
        InitializeComponent();
        // TUI keys: Space toggles the focused row, Enter applies.
        PreviewKeyDown += (_, e) =>
        {
            if (DataContext is not LauncherViewModel vm || e.Key != Key.Enter || e.OriginalSource is DependencyObject d && InComboBox(d)) return;
            e.Handled = true;
            if (vm.ApplyCommand.CanExecute(null)) vm.ApplyCommand.Execute(null);
        };
    }

    private static bool InComboBox(DependencyObject? d)
    {
        for (; d != null; d = (d is Visual ? VisualTreeHelper.GetParent(d) : null) ?? LogicalTreeHelper.GetParent(d))
            if (d is ComboBox or ComboBoxItem) return true;
        return false;
    }
}
