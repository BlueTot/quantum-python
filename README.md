# ExQueri

_[DISCLAIMER]: This project is very much experimental, so please DO NOT use this language for any serious quantum programming._<br/>
_[WARNING]: This code is a major work in progress, so the features of this language may change often._

ExQueri is an experimental high-level quantum programming language that aims to represent quantum constructs in a classical way. This is a python library that uses IBM's qiskit library to compile the quantum component of the code file into quantum circuits, so it can represent both pure-quantum and hybrid algorithms.

## Documentation

- [Proposed language API](docs/exqueri-api.md)
- [Legacy prototype documentation](docs/DOC.md)

## Development setup

Use Python 3.13 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
From the repository root, install the package and development dependencies:

```console
uv sync --locked
```

Run the automated tests:

```console
uv run --locked pytest
```

If dependency downloads fail with an `UnknownIssuer` certificate error, use
`uv --system-certs sync --locked` to trust certificates from the operating system.

The smoke tests check that `exqueri` is installed and run a one-qubit circuit on
Qiskit Aer: prepare one, measure it, and verify all 32 shots return one. Execution
is local and does not require an IBM Quantum account.

`pyproject.toml` declares the dependencies, and `uv.lock` records their resolved
versions. Commit both when changing dependencies. `.python-version` selects
Python 3.13; `.venv` and generated build/test files are ignored.

GitHub Actions runs the tests and builds distributions on Windows and Linux.

Build a wheel and source distribution with:

```console
uv build
```

## Implementation status

```python
import exqueri as xq
```

The installed `exqueri` package lives in `src/exqueri/`. It supports isolated
`@xq.program` builds, fixed-width registers, Boolean and bitwise expressions,
predicate-dependent phase, terminal measurement, per-shot output expressions,
ideal execution, and reusable `@xq.unitary` operations with `xq.adjoint`. See the
[implementation guide](docs/implementation.md) for supported operations,
architecture, examples, and current restrictions.

Run the four-item Grover example from section 1 of the proposal:

```console
uv run --locked python examples/grover_four.py
```

The ideal result is `{2: 100}`. Private scratch allocation in unitaries,
mid-circuit feedback, and the later sections of the API remain future work.

The earlier prototype remains in `src/qpl/exqueri.py`, with its example in
`src/program.py`. These files use the legacy API and are not exported by the new
package.
