# Building and running programs

The implementation covers the program lifecycle in section 1 of the
[API proposal](quantumpython-api.md), plus the supporting operations needed by
its four-item Grover example. The proposal also describes future features;
the supported subset and restrictions are listed below.

## Program lifecycle

```python
import qython as q

@q.program
def read_value(value):
    word = q.uint(3, init=value)
    return q.measure(word)

circuit = read_value.build(6)
result = circuit.run(backend="ideal", shots=32)
assert result.counts() == {6: 32}
```

Decorating a function does not execute it. Each `.build()` call executes the
Python builder once, with ordinary Python arguments, in a fresh build context.
It records operations and the declared output shape without running a simulator.
Ordinary helper functions and fixed Python loops can emit operations into that
context. Register and measurement handles belong to one build and cannot be
used in another build.

Return a measurement handle, a tuple of handles (including nested tuples), or
`None`. Returning a quantum register or an arbitrary Python value is an error.
Repeated occurrences of a handle in the output refer to the same measured value.
Neither quantum handles nor shot-classical handles can be used as Python truth
values: their values are unavailable during construction.

`.run()` supports the local noiseless `"ideal"` backend, implemented using Qiskit
Aer. `shots` must be a positive integer and defaults to 1024. The optional
`seed` argument makes simulator sampling reproducible for tests and demos.
`samples()` returns one Python output per shot; `counts()` returns a histogram
of those outputs. Tuple order and correlations are preserved. Returned containers
can be modified without changing the stored result.

`.to_qiskit()` returns a fresh Qiskit circuit for inspection. Editing that export
does not change the built program or subsequent executions.

## Supporting operations

| Operation | Supported behavior |
| --- | --- |
| `q.bit(init=0)`, `q.uint(width, init=0)` | Basis-state allocation; positive widths and fitting nonnegative integer initial values |
| `word.width`, `word[j]`, iteration | Build-time width and little-endian qubit views; index zero is least significant |
| `q.h(word)` | Hadamard on each wire |
| `q.x(bit)`, `q.z(bit)`, `q.rx(bit, theta)` | Single-qubit gates; rotation angles are finite real radians |
| `word == k`, `word != k` | Pure predicates against fitting integer constants |
| `q.phase(theta)`, `q.phase(theta * predicate)` | Constant or predicate-dependent phase, preserving global phase |
| `q.measure(register)` | Terminal computational-basis measurement, yielding a deferred handle |

Predicates reference their source wires. Creating one emits no gates; consuming
it in `phase` reads those wires at that point in the circuit. After the first
measurement, additional measurements are allowed, but allocating qubits or
applying gates is rejected in this initial implementation.

## Reusable unitary operations

```python
@q.unitary
def prepare(bit, theta):
    q.h(bit)
    q.rx(bit, theta)
    q.phase(theta)

@q.program
def round_trip():
    bit = q.bit()
    prepare(bit, 0.3)
    q.adjoint(prepare)(bit, 0.3)
    return q.measure(bit)

assert round_trip.build().run(shots=16).counts() == {0: 16}
```

Unitary bodies emit reversible operations on existing handles and return `None`.
They may call other declared unitaries. `adjoint` accepts only a declared unitary,
reverses the complete recorded operation sequence, and preserves phase conventions.
Applying `adjoint` twice restores the forward operation.

Measurement and allocation inside a unitary are rejected. In particular, private
scratch allocation is deliberately unsupported until the compiler can verify its
cleanup. Python side effects in builder functions are ordinary construction-time
side effects; `adjoint` reverses quantum operations, not arbitrary Python effects.

## Architecture and extension points

- `core.py` owns context-local construction, immutable handles, validation, and
  recorded operations. Built programs retain immutable operation and output trees.
- `runtime.py` lowers those operations to fresh Qiskit circuits and decodes shot
  memory using explicit classical-bit positions. It owns the simulator boundary.
- `unitary.py` captures reversible blocks and represents inversion explicitly.

Keep future operations explicit in the recorded representation and add validation
and lowering together. Tests should first demonstrate a missing behavior, then
verify it through both construction and an appropriate circuit-level assertion.
Use amplitude or operator checks for phase-sensitive behavior; counts alone
cannot establish preservation of coherence or global phase in reusable operations.

Arithmetic, XOR updates, `qif`, `computed`, predicate measurement, feedback, dynamic
repetition, algorithm libraries, and `explain`/`trace`/`resources` remain future work.

Run the section 1 demonstration with:

```console
uv run --locked python examples/grover_four.py
```

Its ideal result is `{2: 100}`. Run all tests with `uv run --locked pytest`.
