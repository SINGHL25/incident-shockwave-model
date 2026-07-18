# Incident Shockwave Model

**A jam doesn't sit still and doesn't move with the cars — it travels backwards, upstream, and reaches a driver 5 km back before any of the cars that caused it. This computes how fast, from first principles.**

▶ **[Open the animated demo](demo/index.html)** — watch the jam race backwards on a space-time diagram as car trajectories pile into the wave. Drag the densities and the wave speed changes live. Self-contained HTML.

![Python](https://img.shields.io/badge/python-3.12-3776AB)
![Demo](https://img.shields.io/badge/demo-animated%2C%20in%20browser-D6A23A)
![Tests](https://img.shields.io/badge/tests-20%20passing-2da44e)
![Dependencies](https://img.shields.io/badge/dependencies-none-6e7781)

---

## The 30-second version

| | |
|---|---|
| **Problem** | When traffic hits a bottleneck, a jam forms — and it propagates *backwards*, against traffic, at a speed unrelated to any vehicle's speed. This is one of the genuinely counter-intuitive results in traffic engineering, and it drives every queue-warning and ramp-metering decision. |
| **Solution** | The LWR kinematic-wave model with a Greenshields fundamental diagram. The shockwave speed is the slope of the chord joining two traffic states on the flow-density curve — falls straight out of conservation of vehicles. |
| **Result** | A negative wave speed, computed from first principles, that predicts exactly where the back of a queue will be after N minutes — the operational question that matters. 20 tests. |
| **Stack** | Python 3.12 · animated space-time JS/Canvas demo · pytest · GitHub Actions |

---

## Why the jam goes backwards

```mermaid
flowchart LR
    U["Free flow upstream<br/>50 veh/km · 45 km/h"] --> M{"Boundary"}
    D["Jam at bottleneck<br/>180 veh/km · 6 km/h"] --> M
    M --> W["wave = Δflow / Δdensity<br/><i>= chord slope</i>"]
    W --> N["−9 km/h<br/><i>negative → moves upstream</i>"]

    style D fill:#2a1518,stroke:#C8503E,color:#E6EAEE
    style N fill:#2a2410,stroke:#D6A23A,color:#E6EAEE
```

The wave speed is `(flow_down − flow_up) / (density_down − density_up)`. No calculus, no fitted parameters — just the difference in flow over the difference in density. That single ratio comes out **negative** when free-flow meets a jam, and negative means the boundary moves upstream:

```python
FD = FundamentalDiagram(free_flow_speed_kmh=60, jam_density_veh_km=200)
w = shockwave(TrafficState(50, FD), TrafficState(180, FD))
w.speed_kmh        # -9.0
w.moves_upstream   # True
```

Cars in the jam crawl at 6 km/h; upstream traffic does 45. The wave matches **neither** — it's a different number entirely, and there's a test asserting exactly that (`test_the_wave_speed_is_unrelated_to_vehicle_speed`).

---

## The test that caught my own mistake

While writing this I asserted that a *clearing* jam sends the wave downstream. The tests failed — because it's wrong. When jammed traffic discharges into free flow, that boundary *also* moves upstream: it's the back of the jam eating into the queue as cars peel off the front. Both forming and clearing jams have upstream-moving boundaries; what differs is which state sits on which side.

The corrected test is now in the suite, named `test_a_recovery_boundary_also_moves_upstream`, with the reasoning in the comment. The failure caught a genuine physics misconception in my own premise — which is what tests are for.

---

## From wave speed to a queue warning

The abstract speed becomes the operational question — has the jam reached the driver we need to warn?

```python
w = shockwave(TrafficState(50, FD), TrafficState(180, FD))
f = project_queue(w, elapsed_h=0.1, upstream_point_km=2.0)
f.queue_length_km        # how far back the wall of brake lights has reached
f.reaches_upstream_point # is the on-ramp caught yet?
```

---

## Honest about the model

This is first-order LWR. It captures shock formation and propagation **exactly**, and deliberately ignores acceleration, reaction time, and lane-changing — those belong to higher-order models. For "which way does the jam move and how fast", first-order is the right tool and more sophistication would obscure the answer. The Greenshields parabola is the honest simplification: real fundamental diagrams are messier, but the parabola captures every qualitative behaviour that matters and hides none behind fitted constants.

A density beyond jam density raises — a road cannot hold more vehicles than bumper-to-bumper, and pretending otherwise would return nonsense.

---

## Run it

```bash
pip install -e '.[dev]'
pytest                    # 20 passed
open demo/index.html      # drag densities, watch the wave
```

## Sources

Original work. The LWR model and Greenshields diagram are foundational public traffic-flow theory. No proprietary calibration or deployment data is used. See [docs/SOURCE-POLICY.md](docs/SOURCE-POLICY.md).

## Licence

MIT
