import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.storage import Storage

import cli
from cli import pool_tick_due


NOW = dt.datetime(2026, 7, 25, 10, 0, tzinfo=dt.timezone.utc)


class PoolSchedulerTests(unittest.TestCase):
    def test_first_tick_runs_a_base_capture(self) -> None:
        self.assertTrue(pool_tick_due(None, None, now=NOW))

    def test_cold_pool_is_throttled_between_base_captures(self) -> None:
        last = NOW - dt.timedelta(minutes=12)
        self.assertFalse(pool_tick_due(last, 8.0, now=NOW))
        self.assertTrue(pool_tick_due(
            NOW - dt.timedelta(minutes=31), 8.0, now=NOW))

    def test_hot_pool_runs_every_tick_without_changing_tolerance(self) -> None:
        last = NOW - dt.timedelta(minutes=2)
        self.assertTrue(pool_tick_due(last, 0.3, now=NOW))

    def test_closed_pool_does_not_keep_dense_mode_alive(self) -> None:
        last = NOW - dt.timedelta(minutes=2)
        self.assertFalse(pool_tick_due(last, -0.1, now=NOW))

    def test_h3_och_h24_fonster_far_inte_stoppas_av_basintervallet(self):
        last = NOW - dt.timedelta(minutes=5)
        for close_h in (3, 24):
            self.assertFalse(pool_tick_due(last, close_h, now=NOW))
            self.assertTrue(pool_tick_due(last, close_h, now=NOW, horizon_open=True))

    def test_oppet_facitfonster_utan_paket_ger_basvarv(self):
        # driften-2026-12-17-missat-topptipset: 6h-fönstret rymde ett enda
        # basvarv; föll produkten där fick den inget nytt försök.
        last = NOW - dt.timedelta(minutes=5)
        self.assertFalse(pool_tick_due(last, 6.0, now=NOW))
        self.assertTrue(pool_tick_due(last, 6.0, now=NOW, facit_pending=True))

    def test_total_source_failure_is_retried_next_tick(self) -> None:
        store = mock.MagicMock()
        store.meta_get.return_value = None
        # ATG-varvet (Big 9) har egen databasanslutning och egen kadens.
        with mock.patch.object(cli, "Storage", return_value=store) as storage, \
                mock.patch.object(cli, "_atg_pass", return_value={}) as atg_pass, \
                mock.patch.object(
                    cli, "_hours_to_next_pool_close", return_value=None), \
                mock.patch.object(
                    cli, "_snapshot_all_pools", return_value=(None, 0)):
            cli.cmd_pool_tick()

        self.assertEqual(1, storage.call_count)
        atg_pass.assert_called_once_with()
        store.meta_set.assert_not_called()

    def test_atg_fel_faller_inte_poolvarvet(self) -> None:
        store = mock.MagicMock()
        with mock.patch.object(cli, "Storage", return_value=store), \
                mock.patch("app.atg.run_pass", side_effect=RuntimeError("trasig")):
            report = cli._atg_pass()
        self.assertIn("trasig", report["fel"])
        store.close.assert_called_once_with()


class FacitRetryTests(unittest.TestCase):
    """Omförsök inom ticken för facitfönster (driften-2026-12-17-missat-topptipset)."""

    END = NOW + dt.timedelta(minutes=2)

    def setUp(self):
        self.t = NOW
        self.slept: list[float] = []

    def clock(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t += dt.timedelta(seconds=seconds)

    def window(self, product, end=None):
        return {"product": product, "draw_number": 1, "horizon": "30m",
                "end": end or self.END}

    def test_fallen_produkt_med_oppet_fonster_gors_om(self):
        attempts = []

        def snapshot(product, varv):
            attempts.append(product)
            return 0.5

        with mock.patch.object(cli, "_spelai_pending",
                               return_value=[self.window("topptipsetextra")]), \
                mock.patch.object(cli, "cmd_snapshot", side_effect=snapshot):
            done = cli._retry_for_facit(["topptipsetstryk", "topptipsetextra"],
                                        varv=None, clock=self.clock, sleep=self.sleep)
        # bara produkten med öppet fönster, en gång, efter pausen
        self.assertEqual({"topptipsetextra": 0.5}, done)
        self.assertEqual(["topptipsetextra"], attempts)
        self.assertEqual([cli.FACIT_RETRY_PAUSE_S], self.slept)

    def test_utan_oppet_fonster_inget_omforsok(self):
        with mock.patch.object(cli, "_spelai_pending", return_value=[]), \
                mock.patch.object(cli, "cmd_snapshot") as snapshot:
            self.assertEqual({}, cli._retry_for_facit(
                ["topptipsetextra"], varv=None, clock=self.clock, sleep=self.sleep))
        snapshot.assert_not_called()
        self.assertEqual([], self.slept)

    def test_inget_forsok_som_hamnar_efter_fonstret(self):
        end = NOW + dt.timedelta(seconds=cli.FACIT_RETRY_PAUSE_S - 1)
        with mock.patch.object(cli, "_spelai_pending",
                               return_value=[self.window("topptipsetextra", end)]), \
                mock.patch.object(cli, "cmd_snapshot") as snapshot:
            cli._retry_for_facit(["topptipsetextra"], varv=None,
                                 clock=self.clock, sleep=self.sleep)
        snapshot.assert_not_called()

    def test_ihallande_fel_stannar_vid_budgeten(self):
        far = NOW + dt.timedelta(hours=1)    # 6h-fönstret: budgeten styr
        with mock.patch.object(cli, "_spelai_pending",
                               return_value=[self.window("topptipset", far)]), \
                mock.patch.object(cli, "cmd_snapshot",
                                  side_effect=OSError("nodename nor servname")):
            self.assertEqual({}, cli._retry_for_facit(
                ["topptipset"], varv=None, clock=self.clock, sleep=self.sleep))
        self.assertLessEqual(sum(self.slept), cli.FACIT_RETRY_BUDGET_S)
        self.assertEqual(cli.FACIT_RETRY_BUDGET_S // cli.FACIT_RETRY_PAUSE_S,
                         len(self.slept))

    def test_poolvarvet_raknar_omforsoket_fore_ou_kon(self):
        order = []
        failed_once = set()

        def snapshot(product, varv):
            if product == "topptipsetextra" and product not in failed_once:
                failed_once.add(product)
                raise OSError("nodename nor servname provided")
            order.append(product)
            return 0.5

        with mock.patch.object(cli, "_any_horizon_window_open", return_value=False), \
                mock.patch.object(cli, "cmd_snapshot", side_effect=snapshot), \
                mock.patch.object(cli, "_spelai_pending", return_value=[
                    self.window("topptipsetextra", dt.datetime.now(dt.timezone.utc)
                                + dt.timedelta(minutes=2))]), \
                mock.patch.object(cli.time, "sleep") as sleep, \
                mock.patch.object(cli, "_run_reserve_queue",
                                  side_effect=lambda varv: order.append("kö")):
            min_hrs, succeeded = cli._snapshot_all_pools()
        self.assertEqual(len(cli.PRODUCTS), succeeded)
        self.assertEqual(["topptipsetextra", "kö"], order[-2:])
        sleep.assert_called_once_with(cli.FACIT_RETRY_PAUSE_S)


class PinnacleDoubleTrafficTests(unittest.TestCase):
    """Två launchd-jobb får inte dubbelhämta Pinnacles bulk-endpoints."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_nyligen_hamtad_ger_skip(self):
        from app import sharp_service
        import datetime as dt
        self.assertFalse(sharp_service._pinnacle_fetched_recently(self.store))
        now = dt.datetime.now(dt.timezone.utc)
        self.store.meta_set(
            sharp_service._PINNACLE_LAST_FETCH_KEY,
            now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertTrue(sharp_service._pinnacle_fetched_recently(self.store))
        # äldre än fönstret ⇒ hämta igen
        gammal = now - dt.timedelta(
            seconds=sharp_service.PINNACLE_MIN_INTERVAL_S + 60)
        self.store.meta_set(
            sharp_service._PINNACLE_LAST_FETCH_KEY,
            gammal.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.assertFalse(sharp_service._pinnacle_fetched_recently(self.store))

    def test_intervallet_ligger_under_cdn_cachens_livslangd(self):
        from app import sharp_service
        # 905 s CDN-cache: spärren ska inte vara längre än så, annars missar
        # vi ett objektbyte.
        self.assertLess(sharp_service.PINNACLE_MIN_INTERVAL_S, 905)


class LiveDenseTests(unittest.TestCase):
    """Radarns förtätning inom femminutersjobbet (Samans önskan 2026-07-25).

    Förtätningen ligger INNE i jobbet i stället för i ett tätare
    launchd-intervall, så budgeten är det enda som håller oss från att krocka
    med nästa tick. Den regeln testas här — tillsammans med att vi inte pollar
    vidare när det inte finns någon match värd att visa.
    """

    def _kor(self, visible: int, budget: int, interval: int) -> list[int]:
        sovit: list[int] = []
        with mock.patch.object(cli, "_live_pass", return_value=({}, {})), \
             mock.patch("app.live_radar.payload",
                        return_value={"matches": [{}] * visible}):
            cli.cmd_live_tick(budget, interval, sleep=sovit.append)
        return sovit

    def test_forbrukar_inte_mer_an_budgeten(self):
        """4 min budget / 2 min intervall = tre varv (0s, 120s, 240s), två
        sömner. Terminering får INTE bero på att väggklockan hinner gå — en
        sådan loop snurrar för evigt när klockan står still."""
        self.assertEqual([120, 120], self._kor(visible=3, budget=240, interval=120))

    def test_tatare_intervall_ger_fler_varv_inom_samma_budget(self):
        self.assertEqual([60] * 4, self._kor(visible=3, budget=240, interval=60))

    def test_budget_noll_ger_ett_enda_varv(self):
        self.assertEqual([], self._kor(visible=3, budget=0, interval=120))

    def test_slutar_direkt_nar_ingen_match_har_chansdata(self):
        """Annars hade vi bränt 30 anrop varannan minut på matcher som döljs."""
        self.assertEqual([], self._kor(visible=0, budget=240, interval=120))

    def test_budgeten_ryms_i_femminutersjobbet(self):
        self.assertLess(cli.LIVE_DENSE_BUDGET_S, 300)
        self.assertLessEqual(cli.LIVE_DENSE_INTERVAL_S,
                             cli.LIVE_DENSE_BUDGET_S)


if __name__ == "__main__":
    unittest.main()
