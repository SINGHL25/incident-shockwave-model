"""Tests as claims about how jams move — including the backwards one."""

import pytest

from ism.shockwave import (
    FundamentalDiagram,
    TrafficState,
    project_queue,
    shockwave,
)

# A typical urban arterial: 60 km/h free-flow, 200 veh/km jam density.
FD = FundamentalDiagram(free_flow_speed_kmh=60.0, jam_density_veh_km=200.0)


def state(density):
    return TrafficState(density, FD)


class TestFundamentalDiagram:
    def test_zero_density_means_free_flow_speed(self):
        assert FD.speed(0) == pytest.approx(60.0)

    def test_jam_density_means_zero_speed(self):
        assert FD.speed(200) == pytest.approx(0.0)

    def test_zero_and_jam_density_both_mean_zero_flow(self):
        assert FD.flow(0) == pytest.approx(0.0)
        assert FD.flow(200) == pytest.approx(0.0)

    def test_capacity_is_at_critical_density(self):
        assert FD.critical_density == pytest.approx(100.0)
        # Greenshields capacity = free_flow * jam / 4.
        assert FD.capacity == pytest.approx(60 * 200 / 4)

    def test_a_density_beyond_jam_is_physically_impossible(self):
        with pytest.raises(ValueError, match="exceeds jam density"):
            FD.speed(250)

    def test_negative_density_is_rejected(self):
        with pytest.raises(ValueError, match="negative"):
            FD.speed(-1)


class TestTrafficState:
    def test_light_traffic_is_not_congested(self):
        assert not state(40).is_congested

    def test_heavy_traffic_is_congested(self):
        assert state(160).is_congested

    def test_the_same_flow_occurs_at_two_densities(self):
        # The parabola is symmetric: a given flow below capacity happens once
        # in free flow and once in congestion. This ambiguity is why flow alone
        # never tells you the traffic state — you need density too.
        free = state(40)
        congested = state(160)
        assert free.flow_veh_h == pytest.approx(congested.flow_veh_h)
        assert free.is_congested != congested.is_congested


class TestTheBackwardJam:
    def test_a_jam_behind_free_flow_travels_upstream(self):
        # THE headline. Free-flowing traffic (upstream) runs into a dense jam
        # (downstream, at a bottleneck). The boundary moves BACKWARDS.
        upstream = state(50)    # free-flowing
        downstream = state(180) # jammed at the bottleneck
        w = shockwave(upstream, downstream)
        assert w.moves_upstream
        assert w.speed_kmh < 0

    def test_the_wave_speed_is_unrelated_to_vehicle_speed(self):
        # Cars in the jam crawl; cars upstream do 50+ km/h. The wave does
        # neither — it's the chord slope, a different number entirely.
        upstream = state(50)
        downstream = state(180)
        w = shockwave(upstream, downstream)
        assert abs(w.speed_kmh) != pytest.approx(upstream.speed_kmh, abs=1.0)
        assert abs(w.speed_kmh) != pytest.approx(downstream.speed_kmh, abs=1.0)

    def test_a_recovery_boundary_also_moves_upstream(self):
        # Subtle and worth pinning: when jammed traffic (upstream) discharges
        # into free flow (downstream), that boundary ALSO moves upstream — it's
        # the back of the jam eating into the queue as vehicles peel off the
        # front. Both forming and clearing jams have upstream-moving boundaries;
        # what differs is which state sits on which side. The naive "clearing =
        # forward wave" intuition is simply wrong.
        upstream = state(180)
        downstream = state(50)
        w = shockwave(upstream, downstream)
        assert w.moves_upstream

    def test_a_forward_wave_needs_the_denser_state_downstream(self):
        # A genuinely forward-washing boundary: lighter traffic upstream feeding
        # slightly denser (but still uncongested) traffic downstream, both below
        # capacity, so the chord slope is positive.
        w = shockwave(state(20), state(80))
        assert not w.moves_upstream

    def test_equal_densities_make_no_wave(self):
        w = shockwave(state(80), state(80))
        assert w.is_stationary

    def test_states_on_different_roads_cannot_be_compared(self):
        other = FundamentalDiagram(80, 150)
        with pytest.raises(ValueError, match="same fundamental diagram"):
            shockwave(TrafficState(50, FD), TrafficState(50, other))


class TestQueueForecast:
    def test_the_queue_grows_at_the_wave_speed(self):
        w = shockwave(state(50), state(180))
        # After 0.1h (~6 min), the back of the queue is |speed|*0.1 km upstream.
        f = project_queue(w, elapsed_h=0.1, upstream_point_km=10.0)
        assert f.queue_length_km == pytest.approx(abs(w.speed_kmh) * 0.1)

    def test_a_driver_far_upstream_is_not_yet_caught(self):
        w = shockwave(state(50), state(180))
        f = project_queue(w, elapsed_h=0.05, upstream_point_km=10.0)
        assert not f.reaches_upstream_point

    def test_given_enough_time_the_queue_reaches_the_upstream_point(self):
        w = shockwave(state(50), state(180))
        f = project_queue(w, elapsed_h=2.0, upstream_point_km=1.0)
        assert f.reaches_upstream_point

    def test_a_forward_wave_does_not_grow_an_upstream_queue(self):
        # A boundary washing downstream (lighter into denser-but-uncongested)
        # doesn't queue drivers behind it.
        w = shockwave(state(20), state(80))
        assert not w.moves_upstream
        f = project_queue(w, elapsed_h=1.0, upstream_point_km=1.0)
        assert f.queue_length_km == 0.0
        assert not f.reaches_upstream_point

    def test_negative_time_is_rejected(self):
        w = shockwave(state(50), state(180))
        with pytest.raises(ValueError, match="negative"):
            project_queue(w, elapsed_h=-1, upstream_point_km=1.0)
