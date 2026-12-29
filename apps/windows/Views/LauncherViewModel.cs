using System.Collections.ObjectModel;
using System.Windows;
using System.Windows.Input;
using System.Windows.Threading;
using Lucy.Core;
using Lucy.Launcher;
using Lucy.Mvvm;
using Velopack;

namespace Lucy.Views;

public sealed class LauncherViewModel : ObservableObject, IShellPage
{
    private readonly ShellViewModel _shell;
    private readonly DispatcherTimer _messageTimer;
    private bool _leaving;

    public LauncherViewModel(ShellViewModel shell, Workspace ws)
    {
        _shell = shell;
        Workspace = ws;
        Launcher = new LucydLauncher(ws);
        Launcher.Message += ShowMessage;
        Launcher.Failed += error => LoadError = error;
        Launcher.PropertyChanged += (_, e) => OnLauncherChanged(e.PropertyName);
        Tasks = new TaskRunner(ws, Launcher.Sessions);
        Tasks.Started += session => SelectedSession = session;
        Tasks.PropertyChanged += (_, _) => { OnPropertyChanged(nameof(IsBusy)); CommandManager.InvalidateRequerySuggested(); };
        _devMode = ws.DevMode;

        _messageTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(4) };
        _messageTimer.Tick += (_, _) => { _messageTimer.Stop(); Message = ""; };

        ToggleCommand = new RelayCommand(p => { if (p is LaunchItem item) _ = Launcher.ToggleAsync(item); }, _ => Loaded && !IsBusy);
        RetryCommand = new AsyncCommand(StartLucydAsync, () => HasLoadError && !IsBusy);
        StopAllCommand = new AsyncCommand(Launcher.StopRobotsAsync, () => Loaded && Launcher.AnyRunning);
        UpdateCommand = new AsyncCommand(() => UpdateAsync(null), () => !IsBusy);
        RebuildCommand = new AsyncCommand(RebuildAsync, () => !IsBusy);
        StopSessionCommand = new AsyncCommand(p => Launcher.StopSessionAsync((Session)p!), p => p is Session s && Launcher.CanStop(s));
        CloseTabCommand = new RelayCommand(p => { if (p is Session s) Launcher.Close(s); }, p => p is Session s && Launcher.CanClose(s));
        OpenUrlCommand = new RelayCommand(p => { if (p is string u && u.Length > 0) Integration.OpenUrl(u); });
        OpenWorkspaceCommand = new RelayCommand(() => Integration.OpenFolder(Workspace.Root));
        OpenLogsCommand = new RelayCommand(() => Integration.OpenFolder(Log.Directory));
        UninstallCommand = new AsyncCommand(UninstallAsync, () => !IsBusy);
        Profiles = InstallProfiles.Of(ws);
        _profile = InstallProfiles.Installed(ws);

        Application.Current.Dispatcher.BeginInvoke(new Action(async () => await InitializeAsync()), DispatcherPriority.Loaded);
    }

    public string Subtitle => "LAUNCH SCREEN";
    public Workspace Workspace { get; }
    public LucydLauncher Launcher { get; }
    public TaskRunner Tasks { get; }
    public ObservableCollection<LaunchGroup> Sections => Launcher.Groups;
    public ObservableCollection<Session> Sessions => Launcher.Sessions;

    public ICommand ToggleCommand { get; }
    public ICommand RetryCommand { get; }
    public ICommand StopAllCommand { get; }
    public ICommand UpdateCommand { get; }
    public ICommand RebuildCommand { get; }
    public ICommand StopSessionCommand { get; }
    public ICommand CloseTabCommand { get; }
    public ICommand OpenUrlCommand { get; }
    public ICommand OpenWorkspaceCommand { get; }
    public ICommand OpenLogsCommand { get; }
    public ICommand UninstallCommand { get; }

    public bool IsBusy => Tasks.IsBusy;
    public bool Loaded => Launcher.IsConnected;
    public bool IsStarting => !Loaded && !HasLoadError && !IsBusy;

    private void OnLauncherChanged(string? property)
    {
        if (property == nameof(LucydLauncher.PanelUrl)) OnPropertyChanged(nameof(ControlPanelUrl));
        if (property == nameof(LucydLauncher.AnyRunning)) CommandManager.InvalidateRequerySuggested();
        if (property != nameof(LucydLauncher.IsConnected)) return;
        OnPropertyChanged(nameof(Loaded));
        OnPropertyChanged(nameof(IsStarting));
        CommandManager.InvalidateRequerySuggested();
    }

    private string? _loadError;
    public string? LoadError { get => _loadError; private set { Set(ref _loadError, value); OnPropertyChanged(nameof(HasLoadError)); OnPropertyChanged(nameof(IsStarting)); } }
    public bool HasLoadError => LoadError != null;

    private Session? _selectedSession;
    public Session? SelectedSession { get => _selectedSession; set => Set(ref _selectedSession, value); }

    private string _message = "";
    public string Message { get => _message; private set { Set(ref _message, value); OnPropertyChanged(nameof(HasMessage)); } }
    public bool HasMessage => Message.Length > 0;

    private bool _messageIsWarning;
    public bool MessageIsWarning { get => _messageIsWarning; private set => Set(ref _messageIsWarning, value); }

    private bool _devMode;
    /// <summary>Lucy.py "Developer Mode": DEV=true|false in the workspace .env.</summary>
    public bool DevMode
    {
        get => _devMode;
        set
        {
            if (_devMode == value) return;
            DotEnv.SetDevMode(Workspace.EnvFile, value);
            _devMode = value;
            OnPropertyChanged();
            ShowMessage(value ? "Developer mode on: Lucy starts nothing at the next launch." : "Developer mode off: the control panel and the last robot start at the next launch.", false);
        }
    }

    public string WorkspacePath => Workspace.Root;

    public IReadOnlyList<string> Profiles { get; }
    private string _profile;
    public string SelectedProfile
    {
        get => _profile;
        set
        {
            if (value == null || value == _profile) return;
            var previous = _profile;
            Set(ref _profile, value);
            Application.Current.Dispatcher.InvokeAsync(() => ChangeProfileAsync(previous, value));
        }
    }
    public string ControlPanelUrl => Launcher.PanelUrl;

    public string RunningPanelUrl => Launcher.IsPanelRunning ? Launcher.PanelUrl : "";

    public ObservableCollection<string> Branches { get; } = new();
    public bool CanChangeBranch => !Workspace.UsesPackages && Directory.Exists(Path.Combine(Workspace.Root, ".git"));
    public string BranchToolTip => Workspace.UsesPackages
        ? "For another branch, install Lucy in another folder"
        : "Workspace branch: changing it stops Lucy, switches the branch, then runs Update. Lucy.exe follows the stable releases on master, the dev builds on any other branch";
    private string? _branch;
    public string? SelectedBranch
    {
        get => _branch;
        set
        {
            if (value == null || value == _branch) return;
            var previous = _branch;
            Set(ref _branch, value);
            Application.Current.Dispatcher.InvokeAsync(() => ChangeBranchAsync(previous, value));
        }
    }

    private UpdateInfo? _appUpdate;
    public string? AppUpdateVersion => _appUpdate?.TargetFullRelease.Version.ToString();
    public bool HasAppUpdate => _appUpdate != null;

    // ---- startup -------------------------------------------------------

    private async Task InitializeAsync()
    {
        await Task.WhenAll(OpenLucydAsync(), CheckUpdatesAsync());
    }

    private async Task OpenLucydAsync()
    {
        await StartLucydAsync();
        SelectedSession ??= Sessions.FirstOrDefault();
    }

    private async Task CheckUpdatesAsync()
    {
        await LoadBranchesAsync();
        await CheckAppUpdateAsync();
    }

    private async Task LoadBranchesAsync()
    {
        var current = await GitBranches.CurrentAsync(Workspace.Root) ?? AppSettings.Load().Branch;
        try
        {
            foreach (var b in await GitBranches.ListAsync()) Branches.Add(b);
        }
        catch (Exception ex) { Log.Warn($"branch listing failed: {ex.Message}"); }
        if (current != null && !Branches.Contains(current)) Branches.Insert(0, current);
        _branch = current;
        OnPropertyChanged(nameof(SelectedBranch));
    }

    private async Task CheckAppUpdateAsync()
    {
        try { _appUpdate = await AppUpdate.CheckAsync(_branch); }
        catch (Exception ex)
        {
            Log.Warn($"Lucy.exe update check failed: {ex.Message}");
            _appUpdate = null;
        }
        OnPropertyChanged(nameof(HasAppUpdate));
        OnPropertyChanged(nameof(AppUpdateVersion));
    }

    private async Task StartLucydAsync()
    {
        LoadError = null;
        await Launcher.StartAsync();
    }

    // ---- actions -------------------------------------------------------

    private async Task<bool> EnsureStoppedForTask(string what)
    {
        if (Launcher.AnyRunning && !Dialogs.Confirm(what, $"{what} needs the Lucy stack to be stopped. Stop all processes now?", "Stop and continue", "Cancel"))
            return false;
        _shell.Overlay = "Stopping all processes...";
        try { await Launcher.StopAsync(); }
        finally { _shell.Overlay = null; }
        return true;
    }

    /// <summary>
    /// What installs or builds: a script run with the packages, or install.py with the Python of the computer.
    /// install.py would remove the packages and compile everything. Null once the user knows what is missing.
    /// </summary>
    private async Task<TaskStep?> InstallerStepAsync(string[] withPackages, string[] compiled, IDictionary<string, string>? extra = null)
    {
        var env = new Dictionary<string, string>(extra ?? new Dictionary<string, string>())
        {
            ["LUCY_PIXI_AUTO_UPGRADE"] = "1",
            ["LUCY_MSVC_AUTO_INSTALL"] = "1",
            ["GIT_TERMINAL_PROMPT"] = "0",
        };
        if (Workspace.UsesPackages)
        {
            if (Tooling.PixiPath() is { } pixi) return new TaskStep(pixi, Workspace.PythonOfPackages(withPackages), env);
            Dialogs.Error("pixi not found", "Run the installer again (Lucy.exe --install).");
            return null;
        }
        var python = await Tooling.FindPythonAsync();
        if (python.Found) return new TaskStep(python.Path!, compiled.Prepend(Workspace.InstallScript).ToArray(), env);
        Dialogs.Error("Python not found", "Python 3 is needed to run install.py. Reinstall it, or run the installer again (Lucy.exe --install).");
        return null;
    }

    /// <summary>With packages, `lucy update`. Else Lucy.py "Update": put back the tracked pixi.toml, git pull --ff-only (when it is a clone), then install.py.</summary>
    private async Task<bool> UpdateAsync(string? switchTo)
    {
        if (!await EnsureStoppedForTask(switchTo == null ? "Update" : "Changing the branch")) return false;
        try { return await PullAndInstallAsync(switchTo); }
        finally { await RestartAfterTaskAsync(); }
    }

    private async Task RestartAfterTaskAsync()
    {
        if (!_leaving) await StartLucydAsync();
    }

    private async Task<bool> PullAndInstallAsync(string? switchTo)
    {
        var gitEnv = new Dictionary<string, string>();
        if (Workspace.DevMode && !Workspace.UsesPackages)
        {
            var log = new List<string>();
            var env = await GitAccessPrompt.EnsureAsync(Workspace, log.Add);
            if (env == null) return false;
            gitEnv = env;
        }
        if (await InstallerStepAsync(new[] { "installer/lucy_cli.py", "update" }, Array.Empty<string>(), gitEnv) is not { } install) return false;
        var steps = new List<TaskStep>();
        var git = ShellEnv.Which("git");
        if (git != null && CanChangeBranch)
        {
            var restore = Path.Combine(Workspace.Root, "installer", "local_environment.py");
            if (File.Exists(restore)) steps.Add(new TaskStep(install.File, new[] { restore, "restore" }));
            if (switchTo != null)
                steps.AddRange(GitBranches.SwitchArgs(Workspace.Root, switchTo).Select(args => new TaskStep(git, args)));
            steps.Add(new TaskStep(git, new[] { "-C", Workspace.Root, "pull", "--ff-only" }));
        }
        steps.Add(install);
        var ok = await Tasks.RunAsync("update", "Update", steps);
        ShowMessage(ok ? "Update complete." : "Update failed — see the Update tab.", !ok);
        if (!ok) return false;
        if (switchTo != null)
        {
            var settings = AppSettings.Load();
            settings.Branch = switchTo;
            settings.Save();
        }
        await InstallAppUpdateAsync();
        return true;
    }

    private async Task InstallAppUpdateAsync()
    {
        await CheckAppUpdateAsync();
        if (_appUpdate is not { } update) return;
        var version = AppUpdateVersion;
        _shell.Overlay = $"Downloading Lucy.exe {version}...";
        try { await AppUpdate.DownloadAsync(_branch, update); }
        catch (Exception ex)
        {
            Log.Warn($"Lucy.exe {version} download failed: {ex.Message}");
            ShowMessage($"Could not download Lucy.exe {version}: {ex.Message}", true);
            return;
        }
        finally { _shell.Overlay = null; }
        if (!Dialogs.Confirm("Update Lucy", $"Lucy.exe {version} is ready.", "Restart now", "Later",
                detail: "Later installs it the next time Lucy starts."))
            return;
        _leaving = true;
        Launcher.Release();
        AppUpdate.ApplyAndRestart(_branch, update);
    }

    private async Task ChangeBranchAsync(string? previous, string next)
    {
        var ok = Dialogs.Confirm("Change branch", $"Switch Lucy to the {next} branch?", "Switch", "Cancel",
                     detail: $"Lucy stops, switches the workspace to {next}, then updates it. Lucy.exe follows the {AppUpdate.ChannelFor(next)} releases.")
                 && await UpdateAsync(next);
        if (ok) return;
        _branch = await GitBranches.CurrentAsync(Workspace.Root) ?? previous;
        OnPropertyChanged(nameof(SelectedBranch));
    }

    private async Task ChangeProfileAsync(string previous, string next)
    {
        var ok = Dialogs.Confirm("Change profile", $"Install the {next} profile?", "Install", "Cancel",
                     detail: Workspace.UsesPackages
                         ? "Modules are added or removed to match it."
                         : "install.py adds or removes modules to match it, then rebuilds. This can take a while.")
                 && await EnsureStoppedForTask("Changing the profile");
        if (ok)
        {
            try { ok = await RunInstallWithProfileAsync(next); }
            finally { await RestartAfterTaskAsync(); }
        }
        if (ok)
        {
            InstallProfiles.Save(Workspace, next);
            return;
        }
        _profile = previous;
        OnPropertyChanged(nameof(SelectedProfile));
    }

    private async Task<bool> RunInstallWithProfileAsync(string profile)
    {
        var step = await InstallerStepAsync(new[] { "installer/packages.py", "build", "--profile", profile }, new[] { "--profile", profile });
        if (step == null) return false;
        var ok = await Tasks.RunAsync("profile", "Profile", new[] { step });
        ShowMessage(ok ? $"Profile {profile} installed." : "Profile change failed, see the Profile tab.", !ok);
        return ok;
    }

    /// <summary>`lucy build`: what changed over the packages, or every installed module with install.py build-only.</summary>
    private async Task RebuildAsync()
    {
        if (!await EnsureStoppedForTask("Rebuild")) return;
        try { await BuildAsync(); }
        finally { await RestartAfterTaskAsync(); }
    }

    private async Task BuildAsync()
    {
        var step = await InstallerStepAsync(new[] { "installer/lucy_cli.py", "build" }, new[] { "build-only" });
        if (step == null) return;
        var ok = await Tasks.RunAsync("rebuild", "Rebuild", new[] { step });
        ShowMessage(ok ? "Rebuild complete." : "Rebuild failed — see the Rebuild tab.", !ok);
    }

    private void ShowMessage(string msg, bool warning)
    {
        Message = msg;
        MessageIsWarning = warning;
        _messageTimer.Stop();
        _messageTimer.Interval = TimeSpan.FromSeconds(warning ? 6 : 3);
        _messageTimer.Start();
    }

    // ---- IShellPage ------------------------------------------------------

    public async Task<CloseOutcome> RequestCloseAsync(ShellViewModel shell, CloseRequest request)
    {
        var outcome = request == CloseRequest.Quit ? CloseOutcome.Close : CloseDialog.Ask();
        if (outcome != CloseOutcome.Close) return outcome;
        await LeaveAsync();
        return CloseOutcome.Close;
    }

    private async Task LeaveAsync()
    {
        _leaving = true;
        _shell.Overlay = "Stopping all processes...";
        try
        {
            await Tasks.StopAsync();
            await Launcher.StopAsync();
        }
        finally { _shell.Overlay = null; }
        Launcher.Release();
        StackGuard.PruneRosLogs();
    }

    public void EmergencyShutdown() => Launcher.Kill();

    /// <summary>Stop everything, remove Lucy (optionally the workspace), then exit.</summary>
    private async Task UninstallAsync()
    {
        if (await Uninstaller.RunAsync(Workspace.Root, LeaveAsync))
            (Application.Current.MainWindow as MainWindow)?.ForceClose();
    }
}
