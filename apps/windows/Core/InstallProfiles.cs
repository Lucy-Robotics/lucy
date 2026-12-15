using System.Text.Json;
using System.Text.Json.Nodes;

namespace Lucy.Core;

/// <summary>The install.py --profile sets (installer/modules.json "profiles") and the one this workspace was installed with.</summary>
public static class InstallProfiles
{
    public const string Default = "default";

    // shortcut: fixed list before the clone exists; once cloned, Of() reads installer/modules.json.
    public static readonly IReadOnlyList<string> BeforeClone = new[] { "default", "minimal", "default_inmoov", "full" };

    public static IReadOnlyList<string> Of(Workspace ws)
    {
        try
        {
            var catalog = JsonNode.Parse(File.ReadAllText(Path.Combine(ws.Root, "installer", "modules.json")));
            var names = catalog?["profiles"]?.AsObject().Select(p => p.Key).ToList();
            return names is { Count: > 0 } ? names : BeforeClone;
        }
        catch { return BeforeClone; }
    }

    public static string Installed(Workspace ws)
    {
        try { return JsonNode.Parse(File.ReadAllText(ws.InstallProfile))?["profile"]?.GetValue<string>() ?? Default; }
        catch { return Default; }
    }

    public static void Save(Workspace ws, string profile)
    {
        JsonObject json;
        try { json = JsonNode.Parse(File.ReadAllText(ws.InstallProfile)) as JsonObject ?? new JsonObject(); }
        catch { json = new JsonObject(); }
        json["profile"] = profile;
        Directory.CreateDirectory(ws.ConfigDir);
        File.WriteAllText(ws.InstallProfile, json.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
    }
}
