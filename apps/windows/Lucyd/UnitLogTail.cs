using System.Text;
using System.Text.RegularExpressions;

namespace Lucy.Lucyd;

public sealed class UnitLogTail
{
    private const int FirstReadBytes = 64 * 1024;
    private const int ReadBytes = 1024 * 1024;
    // What installer/progress.py reports to the control panel, next to the output.
    private const string ReportPrefix = "progress: ";
    private static readonly Regex Ansi = new(@"\x1B\[[0-?]*[ -/]*[@-~]", RegexOptions.Compiled);

    private readonly string _path;
    private long _position = -1;
    private byte[] _partial = Array.Empty<byte>();

    public UnitLogTail(string path) => _path = path;

    public IReadOnlyList<string> ReadNew()
    {
        if (!File.Exists(_path)) return Array.Empty<string>();
        using var file = new FileStream(_path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
        var skipsFirstLine = false;
        if (_position < 0)
        {
            _position = Math.Max(0, file.Length - FirstReadBytes);
            skipsFirstLine = _position > 0;
        }
        else if (file.Length < _position)
        {
            _position = 0;
            _partial = Array.Empty<byte>();
        }
        file.Position = _position;
        var read = new byte[Math.Min(ReadBytes, file.Length - _position)];
        var count = file.ReadAtLeast(read, read.Length, throwOnEndOfStream: false);
        _position += count;

        var bytes = _partial.Concat(read.Take(count)).ToArray();
        var end = Array.LastIndexOf(bytes, (byte)'\n');
        _partial = bytes[(end + 1)..];
        if (end < 0) return Array.Empty<string>();
        return Encoding.UTF8.GetString(bytes, 0, end).Split('\n')
            .Skip(skipsFirstLine ? 1 : 0)
            .Select(line => Ansi.Replace(line.TrimEnd('\r'), ""))
            .Where(line => !line.StartsWith(ReportPrefix, StringComparison.Ordinal))
            .ToList();
    }
}
