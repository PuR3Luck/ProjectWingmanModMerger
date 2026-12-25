"""Run with python -m unittest -v, optionally setting PW_PAKS for live input."""

import os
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
        self.assertEqual(len(tables), 8)
        self.assertEqual(len(report["weapons"]), 41)
        self.assertEqual(len(report["aircraft"]), 24)
        w = tables["DWeaponDB"]
        self.assertEqual(h.integer(w["MSSL"]["WeaponAmmo"][3]), 600)
        self.assertEqual(w["MSSL"]["WeaponClass"][3], w["QAAM"]["WeaponClass"][3])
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
        self.assertFalse(any("Allied" in key for key in tables))
        self.assertEqual(buf, h.build(GAME, {})[0])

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
