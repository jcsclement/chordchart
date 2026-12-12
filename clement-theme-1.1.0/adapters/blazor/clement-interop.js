// Clement.js interop for Blazor (Server, WebAssembly and .NET 8+ Web Apps).
// Load after clement.js:
//   <script src="https://cdn.jsdelivr.net/gh/<owner>/<repo>@v1/clement.js"></script>
//   <script src="https://cdn.jsdelivr.net/gh/<owner>/<repo>@v1/adapters/blazor/clement-interop.js"></script>
window.clementInterop = {
  init: function (theme, mode) { window.Clement.init({ theme: theme || 'calm', mode: mode || 'auto' }); return window.Clement.current(); },
  use: function (theme) { window.Clement.use(theme); return window.Clement.current(); },
  mode: function (mode) { window.Clement.mode(mode); return window.Clement.current(); },
  current: function () { return window.Clement.current(); },
  list: function () { return window.Clement.list(); },
  scope: function (el, theme, mode) { window.Clement.use(theme, { target: el, mode: mode || undefined }); },
  picker: function (el) {
    if (el.__clementOff) el.__clementOff();
    el.__clementOff = window.Clement.picker(el);
  },
  disposePicker: function (el) { if (el && el.__clementOff) { el.__clementOff(); el.__clementOff = null; } },
  // Calls back into .NET whenever the theme or mode changes.
  subscribe: function (dotnetRef) {
    return window.Clement.on('change', function (s) { dotnetRef.invokeMethodAsync('OnClementChanged', s.theme, s.mode, s.resolved); });
  }
};
