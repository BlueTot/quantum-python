# Building and running programs

The implementation covers building and running programs and the register and
expression operators in sections 1 and 2 of the [API proposal](exqueri-api.md).

## Program lifecycle

```python
import exqueri as xq

@xq.program
def read_value(value):
    word = xq.uint(3, init=value)
    return xq.measure(word)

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

Return a measurement, an expression over measurements, a nested tuple of
these outputs, or `None`.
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
| `xq.bit(init=0)`, `xq.uint(width, init=0)` | Basis-state allocation; positive widths and fitting nonnegative integer initial values |
| `word.width`, `word[j]`, iteration | Build-time width and little-endian qubit views; index zero is least significant |
| `xq.h(word)` | Hadamard on each wire |
| `xq.x(bit)`, `xq.z(bit)`, `xq.rx(bit, theta)` | Single-qubit gates; rotation angles are finite real radians |
| `xq.phase(theta)`, `xq.phase(theta * predicate)` | Constant or predicate-dependent phase, preserving global phase |
| `xq.measure(register)` | Terminal computational-basis measurement, yielding a deferred handle |

Predicates reference their source wires. Creating one emits no gates; consuming
it in `phase` reads those wires at that point in the circuit. After the first
measurement, additional measurements are allowed, but allocating qubits or
applying gates is rejected in this initial implementation.

## Registers and expressions

`xq.bit()` and `word[j]` produce Boolean operands. `xq.uint(w)` produces an
unsigned word, including when `w == 1`. Measuring a register preserves its
operand type for use in subsequent expressions. A directly returned
measurement still yields a Python `int`, including for a single bit.

| Expression | Operands | Result |
| --- | --- | --- |
| `x == k`, `x != k` | Bit or word and a fitting literal | Boolean |
| `word < k` | Unsigned word and a fitting literal | Boolean |
| `a ^ b`, `a & b` | Two Booleans or two unsigned words of equal width | Boolean or same-width word |
| `~p` | Boolean | Boolean complement |
| `theta * p`, `p * theta` | Finite real angle and a quantum Boolean | Angle for `xq.phase` |

Bitwise operators also accept fitting literals on either side. Boolean
operands accept `True`, `False`, `1`, and `0`. Unsigned operands accept
Python integers from zero through `2**width - 1`. All symbolic
operands in an expression must come from the same build and belong to the
same domain (quantum or shot-classical). Use parentheses around comparisons,
as in `(word < 3) & (word != 0)`. Python conditionals and chained comparisons
require a concrete truth value and raise a build-time error on symbolic values.

```python
import exqueri as xq

@xq.program
def parity():
    word = xq.uint(2)
    xq.h(word)
    odd = word[0] ^ word[1]
    xq.phase(0.5 * odd)
    low, high = xq.measure(word[0]), xq.measure(word[1])
    return low, high, low ^ high

for low, high, odd in parity.build().run(shots=32).samples():
    assert odd is bool(low ^ high)
```

Here `odd` in the builder reads live wires when the phase is applied. The
returned parity uses the two recorded bits from the same shot. It requires
no additional measurement. Returned Boolean expressions yield Python `bool`
values and returned word expressions yield `int` values.

Direct register equality and inequality phases use a controlled phase gate.
The general lowering constructs a diagonal with one entry per assignment of
the distinct source wires. For a predicate reading `n` wires this requires
`2**n` entries at export or run time, and no scratch qubits.

## Reusable unitary operations

```python
@xq.unitary
def prepare(bit, theta):
    xq.h(bit)
    xq.rx(bit, theta)
    xq.phase(theta)

@xq.program
def round_trip():
    bit = xq.bit()
    prepare(bit, 0.3)
    xq.adjoint(prepare)(bit, 0.3)
    return xq.measure(bit)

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

- `expressions.py` defines the typed handles, pure operators, and evaluation
  rules shared by phase lowering and shot decoding.
- `core.py` owns context-local construction, operation validation, and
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
