"""The decision model in Home Assistant: key, consent, order, and nothing sent in privacy mode."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.camera import Image
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.checkbaby.const import CONF_AI_CONSENT, CONF_AI_ENTITIES, CONF_DECISION_KEY
from custom_components.checkbaby.decisions import DECISIONS_URL, KEY_URL
from custom_components.checkbaby.diagnostics import async_get_config_entry_diagnostics
from custom_components.checkbaby.openrouter import async_key_refused

from .conftest import entity_id, make_entry, notices, setup
from .core.test_decisions import answer, odds
from .test_actions import AI_OPTIONS, ENTITY_PLACE, FakeAI

KEY = "sk-or-secret"
ONLY_KEY = {**AI_OPTIONS, CONF_AI_ENTITIES: [], CONF_DECISION_KEY: f" {KEY} "}


@pytest.fixture(autouse=True)
def picture() -> Generator[Any]:
    """The camera delivers a picture; the browser's version of it is not needed."""
    with patch(
        "homeassistant.components.camera.async_get_image", return_value=Image("image/jpeg", b"jpeg")
    ) as mock:
        yield mock


async def _press(hass: HomeAssistant, entry: MockConfigEntry) -> str:
    """Press "AI check now" and read the result."""
    button = entity_id(hass, entry, "button", "assess_now")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    return notices(hass)["ai_check"]


async def test_a_key_is_all_it_takes(
    hass: HomeAssistant, pushes: Any, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(DECISIONS_URL, json=answer(airway_risk=odds("airway_risk", likely=0.8)))
    entry = make_entry(place=ENTITY_PLACE, options=ONLY_KEY)
    await setup(hass, entry)
    assert await _press(hass, entry) == "Possible danger (80 % sure). Something seems to cover the nose or mouth."
    method, url, body, headers = aioclient_mock.mock_calls[0]
    assert (method, str(url), headers["Authorization"]) == ("POST", DECISIONS_URL, f"Bearer {KEY}")
    assert body["state"][1]["image_url"]["url"] == "data:image/jpeg;base64,anBlZw=="
    # Nothing about who the child is.
    assert "Testkind" not in body["state"][0]
    assert KEY not in str(await async_get_config_entry_diagnostics(hass, entry))


@pytest.mark.parametrize(
    ("reply", "said"),
    [
        ({"status": 401}, "OpenRouter does not accept the key."),
        ({"status": 402}, "the credit at OpenRouter is used up."),
        ({"status": 403}, "OpenRouter refused the request."),
        ({"status": 503}, "google/gemini-decision-2: HTTP 503"),
        ({"json": answer(face_visible={"type": "refusal"})}, "google/gemini-decision-2: unusable answer"),
        ({"exc": TimeoutError()}, "google/gemini-decision-2: timeout"),
    ],
)
async def test_no_answer_is_said_and_never_reassures(
    hass: HomeAssistant, pushes: Any, aioclient_mock: AiohttpClientMocker, reply: dict[str, Any], said: str
) -> None:
    aioclient_mock.post(DECISIONS_URL, **reply)
    entry = make_entry(place=ENTITY_PLACE, options=ONLY_KEY)
    await setup(hass, entry)
    message = await _press(hass, entry)
    assert message.startswith("The AI gave no usable answer: ")
    assert said in message


async def test_the_other_models_step_in(
    hass: HomeAssistant, pushes: Any, aioclient_mock: AiohttpClientMocker, picture: Any
) -> None:
    aioclient_mock.post(DECISIONS_URL, status=500)
    ai = FakeAI(hass)
    entry = make_entry(place=ENTITY_PLACE, options={**AI_OPTIONS, CONF_DECISION_KEY: KEY})
    await setup(hass, entry)
    assert (await _press(hass, entry)).startswith("Looks fine")
    assert [call["entity_id"] for call in ai.calls] == ["ai_task.cloud"]
    # Without a picture there is nothing to ask OpenRouter.
    picture.side_effect = RuntimeError("camera")
    asked = aioclient_mock.call_count
    await _press(hass, entry)
    assert (aioclient_mock.call_count, len(ai.calls)) == (asked, 2)


@pytest.mark.parametrize(("consent", "privacy"), [(False, False), (True, True)])
async def test_no_picture_leaves_without_consent_or_in_privacy_mode(
    hass: HomeAssistant, pushes: Any, aioclient_mock: AiohttpClientMocker, consent: bool, privacy: bool
) -> None:
    entry = make_entry(place=ENTITY_PLACE, options={**ONLY_KEY, CONF_AI_CONSENT: consent})
    await setup(hass, entry)
    await entry.runtime_data.coordinator.async_set_setting("privacy", privacy)
    assert (await _press(hass, entry)).startswith("No AI check: ")
    assert aioclient_mock.call_count == 0


@pytest.mark.parametrize(
    ("key", "reply", "refused"),
    [
        (KEY, {"status": 200}, False),
        (KEY, {"status": 401}, True),
        # The key is right, but its own limit is used up.
        (KEY, {"status": 403}, False),
        # No answer is no verdict: the setup has to work without internet.
        (KEY, {"status": 500}, False),
        (KEY, {"exc": TimeoutError()}, False),
        ("sk-or-\nx", {"status": 200}, True),
    ],
)
async def test_the_key_is_tried_before_it_is_saved(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, key: str, reply: dict[str, Any], refused: bool
) -> None:
    aioclient_mock.get(KEY_URL, **reply)
    assert await async_key_refused(hass, key) is refused


async def test_the_options_explain_a_wrong_key(
    hass: HomeAssistant, pushes: Any, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(KEY_URL, status=401)
    entry = make_entry(place=ENTITY_PLACE)
    await setup(hass, entry)
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    result = await options.async_configure(result["flow_id"], {"next_step_id": "ai"})
    result = await options.async_configure(result["flow_id"], {CONF_DECISION_KEY: KEY})
    assert result["errors"] == {CONF_AI_CONSENT: "ai_consent_required"}
    assert aioclient_mock.call_count == 0
    result = await options.async_configure(result["flow_id"], {CONF_DECISION_KEY: KEY, CONF_AI_CONSENT: True})
    assert result["errors"] == {CONF_DECISION_KEY: "openrouter_key_refused"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(KEY_URL, status=200)
    result = await options.async_configure(result["flow_id"], {CONF_DECISION_KEY: KEY, CONF_AI_CONSENT: True})
    await hass.async_block_till_done()  # saving reloads the entry
    assert entry.options[CONF_DECISION_KEY] == KEY


async def test_a_key_of_spaces_is_no_key(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pushes: Any
) -> None:
    """It used to cost a picture and a check of the hourly budget each time (#212)."""
    entry = make_entry(place=ENTITY_PLACE, options={**ONLY_KEY, CONF_DECISION_KEY: "   "})
    await setup(hass, entry)
    assert (await _press(hass, entry)).startswith("No AI check: no AI is set up.")
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(flow["flow_id"], {"next_step_id": "ai"})
    done = await hass.config_entries.options.async_configure(
        flow["flow_id"], {CONF_DECISION_KEY: "   ", CONF_AI_CONSENT: False}
    )
    assert done["type"] == "create_entry" and CONF_DECISION_KEY not in done["data"]
    await hass.async_block_till_done()


@pytest.mark.parametrize("case", ["privacy", "place", "stop"])
async def test_a_check_that_no_longer_fits_is_no_failure(hass: HomeAssistant, pushes: Any, case: str) -> None:
    entry = make_entry(place=ENTITY_PLACE, options=ONLY_KEY)
    await setup(hass, entry)
    coordinator = entry.runtime_data.coordinator
    coordinator.ai_error = "an error from hours ago"

    async def ask(*_: Any) -> None:
        if case == "privacy":
            await coordinator.async_set_setting("privacy", True)
        elif case == "place":
            coordinator._forget_context()
        else:
            await coordinator.async_stop()

    with patch.object(coordinator, "_async_ask_decisions", ask):
        assert await coordinator.async_assess_and_tell() is None
    said = notices(hass).get("ai_check")
    if case == "stop":
        assert said is None
    else:
        assert said is not None
        assert said.startswith("No AI check: privacy" if case == "privacy" else "The AI check was dropped")
