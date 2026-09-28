'use client';

/** Matches next-themes: attribute class+data-theme, storageKey theme, default system. */
const THEME_INIT = `(function(){try{var el=document.documentElement;var stored=localStorage.getItem('theme')||'system';var theme=stored==='system'?(window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):stored;el.classList.remove('light','dark');if(theme)el.classList.add(theme);el.setAttribute('data-theme',theme);if(theme==='light'||theme==='dark')el.style.colorScheme=theme;}catch(e){}})();`;

/**
 * Runs before paint on hard loads. Client re-renders as text/plain so React
 * does not warn about executing script tags inside components.
 */
export function ThemeScript() {
  return (
    <script
      type={typeof window === 'undefined' ? 'text/javascript' : 'text/plain'}
      suppressHydrationWarning
      dangerouslySetInnerHTML={{ __html: THEME_INIT }}
    />
  );
}
