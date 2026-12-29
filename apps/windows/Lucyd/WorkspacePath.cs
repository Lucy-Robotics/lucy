namespace Lucy.Lucyd;

public sealed class OtherWorkspaceException : Exception
{
    public OtherWorkspaceException(string served) : base($"this lucyd serves another workspace: {served}") { }
}

public static class WorkspacePath
{
    private const string ExtendedPrefix = @"\\?\";

    public static bool AreSame(string left, string right) =>
        string.Equals(Normalize(left), Normalize(right),
            OperatingSystem.IsWindows() ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal);

    private static string Normalize(string path)
    {
        var plain = path.StartsWith(ExtendedPrefix, StringComparison.Ordinal) ? path[ExtendedPrefix.Length..] : path;
        return Path.TrimEndingDirectorySeparator(Path.GetFullPath(plain));
    }
}
