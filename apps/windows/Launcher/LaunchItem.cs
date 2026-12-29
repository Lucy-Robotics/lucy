using Lucy.Mvvm;

namespace Lucy.Launcher;

public sealed class LaunchItem : ObservableObject
{
    public LaunchItem(string id, string name, Func<Task> toggle)
    {
        Id = id;
        Name = name;
        Toggle = toggle;
    }

    public string Id { get; }
    public string Name { get; }
    public Func<Task> Toggle { get; }
    public string Hint { get; init; } = "";
    public string? UnsupportedReason { get; init; }
    public bool IsSupported => UnsupportedReason == null;

    private RowState _state = RowState.Off;
    public RowState State
    {
        get => _state;
        set
        {
            if (!Set(ref _state, value)) return;
            OnPropertyChanged(nameof(On));
            OnPropertyChanged(nameof(Status));
            OnPropertyChanged(nameof(StatusText));
            OnPropertyChanged(nameof(StageText));
            OnPropertyChanged(nameof(ShowUrl));
        }
    }

    public bool On => State.On;
    public LaunchStatus Status => State.Status;
    public string StatusText => Status.ToString().ToUpperInvariant();
    public string StageText => State.Stage;

    private string _url = "";
    public string Url
    {
        get => _url;
        set { if (Set(ref _url, value)) OnPropertyChanged(nameof(ShowUrl)); }
    }
    public bool ShowUrl => Status == LaunchStatus.Running && Url.Length > 0;

    private bool _isDimmed;
    public bool IsDimmed { get => _isDimmed; set => Set(ref _isDimmed, value); }
}
