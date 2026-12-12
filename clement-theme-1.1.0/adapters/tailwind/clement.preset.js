/**
 * Tailwind CSS v3 preset for Clement.js.
 * tailwind.config.js:  module.exports = { presets: [require('./clement.preset.js')], content: [...] }
 * Then: bg-c-bg text-c-ink bg-c-primary text-c-on-primary border-c-border rounded-c shadow-c ease-c duration-c font-c
 * Colours follow whichever Clement theme and mode is active.
 * (Tailwind v4: import adapters/tailwind/clement.tailwind.css instead.)
 */
const v = (name) => `var(--c-${name})`;

module.exports = {
  theme: {
    extend: {
      colors: {
        c: {
          bg: v('bg'), surface: v('surface'), ink: v('ink'), muted: v('muted'),
          primary: v('primary'), 'on-primary': v('on-primary'), accent: v('accent'),
          border: v('border'), soft: v('soft')
        }
      },
      borderRadius: { c: v('radius'), 'c-box': v('radius-box') },
      fontFamily: { c: v('font') },
      boxShadow: { c: `0 8px 24px -12px ${v('shadow')}` },
      transitionTimingFunction: { c: v('ease') },
      transitionDuration: { c: '420ms' }
    }
  }
};
