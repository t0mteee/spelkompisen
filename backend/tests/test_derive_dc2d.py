"""derive-dc2d-v1: 2D Dixon-Coles-invertering ur en AH-lina och en Ö/U-lina."""
import unittest

from app import derive


class Dc2dTests(unittest.TestCase):
    def test_rundresa_aterger_marknadens_sannolikheter(self):
        for ah, qh, ou, qo in [(-0.5, 0.55, 2.5, 0.52), (-0.75, 0.48, 2.75, 0.47),
                               (0.25, 0.51, 2.25, 0.58), (-1.5, 0.45, 3.5, 0.40)]:
            mu = derive.dc_invert(ah, qh, ou, qo)
            grid = derive.dc_grid(*mu, -0.01)
            self.assertAlmostEqual(qh, derive.ah_home_prob(grid, ah), places=4, msg=(ah, ou))
            self.assertAlmostEqual(qo, derive.over_prob(grid, ou), places=4, msg=(ah, ou))

    def test_halv_lina_minus_halv_ar_hemmaseger(self):
        mu = derive.dc_invert(-0.5, 0.55, 2.5, 0.52)
        self.assertAlmostEqual(0.55, derive.dc_1x2(*mu)["1"], places=4)

    def test_symmetrisk_match_ger_lika_lag(self):
        mu_h, mu_a = derive.dc_invert(0.0, 0.5, 2.5, 0.5)
        self.assertAlmostEqual(mu_h, mu_a, places=4)
        p = derive.dc_1x2(mu_h, mu_a)
        self.assertAlmostEqual(p["1"], p["2"], places=4)
        self.assertAlmostEqual(1.0, sum(p.values()), places=9)

    def test_median_inte_medel(self):
        # Balanserad 2,5-lina betyder INTE μ = 2,5: Poisson är skev (den gamla vägens fel).
        mu_h, mu_a = derive.dc_invert(0.0, 0.5, 2.5, 0.5)
        self.assertNotAlmostEqual(2.5, mu_h + mu_a, places=2)
        self.assertGreater(mu_h + mu_a, 2.5)

    def test_kvartslinor_delas(self):
        self.assertEqual((-1.0, -0.5), derive._half_lines(-0.75))
        self.assertEqual((-0.5,), derive._half_lines(-0.5))
        self.assertEqual((2.0,), derive._half_lines(2.0))

    def test_orimlig_indata(self):
        self.assertIsNone(derive.dc_invert(-0.5, 0.995, 2.5, 0.5))
        self.assertIsNone(derive.dc_invert(-0.5, 0.5, 2.5, 0.0))

    def test_gamla_vagen_orord(self):
        self.assertTrue(callable(derive.derive_1x2))
        self.assertEqual("derive-dc2d-v1", derive.DC2D_VERSION)


if __name__ == "__main__":
    unittest.main()
