#!/usr/bin/env node

/**
 * Keep each top-level components directory assigned to a Jest coverage scope.
 * New directories must be classified here and in collectCoverageFrom so an
 * extraction cannot silently change the coverage denominator.
 */
const fs = require('node:fs');
const path = require('node:path');

const frontend = path.resolve(__dirname, '..');
const components = path.join(frontend, 'components');
const config = fs.readFileSync(path.join(frontend, 'jest.config.js'), 'utf8');
const expected = new Set(['__tests__', 'asset', 'ui']);
const requiredPatterns = ['components/**/*.{ts,tsx}', '!**/__tests__/**'];

const actual = fs.readdirSync(components, { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => entry.name)
  .sort();
const unknown = actual.filter((name) => !expected.has(name));
const missingPatterns = requiredPatterns.filter(
  (pattern) => !config.includes(`'${pattern}'`),
);

if (unknown.length || missingPatterns.length) {
  console.error('Jest component coverage scope check failed.');
  if (unknown.length) {
    console.error(`Unclassified top-level component directories: ${unknown.join(', ')}`);
  }
  if (missingPatterns.length) {
    console.error(`Directories missing from collectCoverageFrom: ${missingPatterns.join(', ')}`);
  }
  process.exit(1);
}

console.log(`Jest component coverage scopes classified: ${actual.join(', ')}`);
