import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import { analyze, markers } from '@doirun/card-layout';

const photo = await readFile(new URL('../examples/table.png', import.meta.url));
test('public imports accept bytes and return PNG buffers and coordinates', async () => {
  const result = await analyze(photo);
  assert.equal(result.cards.length, 20);
  assert.equal(result.playerMarker.id, 42);
  assert.deepEqual(result.boardMarkers.map(m => m.id), [21, 22, 23, 24]);
  assert.ok(Buffer.isBuffer(result.board));
  for (const card of result.cards) {
    assert.equal(result.crops[card.id].toString('ascii',1,4), 'PNG');
    assert.equal(card.board_center_px.length, 2);
    for (const [axis, mm] of card.center_mm.entries()) {
      assert.ok(Math.abs(mm * result.placements.pixels_per_mm - card.board_center_px[axis]) < 0.03);
    }
  }
  const found = await markers(photo);
  assert.equal(found.markers.length, 5);
  const light = await analyze(photo, { images: false, align: [21, 24] });
  assert.equal(light.board, undefined);
  assert.equal(light.crops, undefined);
  assert.deepEqual(light.playerMarker.center_px, result.playerMarker.center_px);
  await assert.rejects(analyze(Buffer.from('bad image')), /JPEG or PNG/);
});
