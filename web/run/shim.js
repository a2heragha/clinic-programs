/* put before the program's own scripts (webmain.py does it): what differs between a page of the installed program and one
   opened from this address */
(function () {
  const W = window.WEBAPP = location.pathname.replace(/\/app\/.*$/, '/app');
  try { localStorage.setItem('desk', '1'); } catch (e) { }                 // the full program, not the small page of the clinic's Wi-Fi
  const here = u => typeof u === 'string' && /^\/(?!\/)/.test(u) && !u.startsWith(W) ? W + u : u;
  document.addEventListener('click', e => {
    const a = e.target.closest && e.target.closest('a[href]'); if (!a) return;
    const h = a.getAttribute('href'); if (/^\/(?!\/)/.test(h)) a.setAttribute('href', here(h));
  }, true);
  const open = window.open; window.open = (u, ...a) => open.call(window, here(u), ...a);
  // a picture or a PDF in the same page has no way back on a phone: in its own tab
  window.webGo = u => { const a = document.createElement('a'); a.href = here(u); a.target = '_blank'; a.rel = 'noopener'; document.body.appendChild(a); a.click(); a.remove(); };
  window.ZakAndroid = window.ZakAndroid || {};                             // a phone's page cannot show a PDF inside: a button opens it
  if (window.top !== window) { const t = () => { try { parent.document.title = document.title; } catch (e) { } }; addEventListener('load', t); }
})();
