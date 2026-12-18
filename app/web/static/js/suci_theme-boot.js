/* Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
   Puts the theme in force before the first paint: the person's saved choice (data-user-theme, from the server), else this browser's,
   else the default (data-default-theme). Also sets data-scheme (light or dark) for the logo and the browser's controls. */
(function () {
  'use strict';
  var S = { library: 'dark', parchment: 'light', vellum: 'light', oxblood: 'dark', evergreen: 'dark' }, de = document.documentElement;
  function ok(t) { return !!t && Object.prototype.hasOwnProperty.call(S, t); }
  var t = de.getAttribute('data-user-theme');
  if (!ok(t)) { try { t = localStorage.getItem('suci.theme'); } catch (e) { t = null; } }
  if (!ok(t)) { t = de.getAttribute('data-default-theme'); }
  if (!ok(t)) { t = 'library'; }
  de.setAttribute('data-theme', t);
  de.setAttribute('data-scheme', S[t]);
  window.SuciThemes = S;
})();
