using System.Collections.ObjectModel;
using System.Windows.Input;
using Lucy.Core;
using Lucy.Mvvm;

namespace Lucy.Views;

public enum InstallMode { Install, Resume }
public enum InstallPhase { Setup, Running, Done, Failed }
public enum StepState { Pending, Running, Done, Failed, Skipped }

public sealed class InstallStep : ObservableObject
{
    public InstallStep(string key, string title, double weight)
    {
        Key = key;
        Title = title;
        Weight = weight;
    }

    public string Key { get; }
    public string Title { get; }
    public double Weight { get; }

    private StepState _state;
    public StepState State { get => _state; set => Set(ref _state, value); }

    private string _detail = "";
    public string Detail { get => _detail; set => Set(ref _detail, value); }
}

/// <summary>
/// Installer: pixi → Lucy already built → Start Menu integration. A branch or the developer mode compiles it instead:
/// host prerequisites (Git, Python, pixi, MSVC) → clone lucy → install.py (repos, pixi install, colcon build, yarn).
/// Every child process runs in a job object, so cancelling or closing the window kills git / pixi / colcon / yarn trees.
/// </summary>
public sealed class InstallViewModel : ObservableObject, IShellPage
{
    private readonly ShellViewModel _shell;
    private CancellationTokenSource? _cts;
    /// <summary>Folder this installer created (cloned into). Removed if the install fails and is not retried.</summary>
    private string? _createdFolder;
    private Task? _run;

    public InstallViewModel(ShellViewModel shell, InstallMode mode, string? workspace)
    {
        _shell = shell;
        Mode = mode;
        _installPath = workspace ?? AppPaths.DefaultWorkspace;
        if (workspace != null && File.Exists(Path.Combine(workspace, ".env")))
            _developerMode = DotEnv.GetDevMode(Path.Combine(workspace, ".env"));
        Branches.Add(AppPaths.DefaultBranch);
        _selectedBranch = AppPaths.DefaultBranch;
        ValidatePath();

        BrowseCommand = new RelayCommand(Browse, () => Phase == InstallPhase.Setup);
        InstallCommand = new RelayCommand(Start, () => Phase is InstallPhase.Setup or InstallPhase.Failed && PathError == null);
        CancelCommand = new AsyncCommand(CancelAsync, () => Phase == InstallPhase.Running);
        BackCommand = new AsyncCommand(BackAsync, () => Phase == InstallPhase.Failed);
        OpenLauncherCommand = new RelayCommand(OpenLauncher, () => Phase == InstallPhase.Done);
        RefreshBranchesCommand = new AsyncCommand(LoadBranchesAsync, () => Phase == InstallPhase.Setup);
        OpenLogsCommand = new RelayCommand(() => Integration.OpenFolder(Core.Log.Directory));
        OpenWebsiteCommand = new RelayCommand(() => Integration.OpenUrl(AppPaths.WebsiteUrl + "/download"));
    }

    public string Subtitle => Mode == InstallMode.Resume ? "RESUME INSTALL" : "INSTALLER";
    public InstallMode Mode { get; }

    public ICommand BrowseCommand { get; }
    public ICommand InstallCommand { get; }
    public ICommand CancelCommand { get; }
    public ICommand BackCommand { get; }
    public ICommand OpenLauncherCommand { get; }
    public ICommand RefreshBranchesCommand { get; }
    public ICommand OpenLogsCommand { get; }
    public ICommand OpenWebsiteCommand { get; }

    public LogBuffer Log { get; } = new();
    public ObservableCollection<InstallStep> Steps { get; } = new();
    public ObservableCollection<string> Branches { get; } = new();

    private InstallPhase _phase;
    public InstallPhase Phase
    {
        get => _phase;
        set
        {
            if (!Set(ref _phase, value)) return;
            OnPropertyChanged(nameof(IsSetup));
            OnPropertyChanged(nameof(IsProgress));
            OnPropertyChanged(nameof(IsDone));
            OnPropertyChanged(nameof(IsFailed));
            OnPropertyChanged(nameof(IsRunning));
            CommandManager.InvalidateRequerySuggested();
        }
    }

    public bool IsSetup => Phase == InstallPhase.Setup;
    public bool IsProgress => Phase is InstallPhase.Running or InstallPhase.Done or InstallPhase.Failed;
    public bool IsDone => Phase == InstallPhase.Done;
    public bool IsFailed => Phase == InstallPhase.Failed;
    public bool IsRunning => Phase == InstallPhase.Running;

    private string _installPath;
    public string InstallPath
    {
        get => _installPath;
        set { if (Set(ref _installPath, value)) ValidatePath(); }
    }

    /// <summary>Shown under a failure: what happens to the downloaded folder.</summary>
    public string CleanupNote => _createdFolder == null ? ""
        : $"Retry continues where it stopped. Back or closing Lucy deletes {_createdFolder}.";

    private string? _pathError;
    public string? PathError { get => _pathError; private set { Set(ref _pathError, value); OnPropertyChanged(nameof(HasPathError)); } }
    public bool HasPathError => PathError != null;

    private string _pathNote = "";
    public string PathNote { get => _pathNote; private set => Set(ref _pathNote, value); }

    public IReadOnlyList<string> Profiles => InstallProfiles.BeforeClone;
    private string _selectedProfile = InstallProfiles.Default;
    public string SelectedProfile { get => _selectedProfile; set => Set(ref _selectedProfile, value ?? InstallProfiles.Default); }

    private bool _developerMode;
    public bool DeveloperMode { get => _developerMode; set { if (Set(ref _developerMode, value)) ValidatePath(); } }

    /// <summary>The end-to-end test compiles the commit under test, which has no packages yet.</summary>
    internal bool CompileEverything { get; set; }

    /// <summary>The packages hold the last release only. A workspace that is already there stays as it was installed.</summary>
    private bool FromPackages(Workspace ws) => ws.IsCheckout
        ? ws.UsesPackages
        : !CompileEverything && !DeveloperMode && SelectedBranch == AppPaths.DefaultBranch;

    private bool _showAdvanced;
    public bool ShowAdvanced
    {
        get => _showAdvanced;
        set
        {
            if (Set(ref _showAdvanced, value) && value && Branches.Count <= 1) RefreshBranchesCommand.Execute(null);
        }
    }

    private string _selectedBranch;
    public string SelectedBranch { get => _selectedBranch; set { if (Set(ref _selectedBranch, value ?? AppPaths.DefaultBranch)) ValidatePath(); } }

    private bool _loadingBranches;
    public bool LoadingBranches { get => _loadingBranches; set => Set(ref _loadingBranches, value); }

    private double _progress;
    public double Progress { get => _progress; set => Set(ref _progress, value); }

    private string _status = "";
    public string Status { get => _status; set => Set(ref _status, value); }

    private string _error = "";
    public string Error { get => _error; set => Set(ref _error, value); }

    private bool _launchWhenDone = true;
    public bool LaunchWhenDone { get => _launchWhenDone; set => Set(ref _launchWhenDone, value); }

    // ---- setup page ----------------------------------------------------

    private void ValidatePath()
    {
        var error = Workspace.ValidateLocation(InstallPath);
        var note = "";
        if (error == null)
        {
            var full = Path.GetFullPath(InstallPath);
            var ws = new Workspace(full);
            if (ws.IsCheckout)
                note = ws.IsInstalled
                    ? "Lucy is installed here: it will be updated."
                    : "A Lucy workspace is here: the installation will resume in it.";
            else if (Directory.Exists(full) && Directory.EnumerateFileSystemEntries(full).Any())
                error = "This folder is not empty. Choose an empty folder or an existing Lucy workspace.";
            else
                note = FromPackages(ws) ? "Lucy will be installed here (~2 GB)." : "Lucy will be compiled here (~15 GB once built).";
        }
        PathError = error;
        PathNote = note;
        CommandManager.InvalidateRequerySuggested();
    }

    private void Browse()
    {
        var dlg = new Microsoft.Win32.OpenFolderDialog
        {
            Title = "Choose where to install Lucy",
            InitialDirectory = Directory.Exists(InstallPath) ? InstallPath : Path.GetPathRoot(Environment.SystemDirectory),
        };
        if (dlg.ShowDialog() == true)
        {
            var chosen = dlg.FolderName;
            // An empty folder is used as-is; otherwise propose a Lucy subfolder.
            var useAsIs = new Workspace(chosen).IsCheckout || !Directory.EnumerateFileSystemEntries(chosen).Any();
            InstallPath = useAsIs ? chosen : Path.Combine(chosen, "Lucy");
        }
    }

    private async Task LoadBranchesAsync()
    {
        LoadingBranches = true;
        try
        {
            var ordered = await GitBranches.ListAsync();
            if (ordered.Count == 0) return;
            var keep = SelectedBranch;
            Branches.Clear();
            foreach (var b in ordered) Branches.Add(b);
            SelectedBranch = ordered.Contains(keep) ? keep : ordered[0];
        }
        catch (Exception ex)
        {
            Core.Log.Warn($"branch listing failed: {ex.Message}");
        }
        finally { LoadingBranches = false; }
    }

    // ---- run -----------------------------------------------------------

    private void Start()
    {
        if (PathError != null) return;
        Steps.Clear();
        Log.Clear();
        Error = "";
        Progress = 0;
        Phase = InstallPhase.Running;
        _cts = new CancellationTokenSource();
        _run = RunAsync(_cts.Token);
    }

    private InstallStep AddStep(string key, string title, double weight)
    {
        var s = new InstallStep(key, title, weight);
        Steps.Add(s);
        return s;
    }

    private void Begin(InstallStep step, string? status = null)
    {
        step.State = StepState.Running;
        Status = status ?? step.Title + "...";
        Log.AppendTimestamped("== " + step.Title);
        UpdateProgress();
    }

    private void Complete(InstallStep step, StepState state = StepState.Done, string? detail = null)
    {
        step.State = state;
        if (detail != null) step.Detail = detail;
        UpdateProgress();
    }

    private void UpdateProgress()
    {
        var total = Steps.Sum(s => s.Weight);
        if (total <= 0) return;
        var done = Steps.Where(s => s.State is StepState.Done or StepState.Skipped).Sum(s => s.Weight)
                   + Steps.Where(s => s.State == StepState.Running).Sum(s => s.Weight * 0.35);
        Progress = Math.Min(100, done / total * 100);
    }

    private void LogLine(string line) => Log.Append(line);

    private async Task RunAsync(CancellationToken ct)
    {
        var ws = new Workspace(Path.GetFullPath(InstallPath));
        var branch = SelectedBranch;
        var dev = DeveloperMode;
        var profile = SelectedProfile;
        if (FromPackages(ws))
        {
            await InstallPackagesAsync(ws, profile, ct);
            return;
        }

        var sPrereq = AddStep("prereq", "Check prerequisites", 4);
        var sGit = AddStep("git", "Git", 4);
        var sPython = AddStep("python", "Python 3", 4);
        var sPixi = AddStep("pixi", "pixi (package manager)", 4);
        var sMsvc = AddStep("msvc", "MSVC Build Tools (C++ compiler)", 8);
        var sClone = AddStep("clone", "Download the Lucy workspace", 6);
        var sStart = AddStep("start", "Start install.py", 8);
        var sEnv = AddStep("env", "Create the pixi environment (ROS 2 Jazzy)", 30);
        var sBuild = AddStep("build", "Build the ROS workspace (colcon)", 24);
        var sPanel = AddStep("panel", "Install control panel dependencies", 6);
        var sFinal = AddStep("final", "Create Start Menu shortcut", 2);

        try
        {
            // 1. Prerequisites
            Begin(sPrereq, "Checking what is already installed...");
            var winget = Tooling.FindWinget();
            var git = await Tooling.FindGitAsync(ct);
            var python = await Tooling.FindPythonAsync(ct);
            var pixi = await Tooling.FindPixiAsync(ct);
            var msvc = await Tooling.FindMsvcAsync(ct);
            foreach (var t in new[] { git, python, pixi, msvc }) LogLine("  " + t.Display);
            Complete(sPrereq);

            var missing = new[] { git, python, pixi, msvc }.Where(t => !t.Found).ToList();
            if (missing.Count > 0)
            {
                // Git (MinGit fallback) and pixi (install.ps1) install without winget.
                var needsWinget = missing.Any(m => m.Name is not ("pixi" or "Git"));
                if (needsWinget && !winget.Found)
                    throw new InstallError("winget is required to install the missing tools.",
                        "Install \"App Installer\" from the Microsoft Store (it provides winget), then retry.\nMissing: " +
                        string.Join(", ", missing.Select(m => m.Name)));
                var list = string.Join("\n", missing.Select(m => "  • " + m.Display));
                var hasMsvc = missing.Any(m => m.Name.StartsWith("MSVC"));
                if (!Dialogs.Confirm("Install prerequisites",
                        "Lucy needs these tools, which are not installed yet:\n\n" + list,
                        "Install them", "Cancel",
                        detail: hasMsvc ? "The MSVC Build Tools download is about 1.5 GB and Windows will ask for administrator permission." : null))
                    throw new InstallError("Installation cancelled: prerequisites are required.", null);
            }

            await EnsureTool(sGit, git, () => Tooling.InstallGitAsync(LogLine, ct), () => Tooling.FindGitAsync(ct), ct, winget: false);
            python = await EnsureTool(sPython, python, () => Tooling.InstallPythonAsync(LogLine, ct), () => Tooling.FindPythonAsync(ct), ct);
            await EnsureTool(sPixi, pixi, () => Tooling.InstallPixiAsync(LogLine, ct), () => Tooling.FindPixiAsync(ct), ct, winget: false);
            await EnsureTool(sMsvc, msvc, () => Tooling.InstallMsvcAsync(LogLine, ct), () => Tooling.FindMsvcAsync(ct), ct);

            // 2. Clone lucy
            if (ws.IsCheckout)
            {
                Complete(sClone, StepState.Skipped, "existing workspace");
                LogLine($"Using the existing workspace at {ws.Root}");
            }
            else
            {
                Begin(sClone, $"Cloning lucy ({branch})...");
                if (!Directory.Exists(ws.Root) || !Directory.EnumerateFileSystemEntries(ws.Root).Any())
                    _createdFolder = ws.Root; // ours: safe to remove if the install is abandoned
                Directory.CreateDirectory(ws.Root);
                var gitExe = ShellEnv.Which("git") ?? throw new InstallError("Git is not available.", null);
                var r = await ProcessRunner.RunAsync(gitExe,
                    new[] { "clone", "--progress", "--branch", branch, "--single-branch", AppPaths.RepoUrl, ws.Root },
                    onLine: LogLine, ct: ct);
                if (!r.Ok) throw new InstallError("Cloning lucy failed.", "Check your internet connection and the selected branch, then retry.");
                Complete(sClone);
            }
            DotEnv.SetDevMode(ws.EnvFile, dev);

            // Remember the workspace now, so an interrupted install can resume.
            var settings = AppSettings.Load();
            settings.Workspace = ws.Root;
            settings.Branch = branch;
            settings.Save();

            // 3. install.py, the same installer Linux uses.
            var gitEnv = new Dictionary<string, string>();
            if (dev)
            {
                gitEnv = await GitAccessPrompt.EnsureAsync(ws, LogLine, ct)
                         ?? throw new InstallError("Installation cancelled: SSH access is required in developer mode.",
                             "Add an SSH key, choose \"Clone over HTTPS\", or untick Developer mode.");
            }
            await RunInstallPy(ws, python, dev, profile, sStart, sEnv, sBuild, sPanel, gitEnv, ct);
            if (!ws.IsInstalled)
                throw new InstallError("install.py finished but the workspace is not built (install\\setup.bat missing).", "See the log above.");

            Finish(sFinal, ws, branch, dev, profile);
        }
        catch (Exception ex) { Fail(ex); }
    }

    /// <summary>Lucy already built: no Git, Python nor compiler of the computer.</summary>
    private async Task InstallPackagesAsync(Workspace ws, string profile, CancellationToken ct)
    {
        var sPixi = AddStep("pixi", "pixi (package manager)", 5);
        var sDownload = AddStep("clone", "Download Lucy", 15);
        var sEnv = AddStep("env", "Install the packages (ROS 2 Jazzy)", 65);
        var sModules = AddStep("modules", "Install the modules of the profile", 10);
        var sFinal = AddStep("final", "Create Start Menu shortcut", 5);
        try
        {
            var found = await EnsureTool(sPixi, await Tooling.FindPixiAsync(ct), () => Tooling.InstallPixiAsync(LogLine, ct), () => Tooling.FindPixiAsync(ct), ct, winget: false);
            var pixi = found.Path!;

            async Task RunAsync(string what, params string[] arguments)
            {
                var env = ws.CreateEnvironment(new Dictionary<string, string> { ["LUCY_MSVC_AUTO_INSTALL"] = "1", ["GIT_TERMINAL_PROMPT"] = "0" });
                var r = await ProcessRunner.RunAsync(pixi, arguments, ws.Root, env, LogLine, ct);
                if (!r.Ok) throw new InstallError($"{what} failed (exit code {r.ExitCode}).", "See the log above; fix the problem and retry.");
            }

            var wasInstalled = ws.IsInstalled;
            if (ws.IsCheckout) Complete(sDownload, StepState.Skipped, "existing workspace");
            else
            {
                Begin(sDownload);
                if (!Directory.Exists(ws.Root) || !Directory.EnumerateFileSystemEntries(ws.Root).Any())
                    _createdFolder = ws.Root; // ours: safe to remove if the install is abandoned
                if (!await PrebuiltLucy.DownloadAsync(ws, pixi, LogLine, ct))
                    throw new InstallError("Downloading Lucy failed.", "Check your internet connection, then retry.");
                Complete(sDownload);
            }
            var settings = AppSettings.Load();
            settings.Workspace = ws.Root;
            settings.Branch = AppPaths.DefaultBranch;
            settings.Save();

            Begin(sEnv, "Installing the packages, this can take a few minutes...");
            await RunAsync("Installing the packages", "install", "--locked", "--manifest-path", ws.PackagesManifest);
            Complete(sEnv);

            Begin(sModules);
            if (wasInstalled) await RunAsync("The update", ws.PythonOfPackages("installer/lucy_cli.py", "update"));
            if (!wasInstalled || profile != InstallProfiles.Default)
                await RunAsync("Installing the modules", ws.PythonOfPackages("installer/packages.py", "build", "--profile", profile));
            await RunAsync("Adding the lucy command", ws.PythonOfPackages("-c", "import install; print(install.install_lucy_command('.') or '')"));
            if (!ws.IsInstalled) throw new InstallError("The modules were not installed.", "See the log above.");
            Complete(sModules);

            Finish(sFinal, ws, AppPaths.DefaultBranch, dev: false, profile);
        }
        catch (Exception ex) { Fail(ex); }
    }

    private void Finish(InstallStep step, Workspace ws, string branch, bool dev, string profile)
    {
        Begin(step);
        try
        {
            Integration.WriteInstallProfile(ws, branch, dev);
            InstallProfiles.Save(ws, profile);
        }
        catch (Exception ex)
        {
            Core.Log.Error("finalize failed", ex);
            LogLine($"warning: could not save the install profile: {ex.Message}");
        }
        var settings = AppSettings.Load();
        settings.InstalledAt = DateTime.Now;
        settings.Save();
        Complete(step);

        Progress = 100;
        Status = "Lucy is installed.";
        Log.AppendTimestamped("Installation complete.");
        _createdFolder = null; // installed: never delete it now
        OnPropertyChanged(nameof(CleanupNote));
        Phase = InstallPhase.Done;
    }

    private void Fail(Exception error)
    {
        switch (error)
        {
            case OperationCanceledException:
                Fail("Installation cancelled.", "Every process it started has been stopped.");
                break;
            case InstallError known:
                Fail(known.Message, known.Hint);
                break;
            default:
                Core.Log.Error("install failed", error);
                Fail("Installation failed: " + error.Message, "See the log for details.");
                break;
        }
    }

    private void Fail(string message, string? hint)
    {
        OnPropertyChanged(nameof(CleanupNote));
        // Keep the full trace even if the workspace is deleted afterwards (Back / close).
        try
        {
            Log.Flush();
            var file = Path.Combine(Core.Log.Directory, $"install-{DateTime.Now:yyyyMMdd-HHmmss}.log");
            File.WriteAllText(file, Log.AllText() + Environment.NewLine + message + Environment.NewLine + hint);
            hint = (hint == null ? "" : hint + "\n") + $"Full log saved to {file}";
        }
        catch (Exception ex) { Core.Log.Warn("could not save the install log: " + ex.Message); }
        foreach (var s in Steps.Where(s => s.State == StepState.Running)) s.State = StepState.Failed;
        Error = hint == null ? message : message + "\n" + hint;
        Status = message;
        Log.AppendTimestamped(message);
        Phase = InstallPhase.Failed;
    }

    private async Task<ToolStatus> EnsureTool(InstallStep step, ToolStatus current, Func<Task<RunResult>> install,
        Func<Task<ToolStatus>> detect, CancellationToken ct, bool winget = true)
    {
        if (current.Found)
        {
            Complete(step, StepState.Skipped, current.Version ?? "found");
            return current;
        }
        Begin(step, $"Installing {current.Name}...");
        var r = await install();
        ct.ThrowIfCancellationRequested();
        var after = await detect();
        if (!after.Found)
        {
            var why = winget && !Tooling.WingetSucceeded(r) ? $"winget exited with code {r.ExitCode}." : after.Problem ?? "not found after installation";
            throw new InstallError($"{current.Name} could not be installed ({why})",
                $"Install {current.Name} manually, then retry.");
        }
        LogLine($"  {after.Display} ready");
        Complete(step, StepState.Done, after.Version);
        return after;
    }

    private async Task RunInstallPy(Workspace ws, ToolStatus python, bool dev, string profile, InstallStep sStart, InstallStep sEnv,
        InstallStep sBuild, InstallStep sPanel, IDictionary<string, string> gitEnv, CancellationToken ct)
    {
        var current = sStart;
        Begin(sStart, "Starting install.py...");

        void Advance(InstallStep next, string status)
        {
            if (ReferenceEquals(current, next) || next.State != StepState.Pending) return;
            OnUi(() =>
            {
                Complete(current);
                current = next;
                Begin(next, status);
            });
        }

        void OnLine(string line)
        {
            LogLine(line);
            if (line.StartsWith("Pixi install") || line.StartsWith("No pixi.lock"))
                Advance(sEnv, "Creating the pixi environment — this downloads several GB, it can take a while...");
            else if (line.StartsWith("Building ROS workspace"))
                Advance(sBuild, "Building the ROS workspace...");
            else if (line.StartsWith("Installing control panel dependencies"))
                Advance(sPanel, "Installing control panel dependencies...");
        }

        var args = new List<string> { Workspace.InstallScript };
        if (dev) args.Add("--developer");
        if (profile != InstallProfiles.Default) args.AddRange(new[] { "--profile", profile });
        var extra = new Dictionary<string, string>(gitEnv)
        {
            ["LUCY_PIXI_AUTO_UPGRADE"] = "1",
            ["LUCY_MSVC_AUTO_INSTALL"] = "1",
            ["GIT_TERMINAL_PROMPT"] = "0", // stdin is closed: never wait for a password
        };
        var env = ws.CreateEnvironment(extra);
        LogLine($"> {python.Path} {string.Join(" ", args)}");
        var r = await ProcessRunner.RunAsync(python.Path!, args, ws.Root, env, OnLine, ct);
        if (!r.Ok)
            foreach (var line in ColconLogs.FailureDetails(ws, r.Output)) LogLine(line);
        if (!r.Ok)
            throw new InstallError($"install.py failed (exit code {r.ExitCode}).",
                r.Output.Contains("MANUAL ACTION NEEDED") ? "install.py needs a manual action — see the log." : "See the log above; fix the problem and retry.");
        OnUi(() =>
        {
            foreach (var s in new[] { sStart, sEnv, sBuild, sPanel })
                if (s.State is StepState.Pending or StepState.Running) Complete(s);
        });
    }

    private async Task CancelAsync()
    {
        if (!Dialogs.Confirm("Cancel installation", "Stop the installation? Running downloads and builds will be stopped.", "Stop", "Continue", danger: true))
            return;
        _cts?.Cancel();
        if (_run != null) await _run;
    }

    private void OpenLauncher()
    {
        var settings = AppSettings.Load();
        if (settings.Workspace == null) return;
        _shell.ShowLauncher(new Workspace(settings.Workspace));
    }

    // ---- IShellPage ----------------------------------------------------

    public string RunningPanelUrl => "";

    public async Task<CloseOutcome> RequestCloseAsync(ShellViewModel shell, CloseRequest request)
    {
        if (Phase == InstallPhase.Running)
        {
            var note = _createdFolder != null ? $"\n\nThe downloaded folder {_createdFolder} will be deleted." : "";
            if (!Dialogs.Confirm("Cancel installation", "The installation is still running. Stop it and close Lucy?" + note,
                    "Stop and close", "Keep installing", danger: true))
                return CloseOutcome.Stay;
            shell.Overlay = "Stopping the installation...";
            try
            {
                _cts?.Cancel();
                if (_run != null) await _run;
            }
            finally { shell.Overlay = null; }
        }
        // Failed or cancelled and not retried: remove what this install created.
        if (Phase == InstallPhase.Failed && _createdFolder != null)
        {
            shell.Overlay = "Removing the downloaded files...";
            try { await RemoveCreatedFolderAsync(); }
            finally { shell.Overlay = null; }
        }
        return CloseOutcome.Close;
    }

    private async Task BackAsync()
    {
        if (_createdFolder != null)
        {
            _shell.Overlay = "Removing the downloaded files...";
            try { await RemoveCreatedFolderAsync(); }
            finally { _shell.Overlay = null; }
        }
        Phase = InstallPhase.Setup;
        ValidatePath();
    }

    /// <summary>
    /// Delete the folder this install cloned into, and forget it in settings so the next start does
    /// not offer to resume it. rd /s /q removes read-only git objects and does not follow junctions.
    /// </summary>
    private async Task RemoveCreatedFolderAsync()
    {
        var folder = _createdFolder;
        if (folder == null) return;
        Log.AppendTimestamped($"Removing {folder}...");
        try
        {
            if (Directory.Exists(folder))
            {
                foreach (var o in Launcher.StackGuard.FindOrphans(new Workspace(folder))) ProcessInspector.KillTree(o.Id);
                if (!await Integration.DeleteTreeAsync(folder))
                    Log.AppendTimestamped($"Some files in {folder} could not be removed; delete the folder by hand.");
            }
            var settings = AppSettings.Load();
            if (string.Equals(settings.Workspace, folder, StringComparison.OrdinalIgnoreCase))
            {
                settings.Workspace = null;
                settings.Save();
            }
            Core.Log.Info($"removed abandoned install folder {folder}");
        }
        catch (Exception ex)
        {
            Core.Log.Error($"removing {folder} failed", ex);
        }
        finally
        {
            _createdFolder = Directory.Exists(folder) ? folder : null;
            OnPropertyChanged(nameof(CleanupNote));
        }
    }

    public void EmergencyShutdown() => _cts?.Cancel();

    private sealed class InstallError : Exception
    {
        public InstallError(string message, string? hint) : base(message) => Hint = hint;
        public string? Hint { get; }
    }
}
