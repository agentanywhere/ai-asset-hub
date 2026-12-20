# Maintainer scripts

Run repository scripts from the repository root unless a command explicitly
changes directory.

The generated API reference is checked without rewriting it:

```sh
python scripts/generate_api_reference.py --check
```

The Community release gates and their exact invocations are described in
`CONTRIBUTING.md`. Script module docstrings record any additional arguments.

There is no PyPI publishing script in this repository. The Python SDK is not
published to PyPI, so release automation must not claim that it can upload a
package. Installation from source is documented in `sdk/python/README.md`.
