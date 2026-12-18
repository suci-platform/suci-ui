/* Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
   The landing stage: documents arrive, take a Call Number and an Edition, are bound into the library (the logo's DAG of books), and a
   question comes out the other side as a grounded answer with its receipt. Colours come from the theme, and follow a theme change. */
(function () {
  'use strict';
  var cv = document.getElementById('lpHero');
  if (!cv) { return; }
  var ctx = cv.getContext('2d'), reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var Q = JSON.parse(cv.getAttribute('data-questions') || '[]'), clock = document.getElementById('lpHeroClock');
  var C = {}, W = 0, H = 0, t0 = 0, raf = 0;
  function colours() {
    var s = getComputedStyle(document.documentElement);
    ['ink', 'muted', 'faint', 'border', 'surface', 'surface-2', 'accent', 'link', 'ok', 'grad-to'].forEach(function (k) { C[k] = s.getPropertyValue('--d-' + k).trim(); });
    ['node', 'sink', 'book-1', 'book-2'].forEach(function (k) { C[k] = s.getPropertyValue('--s-' + k).trim(); });
  }
  function size() {
    var r = cv.getBoundingClientRect(), d = Math.min(2, window.devicePixelRatio || 1);
    W = r.width; H = r.height; cv.width = W * d; cv.height = H * d; ctx.setTransform(d, 0, 0, d, 0, 0);
  }
  function rr(x, y, w, h, r) { ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath(); }
  function ease(p) { p = Math.max(0, Math.min(1, p)); return p < .5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2; }
  var DOCS = [['Counterparty Credit Policy', '@7'], ['Treasury Limits Handbook', '@3'], ['Market Risk Limits Policy', '@5'], ['Model Inventory', '@4'], ['Risk Appetite Statement', '@3']];
  function doc(x, y, label, ed, a) {
    ctx.globalAlpha = a;
    rr(x, y, 170, 46, 9); ctx.fillStyle = C.surface; ctx.fill(); ctx.strokeStyle = C.border; ctx.lineWidth = 1; ctx.stroke();
    ctx.fillStyle = C.ink; ctx.font = '600 12px Inter, system-ui, sans-serif'; ctx.fillText(label, x + 12, y + 19);
    ctx.fillStyle = C.accent; ctx.font = '600 11px "JetBrains Mono", monospace'; ctx.fillText('Edition ' + ed + ' · signed', x + 12, y + 35);
    ctx.globalAlpha = 1;
  }
  function mark(cx, cy, s, glow) {
    var top = [cx, cy - 70 * s], left = [cx - 70 * s, cy + 50 * s], right = [cx + 70 * s, cy + 50 * s];
    ctx.strokeStyle = C.link; ctx.globalAlpha = .55; ctx.lineWidth = 3 * s;
    [[top, left], [top, right], [left, right]].forEach(function (e) { ctx.beginPath(); ctx.moveTo(e[0][0], e[0][1]); ctx.lineTo(e[1][0], e[1][1]); ctx.stroke(); });
    ctx.globalAlpha = 1;
    [[C['book-2'], 22], [C['book-1'], 8], [C.sink, -6]].forEach(function (b) { rr(cx - 34 * s, cy + b[1] * s, 68 * s, 12 * s, 3 * s); ctx.fillStyle = b[0]; ctx.fill(); });
    [[top, C.node], [left, C.node], [right, C.sink]].forEach(function (n) {
      ctx.beginPath(); ctx.arc(n[0][0], n[0][1], 11 * s, 0, 7); ctx.fillStyle = n[1]; ctx.shadowColor = n[1]; ctx.shadowBlur = glow * 18; ctx.fill(); ctx.shadowBlur = 0;
    });
  }
  function frame(now) {
    if (!t0) { t0 = now; }
    var t = (now - t0) / 1000, cx = W / 2, cy = H / 2 + 10, cycle = 7.5, k = Math.floor(t / cycle), u = (t % cycle) / cycle;
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = C.faint; ctx.font = '600 11px "JetBrains Mono", monospace';
    ctx.fillText('ACQUIRE', 24, 28); ctx.fillText('CATALOGUE · GRAPH', cx - 58, 28); ctx.fillText('ANSWER', W - 84, 28);
    for (var i = 0; i < DOCS.length; i++) {                         // documents travel into the library
      var p = ease((u * 1.5) - i * .1), x0 = 24, y0 = 58 + i * 66, x1 = cx - 290, y1 = cy - 23;
      var x = x0 + p * (x1 - x0), y = y0 + p * (y1 - y0), fade = 1 - Math.max(0, (p - .6) / .4);  // shrink and fade into the books
      if (fade > 0.02) {
        ctx.save(); ctx.translate(x + 85, y + 23); var sc = .55 + .45 * fade; ctx.scale(sc, sc); ctx.translate(-85, -23);
        doc(0, 0, DOCS[i][0], DOCS[i][1], fade); ctx.restore();
      }
      if (p > .6 && p < 1) {                                        // a spark travels the last stretch into the library
        var q = (p - .6) / .4, sx = x1 + 170 + q * (cx - 60 - (x1 + 170)), sy = y1 + 23;
        ctx.beginPath(); ctx.arc(sx, sy, 3.5, 0, 7); ctx.fillStyle = C.accent; ctx.shadowColor = C.accent; ctx.shadowBlur = 12; ctx.fill(); ctx.shadowBlur = 0;
      }
    }
    var glow = .4 + .6 * Math.abs(Math.sin(t * 2));
    mark(cx, cy, Math.min(1.2, W / 700), glow);
    var a = ease((u - .5) / .2);                                    // the answer and its receipt
    if (a > 0) {
      var q = Q.length ? Q[k % Q.length] : null, bx = Math.max(cx + 120, W - 360), bw = Math.min(330, W - bx - 16);
      ctx.globalAlpha = a;
      rr(bx, cy - 74, bw, 148, 12); ctx.fillStyle = C.surface; ctx.fill(); ctx.strokeStyle = C.accent; ctx.lineWidth = 1.2; ctx.stroke();
      ctx.fillStyle = C.muted; ctx.font = '12px Inter, system-ui, sans-serif'; ctx.fillText(q ? q.q : '', bx + 14, cy - 50, bw - 28);
      ctx.fillStyle = C.ink; ctx.font = '700 20px Inter, system-ui, sans-serif'; ctx.fillText(q ? q.a : '', bx + 14, cy - 20, bw - 28);
      ctx.fillStyle = C.link; ctx.font = '11px "JetBrains Mono", monospace'; ctx.fillText(q ? q.src : '', bx + 14, cy + 6, bw - 28);
      ctx.fillStyle = C.ok; ctx.font = '600 11px "JetBrains Mono", monospace'; ctx.fillText('✓ receipt ' + (q ? q.rcpt : '') + ' · ML-DSA + Ed25519', bx + 14, cy + 30, bw - 28);
      ctx.fillStyle = C.faint; ctx.fillText('as of ' + (q ? q.asof : '') + ' · your Library Card', bx + 14, cy + 52, bw - 28);
      ctx.globalAlpha = 1;
      ctx.strokeStyle = C.accent; ctx.globalAlpha = .5 * a; ctx.setLineDash([4, 6]); ctx.beginPath(); ctx.moveTo(cx + 80, cy); ctx.lineTo(bx - 6, cy); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
      if (clock && q) { clock.textContent = q.q; }
    }
    if (!reduce) { raf = requestAnimationFrame(frame); }
  }
  function start() { cancelAnimationFrame(raf); t0 = 0; colours(); size(); if (reduce) { t0 = performance.now() - 5200; frame(performance.now()); } else { raf = requestAnimationFrame(frame); } }
  window.addEventListener('resize', function () { size(); });
  document.addEventListener('suci:theme', function () { setTimeout(colours, 30); });
  document.querySelectorAll('[data-replay="lpHero"]').forEach(function (b) { b.addEventListener('click', start); });
  start();
})();
