using Lucy.Views;

namespace Lucy.Tests;

[Collection(nameof(DialogWindow))]
public class CloseDialogTests
{
    [Theory]
    [InlineData(0, CloseOutcome.Hide)]
    [InlineData(1, CloseOutcome.Close)]
    [InlineData(2, CloseOutcome.Stay)]
    [InlineData(-1, CloseOutcome.Stay)]
    public void EachAnswer_HidesQuitsOrStays(int answer, CloseOutcome expected)
    {
        DialogWindow.AutoAnswer = (_, _) => answer;
        try { Assert.Equal(expected, CloseDialog.Ask()); }
        finally { DialogWindow.AutoAnswer = null; }
    }

    [Fact]
    public void TheTrayComesFirst_AndEscapeCancels()
    {
        string[] offered = Array.Empty<string>();
        DialogWindow.AutoAnswer = (_, buttons) => { offered = buttons; return -1; };
        try { CloseDialog.Ask(); }
        finally { DialogWindow.AutoAnswer = null; }
        Assert.Equal(new[] { "Minimize to tray", "Stop everything and quit", "Cancel" }, offered);
    }
}
