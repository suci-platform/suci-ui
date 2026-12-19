# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The UI's cluster client against simulated servers: discovery, load spreading, failover, safe retries, membership changes."""
import random

import httpx
import pytest

from app.core.cluster import ClusterClient, NoServerAvailable, hash64, owner


class FakeCluster:
    """Three servers behind one transport. Each can be down, overloaded, draining or answering 503."""

    def __init__(self):
        self.epoch = 1
        self.members = {n: {"node_id": n, "address": f"http://{n}", "zone": z, "load": 0.2, "suspect": False, "draining": False}
                        for n, z in [("s1", "a"), ("s2", "a"), ("s3", "b")]}
        self.down: set[str] = set()
        self.unavailable: set[str] = set()
        self.hits: dict[str, int] = {}
        self.writes: dict[str, int] = {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        node = request.url.host
        if node in self.down:
            raise httpx.ConnectError("refused", request=request)
        if node in self.unavailable:
            return httpx.Response(503)
        self.hits[node] = self.hits.get(node, 0) + 1
        headers = {"Suci-Cluster-Epoch": str(self.epoch)}
        if request.url.path == "/api/v1/cluster":
            return httpx.Response(200, json={"epoch": self.epoch, "members": list(self.members.values())}, headers=headers)
        if request.method == "POST":
            key = request.headers["Idempotency-Key"]
            self.writes[key] = self.writes.get(key, 0) + 1
        return httpx.Response(200, json={"served_by": node}, headers=headers)

    def client(self, **kw) -> ClusterClient:
        c = ClusterClient(seeds=["http://s1"], transport=httpx.MockTransport(self.handler), rng=random.Random(7), **kw)
        c.refresh()
        return c


def test_the_hash_matches_the_servers():
    assert hash64("partition-7\0s3") == 0xF36988C7C86E2DC6          # pinned in RendezvousTest (Java)


def test_discovers_every_member_from_one_seed():
    c = FakeCluster().client()
    assert sorted(m["node_id"] for m in c.members) == ["s1", "s2", "s3"]


def test_spreads_requests_and_avoids_the_hot_server():
    fc = FakeCluster()
    fc.members["s1"]["load"] = 0.95
    c = fc.client()
    fc.hits.clear()
    for _ in range(600):
        c.request("GET", "/api/v1/stacks")
    assert fc.hits["s1"] < fc.hits["s2"] / 2


def test_fails_over_when_a_server_dies_mid_session():
    fc = FakeCluster()
    c = fc.client()
    fc.down.add("s2")
    served = {c.request("GET", "/x").json()["served_by"] for _ in range(50)}
    assert "s2" not in served and served


def test_a_retried_write_keeps_its_idempotency_key():
    fc = FakeCluster()
    c = fc.client(attempts=3)
    fc.unavailable.update({"s1", "s2"})          # two servers answer 503; the third takes it
    r = c.request("POST", "/api/v1/stacks", json={"call_number": "ou=Risk,o=Bank"})
    assert r.status_code == 200
    assert list(fc.writes.values()) == [1], "one key, applied once"


def test_follows_membership_changes_by_epoch():
    fc = FakeCluster()
    c = fc.client()
    fc.members["s4"] = {"node_id": "s4", "address": "http://s4", "zone": "b", "load": 0.0, "suspect": False, "draining": False}
    fc.members["s1"]["draining"] = True
    fc.epoch = 2
    c.request("GET", "/x")
    assert c.epoch == 2
    assert "s4" in [m["node_id"] for m in c.usable()] and "s1" not in [m["node_id"] for m in c.usable()]


def test_affinity_routes_a_session_to_its_owner_and_moves_only_if_it_fails():
    fc = FakeCluster()
    c = fc.client()
    target = owner("reading-room:42", c.usable())
    assert {c.request("GET", "/x", affinity="reading-room:42").json()["served_by"] for _ in range(10)} == {target}
    fc.down.add(target)
    assert c.request("GET", "/x", affinity="reading-room:42").json()["served_by"] != target


def test_reports_when_every_server_is_gone():
    fc = FakeCluster()
    c = fc.client()
    fc.down.update({"s1", "s2", "s3"})
    with pytest.raises(NoServerAvailable):
        c.request("GET", "/x")


def test_a_write_held_by_a_dead_server_waits_then_takes_over_with_the_same_key():
    """The first try died with its server; the survivors answer 409 + Retry-After until the cluster sees it gone, then run it."""
    fc = FakeCluster()
    keys, answers = [], iter([409, 409, 201])

    def handler(request):
        if request.url.path == "/api/v1/cluster":
            return fc.handler(request)
        keys.append(request.headers["Idempotency-Key"])
        code = next(answers)
        return httpx.Response(code, headers={"Retry-After": "1"} if code == 409 else {}, json={})
    slept = []
    c = ClusterClient(seeds=["http://s1"], transport=httpx.MockTransport(handler), rng=random.Random(7), sleep=slept.append)
    c.refresh()
    r = c.request("POST", "/api/v1/acquisitions", content=b"x")
    assert r.status_code == 201 and len(set(keys)) == 1 and len(keys) == 3, "the same key every time"
    assert slept == [1.0, 1.0]


def test_a_write_still_running_is_not_waited_on_forever():
    t = [0.0]
    def handler(request):
        if request.url.path == "/api/v1/cluster":
            return httpx.Response(200, json={"epoch": 1, "members": [{"node_id": "s1", "address": "http://s1"}]})
        return httpx.Response(409, headers={"Retry-After": "1"}, json={})
    def sleep(s):
        t[0] += s
    c = ClusterClient(seeds=["http://s1"], transport=httpx.MockTransport(handler), clock=lambda: t[0], sleep=sleep, in_flight_wait=10)
    c.refresh()
    assert c.request("POST", "/api/v1/stacks", json={}).status_code == 409 and t[0] >= 10
    assert c.request("GET", "/api/v1/stacks").status_code == 409, "reads are never retried this way"
