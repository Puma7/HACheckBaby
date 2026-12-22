"""Ask a decision model through OpenRouter's Decisions API. Pure, no Home Assistant imports.

A language model writes a sentence and a number that it calls its confidence. A
decision model answers fixed questions with a probability for every answer. That
is what the guard rails in ai_policy.py need, so the verdict is derived here from
those probabilities and never asked for. The sentence is put together from the
findings: it cannot claim anything the numbers do not say.

The answer is untrusted. A refusal, a missing answer or a number out of range
makes the whole answer unusable; it is never read as "nothing found".
"""

from __future__ import annotations

import base64
import math
from typing import Any

from .ai_schema import AIRWAY, CHILD, POSITION, PRESENCE
from .profiles import AgeProfile
from .settings import prone_alert_applies
from .texts import text

DECISIONS_URL = "https://openrouter.ai/api/v1/decisions"
KEY_URL = "https://openrouter.ai/api/v1/key"
DECISION_MODEL = "google/gemini-decision-2"

# From here on something is taken as seen.
LIKELY = 0.5
# A danger that is not the most likely answer is still worth a hint from here on.
WORTH_A_HINT = 0.3

HAZARDS = ("blanket", "pillow", "toy", "cord")

_ONLY_VISIBLE = " Judge only what is visible in the image; darkness and infrared noise are no evidence of safety."

QUESTIONS: dict[str, dict[str, Any]] = {
    "view_ok": {
        "type": "noul",
        "instructions": "Does the image show a baby's sleeping place clearly enough to judge how a child in it is lying?",
        "criteria": {
            "true": "A bed or cot is in view, and bright and sharp enough to judge",
            "false": "Too dark, blurred or blocked, or no bed in view",
        },
    },
    "presence": {
        "type": "choice",
        "instructions": "Who is in the area of the bed?" + _ONLY_VISIBLE,
        "criteria": {
            "in_bed": "A child is in the bed, also if it is covered so that only its shape shows",
            "not_visible": "No child and no shape of a child is in the bed",
            "caregiver_present": "An adult is bending over the bed, or holding or touching the child",
        },
    },
    "position": {
        "type": "choice",
        "instructions": "How is the child lying or sitting?" + _ONLY_VISIBLE,
        "criteria": {
            "supine": "On its back, the front of the body up",
            "prone": "On its stomach, the back of the body or the back of the head up",
            "side": "On its side",
            "sitting": "Sitting",
            "standing": "Standing, for example at the rails",
            "unknown": "No child, or its position cannot be made out",
        },
    },
    "face_visible": {
        "type": "noul",
        "instructions": "Are the child's nose and mouth visible and uncovered?" + _ONLY_VISIBLE,
        "criteria": {
            "true": "Nose and mouth can be seen and nothing covers them",
            "false": "Covered, pressed into bedding, turned away, or not visible",
        },
    },
    "airway_risk": {
        "type": "choice",
        "instructions": "Is something covering the child's nose or mouth?" + _ONLY_VISIBLE,
        "criteria": {
            "none": "Nose and mouth are clearly free, or there is no child",
            "possible": "Something is close to the face, or it cannot be ruled out",
            "likely": "A blanket, toy, pillow or the mattress covers nose or mouth, or the head is under bedding",
        },
    },
    "state": {
        "type": "choice",
        "instructions": "What is the child doing?" + _ONLY_VISIBLE,
        "criteria": {
            "asleep": "Lying still with closed eyes",
            "awake_calm": "Awake and calm",
            "awake_restless": "Awake and moving a lot",
            "crying": "Crying",
            "unknown": "No child, or it cannot be made out",
        },
    },
    "blanket": {"type": "noul", "instructions": "Is a loose blanket or cloth in the bed? A sleeping bag that is worn does not count."},
    "pillow": {"type": "noul", "instructions": "Is a pillow, cushion or padded bumper in the bed?"},
    "toy": {"type": "noul", "instructions": "Is a soft toy or another loose object in the bed?"},
    "cord": {"type": "noul", "instructions": "Is a cord, cable, chain or ribbon within the child's reach?"},
}


def build_request(image: bytes, content_type: str, context: str, model: str = DECISION_MODEL) -> dict[str, Any]:
    """The body of one request: one still image and the questions about it."""
    picture = f"data:{content_type};base64,{base64.b64encode(image).decode('ascii')}"
    return {
        "model": model,
        "state": [
            f"One still image from a camera above a baby's sleeping place. {context}",
            {"type": "image_url", "image_url": {"url": picture}},
        ],
        "questions": QUESTIONS,
        # Only providers that neither keep the picture nor train with it.
        "provider": {"data_collection": "deny"},
    }


def _probability(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value) if 0 <= value <= 1 else None


def _yes(answers: dict[str, Any], key: str) -> float | None:
    """The probability that a yes/no question is answered with yes."""
    answer = answers.get(key)
    if not isinstance(answer, dict) or answer.get("type") != "noul":
        return None
    return _probability(answer.get("noul"))


def _odds(answers: dict[str, Any], key: str, options: tuple[str, ...]) -> dict[str, float] | None:
    """The probability of every option of a choice; None unless all of them are there."""
    answer = answers.get(key)
    if not isinstance(answer, dict) or answer.get("type") != "choice":
        return None
    given = answer.get("probabilities")
    if not isinstance(given, dict):
        return None
    odds = {option: value for option in options if (value := _probability(given.get(option))) is not None}
    # Probabilities that do not add up were not meant the way they are read here.
    return odds if len(odds) == len(options) and abs(sum(odds.values()) - 1) <= 0.05 else None


def _best(odds: dict[str, float]) -> str:
    return max(odds, key=lambda option: odds[option])


def read_decisions(body: Any, language: str, profile: AgeProfile) -> dict[str, Any] | None:
    """Turn the answer into the fields of ai_schema.STRUCTURE; None if it is unusable."""
    answers = body.get("answers") if isinstance(body, dict) else None
    if not isinstance(answers, dict):
        return None
    view, face = _yes(answers, "view_ok"), _yes(answers, "face_visible")
    presence = _odds(answers, "presence", PRESENCE)
    position = _odds(answers, "position", POSITION)
    airway = _odds(answers, "airway_risk", AIRWAY)
    state = _odds(answers, "state", CHILD)
    objects = {name: _yes(answers, name) for name in HAZARDS}
    if (
        view is None or face is None or presence is None or position is None or airway is None or state is None
        or any(value is None for value in objects.values())
    ):
        return None

    covered = airway["likely"]
    # The one position that ai_policy.py warns about at this age.
    risky = "prone" if prone_alert_applies(profile) else "standing"
    danger = max(covered, position[risky])
    # The policy knows one confidence. Next to a certain danger a mere suspicion would borrow it.
    threshold = LIKELY if danger >= LIKELY else WORTH_A_HINT
    where = risky if position[risky] >= threshold else _best(position)
    if where == risky and position[risky] < threshold:
        where = "unknown"  # the likeliest of many, but not likely enough to be named
    if covered >= threshold:
        risk = "likely"
    else:
        risk = "possible" if covered + airway["possible"] >= LIKELY else "none"
    view_ok, face_visible = view >= LIKELY, face >= LIKELY
    present = _best(presence)
    in_bed = present == "in_bed"

    findings: list[str] = []
    verdict = "ok"
    if not view_ok:
        findings.append(text(language, "decision_view"))
        verdict = "attention"
    if in_bed and risk != "none":
        findings.append(text(language, f"decision_airway_{risk}"))
        verdict = "critical" if covered >= LIKELY else "attention"
    elif in_bed and not face_visible:
        findings.append(text(language, "decision_face"))
        verdict = "attention"
    if in_bed and where == risky:
        findings.append(text(language, f"decision_{risky}"))
        if verdict != "critical":
            verdict = "warning" if position[risky] >= LIKELY else "attention"
    elif in_bed and where == "unknown":
        findings.append(text(language, "decision_position"))
        verdict = "attention" if verdict == "ok" else verdict
    names = [text(language, f"decision_{name}") for name, value in objects.items() if value is not None and value >= LIKELY]
    if names:
        findings.append(text(language, "decision_objects", names=", ".join(names)))
        verdict = "attention" if verdict == "ok" else verdict
    if not findings:
        findings.append(text(language, "decision_clear" if in_bed else f"decision_{present}"))

    # With a danger: how sure that is. Without: how sure it is that there is none, seen clearly.
    confidence = danger if in_bed and danger >= threshold else min(1 - danger, view, presence[present])
    return {
        "presence": present,
        "position": where,
        "face_visible": face_visible,
        "airway_risk": risk,
        "state": _best(state),
        "hazards": names,
        "view_ok": view_ok,
        "assessment": verdict,
        "confidence": round(confidence, 3),
        "hazard_confidence": max((value for value in objects.values() if value is not None), default=None),
        "airway_confidence": covered,
        "reason": " ".join(findings),
    }
