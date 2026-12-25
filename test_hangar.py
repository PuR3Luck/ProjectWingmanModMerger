"""Run with python -m unittest -v, optionally setting PW_PAKS for live input."""

import os
import struct
from pathlib import Path
import tempfile
import unittest
import hangar as h

GAME = Path(os.environ.get("PW_PAKS", h.default_paks()))


class FormatTests(unittest.TestCase):
    def test_roundtrip_and_corruption(self):
        values = {
            "ProjectWingman/Content/Example.uasset": b"example",
            "ProjectWingman/Content/Example.uexp": b"12345",
        }
        buf = h.archive(values)
        self.assertEqual(h.unpack(buf), values)
        for i in [54, len(buf) - 1]:
            broken = bytearray(buf)
            broken[i] ^= 1
            with self.assertRaises(AssertionError):
                h.unpack(broken)

    def test_conflicts(self):
        first = {"stdm": {"WeaponAmmo": 600, "ReloadTime": 3}}
        result, conflicts = h.merge_overrides(
            first, {"stdm": {"WeaponAmmo": 40}, "gbs": {"WeaponAmmo": 10}}
        )
        self.assertEqual(first["stdm"]["WeaponAmmo"], 600)
        self.assertEqual(result["stdm"], {"WeaponAmmo": 40, "ReloadTime": 3})
        self.assertEqual(len(conflicts), 1)

    def test_bounds(self):
        for key, val in [
            ("stdm", 0),
            ("stdm2", 0),
            ("bml_reload", 0),
            ("bml_range", 0),
            ("ammo", 1000),
            ("conquest", "missing"),
            ("reach", float("nan")),
        ]:
            with self.assertRaises(ValueError):
                h.options({key: val})


@unittest.skipUnless(
    (GAME / "pakchunk0-WindowsNoEditor.pak").exists(), "Set PW_PAKS to Content/Paks"
)
class GameTests(unittest.TestCase):
    def tables(self, buf):
        entries = h.unpack(buf)
        return {
            Path(k).stem: h.validate(v, entries[k[:-6] + "uexp"])
            for k, v in entries.items()
            if k.endswith(".uasset")
        }

    def test_installed_profile(self):
        buf, report = h.build(GAME, {})
        tables = self.tables(buf)
        self.assertEqual(len(tables), 9)
        self.assertEqual(len(report["weapons"]), 41)
        self.assertEqual(len(report["aircraft"]), 24)
        w = tables["DWeaponDB"]
        self.assertEqual(h.integer(w["MSSL"]["WeaponAmmo"][3]), 400)
        self.assertEqual(h.integer(w["MSSL_Multi2"]["WeaponAmmo"][3]), 250)
        for key in ("MSSL", "XMA4"):
            self.assertNotEqual(w[key]["WeaponClass"][3], w["QAAM"]["WeaponClass"][3])
        self.assertEqual(w["URS"]["TargetType"][3], w["AGM"]["TargetType"][3])
        self.assertEqual(w["UGBL"]["TargetType"][3], w["GBS"]["TargetType"][3])
        for t in ("DB_MF_Aircraft", "DB_Aircraft"):
            for plane in report["aircraft"]:
                row = tables[t][plane]
                self.assertEqual(h.integer(row["PilotCount"][3]), 2)
                for flag in ("Available", "CQ_Available", "CanUseAoA"):
                    self.assertEqual(row[flag][2], 1)
                self.assertEqual(row["FixedLoadout"][2], 0)
                slots = h.R(row["HardpointSlots"][3])
                choices = h.R(row["HardpointCompatibilityList"][3])
                n = slots.u()
                self.assertEqual(n, choices.u())
                slots.u()
                self.assertEqual(choices.s(), "stdm")
                for _ in range(1, n):
                    count = slots.u()
                    ids = choices.s().split(",")
                    self.assertEqual(
                        ids, ["0"] + list(report["weapons"]) if count else ["0"]
                    )
        self.assertNotIn("CQ_AlliedSquadronPurchaseTable", tables)
        self.assertEqual(buf, h.build(GAME, {})[0])

    def test_high_agility_opt_in(self):
        rows = self.tables(h.build(GAME, {"high_agility": True})[0])["DWeaponDB"]
        for key in ("MSSL", "XMA4"):
            self.assertEqual(rows[key]["WeaponClass"][3], rows["QAAM"]["WeaponClass"][3])

    def test_separate_reserves(self):
        _, report = h.build(GAME, {"stdm": 515, "stdm2": 123, "ammo": 10})
        self.assertEqual(report["weapons"]["stdm"]["WeaponAmmo"], 515)
        self.assertEqual(report["weapons"]["stdm2"]["WeaponAmmo"], 123)
        self.assertEqual(h.options({"stdm": 600})["stdm2"], 250)

    def test_bml_reload(self):
        _, base = h.build(GAME, {"reload": 0.7})
        self.assertEqual(base["weapons"]["bmlaa"]["ReloadTime"], 6)
        _, custom = h.build(GAME, {"bml_reload": 7.5})
        self.assertEqual(custom["weapons"]["bmlaa"]["ReloadTime"], 7.5)
        _, merged = h.build(GAME, {"overrides": {"bmlaa": {"ReloadTime": 9}}})
        self.assertEqual(merged["weapons"]["bmlaa"]["ReloadTime"], 9)

    def test_ranges_and_swarm(self):
        buf, _ = h.build(GAME, {})
        rows = self.tables(buf)["DWeaponDB"]
        groups = {
            10000: "UGBS UGBL UGBS_Multi3 GBS GBS_Multi3 BDU16 URS URM URMB",
            20000: "MSSL MSSL_Multi2",
            50000: "BMLAA",
            40000: "XMA4 XMA4_Multi2 XMA4_Multi3 SAAM QAAM AGM AGM_Multi2 ADM ADM-1 ASM ASM-1 HVSM HISM EUBM RDBM",
        }
        actual = {
            name: struct.unpack("<f", row["LockonRange"][3])[0]
            for name, row in rows.items()
            if name not in h.SKIP
        }
        self.assertEqual(
            {k: v for k, v in actual.items() if v},
            {k: km for km, keys in groups.items() for k in keys.split()},
        )
        self.assertEqual(h.integer(rows["BMLAA"]["SalvoMaxMultiLock"][3]), 48)
        self.assertEqual(h.integer(rows["BMLAA"]["MaxProjectile"][3]), 1)
        vanilla = self.tables(h.build(GAME, {"bml_free": False, "guided": False})[0])[
            "DWeaponDB"
        ]
        self.assertEqual(
            rows["BMLAA"]["TargetType"][3], vanilla["URS"]["TargetType"][3]
        )
        self.assertNotEqual(
            rows["BMLAA"]["TargetType"][3], vanilla["BMLAA"]["TargetType"][3]
        )
        for field in ("WeaponClass", "FiringType", "WeaponAmmo"):
            self.assertEqual(rows["BMLAA"][field][3], vanilla["BMLAA"][field][3])
        self.assertNotEqual(
            rows["BMLAA"]["WeaponClass"][3], rows["QAAM"]["WeaponClass"][3]
        )

    def test_range_priority(self):
        _, report = h.build(
            GAME,
            {"special_range": 35000, "overrides": {"bmlaa": {"LockonRange": 39000}}},
        )
        self.assertEqual(report["weapons"]["bmlaa"]["LockonRange"], 39000)
        self.assertEqual(report["weapons"]["mlaa"]["LockonRange"], 35000)
        _, legacy = h.build(
            GAME, {"reach": 1.35, "rocket_range": 3800, "bomb_range": 4800}
        )
        self.assertEqual(legacy["weapons"]["stdm"]["LockonRange"], 3780)
        self.assertEqual(legacy["weapons"]["urs"]["LockonRange"], 3800)

    def test_stock_hiring(self):
        _, files, read = h.pak(GAME / "pakchunk0-WindowsNoEditor.pak")
        path = next(k for k in files if k.endswith("/CQ_AlliedSquadBuyTable.uasset"))
        before = h.validate(read(path), read(path[:-6] + "uexp"))
        self.assertTrue(h.OUT.endswith("_1_P.pak"))
        for mode in ("Stock", "Mixed"):
            after = self.tables(h.build(GAME, {"conquest": mode})[0])["CQ_AlliedSquadBuyTable"]
            self.assertEqual(before.keys(), after.keys())
            self.assertEqual([h.integer(after[str(i)]["UnitLImit"][3]) for i in range(6)],
                             [6, 6, 6, 3, 3, 2])
            self.assertEqual([h.integer(after[str(i)]["UnitLImit"][3]) for i in range(6, 18)],
                             [1, 0, 0] * 4)
            self.assertEqual(after, before)

    def test_presets(self):
        for mode in h.MODES:
            with self.subTest(mode=mode):
                buf, _ = h.build(
                    GAME,
                    {
                        "conquest": mode,
                        "ally": "Enhanced squads",
                        "high_agility": False,
                        "guided": False,
                        "stdm": 515,
                    },
                )
                t = self.tables(buf)
                self.assertIn("CQ_AlliedSquadronPurchaseTable", t)
                self.assertEqual(
                    h.integer(t["DWeaponDB"]["MSSL"]["WeaponAmmo"][3]), 515
                )
                self.assertNotEqual(
                    t["DWeaponDB"]["MSSL"]["WeaponClass"][3],
                    t["DWeaponDB"]["QAAM"]["WeaponClass"][3],
                )
                if mode == "Stock":
                    self.assertNotIn("CQ_UnitCount", t)
                else:
                    self.assertEqual(len(t["CQ_UnitCount"]), 30)

    def test_merge(self):
        buf, _ = h.build(GAME, {"overrides": {"stdm": {"WeaponAmmo": 345}}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "import.pak"
            path.write_bytes(buf)
            edits = h.import_weapons(GAME, path)
            self.assertEqual(edits["stdm"]["WeaponAmmo"], 345)
            second, _ = h.build(GAME, {"overrides": edits})
            self.assertEqual(buf, second)


if __name__ == "__main__":
    unittest.main()
