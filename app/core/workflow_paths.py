# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""GUESSED: the review workflow's doors (S17 §7, §9). The server's controller was not written when these screens were built; the contract
names only `/api/v1/workflows`, and the Java `Workflows` interface gives the operations. Every guess about paths, bodies and answers is in
this file, so that it is checked and changed in one place."""
from __future__ import annotations

DEFINITIONS = ("workflows",)                       # GET {items:[{definitionId, code, version, steps:[{permission, people}], sha256}]}
DEFINE = ("workflows",)                            # POST {code, steps:[{permission, people}]}
BINDINGS = ("workflows", "bindings")               # POST {node, definition, reason} -> {changeId, state: PROPOSED}


def run(run_id: str) -> tuple:                     # GET {runId, cardId, definitionId, author, step, state}
    return ("workflows", "runs", run_id)


def approve(run_id: str) -> tuple:                 # POST, no body
    return ("workflows", "runs", run_id, "approve")


def reject(run_id: str) -> tuple:                  # POST {sentence}
    return ("workflows", "runs", run_id, "reject")


TASK_RUN_FIELD = "runId"                           # the field of a review.step task that names its run
