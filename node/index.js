import { spawn } from 'node:child_process';
import { resolve as resolvePath } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));

function run(image, header, { python, signal }) {
  if (!(image instanceof Uint8Array)) throw new TypeError('Expected JPEG or PNG bytes');
  const interpreter = python ?? process.env.CARD_LAYOUT_PYTHON ?? process.env.TABLETOP_PYTHON
    ?? (process.platform === 'win32' ? 'python' : 'python3');
  const exe = /[\\/]/.test(interpreter) ? resolvePath(interpreter) : interpreter;
  const input = Buffer.from(JSON.stringify(header) + '\n');
  return new Promise((resolve, reject) => {
    const child = spawn(exe, ['-B', '-m', 'card_layout.bridge'], {
      cwd: root, windowsHide: true, signal, stdio: ['pipe', 'pipe', 'pipe']
    });
    const output = [];
    let error = '';
    child.stdout.on('data', chunk => output.push(chunk));
    child.stderr.setEncoding('utf8').on('data', text => { error = (error + text).slice(-4096); });
    child.on('error', reject);
    child.on('close', code => {
      if (code !== 0) return reject(new Error(error.trim() || 'Card Layout failed'));
      try { resolve(JSON.parse(Buffer.concat(output).toString('utf8'))); }
      catch (e) { reject(e); }
    });
    child.stdin.on('error', e => { if (e.code !== 'EPIPE') reject(e); });
    child.stdin.write(input);
    child.stdin.end(image);
  });
}

export function markers(image, options = {}) {
  return run(image, { action: 'markers' }, options);
}

export async function analyze(image, options = {}) {
  const { tagMm, cardMm, lens, expectedCount, align, rotate, pixelsPerMm, images = true } = options;
  const request = { tag_mm: tagMm, card_mm: cardMm, lens, expected_count: expectedCount,
    align, rotate, pixels_per_mm: pixelsPerMm };
  const result = await run(image, { action: 'analyze', options: request, images }, options);
  const { cards, player_marker: playerMarker, board_markers: boardMarkers } = result.placements;
  if (images) {
    result.board = Buffer.from(result.board, 'base64');
    for (const id of Object.keys(result.crops)) result.crops[id] = Buffer.from(result.crops[id], 'base64');
  }
  return { ...result, cards, playerMarker, boardMarkers };
}
