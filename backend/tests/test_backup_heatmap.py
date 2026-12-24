"""P1d-2a: backup failure heatmap (client x day) shares `_units` with the diagnosis, so its columns match the 14-day history."""
import datetime as dt

from app.backup import diagnose
from app.timeutil import vn_to_utc

DAY = dt.date(2026, 12, 9)


def vn(h, m=0, day=DAY):
    return vn_to_utc(day, h, m)


def job(jid, status, end, client, nbu="n", parent=None, start=None):
    return {"nbuKey": nbu, "jobId": jid, "parentJobId": parent, "category": "backup", "status": status, "endTime": end,
            "startTime": start or end - dt.timedelta(minutes=5), "clientName": client, "clientKey": client,
            "policyName": "P", "scheduleName": "Full", "storageUnit": "s", "mediaServer": "m"}


def test_parent_and_retried_failure_are_not_counted():
    jobs = [job(1, 1, vn(1), "a", parent=None), job(2, 129, vn(1), "a", parent=1),         # job 1 has a child -> only the child counts
            job(3, 129, vn(2), "b"), job(4, 0, vn(3), "b", start=vn(2, 30)),                # b retried OK within 4 h -> nothing
            job(5, 129, vn(2), "c")]
    h = diagnose.heatmap(diagnose._units(jobs), DAY)
    assert [(r["client"], r["today"]) for r in h["rows"]] == [("a", 1), ("c", 1)]
    assert h["values"] == [[0, 14, 1], [1, 14, 1]] and h["clientsTotal"] == 2 and h["otherFailed"] == 0


def test_vn_day_boundary_uses_end_time():
    h = diagnose.heatmap(diagnose._units([job(1, 129, vn(0, 30), "a", start=vn(23, 30, DAY - dt.timedelta(days=1)))]), DAY)
    assert h["values"] == [[0, 14, 1]] and h["days"][14] == "2026-12-09" and h["days"][0] == "2026-11-25"


def test_owner_filters_before_top_and_counts_the_rest():
    jobs = [job(i, 129, vn(1) + dt.timedelta(minutes=i), f"c{i}") for i in range(1, 6)]
    jobs += [job(10, 129, vn(2), "mine")]
    h = diagnose.heatmap(diagnose._units(jobs), DAY, owner_clients={"mine"}, top=2)
    assert [r["client"] for r in h["rows"]] == ["mine"] and h["clientsTotal"] == 1
    top2 = diagnose.heatmap(diagnose._units(jobs), DAY, top=2)
    assert len(top2["rows"]) == 2 and top2["clientsTotal"] == 6 and top2["otherFailed"] == 4


def test_ranking_and_columns_match_history():
    prev = DAY - dt.timedelta(days=1)
    jobs = [job(1, 129, vn(1), "x"), job(2, 129, vn(1, 10, prev), "x"), job(3, 129, vn(2, 0, prev), "x"),
            job(4, 129, vn(2), "y"), job(5, 129, vn(3), "z"), job(6, 129, vn(3, 0, prev), "z")]
    h = diagnose.heatmap(diagnose._units(jobs), DAY)
    assert [(r["client"], r["today"], r["total"]) for r in h["rows"]] == [("x", 1, 3), ("z", 1, 2), ("y", 1, 1)]
    hist = diagnose.diagnose(jobs, DAY, pool_history=[], unit_pool={}, try_logs={})["history"]
    for i, d in enumerate(h["days"]):
        assert sum(n for _, c, n in h["values"] if c == i) == hist[i]["failed"], d
    assert [x["failed"] for x in hist][-2:] == [3, 3]


def test_same_client_on_two_servers_is_two_rows():
    h = diagnose.heatmap(diagnose._units([job(1, 129, vn(1), "a", nbu="n1"), job(2, 129, vn(2), "a", nbu="n2")]), DAY)
    assert sorted(r["nbuKey"] for r in h["rows"]) == ["n1", "n2"] and h["clientsTotal"] == 2


def test_heatmap_marks_clients_new_on_the_viewed_day():
    old, day = DAY - dt.timedelta(days=2), DAY
    h = diagnose.heatmap(diagnose._units([job(1, 129, vn(1), "new"), job(2, 129, vn(1), "again"), job(3, 129, vn(1, day=old), "again"),
                                          job(4, 129, vn(1, day=old), "gone")]), day, top=1)
    assert (h["todayClients"], h["newToday"]) == (2, 1)      # counted over every client, not only the shown rows
    assert h["rows"][0]["client"] == "again" and h["rows"][0]["new"] is False
