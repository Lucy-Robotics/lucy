namespace Lucy.Core;

/// <summary>A lucy checkout on disk (installer/, launcher/ and install.py at its root).</summary>
public sealed class Workspace
{
    public Workspace(string root) => Root = Path.GetFullPath(root);

    public string Root { get; }
    public string EnvFile => Path.Combine(Root, ".env");
    public string ConfigDir => Path.Combine(Root, "launcher", "config");
    public string InstallProfile => Path.Combine(ConfigDir, "install.profile.json");
    /// <summary>The modules install.py built (installer/module_selection.py); missing means all.</summary>
    public string InstalledModules => Path.Combine(Root, ".lucy", "installed.json");
    /// <summary>What installs the packages of a Lucy that was downloaded already built (installer/place.py).</summary>
    public string PackagesManifest => Path.Combine(Root, ".lucy", "packages", "pixi.toml");
    public string ControlPanelDir => Path.Combine(Root, "control_panel");
    public string LucydRunDir => Path.Combine(Root, ".lucy", "run");
    public string LucydAddressFile => Path.Combine(LucydRunDir, "lucyd.addr");

    /// <summary>A lucy clone (pixi.toml, install.py and launcher/config/launcher_config.json).</summary>
    public bool IsCheckout => File.Exists(Path.Combine(Root, "pixi.toml")) && File.Exists(Path.Combine(Root, InstallScript))
        && File.Exists(Path.Combine(ConfigDir, "launcher_config.json"));

    /// <summary>install.py relative to Root (the working directory install.py runs from).</summary>
    public const string InstallScript = "install.py";

    public bool UsesPackages => File.Exists(PackagesManifest);

    /// <summary>With packages, what packages.py writes last. Compiled: same check as Lucy.py is_installed().</summary>
    public bool IsInstalled => UsesPackages
        ? File.Exists(Path.Combine(Root, ".lucy", "compiled.json"))
        : File.Exists(Path.Combine(Root, "install", "setup.bat")) || File.Exists(Path.Combine(Root, "install", "setup.bash"));

    public bool DevMode => DotEnv.GetDevMode(EnvFile);

    /// <summary>The Pixi environment holding the installed modules: `pixi run -e` it, as launch_lucy.sh does.</summary>
    public string PixiEnvironment => ReadModuleSelection("environment") is { ValueKind: System.Text.Json.JsonValueKind.String } e
        ? e.GetString()! : "full";

    /// <summary>`pixi run` or `pixi shell` with what is installed here.</summary>
    public string[] PixiArguments(string command) => UsesPackages
        ? new[] { command, "--locked", "--manifest-path", PackagesManifest }
        : new[] { command, "-e", PixiEnvironment };

    public string[] PythonOfPackages(params string[] arguments) => PixiArguments("run").Append("python").Concat(arguments).ToArray();

    public bool HasModule(string id) => ReadModuleSelection("modules") is not { ValueKind: System.Text.Json.JsonValueKind.Array } m
        || m.EnumerateArray().Any(e => e.ValueKind == System.Text.Json.JsonValueKind.String && e.GetString() == id);

    private System.Text.Json.JsonElement? ReadModuleSelection(string key)
    {
        try
        {
            using var doc = System.Text.Json.JsonDocument.Parse(File.ReadAllText(InstalledModules));
            return doc.RootElement.TryGetProperty(key, out var value) ? value.Clone() : null;
        }
        catch { return null; }
    }

    /// <summary>Child environment: fresh PATH + workspace .env (overrides, as launcher/config.py does).</summary>
    public Dictionary<string, string> CreateEnvironment(IDictionary<string, string>? extra = null)
    {
        var env = ShellEnv.Create(DotEnv.Read(EnvFile));
        if (extra != null)
            foreach (var kv in extra) env[kv.Key] = kv.Value;
        return env;
    }

    public static string? ValidateLocation(string path)
    {
        if (string.IsNullOrWhiteSpace(path)) return "Choose an install folder.";
        string full;
        try { full = Path.GetFullPath(path); }
        catch { return "This is not a valid folder path."; }
        if (full.Contains(' '))
            return "The path must not contain spaces (colcon and the MSVC toolchain do not support them).";
        if (full.Any(c => c > 127))
            return "Use a path with plain ASCII characters only.";
        if (full.Length > 60)
            return "Choose a shorter path (60 characters max) — ROS builds hit Windows path limits.";
        if (Path.GetPathRoot(full) == full)
            return "Choose a folder, not the root of a drive.";
        var pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
        if (full.StartsWith(pf, StringComparison.OrdinalIgnoreCase))
            return "Program Files needs admin rights; choose a folder you own (e.g. C:\\Lucy).";
        return null;
    }
}
