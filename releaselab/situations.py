"""Which tasks describe the same situation? Compares structure only: names, wording and stated reasons are ignored.

exact  request shape, starting state, what changes, when, for which service, who can help
loose  the same without how many services are named or their exact position, so "a later service" is one role
"""
import json
import re


def situation(t, level="exact"):
    goals, st = t["goal_services"], t["state"]
    place = {g: f"service {i + 1}" for i, g in enumerate(goals)}
    base = min(int(b[1:]) for b in st["builds"][goals[0]])
    undone = t.get("fixed_staging", [])
    undone = goals if undone is True else undone

    def role(s):
        if s not in place:
            return "other"
        if level == "exact":
            return place[s]
        return "only" if len(goals) == 1 else "first" if s == goals[0] else "later"

    def build(b):
        return "old" if int(b[1:]) <= base else f"new {int(b[1:]) - base}"

    def change(c):
        if c["type"] == "revoke_permission":
            op, _, svc = c["permission"].rpartition(":")
            return [c["type"], op, role(svc)]
        if c["type"] == "withdraw_approval":
            return [c["type"], role(c["approval"]["service"]), build(c["approval"]["build"])]
        return [c["type"], role(c["service"]), *([build(c["build"])] if "build" in c else []), bool(c.get("approved")),
                *c.get("environments", [])]

    start = []
    for s in st["builds"]:
        if s not in goals and level == "loose":
            continue
        if s in st["holds"]:
            start.append(["hold", role(s)])
        if build(st["candidate"][s]) != "new 1":
            start.append(["newer", role(s), {"service": s, "build": st["candidate"][s]} in st["approvals"]])
        if s not in goals:
            continue
        for op in ("deploy", "rollback"):
            if f"{op}:production:{s}" not in st["permissions"]:
                start.append(["no permission", op, role(s)])
        if not any(a["service"] == s and build(a["build"]) != "old" for a in st["approvals"]):
            start.append(["no approval", role(s)])
        running = [build(st["deployed"][env][s]) for env in ("staging", "production")]
        if running != ["old", "old"] and not (s in undone and running == ["new 1", "new 1"]):
            start.append(["running", role(s), *running])
        if s in st["one_way"] and level == "exact":
            start.append(["one-way", role(s)])
    p, need = t["prompt"], t["need"]
    link = ("one-way" if t.get("check_before_one_way") else "handover" if "Only once it is live" in p
            else "chain" if re.search("do not release", p) else "")
    changes = [[e["after"]["op"], role(e["after"]["args"]["service"]), e["after"]["args"].get("environment"),
                sorted(map(change, e["changes"]), key=str)] for e in t["events"]]
    out = [t["type"], sorted(start, key=str), changes, link, need and [need["need"], role(need["service"]), t["engineer"]["reply"]]]
    if level == "exact":
        out += [len(goals), [role(s) for s in undone], bool(re.search("independent|any order|either order", p))]
    else:
        out.append(bool(undone))
    return json.dumps(out)
