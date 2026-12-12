'use client';
/**
 * Clement.js for React and Next.js
 *
 *   import { ClementProvider, useClement, ThemePicker } from './clement-react';
 *
 *   <ClementProvider theme="calm">        // wrap your app (Next.js: in app/layout or a client wrapper)
 *     <ThemePicker />                     // optional drop-in picker
 *   </ClementProvider>
 *
 *   const { theme, mode, resolved, setTheme, setMode, themes } = useClement();
 *
 * Needs clement.js loaded first: either `import '../clement.js'` (bundlers) or
 * a <script src="https://cdn.jsdelivr.net/gh/<owner>/<repo>@v1/clement.js"> in the document head.
 * The 'use client' line above makes it safe in the Next.js App Router.
 */
import { createContext, createElement, useContext, useEffect, useRef, useState } from 'react';

const Ctx = createContext(null);

function lib() {
  if (typeof window === 'undefined') return null;
  return window.Clement || null;
}

export function ClementProvider({ theme = 'calm', mode = 'auto', children }) {
  const [state, setState] = useState({ theme, mode, resolved: 'light' });

  useEffect(() => {
    const C = lib();
    if (!C) { console.warn('Clement.js is not loaded'); return; }
    const off = C.on('change', setState);
    C.init({ theme, mode });
    setState(C.current());
    return off;
  }, []); // init once

  const C = lib();
  const value = {
    ...state,
    themes: C ? C.list() : [],
    setTheme: (id) => C && C.use(id),
    setMode: (m) => C && C.mode(m),
    cycle: () => C && C.cycle(),
  };
  return createElement(Ctx.Provider, { value }, children);
}

export function useClement() {
  const v = useContext(Ctx);
  if (!v) throw new Error('useClement must be used inside <ClementProvider>');
  return v;
}

/** Drop-in picker: theme swatches plus Auto / Light / Dark. */
export function ThemePicker({ modes = true, className }) {
  const ref = useRef(null);
  useEffect(() => {
    const C = lib();
    if (!C || !ref.current) return;
    return C.picker(ref.current, { modes });
  }, [modes]);
  return createElement('div', { ref, className });
}

/** Theme only one part of the page: <ClementScope theme="mercy">…</ClementScope> */
export function ClementScope({ theme, mode, as = 'div', children, ...rest }) {
  const ref = useRef(null);
  const { resolved } = useClement();
  useEffect(() => {
    const C = lib();
    if (C && ref.current) C.use(theme, { target: ref.current, mode });
  }, [theme, mode, resolved]);
  return createElement(as, { ref, ...rest }, children);
}
