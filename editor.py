"""Wingman Hangar desktop editor. Python 3.10+ with Tk."""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import json
import datetime
import subprocess
import sys
import re
from hangar import (
    merge_overrides,
    import_weapons,
    build,
    default_paks,
    options,
    DEFAULTS,
    MODES,
    ALLIES,
    OUT,
    store_json,
    save,
)

HERE = Path(__file__).resolve().parent
PROFILE = HERE / "settings.json"


def live(paks, c, data):
    # Modify only this project's output and the three exposed BetterPW.ini knobs.
    if sys.platform == "win32":
        status = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq ProjectWingman-Win64-Shipping.exe"],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=True,
        )
        if b"projectwingman" in status.stdout.lower():
            raise RuntimeError("Close Project Wingman before applying settings.")
    if (
        paks.name.lower() != "paks"
        or paks.parent.name.lower() != "content"
        or not (paks / "pakchunk0-WindowsNoEditor.pak").is_file()
    ):
        raise ValueError("Select ProjectWingman/Content/Paks.")
    ini = paks.parents[1] / "Binaries/Win64/BetterPW.ini"
    target = paks / "~mods" / OUT
    conflicts = [
        p.name
        for p in (paks / "~mods").rglob("*.pak")
        if p != target and "ZZ_Better_Project_W" not in p.parts
    ]
    if conflicts:
        raise RuntimeError(
            "Other packages detected. Use Export or move them outside Paks before applying.\n"
            + "\n".join(conflicts)
        )
    updates = {target: data}
    if ini.exists():
        if c["ally"] != "Better Project W":
            raise ValueError(
                "Better Project W is installed. Select it under Allies or use Export for a standalone build."
            )
        blob = ini.read_bytes()
        for name, field in [
            ("Armes_cooldown_s", "cooldown"),
            ("Max_par_cible", "limit"),
            ("Repli_vie_pourcent", "retreat"),
        ]:
            blob, n = re.subn(
                b"(?m)^" + name.encode() + b"=[0-9]+",
                name.encode() + b"=" + str(c[field]).encode(),
                blob,
            )
            if n != 1:
                raise ValueError("Unsupported BetterPW.ini format")
        updates[ini] = blob
    elif c["ally"] == "Better Project W":
        raise ValueError(
            "Better Project W is missing. Select Enhanced squads for standalone use."
        )
    old = {p: p.read_bytes() for p in updates if p.exists()}
    backup = HERE / "backups" / datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for p, v in old.items():
        save(backup / p.name, v)
    changed = []
    try:
        for p, contents in updates.items():
            save(p, contents)
            changed.append(p)
            if p.read_bytes() != contents:
                raise OSError("Verification failed for " + p.name)
    except Exception:
        for p in changed:
            if p in old:
                save(p, old[p])
            elif p.read_bytes() == updates[p]:
                p.unlink()
        raise
    return backup


class Editor:
    def __init__(self, root):
        self.root = root
        root.title("Wingman Hangar  /  Project Wingman 2.x")
        root.configure(bg="#102032")
        style = ttk.Style(root)
        style.theme_use("clam")
        root.option_add("*Font", "{Segoe UI} 10")
        style.configure(
            ".", font=("Segoe UI", 10), background="#f4f7fa", foreground="#102032"
        )
        style.configure("TNotebook.Tab", padding=(14, 8))
        style.configure("TButton", padding=7)
        style.configure("Primary.TButton", background="#16755f", foreground="white")
        style.map("Primary.TButton", background=[("active", "#145746")])
        style.configure("Title.TLabel", font=("Segoe UI Semibold", 13))
        style.configure("Hint.TLabel", foreground="#436178")
        banner = tk.Frame(root, bg="#102032", padx=22, pady=14)
        banner.pack(fill="x")
        tk.Label(
            banner,
            text="WINGMAN   /   HANGAR",
            font=("Segoe UI Semibold", 16),
            bg="#102032",
            fg="white",
        ).pack(side="left")
        tk.Label(
            banner,
            text="PROJECT WINGMAN    +    FRONTLINE 59",
            bg="#102032",
            fg="#88d4c4",
        ).pack(side="right")
        body = ttk.Frame(root, padding=16)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x", pady=(0, 12))
        self.path = tk.StringVar(value=str(default_paks()))
        ttk.Label(top, text="Paks folder   ").pack(side="left")
        ttk.Entry(top, textvariable=self.path, width=66).pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(top, text="Browse", command=self.browse).pack(
            side="left", padx=(6, 0)
        )
        self.vars = {
            k: tk.BooleanVar(value=v)
            if isinstance(v, bool)
            else tk.StringVar(value=str(v))
            for k, v in DEFAULTS.items()
            if k != "overrides"
        }
        self.overrides = {}
        book = ttk.Notebook(body)
        book.pack(fill="both", expand=True)

        def tab(label, title):
            f = ttk.Frame(book, padding=16)
            book.add(f, text=label)
            ttk.Label(f, text=title, style="Title.TLabel").grid(
                row=0, column=0, columnspan=4, sticky="w", pady=(0, 10)
            )
            return f

        def field(f, i, key, label, hint="", choices=None):
            ttk.Label(f, text=label, width=25).grid(row=i, column=0, sticky="w", pady=4)
            var = self.vars[key]
            widget = (
                ttk.Combobox(
                    f, textvariable=var, values=choices, width=18, state="readonly"
                )
                if choices
                else ttk.Entry(f, textvariable=var, width=15)
            )
            widget.grid(row=i, column=1, sticky="w")
            ttk.Label(f, text=hint, style="Hint.TLabel").grid(
                row=i, column=2, padx=12, sticky="w"
            )

        def toggle(f, i, key, label):
            ttk.Checkbutton(f, text=label, variable=self.vars[key]).grid(
                row=i, column=0, columnspan=4, sticky="w", pady=4
            )

        w = tab("Weapons", "Ammunition and targeting")
        for i, args in enumerate(
            [
                ("stdm", "STDM rounds", "Base count before game modifiers"),
                ("stdm2", "STDM-2 rounds", "Separate reserve for the two-missile rack"),
                ("ammo", "Other ammo multiplier", "3 = triple the original ammunition"),
                ("reload", "Reload time multiplier", "0.45 = 45% of original time"),
            ],
            1,
        ):
            field(w, i, *args)
        toggle(w, 5, "dual_lock", "STDM dual lock and paired launches")
        toggle(w, 6, "guided", "Guided bomb and rocket targeting (experimental)")
        toggle(
            w,
            7,
            "high_agility",
            "Use the HMAA class for STDM and single-rack MLAA (experimental)",
        )
        toggle(w, 8, "bml_free", "BML-U free fire (requires WingmanGuidance for homing)")
        field(w, 9, "bml_reload", "BML-U reload (s)", "Independent of the reload multiplier")
        ranges = tab("Lock range", "Maximum lock distance in metres")
        toggle(
            ranges,
            1,
            "tiered_ranges",
            "Use separate standard and special missile distances",
        )
        field(ranges, 2, "stdm_range", "STDM / STDM-2", "Both standard launchers")
        field(
            ranges,
            3,
            "special_range",
            "Special missiles",
            "Includes MLAA and MLAG",
        )
        field(ranges, 4, "bml_range", "BML-U", "Match bmlRange in the flight script")
        field(ranges, 5, "rocket_range", "Guided rockets", "URS, URM and URMB")
        field(ranges, 6, "bomb_range", "Guided bombs", "Conventional bombs")
        field(
            ranges, 7, "reach", "Legacy multiplier", "Used when separate ranges are off"
        )
        ttk.Label(
            ranges,
            text="Per-weapon overrides take priority. Clear them to inherit these settings.\nA lock does not guarantee the projectile can fly that far.",
            style="Hint.TLabel",
        ).grid(row=8, column=0, columnspan=4, sticky="w", pady=12)
        a = tab("Aircraft", "Campaign, Frontline 59 and Conquest")
        for i, (k, label) in enumerate(
            [
                ("unlock", "Mark aircraft unlocked and purchased in the tables"),
                ("mk2", "Include three Conquest Mk.II variants in both campaigns"),
                ("wso", "Enable two crew for WSO dialogue where available"),
                ("aoa", "Enable the AoA limiter"),
                (
                    "open_slots",
                    "Offer all supported weapon IDs in each usable special slot",
                ),
                (
                    "cut",
                    "Include ten unfinished airframes (experimental, may have missing assets)",
                ),
            ],
            1,
        ):
            toggle(a, i, k, label)
        ttk.Label(
            a,
            text="Frontline 59 uses the main roster. The original attachment points stay intact.\nExisting save data can override purchase flags.",
            style="Hint.TLabel",
        ).grid(row=8, column=0, columnspan=4, sticky="w", pady=18)
        q = tab("Conquest & AI", "Encounters and wingmen")
        field(q, 1, "conquest", "Enemy composition", "One preset per build", MODES)
        field(q, 2, "ace_level", "Minimum ace skill", "1 to 10, except Stock")
        field(q, 3, "ally", "Allies", "Use Better Project W with the DLLs", ALLIES)
        field(q, 4, "cooldown", "Special cooldown (s)", "Better Project W")
        field(q, 5, "limit", "Allies per target", "Better Project W")
        field(q, 6, "retreat", "Retreat threshold (%)", "Better Project W")
        ttk.Label(
            q,
            text="With Num Lock on, use the number pad for wingman orders.\n1  Attack target     2  Cover me     3  Free hunt     4  Ground attack     5  Objectives\nXbox controller — hold View first, then use Up, Down, Left, Right or Y respectively.\nThe external tactical AI stays separate from the generated package.",
            style="Hint.TLabel",
        ).grid(row=8, column=0, columnspan=4, sticky="w", pady=12)
        f = tab("Per weapon", "Individual overrides")
        self.weapon = tk.StringVar()
        self.selector = ttk.Combobox(
            f, state="readonly", width=24, textvariable=self.weapon
        )
        self.selector.grid(row=1, column=0, sticky="w")
        self.selector.bind("<<ComboboxSelected>>", lambda e: self.pick())
        self.fields = {}
        for i, (key, label) in enumerate(
            [
                ("WeaponAmmo", "Ammo"),
                ("ReloadTime", "Reload (seconds)"),
                ("LockonRange", "Lock range (m)"),
            ],
            2,
        ):
            self.fields[key] = tk.StringVar()
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=6)
            ttk.Entry(f, textvariable=self.fields[key], width=16).grid(
                row=i, column=1, sticky="w"
            )
        ttk.Button(
            f, text="Set override", command=lambda: self.guard(self.remember)
        ).grid(row=6, column=0, sticky="w", pady=8)
        ttk.Button(f, text="Clear override", command=self.clear).grid(
            row=6, column=1, sticky="w"
        )
        ttk.Button(
            f, text="Merge weapon .pak", command=lambda: self.guard(self.merge)
        ).grid(row=6, column=2, padx=8)
        self.preview = tk.StringVar()
        ttk.Label(f, textvariable=self.preview, style="Hint.TLabel").grid(
            row=7, column=0, columnspan=4, sticky="w", pady=10
        )
        ttk.Label(
            f,
            text="Blank fields follow the global settings. Click Set override before applying.\nAn override takes precedence over the global value. Refresh reads the current preview.",
            style="Hint.TLabel",
        ).grid(row=8, column=0, columnspan=4, sticky="w")
        self.status = tk.StringVar(value="Ready")
        ttk.Label(
            body, textvariable=self.status, wraplength=700, style="Hint.TLabel"
        ).pack(anchor="w", pady=9)
        bar = ttk.Frame(body)
        bar.pack(fill="x")
        for title, action in [
            ("Reset", lambda: self.load(DEFAULTS)),
            ("Open profile", self.open),
            ("Save as", self.save_as),
            ("Refresh", self.refresh),
            ("Export .pak", self.export),
            ("Apply to game", self.apply),
        ]:
            ttk.Button(
                bar,
                text=title,
                command=lambda act=action: self.guard(act),
                style="Primary.TButton" if title == "Apply to game" else "TButton",
            ).pack(side="left", padx=(0, 6))
        self.report = {}
        self.guard(
            lambda: self.load(
                json.loads(PROFILE.read_text()) if PROFILE.exists() else DEFAULTS
            )
        )

    def guard(self, fn):
        try:
            fn()
        except Exception as e:
            self.status.set(str(e) or type(e).__name__)
            messagebox.showerror(
                "Hangar", str(e) or "Unsupported game data. No build was applied."
            )

    def config(self):
        return options(
            {
                **{k: type(DEFAULTS[k])(v.get()) for k, v in self.vars.items()},
                "overrides": self.overrides,
            }
        )

    def browse(self):
        path = filedialog.askdirectory(title="Select ProjectWingman/Content/Paks")
        if path:
            self.path.set(path)
            self.guard(self.refresh)

    def load(self, c):
        c = options(c)
        for k, v in self.vars.items():
            v.set(c[k])
        self.overrides = {k: dict(v) for k, v in c["overrides"].items()}
        self.refresh()

    def refresh(self):
        data, report = build(Path(self.path.get()), self.config())
        self.report = report["weapons"]
        self.selector["values"] = list(self.report)
        if self.weapon.get() not in self.report:
            self.weapon.set("stdm")
        self.pick()
        self.status.set(
            f"Preview   /   {len(report['aircraft'])} aircraft    {len(self.report)} weapons    {len(report['tables'])} tables    STDM {self.report['stdm']['WeaponAmmo']}    STDM-2 {self.report['stdm2']['WeaponAmmo']}"
        )
        return data

    def pick(self):
        k = self.weapon.get()
        for key, v in self.fields.items():
            v.set(str(self.overrides.get(k, {}).get(key, "")))
        if k in self.report:
            r = self.report[k]
            self.preview.set(
                f"Preview   /   {r['WeaponAmmo']} rounds     {r['ReloadTime']} s     {r['LockonRange']} m"
            )

    def merge(self):
        path = filedialog.askopenfilename(
            title="Import a trusted table mod", filetypes=[("PAK file", "*.pak")]
        )
        if not path:
            return
        changes = import_weapons(Path(self.path.get()), Path(path))
        merged, conflicts = merge_overrides(self.overrides, changes)
        if not changes:
            raise ValueError("No supported numeric weapon changes found.")
        summary = "\n".join(conflicts[:8])
        note = (
            f"Import {sum(map(len, changes.values()))} ammo, reload and range changes from {len(changes)} weapons?\nThese take priority over global sliders. Only these numerical edits are imported.\nConflicting individual overrides: {len(conflicts)}\n"
            + summary
        )
        if not messagebox.askyesno("Merge numeric edits", note):
            return
        prev = self.overrides
        self.overrides = merged
        try:
            self.refresh()
        except Exception:
            self.overrides = prev
            raise

    def clear(self):
        self.overrides.pop(self.weapon.get(), None)
        self.guard(self.refresh)

    def remember(self):
        key = self.weapon.get()
        values = {
            k: (int if k == "WeaponAmmo" else float)(v.get())
            for k, v in self.fields.items()
            if v.get().strip()
        }
        prev = dict(self.overrides)
        self.overrides[key] = values
        try:
            self.refresh()
        except Exception:
            self.overrides = prev
            raise

    def open(self):
        f = filedialog.askopenfilename(filetypes=[("Hangar settings", "*.json")])
        if f:
            self.load(json.loads(Path(f).read_text(encoding="utf-8-sig")))

    def save_as(self):
        f = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("Hangar settings", "*.json")]
        )
        if f:
            store_json(Path(f), self.config())

    def export(self):
        buf = self.refresh()
        f = filedialog.asksaveasfilename(
            initialfile=OUT,
            defaultextension=".pak",
            filetypes=[("UE4 package", "*.pak")],
        )
        if f:
            if Path(f).suffix.lower() != ".pak" or Path(f).name.lower().startswith(
                "pakchunk"
            ):
                raise ValueError("Choose a mod filename ending in .pak")
            save(Path(f), buf)
            self.status.set("Exported " + f)

    def apply(self):
        data = self.refresh()
        c = self.config()
        p = Path(self.path.get())
        if not messagebox.askyesno(
            "Apply settings",
            f"Update {p / '~mods' / OUT} and installed BetterPW settings?\nExisting files will be backed up.",
        ):
            return
        backup = live(p, c, data)
        store_json(PROFILE, c)
        self.status.set("Applied and verified. Backup in " + str(backup))


if __name__ == "__main__":
    root = tk.Tk()
    Editor(root)
    root.mainloop()
