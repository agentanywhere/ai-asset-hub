# What an AI asset registry is

An AI asset registry is a system of record for the things a team builds and
uses to make AI systems: models, the datasets they were trained and evaluated
on, prompt templates, the applications and tools built around them, and the
files in between. AI Asset Hub is one, self-hosted.

![Seven kinds of AI asset flow into the Hub, which versions, hashes and signs them and records lineage and audit events](../img/hub-flow.svg)

## The problem it solves

Most teams can list their models. What they find hard, when someone asks, is to
show:

- which exact bytes a given version was, and that they have not changed since;
- what it was derived from, and what depends on it;
- who registered, changed, approved or retired it, and when;
- that all of this can be checked by someone who does not simply trust the
  team's own database.

Spreadsheets, wiki pages and folder names answer the first question loosely and
the last not at all. The catalogue is the easy half; the evidence is the half
that is usually missing. The Hub is built to keep both.

## How the Hub answers it

| question | what the Hub records | where to read more |
|---|---|---|
| what exists? | an **asset** per thing, in one of seven **families**, with owner, tags and descriptive metadata | [User guide](../USER-GUIDE.md#the-seven-families) |
| what was it at a point in time? | **versions** with a **lifecycle** (`draft`, `published`, `deprecated`, `retired`) that freezes them once published | [User guide](../USER-GUIDE.md#versions-and-lifecycle) |
| which bytes? | **content** with a `content_kind`, and a SHA-256 over bytes the Hub holds, re-checkable on demand | [Custody and receipts](custody-and-receipts.md) |
| can an outsider check it? | a **custody receipt** signed with the Hub's Ed25519 key and verifiable from a public key document | [Custody and receipts](custody-and-receipts.md#receipts-a-third-party-can-check-what-the-hub-vouched-for) |
| where did it come from? | **lineage** edges between assets | [User guide](../USER-GUIDE.md#lineage) |
| who did what? | an **audit** event for each change | [Audit events](../reference/audit-events.md) |

## The vocabulary in one paragraph

An **asset** is a stable identity in a **family** (model, dataset, prompt,
application, tool, artefact, module). A **version** is a fact about it at a
point in time and moves through a **lifecycle**. A version's **content** is
either bytes in the Hub's **custody** or a pointer elsewhere. The Hub computes
a **checksum** over bytes it holds and can sign it, producing a **custody
receipt** that anyone can check against the **key document** at
`/.well-known/hub-keys`. **Lineage** links assets; the **audit log** records
actions. The **Community edition** is this repository; the **Commercial
edition** adds organisational-scale features through a separate package. Every
term is in the [glossary](../GLOSSARY.md).

## When a registry is the right tool, and when it is not

A registry fits when several people or systems need to agree on which version
of an asset is in use, when you will later need to show provenance to a
reviewer, or when a deployment pipeline should refuse an artefact it cannot
verify ([CI/CD gating](../CONSUMER-CI.md)).

It is not a training platform, a model server, an experiment tracker or a
general file store, and Community does not separate one organisation's assets
from another's. See [Limits and non-goals](limits-and-non-goals.md).

## Where to go next

- Try it: [Getting started](../QUICKSTART.md).
- See the parts: [Architecture](architecture.md).
- Follow a model through its life: [the end-to-end tutorial](../tutorials/model-lifecycle.md).
