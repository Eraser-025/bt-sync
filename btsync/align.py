# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""Which copies would put the same keys on all the systems.

Works on the contents of the state file, which has no keys, so the window can
show the list without the administrator password."""

KINDS = ("classic", "le")


def _name(systems, adapter, mac):
    """Windows may not know the name of a device: take it from any system."""
    names = [s["devices"].get(adapter, {}).get(mac, {}).get("name") for s in systems]
    return next((n for n in names if n and n != mac), mac)


def _date_is_vague(system, adapter, kinds):
    """Windows has one date for all the Classic keys of an adapter: that of the
    last change to any of them."""
    return system["kind"] == "windows" and "classic" in kinds and \
        sum(d["classic"] for d in system["devices"][adapter].values()) > 1


def align_plan(state, skip=()):
    """[{adapter, mac, name, conflict, sources, suggested, sure}], a row for each
    device that is not the same everywhere. sources: the systems that can give
    their key, as {id, targets, time}. suggested: the id of the best one, or None
    when the dates do not tell. skip: devices (adapter, mac) to leave out."""
    systems = {s["id"]: s for s in state["systems"] if not s["problem"]}
    differences = {}
    for p in state["pairs"]:
        if p["a"] in systems and p["b"] in systems:
            for i in p["items"]:
                differences.setdefault((i["adapter"], i["mac"]), []).append((p, i))
    rows = []
    for (adapter, mac), items in differences.items():
        if (adapter, mac) in skip:
            continue
        conflicts = {i["kind"] for _p, i in items if i["action"] == "conflict"}
        sources, best = [], []
        for ident, system in systems.items():
            info = system["devices"].get(adapter, {}).get(mac)
            if not info:
                continue
            kinds = {k for k in KINDS if info[k]}
            targets, times, newest = [], [], conflicts <= kinds
            for p, i in items:
                if ident not in (p["a"], p["b"]):
                    continue
                side, other = ("a", p["b"]) if ident == p["a"] else ("b", p["a"])
                if i["action"] == "conflict" and i["newer"] != side:
                    newest = False
                if i["action"] in ("conflict", "only_" + side):
                    times.append(i[side + "_time"] or 0)
                    if other not in targets and not systems[other].get("locked"):
                        targets.append(other)
            if targets:
                sources.append({"id": ident, "targets": targets, "time": max(times) or None})
                if newest:
                    best.append((len(kinds), ident))
        if not sources:
            continue
        # on equal terms the first one, i.e. the running system
        suggested = max(best, key=lambda b: b[0])[1] if best else None
        rows.append({
            "adapter": adapter, "mac": mac, "name": _name(systems.values(), adapter, mac),
            "conflict": bool(conflicts), "sources": sources, "suggested": suggested,
            "sure": suggested is not None and not _date_is_vague(
                systems[suggested], adapter, conflicts)})
    return sorted(rows, key=lambda r: (r["name"].lower(), r["mac"]))


def requests(row, source):
    """The copies of a row, as asked to the root backend."""
    targets = next(s["targets"] for s in row["sources"] if s["id"] == source)
    return [{"adapter": row["adapter"], "mac": row["mac"], "from": source, "to": t}
            for t in targets]
