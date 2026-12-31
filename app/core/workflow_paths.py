# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The review workflow's doors on Sūci Server (S17 §7, §9: its WorkflowsController), in one place."""
from __future__ import annotations

DEFINITIONS = ("workflows",)                       # GET {items:[{definitionId, code, version, steps:[{permission, people}], sha256}]}
DEFINE = ("workflows",)                            # POST {code, steps:[{permission, people}]} -> {definitionId}
BINDINGS = ("workflows", "bindings")               # GET ?node= {node, definition|null}; POST {node, definition, reason} -> {changeId, state}
RUNS = ("workflows", "runs")                       # GET ?state=&limit= {items:[run]}

STATES = ("OPEN", "APPROVED", "REJECTED", "WITHDRAWN")


def run(run_id: str) -> tuple:                     # GET {runId, cardId, definitionId, author, step, state, reason}
    return ("workflows", "runs", run_id)


def approve(run_id: str) -> tuple:                 # POST, no body -> the run
    return ("workflows", "runs", run_id, "approve")


def reject(run_id: str) -> tuple:                  # POST {reason} -> the run
    return ("workflows", "runs", run_id, "reject")
