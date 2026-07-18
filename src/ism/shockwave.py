"""Traffic shockwaves: why a jam travels backwards, and how fast.

The counter-intuitive fact
--------------------------
When traffic hits a bottleneck — an incident, a lane drop, a tunnel entrance —
a jam forms. That jam does not sit still, and it does not move forward with the
cars. It travels *backwards*, upstream, against the direction of travel, at a
speed that has nothing to do with how fast any individual car is going. A driver
five kilometres back will hit the wall of brake lights minutes before any of the
cars that caused it reach them.

This is a shockwave, and it is one of the genuinely non-obvious results in
traffic engineering. It falls straight out of one conservation law — cars are
neither created nor destroyed on a road — combined with the relationship between
how densely packed traffic is and how fast it flows.

The fundamental diagram
-----------------------
Everything rests on one curve: flow (vehicles per hour past a point) as a
function of density (vehicles per km of road). It has a hump. At zero density,
zero flow (no cars, nothing passes). At jam density, zero flow again (bumper to
bumper, nobody moves). In between is a peak — the road's capacity. The Greenshields
model makes this a parabola, which is the honest simplification: real fundamental
diagrams are messier, but the parabola captures every qualitative behaviour that
matters and hides none of them behind fitted constants.

The shockwave speed
-------------------
When two traffic states meet — free-flow upstream running into a jam downstream —
the boundary between them moves at a speed given by the *slope of the line
joining the two states on the fundamental diagram*:

    wave speed = (flow_downstream - flow_upstream) / (density_downstream - density_upstream)

That slope is frequently negative. A negative wave speed means the boundary
moves upstream — backwards — which is exactly the jam propagating toward
oncoming drivers. This module computes that speed from first principles and
makes the sign, and the counter-intuition, explicit.

Honest about the model
----------------------
This is the LWR (Lighthill-Whitham-Richards) kinematic wave model with a
Greenshields fundamental diagram. It is a first-order model: it captures shock
formation and propagation exactly, and deliberately ignores acceleration
dynamics, driver reaction time, and lane-changing. Those belong to higher-order
models. For "which way does the jam move and how fast", first-order is the right
tool and the added sophistication would obscure the answer.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FundamentalDiagram:
    """Greenshields flow-density relationship for a road.

    ``free_flow_speed`` is the speed at near-zero density (the limit).
    ``jam_density`` is bumper-to-bumper, where flow stops.
    """

    free_flow_speed_kmh: float
    jam_density_veh_km: float

    def __post_init__(self) -> None:
        if self.free_flow_speed_kmh <= 0:
            raise ValueError("free-flow speed must be positive")
        if self.jam_density_veh_km <= 0:
            raise ValueError("jam density must be positive")

    def speed(self, density: float) -> float:
        """Greenshields: speed falls linearly from free-flow to zero at jam."""
        self._check_density(density)
        return self.free_flow_speed_kmh * (1 - density / self.jam_density_veh_km)

    def flow(self, density: float) -> float:
        """Flow = density × speed. The parabola with a peak at capacity."""
        return density * self.speed(density)

    @property
    def critical_density(self) -> float:
        """Density at maximum flow — half of jam density for Greenshields.

        Below this, more cars means more throughput. Above it, more cars means
        *less* — the road is over-saturated and adding vehicles actively reduces
        how many get through. Critical density is the knife-edge every ramp
        meter is trying to keep the road just below."""
        return self.jam_density_veh_km / 2

    @property
    def capacity(self) -> float:
        """Maximum flow the road can carry, at critical density."""
        return self.flow(self.critical_density)

    def _check_density(self, density: float) -> None:
        if density < 0:
            raise ValueError("density cannot be negative")
        if density > self.jam_density_veh_km:
            raise ValueError(
                f"density {density} exceeds jam density {self.jam_density_veh_km}; "
                f"a road cannot hold more vehicles than bumper-to-bumper"
            )


@dataclass(frozen=True, slots=True)
class TrafficState:
    """One uniform stretch of traffic: a density, and what it implies."""

    density_veh_km: float
    diagram: FundamentalDiagram

    @property
    def speed_kmh(self) -> float:
        return self.diagram.speed(self.density_veh_km)

    @property
    def flow_veh_h(self) -> float:
        return self.diagram.flow(self.density_veh_km)

    @property
    def is_congested(self) -> bool:
        """Above critical density: the over-saturated branch of the diagram."""
        return self.density_veh_km > self.diagram.critical_density


@dataclass(frozen=True, slots=True)
class Shockwave:
    """The moving boundary between two traffic states."""

    upstream: TrafficState
    downstream: TrafficState
    speed_kmh: float

    @property
    def moves_upstream(self) -> bool:
        """A negative wave speed means the boundary travels against traffic.

        This is the whole counter-intuition: the back of a jam races toward
        drivers who are still in free flow, arriving before any of the cars that
        formed it. A positive speed means the boundary washes downstream (a jam
        clearing, or a moving bottleneck)."""
        return self.speed_kmh < 0

    @property
    def is_stationary(self) -> bool:
        return abs(self.speed_kmh) < 1e-9


def shockwave(upstream: TrafficState, downstream: TrafficState) -> Shockwave:
    """The speed of the boundary where two traffic states meet.

    Straight from conservation of vehicles: the wave speed is the slope of the
    chord joining the two states on the flow-density diagram. No calculus, no
    fitted parameters — just the difference in flow over the difference in
    density. That this single ratio predicts a backward-moving jam is the
    result worth internalising.
    """
    if upstream.diagram is not downstream.diagram:
        raise ValueError(
            "both states must share the same fundamental diagram; comparing "
            "states on different roads is meaningless"
        )
    dq = downstream.flow_veh_h - upstream.flow_veh_h
    dk = downstream.density_veh_km - upstream.density_veh_km
    if abs(dk) < 1e-9:
        # Same density both sides: no boundary, no wave.
        return Shockwave(upstream, downstream, 0.0)
    return Shockwave(upstream, downstream, dq / dk)


@dataclass(frozen=True, slots=True)
class QueueForecast:
    """How far a jam has grown, and reached, after a given time."""

    wave_speed_kmh: float
    elapsed_h: float
    queue_length_km: float
    reaches_upstream_point: bool


def project_queue(
    wave: Shockwave, elapsed_h: float, upstream_point_km: float
) -> QueueForecast:
    """Where the back of the queue is after ``elapsed_h`` hours.

    Turns an abstract wave speed into the operational question that actually
    matters: has the jam reached the on-ramp / the previous junction / the
    driver we need to warn yet? The queue grows at the wave speed; a driver at
    ``upstream_point_km`` behind the bottleneck is caught once the wave has
    travelled that far.
    """
    if elapsed_h < 0:
        raise ValueError("elapsed time cannot be negative")
    if upstream_point_km < 0:
        raise ValueError("upstream distance cannot be negative")

    # Distance the back of the queue has travelled upstream (positive number).
    grown = abs(wave.speed_kmh) * elapsed_h if wave.moves_upstream else 0.0
    return QueueForecast(
        wave_speed_kmh=wave.speed_kmh,
        elapsed_h=elapsed_h,
        queue_length_km=grown,
        reaches_upstream_point=grown >= upstream_point_km,
    )
