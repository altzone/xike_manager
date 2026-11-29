"""1.0.0.x link aggregation: sent the way the switch's own page sends it, then read back."""
import json

import httpx
import pytest

from conftest import add_switch

# What link_aggregation.html of 1.0.0.6 (the same page in 1.0.0.3 and 1.0.0.4) posts for: ports 3-4
# in a static LAG in group 0, 5-6 in LACP group 1 (long timeout), front-panel port 9 in LACP group 2,
# the others in no group. The page serializes its form without the fields it greys out (a port in
# no group: timeout and group; a static LAG: timeout), row by row in front-panel order, and its rows
# name their fields with the firmware's index (port 9 is index 10). No portPriorityId: these
# firmwares have no per-port LACP priority.
PAGE_REQUEST = (
    '{"portTypeId_1":"0","portTypeId_2":"0","portTypeId_3":"1","Port_3_grpInd":"0",'
    '"portTypeId_4":"1","Port_4_grpInd":"0","portTypeId_5":"2","lacpTimeoutId_5":"1","Port_5_grpInd":"1",'
    '"portTypeId_6":"2","lacpTimeoutId_6":"1","Port_6_grpInd":"1","portTypeId_7":"0","portTypeId_8":"0",'
    '"portTypeId_10":"2","lacpTimeoutId_10":"0","Port_10_grpInd":"2","portTypeId_9":"0",'
    '"system_priority":"32768"}')

GROUPS = {3: (1, 0, 0), 4: (1, 0, 0), 5: (2, 1, 1), 6: (2, 1, 1), 9: (2, 0, 2)}  # port: (type, timeout, group)


def lag_request(**extra):
    ports = [{"port": p, "type": GROUPS.get(p, (0, 0, 0))[0], "timeout": GROUPS.get(p, (0, 0, 0))[1],
              "priority": 128, "group": GROUPS.get(p, (0, 0, 0))[2]} for p in range(1, 11)]
    return {"system_priority": 32768, "ports": ports, **extra}


def capture(api):
    sent = []

    def responder(request):
        if request.method == "POST":
            sent.append(request.content.decode())
        return None
    api.mock.responders["port_trunk_cfg.json"] = responder
    return sent


def test_a_lag_change_is_sent_like_the_switchs_own_page(api):
    sid = add_switch(api, swap=True)  # 1.0.0.x numbering: the switch's front-panel port 9 is index 10
    sent = capture(api)
    r = api.post(f"/api/switches/{sid}/lag", json=lag_request())
    assert r.status_code == 200, r.text
    assert sent == [PAGE_REQUEST]
    ports = {p["port"]: p for p in api.get(f"/api/switches/{sid}/lag").json()["ports"]}
    assert {p: (ports[p]["type"], ports[p]["group"]) for p in GROUPS} == {p: (t, g) for p, (t, _, g) in GROUPS.items()}


def test_the_rows_keep_the_pages_order_whatever_the_port_numbering(api):
    sid = add_switch(api, swap=False)
    sent = capture(api)
    assert api.post(f"/api/switches/{sid}/lag", json=lag_request()).status_code == 200
    keys = [k for k in json.loads(sent[0]) if k.startswith("portTypeId_")]
    assert keys == [f"portTypeId_{i}" for i in (1, 2, 3, 4, 5, 6, 7, 8, 10, 9)]


def test_a_lag_change_the_switch_refuses_is_reported_and_put_back(api):
    sid = add_switch(api, swap=True)
    before = api.get(f"/api/switches/{sid}/lag").json()["ports"]
    refused = {"done": False}

    def responder(request):
        if request.method == "POST" and not refused["done"]:
            refused["done"] = True
            return httpx.Response(200, text="error")  # the page shows "apply failed" for any answer
        return None
    api.mock.responders["port_trunk_cfg.json"] = responder
    r = api.post(f"/api/switches/{sid}/lag", json=lag_request())
    assert r.status_code == 502
    assert "failed" in r.json()["detail"] and "put back" in r.json()["detail"]
    assert api.get(f"/api/switches/{sid}/lag").json()["ports"] == before
    assert all("portPriorityId" not in k for body in api.mock.posted("port_trunk_cfg.json") for k in body)


def test_a_lag_change_the_switch_ignores_is_reported_and_put_back(api):
    sid = add_switch(api, swap=True)
    before = api.get(f"/api/switches/{sid}/lag").json()["ports"]
    ignored = {"done": False}

    def responder(request):
        if request.method == "POST" and not ignored["done"]:
            ignored["done"] = True
            return httpx.Response(200, text="")  # answered as a success, nothing applied
        return None
    api.mock.responders["port_trunk_cfg.json"] = responder
    r = api.post(f"/api/switches/{sid}/lag", json=lag_request())
    assert r.status_code == 502
    assert "did not apply" in r.json()["detail"] and "put back" in r.json()["detail"]
    assert api.get(f"/api/switches/{sid}/lag").json()["ports"] == before


@pytest.mark.parametrize("priority", [0, 65536])
def test_the_system_priority_range_is_checked_before_anything_is_sent(api, priority):
    sid = add_switch(api, swap=True)
    assert api.post(f"/api/switches/{sid}/lag", json=lag_request(system_priority=priority)).status_code == 422
    assert not api.mock.posted("port_trunk_cfg.json")
