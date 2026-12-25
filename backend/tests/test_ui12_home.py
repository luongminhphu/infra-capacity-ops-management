"""UI12 P1: one word per deadline (row and verdict) and Vietnamese vCenter alarm names on the home page."""
import os
import shutil
import subprocess

HOME_JS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "js", "views", "home.js"))

RUNNER = r"""
const assert = require('assert'), vm = require('vm');
const src = require('fs').readFileSync(process.argv[process.argv.length - 1], 'utf8');
const ui = require('fs').readFileSync(process.argv[process.argv.length - 1].replace('views/home.js', 'ui.js'), 'utf8');
const pick = (re) => src.match(re)[0];
const ctx = vm.createContext({ assert });
vm.runInContext([pick(/const agWord = [\s\S]*?;\n/), ui.match(/const UI_ALARMS[\s\S]*?const uiAlarmName = .*\n/)[0], pick(/const HOME_ALARM_RE = .*\n/), pick(/const homePct = .*\n/),
  pick(/function homeCleanTitle[\s\S]*?\n}\n/)].join('') + `
  assert.strictEqual(agWord({ daysLeft: -1, tone: 'crit' }), 'Quá hạn');
  assert.strictEqual(agWord({ daysLeft: 0, tone: 'crit', kind: 'drill', detail: 'chưa diễn tập' }), 'Chưa diễn tập');
  assert.strictEqual(agWord({ daysLeft: 0, tone: 'crit', kind: 'opex' }), 'Đến hạn hôm nay');
  assert.strictEqual(agWord({ daysLeft: 6, tone: 'bad' }), 'Sắp đến hạn');
  assert.strictEqual(agWord({ daysLeft: 40, tone: 'warn' }), 'Sắp tới');
  assert.strictEqual(homeCleanTitle('Alarm Datastore usage on disk — DS-01'), 'Cảnh báo vCenter “Datastore sắp đầy” — DS-01');
  assert.strictEqual(homeCleanTitle('Alarm Khác — DS-01'), 'Alarm Khác — DS-01');
`, ctx);
"""


def test_deadline_word_and_alarm_names():
    node = shutil.which("node")
    assert node, "node is required"
    p = subprocess.run([node, "-e", RUNNER, "--", HOME_JS], capture_output=True, timeout=30)
    assert p.returncode == 0, p.stderr.decode()
