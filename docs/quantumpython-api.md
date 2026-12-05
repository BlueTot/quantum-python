# QuantumPython API proposal

The initial building/running implementation and its supported subset are
documented in [the implementation guide](implementation.md). The remaining
features below are proposals unless that guide explicitly lists them as supported.

**Status** — proposed Python-embedded language targeting Qiskit. The examples are a specification for a future version of `qython`. The existing repository implements a subset with different names and execution semantics.

The central design decision is that **expressions describe properties, and operations say what to do with them**. Given `p = (x == 6)`, a program can coherently control a reversible operation with `qif(p)`, change relative phase with `phase(pi * p)`, or observe the property with `measure(p)`. Only the third produces a classical answer.

## 1. Building and running a program

```python
from math import pi
import qython as q

@q.program
def grover_four(marked):
    x = q.uint(2)
    q.h(x)
    q.phase(pi * (x == marked))
    q.h(x)
    q.phase(pi * (x != 0))
    q.h(x)
    return q.measure(x)

circuit = grover_four.build(2)
result = circuit.run(shots=100, backend="ideal")
print(result.counts())                 # {2: 100}
```

`marked` is an ordinary Python integer known while building. `x` is a handle to qubits in this program. `measure(x)` returns a handle to a classical unsigned value produced **during a shot**. Only `run` produces concrete samples in Python. Multiple measurements returned together belong to the same shot. Building a second program creates an independent circuit.

| API | Meaning | Motivation |
|---|---|---|
| `@q.program`, `fn.build(args)` | Run the Python builder with known inputs and record a circuit, its checks, and its declared output shape. | Separate describing a circuit from sampling it. |
| `@q.unitary` | Define an operation on quantum arguments. Check that the body is reversible, including cleanup of private scratch. | A block with this contract can be controlled or inverted. |
| `q.adjoint(op)(args)` | Apply the inverse of a declared unitary, reversing operation order and inverting each operation. Preserve phase conventions when composing or controlling it. | Reuse arithmetic, basis changes and preparations backwards. |
| `circuit.run(backend=..., shots=n)` | Lower to the selected target and execute independent repetitions, producing one output per shot. | Make the device and sampling decision at the call site. |
| `result.samples()`, `result.counts()` | Return per-shot Python outputs or a histogram. Tuples retain register order and correlations. | A Bell pair measured in one shot produces a pair from that same execution. |

## 2. Registers and expressions

| API | Meaning | Motivation |
|---|---|---|
| `q.bit(init=0)` | Allocate one qubit in a specified computational-basis state, 0 or 1. | Give flags and data qubits a simple type. |
| `q.uint(width, init=0)` | Allocate a fixed-width unsigned register. Require a positive, known width and a fitting initial value. | Make overflow and resource use predictable. |
| `x[j]`, `x.width` | The first is a qubit view, with bit 0 the least significant. The second is a Python integer known at build time. Iterating over a word yields its wires in increasing index order. | Express controlled powers, bit algorithms and fixed loops without observing the value. |
| `x == k`, `x != k`, `x < k`, `a ^ b`, `a & b`, `~p` | Build pure, typed expressions over computational-basis labels. Predicate operations are Boolean. Bitwise operations on unsigned words retain their width. Combinations of shot-classical expressions stay classical. | Reuse one predicate for control, phase or measurement. Truth conversion in ordinary Python raises an error for both quantum and shot-classical expressions. |
| Python integer or Boolean literals | Build-time constants. Width-check literals when interpreted as register operands. | Comparing with six should not require three extra qubits containing six. |

An expression references its operands. `p = (x == 6)` followed by an update to `x` and then `q.measure(p)` observes the **updated** register. A Python assignment `alias = x` names the same wires. For v1, require matching widths for register-to-register arithmetic and equal widths for swaps. Expressions supplied to quantum operations must use the supported pure operators. Ordinary Python can generate such expressions from static inputs.

## 3. Reversible operations

| API | Exact effect | Motivation |
|---|---|---|
| `y ^= f(x)` | On basis labels, map `(x, y)` to `(x, y XOR f(x))`. Require the target wires to be disjoint from the inputs to `f`. | Compute any supported Boolean or bitstring-valued expression into a target while preserving its input. Applying it twice restores the target. |
| `y += k`, `y -= k` | Add or subtract modulo `2**y.width`. The right operand may be a fitting constant or a disjoint same-width register expression. | Give counters and quantum walks the familiar arithmetic they need. The wraparound rule makes these updates reversible. |
| `q.swap(a, b)` | Exchange two distinct, equally sized registers coherently. | Move quantum information between wires without measuring it. |
| `q.h(x)` | Apply a Hadamard to each qubit. On one bit, it maps zero to the equal positive superposition and one to the equal superposition with a minus on the one component. It is its own inverse. | Both prepares superposition from zero and allows later phase differences to become observable. |
| `q.x(b)`, `q.z(b)` | Flip a qubit's basis label, or negate the amplitude of its one component, respectively. | Make corrections and elementary operations easy to recognise. `q.x(b)` is equivalent to `b ^= 1`. |
| `q.rx(b, theta)` | Apply a one-qubit X rotation with convention `exp(-i theta X / 2)`, in radians. | A QAOA mixer needs continuously adjustable mixing. |
| `q.phase(angle_expr)` | Multiply the amplitude of each basis component `v` by `exp(i * angle_expr(v))`. The expression is real-valued, in radians. Booleans and single-bit labels lift to 0 or 1 in an angle expression. A phase constant across all components is global until this block is coherently controlled; preserve it when defining a reusable unitary. | One operation covers sign marking, parity oracles, and cost phases. Angles are real arithmetic, separate from the modular arithmetic of a register update. |
| `with q.qif(p): ...` | Apply the body's unitary on components satisfying `p` and identity elsewhere. Preserve coherence across them. Restore predicate workspace before exit. | Provide a genuine quantum conditional. The body can alter other registers while the predicate inputs are held read-only. |
| `with q.computed(expr) as t: ...` | Compute into fresh zeroed scratch, lend the resulting value read-only, then reverse the computation. Its source wires remain read-only in the scope. | Share a costly expression across several operations with a checkable lifetime. |

For v1, coherent bodies admit reversible operations only. Reject a measurement, reset, mutation of a predicate source, or an overlapping update such as `x ^= x`. The last would send every basis input to zero. Some safe programs fall outside these conservative checks. A useful diagnostic identifies the conflicting source and operation.

## 4. Observation and control flow

| API | Effect | Motivation |
|---|---|---|
| `q.measure(x)` | Projectively measure a register in the computational basis and return a shot-classical bit or integer. Keep the wires in the projected state. | A later operation can reuse the post-measurement qubits. A second immediate measurement agrees with the first in the ideal model. |
| `q.measure(p)` for a Boolean expression | Measure just whether the predicate is true. Within the observed truth-value subspace, preserve relative amplitudes. | Reading parity can reveal an error syndrome while preserving a logical superposition. |
| `with q.mif(c): ...` | Use a shot-classical Boolean to decide whether the controller runs the body. Allow `with q.mif(~c)` for the complementary case. | Express feedback without creating a Python branch on an unavailable value. |
| `for j in range(n): ...` | Python repeats circuit construction when `n` is known while building. The resulting circuit has a fixed sequence of operations. | Covers Grover rounds, controlled powers and bounded walk steps. |
| `q.repeat_until(attempt, max_attempts=k)` | Proposed dynamic extension. Build an attempt block that returns a fresh measured success bit each iteration. Run up to `k >= 1` attempts; stop on success. Return a shot-classical bit indicating success before the cap. | Express heralded preparation. The attempt defines recovery or initialisation for retry. Exhausting the budget is observable. |
| `q.reset(b)` | Prepare the addressed qubit in zero, discarding its prior quantum information. | Reinitialise after measurement or a failed preparation. Resetting entangled scratch can destroy coherence, so it cannot implement `computed` cleanup. |

Two distinct measurements expose the value of this API. On the Bell state `(|00⟩ + |11⟩)/√2`, `q.measure(a ^ b)` yields zero and leaves the Bell state intact. `(q.measure(a), q.measure(b))` produces either `(0, 0)` or `(1, 1)` and leaves the corresponding basis state. Both report even parity. Only the first preserves interference between the two possibilities.

A coherent loop with an unknown stopping time has no convenient general contract in this first design. A fixed Python loop containing `qif` expresses coherent bounded steps where each step is reversible. Measured repetition has its own result and execution requirements. The backend validator must reject unsupported feedback or select a lowering with the same per-shot semantics. Restarting a circuit in Python changes those semantics.

## 5. Two examples that exercise the rules

### Coherent quantum walk

```python
@q.program
def walk(steps):
    position = q.uint(4, init=8)
    coin = q.bit()
    for _ in range(steps):
        q.h(coin)
        with q.qif(coin == 0):
            position -= 1
        with q.qif(coin == 1):
            position += 1
    return q.measure(position)
```

The conditional shift is reversible because the coin is preserved and position wraps modulo 16. After three steps the ideal distribution on positions 5, 7, 9 and 11 is `(1, 5, 1, 1)/8`. Measuring the coin before each move and using `mif` changes it to `(1, 3, 3, 1)/8`. The different spelling predicts a different experiment.

### One recovery round for the three-qubit bit-flip code

```python
def correct_bit_flip(a, b, c):
    left  = q.measure(a ^ b)
    right = q.measure(b ^ c)
    with q.mif(left & ~right):
        q.x(a)
    with q.mif(left & right):
        q.x(b)
    with q.mif(~left & right):
        q.x(c)
```

This ordinary Python helper emits operations into its enclosing program. Its input contract is an encoded state `α|000⟩ + β|111⟩` with at most one physical bit flip. In the middle-flip case both parities are odd on both occupied basis states. Hence the two classical flags identify the middle qubit while preserving the encoded amplitudes. Recovery returns the state to the code space. Phase errors and faults during recovery require a stronger code and noise model.

## 6. Algorithm libraries over the core

These abstractions are worth naming once a compiler can show the underlying operation. They need not all be primitive instructions.

| Operation | Contract and reason to include it |
|---|---|
| `q.mul_mod(y, k, N)` | For `0 ≤ y < N`, map `y` to `k*y mod N`. Leave other representable labels fixed. Require N ≥ 2 with N − 1 fitting in y and `gcd(k, N) == 1`. This permutation makes the controlled modular powers in Shor's order finding readable. |
| `q.qft(x)` and `q.adjoint(q.qft)(x)` | Forward amplitude kernel `exp(+2πijk/D)/√D` for `D = 2**x.width`, in numeric register order. The inverse has the negative sign; output bit reversals are internal to the lowering. Give Fourier sampling in order finding an explicit, inspectable basis change. |
| `q.X(b)`, `q.Z(b)`, later `q.Y(b)` | Construct Pauli operators as data. Products express joint observables; real sums of Hermitian terms can describe a Hamiltonian. Lowercase `q.x` and `q.z` apply gates. Uppercase constructors leave the state untouched. |
| `q.measure_pauli(P)` | Projectively measure a Hermitian Pauli string and return a shot-classical sign, +1 or −1. A computational parity bit `s` corresponds to sign `(-1)**s`. Extend syndrome extraction to other bases. |
| `q.evolve(H, t, method=...)` | Request `exp(-itH)` with ℏ = 1. For approximate synthesis require an explicit method such as a first-order product formula with named step count and term order. Report the chosen decomposition. This exposes the approximation used in a simulation. |
| `q.estimate(preparation, observable, shots=n, backend=...)` | Host operation that repeatedly prepares the state and samples the observable, returning an estimated expectation and sampling uncertainty. `preparation` supplies a fresh state on the named wires on every execution. Document shot allocation for sums of observables. This is the useful interface for an outer classical optimiser. |

For example, one QAOA layer for a MaxCut instance with a fixed classical edge list can be written using the core operations. Here the Python `sum` accumulates a real phase angle, so a cut score cannot overflow a narrow quantum integer.

```python
@q.unitary
def maxcut_layer(bits, edges, gamma, beta):
    angle = sum(-gamma * (bits[u] ^ bits[v]) for u, v in edges)
    q.phase(angle)
    for bit in bits:
        q.rx(bit, 2 * beta)
```

The first line builds an expression. The phase operation changes relative phases according to the cut score. The rotations let those differences affect future sampling. One layer makes no promise that its parameters improve the expected cut.

## 7. Inspection is part of the public API

| API | Question it answers |
|---|---|
| `circuit.explain()` | For each source operation, which registers does it read or change? Which changes are coherent, which are observations, and when is scratch cleaned? Generate these descriptions from operation contracts. |
| `circuit.trace(backend="ideal")` | For small examples, what amplitudes or outcome probabilities occur after this line? Label wire order, measurement outcomes and probabilities. After measurement show conditional branches or their mixture. A subsystem of an entangled state may require a reduced density matrix. |
| `circuit.resources(target=...)` | How many logical data and scratch qubits are simultaneously live? What depth and two-qubit gate count does this target-specific lowering produce? Keep logical and compiled figures distinct. |
| `circuit.to_qiskit()` | What circuit implements these statements? Keep a mapping from source operations to generated instructions so readers can expand one block at a time. |

A trace is simulator instrumentation. `explain` can remain useful after full-state simulation becomes too expensive, because it describes operation contracts. A compiler should distinguish a guaranteed statement such as “this operation preserves parity” from an observation on one simulated input.

## 8. Path from the existing repository

| Current API or implementation | Proposed change |
|---|---|
| `qsv`, `qconst`, `.states`, `@parallelize` | Use fixed-width `uint` and `bit` handles, host constants and symbolic expressions. A statement is recorded once and acts linearly on the state. |
| `store`, `h` and `qif` | Rename XOR update, keep Hadamard, and make coherent condition scopes nest correctly. Restore predicate scratch. |
| `_QuantumManager`, `@auto_execute`, eager `measure` | Scope the builder to one program. Add build/run separation and shot-classical result handles. |
| `qmemcount`, `printqc` | Expose source-level explanations, live resource counts and circuit export on the built program. |

**First release.** Build one clean path from registers, predicates, H, XOR, phase and `qif` through terminal measurement, an ideal simulator and inspection. Use the four-item Grover script as the end-to-end test. Add register increments and the coherent walk next. Then add property measurement and feedback with the recovery example. Modular arithmetic, QFT, dynamic repetition and operator algebra can each be introduced against an algorithm that needs them.

### References

- [QuantumPython implementation](https://github.com/BlueTot/quantum-python/blob/25ed279a379918a103e842666448e257b887462f/src/qpl/qython.py) and [current example](https://github.com/BlueTot/quantum-python/blob/25ed279a379918a103e842666448e257b887462f/src/program.py).
- [Qrisp quantum function injection and uncomputation](https://www.qrisp.eu/reference/Core/Function%20Injection.html).
- [IBM documentation on executing dynamic circuits and device restrictions](https://quantum.cloud.ibm.com/docs/en/guides/execute-dynamic-circuits).
- [IBM course on Grover search](https://quantum.cloud.ibm.com/learning/en/modules/computer-science/grovers) and [Shor order-finding tutorial](https://quantum.cloud.ibm.com/docs/en/tutorials/shors-algorithm).
