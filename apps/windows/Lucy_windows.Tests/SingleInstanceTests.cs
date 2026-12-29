using Lucy.Core;

namespace Lucy.Tests;

public class SingleInstanceTests
{
    [Fact]
    public void ASecondStart_ReopensTheFirst_EachTime()
    {
        var name = "Lucy.Tests." + Guid.NewGuid().ToString("N");
        using var first = new SingleInstance(name);
        using var reopened = new AutoResetEvent(false);
        first.OnReopen(() => reopened.Set());
        Assert.True(first.IsFirst);

        for (var start = 0; start < 2; start++)
        {
            using var second = new SingleInstance(name);
            Assert.False(second.IsFirst);
            second.ReopenFirst();
            Assert.True(reopened.WaitOne(TimeSpan.FromSeconds(10)));
        }
    }

    [Fact]
    public void OnceTheFirstIsGone_TheNextStartIsFirst()
    {
        var name = "Lucy.Tests." + Guid.NewGuid().ToString("N");
        using (new SingleInstance(name)) { }
        using var next = new SingleInstance(name);
        Assert.True(next.IsFirst);
    }
}
