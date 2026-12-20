# Open-source clean-clone verification

Measured on 31 August 2026 against commit `43b1407`. The purpose of this
exercise was to test the published setup as a new contributor would meet it,
not to prove that an existing development checkout still worked.

Both runs started from a new clone in a new scratch directory. Neither clone
had an `.env` file, a virtual environment, `node_modules`, or project images.
Before each run, the preceding stack and its volumes were removed, every image
built by this project was deleted, and the Docker build cache was empty. The
host provided CPython 3.12.8, Docker 29.5.3 and Docker Compose 5.1.4.

## First run

The clone, `make demo`, API readiness and the first successful response from
the web interface took 63 seconds. `make demo` alone created and started the
database, object store, cache, API and web interface. It did not require an
`.env` file. The API readiness endpoint returned HTTP 200. The web root
redirected to `/login`, whose final response returned HTTP 200.

The administrator address and password printed in the quickstart produced an
access token. The seeded catalogue contained three models, three datasets,
three prompts, one application, two tools, one artefact and no modules. The
three model names matched the quickstart.

The quickstart then ran from beginning to end. It created an API key, a model
and a version, uploaded 37 bytes, and produced the same SHA-256 digest on the
client and in the API response:
`38a2315a0175cddbfb61d159da425b870dd5f241baaf8c38547c73224fcf3c74`.
The independent verification returned `"ok": true` and
`"checksum_match": true`, and the audit feed contained the verification
event. The receipt helper wrote a receipt, the documented container command
signed it, and the independent verifier printed `Custody receipt verified`.

The stack, named network, project volumes, project images and build cache were
removed before the second run.

## Second run

The second clone used the same commit in a different scratch directory. The
clone, build and readiness checks took 66 seconds. Again, `make demo` needed no
`.env` file. Both HTTP endpoints responded as in the first run, and the web
root finished at the login page with HTTP 200.

The documented administrator credentials again produced an access token. The
seeded counts and names matched the first run. The complete quickstart was
repeated with new asset identifiers. The uploaded bytes produced the same
client and server digest, content verification returned both required true
values, and the receipt flow ended with `Custody receipt verified`.

## Documentation compared with behaviour

No operational disagreement was found in either run. The clarified README is
accurate: copying `.env.example` is optional for the demonstration path because
all nine Compose substitutions have inline defaults. No undocumented command,
environment variable or credential was needed.

The sign-in credentials were verified through the documented login request,
and the web interface was confirmed to serve its login page. A manual browser
session was not exercised. The clean clones had no Python virtual environment,
but the host already held the two pinned verification libraries, so the
documented installation command reported them as already satisfied rather
than downloading them. Production deployment, Commercial behaviour, mail,
single sign-on and custom signing keys were outside this walkthrough.
