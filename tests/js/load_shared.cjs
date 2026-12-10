// Loads the pure, DOM-free display/stats functions straight out of
// project/frontend/shared.js -- the actual file served to the browser,
// not a hand-copied re-implementation that could silently drift from it.
// Only the block between the NPE_TESTABLE_PURE_START/END sentinels is
// extracted, so this never has to stub document/window to make the rest
// of the file's page-load side effects (nav, reveal animations, Chart.js
// plugin registration) safe to execute outside a browser.
const fs = require('fs');
const path = require('path');

function loadShared() {
  const file = path.join(__dirname, '..', '..', 'project', 'frontend', 'shared.js');
  const text = fs.readFileSync(file, 'utf8');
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
  const body = text.slice(start, endMarker);
  const factory = new Function(
    `${body}\nreturn { npeScale, npeUnitMul, npeAbbrev, npeFormat, npeStats, NPE_NAIRA_THOUSANDS };`
  );
  return factory();
}

module.exports = { loadShared };
