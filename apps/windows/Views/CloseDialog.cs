namespace Lucy.Views;

public static class CloseDialog
{
    public static CloseOutcome Ask() =>
        Dialogs.ChooseDangerPrimary("Close Lucy", "Keep Lucy running in the background?",
            "In the tray, the robot and the control panel keep running. Reopen Lucy from its icon next to the clock.", 1,
            "Minimize to tray", "Stop everything and quit", "Cancel") switch
        {
            0 => CloseOutcome.Hide,
            1 => CloseOutcome.Close,
            _ => CloseOutcome.Stay,
        };
}
