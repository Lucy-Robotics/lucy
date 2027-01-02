using Lucy.Lucyd;

namespace Lucy.Tests;

public class UnitLogTailTests
{
    private readonly string _path = Path.Combine(Directory.CreateTempSubdirectory("lucytail").FullName, "core.api@arm.log");

    [Fact]
    public void ALineIsReadOnce_WhenItIsComplete()
    {
        var tail = new UnitLogTail(_path);
        Assert.Empty(tail.ReadNew());
        File.WriteAllText(_path, "one\n\u001b[32mtwo\u001b[0m\nthr");
        Assert.Equal(new[] { "one", "two" }, tail.ReadNew());
        File.AppendAllText(_path, "ée\n");
        Assert.Equal(new[] { "thrée" }, tail.ReadNew());
        Assert.Empty(tail.ReadNew());
    }

    [Fact]
    public void ARotatedLog_IsReadFromItsStart()
    {
        File.WriteAllText(_path, "a long first line\n");
        var tail = new UnitLogTail(_path);
        tail.ReadNew();
        File.WriteAllText(_path, "new\n");
        Assert.Equal(new[] { "new" }, tail.ReadNew());
    }

    [Fact]
    public void TheReportsForThePanel_AreLeftOut()
    {
        File.WriteAllText(_path, "one\nprogress: {\"total\": 1}\ntwo\n");
        Assert.Equal(new[] { "one", "two" }, new UnitLogTail(_path).ReadNew());
    }

    [Fact]
    public void ABigLog_OpensOnItsLastLines()
    {
        File.WriteAllLines(_path, Enumerable.Range(0, 50_000).Select(line => $"line {line}"));
        var lines = new UnitLogTail(_path).ReadNew();
        Assert.Equal("line 49999", lines[^1]);
        Assert.All(lines, line => Assert.StartsWith("line ", line));
        Assert.True(lines.Count < 10_000);
    }
}
