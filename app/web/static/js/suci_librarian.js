/* Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
   The Librarian's thread, kept in the page only: the form is posted, and the console's HTML answer (already escaped) is appended. Each
   question has its own key, so sending one again after a failure is not charged twice. Without scripts the form loads the answer as a page. */
(function () {
  'use strict';
  var form = document.getElementById('ask'), thread = document.getElementById('thread');
  if (!form || !thread) { return; }
  var button = form.querySelector('button'), question = form.querySelector('[name=question]'), key = form.querySelector('[name=askKey]');
  function newKey() {
    var bytes = window.crypto.getRandomValues(new Uint8Array(16));
    return Array.prototype.map.call(bytes, function (b) { return (b + 256).toString(16).slice(1); }).join('');
  }
  var asked = null;
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (asked !== null && asked !== question.value) { key.value = newKey(); }   // another question is another ask
    asked = question.value;
    button.disabled = true;
    fetch(form.action, { method: 'POST', credentials: 'same-origin', headers: { 'X-Fragment': '1' }, body: new URLSearchParams(new FormData(form)) })
      .then(function (r) {
        if (r.status === 404 || r.status === 401) { window.location.reload(); return; }
        return r.text().then(function (html) {
          thread.insertAdjacentHTML('beforeend', html);
          if (r.ok) { question.value = ''; key.value = newKey(); asked = null; }
        });
      })
      .catch(function () {
        var p = document.createElement('p'); p.className = 'notice'; p.textContent = 'The answer did not arrive; ask again.'; thread.appendChild(p);
      })
      .then(function () { button.disabled = false; });
  });
  thread.addEventListener('click', function (e) {
    var a = e.target.closest('a[data-iri]');
    if (a && window.suciExplore) { e.preventDefault(); window.suciExplore(a.dataset.iri); }
  });
})();
