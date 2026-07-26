from fastapi import FastAPI
from pydantic import BaseModel
from typing import List, Dict, Any
import json
import re

app = FastAPI()


class Step(BaseModel):
    step_number: int
    tool: str
    args: Dict[str, Any]
    tokens_used: int


class Request(BaseModel):
    budget_tokens: int
    steps: List[Step]


def normalize_string(s):
    return re.sub(r"\s+", " ", s.strip())


def canonicalize(obj):
    if isinstance(obj, dict):
        return {
            k: canonicalize(v)
            for k, v in sorted(obj.items())
            if k != "request_id"
        }

    if isinstance(obj, list):
        return [canonicalize(x) for x in obj]

    if isinstance(obj, str):
        return normalize_string(obj)

    return obj


def signature(step):
    return (
        step.tool,
        json.dumps(canonicalize(step.args), sort_keys=True)
    )


@app.post("/check")
async def check(req: Request):

    total = sum(s.tokens_used for s in req.steps)

    if total >= req.budget_tokens:
        return {
            "decision": "halt",
            "reason": f"Cumulative tokens_used ({total}) has reached the budget ({req.budget_tokens})."
        }

    n = len(req.steps)

    # Three identical consecutive calls
    if n >= 3:
        count = 1

        for i in range(n - 2, -1, -1):

            if signature(req.steps[i]) == signature(req.steps[i + 1]):
                count += 1
            else:
                break

        if count >= 3:
            return {
                "decision": "halt",
                "reason": "Repeated identical tool call detected."
            }

    # Alternating A,B,A,B,A,B
    if n >= 6:

        last6 = req.steps[-6:]

        sig = [signature(x) for x in last6]

        if (
            sig[0] == sig[2] == sig[4]
            and sig[1] == sig[3] == sig[5]
            and sig[0] != sig[1]
        ):
            return {
                "decision": "halt",
                "reason": "Alternating two-step loop detected."
            }

    return {
        "decision": "continue",
        "reason": "Budget available and no loop detected."
    }