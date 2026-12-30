/* Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
   The WebGL explorer. It only draws: the nodes, edges, labels, types, degrees and group counts come from the console's own feed of the
   server's answer, already counted over what the person may read, and nothing here asks for more than the server gave. sigma.js renders,
   graphology holds the graph, ForceAtlas2 runs in a web worker. Colours are read from the console's CSS variables, so every theme works. */
(function () {
  'use strict';
  var root = document.getElementById('explorer');
  if (!root || !window.Sigma || !window.graphology) { return; }
  var cfg = root.dataset, statusEl = document.getElementById('explorer-status'), side = document.getElementById('explorer-side');
  var Graph = window.graphology.Graph || window.graphology;
  var graph = new Graph({ multi: false, type: 'directed' });
  var PPN = 10, PPE = 3, MAX_ROUNDS = 400;
  var palette = ['--d-link', '--d-accent', '--d-ok', '--d-market-violet', '--d-world-teal', '--d-warn', '--d-neg', '--d-cap-violet'];
  var typeColour = {}, typeCount = 0, colours = {}, selected = null;

  // -------------------------------------------------------------------------------------------------------------------- colours
  // a theme variable may be any CSS colour; a canvas turns it into the rgb(a) sigma reads
  var probe = document.createElement('canvas').getContext('2d');
  function css(name, fallback) {
    var raw = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    if (!raw) { return fallback; }
    probe.fillStyle = '#000'; probe.fillStyle = raw;
    return probe.fillStyle;
  }
  function readColours() {
    colours = { ink: css('--d-ink', 'currentColor'), muted: css('--d-muted', 'gray'), edge: css('--d-border', 'gray'), accent: css('--d-accent', 'orange'),
                group: css('--d-faint', 'gray'), bg: css('--d-bg-2', 'transparent'), type: palette.map(function (v) { return css(v, 'gray'); }) };
  }
  function colourOf(types) {
    var t = types && types.length ? types[0] : '';
    if (!t) { return colours.group; }
    if (!(t in typeColour)) { typeColour[t] = typeCount++ % palette.length; }
    return colours.type[typeColour[t]];
  }
  function recolour() {
    readColours();
    graph.forEachNode(function (n, a) { graph.setNodeAttribute(n, 'color', a.kind === 'group' ? colours.group : colourOf(a.types)); });
    graph.forEachEdge(function (e) { graph.setEdgeAttribute(e, 'color', colours.edge); });
    if (renderer) { renderer.setSetting('labelColor', { color: colours.ink }); renderer.refresh(); }
  }

  // ---------------------------------------------------------------------------------------------------------------------- data
  function say(text, bad) { statusEl.textContent = text; statusEl.classList.toggle('is-error', !!bad); }
  function url(base, params) {
    var q = Object.keys(params).filter(function (k) { return params[k] !== '' && params[k] != null; })
      .map(function (k) { return encodeURIComponent(k) + '=' + encodeURIComponent(params[k]); }).join('&');
    return base + (q ? '?' + q : '');
  }
  function fetchJson(u) {
    return fetch(u, { credentials: 'same-origin', headers: { Accept: 'application/json' } }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (b) {
        if (!r.ok) { throw new Error(b.detail || 'The server did not answer this.'); }
        return b;
      });
    });
  }
  function shortName(iri) { var m = /[#/:]([^#/:]+)\/?$/.exec(iri); return m ? m[1] : iri; }
  // the Shelf and the Time Machine's pair go with every question the page asks
  function scoped(params) {
    params.shelf = cfg.shelf; params.validAt = cfg.validAt; params.knownAt = cfg.knownAt;
    return params;
  }
  function sizeOf(degree) { return 4 + Math.min(14, Math.log2(1 + degree) * 2.2); }

  function addNode(n, near) {
    if (graph.hasNode(n.iri)) { return false; }
    var x = Math.random() * 2 - 1, y = Math.random() * 2 - 1;
    if (near && graph.hasNode(near)) { x = graph.getNodeAttribute(near, 'x') + (Math.random() - .5) * 2; y = graph.getNodeAttribute(near, 'y') + (Math.random() - .5) * 2; }
    graph.addNode(n.iri, { x: x, y: y, label: n.label || shortName(n.iri), size: sizeOf(n.degreeInScope), color: colourOf(n.types), kind: 'node',
                           types: n.types || [], degree: n.degreeInScope, iri: n.iri });
    return true;
  }
  function addEdge(e) {
    if (!graph.hasNode(e.source) || !graph.hasNode(e.target) || e.source === e.target) { return; }
    var key = e.source + ' > ' + e.target;
    if (graph.hasEdge(key)) { var p = graph.getEdgeAttribute(key, 'predicates'); if (p.indexOf(e.predicate) < 0) { p.push(e.predicate); } return; }
    graph.addEdgeWithKey(key, e.source, e.target, { size: 1.2, color: colours.edge, predicates: [e.predicate], type: 'arrow' });
  }
  function groupKey(parent, id) { return 'group ' + parent + ' ' + id; }
  function addGroup(g) {
    var key = groupKey(g.parent, g.groupId);
    if (graph.hasNode(key) || !graph.hasNode(g.parent)) { return; }
    var px = graph.getNodeAttribute(g.parent, 'x'), py = graph.getNodeAttribute(g.parent, 'y');
    graph.addNode(key, { x: px + (Math.random() - .5) * 2, y: py + (Math.random() - .5) * 2, label: (g.type ? shortName(g.type) : 'untyped') + ' ×' + g.count,
                         size: sizeOf(g.count) + 2, color: colours.group, kind: 'group', parent: g.parent, groupId: g.groupId, type: g.type, count: g.count, cursor: null });
    graph.addEdgeWithKey(key + ' edge', g.parent, key, { size: 1.2, color: colours.edge, predicates: [], type: 'line' });
  }
  function merge(data, near) {
    (data.nodes || []).forEach(function (n) { addNode(n, near); });
    (data.edges || []).forEach(addEdge);
    (data.groups || []).forEach(addGroup);
    count(); list(); layout.start();
  }
  function count() {
    var groups = 0; graph.forEachNode(function (n, a) { if (a.kind === 'group') { groups++; } });
    document.getElementById('explorer-count').textContent = (graph.order - groups) + ' nodes, ' + (graph.size - groups) + ' edges' + (groups ? ', ' + groups + ' groups' : '');
  }
  function list() {
    var body = document.getElementById('explorer-rows');
    if (!body) { return; }
    body.textContent = '';
    graph.forEachNode(function (k, a) {
      var tr = document.createElement('tr');
      [a.kind === 'group' ? a.label : a.label, a.kind === 'group' ? '' : a.iri, a.kind === 'group' ? (a.type || '') : a.types.join(', '),
       a.kind === 'group' ? String(a.count) : String(a.degree)].forEach(function (t) { var td = document.createElement('td'); td.textContent = t; tr.appendChild(td); });
      body.appendChild(tr);
    });
  }

  // ----------------------------------------------------------------------------------------------------------------- the layout
  // ForceAtlas2 in a worker: matrices out, moved nodes back, one iteration per message, until it has run its rounds or is paused
  var layout = (function () {
    var worker = null, running = false, rounds = 0, index = [], button = document.getElementById('explorer-layout');
    function matrices() {
      var nodes = new Float32Array(graph.order * PPN), edges = new Float32Array(graph.size * PPE), pos = {}, j = 0;
      index = [];
      graph.forEachNode(function (k, a) {
        pos[k] = j; index.push(k);
        nodes.set([a.x, a.y, 0, 0, 0, 0, 1, 1, a.size || 1, 0], j); j += PPN;
      });
      j = 0;
      graph.forEachEdge(function (e, a, s, t) {
        nodes[pos[s] + 6] += 1; nodes[pos[t] + 6] += 1;
        edges.set([pos[s], pos[t], 1], j); j += PPE;
      });
      return { nodes: nodes, edges: edges };
    }
    function settings() {
      var n = graph.order;
      return { linLogMode: false, outboundAttractionDistribution: false, adjustSizes: false, edgeWeightInfluence: 1, scalingRatio: n > 100 ? 10 : 2,
               strongGravityMode: false, gravity: 1, slowDown: 1 + Math.log(n + 1), barnesHutOptimize: n > 200, barnesHutTheta: 0.5 };
    }
    function ask(first, m) {
      var msg = { settings: settings(), nodes: m.nodes.buffer }, transfer = [m.nodes.buffer];
      if (first) { msg.edges = m.edges.buffer; transfer.push(m.edges.buffer); }
      worker.postMessage(msg, transfer);
    }
    function start() {
      stop(); if (!graph.order) { return; }
      worker = new Worker(cfg.worker); running = true; rounds = 0; button.textContent = 'Pause layout';
      var m = matrices();
      worker.onmessage = function (ev) {
        if (!running) { return; }
        var f = new Float32Array(ev.data.nodes);
        graph.updateEachNodeAttributes(function (k, a) { var i = index.indexOf(k); if (i >= 0) { a.x = f[i * PPN]; a.y = f[i * PPN + 1]; } return a; });
        if (++rounds >= MAX_ROUNDS) { stop(); return; }
        m = { nodes: f };
        ask(false, m);
      };
      worker.onerror = function () { stop(); };
      ask(true, m);
    }
    function stop() { running = false; if (worker) { worker.terminate(); worker = null; } if (button) { button.textContent = 'Run layout'; } }
    if (button) { button.addEventListener('click', function () { if (running) { stop(); } else { start(); } }); }
    return { start: start, stop: stop };
  })();

  // ---------------------------------------------------------------------------------------------------------------- rendering
  var renderer = null;
  function details(k) {
    side.textContent = '';
    var a = graph.getNodeAttributes(k);
    var h = document.createElement('h3'); h.textContent = a.label; side.appendChild(h);
    if (a.kind === 'group') {
      var p = document.createElement('p'); p.className = 'muted small';
      p.textContent = a.count + ' leaves' + (a.type ? ' of type ' + a.type : ' without a type') + '. Click the group again to open the next ' + Math.min(a.count, 200) + '.';
      side.appendChild(p); return;
    }
    var dl = document.createElement('dl');
    function row(t, v, href) {
      var dt = document.createElement('dt'); dt.textContent = t; var dd = document.createElement('dd');
      if (href) { var an = document.createElement('a'); an.href = href; an.textContent = v; dd.appendChild(an); } else { dd.textContent = v; }
      dl.appendChild(dt); dl.appendChild(dd);
    }
    row('IRI', a.iri, url(cfg.node, scoped({ iri: a.iri })));
    row('Types', a.types.length ? a.types.join(', ') : 'none');
    row('Edges you can see', String(a.degree));
    side.appendChild(dl);
    var b = document.createElement('button'); b.type = 'button'; b.className = 'btn-pill btn-ghost btn-sm'; b.textContent = 'Show its neighbours';
    b.addEventListener('click', function () { load(a.iri, 1, a.iri); });
    side.appendChild(b);
  }
  function openGroup(k) {
    var g = graph.getNodeAttributes(k);
    say('Opening ' + g.label + '…');
    fetchJson(url(cfg.expand, scoped({ iri: g.parent, group: g.groupId, cursor: g.cursor, limit: 200 }))).then(function (page) {
      (page.nodes || []).forEach(function (n) { addNode(n, g.parent); });
      (page.edges || []).forEach(addEdge);
      var left = g.count - (page.nodes || []).length;
      if (page.next && left > 0) {
        graph.mergeNodeAttributes(k, { count: left, cursor: page.next, label: (g.type ? shortName(g.type) : 'untyped') + ' ×' + left });
      } else { graph.dropNode(k); selected = null; side.textContent = ''; }
      say('Showing ' + (graph.order) + ' nodes' + (page.truncated ? '; the server cut this page short.' : '.'));
      count(); list(); layout.start();
    }).catch(function (e) { say(e.message, true); });
  }
  function draw() {
    renderer = new window.Sigma(graph, root, { renderEdgeLabels: false, labelColor: { color: colours.ink }, defaultEdgeType: 'arrow', labelRenderedSizeThreshold: 6,
                                               zIndex: true, allowInvalidContainer: false });
    renderer.on('clickNode', function (ev) {
      var a = graph.getNodeAttributes(ev.node);
      selected = ev.node; details(ev.node);
      if (a.kind === 'group') { openGroup(ev.node); }
    });
    renderer.on('clickStage', function () { selected = null; side.textContent = ''; });
    var fit = document.getElementById('explorer-fit');
    if (fit) { fit.addEventListener('click', function () { renderer.getCamera().animatedReset(); }); }
  }
  function load(iri, hops, near) {
    say('Loading…');
    fetchJson(url(cfg.feed, scoped({ iri: iri, hops: hops, limit: cfg.limit }))).then(function (data) {
      merge(data, near);
      say('Showing ' + (graph.order) + ' nodes' + (data.truncated ? '. The picture was cut short; raise the limit, or start from a node nearer the one you want.' : '.'));
    }).catch(function (e) { say(e.message, true); });
  }

  readColours();
  draw();
  if (cfg.iri) { load(cfg.iri, cfg.hops, null); }
  // the Librarian's "Show in graph": a fresh picture from that node
  window.suciExplore = function (iri) { layout.stop(); graph.clear(); side.textContent = ''; load(iri, 1, null); };
  // a theme change moves the variables; read them again
  new MutationObserver(recolour).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class', 'style'] });
})();
