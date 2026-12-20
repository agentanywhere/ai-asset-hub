#!/usr/bin/env python3
"""Generate the animated diagrams in this directory. Standard library only.

    python docs/img/build_diagrams.py           # rewrite the SVG files
    python docs/img/build_diagrams.py --check   # fail if a file is out of date

Every SVG stands alone: no scripts, no external fonts, no network. GitHub shows
them through an <img> tag, where CSS animation runs and JavaScript does not.

Two rules keep them honest and accessible:

* The resting state of every drawing is the complete picture. A reader who asks
  for reduced motion, or a renderer that ignores CSS animation, loses nothing.
* Digests, key identifiers and error names are copied from a real run against a
  Community Hub, not invented.
"""
from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent

BG, CARD, BORDER = "#0A0E14", "#14202E", "#26344A"
INK, BODY, MUTED = "#F4F1EA", "#B8C0CA", "#8B95A1"
CYAN, BLUE, VIOLET = "#2CC7FE", "#3B82F6", "#8B5CF6"
GREEN, SAFFRON, RED = "#10B981", "#FF9933", "#F87171"

SERIF = "Cambria, Georgia, 'Times New Roman', serif"
SANS = "Calibri, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, Consolas, 'SF Mono', Menlo, monospace"

DIGEST = "d11fe30213d36434a0879aab7cb00ce3c812eb7ba2495874438abff7b7b762e9"
SIGNATURE = "BmKiRHU5Yd3KFma13Odz6xgW"
KID = "hub-prod-2026"


def text(x, y, value, size=11, fill=BODY, font=MONO, anchor="start", extra="") -> str:
    return (
        f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" '
        f'fill="{fill}" text-anchor="{anchor}" {extra}>{escape(str(value))}</text>'
    )


def eyebrow(x, y, value, fill=CYAN, anchor="start", size=10) -> str:
    return text(x, y, value, size, fill, MONO, anchor, 'letter-spacing="1.6"')


def box(x, y, w, h, fill=CARD, stroke=BORDER, rx=10, extra="") -> str:
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
        f'fill="{fill}" stroke="{stroke}" {extra}/>'
    )


def line(x1, y1, x2, y2, stroke=BORDER, width=1.4, extra="") -> str:
    return (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
        f'stroke="{stroke}" stroke-width="{width}" {extra}/>'
    )


def document(w, h, title, desc, css, body) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="t d">
<title id="t">{escape(title)}</title>
<desc id="d">{escape(desc)}</desc>
<style>
{css.strip()}
@media (prefers-reduced-motion: reduce) {{ * {{ animation: none !important; }} }}
</style>
<defs>
<linearGradient id="brand" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2CC7FE"/><stop offset="0.5" stop-color="#2D63F6"/><stop offset="1" stop-color="#6729F4"/></linearGradient>
<marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="#5B6B80"/></marker>
<marker id="arrow-g" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{GREEN}"/></marker>
</defs>
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="16" fill="{BG}" stroke="{BORDER}"/>
{body}
</svg>
"""


def mover(index, x, y, dx, dy, colour, duration, delay, start=0, end=100, r=3.4):
    """A dot that travels from (x, y) by (dx, dy). Hidden at rest."""
    fade = min(6, (end - start) / 4)
    css = (
        f"@keyframes m{index}{{0%,{start}%{{transform:translate(0,0);opacity:0}}"
        f"{start + fade}%{{opacity:1}}{end - fade}%{{opacity:1}}"
        f"{end}%,100%{{transform:translate({dx}px,{dy}px);opacity:0}}}}"
        f".m{index}{{opacity:0;animation:m{index} {duration}s linear {delay}s infinite}}"
    )
    return css, f'<circle class="m{index}" cx="{x}" cy="{y}" r="{r}" fill="{colour}"/>'


def hub_flow() -> str:
    w, h = 880, 430
    families = ["models", "datasets", "prompts", "applications", "tools", "artifacts", "modules"]
    colours = [CYAN, GREEN, VIOLET, SAFFRON, BODY, RED, BLUE]
    out, css = [], []
    out.append(eyebrow(30, 34, "AI ASSET HUB · COMMUNITY"))
    out.append(text(440, 66, "Every AI asset. One record you can prove.", 24, INK, SERIF, "middle", 'font-style="italic"'))
    top, step, cy = 98, 40, 232
    for i, (name, colour) in enumerate(zip(families, colours)):
        y = top + i * step
        out.append(line(166, y + 14, 318, cy))
        out.append(box(30, y, 136, 28, rx=7))
        out.append(f'<circle cx="46" cy="{y + 14}" r="3.4" fill="{colour}"/>')
        out.append(text(60, y + 18, name, 11.5, INK))
        c, dot = mover(f"i{i}", 166, y + 14, 152, cy - y - 14, colour, 4.9, round(i * 0.7, 2), 0, 46)
        css.append(c)
        out.append(dot)
    out.append('<rect class="core" x="318" y="126" width="244" height="212" rx="16" fill="#0E1826" stroke="url(#brand)" stroke-width="2"/>')
    out.append(text(440, 155, "AI ASSET HUB", 14, INK, MONO, "middle", 'letter-spacing="2" font-weight="600"'))
    stages = [
        ("1", "identity + version", "draft to retired"),
        ("2", "sha-256", "over the bytes it holds"),
        ("3", "ed25519 signature", "portable receipt"),
        ("4", "lineage + audit", "who, what, from where"),
    ]
    for i, (n, a, b) in enumerate(stages):
        y = 170 + i * 39
        out.append(f'<rect class="s{i}" x="334" y="{y}" width="212" height="33" rx="8" fill="{CARD}" stroke="{BORDER}"/>')
        out.append(f'<circle cx="352" cy="{y + 16.5}" r="8" fill="none" stroke="{CYAN}" stroke-opacity="0.7"/>')
        out.append(text(352, y + 20, n, 9, CYAN, MONO, "middle"))
        out.append(text(370, y + 14.5, a, 11, INK))
        out.append(text(370, y + 27, b, 10, MUTED, SANS))
        css.append(f".s{i}{{animation:glow 4.9s ease-in-out {1.7 + i * 0.45:.2f}s infinite}}")
    css.append(f"@keyframes glow{{0%,30%,100%{{stroke:{BORDER}}}12%{{stroke:{CYAN}}}}}")
    outputs = [
        ("Reviewers", "check a receipt, no account", GREEN),
        ("CI/CD", "refuse what does not verify", GREEN),
        ("Teams", "search, reuse, deprecate", GREEN),
        ("Auditors", "read who changed what", GREEN),
    ]
    for i, (a, b, colour) in enumerate(outputs):
        y = 118 + i * 60
        out.append(line(562, cy, 660, y + 23))
        out.append(box(660, y, 190, 46, rx=9))
        out.append(f'<circle cx="660" cy="{y + 23}" r="3.6" fill="{colour}"/>')
        out.append(text(676, y + 20, a, 12.5, INK, SANS, extra='font-weight="600"'))
        out.append(text(676, y + 36, b, 11, MUTED, SANS))
        c, dot = mover(f"o{i}", 562, cy, 98, y + 23 - cy, colour, 4.9, round(2.4 + i * 0.55, 2), 0, 32)
        css.append(c)
        out.append(dot)
    out.append(text(440, 402, "Self-hosted. Apache-2.0. Your assets stay on your infrastructure.", 12.5, MUTED, SANS, "middle"))
    return document(
        w, h, "How AI Asset Hub works",
        "Seven kinds of asset, from models to modules, flow into AI Asset Hub, which gives each an "
        "identity and version, computes a SHA-256 over the bytes it holds, can sign that digest with "
        "Ed25519, and records lineage and audit events. Reviewers, CI/CD pipelines, teams and auditors use the result.",
        "\n".join(css), "\n".join(out),
    )


def receipt() -> str:
    w, h, t = 880, 400, 12
    good = f"animation:good {t}s ease-in-out infinite"
    bad = f"opacity:0;animation:bad {t}s ease-in-out infinite"
    css = f"""
@keyframes good {{ 0%,54% {{opacity:1}} 58%,96% {{opacity:0}} 100% {{opacity:1}} }}
@keyframes bad {{ 0%,54% {{opacity:0}} 58%,96% {{opacity:1}} 100% {{opacity:0}} }}
@keyframes draw {{ 0% {{stroke-dashoffset:120}} 12%,100% {{stroke-dashoffset:0}} }}
.good {{ {good} }} .bad {{ {bad} }}
.flow {{ stroke-dasharray:5 5; animation:dash 1.1s linear infinite }}
@keyframes dash {{ to {{ stroke-dashoffset:-10 }} }}
"""
    o = [eyebrow(30, 34, "CUSTODY RECEIPT"),
         text(440, 66, "Do not trust the Hub. Check the signature.", 24, INK, SERIF, "middle", 'font-style="italic"')]
    # 1. the Hub
    o += [box(30, 96, 236, 246, rx=14), eyebrow(48, 120, "1 · YOUR HUB")]
    rows = [("iris.zip", "3,738 bytes, fetched"), ("SHA-256", DIGEST[:24] + "…"), ("Ed25519 sign", f"key {KID}")]
    for i, (a, b) in enumerate(rows):
        y = 134 + i * 68
        o += [box(48, y, 200, 48, "#0E1826", rx=8), text(62, y + 20, a, 12, INK), text(62, y + 37, b, 10, MUTED)]
        if i < 2:
            o.append(line(148, y + 50, 148, y + 65, "#5B6B80", 1.4, 'marker-end="url(#arrow)"'))
    # 2. the receipt
    o += [line(268, 219, 316, 219, "#5B6B80", 1.6, 'class="flow" marker-end="url(#arrow)"'),
          '<rect x="320" y="126" width="248" height="186" rx="14" fill="#0E1826" stroke="url(#brand)" stroke-width="2"/>',
          eyebrow(338, 150, "2 · RECEIPT, THREE FIELDS")]
    o += [text(338, 176, "checksum_sha256", 10, MUTED)]
    o += [f'<g class="good">{text(338, 192, DIGEST[:31] + "…", 11, INK)}</g>',
          (f'<g class="bad"><rect x="336" y="181" width="10" height="15" rx="2" fill="{RED}" fill-opacity="0.25"/>'
          f'{text(338, 192, "e", 11, RED)}{text(344.65, 192, DIGEST[1:31] + "…", 11, INK)}</g>')]
    o += [text(338, 216, "signature_b64", 10, MUTED), text(338, 232, SIGNATURE + "…", 11, INK),
          text(338, 256, "signing_key_id", 10, MUTED), text(338, 272, KID, 11, CYAN)]
    o += [f'<g class="good">{text(338, 298, "as issued", 11, GREEN, SANS)}</g>',
          f'<g class="bad">{text(338, 298, "one character changed", 11, RED, SANS)}</g>']
    # 3. anyone
    o += [line(570, 219, 610, 219, "#5B6B80", 1.6, 'class="flow" marker-end="url(#arrow)"'),
          box(614, 96, 236, 246, rx=14), eyebrow(632, 120, "3 · ANYONE, NO ACCOUNT"),
          box(632, 134, 200, 48, "#0E1826", rx=8), text(646, 154, "GET public key", 12, INK),
          text(646, 171, "/.well-known/hub-keys", 10, MUTED),
          line(732, 184, 732, 199, "#5B6B80", 1.4, 'marker-end="url(#arrow)"'),
          box(632, 202, 200, 48, "#0E1826", rx=8), text(646, 222, "verify_custody.py", 12, INK),
          text(646, 239, "no database, no session", 10, MUTED),
          line(732, 252, 732, 267, "#5B6B80", 1.4, 'marker-end="url(#arrow)"')]
    o += [(f'<g class="good"><rect x="632" y="270" width="200" height="54" rx="8" fill="{GREEN}" fill-opacity="0.12" stroke="{GREEN}"/>'
          f'{text(732, 294, "Custody receipt", 12, GREEN, MONO, "middle")}{text(732, 311, "verified", 12, GREEN, MONO, "middle")}</g>'),
          (f'<g class="bad"><rect x="632" y="270" width="200" height="54" rx="8" fill="{RED}" fill-opacity="0.12" stroke="{RED}"/>'
          f'{text(732, 294, "InvalidSignature", 12, RED, MONO, "middle")}{text(732, 311, "exit 1", 12, RED, MONO, "middle")}</g>')]
    o.append(text(440, 374, "Change one character of the digest and verification fails. Values are from a real Community run.", 12.5, MUTED, SANS, "middle"))
    return document(w, h, "How a custody receipt works",
                    "The Hub fetches a file, hashes it with SHA-256 and signs the digest with its Ed25519 key. The "
                    "receipt holds the checksum, the signature and the key id. Anyone can fetch the public key from "
                    "/.well-known/hub-keys and verify it without an account. If one character of the digest is changed, "
                    "verification fails with InvalidSignature.", css, "\n".join(o))


def lifecycle() -> str:
    w, h, t = 880, 290, 12
    states = [("draft", 40, BODY, "edit freely, delete allowed"),
              ("published", 254, GREEN, "only changelog, metadata edits"),
              ("deprecated", 468, SAFFRON, "still readable, not preferred"),
              ("retired", 682, RED, "final, kept for the record")]
    css = [f"""
@keyframes token {{ 0%,14% {{transform:translateX(0)}} 20%,40% {{transform:translateX(214px)}}
 46%,64% {{transform:translateX(428px)}} 70%,94% {{transform:translateX(642px)}} 100% {{transform:translateX(642px)}} }}
@keyframes tfade {{ 0% {{opacity:0}} 3%,94% {{opacity:1}} 100% {{opacity:0}} }}
.token {{ animation:token {t}s ease-in-out infinite, tfade {t}s linear infinite }}
"""]
    o = [eyebrow(30, 34, "VERSION LIFECYCLE"),
         text(440, 66, "Publishing freezes a version. History stays put.", 24, INK, SERIF, "middle", 'font-style="italic"')]
    for i, (name, x, colour, note) in enumerate(states):
        o += [box(x, 124, 158, 58, rx=12), f'<circle cx="{x + 20}" cy="153" r="4.5" fill="{colour}"/>',
              text(x + 34, 157, name, 13.5, INK), text(x + 79, 204, note, 11.5, MUTED, SANS, "middle")]
        if i < 3:
            o.append(line(x + 160, 153, x + 211, 153, "#5B6B80", 1.6, 'marker-end="url(#arrow)"'))
    o.append(f'<rect class="token" x="38" y="122" width="162" height="62" rx="14" fill="none" stroke="{CYAN}" stroke-width="2"/>')
    o.append('<path d="M547 122 C547 92 333 92 333 118" fill="none" stroke="#5B6B80" stroke-width="1.4" stroke-dasharray="4 4" marker-end="url(#arrow)"/>')
    o.append(text(440, 93, "can return", 10.5, MUTED, SANS, "middle"))
    o.append(text(440, 244, "Any other move answers 409 lifecycle.forbidden, and every move writes an audit event.", 12.5, BODY, SANS, "middle"))
    o.append(text(440, 264, "A module must be approved by an admin before it can be published.", 12.5, MUTED, SANS, "middle"))
    return document(w, h, "The version lifecycle",
                    "A version moves from draft to published to deprecated to retired. A deprecated version can return to "
                    "published. Publishing freezes it; retired is final. Any other move is refused with HTTP 409.",
                    "\n".join(css), "\n".join(o))


def lineage() -> str:
    w, h, t = 880, 400, 6
    nodes = {
        "ds": (40, 104, "dataset", "support-tickets", GREEN), "model": (340, 104, "model", "ticket-router", CYAN),
        "ev": (640, 104, "artifact", "ticket-router-1.0.0-eval", RED), "prompt": (40, 264, "prompt", "ticket-triage-prompt", VIOLET),
        "app": (340, 264, "application", "support-desk-assistant", SAFFRON), "tool": (640, 264, "tool", "helpdesk-lookup", BODY),
    }
    nw, nh = 200, 58
    css, o = [], [eyebrow(30, 34, "LINEAGE"),
                  text(440, 66, "Ask what a change will touch before you make it.", 24, INK, SERIF, "middle", 'font-style="italic"')]
    edges = [((240, 133), (340, 133), "trained_on", 290, 124), ((540, 133), (640, 133), "evaluated_by", 590, 124),
             ((440, 162), (440, 264), "used_by", 474, 217), ((240, 293), (340, 293), "used_by", 290, 284),
             ((640, 293), (540, 293), "used_by", 590, 284)]
    for i, ((x1, y1), (x2, y2), rel, lx, ly) in enumerate(edges):
        dx, dy = x2 - x1, y2 - y1
        o.append(line(x1, y1, x2 - (5 if dx > 0 else -5 if dx < 0 else 0), y2 - (5 if dy else 0), "#5B6B80", 1.5, 'marker-end="url(#arrow)"'))
        o.append(text(lx, ly, rel, 10.5, CYAN, MONO, "middle"))
        c, dot = mover(f"e{i}", x1, y1, dx, dy, CYAN, t, round(i * 0.9, 2), 0, 30)
        css.append(c)
        o.append(dot)
    for x, y, kind, name, colour in nodes.values():
        o += [box(x, y, nw, nh, rx=12), f'<circle cx="{x + 18}" cy="{y + 21}" r="4.5" fill="{colour}"/>',
              text(x + 30, y + 25, kind, 10.5, MUTED), text(x + 14, y + 45, name, 12, INK)]
    o.append(text(440, 364, "Community answers one hop at a time through the API. The whole graph in one query is Commercial.", 12.5, MUTED, SANS, "middle"))
    return document(w, h, "Lineage between assets",
                    "The support-tickets dataset trained the ticket-router model, which is evaluated by an evaluation report "
                    "and used by the support-desk-assistant application, which also uses a prompt and a tool.",
                    "\n".join(css), "\n".join(o))


def architecture() -> str:
    w, h = 880, 440
    css, o = [], [eyebrow(30, 34, "ARCHITECTURE"),
                  text(440, 66, "One API holds every rule. You run all of it.", 24, INK, SERIF, "middle", 'font-style="italic"')]

    def node(x, y, bw, bh, a, b, colour=BODY):
        return [box(x, y, bw, bh, rx=12), f'<circle cx="{x + 17}" cy="{y + 22}" r="4.2" fill="{colour}"/>',
                text(x + 29, y + 26, a, 12.5, INK, SANS, extra='font-weight="600"'), text(x + 17, y + 45, b, 11, MUTED, SANS)]

    links = [((190, 128), (228, 128)), ((410, 128), (450, 190)), ((190, 222), (450, 222)), ((190, 316), (450, 254)),
             ((640, 186), (686, 128)), ((640, 222), (686, 222)), ((640, 258), (686, 316))]
    for i, ((x1, y1), (x2, y2)) in enumerate(links):
        o.append(line(x1, y1, x2, y2, "#3A4A61", 1.5, 'marker-end="url(#arrow)"'))
        c, dot = mover(f"a{i}", x1, y1, x2 - x1, y2 - y1, CYAN if i < 4 else GREEN, 4.2, round((i % 4) * 0.5 + (1.4 if i > 3 else 0), 2), 0, 30)
        css.append(c)
        o.append(dot)
    o += node(30, 98, 160, 60, "Browser", "people", CYAN)
    o += node(30, 192, 160, 60, "SDK, ahub, curl", "scripts and CI", CYAN)
    o += node(30, 286, 160, 60, "Receipt verifier", "reads only public keys", CYAN)
    o += node(230, 98, 180, 60, "Web interface", "Next.js 15", BLUE)
    o.append('<rect x="450" y="132" width="190" height="180" rx="16" fill="#0E1826" stroke="url(#brand)" stroke-width="2"/>')
    o.append(text(545, 160, "API", 15, INK, MONO, "middle", 'font-weight="600" letter-spacing="2"'))
    o.append(text(545, 178, "FastAPI", 11, MUTED, SANS, "middle"))
    for i, label in enumerate(["roles and API keys", "checksums", "Ed25519 signing", "audit, same transaction", "edition gate"]):
        o.append(f'<circle cx="468" cy="{199 + i * 22}" r="2.6" fill="{CYAN}"/>')
        o.append(text(478, 203 + i * 22, label, 11.5, BODY, SANS))
    o += node(688, 98, 162, 60, "Postgres 16", "catalogue, lineage, audit", GREEN)
    o += node(688, 192, 162, 60, "Object storage", "S3, Azure Blob or a folder", GREEN)
    o += node(688, 286, 162, 60, "Redis", "rate limits, revocation", GREEN)
    o.append(f'<rect x="450" y="346" width="190" height="42" rx="10" fill="none" stroke="{BORDER}" stroke-dasharray="5 5"/>')
    o.append(text(545, 364, "Commercial package", 11.5, MUTED, SANS, "middle"))
    o.append(text(545, 379, "optional, not in this repository", 10.5, MUTED, SANS, "middle"))
    o.append(line(545, 344, 545, 316, BORDER, 1.4, 'stroke-dasharray="4 4"'))
    o.append(text(440, 416, "Docker Compose for one machine, a Helm chart for Kubernetes.", 12.5, MUTED, SANS, "middle"))
    return document(w, h, "AI Asset Hub architecture",
                    "Browsers use the Next.js web interface; the SDK, command line and CI call the FastAPI service directly; a "
                    "receipt verifier reads only the public keys. The API keeps the catalogue in Postgres, bytes in object "
                    "storage and rate limits in Redis. The Commercial package is optional and separate.",
                    "\n".join(css), "\n".join(o))


def ci_gate() -> str:
    w, h, t = 880, 300, 9
    css = f"""
@keyframes pass {{ 0% {{transform:translateX(0);opacity:0}} 4% {{opacity:1}} 18%,26% {{transform:translateX(262px)}}
 44%,52% {{transform:translateX(634px);opacity:1}} 58%,100% {{transform:translateX(634px);opacity:0}} }}
@keyframes stop {{ 0%,50% {{transform:translate(0,0);opacity:0;fill:{BODY}}} 54% {{opacity:1}}
 68%,74% {{transform:translate(262px,0);fill:{BODY}}} 78% {{transform:translate(262px,0);fill:{RED}}}
 90% {{transform:translate(262px,74px);fill:{RED};opacity:1}} 96%,100% {{transform:translate(262px,74px);opacity:0}} }}
@keyframes gate {{ 0%,20%,52%,74%,96%,100% {{stroke:{CYAN}}} 26%,40% {{stroke:{GREEN}}} 80%,92% {{stroke:{RED}}} }}
.pass {{ opacity:0; animation:pass {t}s ease-in-out infinite }}
.stop {{ opacity:0; animation:stop {t}s ease-in-out infinite }}
.gate {{ animation:gate {t}s linear infinite }}
"""
    o = [eyebrow(30, 34, "CI/CD GATE"),
         text(440, 66, "If it does not verify, it does not ship.", 24, INK, SERIF, "middle", 'font-style="italic"'),
         line(170, 144, 352, 144, "#3A4A61", 1.6, 'marker-end="url(#arrow)"'),
         line(530, 144, 706, 144, "#3A4A61", 1.6, 'marker-end="url(#arrow)"')]
    o += [box(40, 112, 130, 64, rx=12), text(105, 141, "artefact", 13, INK, MONO, "middle"), text(105, 160, "+ receipt", 11, MUTED, MONO, "middle")]
    o += [f'<rect class="gate" x="356" y="104" width="172" height="80" rx="14" fill="#0E1826" stroke="{CYAN}" stroke-width="2"/>',
          text(442, 136, "verify", 14, INK, MONO, "middle", 'font-weight="600"'),
          text(442, 155, "public key only,", 11.5, MUTED, SANS, "middle"), text(442, 170, "no credentials", 11.5, MUTED, SANS, "middle")]
    o += [box(710, 112, 130, 64, stroke=GREEN, rx=12), text(775, 141, "deploy", 13, GREEN, MONO, "middle"), text(775, 160, "exit 0", 11, MUTED, MONO, "middle")]
    o += [line(442, 186, 442, 208, "#3A4A61", 1.6, 'marker-end="url(#arrow)"'),
          f'<rect x="342" y="212" width="200" height="36" rx="10" fill="{RED}" fill-opacity="0.10" stroke="{RED}"/>',
          text(442, 235, "build stops, exit 1", 12, RED, MONO, "middle")]
    o += [f'<circle class="pass" cx="124" cy="144" r="6" fill="{GREEN}"/>', f'<circle class="stop" cx="180" cy="144" r="6" fill="{BODY}"/>']
    o.append(text(440, 276, "A consuming pipeline needs the Hub's address and the key id it expects. Neither is a secret.", 12.5, MUTED, SANS, "middle"))
    return document(w, h, "A CI/CD gate on provenance",
                    "A pipeline takes an artefact and its receipt and verifies them with the Hub's public key. If the receipt "
                    "verifies the deployment continues; if not, the build stops with exit code 1.", css, "\n".join(o))


def terminal() -> str:
    script = [
        ("$", "python examples/verify_custody.py receipt.json --hub-url $HUB", INK),
        ("", "Custody receipt verified", GREEN),
        ("$", "sed -i 's/d11fe/e11fe/' receipt.json", INK),
        ("$", "python examples/verify_custody.py receipt.json --hub-url $HUB", INK),
        ("", "cryptography.exceptions.InvalidSignature", RED),
        ("$", "python scripts/assert_hub_keys.py --url $HUB/.well-known/hub-keys \\", INK),
        ("", "    --expected-kid hub-prod-2026", INK),
        ("", "hub-keys assertion passed: kid=hub-prod-2026, keys=1, content_type=application/json", GREEN),
    ]
    w, h, total = 880, 276, 14
    css, o = [], [f'<path d="M1 17a16 16 0 0 1 16-16h846a16 16 0 0 1 16 16v19H1z" fill="{CARD}"/>']
    for i, c in enumerate([RED, SAFFRON, GREEN]):
        o.append(f'<circle cx="{24 + i * 18}" cy="18.5" r="5" fill="{c}" fill-opacity="0.8"/>')
    o.append(text(440, 23, "verify a custody receipt", 11, MUTED, MONO, "middle"))
    starts = [2, 12, 22, 32, 42, 54, 57, 66]
    for i, ((prompt, value, colour), s) in enumerate(zip(script, starts)):
        y = 66 + i * 25
        css.append(f"@keyframes l{i}{{0%,{s}%{{opacity:0}}{s + 1}%,96%{{opacity:1}}100%{{opacity:0}}}}.l{i}{{animation:l{i} {total}s linear infinite}}")
        row = text(44, y, value, 13, colour, extra='xml:space="preserve"')
        if prompt:
            row = text(24, y, prompt, 13, CYAN) + row
        o.append(f'<g class="l{i}">{row}</g>')
    return document(w, h, "Verifying a custody receipt in a terminal",
                    "Running verify_custody.py prints Custody receipt verified. After one character of the receipt is changed the "
                    "same command fails with InvalidSignature. assert_hub_keys.py then confirms the published key id.",
                    "\n".join(css), "\n".join(o))


DIAGRAMS = {
    "hub-flow.svg": hub_flow, "custody-receipt.svg": receipt, "lifecycle.svg": lifecycle, "lineage.svg": lineage,
    "architecture.svg": architecture, "ci-gate.svg": ci_gate, "verify-terminal.svg": terminal,
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a committed file differs")
    args = parser.parse_args()
    stale = []
    for name, build in DIAGRAMS.items():
        path, content = HERE / name, build()
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                stale.append(name)
        else:
            path.write_text(content, encoding="utf-8")
    if stale:
        print("out of date, run python docs/img/build_diagrams.py: " + ", ".join(stale))
        return 1
    print(f"{'checked' if args.check else 'wrote'} {len(DIAGRAMS)} diagrams")
    return 0


if __name__ == "__main__":
    sys.exit(main())
