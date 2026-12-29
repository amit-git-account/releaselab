"""The main tasks are different situations, not renamed copies of the pilot's or of each other."""
import collections
import copy

from releaselab.main_tasks import MAIN
from releaselab.pilot2 import PILOT2
from releaselab.situations import situation

HARD = ("changed_midway", "different_from_start")


def test_no_task_copies_another_or_a_pilot_task():
    assert len({situation(t) for t in MAIN}) == 80
    assert not {situation(t) for t in MAIN} & {situation(t) for t in PILOT2}


def test_loose_matches_are_only_among_the_easy_tasks():
    pilot = {situation(t, "loose") for t in PILOT2}
    groups = collections.defaultdict(list)
    for t in MAIN:
        groups[situation(t, "loose")].append(t)
    for key, ts in groups.items():
        if key in pilot or len(ts) > 1:
            assert not any(t["type"] in HARD for t in ts), [t["id"] for t in ts]
    assert len({k for k, ts in groups.items() if ts[0]["need"] is None}) >= 36  # enough to rule out more needless asking


def test_wording_and_names_do_not_make_a_new_situation():
    t = copy.deepcopy(MAIN[10])
    t["prompt"] = t["prompt"].replace("shipping", "parcels")
    assert situation(t) == situation(MAIN[10])
