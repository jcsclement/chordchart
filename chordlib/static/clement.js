/*!
 * Clement.js v1.1.0 — a gentle theme library
 * From the Latin "clemens": merciful, gentle, mild, calm (as in "clement weather").
 * Every theme has a light and a dark face. Motion is soft and stops for reduced-motion users.
 * MIT License.
 *
 *   Clement.init()                       // start (default theme: calm)
 *   Clement.use('clementine')            // apply a theme to the page
 *   Clement.picker(el)                   // drop-in theme + light/dark picker
 *   Clement.use('mercy', { target: el }) // scope a theme to one element
 *   Clement.mode('dark' | 'light' | 'auto')
 *   Clement.cycle()                      // next theme
 *   Clement.register('mine', { meaning, light:{...}, dark:{...} })
 *   Clement.on('change', ({theme, mode}) => ...)
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.Clement = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // Token keys every theme provides. Each becomes a CSS variable: --c-<key>
  var KEYS = ['bg', 'surface', 'ink', 'muted', 'primary', 'on-primary', 'accent', 'border', 'soft'];

  var themes = {
    mercy: {
      name: 'Mercy',
      meaning: 'Merciful — warm rose, forgiving contrast, nothing harsh.',
      radius: '18px',
      font: '"Nunito", system-ui, sans-serif',
      light: { bg: '#fbeeee', surface: '#ffffff', ink: '#3a1f2b', muted: '#7d5a66', primary: '#b4456a', 'on-primary': '#ffffff', accent: '#e9a23b', border: '#efd3d8', soft: '#f7dde2' },
      dark:  { bg: '#24141b', surface: '#311d26', ink: '#f8e6ea', muted: '#c9a3ae', primary: '#f08aa8', 'on-primary': '#2a0f19', accent: '#f2bd62', border: '#4a2d39', soft: '#3d2430' }
    },
    mild: {
      name: 'Mild',
      meaning: 'Mild — quiet lavender, low saturation, easy on the eyes.',
      radius: '14px',
      font: '"Nunito", system-ui, sans-serif',
      light: { bg: '#f1effa', surface: '#ffffff', ink: '#25223a', muted: '#6a6587', primary: '#6a5acd', 'on-primary': '#ffffff', accent: '#3fa7a0', border: '#dcd8ef', soft: '#e6e2f7' },
      dark:  { bg: '#17162a', surface: '#211f38', ink: '#ece9fb', muted: '#a9a4c9', primary: '#a99cf5', 'on-primary': '#191433', accent: '#6fd2ca', border: '#35324f', soft: '#2a2745' }
    },
    clementine: {
      name: 'Clementine',
      meaning: 'Clementine — the fruit that shares the name: bright, sweet, sunny.',
      radius: '999px',
      font: '"Nunito", system-ui, sans-serif',
      light: { bg: '#fff4e8', surface: '#ffffff', ink: '#2e1a0b', muted: '#86603f', primary: '#f26b0f', 'on-primary': '#ffffff', accent: '#3d8b37', border: '#fbd9b6', soft: '#ffe6cc' },
      dark:  { bg: '#1f140b', surface: '#2c1d10', ink: '#fff0e0', muted: '#d1ab88', primary: '#ff9a4d', 'on-primary': '#2a1505', accent: '#8fd185', border: '#4a3220', soft: '#3a2614' }
    },
    fair: {
      name: 'Fair Weather',
      meaning: 'Clement weather — clear sky, light breeze, a little sun.',
      radius: '12px',
      font: '"Nunito", system-ui, sans-serif',
      light: { bg: '#e8f4ff', surface: '#ffffff', ink: '#0f2a40', muted: '#4f6d85', primary: '#1f7fd1', 'on-primary': '#ffffff', accent: '#f5b700', border: '#cfe4f7', soft: '#d9ecfd' },
      dark:  { bg: '#0c1b2a', surface: '#13283d', ink: '#e6f3ff', muted: '#9bb8d1', primary: '#6cb8ff', 'on-primary': '#071827', accent: '#ffd24d', border: '#24405b', soft: '#1a3249' }
    },
    calm: {
      name: 'Calm',
      meaning: 'Calm — still water at dusk; steady, unhurried, restful.',
      radius: '10px',
      font: '"Nunito", system-ui, sans-serif',
      light: { bg: '#eaf3f1', surface: '#ffffff', ink: '#13302c', muted: '#557570', primary: '#1f7a6d', 'on-primary': '#ffffff', accent: '#d9825b', border: '#cfe3df', soft: '#dbece8' },
      dark:  { bg: '#0d1f1d', surface: '#142c29', ink: '#e3f4f0', muted: '#9cc2bb', primary: '#5fcab9', 'on-primary': '#06201c', accent: '#f0a585', border: '#23423e', soft: '#1a3532' }
    }
  };

  // Component styles. Gentle by design: rounded, soft shadows, slow easing.
  var CSS = [
    '[data-clement]{background:var(--c-bg);color:var(--c-ink);font-family:var(--c-font);transition:background-color var(--c-dur) var(--c-ease),color var(--c-dur) var(--c-ease)}',
    '[data-clement] *{transition:background-color var(--c-dur) var(--c-ease),border-color var(--c-dur) var(--c-ease),color var(--c-dur) var(--c-ease),box-shadow var(--c-dur) var(--c-ease)}',
    '.cl-card{background:var(--c-surface);border:1px solid var(--c-border);border-radius:calc(var(--c-radius-box));padding:20px;box-shadow:0 8px 24px -12px var(--c-shadow)}',
    '.cl-btn{font:600 16px/1 var(--c-font);min-height:44px;padding:0 20px;border-radius:var(--c-radius);border:1px solid transparent;background:var(--c-primary);color:var(--c-on-primary);cursor:pointer}',
    '.cl-btn:hover{filter:brightness(1.06);box-shadow:0 6px 18px -8px var(--c-primary)}',
    '.cl-btn:focus-visible,.cl-input:focus-visible,.cl-toggle:focus-visible{outline:3px solid var(--c-accent);outline-offset:2px}',
    '.cl-btn--soft{background:var(--c-soft);color:var(--c-ink)}',
    '.cl-btn--ghost{background:transparent;color:var(--c-primary);border-color:var(--c-border)}',
    '.cl-input{font:16px var(--c-font);min-height:44px;width:100%;padding:0 14px;border-radius:calc(var(--c-radius-box) * .7);border:1px solid var(--c-border);background:var(--c-surface);color:var(--c-ink)}',
    '.cl-input::placeholder{color:var(--c-muted)}',
    '.cl-badge{display:inline-flex;align-items:center;gap:6px;font:600 13px/1 var(--c-font);padding:6px 12px;border-radius:999px;background:var(--c-soft);color:var(--c-primary)}',
    '.cl-alert{border-radius:calc(var(--c-radius-box) * .7);padding:14px 16px;background:var(--c-soft);border-inline-start:4px solid var(--c-accent);color:var(--c-ink)}',
    '.cl-muted{color:var(--c-muted)}',
    '.cl-toggle{appearance:none;width:48px;height:28px;border-radius:999px;background:var(--c-border);position:relative;cursor:pointer;vertical-align:middle;margin:0}',
    '.cl-toggle::after{content:"";position:absolute;top:3px;left:3px;width:22px;height:22px;border-radius:50%;background:var(--c-surface);box-shadow:0 1px 3px var(--c-shadow);transition:transform var(--c-dur) var(--c-ease)}',
    '.cl-toggle:checked{background:var(--c-primary)}.cl-toggle:checked::after{transform:translateX(20px)}',
    '.cl-picker{display:flex;flex-wrap:wrap;gap:8px;align-items:center;font-family:var(--c-font)}',
    '.cl-picker__sw{width:36px;height:36px;border-radius:50%;border:2px solid var(--c-border);cursor:pointer;padding:0;position:relative}',
    '.cl-picker__sw[aria-pressed=true]{border-color:var(--c-ink);box-shadow:0 0 0 3px var(--c-surface) inset}',
    '.cl-picker__modes{display:inline-flex;border:1px solid var(--c-border);border-radius:999px;overflow:hidden;margin-inline-start:4px}',
    '.cl-picker__mode{font:600 13px/1 var(--c-font);min-height:36px;padding:0 12px;border:0;background:transparent;color:var(--c-ink);cursor:pointer}',
    '.cl-picker__mode[aria-pressed=true]{background:var(--c-soft);color:var(--c-primary)}',
    '.cl-picker__sw:focus-visible,.cl-picker__mode:focus-visible{outline:3px solid var(--c-accent);outline-offset:2px}',
    '[data-clement]{accent-color:var(--c-primary)}',
    '[data-clement] a,.cl-link{color:var(--c-primary);text-decoration-thickness:1px;text-underline-offset:3px}',
    '[data-clement] a:hover,.cl-link:hover{text-decoration-thickness:2px}',
    'textarea.cl-input{min-height:110px;padding:12px 14px;line-height:1.5;resize:vertical}',
    '.cl-select{appearance:none;font:16px var(--c-font);min-height:44px;width:100%;padding:0 40px 0 14px;border-radius:calc(var(--c-radius-box) * .7);border:1px solid var(--c-border);background:var(--c-surface) no-repeat right 14px center/12px linear-gradient(transparent,transparent);color:var(--c-ink);background-image:linear-gradient(45deg,transparent 50%,var(--c-muted) 50%),linear-gradient(135deg,var(--c-muted) 50%,transparent 50%);background-position:calc(100% - 20px) 50%,calc(100% - 14px) 50%;background-size:6px 6px;background-repeat:no-repeat}',
    '.cl-select:focus-visible{outline:3px solid var(--c-accent);outline-offset:2px}',
    '.cl-label{display:block;font-weight:700;margin-bottom:6px}',
    '.cl-help{font-size:13px;color:var(--c-muted);margin-top:6px}',
    '.cl-field{margin-bottom:16px}',
    '.cl-check{display:flex;align-items:center;gap:10px;min-height:36px;cursor:pointer}',
    '.cl-check input{width:20px;height:20px;margin:0}',
    '.cl-range{width:100%;height:28px}',
    '.cl-progress{appearance:none;width:100%;height:10px;border:0;border-radius:999px;background:var(--c-soft);overflow:hidden}',
    '.cl-progress::-webkit-progress-bar{background:var(--c-soft);border-radius:999px}',
    '.cl-progress::-webkit-progress-value{background:var(--c-primary);border-radius:999px}',
    '.cl-progress::-moz-progress-bar{background:var(--c-primary);border-radius:999px}',
    '.cl-spinner{width:28px;height:28px;border-radius:50%;border:3px solid var(--c-soft);border-top-color:var(--c-primary);animation:cl-spin 1s linear infinite;display:inline-block}',
    '@keyframes cl-spin{to{transform:rotate(360deg)}}',
    '.cl-table{width:100%;border-collapse:collapse;font-size:15px}',
    '.cl-table th{text-align:start;font-weight:700;color:var(--c-muted);font-size:13px;padding:10px 12px;border-bottom:2px solid var(--c-border)}',
    '.cl-table td{padding:12px;border-bottom:1px solid var(--c-border)}',
    '.cl-table tbody tr:hover{background:var(--c-soft)}',
    '.cl-tabs{display:flex;gap:4px;border-bottom:1px solid var(--c-border);overflow-x:auto}',
    '.cl-tab{font:600 15px var(--c-font);min-height:44px;padding:0 16px;border:0;border-bottom:3px solid transparent;background:none;color:var(--c-muted);cursor:pointer;white-space:nowrap}',
    '.cl-tab[aria-selected=true]{color:var(--c-primary);border-bottom-color:var(--c-primary)}',
    '.cl-tab:focus-visible{outline:3px solid var(--c-accent);outline-offset:-3px}',
    '.cl-chip{display:inline-flex;align-items:center;gap:6px;min-height:34px;padding:0 14px;border-radius:999px;border:1px solid var(--c-border);background:var(--c-surface);color:var(--c-ink);font:600 14px var(--c-font);cursor:pointer}',
    '.cl-chip[aria-pressed=true]{background:var(--c-primary);border-color:var(--c-primary);color:var(--c-on-primary)}',
    '.cl-avatar{width:40px;height:40px;border-radius:50%;display:inline-grid;place-items:center;font:700 15px var(--c-font);background:var(--c-soft);color:var(--c-primary);border:2px solid var(--c-surface)}',
    '.cl-divider{border:0;border-top:1px solid var(--c-border);margin:20px 0}',
    '.cl-kbd{font:600 13px ui-monospace,Menlo,monospace;padding:2px 7px;border-radius:6px;border:1px solid var(--c-border);border-bottom-width:2px;background:var(--c-surface)}',
    '.cl-alert--ok{border-inline-start-color:var(--c-primary)}',
    '.cl-alert--warn{border-inline-start-color:var(--c-accent)}',
    '.cl-dialog{border:1px solid var(--c-border);border-radius:var(--c-radius-box);background:var(--c-surface);color:var(--c-ink);padding:24px;max-width:min(92vw,440px);box-shadow:0 30px 60px -20px var(--c-shadow)}',
    '.cl-dialog::backdrop{background:rgba(10,20,20,.45)}',
    '.cl-toast{position:fixed;inset-inline-end:20px;bottom:20px;background:var(--c-ink);color:var(--c-bg);padding:12px 18px;border-radius:calc(var(--c-radius-box) * .7);box-shadow:0 12px 30px -10px var(--c-shadow);font-weight:600;z-index:50}',
    '.cl-accordion{border:1px solid var(--c-border);border-radius:calc(var(--c-radius-box) * .7);background:var(--c-surface);overflow:hidden}',
    '.cl-accordion details+details{border-top:1px solid var(--c-border)}',
    '.cl-accordion summary{cursor:pointer;padding:14px 16px;font-weight:700;list-style-position:inside}',
    '.cl-accordion details>div{padding:0 16px 16px;color:var(--c-muted)}',
    '.cl-breadcrumb{display:flex;flex-wrap:wrap;gap:8px;font-size:14px;color:var(--c-muted);list-style:none;padding:0;margin:0}',
    '.cl-breadcrumb li+li::before{content:"/";margin-inline-end:8px;color:var(--c-border)}',
    '.cl-pager{display:flex;gap:6px;flex-wrap:wrap}',
    '.cl-pager button{min-width:40px;min-height:40px;border-radius:10px;border:1px solid var(--c-border);background:var(--c-surface);color:var(--c-ink);font:600 15px var(--c-font);cursor:pointer}',
    '.cl-pager button[aria-current=page]{background:var(--c-primary);color:var(--c-on-primary);border-color:var(--c-primary)}',
    '.cl-tip{position:relative}',
    '.cl-tip:hover::after,.cl-tip:focus-visible::after{content:attr(data-tip);position:absolute;bottom:calc(100% + 8px);left:50%;transform:translateX(-50%);background:var(--c-ink);color:var(--c-bg);font:600 13px/1.3 var(--c-font);padding:6px 10px;border-radius:8px;white-space:nowrap;pointer-events:none}',
    '@media (prefers-reduced-motion:reduce){[data-clement],[data-clement] *,.cl-toggle::after{transition:none!important}.cl-spinner{animation-duration:3s}}'
  ].join('\n');

  var state = { theme: 'calm', mode: 'auto' };
  var listeners = [];
  var scoped = []; // [{el, theme, mode}]
  var styleEl = null;
  var storeKey = 'clement-theme';

  function hasDOM() { return typeof document !== 'undefined'; }

  function injectCSS() {
    if (!hasDOM() || styleEl) return;
    styleEl = document.createElement('style');
    styleEl.id = 'clement-css';
    styleEl.textContent = CSS;
    document.head.appendChild(styleEl);
  }

  // auto mode: the host page's data-theme wins, then the OS preference
  function resolveMode(mode) {
    if (mode === 'light' || mode === 'dark') return mode;
    if (hasDOM()) {
      var attr = document.documentElement.getAttribute('data-theme');
      if (attr === 'light' || attr === 'dark') return attr;
    }
    return (typeof matchMedia === 'function' && matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
  }

  function tokens(name, mode) {
    var t = themes[name];
    if (!t) throw new Error('Clement: unknown theme "' + name + '"');
    var face = t[resolveMode(mode || state.mode)];
    var out = {};
    KEYS.forEach(function (k) { out['--c-' + k] = face[k]; });
    out['--c-radius'] = t.radius || '14px';
    out['--c-radius-box'] = t.radius === '999px' ? '22px' : (t.radius || '14px');
    out['--c-font'] = t.font || 'system-ui, sans-serif';
    out['--c-shadow'] = resolveMode(mode || state.mode) === 'dark' ? 'rgba(0,0,0,.55)' : 'rgba(40,20,10,.18)';
    out['--c-ease'] = 'cubic-bezier(.25,.8,.35,1)';
    out['--c-dur'] = '420ms';
    return out;
  }

  function paint(el, name, mode) {
    var vars = tokens(name, mode);
    for (var k in vars) el.style.setProperty(k, vars[k]);
    el.setAttribute('data-clement', name);
    el.setAttribute('data-clement-mode', resolveMode(mode));
    if (el === document.documentElement) el.style.colorScheme = resolveMode(mode);
  }

  function emit() {
    var payload = { theme: state.theme, mode: state.mode, resolved: resolveMode(state.mode) };
    listeners.slice().forEach(function (fn) { try { fn(payload); } catch (e) { console.error(e); } });
  }

  function save() {
    try { localStorage.setItem(storeKey, JSON.stringify({ theme: state.theme, mode: state.mode })); } catch (e) {}
  }

  function repaintAll() {
    if (!hasDOM()) return;
    paint(document.documentElement, state.theme, state.mode);
    scoped.forEach(function (s) { paint(s.el, s.theme, s.mode || state.mode); });
  }

  var api = {
    version: '1.1.0',
    themes: themes,

    /** Apply a theme. Options: { target: Element, mode: 'auto'|'light'|'dark', persist: true } */
    use: function (name, opts) {
      opts = opts || {};
      if (!themes[name]) throw new Error('Clement: unknown theme "' + name + '"');
      injectCSS();
      if (opts.target && opts.target !== document.documentElement) {
        var found = scoped.filter(function (s) { return s.el === opts.target; })[0];
        if (found) { found.theme = name; found.mode = opts.mode; } else scoped.push({ el: opts.target, theme: name, mode: opts.mode });
        paint(opts.target, name, opts.mode || state.mode);
        return api;
      }
      state.theme = name;
      if (opts.mode) state.mode = opts.mode;
      repaintAll();
      if (opts.persist !== false) save();
      emit();
      return api;
    },

    /** Get or set the light/dark mode for the page. */
    mode: function (m) {
      if (m === undefined) return state.mode;
      state.mode = m;
      repaintAll(); save(); emit();
      return api;
    },

    current: function () { return { theme: state.theme, mode: state.mode, resolved: resolveMode(state.mode) }; },

    list: function () { return Object.keys(themes).map(function (k) { return { id: k, name: themes[k].name, meaning: themes[k].meaning }; }); },

    cycle: function () {
      var ids = Object.keys(themes);
      return api.use(ids[(ids.indexOf(state.theme) + 1) % ids.length]);
    },

    /** Register your own theme: { name, meaning, radius, font, light:{...}, dark:{...} } */
    register: function (id, def) {
      ['light', 'dark'].forEach(function (face) {
        KEYS.forEach(function (k) {
          if (!def[face] || !def[face][k]) throw new Error('Clement: theme "' + id + '" is missing ' + face + '.' + k);
        });
      });
      themes[id] = def;
      return api;
    },

    tokens: tokens,

    /** Export a theme as a plain CSS string you can paste anywhere. */
    toCSS: function (name, selector) {
      var out = [];
      ['light', 'dark'].forEach(function (m) {
        var v = tokens(name, m), body = Object.keys(v).map(function (k) { return '  ' + k + ': ' + v[k] + ';'; }).join('\n');
        var sel = selector || ':root';
        out.push(m === 'light' ? sel + ' {\n' + body + '\n}' : '@media (prefers-color-scheme: dark) {\n' + sel + ' {\n' + body + '\n}\n}');
      });
      return out.join('\n\n');
    },

    /**
     * Render a theme + light/dark picker into an element.
     * Options: { modes: true, labels: true }. Returns a destroy() function.
     */
    picker: function (el, opts) {
      if (!hasDOM() || !el) return function () {};
      opts = opts || {};
      injectCSS();
      function esc(v) { return String(v).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
      function draw() {
        var cur = api.current();
        var sw = Object.keys(themes).map(function (id) {
          var t = themes[id], f = t[cur.resolved];
          return '<button type="button" class="cl-picker__sw" data-cl-theme="' + esc(id) + '" aria-pressed="' + (id === cur.theme) + '" title="' + esc(t.name + ' — ' + (t.meaning || '')) + '" aria-label="' + esc(t.name) + '" style="background:linear-gradient(135deg,' + esc(f.primary) + ' 50%,' + esc(f.accent) + ' 50%)"></button>';
        }).join('');
        var modes = opts.modes === false ? '' : '<span class="cl-picker__modes" role="group" aria-label="Light or dark">' + ['auto', 'light', 'dark'].map(function (m) {
          return '<button type="button" class="cl-picker__mode" data-cl-mode="' + m + '" aria-pressed="' + (m === cur.mode) + '">' + m.charAt(0).toUpperCase() + m.slice(1) + '</button>';
        }).join('') + '</span>';
        el.innerHTML = '<div class="cl-picker" role="group" aria-label="Theme">' + sw + modes + '</div>';
      }
      function onClick(e) {
        var t = e.target.closest('[data-cl-theme]'); if (t) api.use(t.getAttribute('data-cl-theme'));
        var m = e.target.closest('[data-cl-mode]'); if (m) api.mode(m.getAttribute('data-cl-mode'));
      }
      el.addEventListener('click', onClick);
      var off = api.on('change', draw);
      draw();
      return function () { off(); el.removeEventListener('click', onClick); el.innerHTML = ''; };
    },

    on: function (evt, fn) { if (evt === 'change') listeners.push(fn); return function () { listeners = listeners.filter(function (f) { return f !== fn; }); }; },

    /** Start: restore the saved choice (if any) and follow OS / host theme changes. */
    init: function (opts) {
      opts = opts || {};
      var saved = null;
      try { saved = JSON.parse(localStorage.getItem(storeKey) || 'null'); } catch (e) {}
      var theme = (saved && themes[saved.theme]) ? saved.theme : (opts.theme || state.theme);
      state.mode = (saved && saved.mode) || opts.mode || 'auto';
      api.use(theme, { persist: false });
      if (typeof matchMedia === 'function') {
        var mq = matchMedia('(prefers-color-scheme: dark)');
        var h = function () { if (state.mode === 'auto') { repaintAll(); emit(); } };
        if (mq.addEventListener) mq.addEventListener('change', h); else if (mq.addListener) mq.addListener(h);
      }
      if (typeof MutationObserver === 'function') {
        var clementHostObserver = new MutationObserver(function () { if (state.mode === 'auto') { repaintAll(); emit(); } });
        clementHostObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
      }
      return api;
    }
  };

  return api;
});
