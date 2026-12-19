# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Cluster-aware access to the Sūci servers (ADR-022).

The UI is given one or more seed addresses. It fetches the cluster map (GET /api/v1/cluster) from any server, then:

* spreads requests by the power of two choices on the load each server reports, preferring its own zone;
* fails over: a server that refuses connections, times out or answers 502/503/504 is put in a short, growing back-off and the request goes
  to another server; writes are retried only with the same Idempotency-Key, so a retry never applies twice;
* follows membership changes: every response carries Suci-Cluster-Epoch, and a newer epoch triggers a refresh of the map; servers
  that join appear, servers that leave or drain stop getting new requests;
* routes by affinity when asked (e.g. a Reading Room session to its owner), with the same rendezvous hash as the servers.
"""
from __future__ import annotations

import math
import random
import time
import uuid
from dataclasses import dataclass, field

import httpx

RETRYABLE = {502, 503, 504}
MASK = (1 << 64) - 1


def hash64(s: str) -> int:
    """64-bit FNV-1a with a SplitMix64 finaliser; identical to com.ash.suci.core.cluster.Rendezvous.hash (unsigned here)."""
    h = 0xCBF29CE484222325
    for b in s.encode("utf-8"):
        h ^= b
        h = (h * 0x100000001B3) & MASK
    h ^= h >> 30
    h = (h * 0xBF58476D1CE4E5B9) & MASK
    h ^= h >> 27
    h = (h * 0x94D049BB133111EB) & MASK
    return h ^ (h >> 31)


def owner(key: str, members: list[dict]) -> str | None:
    """Weighted rendezvous owner of key, as the servers compute it."""
    best, best_score = None, -math.inf
    for m in members:
        u = (hash64(key + "\0" + m["node_id"]) >> 11) * 2.0 ** -53
        score = -m.get("weight", 1.0) / math.log(max(u, 2.0 ** -53))
        if score > best_score or (score == best_score and m["node_id"] < best):
            best, best_score = m["node_id"], score
    return best


class NoServerAvailable(RuntimeError):
    """Every known server failed or is backing off."""


@dataclass
class _Health:
    failures: int = 0
    until: float = 0.0          # monotonic time before which the server is skipped


@dataclass
class ClusterClient:
    seeds: list[str]
    zone: str | None = None
    attempts: int = 3
    in_flight_wait: float = 30.0          # how long a write waits for a retry that a dead node's claim holds (409 + Retry-After)
    sleep: callable = time.sleep
    transport: httpx.BaseTransport | None = None
    clock: callable = time.monotonic
    rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self):
        self.epoch = 0
        self.members: list[dict] = [{"node_id": s, "address": s, "zone": None, "load": 0.0, "suspect": False, "draining": False} for s in self.seeds]
        self.health: dict[str, _Health] = {}
        self.http = httpx.Client(transport=self.transport, timeout=5.0)

    # ---------------------------------------------------------------------------------------------------------------------------- map
    def refresh(self) -> None:
        """Fetches the cluster map from the first server that answers; keeps the newest epoch seen."""
        for m in self._candidates():
            try:
                r = self.http.get(m["address"] + "/api/v1/cluster")
            except httpx.TransportError:
                self._failed(m["node_id"])
                continue
            if r.status_code == 200:
                body = r.json()
                if body["epoch"] >= self.epoch:
                    self.epoch, self.members = body["epoch"], body["members"]
                return
        raise NoServerAvailable("no server answered the cluster map request")

    def usable(self) -> list[dict]:
        healthy = [m for m in self.members if not m.get("draining") and not m.get("suspect")]
        return healthy or [m for m in self.members if not m.get("draining")]

    # ------------------------------------------------------------------------------------------------------------------------ requests
    def request(self, method: str, path: str, *, affinity: str | None = None, **kw) -> httpx.Response:
        """Sends a request to a good server, failing over to others. Non-GET requests get one Idempotency-Key for all attempts."""
        headers = dict(kw.pop("headers", {}) or {})
        if method.upper() != "GET":
            headers.setdefault("Idempotency-Key", str(uuid.uuid4()))
        deadline = self.clock() + self.in_flight_wait
        while True:
            r = self._attempt(method, path, affinity, headers, kw)
            # The same write is still "running" on a server that died: the cluster sees it gone within three heartbeats, and then
            # this same key takes over. Wait and ask again; never with a new key, which could apply the write twice.
            if (r.status_code == 409 and "Idempotency-Key" in headers and r.headers.get("Retry-After") and self.clock() < deadline):
                self.sleep(min(float(r.headers.get("Retry-After") or 1), 2.0))
                continue
            return r

    def _attempt(self, method: str, path: str, affinity, headers: dict, kw: dict) -> httpx.Response:
        tried: set[str] = set()
        last = None
        for _ in range(self.attempts):
            m = self._pick(affinity, tried)
            if m is None:
                break
            tried.add(m["node_id"])
            try:
                r = self.http.request(method, m["address"] + path, headers=headers, **kw)
            except httpx.TransportError as e:
                self._failed(m["node_id"])
                last = e
                continue
            if r.status_code in RETRYABLE:
                self._failed(m["node_id"])
                last = r
                continue
            self.health.pop(m["node_id"], None)
            if int(r.headers.get("Suci-Cluster-Epoch", 0)) > self.epoch:
                try:
                    self.refresh()
                except NoServerAvailable:
                    pass
            return r
        if isinstance(last, httpx.Response):
            return last
        raise NoServerAvailable(f"{method} {path}: no server available after {len(tried)} attempt(s)") from last

    def probe(self, m: dict) -> dict:
        """One server's readiness, asked directly: {ready, ms, schema, error, backoff_s, failures}."""
        h = self.health.get(m["node_id"], _Health())
        out = {"failures": h.failures, "backoff_s": max(0.0, round(h.until - self.clock(), 1))}
        start = time.perf_counter()
        try:
            r = self.http.get(m["address"] + "/api/v1/health/ready", timeout=2.0)
            out["ms"] = round((time.perf_counter() - start) * 1000)
            body = r.json() if r.content else {}
            out.update(ready=r.status_code == 200 and body.get("status") == "UP", schema=body.get("schema"), error=None if r.status_code == 200 else f"HTTP {r.status_code}")
        except (httpx.TransportError, ValueError) as e:
            out.update(ready=False, ms=None, schema=None, error=type(e).__name__)
        return out

    # ------------------------------------------------------------------------------------------------------------------------ helpers
    def _candidates(self) -> list[dict]:
        now = self.clock()
        ok = [m for m in self.usable() if self.health.get(m["node_id"], _Health()).until <= now]
        return ok or list(self.usable())

    def _pick(self, affinity: str | None, tried: set[str]) -> dict | None:
        pool = [m for m in self._candidates() if m["node_id"] not in tried]
        if not pool:
            return None
        if affinity is not None:
            target = owner(affinity, pool)
            return next(m for m in pool if m["node_id"] == target)
        local = [m for m in pool if self.zone and m.get("zone") == self.zone] or pool
        a, b = self.rng.choice(local), self.rng.choice(local)
        return a if a.get("load", 0) <= b.get("load", 0) else b

    def _failed(self, node_id: str) -> None:
        h = self.health.setdefault(node_id, _Health())
        h.failures += 1
        h.until = self.clock() + min(30.0, 0.5 * 2 ** (h.failures - 1))     # 0.5 s, 1 s, 2 s ... at most 30 s
