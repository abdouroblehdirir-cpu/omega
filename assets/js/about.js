/* Ω OMEGA · About page */
(function () {
  'use strict';
  const O = window.OMEGA;
  const art = O.$('#aboutAscii');
  if (!art) return;
  // Animated ASCII "print": each line types in with a small stagger.
  const lines = art.textContent.replace(/^\n+|\s+$/g, '').split('\n');
  art.setAttribute('aria-hidden', 'true');
  art.textContent = '';
  lines.forEach((line, i) => {
    const row = document.createElement('span');
    row.style.display = 'block';
    row.style.opacity = '0';
    row.style.transform = 'translateX(-10px)';
    row.style.transition = 'opacity .5s cubic-bezier(.2,.8,.2,1) ' + (250 + i * 65) + 'ms, transform .5s cubic-bezier(.2,.8,.2,1) ' + (250 + i * 65) + 'ms';
    row.textContent = line;
    art.appendChild(row);
  });
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      Array.from(art.children).forEach(el => { el.style.opacity = '1'; el.style.transform = 'none'; });
    });
  });
})();
