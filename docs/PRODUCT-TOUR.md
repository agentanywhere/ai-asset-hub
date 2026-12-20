# Product tour

What AI Asset Hub looks like in use, screen by screen. Every picture is a real
Community deployment, release line 0.7.3, holding the demo catalogue plus the
assets from [a model's life through the Hub](tutorials/model-lifecycle.md). To
follow along on your own machine, run the [quick start](QUICKSTART.md) first.

![Signing in, browsing the catalogue, opening a model, verifying its checksum, approving a module and reading the audit log](img/ui/tour.gif)

## Contents

- [Sign in](#sign-in)
- [The asset catalogue](#the-asset-catalogue)
- [A model and its governance facts](#a-model-and-its-governance-facts)
- [Versions, content and verification](#versions-content-and-verification)
- [Content fetched into custody](#content-fetched-into-custody)
- [Search across every family](#search-across-every-family)
- [Approving a module](#approving-a-module)
- [The audit log](#the-audit-log)
- [What you will not see in Community](#what-you-will-not-see-in-community)

## Sign in

![The sign-in page, with the email and password form and the demo credentials](img/ui/sign-in.png)

The demo credentials appear on this page only when `DEMO_MODE` is on and the Hub
is on a loopback address. See
[Configure authentication](how-to/configure-authentication.md).

## The asset catalogue

![The catalogue home page, with a count for each of the seven asset families and the recently added and featured lists](img/ui/dashboard.png)

One count for each of the seven families, the newest assets, and anything an
admin has pinned as featured. Each card opens that family's registry:

![The model registry, listing four models with status, approval, jurisdiction, owner and tags](img/ui/models.png)

## A model and its governance facts

![The ticket-router model page, showing owner, licence, tags, EU AI Act risk tier, jurisdiction, data residency and sensitivity](img/ui/model.png)

Name, owner, licence and tags, then the facts a reviewer asks for: governed
jurisdiction, data residency, sensitivity and EU AI Act risk tier. The Hub
records what you enter. It does not check or infer these values.

The page says lineage is a Commercial feature. That is the graph view; one-hop
lineage works in Community [through the API](USER-GUIDE.md#lineage).

## Versions, content and verification

![The versions table with 1.1.0 published and 1.0.0 deprecated, and a verified checksum result](img/ui/model-verified.png)

Version 1.1.0 is published and 1.0.0 is deprecated. **Hub holds bytes** means
this is not just a link: the Hub has its own copy. **Verify content** reads that
copy back, recomputes its SHA-256 and compares it with the recorded one. Each
check leaves a `content.verify` event in the audit log.

![The four lifecycle states and the moves allowed between them](img/lifecycle.svg)

## Content fetched into custody

![A dataset page whose version was fetched from a public address and is held by the Hub](img/ui/dataset-in-custody.png)

Give the Hub an `http` or `https` address and it can fetch the file, hash it,
store it and sign the digest in one step. This is the one path that signs
automatically. See [Custody and receipts](explanation/custody-and-receipts.md).

## Search across every family

![Search results for the word ticket, listing a model, a dataset, prompts, an artifact, an application and a tool](img/ui/search.png)

One search covers all seven families. Filter by type, owner or tag, and save a
search you use often.

## Approving a module

![A module version waiting for approval, with Approve and Reject buttons](img/ui/module-approval.png)

A new module version cannot be downloaded until an admin approves it. Approving
also publishes it. Try it yourself in
[Publish a module through approval](tutorials/module-approval.md).

## The audit log

![The audit log, listing verification, update, sign-in and creation events with their details](img/ui/audit-log.png)

Who did what, to which asset, and when, with times in UTC. Admins can filter by action, resource,
person and time. Every action name is listed in
[Audit events](reference/audit-events.md).

## What you will not see in Community

The menu also lists Experiments, Evaluations and Governance, and the audit page
shows pruning and CEF and PDF export. These are Commercial: in Community the
pages say so, and the API answers HTTP 403. See
[Community and Commercial](explanation/community-and-commercial.md).

## Where to go next

- [Getting started](QUICKSTART.md): run it and verify your first receipt.
- [A model's life through the Hub](tutorials/model-lifecycle.md): the story
  behind these screens, from Python.
- [User guide](USER-GUIDE.md): the concepts in depth.
