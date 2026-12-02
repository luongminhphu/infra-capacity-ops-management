/* Theme: <html data-theme> is always "light" or "dark" — the saved choice, else the OS preference (re-read on OS change while the choice is 'system').
   Runs in <head> before the stylesheets so there is no flash. window.icoTheme: choice() = 'system' | 'light' | 'dark'; next() = the choice a click moves to; set(choice) saves + applies
   and fires 'ico-theme' on document. Storage blocked (private mode, policy): the choice still holds for the open page, in `mem`. */
(function () {
  let mem = 'system';
  const KEY = 'vco.theme', mq = matchMedia('(prefers-color-scheme: dark)');
  const valid = (c) => (c === 'light' || c === 'dark' ? c : 'system');
  const choice = () => { try { return valid(localStorage.getItem(KEY) || mem); } catch (e) { return mem; } };
  const apply = () => {
    const c = choice(), t = c === 'system' ? (mq.matches ? 'dark' : 'light') : c;
    if (document.documentElement.dataset.theme !== t) document.documentElement.dataset.theme = t;
  };
  mq.addEventListener('change', apply);   // only changes the result while the choice is 'system'
  const NEXT = { system: 'light', light: 'dark', dark: 'system' };   // Theo hệ thống → Sáng → Tối
  window.icoTheme = { choice, next: () => NEXT[choice()], set(c) { mem = valid(c); try { localStorage.setItem(KEY, mem); } catch (e) { /* kept in mem */ } apply(); document.dispatchEvent(new Event('ico-theme')); } };
  apply();
})();
