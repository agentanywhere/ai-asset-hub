/**
 * Next 14.2.35 parses middleware `config`, `runtime`, `preferredRegion` and
 * App Router segment config from the AST. When that parse fails it logs a
 * warning, substitutes defaults, and still exits 0.
 *
 * Sources in next@14.2.35:
 * - packages/next/src/build/analysis/get-page-static-info.ts
 *   (`warnAboutUnsupportedValue`, `warnInvalidValue`, ignored `regions`)
 * - packages/next/src/build/analysis/extract-const-value.ts
 *   (`UnsupportedValueError` messages)
 * - next-swc NextSourceConfigParsingIssue / NextSegmentConfigParsingIssue
 *
 * Re-checked against next@15.5.28: the "can't recognize the exported", "default
 * config will be used instead", invalid-page-config and extract-const-value
 * messages are still warning-only, and the SWC binary still carries the
 * segment-config parsing messages. Next 15 turns an invalid middleware config
 * into a hard build failure (process.exit(1)) and honours `regions`, so the
 * "regions was ignored" and "Unable to parse config export" patterns no longer
 * occur; they are kept so a rollback to Next 14 stays covered.
 */

const DISCARDED_STATIC_CONFIG_PATTERNS = [
  /can't recognize the exported/i,
  /default config will be used instead/i,
  /default runtime will be used instead/i,
  /The `regions` config was ignored/,
  /Unable to parse config export in source file/,
  /The exported configuration object in a source file need to have a very specific format/,
  /The exported config object must contain an variable initializer/,
  /The exported segment runtime option must contain an variable initializer/,
  /docs\/messages\/invalid-page-config/,
  /Unknown identifier "[^"]+" at "/,
  /Unsupported spread operator in the (Array|Object) Expression/,
  /Unsupported template literal with expressions/,
  /Unsupported key type "[^"]+" in the Object Expression/,
  /Unsupported node type "[^"]+"/,
];

function excerptAround(text, index) {
  const start = text.lastIndexOf('\n', Math.max(0, index - 1));
  const from = start === -1 ? 0 : start + 1;
  const lines = text.slice(from).split('\n').slice(0, 6);
  return lines.join('\n').trimEnd();
}

function findDiscardedStaticConfig(text) {
  for (const pattern of DISCARDED_STATIC_CONFIG_PATTERNS) {
    const match = pattern.exec(text);
    if (match && match.index !== undefined) {
      return {
        pattern: String(pattern),
        excerpt: excerptAround(text, match.index),
      };
    }
  }
  return null;
}

module.exports = {
  DISCARDED_STATIC_CONFIG_PATTERNS,
  findDiscardedStaticConfig,
};
