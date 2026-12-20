#!/usr/bin/env node

/**
 * A security override must raise the floor without removing the ceiling.
 * An unbounded range can silently select a new major release whose module
 * format or runtime contract is incompatible. Bound ranges (^, ~, exact)
 * keep dependency remediation on the release line that was tested.
 */
const fs = require('node:fs');
const path = require('node:path');

const pkgPath = path.resolve(__dirname, '..', 'package.json');
const pkg = JSON.parse(fs.readFileSync(pkgPath, 'utf8'));

function isUnbounded(spec) {
  if (typeof spec !== 'string') {
    return false;
  }
  const value = spec.trim();
  if (value === '*' || value.toLowerCase() === 'latest') {
    return true;
  }
  if (!/^[><]=?/.test(value)) {
    return false;
  }
  // A second comparator (`>=1.0.0 <2`) provides a ceiling.
  return !/\s+[<>]=?/.test(value);
}

function collect(map, prefix) {
  const found = [];
  if (map == null) {
    return found;
  }
  if (typeof map !== 'object' || Array.isArray(map)) {
    throw new Error(`${prefix} must be an object`);
  }
  for (const [name, spec] of Object.entries(map)) {
    const label = prefix ? `${prefix}.${name}` : name;
    if (spec && typeof spec === 'object' && !Array.isArray(spec)) {
      found.push(...collect(spec, label));
      continue;
    }
    if (isUnbounded(spec)) {
      found.push({ name: label, spec });
    }
  }
  return found;
}

const unbounded = [
  ...collect(pkg.overrides, 'overrides'),
  ...collect(pkg.resolutions, 'resolutions'),
];

if (unbounded.length) {
  console.error('Unbounded npm override/resolution rejected.');
  console.error(
    'A security override should raise the floor without removing the ceiling, because a major version can change module format.',
  );
  for (const item of unbounded) {
    console.error(`  ${item.name}: ${JSON.stringify(item.spec)}`);
  }
  process.exit(1);
}

console.log('Override range check passed: every overrides/resolutions entry is bounded.');
