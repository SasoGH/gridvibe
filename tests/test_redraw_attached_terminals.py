"""Redrawing a grid that mixes terminals with panes that hold no xterm.

An explorer pane is marked `_attached` like a terminal, but has no `term`. The
real `redrawAttachedTerminals()` is lifted out of ``terminals.js`` and run in
Node, and what is pinned is that such a pane is passed over: the terminals
after it still get their fit, repaint and forced resize.
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parent.parent
TERMINALS_JS = REPO_ROOT / "web" / "static" / "js" / "terminals.js"

NODE = shutil.which("node")

HARNESS = """
const source = require('fs').readFileSync(__TERMINALS_JS__, 'utf8');
const start = source.indexOf('async function redrawAttachedTerminals(');
const end = source.indexOf('async function redrawAttachedTerminalsLikeFullscreen(');
const calls = { fitted: [], repainted: [], resized: [] };
const terminal = index => ({
    _attached: true,
    term: { rows: 20, refresh: () => calls.repainted.push(index) }
});
const explorer = () => ({ _attached: true, _explorerMode: 'directory' });
const terminals = __KINDS__.map((kind, index) => (
    kind === 'terminal' ? terminal(index) : explorer()
));
const redraw = new Function(
    'terminals', 'waitForAnimationFrames', 'scheduleFit', 'fitTerminal', 'emitTerminalResize',
    `${source.slice(start, end)}; return redrawAttachedTerminals;`
)(
    terminals,
    async () => {},
    () => {},
    index => { if (terminals[index].term) calls.fitted.push(index); },
    (index, force) => { if (force && terminals[index].term) calls.resized.push(index); }
);
redraw(terminals.map((_, index) => index), { forceResize: true })
    .then(() => process.stdout.write(JSON.stringify(calls)));
"""


@unittest.skipUnless(NODE, "Node.js is required for the terminal redraw tests")
class RedrawAttachedTerminalsTestCase(unittest.TestCase):
    def _redraw(self, kinds):
        script = HARNESS.replace("__TERMINALS_JS__", json.dumps(str(TERMINALS_JS))).replace(
            "__KINDS__", json.dumps(kinds)
        )
        with TemporaryDirectory() as script_dir:
            script_path = Path(script_dir) / "harness.js"
            script_path.write_text(script, encoding="utf-8")
            completed = subprocess.run(
                [NODE, str(script_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
        if completed.returncode != 0:
            self.fail(f"node harness failed:\n{completed.stderr}")
        return json.loads(completed.stdout)

    def test_terminals_after_an_explorer_pane_are_still_redrawn(self):
        calls = self._redraw(["explorer", "terminal", "terminal"])
        self.assertEqual(calls, {"fitted": [1, 2], "repainted": [1, 2], "resized": [1, 2]})

    def test_a_grid_of_only_explorer_panes_redraws_nothing(self):
        calls = self._redraw(["explorer", "explorer"])
        self.assertEqual(calls, {"fitted": [], "repainted": [], "resized": []})


if __name__ == "__main__":
    unittest.main()
