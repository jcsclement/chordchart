# Clement.js

A gentle theme library named after the meaning of **Clement**: from the Latin *clēmēns*, meaning merciful, gentle, mild, and calm.

Five themes, each with a light and a dark face:

| id | Theme | Reading of the name |
|---|---|---|
| `calm` | Calm | calm: still water at dusk (**default**) |
| `mercy` | Mercy | merciful: warm rose, forgiving contrast |
| `mild` | Mild | mild: quiet lavender, low saturation |
| `clementine` | Clementine | the fruit: bright, sweet, sunny |
| `fair` | Fair Weather | "clement weather": clear sky, a little sun |

See `sample.html` for every element and control with the style applied.

## Plain HTML / JS

```html
<link href="https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800&display=swap" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/gh/jcsclement/clement-theme@v1/clement.js"></script>
<script>Clement.init();</script>          <!-- theme: calm, mode: auto -->

<div id="picker"></div>
<script>Clement.picker(document.getElementById('picker'));</script>
```

No CDN? Copy `clement.js` into the project and use `<script src="clement.js">`.

## React / Next.js

`adapters/react/clement-react.js` (has `'use client'` for the App Router). Load `clement.js` first (script tag in the root layout, or import it).

```jsx
import { ClementProvider, ThemePicker, ClementScope, useClement } from './clement-react';

<ClementProvider theme="calm">
  <ThemePicker />
  <ClementScope theme="mercy">This part is always Mercy</ClementScope>
</ClementProvider>

const { theme, resolved, setTheme, setMode } = useClement();
```

## Blazor / .NET

Files in `adapters/blazor/`: `clement-interop.js`, `ClementTheme.cs`, `ClementPicker.razor`.

```html
<!-- App.razor / index.html / _Host.cshtml -->
<script src="https://cdn.jsdelivr.net/gh/jcsclement/clement-theme@v1/clement.js"></script>
<script src="https://cdn.jsdelivr.net/gh/jcsclement/clement-theme@v1/adapters/blazor/clement-interop.js"></script>
```
```csharp
builder.Services.AddScoped<Clement.ClementTheme>();
```
```razor
@inject Clement.ClementTheme Theme
<ClementPicker />
@code { protected override async Task OnAfterRenderAsync(bool first) { if (first) await Theme.InitAsync("calm"); } }
```

## Tailwind

- v3: `presets: [require('./adapters/tailwind/clement.preset.js')]`
- v4: `@import "./adapters/tailwind/clement.tailwind.css";`

Then use `bg-c-bg text-c-ink bg-c-primary text-c-on-primary border-c-border rounded-c shadow-c`. The colours follow the active Clement theme.

## Components (`cl-` classes)

Buttons `cl-btn` (`--soft`, `--ghost`) · `cl-card` · `cl-input` (inputs and textarea) · `cl-select` · `cl-label` `cl-help` `cl-field` · `cl-check` (checkbox/radio rows) · `cl-toggle` · `cl-range` · `cl-progress` · `cl-spinner` · `cl-badge` · `cl-chip` · `cl-alert` (`--ok`, `--warn`) · `cl-table` · `cl-tabs` + `cl-tab` · `cl-breadcrumb` · `cl-pager` · `cl-accordion` · `cl-dialog` · `cl-toast` · `cl-tip` (with `data-tip`) · `cl-avatar` · `cl-kbd` · `cl-divider` · `cl-link` · `cl-muted` · `cl-picker` (rendered by `Clement.picker`)

## CSS variables

`--c-bg --c-surface --c-ink --c-muted --c-primary --c-on-primary --c-accent --c-border --c-soft --c-radius --c-radius-box --c-font --c-shadow --c-ease --c-dur`

## API

| Call | What it does |
|---|---|
| `Clement.init({theme, mode})` | Start. Restores the last choice, follows OS / host dark mode |
| `Clement.use(id, {target, mode})` | Apply a theme to the page, or to one element |
| `Clement.mode('auto'\|'light'\|'dark')` | Set or read the mode |
| `Clement.picker(el, {modes})` | Render a theme + light/dark picker; returns destroy() |
| `Clement.cycle()` | Next theme |
| `Clement.list()` | Theme ids, names, meanings |
| `Clement.register(id, def)` | Add a theme: `{name, meaning, radius, font, light:{}, dark:{}}` |
| `Clement.tokens(id, mode)` | Variables as an object |
| `Clement.toCSS(id, selector)` | Theme as plain CSS (for builds without JS) |
| `Clement.on('change', fn)` | Listen for changes; returns unsubscribe |

Pin versions with tags: `@v1` follows 1.x, `@v1.1.0` is exact.

Motion is soft (420 ms, eased) and turns off under `prefers-reduced-motion`.

MIT License.
