'use strict';

const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const { test } = require('node:test');
const { qaTarget } = require('./qa.cjs');

const root = resolve(__dirname, '../../../..');

test('каждая сборка V2 получает свою папку QA и SHA-256 проверяемого HTML', () => {
  for (const [buildType, input] of [
    ['staged', 'design/exports/Oma-Kodi-v2/index.html'],
    ['standalone', 'design/exports/Oma-Kodi-v2.html'],
  ]) {
    const file = resolve(root, input);
    const target = qaTarget(input);
    assert.equal(target.file, file);
    assert.equal(target.out, resolve(root, 'build/landing-v2/qa', buildType));
    assert.deepEqual(target.metadata, {
      input, buildType, sha256: createHash('sha256').update(readFileSync(file)).digest('hex'),
    });
    if (buildType === 'staged') assert.deepEqual(qaTarget(), target);
  }
});

test('другая версия не может перезаписать результаты V2', () => {
  assert.throws(() => qaTarget('design/exports/Oma-Kodi-v3-preview.html'), /Ожидается/);
  assert.throws(() => qaTarget('../index.html'));
});
