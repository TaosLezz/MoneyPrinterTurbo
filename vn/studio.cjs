// Video Studio adapter for MoneyPrinterTurbo. Keep original keyword search and plan.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const root = path.resolve(__dirname, '..');
const config = path.join(root, 'storage/vn-local.json');
const local = fs.existsSync(config) ? JSON.parse(fs.readFileSync(config,'utf8').replace(/^\uFEFF/,'')) : {};
const home = path.resolve(root, local.home || 'storage/vn');
const original = path.resolve(root, local.source || path.join(home,'source'), 'video-studio');
const demo = path.resolve(root, local.assets || path.join(home,'assets'), 'junior.json');
const [cmd, ...args] = process.argv.slice(2);
let program = 'python';
let argv = ['-X', 'utf8', path.resolve(__dirname,'../cli.py'), 'vn'];
if (cmd === 'search' || cmd === 'plan') {
  program = process.execPath;
  argv = [path.join(original,'studio-v2.cjs'), cmd, ...args];
} else if (cmd === 'render') {
  const [story, output] = args;
  if (!story || !output) throw new Error('render junior.json video.mp4');
  const isDemo = fs.existsSync(demo) && fs.readFileSync(story,'utf8') === fs.readFileSync(demo,'utf8');
  argv.push(...(isDemo ? ['--junior'] : ['--story',path.resolve(story)]),'--out',path.resolve(output));
} else if (cmd === 'topic') {
  if (!args[0]) throw new Error('Thiếu chủ đề');
  argv.push('--topic',args[0],...args.slice(1));
} else {
  argv.push('--help');
}
const run = spawnSync(program, argv, {windowsHide:true,stdio:'inherit'});
if (run.error) throw run.error;
process.exitCode = run.status ?? 1;
