/* Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
   The shell: drop-down menus (click, keyboard, outside click and Escape close them), the theme switch (a circle of the new theme grows
   from the button that chose it, with View Transitions; a cross-fade elsewhere; instant when motion is reduced), the keys dialog (?) and
   the search box (/). */
(function () {
  'use strict';
  var de = document.documentElement, reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ---------------------------------------------------------------------------------------------------------------------- menus
  function closeAll(except) {
    document.querySelectorAll('.dd.open').forEach(function (d) {
      if (d !== except) { d.classList.remove('open'); var b = d.querySelector('[aria-haspopup]'); if (b) { b.setAttribute('aria-expanded', 'false'); } }
    });
  }
  function items(dd) { return [].slice.call(dd.querySelectorAll('.dd-menu .dd-item')); }
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[aria-haspopup="menu"]');
    if (btn) {
      var dd = btn.closest('.dd'), open = !dd.classList.contains('open');
      closeAll(dd);
      dd.classList.toggle('open', open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (open && e.detail === 0) { var f = items(dd)[0]; if (f) { f.focus(); } }   // opened from the keyboard: focus the first item
      return;
    }
    if (!e.target.closest('.dd-menu')) { closeAll(null); }
  });
  document.addEventListener('keydown', function (e) {
    var dd = document.activeElement && document.activeElement.closest('.dd.open');
    if (e.key === 'Escape' && dd) { closeAll(null); var b = dd.querySelector('[aria-haspopup]'); if (b) { b.focus(); } e.preventDefault(); return; }
    if (dd && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      var list = items(dd), i = list.indexOf(document.activeElement);
      list[(i + (e.key === 'ArrowDown' ? 1 : -1) + list.length) % list.length].focus();
      e.preventDefault();
    }
  });

  // ---------------------------------------------------------------------------------------------------------------------- theme
  function mark(name) {
    document.querySelectorAll('[data-theme-choice]').forEach(function (b) {
      var on = b.getAttribute('data-theme-choice') === name;
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.classList.toggle('active', on);
    });
  }
  function apply(name) {
    de.setAttribute('data-theme', name);
    de.setAttribute('data-scheme', (window.SuciThemes || {})[name] || 'dark');
    try { localStorage.setItem('suci.theme', name); } catch (e) { /* not kept */ }
    mark(name);
    document.dispatchEvent(new CustomEvent('suci:theme', { detail: { theme: name } }));
  }
  function setTheme(name, from) {
    if (!(window.SuciThemes || {})[name] || de.getAttribute('data-theme') === name) { mark(name); return; }
    if (reduce) { apply(name); return; }
    if (document.startViewTransition && from) {
      var r = from.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
      var far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      de.style.setProperty('--s-reveal-x', x + 'px');
      de.style.setProperty('--s-reveal-y', y + 'px');
      de.style.setProperty('--s-reveal-r', far + 'px');
      document.startViewTransition(function () { apply(name); });
      return;
    }
    de.classList.add('theme-fading');
    apply(name);
    setTimeout(function () { de.classList.remove('theme-fading'); }, 320);
  }
  window.Suci = window.Suci || {};
  window.Suci.setTheme = setTheme;
  document.addEventListener('click', function (e) {
    var b = e.target.closest('[data-theme-choice]');
    if (!b) { return; }
    var btn = b.closest('.dd') && b.closest('.dd').querySelector('[aria-haspopup]');
    closeAll(null);
    setTheme(b.getAttribute('data-theme-choice'), btn || b);
    if (btn) { btn.focus(); }
  });
  mark(de.getAttribute('data-theme'));

  // ---------------------------------------------------------------------------------------------------------------------- keys
  var keys = document.getElementById('keysDialog');
  function typing(t) { return t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable); }
  document.addEventListener('keydown', function (e) {
    if (typing(e.target) || e.ctrlKey || e.metaKey || e.altKey) { return; }
    if (e.key === '?' && keys) { keys.showModal(); e.preventDefault(); }
    if (e.key === '/') { var a = document.querySelector('[data-ask]'); if (a) { a.focus(); e.preventDefault(); } }
    if (e.key === 't' || e.key === 'T') {                           // T: the next theme
      var names = Object.keys(window.SuciThemes || {}), i = names.indexOf(de.getAttribute('data-theme'));
      setTheme(names[(i + 1) % names.length], document.querySelector('[data-theme-menu]'));
    }
  });
  document.querySelectorAll('[data-keys-open]').forEach(function (b) { b.addEventListener('click', function () { if (keys) { keys.showModal(); } }); });
})();
