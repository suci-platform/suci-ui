/* Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
   The ForceAtlas2 layout's web worker. The algorithm is graphology-layout-forceatlas2's own worker body (vendored, MIT); this file only
   hands it a scope to define itself in. The page sends it the node and edge matrices and gets the moved nodes back. */
var module = { exports: null };
importScripts('/static/vendor/forceatlas2/webworker.js');
module.exports();
