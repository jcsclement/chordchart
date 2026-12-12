// Clement.js for Blazor.
// Program.cs:   builder.Services.AddScoped<ClementTheme>();
// App/MainLayout: @inject ClementTheme Clement
//   protected override async Task OnAfterRenderAsync(bool first) { if (first) await Clement.InitAsync(); }
using Microsoft.JSInterop;

namespace Clement;

public sealed record ClementState(string Theme, string Mode, string Resolved);
public sealed record ClementThemeInfo(string Id, string Name, string Meaning);

public sealed class ClementTheme : IAsyncDisposable
{
    private readonly IJSRuntime _js;
    private DotNetObjectReference<ClementTheme>? _ref;

    public ClementTheme(IJSRuntime js) => _js = js;

    /// <summary>Current theme id, mode (auto/light/dark) and the resolved face.</summary>
    public ClementState State { get; private set; } = new("calm", "auto", "light");

    /// <summary>Raised whenever the theme or mode changes, from any source.</summary>
    public event Action<ClementState>? Changed;

    public async Task InitAsync(string theme = "calm", string mode = "auto")
    {
        State = await _js.InvokeAsync<ClementState>("clementInterop.init", theme, mode);
        _ref ??= DotNetObjectReference.Create(this);
        await _js.InvokeVoidAsync("clementInterop.subscribe", _ref);
    }

    public async Task UseAsync(string theme) => State = await _js.InvokeAsync<ClementState>("clementInterop.use", theme);

    public async Task SetModeAsync(string mode) => State = await _js.InvokeAsync<ClementState>("clementInterop.mode", mode);

    public ValueTask<ClementThemeInfo[]> ListAsync() => _js.InvokeAsync<ClementThemeInfo[]>("clementInterop.list");

    [JSInvokable]
    public void OnClementChanged(string theme, string mode, string resolved)
    {
        State = new ClementState(theme, mode, resolved);
        Changed?.Invoke(State);
    }

    public ValueTask DisposeAsync()
    {
        _ref?.Dispose();
        return ValueTask.CompletedTask;
    }
}
