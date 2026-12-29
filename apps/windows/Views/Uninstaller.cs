using Lucy.Core;
using Lucy.Launcher;

namespace Lucy.Views;

/// <summary>Uninstall flow shared by <c>Lucy.exe --uninstall</c> (Apps &amp; features) and the launcher button.</summary>
public static class Uninstaller
{
    /// <param name="workspace">Workspace path from settings, if any.</param>
    /// <param name="stopStack">Stops what this Lucy instance runs (launcher), before anything is removed.</param>
    /// <returns>True when Lucy was removed: the caller must exit right away.</returns>
    public static async Task<bool> RunAsync(string? workspace, Func<Task>? stopStack = null)
    {
        var ws = workspace != null && Integration.IsSafeToDelete(workspace) ? new Workspace(workspace) : null;
        var plan = ws != null ? await UninstallScript.PlanAsync(ws) : UninstallPlan.Empty;
        var canDeleteWs = ws != null && plan.Work.Length == 0;
        var detail = "This removes the app, its Start Menu shortcut and settings.";
        if (canDeleteWs)
            detail += $"\n\n\"Remove all\" also deletes the workspace {workspace} and what Lucy keeps in your user folder. This can take a few minutes after Lucy closes.";
        else if (plan.Work.Length > 0)
            detail += $"\n\nThe workspace {workspace} is kept. It holds work that is only on this computer:\n{ShortList(plan.Work)}";
        else if (workspace != null)
            detail += $" The workspace {workspace} is kept.";

        int choice;
        var withData = false;
        if (canDeleteWs)
        {
            choice = Dialogs.ChooseDanger("Uninstall Lucy", "Remove Lucy from this computer?", detail, 1,
                "Remove app only", "Remove all", "Cancel");
            if (choice is < 0 or 2) return false;
            if (choice == 1 && plan.Data != null)
            {
                var data = Dialogs.ChooseDanger("Uninstall Lucy", "Also remove your robot configurations, recordings and settings?", plan.Data, 1,
                    "Keep them", "Remove them", "Cancel");
                if (data is < 0 or 2) return false;
                withData = data == 1;
            }
        }
        else
        {
            if (!Dialogs.Confirm("Uninstall Lucy", "Remove Lucy from this computer?", "Uninstall", "Cancel", danger: true, detail: detail))
                return false;
            choice = 0;
        }

        try
        {
            if (stopStack != null) await stopStack();
            // Never leave a stack running behind, even one started by the TUI or another session.
            if (workspace != null)
                foreach (var o in StackGuard.FindOrphans(new Workspace(workspace))) ProcessInspector.KillTree(o.Id);

            if (choice == 1) await UninstallScript.RemoveOutsideWorkspaceAsync(ws!, withData);
            Integration.Uninstall(choice == 1 ? workspace : null);
            Log.Info($"uninstalled ({(choice == 1 ? "app + workspace" : "app only")})");
            if (choice == 1)
                Dialogs.Info("Uninstall Lucy", "Lucy has been removed.",
                    $"The folder {workspace} is now being deleted in the background. It holds several GB, so this can take a few minutes after this window closes. You can keep using your computer meanwhile.");
            else
                Dialogs.Info("Uninstall Lucy", "Lucy has been removed.",
                    workspace != null ? $"The workspace {workspace} was kept." : null);
            return true;
        }
        catch (Exception ex)
        {
            Log.Error("uninstall failed", ex);
            Dialogs.Error("Uninstall Lucy", "Uninstall failed: " + ex.Message);
            return false;
        }
    }

    private static string ShortList(string[] items) =>
        string.Join("\n", items.Take(5)) + (items.Length > 5 ? $"\nand {items.Length - 5} more" : "");
}
