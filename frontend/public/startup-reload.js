(() => {
  const link = document.querySelector('.startup-fallback a');
  if (!link) return;

  // Following href="" drops the fragment that locates a pending receipt.
  link.href = window.location.href;
  link.addEventListener('click', event => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    window.location.reload();
  });
  link.hidden = false;
})();

// An alternate host on the same port might open a different archive library.
// Offer guidance only on a confirmed denial, without retrying against it.
(() => {
  const notice = document.getElementById('ipv6-connection-warning');
  const address = new URLSearchParams(location.search).get('backend');
  if (!notice || !address || window.gentactix?.backendUrl ||
      document.querySelector('meta[name="gentactix-api"][content="same-origin"]')) return;
  let target;
  try { target = new URL(address); } catch { return; }
  if (target.hostname !== '[::1]' || target.origin === location.origin ||
      !['http:', 'https:'].includes(target.protocol)) return;
  function blocked(event) {
    if (event.effectiveDirective !== 'connect-src' || event.disposition === 'report') return;
    try { if (new URL(event.blockedURI).origin !== target.origin) return; } catch { return; }
    document.removeEventListener('securitypolicyviolation', blocked);
    const link = notice.querySelector('a');
    link.href = target.origin + '/workbench/';
    link.textContent = '打开同源工作台 ' + target.origin;
    link.hidden = false;
    notice.hidden = false;
    notice.querySelector('button').addEventListener('click', () => { notice.hidden = true; }, { once: true });
  }
  document.addEventListener('securitypolicyviolation', blocked);
})();
