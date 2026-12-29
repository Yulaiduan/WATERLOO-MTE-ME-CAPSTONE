"""python -B -m unittest test_installed_suspension checks the indexed fixture.

Use analytical mm and N m checks and synthetic contacts. No hardware data.
"""
import math
import unittest
from unittest.mock import patch

import numpy as np

from bridge import compile_host
from cad.cable_options import options
from cad.f03_trials import ContactProbe, Trial, Profile
from cad.installed_suspension import (PRELOAD_MM, RIDE_H, compression_at_ride,
                                      indexed_route, spring_table, trim_study)
from cad.suspension import SPRINGS
from cad.suspension_trials import CablePlant, refine_contact, wrap_check
from combined_control import BEGIN, RENEW, LoadedPlant, run
from test_f03_trials import data
from test_suspension import R


class IntendedCrank(unittest.TestCase):
    def test_registration_and_independent_wrap(self):
        route = indexed_route(R)
        self.assertAlmostEqual(math.degrees(route.turnover), 90., places=4)
        self.assertAlmostEqual(math.degrees(R.turnover), 30., places=4)
        np.testing.assert_allclose(route.cable(math.pi/3), R.cable(0.), atol=1.e-10)
        self.assertLess(wrap_check(route)['max_arm_mm'], 1.e-7)
        self.assertTrue(all(route.cable(h)[1] < 0 for h in np.linspace(0., math.pi/3, 241)))

    def test_tackle_and_reference(self):
        route = indexed_route(R)
        x = compression_at_ride(R, route)
        self.assertAlmostEqual(x, 43.0813, places=4)
        self.assertAlmostEqual(x-PRELOAD_MM, compression_at_ride(R, route, 0.))
        length = options()['intended'].length
        self.assertAlmostEqual(x, PRELOAD_MM + (length(RIDE_H)-length(math.pi/2))/2)
        for bad in (-1., math.inf, math.nan):
            with self.assertRaises(ValueError):
                compression_at_ride(R, route, bad)

    def test_energy_gradient_and_tension(self):
        route = indexed_route(R)
        x = compression_at_ride(R, route)
        for coil in SPRINGS:
            report = spring_table(route, coil, x)
            self.assertAlmostEqual(report['rope_rate_N_mm'], coil.rate/4)
            ride = report['poses'][6]
            self.assertAlmostEqual(ride['rope_N'], x*coil.rate/2)
            self.assertAlmostEqual(ride['support_Nm'], 80.22553*coil.lb_in/300, places=4)
            sim = CablePlant(data('belt'), Trial(), Profile(), route, coil, x)
            def energy(h):
                dx = .5*(route.cable(h)[0] - route.cable(RIDE_H)[0])
                return coil.rate*(x+dx)**2/2000
            for h in np.deg2rad([5., 30., 55.]):
                torque = (energy(h-1.e-6)-energy(h+1.e-6))/2.e-6
                self.assertAlmostEqual(-sim.support([math.pi-h])[0], torque, places=5)

    def test_static_balance_keeps_reference_setting(self):
        route = indexed_route(R)
        ride = compression_at_ride(R, route)
        demand = 82.24986
        with patch('cad.installed_suspension.experiment', return_value={}) as simulate:
            study = trim_study(None, None, route, ride, demand)
        self.assertEqual(simulate.call_count, 8)
        delta = study['balance_preload_mm'] - PRELOAD_MM
        self.assertAlmostEqual(delta, 1.08707, places=5)
        self.assertAlmostEqual(spring_table(route, SPRINGS[0], ride+delta)['ride_assist_Nm'],
                               demand)

    def test_refinement_keeps_zero_delay(self):
        route = indexed_route(R)
        sim = CablePlant(data('belt'), Trial(physics_s=.0005), Profile(delay_ms=0),
                         route, SPRINGS[0], compression_at_ride(R, route))
        refine_contact(sim, .000125)
        self.assertEqual(sim.substeps, 40)
        self.assertEqual(len(sim.delayed), 0)


class IntervalRead(unittest.TestCase):
    def test_history_veto_keeps_raw_endpoint_loads(self):
        trial = Trial(force_N=0.)
        plant = LoadedPlant(trial)
        tick = BEGIN + RENEW + 5
        stats, rows = run(compile_host(), trial, 'lqr', plant=plant,
                          interval_supported=lambda: plant.tick != tick)
        self.assertEqual(stats['veto'], {'tick': tick, 'reason': 'support'})
        self.assertGreater(rows[-1]['min_wheel_N'], 1.)
        self.assertEqual(rows[-1]['valid'], 0)

    def test_single_dip_between_reads(self):
        sim = ContactProbe(data('belt'), Trial(), Profile())
        sim.tick = BEGIN + RENEW
        self.assertTrue(sim.interval_supported())
        sim.tick += 1
        sim.samples_N = [np.full(4, 10.) for _ in range(sim.substeps)]
        sim.samples_N[0][1] = 0.  # observed at the previous read
        self.assertTrue(sim.interval_supported())
        sim.samples_N[-1][2] = 1.
        self.assertFalse(sim.interval_supported())
        sim.tick += 1
        with self.assertRaisesRegex(ValueError, 'missing contact'):
            sim.interval_supported()
        sim.samples_N.extend(np.full(4, 10.) for _ in range(sim.substeps))
        self.assertTrue(sim.interval_supported())
        sim.reset()
        self.assertEqual(sim.samples_N, [])
        self.assertTrue(sim.interval_supported())
