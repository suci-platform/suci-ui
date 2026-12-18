/* Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
   Puts the theme in force before the first paint: the person's saved choice (data-user-theme, from the server), else this browser's,
   else the default (data-default-theme). Also sets data-scheme (light or dark) for the logo and the browser's controls. */
(function () {
  'use strict';
  var S = {"terminal": "dark", "light": "light", "blue": "light", "wallstreet": "dark", "green": "light", "crimson": "light", "crimson-dark": "dark", "terminal-green": "dark", "terminal-crimson": "dark", "terminal-blue": "dark", "simple": "light", "simple-dark": "dark"}, de = document.documentElement;   // the themes are Drishti's, exactly (themes/themes.json)
  function ok(t) { return !!t && Object.prototype.hasOwnProperty.call(S, t); }
  var t = de.getAttribute('data-user-theme');
  if (!ok(t)) { try { t = localStorage.getItem('suci.theme'); } catch (e) { t = null; } }
  if (!ok(t)) { t = de.getAttribute('data-default-theme'); }
  if (!ok(t)) { t = 'terminal'; }
  de.setAttribute('data-theme', t);
  de.setAttribute('data-scheme', S[t]);
  window.SuciThemes = S;
})();
