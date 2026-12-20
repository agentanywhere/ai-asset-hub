# Support and community

Where to go with a question, a bug, an idea or a vulnerability.

## Before you ask

Most questions are answered in the [FAQ](FAQ.md),
[Troubleshooting](TROUBLESHOOTING.md) or the [documentation map](README.md).
Check that what you see is not the edition boundary: an HTTP 403 with
`This feature requires the Commercial Edition` is intended behaviour in
Community.

## Report a bug

Open an issue on the repository,
<https://github.com/agentanywhere/ai-asset-hub/issues>, using the **Bug
report** template. It asks for:

- the version (`GET /api/v1/edition` reports it, or the commit you built);
- the smallest commands that reproduce the problem, with configuration and
  secrets removed, and what you observed;
- what you expected;
- confirmation that you reproduced it with Community and no Commercial package
  installed, and that you removed credentials and confidential data.

For a stack that will not start, include the first unhealthy container from
`docker compose ps` and the last 50 lines of its log.

## Propose a feature

Use the **Feature request** template. Describe the problem before the
interface, and say how the change affects routes, audit, custody and
compatibility. Please open the issue before building anything large; the test
for what belongs in this repository is in
[Extension seams](EXTENDING.md#what-belongs-in-core-and-what-does-not).

## Report a vulnerability

Never in a public issue. Use the private advisory form,
<https://github.com/agentanywhere/ai-asset-hub/security/advisories/new>, as
described in [SECURITY.md](../SECURITY.md). Complete reports are acknowledged
within five working days.

## Contribute

[CONTRIBUTING.md](../CONTRIBUTING.md) covers the codebase tour, the checks a
pull request must pass, and the Developer Certificate of Origin sign-off.
Participation is governed by the [code of conduct](../CODE_OF_CONDUCT.md).

## Out of scope here

Issues that need the separately distributed Commercial package belong with
that package, not in this repository. Security fixes go to the latest release
of the default branch only; there is no long-term-support line
([SECURITY.md](../SECURITY.md#supported-version)).
