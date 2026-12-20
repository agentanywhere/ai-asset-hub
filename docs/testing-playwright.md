# Browser tests (Playwright)

The browser suite lives in `frontend/e2e/` and is configured by
`frontend/playwright.config.ts`. It drives the real UI against a running Hub.
A few specs intercept requests with `page.route` (`frontend/e2e/login.spec.ts`,
`frontend/e2e/route-crawler.spec.ts`, `frontend/e2e/version-stamp.spec.ts`, and the visual gate, which
stubs responses to keep screenshots stable); the rest talk to the live API.

## Start a stack

The suite expects the isolated test stack from `scripts/test_stack.sh`: UI on
port 19000, API on port 19001.

```bash
# Community, as CI runs it
AHUB_TEST_EDITION=community ./scripts/test_stack.sh up core
./scripts/test_stack.sh wait core

# Or the enterprise stack with the identity provider and mail catcher
AHUB_TEST_EDITION=enterprise ./scripts/test_stack.sh up idp mail
./scripts/test_stack.sh wait idp mail
```

`frontend/e2e/global.setup.ts` checks `GET /api/health` and the UI before any
test runs, and fails with these commands if either is unreachable.

## Run the suite

```bash
cd frontend
npm ci
npx playwright install --with-deps chromium
PLAYWRIGHT_BASE_URL=http://localhost:19000 \
PLAYWRIGHT_API_URL=http://localhost:19001 \
E2E_ADMIN_PASSWORD='TestStackAdmin9!' \
  npx playwright test
```

| variable | default | meaning |
|---|---|---|
| `PLAYWRIGHT_BASE_URL` | `http://localhost:19000` | UI under test |
| `PLAYWRIGHT_API_URL` | `http://localhost:19001` | API, for setup calls and the health probe |
| `E2E_ADMIN_EMAIL` / `E2E_ADMIN_PASSWORD` | `admin@localhost` / `TestStackAdmin9!` | administrator the journeys sign in as |
| `PLAYWRIGHT_WORKERS` | `1` | worker count. Keep it at 1: with two or more, a Playwright child process can hang after the last test and the JUnit report is never written |
| `PLAYWRIGHT_CHANNEL` | unset (bundled Chromium) | browser channel; the visual gate needs `chrome` |

`npm run test:e2e` is the same as `npx playwright test`;
`npm run test:e2e:report` opens the last HTML report. Reports go to
`frontend/playwright-report/` (HTML, `results.json`, `junit.xml`).

Stop the stack afterwards with `./scripts/test_stack.sh down`.

## Projects

`frontend/playwright.config.ts` defines two projects:

- `chromium`: every spec except the visual gate (journeys per asset type,
  RBAC, audit, login, navigation, rate-limit messages, route and link
  crawlers, hub keys).
- `visual-chrome`: only `frontend/e2e/visual-regression.spec.ts`, run serially in its
  own project so viewport and route fixtures are not shared with journeys.

Run one with `npx playwright test --project=chromium`.

## The visual gate

`frontend/e2e/visual-regression.spec.ts` captures representative pages (login,
dashboard, model, artifact and module lists, model detail, admin profile,
search, governance, and mobile login and dashboard) in light and dark themes
and compares each with the PNG in `e2e/visual-baselines/` at 0% pixel
difference.

- **Local only.** Baselines were captured with system Chrome. Bundled
  Chromium renders differently enough to fail them, so when `CI` is set and
  `PLAYWRIGHT_CHANNEL` is not `chrome` the gate skips itself. CI runs the
  `chromium` journeys only.
- **Compare:** `PLAYWRIGHT_CHANNEL=chrome npx playwright test e2e/visual-regression.spec.ts`
- **Refresh baselines** (only for an intended appearance change, or when the
  masking method itself changes; never to make a failing run pass):
  `AHUB_UPDATE_VISUAL_BASELINES=1 PLAYWRIGHT_CHANNEL=chrome npx playwright test e2e/visual-regression.spec.ts`

### What the gate masks

Values that change between runs are hidden or frozen; the chrome under test
stays visible. The spec's header comment and its `GATE_CSS` constant are the
source of truth; in summary:

| page | hidden or frozen | compared |
|---|---|---|
| login | version stamp, animated hero shapes and backdrop, field values | hero, buttons, input chrome, card |
| dashboard | version, navigation count chips, metric and KPI digits, recent-item names and dates, live analytics series | KPI cards and accents, panel headers, badges (label fixed), sidebar labels, buttons |
| models list | version, navigation counts, search values, pagination, row text (stubbed fixtures), badge labels | table, badges, inputs, buttons, filters |
| model detail | version, navigation counts, server-rendered titles, cards, lineage and values | page shell, badge chrome, buttons |
| admin profile | version, navigation counts, form values, titles and cards | input chrome, buttons, badges |

All pages also disable animations and transitions, hide sidebar icons (their
anti-aliasing varies between Chrome processes), and replace every badge label
with a fixed `STATUS` so badge size and colour are compared but not text.
