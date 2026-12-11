// Loads the pure, DOM-free display/stats functions straight out of the
// actual files served to the browser (project/frontend/npe-units.js and
// the NPE_TESTABLE_PURE-bounded block of shared.js), not a hand-copied
// re-implementation that could silently drift from them. The shared.js
// slice avoids having to stub document/window to make the rest of that
// file's page-load side effects (nav, reveal animations, Chart.js plugin
// registration) safe to execute outside a browser. npe-units.js has no
// such side effects, so it's loaded wholesale.
const fs = require('fs');
const path = require('path');

function sliceSharedStats(text) {
  const startMarker = text.indexOf('/* === NPE_TESTABLE_PURE_START ===');
  const endMarker = text.indexOf('/* === NPE_TESTABLE_PURE_END ===');
  if (startMarker === -1 || endMarker === -1 || endMarker < startMarker) {
    throw new Error('shared.js: NPE_TESTABLE_PURE_START/END sentinels not found -- did they get edited/removed?');
  }
  // Skip past the end of the START sentinel's own comment block (`*/`),
  // not just the marker word, so that comment's prose isn't included in
  // the code handed to `new Function`. Stop right at the END sentinel's
  // opening `/*`, same reasoning in reverse.
  const start = text.indexOf('*/', startMarker) + 2;
  return text.slice(start, endMarker);
}

function loadShared() {
  const frontend = path.join(__dirname, '..', '..', 'project', 'frontend');
  const unitsSrc = fs.readFileSync(path.join(frontend, 'npe-units.js'), 'utf8');
  const statsSrc = sliceSharedStats(fs.readFileSync(path.join(frontend, 'shared.js'), 'utf8'));
  const factory = new Function(
    `${unitsSrc}\n${statsSrc}\nreturn { npeScale, npeUnitMul, npeAbbrev, npeFormat, npeStats, npeExpectedLagDays, npeFreshness, NPE_NAIRA_THOUSANDS };`
  );
  return factory();
}

module.exports = { loadShared };
