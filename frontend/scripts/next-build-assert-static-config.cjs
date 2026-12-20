#!/usr/bin/env node
/**
 * Run `next build` and fail if Next discarded a statically parsed config field.
 * Invoked from frontend/Dockerfile so the shipping image cannot skip this.
 */
const { spawn } = require('node:child_process');
const path = require('node:path');

const { findDiscardedStaticConfig } = require('../lib/next-discarded-static-config');

const frontendRoot = path.resolve(__dirname, '..');
const nextBin = require.resolve('next/dist/bin/next', { paths: [frontendRoot] });

function failDiscarded(hit) {
  process.stderr.write(
    '\nERROR: Next discarded a statically parsed config field and would have ' +
      'substituted defaults (including the auth matcher).\n',
  );
  process.stderr.write(`${hit.excerpt}\n`);
  process.exit(1);
}

let collected = '';
const child = spawn(process.execPath, [nextBin, 'build', ...process.argv.slice(2)], {
  cwd: frontendRoot,
  env: process.env,
  stdio: ['inherit', 'pipe', 'pipe'],
});

child.stdout.on('data', (chunk) => {
  collected += chunk;
  process.stdout.write(chunk);
});
child.stderr.on('data', (chunk) => {
  collected += chunk;
  process.stderr.write(chunk);
});

child.on('error', (err) => {
  process.stderr.write(`ERROR: failed to start next build: ${err.message}\n`);
  process.exit(1);
});

child.on('close', (code, signal) => {
  const hit = findDiscardedStaticConfig(collected);
  if (hit) failDiscarded(hit);
  if (signal) {
    process.stderr.write(`ERROR: next build terminated by signal ${signal}\n`);
    process.exit(1);
  }
  process.exit(code ?? 1);
});
