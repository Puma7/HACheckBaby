"""Probabilities become findings; anything unclear never becomes "nothing found"."""

from __future__ import annotations

import base64
from typing import Any

import pytest

from custom_components.checkbaby.ai_policy import evaluate_assessment
from custom_components.checkbaby.ai_schema import AIRWAY, CHILD, POSITION, PRESENCE, parse_assessment
from custom_components.checkbaby.decisions import HAZARDS, QUESTIONS, build_request, read_decisions
from custom_components.checkbaby.profiles import AgeProfile

OPTIONS = {"presence": PRESENCE, "position": POSITION, "airway_risk": AIRWAY, "state": CHILD}


def odds(key: str, **given: float) -> dict[str, Any]:
    """A choice; what is left over goes to the options that were not named."""
    rest = [option for option in OPTIONS[key] if option not in given]
    left = (1 - sum(given.values())) / len(rest) if rest else 0
    probabilities = {**dict.fromkeys(rest, left), **given}
    return {"type": "choice", "choice": max(probabilities, key=lambda k: probabilities[k]), "probabilities": probabilities}


def yes(value: Any) -> dict[str, Any]:
    return {"type": "noul", "noul": value}


def answer(**changes: Any) -> dict[str, Any]:
    """A child on its back with a free face, seen clearly."""
    answers: dict[str, Any] = {
        "view_ok": yes(0.97), "face_visible": yes(0.95),
        "presence": odds("presence", in_bed=0.98), "position": odds("position", supine=0.95),
        "airway_risk": odds("airway_risk", none=0.96), "state": odds("state", asleep=0.9),
        **{name: yes(0.02) for name in HAZARDS},
    }
    return {"answers": {**answers, **changes}}


def read(body: Any, language: str = "en", profile: AgeProfile = AgeProfile.NEWBORN) -> dict[str, Any]:
    result = read_decisions(body, language, profile)
    assert result is not None
    return result


def alerts(body: Any, profile: AgeProfile = AgeProfile.NEWBORN) -> dict[str, str]:
    """What the guard rails make of a first look."""
    assessment = parse_assessment(read(body, profile=profile), 100.0)
    assert assessment is not None
    return {item.kind.value: item.level.name.lower() for item in evaluate_assessment(assessment, None, profile)}


def test_the_request_holds_the_picture_and_every_question() -> None:
    request = build_request(b"\xff\xd8picture", "image/jpeg", "Context: newborn.")
    text, picture = request["state"]
    assert text.endswith("Context: newborn.")
    url = picture["image_url"]["url"]
    assert base64.b64decode(url.removeprefix("data:image/jpeg;base64,")) == b"\xff\xd8picture"
    assert request["model"] == "google/gemini-decision-2"
    assert request["provider"] == {"data_collection": "deny"}
    for key, options in OPTIONS.items():
        assert tuple(request["questions"][key]["criteria"]) == options
    assert all(question["instructions"] for question in QUESTIONS.values())


def test_a_child_on_its_back_is_fine() -> None:
    result = read(answer(), "de")
    assert (result["assessment"], result["position"], result["airway_risk"]) == ("ok", "supine", "none")
    assert result["reason"] == "Das Gesicht ist frei und nichts fällt auf."
    assert result["confidence"] == pytest.approx(0.97, abs=0.02)
    assert alerts(answer()) == {}


def test_a_covered_face_warns() -> None:
    body = answer(airway_risk=odds("airway_risk", likely=0.8), face_visible=yes(0.1))
    result = read(body)
    assert (result["assessment"], result["confidence"]) == ("critical", 0.8)
    assert result["reason"] == "Something seems to cover the nose or mouth."
    assert alerts(body) == {"airway_risk": "warning"}


def test_a_suspicion_is_a_hint_even_if_another_answer_is_more_likely() -> None:
    body = answer(airway_risk=odds("airway_risk", none=0.6, likely=0.35))
    assert read(body)["assessment"] == "attention"
    assert alerts(body) == {"airway_risk": "info"}
    body = answer(position=odds("position", supine=0.55, prone=0.35))
    assert read(body)["reason"] == "The child seems to be lying on its stomach."
    assert alerts(body) == {"prone_position": "info"}


def test_a_suspicion_does_not_borrow_the_certainty_of_another_danger() -> None:
    body = answer(airway_risk=odds("airway_risk", likely=0.9), position=odds("position", supine=0.6, prone=0.35))
    assert alerts(body) == {"airway_risk": "warning"}


@pytest.mark.parametrize(("covered", "said"), [(0.9, "Something seems to cover the nose or mouth."), (0.02, "")])
def test_a_position_that_only_leads_a_crowded_field_is_unknown(covered: float, said: str) -> None:
    lying = odds("position", prone=0.35, supine=0.3, side=0.2) if covered > 0.5 else odds("position", prone=0.25, supine=0.2, side=0.2)
    body = answer(airway_risk=odds("airway_risk", likely=covered, none=0.98 - covered), position=lying)
    assert read(body)["position"] == "unknown"
    assert read(body)["reason"] == f"{said} How the child lies cannot be made out.".strip()
    assert read(body)["assessment"] == ("critical" if said else "attention")
    assert alerts(body) == ({"airway_risk": "warning"} if said else {})


def test_a_toddler_that_stands_is_said() -> None:
    body = answer(position=odds("position", standing=0.95))
    result = read(body, profile=AgeProfile.TODDLER)
    assert (result["assessment"], result["confidence"]) == ("warning", 0.95)
    assert result["reason"] == "The child seems to be standing."
    assert alerts(body, AgeProfile.TODDLER) == {"standing": "warning"}
    unsure = answer(position=odds("position", standing=0.35, sitting=0.6))
    assert alerts(unsure, AgeProfile.TODDLER) == {"standing": "info"}


def test_a_standing_toddler_that_looks_away_is_no_covered_airway() -> None:
    """The verdict is about the position; the airway question was answered with "none"."""
    body = answer(position=odds("position", standing=0.95), face_visible=yes(0.1))
    first = parse_assessment(read(body, profile=AgeProfile.TODDLER), 100.0)
    again = parse_assessment(read(body, profile=AgeProfile.TODDLER), 130.0)
    assert first is not None and again is not None
    found = {item.kind.value: item.level.name for item in evaluate_assessment(again, first, AgeProfile.TODDLER)}
    assert found == {"standing": "WARNING", "airway_risk": "INFO"}


def test_lying_on_the_stomach_depends_on_the_age() -> None:
    body = answer(position=odds("position", prone=0.9))
    assert read(body)["assessment"] == "warning"
    assert alerts(body) == {"prone_position": "warning"}
    assert read(body, profile=AgeProfile.TODDLER)["assessment"] == "ok"
    assert alerts(body, AgeProfile.TODDLER) == {}
    # Both at once: the worse one decides the verdict, both are said.
    both = read(answer(position=odds("position", prone=0.9), airway_risk=odds("airway_risk", likely=0.7)))
    assert both["assessment"] == "critical"
    assert both["reason"].count(".") == 2


def test_what_may_be_covered_or_cannot_be_seen_is_said() -> None:
    assert read(answer(airway_risk=odds("airway_risk", none=0.4, possible=0.5)))["airway_risk"] == "possible"
    turned = answer(face_visible=yes(0.2))
    assert (read(turned)["assessment"], read(turned)["reason"]) == ("attention", "The face cannot be seen.")
    assert alerts(turned) == {"airway_risk": "info"}


def test_loose_things_keep_their_own_certainty() -> None:
    body = answer(blanket=yes(0.9), toy=yes(0.7))
    result = read(body, "de")
    assert result["hazards"] == ["lose Decke", "Kuscheltier oder loser Gegenstand"]
    assert result["reason"] == "Im Bett: lose Decke, Kuscheltier oder loser Gegenstand."
    assert alerts(body) == {"hazard": "warning"}
    # A mere suspicion of something else does not turn the blanket into a mere suspicion.
    body = answer(blanket=yes(0.9), position=odds("position", supine=0.6, prone=0.35))
    assert alerts(body) == {"prone_position": "info", "hazard": "warning"}
    assert read(body)["assessment"] == "attention"


def test_a_blocked_view_is_no_reassurance() -> None:
    body = answer(view_ok=yes(0.2))
    assert read(body)["assessment"] == "attention"
    assert alerts(body) == {"camera_view": "info"}


@pytest.mark.parametrize(
    ("who", "said"), [("not_visible", "No child can be seen in the bed."), ("caregiver_present", "Someone is with the child.")]
)
def test_nobody_in_bed(who: str, said: str) -> None:
    body = answer(presence=odds("presence", **{who: 0.9}), position=odds("position", unknown=0.9), face_visible=yes(0.1))
    assert (read(body)["assessment"], read(body)["reason"]) == ("ok", said)
    assert alerts(body) == {}


@pytest.mark.parametrize("key", list(QUESTIONS))
@pytest.mark.parametrize(
    "broken",
    [None, "text", {"type": "refusal"}, yes(1.2), yes(-0.1), yes(True), yes("0.5"), yes(float("nan")),
     {"type": "choice", "choice": "none"}, {"type": "choice", "probabilities": {"none": 1.0}}, {"type": "score", "score": 0}],
)
def test_one_unusable_answer_makes_all_of_it_unusable(key: str, broken: Any) -> None:
    assert read_decisions(answer(**{key: broken}), "en", AgeProfile.NEWBORN) is None


def test_probabilities_have_to_add_up() -> None:
    airway = {"type": "choice", "choice": "none", "probabilities": {"none": 0.3, "possible": 0.1, "likely": 0.1}}
    assert read_decisions(answer(airway_risk=airway), "en", AgeProfile.NEWBORN) is None


@pytest.mark.parametrize("body", [None, [], {}, {"answers": None}, {"answers": {}}, {"error": {"code": 401}}])
def test_no_answer_at_all(body: Any) -> None:
    assert read_decisions(body, "en", AgeProfile.NEWBORN) is None
