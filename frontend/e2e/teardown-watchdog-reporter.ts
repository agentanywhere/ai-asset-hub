import { spawnSync } from 'node:child_process';
import type {
  FullConfig,
  FullResult,
  Reporter,
  Suite,
  TestCase,
  TestResult,
} from '@playwright/test/reporter';

/**
 * After every test has a final result, Playwright must still stop workers, run
 * global teardown, and flush reporters. With two or more workers this repo has
 * been observed to sit forever in the runner event loop (uv_run / kevent) with
 * one `playwright/lib/common/process.js` worker still alive, so JUnit is never
 * written. This reporter does not kill a live test. It starts a timer only when
 * every test has already finished, then fails non-zero and names leftover
 * processes if the run has not called `onEnd` within the grace period.
 *
 * Grace is PLAYWRIGHT_TEARDOWN_GRACE_MS. Default 15000 was set from workers=1
 * measurements on this repo: last test-end to onEnd was 226ms (2 tests) and
 * 102ms (73 tests including visual). Do not treat a truncated SIGKILL of a
 * still-running test as success.
 */
const DEFAULT_GRACE_MS = 15_000;

function isFinalAttempt(test: TestCase, result: TestResult): boolean {
  if (result.status === 'skipped' || result.status === 'passed') {
    return true;
  }
  return result.retry >= (test.retries ?? 0);
}

function listDescendants(rootPid: number): string[] {
  const ps = spawnSync('ps', ['-ax', '-o', 'pid=,ppid=,command='], {
    encoding: 'utf8',
  });
  if (ps.status !== 0 || !ps.stdout) {
    return [`ps failed: status=${ps.status} ${ps.stderr ?? ''}`.trim()];
  }
  const rows = ps.stdout
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const m = line.match(/^(\d+)\s+(\d+)\s+(.*)$/);
      if (!m) {
        return null;
      }
      return { pid: Number(m[1]), ppid: Number(m[2]), command: m[3] };
    })
    .filter((row): row is { pid: number; ppid: number; command: string } => row !== null);

  const byParent = new Map<number, typeof rows>();
  for (const row of rows) {
    const list = byParent.get(row.ppid) ?? [];
    if (row.command.startsWith('ps ')) {
      continue;
    }
    list.push(row);
    byParent.set(row.ppid, list);
  }

  const out: string[] = [];
  const stack = [rootPid];
  const seen = new Set<number>();
  while (stack.length) {
    const pid = stack.pop()!;
    if (seen.has(pid)) {
      continue;
    }
    seen.add(pid);
    for (const child of byParent.get(pid) ?? []) {
      out.push(`${child.pid} ppid=${child.ppid} ${child.command}`);
      stack.push(child.pid);
    }
  }
  return out;
}

function describePids(pids: number[]): string[] {
  const lines: string[] = [];
  for (const pid of pids.slice(0, 8)) {
    const info = spawnSync(
      'ps',
      ['-p', String(pid), '-o', 'pid=,ppid=,stat=,wchan=,command='],
      { encoding: 'utf8' },
    );
    lines.push((info.stdout || info.stderr || `pid ${pid} vanished`).trim());
  }
  return lines;
}

export default class TeardownWatchdogReporter implements Reporter {
  private expected = 0;
  private finished = new Set<string>();
  private timer: ReturnType<typeof setTimeout> | undefined;
  private ended = false;
  private armedAt: number | undefined;
  private graceMs = DEFAULT_GRACE_MS;

  onBegin(_config: FullConfig, suite: Suite): void {
    this.expected = suite.allTests().length;
    const raw = process.env.PLAYWRIGHT_TEARDOWN_GRACE_MS;
    if (raw !== undefined && raw !== '') {
      const parsed = Number(raw);
      if (Number.isFinite(parsed) && parsed > 0) {
        this.graceMs = parsed;
      }
    }
  }

  onTestEnd(test: TestCase, result: TestResult): void {
    if (!isFinalAttempt(test, result)) {
      return;
    }
    this.finished.add(test.id);
    if (this.expected > 0 && this.finished.size >= this.expected) {
      this.arm();
    }
  }

  onEnd(_result: FullResult): void {
    this.ended = true;
    if (this.timer) {
      clearTimeout(this.timer);
      this.timer = undefined;
    }
    if (this.armedAt !== undefined) {
      const waited = Date.now() - this.armedAt;
      console.log(
        `[playwright-teardown-watchdog] onEnd ${waited}ms after all ${this.expected} tests finished (grace ${this.graceMs}ms)`,
      );
    }
  }

  private arm(): void {
    if (this.timer || this.ended) {
      return;
    }
    this.armedAt = Date.now();
    this.timer = setTimeout(() => {
      if (this.ended) {
        return;
      }
      const leftover = listDescendants(process.pid);
      const pids = leftover
        .map((line) => Number(line.split(/\s+/, 1)[0]))
        .filter((n) => Number.isFinite(n));
      const stacks = describePids(pids);
      const hangHint =
        process.env.AHUB_PLAYWRIGHT_HANG_AFTER_TESTS === '1'
          ? 'AHUB_PLAYWRIGHT_HANG_AFTER_TESTS=1 global teardown is blocking by design'
          : leftover.some((line) => line.includes('process.js'))
            ? 'playwright/lib/common/process.js worker still alive (dispatcher waiting for worker shutdown)'
            : leftover.length
              ? 'child processes still listed below'
              : 'runner event loop still running with no child processes listed';

      console.error(
        [
          `PLAYWRIGHT_TEARDOWN_HANG: ${this.expected} tests reported complete, but Playwright did not shut down within ${this.graceMs}ms.`,
          `Cause: ${hangHint}.`,
          'This is a teardown hang, not a test failure. JUnit may be missing. Failing non-zero.',
          'Processes still running under the Playwright runner:',
          leftover.length ? leftover.join('\n') : '(none listed; runner itself has not exited)',
          ...stacks,
        ].join('\n'),
      );
      process.exit(2);
    }, this.graceMs);
  }
}
