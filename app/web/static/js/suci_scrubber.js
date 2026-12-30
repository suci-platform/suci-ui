/* Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
   The scrubber's slider: one line from the first mark (or five years ago) to now. It sets both instants while it is dragged and sends the form
   only on release; at the right end it means now. Without scripts the two fields work alone. */
(function () {
  'use strict';
  document.querySelectorAll('[data-scrubber]').forEach(function (box) {
    var range = box.querySelector('.scrub-range'), valid = box.querySelector('[name=validAt]'), known = box.querySelector('[name=knownAt]');
    var now = Date.now(), from = Date.parse(box.dataset.from || '') || now - 5 * 365 * 86400000;
    function set() {
      var v = +range.value;
      var at = v >= 1000 ? '' : new Date(from + (now - from) * v / 1000).toISOString().slice(0, 19);
      valid.value = at; known.value = at;
    }
    var shown = Date.parse((valid.value || known.value) + 'Z');
    if (shown) { range.value = Math.max(0, Math.min(1000, Math.round((shown - from) / (now - from) * 1000))); }
    range.addEventListener('input', set);
    range.addEventListener('change', function () { set(); if (box.hasAttribute('data-submit')) { box.closest('form').requestSubmit(); } });
    range.closest('.scrub-line').hidden = false;
  });
})();
