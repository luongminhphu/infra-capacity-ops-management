/* Theme: <html data-theme> is always "light" or "dark" — the saved choice, else the OS preference (re-read on OS change).
   Loaded in <head> before the CSS so there is no flash. window.icoTheme: choice() = 'system' | 'light' | 'dark'; set(choice) saves + applies. */
(function () {
  const KEY = 'vco.theme', mq = matchMedia('(prefers-color-scheme: dark)');
  const valid = (c) => (c === 'light' || c === 'dark' ? c : 'system');
  const choice = () => { try { return valid(localStorage.getItem(KEY)); } catch (e) { return 'system'; } };
  const apply = () => {
    const c = choice(), t = c === 'system' ? (mq.matches ? 'dark' : 'light') : c;
    if (document.documentElement.dataset.theme !== t) document.documentElement.dataset.theme = t;
  };
  mq.addEventListener('change', apply);   // only changes the result while the choice is 'system'
  window.icoTheme = { choice, set(c) { try { localStorage.setItem(KEY, valid(c)); } catch (e) { /* storage blocked: session only */ } apply(); } };
  apply();
})();
