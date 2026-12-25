"""Offline Project Wingman 2.x loadout builder. Reads unencrypted UE4.27 game data."""

from pathlib import Path
import io
import struct
import hashlib
import zlib
import re
import json
import zipfile

if not __debug__:
    raise RuntimeError("Run normally. Optimized Python disables format checks.")


class R(io.BytesIO):
    def u(self, f="i"):
        return struct.unpack("<" + f, self.read(struct.calcsize("<" + f)))[0]

    def s(self):
        n = self.u()
        return (
            self.read(n)[:-1].decode()
            if n >= 0
            else self.read(-2 * n)[:-2].decode("utf-16le")
        )


def pak(p):
    with p.open("rb") as f:
        f.seek(-204, 2)
        magic, v, off, sz = struct.unpack("<IIQQ", f.read(24))
        assert magic == 0x5A6F12E1 and v == 11
        expected = f.read(20)
        f.seek(off)
        assert 0 < sz <= 64 * 1024 * 1024
        r = R(f.read(sz))
        assert hashlib.sha1(r.getvalue()).digest() == expected
        mount = r.s()
        _file_count = r.u()
        _seed = r.u("Q")
        for i in range(2):
            if r.u():
                a, b = r.u("Q"), r.u("Q")
                r.read(20)
                assert b <= 64 * 1024 * 1024
                f.seek(a)
                idx = R(f.read(b))
        encoded = r.read(r.u())
        files = {}
        for i in range(idx.u()):
            d = idx.s().lstrip("/")
            for j in range(idx.u()):
                name = idx.s()
                pos = idx.u()
                files[d + name] = pos

    def get(name):
        with p.open("rb") as f:
            pos = files[name]
            e = R(encoded)
            e.seek(pos)
            flags = e.u("I")
            a = e.u("I" if flags >> 31 else "Q")
            f.seek(a)
            _, size, raw, method = struct.unpack("<QQQI", f.read(28))
            assert raw <= 8 * 1024 * 1024 and size <= 8 * 1024 * 1024
            digest = f.read(20)
            if method:
                blocks = [
                    struct.unpack("<QQ", f.read(16))
                    for _ in range(struct.unpack("<I", f.read(4))[0])
                ]
            assert not f.read(1)[0]
            f.read(4)
            if not method:
                payload = f.read(size)
                assert len(payload) == raw and hashlib.sha1(payload).digest() == digest
                return payload
            assert method == 1, (method, name)
            result = b"".join(zlib.decompress(f.read(y - x)) for x, y in blocks)
            assert len(result) == raw
            return result

    return mount, files, get


def names(b):
    n, off = struct.unpack_from("<ii", b, 41)
    r = R(b)
    r.seek(off)
    ns = []
    for i in range(n):
        ns.append(r.s())
        r.read(4)
    return ns


def parse(n, b, sub=False):
    r = R(b)
    r.seek(0 if sub else 41)

    def fn():
        i, j = r.u(), r.u()
        return n[i] + ("_" + str(j - 1) if j else "")

    def props(end=None):
        out = {}
        while r.tell() < len(b) - 4:
            k = fn()
            if k == "None":
                break
            t = fn()
            sz = r.u()
            _array_index = r.u()
            meta = ""
            if t == "BoolProperty":
                meta = r.u("B")
            if t in ["ByteProperty", "EnumProperty", "ArrayProperty", "SetProperty"]:
                meta = fn()
            if t == "StructProperty":
                meta = fn()
                r.read(16)
            if t == "MapProperty":
                meta = (fn(), fn())
            assert not r.u("B"), (k, t)
            a = r.tell()
            v = r.read(sz)
            assert len(v) == sz, (k, t, a, sz)
            out[k] = (a, t, meta, v)
        return out

    if sub:
        return props()
    rows = {}
    for _ in range(r.u()):
        key = fn()
        rows[key] = props()
    assert r.tell() == len(b) - 4, (r.tell(), len(b))
    return rows


def flat(n, row, off=0):
    out = {}
    for k, (a, t, m, v) in row.items():
        if t == "StructProperty" and m.startswith("S"):
            out.update(flat(n, parse(n, v, True), a + off))
        else:
            out[k.rsplit("_", 2)[0]] = (a + off, t, m, v)
    return out


def pack(fmt, *args):
    return struct.pack("<" + fmt, *args)


def integer(b, pos=0):
    return struct.unpack_from("<i", b, pos)[0]


def string(s):
    data = s.encode("ascii") + b"\0"
    return pack("i", len(data)) + data


def sha(b):
    return hashlib.sha1(b).digest()


def archive(files):
    # Legacy uncompressed UE4 pak v3, also used by the More WSOs release.
    data = bytearray()
    index = bytearray(string("../../../") + pack("i", len(files)))
    for path, payload in sorted(files.items()):
        record = pack("qqi", len(payload), len(payload), 0) + sha(payload) + bytes(5)
        index += string(path) + pack("q", len(data)) + record
        data += bytes(8) + record + payload
    return bytes(
        data + index + pack("IIqq", 0x5A6F12E1, 3, len(data), len(index)) + sha(index)
    )


def unpack(buf):
    magic, v, start, size = struct.unpack_from("<IIqq", buf, len(buf) - 44)
    assert (magic, v) == (0x5A6F12E1, 3) and start + size == len(buf) - 44
    idx = R(buf[start:-44])
    assert sha(idx.getvalue()) == buf[-20:] and idx.s() == "../../../"
    contents = {}
    for _ in range(idx.u()):
        path = idx.s()
        pos = idx.u("q")
        length = idx.u("q")
        assert idx.u("q") == length and idx.u() == 0
        digest = idx.read(20)
        assert idx.read(5) == bytes(5)
        assert buf[pos + 8 : pos + 53] == idx.getvalue()[idx.tell() - 45 : idx.tell()]
        contents[path] = buf[pos + 53 : pos + 53 + length]
        assert sha(contents[path]) == digest
    assert idx.tell() == size
    return contents


def entries(h):
    r = R(h)
    r.seek(integer(h, 45))
    result = {}
    for j in range(integer(h, 41)):
        a = r.tell()
        s = r.s()
        r.read(4)
        result[s] = (a, r.tell(), h[a : r.tell()])
    return result


def as_dlc(h, dlc):
    # Carry the base roster's import graph into the DLC namespace.
    # Use the original DLC package name, object name, GUID and FName hashes.
    old, new = entries(h), entries(dlc)
    pairs = [("DB_Aircraft", "DB_MF_Aircraft")]
    pairs.append(
        (
            next(x for x in old if x.endswith("/DB_Aircraft")),
            next(x for x in new if x.endswith("/DB_MF_Aircraft")),
        )
    )
    buf = bytearray(h)
    for a, b, data in sorted(
        [(old[x][0], old[x][1], new[y][2]) for x, y in pairs], reverse=True
    ):
        buf[a:b] = data
    buf[93:109] = dlc[93:109]
    for pos in (24, 61, 69, 73, 165, 189):
        assert integer(h, pos) >= integer(h, 69)
        struct.pack_into("<i", buf, pos, integer(h, pos) + len(buf) - len(h))
    return bytes(buf)


def finish(header, body):
    h = bytearray(header)
    exp = integer(h, 61)
    assert integer(h, 57) == 1 and integer(h, 45) == 193 and integer(h, 24) == len(h)
    struct.pack_into("<qq", h, exp + 28, len(body) - 4, len(h))
    struct.pack_into("<q", h, 169, len(body) + len(h) - 4)
    return bytes(h), bytes(body)


def validate(header, body):
    e = integer(header, 61)
    ns = names(header)
    assert body[-4:] == header[:4] == bytes.fromhex("c1832a9e")
    assert (
        integer(header, 24) == len(header)
        and integer(header, 169) == len(header) + len(body) - 4
    )
    assert integer(header, e + 28) == len(body) - 4 and integer(header, e + 36) == len(
        header
    )
    assert integer(header, 69) + 28 * integer(header, 65) == e
    assert max(v[1] for v in entries(header).values()) == integer(header, 69)
    return {k: flat(ns, v) for k, v in parse(ns, body).items()}


class Table:
    def __init__(self, h, b):
        self.h = h
        self.b = bytearray(b)
        self.rows = validate(h, b)
        self.edits = []

    def write(self, row, key, val):
        a, t, m, v = self.rows[row][key]
        if t == "BoolProperty":
            assert self.b[a - 2] == m and val in (0, 1)
            self.b[a - 2] = int(val)
        elif t == "ArrayProperty":
            assert m == "StrProperty" and integer(self.b, a - 17) == len(v)
            data = pack("i", len(val)) + b"".join(string(x) for x in val)
            struct.pack_into("<i", self.b, a - 17, len(data))
            self.edits.append((a, a + len(v), data))
        else:
            raw = (
                val
                if isinstance(val, bytes)
                else pack({"IntProperty": "i", "FloatProperty": "f"}[t], val)
            )
            assert len(raw) == len(v)
            self.b[a : a + len(v)] = raw

    def finish(self):
        for a, b, v in sorted(self.edits, reverse=True):
            self.b[a:b] = v
        result = finish(self.h, self.b)
        validate(*result)
        return result


DEFAULTS = dict(
    stdm=400,
    stdm2=250,
    bml_free=True,
    bml_reload=6.0,
    ammo=3.0,
    reload=0.45,
    reach=1.0,
    tiered_ranges=True,
    stdm_range=20000,
    special_range=40000,
    bml_range=50000,
    rocket_range=10000,
    bomb_range=10000,
    guided=True,
    high_agility=False,
    dual_lock=True,
    wso=True,
    aoa=True,
    unlock=True,
    mk2=True,
    cut=False,
    open_slots=True,
    conquest="Mixed",
    ace_level=8,
    ally="Better Project W",
    cooldown=60,
    limit=2,
    retreat=35,
    overrides={},
)
OUT = "~Hangar_1_P.pak"
# The two debug rows and unfinished CBL are deliberately excluded.
SKIP = {"Empty", "SalvoTest", "===SEPARATOR===", "CBL"}
STANDARD = {"MSSL", "MSSL_Multi2"}
BOMBS = {"UGBS", "UGBL", "UGBS_Multi3", "BDU16", "GBS", "GBS_Multi3"}
ROCKETS = {"URS", "URM", "URMB"}
SPECIAL = {
    "XMA4",
    "XMA4_Multi2",
    "XMA4_Multi3",
    "SAAM",
    "QAAM",
    "AGM",
    "AGM_Multi2",
    "ADM",
    "ADM-1",
    "ASM",
    "ASM-1",
    "HVSM",
    "HISM",
    "RDBM",
    "BMLAA",
    "EUBM",
}


def lock_range(key, original, c):
    """Acquisition distance in metres. Preserve manual weapons and legacy profiles."""
    if c["guided"] and key in ROCKETS:
        return c["rocket_range"]
    if c["guided"] and key in BOMBS:
        return c["bomb_range"]
    if not c["tiered_ranges"]:
        return round(original * c["reach"])
    if key in STANDARD:
        return c["stdm_range"]
    if key == "BMLAA":
        return c["bml_range"]
    if key in SPECIAL:
        return c["special_range"]
    return max(10000, original) if original > 0 else 0


def options(user):
    c = {**DEFAULTS, **user}
    if "reach" in user and "tiered_ranges" not in user:
        c["tiered_ranges"] = False
    if set(c) != set(DEFAULTS):
        raise ValueError("Unknown setting: " + str(set(c) - set(DEFAULTS)))
    for k, lo, hi in [
        ("stdm", 1, 9999),
        ("stdm2", 1, 9999),
        ("bml_reload", 0.3, 600),
        ("ammo", 0.1, 20),
        ("reload", 0.1, 4),
        ("reach", 0.25, 4),
        ("stdm_range", 500, 99999),
        ("special_range", 500, 99999),
        ("bml_range", 500, 99999),
        ("rocket_range", 500, 99999),
        ("bomb_range", 500, 99999),
        ("ace_level", 1, 10),
        ("cooldown", 0, 600),
        ("limit", 1, 10),
        ("retreat", 0, 90),
    ]:
        if not lo <= c[k] <= hi:
            raise ValueError(f"{k} must be between {lo} and {hi}")
    if c["conquest"] not in MODES or c["ally"] not in ALLIES:
        raise ValueError("Unknown mode")
    return c


MODES = ("Mixed", "Ace patrol", "Fleet hunt", "Ground attack", "Turkey shoot", "Stock")
ALLIES = ("Better Project W", "Enhanced squads", "Stock")


def weapons(tab, c):
    ids = []
    report = {}
    # Save the stock manual salvo filter before the guided rocket edits.
    manual_salvo = tab.rows["URS"]["TargetType"][3]
    for key, row in tab.rows.items():
        if key in SKIP:
            continue
        ident = R(row["ID"][3]).s()
        assert ident and ident not in ids and "," not in ident
        ids.append(ident)

        def get(f):
            return row[f][3]

        def number(f):
            return struct.unpack("<f", get(f))[0]

        def copy(src, f):
            tab.write(key, f, tab.rows[src][f][3])

        tab.write(key, "IsAvailable", True)
        tab.write(key, "CQOnly", False)
        ammo = max(1, round(integer(get("WeaponAmmo")) * c["ammo"]))
        if key == "MSSL":
            ammo = c["stdm"]
        if key == "MSSL_Multi2":
            ammo = c["stdm2"]
        reload = number("ReloadTime")
        if reload >= 1:
            reload = max(0.3, reload * c["reload"])
        reach = lock_range(key, number("LockonRange"), c)
        if key == "MSSL" and c["dual_lock"]:
            tab.write(key, "MaxMultiLock", 2)
            tab.write(key, "SalvoMaxMultiLock", 2)
        if key == "BMLAA":
            reload = c["bml_reload"]
            # One launcher per trigger. The pod's runtime count controls the burst.
            tab.write(key, "SalvoMaxMultiLock", 48)
            if c["bml_free"]:
                tab.write(key, "TargetType", manual_salvo)
        # Reuse the shipped high-agility projectile. Keep STDM's universal target filter.
        # Exclude racks, anti-ship missiles and semi-active guidance.
        if c["high_agility"] and key in ("MSSL", "XMA4"):
            copy("QAAM", "WeaponClass")
        if c["guided"]:
            if key in BOMBS:
                copy("GBS", "TargetType")
                tab.write(key, "MaxMultiLock", 3 if key.endswith("Multi3") else 1)
            if key in ROCKETS:
                copy("AGM", "TargetType")
                tab.write(key, "MaxMultiLock", 1)
                if key == "URS":
                    tab.write(key, "SalvoMaxMultiLock", 10)
        if key == "EUBM":
            copy("ASM", "TargetType")
            reload = 30 * c["reload"]
        settings = {
            "WeaponAmmo": ammo,
            "LockonRange": reach,
            "ReloadTime": round(reload, 4),
        }
        for prop, value in c["overrides"].get(ident, {}).items():
            if prop not in settings:
                raise ValueError(prop)
            if not (0 <= value <= (99999 if prop != "ReloadTime" else 600)):
                raise ValueError(ident + " value out of bounds")
            if prop == "WeaponAmmo" and (not isinstance(value, int) or value < 1):
                raise ValueError("Ammo must be a positive integer")
            settings[prop] = value
        for prop, value in settings.items():
            tab.write(key, prop, value)
        report[ident] = settings
    if set(c["overrides"]) - set(ids):
        raise ValueError("Unknown weapon in overrides")
    return ids, report


def aircraft(tab, c, ids, dlc):
    roster = []
    for key, row in tab.rows.items():
        base = row["Available"][2]
        mk2 = key in ("MiG-21_2", "CF-105_2", "AV-8_2")
        slots = row["HardpointSlots"][3]
        count = integer(slots)
        if not count or key == "E-3":
            continue
        cut = c["cut"] and key in (
            "A-10A",
            "F-18F",
            "Su-30",
            "Su-30MK",
            "FT-15",
            "RF-1",
            "Su-47",
            "X-16",
            "F-35",
            "X-PF",
        )
        if not (base or mk2 or cut):
            continue
        if c["wso"]:
            tab.write(key, "PilotCount", 2)
        if c["aoa"]:
            tab.write(key, "CanUseAoA", True)
        campaign = bool(base or (mk2 and c["mk2"]) or cut)
        tab.write(key, "Available", campaign)
        tab.write(key, "CQ_Available", True)
        if c["unlock"] or dlc:
            for f in ("Unlocked", "Purchased"):
                tab.write(key, f, campaign)
            tab.write(key, "RequiresCampaignFinish", False)
            if c["unlock"]:
                for f in ("CQ_Unlocked", "CQ_Purchased"):
                    tab.write(key, f, True)
                tab.write(key, "CQ_Level", 1)
        if c["open_slots"]:
            opts = ["stdm"]
            for i in range(1, count):
                opts.append(
                    "0," + ",".join(ids) if integer(slots, 4 + 4 * i) > 0 else "0"
                )
            tab.write(key, "HardpointCompatibilityList", opts)
            tab.write(key, "FixedLoadout", False)
        if campaign:
            roster.append(key)
    return roster


def encounters(tab, mode):
    for k, row in tab.rows.items():
        a = int(k)
        for f, (_, _, _, v) in row.items():
            if f == "AlertLevel":
                continue
            x = integer(v)
            if mode == "Mixed":
                if f == "MaxEnemyAce":
                    x = min(4, x)
                elif "Vessel" in f:
                    x = 0 if a < 10 else min(2, x)
                elif f == "MaxEnemyFighter":
                    x = min(16, x)
                elif f in ("MaxGroundStaticEasy", "MaxGroundTank"):
                    x = round(x * 0.65)
            elif mode == "Ace patrol":
                x = (
                    min(12, 3 + a // 3)
                    if f == "MaxEnemyAce"
                    else (2 if f == "MaxEnemyFighter" else 0)
                )
            elif mode == "Fleet hunt":
                x = {
                    "MaxEnemyEasyVessel": 2,
                    "MaxEnemyMediumVessel": 1 + a // 15,
                    "MaxEnemyHardVessel": a // 10,
                    "MaxEnemyFighter": 4,
                }.get(f, 0)
            elif mode == "Ground attack":
                if f.startswith("MaxEnemy"):
                    x = 2 if f == "MaxEnemyFighter" else 0
                elif "Static" in f:
                    x = round(x * 1.25)
            elif mode == "Turkey shoot":
                x = {"MaxEnemyFighter": 10 + a // 2, "MaxEnemyTransport": 6}.get(f, 0)
            tab.write(k, f, x)


def squads(tab, c, friend=False):
    for key, r in tab.rows.items():
        level = integer(r["SquadDifficulty"][3])
        if not friend and level <= 0:
            continue
        tab.write(
            key, "SquadDifficulty", min(10, max(level, 8 if friend else c["ace_level"]))
        )
        tab.write(key, "CanEvade", True)
        tab.write(key, "HighGEvasion", True)
        tab.write(key, "EvasionCount", max(8, integer(r["EvasionCount"][3])))
        if friend:
            tab.write(
                key,
                "HealthMultiplier",
                max(3.0, struct.unpack("<f", r["HealthMultiplier"][3])[0]),
            )


def build(game, user):
    c = options(user)
    mount, files, read = pak(Path(game) / "pakchunk0-WindowsNoEditor.pak")
    assert mount == "../../../"
    paths = {Path(k).stem: k for k in files if k.endswith(".uasset")}
    output = {}

    def source(name):
        k = paths[name]
        return read(k), read(k[:-6] + "uexp")

    def emit(name, tab):
        k = paths[name]
        output[k], output[k[:-6] + "uexp"] = tab.finish()

    w = Table(*source("DWeaponDB"))
    ids, report = weapons(w, c)
    emit("DWeaponDB", w)
    base, body = source("DB_Aircraft")
    for dlc, name in enumerate(["DB_Aircraft", "DB_MF_Aircraft"]):
        h = as_dlc(base, source(name)[0]) if dlc else base
        a = Table(*finish(h, body))
        roster = aircraft(a, c, ids, dlc)
        emit(name, a)
    # Use the base game's caps even when Better Project W supplies the squads.
    # The numbered patch takes priority over its unnumbered unit-limit pak.
    shop = "CQ_AlliedSquadBuyTable"
    emit(shop, Table(*source(shop)))
    if c["conquest"] != "Stock":
        t = Table(*source("CQ_UnitCount"))
        encounters(t, c["conquest"])
        emit("CQ_UnitCount", t)
        for name in ["CQ_Ace_1", "CQ_Ace_2", "CQ_Ace_3", "DB_KickstarterAces"]:
            t = Table(*source(name))
            squads(t, c)
            emit(name, t)
    if c["ally"] == "Enhanced squads":
        name = "CQ_AlliedSquadronPurchaseTable"
        t = Table(*source(name))
        squads(t, c, True)
        emit(name, t)
    buf = archive(output)
    assert unpack(buf) == output
    return buf, dict(
        aircraft=roster,
        weapons=report,
        tables=sorted(k for k in output if k.endswith(".uasset")),
        sha256=hashlib.sha256(buf).hexdigest(),
    )


AI_FILES = {
    "XINPUT1_3.dll": "b05d2e2a59050fbabe7ada618a97c8a1e06b13f515c4664fed149526fcecda15",
    "BetterPW_Fix.dll": "c78329c9bad6e023e8b3c4dbf253dd76fc262570704760045ea7c3b4e281fe16",
    "BetterPW.ini": "a565fc34069f20520efe17f56df5c869a988bbebc672b8f6e1acfb0ab111e1f8",
}


def ai_files(archive_path, c):
    output = {}
    with zipfile.ZipFile(archive_path) as z:
        for name, expected in AI_FILES.items():
            k = "ProjectWingman/Binaries/Win64/" + name
            if z.getinfo(k).file_size > 1000000:
                raise ValueError("Wrong Better Project W release")
            data = z.read(k)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("Expected the Nexus Better Project W 1.1 archive")
            if name.endswith(".ini"):
                for setting, opt in [
                    ("Armes_cooldown_s", "cooldown"),
                    ("Max_par_cible", "limit"),
                    ("Repli_vie_pourcent", "retreat"),
                ]:
                    data, n = re.subn(
                        b"(?m)^" + setting.encode() + b"=[0-9]+",
                        setting.encode() + b"=" + str(c[opt]).encode(),
                        data,
                    )
                    assert n == 1
            output[name] = data
    return output


def default_paks():
    for root in [
        Path("D:/SteamLibrary"),
        Path("C:/Program Files (x86)/Steam"),
        Path("C:/SteamLibrary"),
    ]:
        path = root / "steamapps/common/Project Wingman/ProjectWingman/Content/Paks"
        if (path / "pakchunk0-WindowsNoEditor.pak").is_file():
            return path
    return Path.cwd()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    if tmp.read_bytes() != data:
        raise OSError("Could not verify " + str(tmp))
    tmp.replace(path)


def store_json(path, o):
    save(path, (json.dumps(o, indent=2) + "\n").encode())


def stage(dest, paks, c, ai=None):
    c = options(c)
    buf, report = build(paks, c)
    data = {Path("Content/Paks/~mods") / OUT: buf}
    if ai and c["ally"] == "Better Project W":
        data.update({Path("Binaries/Win64") / k: v for k, v in ai_files(ai, c).items()})
    for name, v in data.items():
        save(dest / name, v)
    return report


def import_weapons(paks, path):
    """Read numeric deltas only. Never copy another pak's references into our package."""
    mount, files, get = pak(Path(paks) / "pakchunk0-WindowsNoEditor.pak")
    key = next(k for k in files if k.endswith("/DWeaponDB.uasset"))
    exp = key[:-6] + "uexp"
    base = validate(get(key), get(exp))
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("Select a standalone table mod under 64 MiB.")
    with path.open("rb") as f:
        f.seek(-44, 2)
        legacy = f.read(8) == pack("II", 0x5A6F12E1, 3)
    if legacy:
        entries3 = unpack(path.read_bytes())
        read = entries3.__getitem__
        keys = entries3
    else:
        _, keys, read = pak(path)
    hs = [k for k in keys if k.split("/")[-1] == "DWeaponDB.uasset"]
    if len(hs) != 1:
        raise ValueError("Expected a single DWeaponDB table in the mod.")
    h = hs[0]
    other = validate(read(h), read(h[:-6] + "uexp"))
    changes = {}
    for name, row in base.items():
        if name in SKIP or name not in other:
            continue
        wid = R(row["ID"][3]).s()
        if R(other[name]["ID"][3]).s() != wid:
            continue
        for k in ("WeaponAmmo", "ReloadTime", "LockonRange"):
            v = other[name][k][3]
            if v == row[k][3]:
                continue
            value = integer(v) if k == "WeaponAmmo" else struct.unpack("<f", v)[0]
            if k == "WeaponAmmo" and value < 1:
                continue
            changes.setdefault(wid, {})[k] = value
    return changes


def merge_overrides(first, second):
    merged = {k: dict(v) for k, v in first.items()}
    conflicts = []
    for key, changes in second.items():
        row = merged.setdefault(key, {})
        for field, value in changes.items():
            if field in row and row[field] != value:
                conflicts.append(f"{key} / {field}   {row[field]} -> {value}")
            row[field] = value
    return merged, conflicts
