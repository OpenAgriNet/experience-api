"""DSS frames become chat's DSS events (contract §7.1).

Reading is lenient: the DSS may add fields, events and content types in any
`/v1` release, and none of them may break a turn.
"""

import json
import logging

import pytest

from experience_api.chat.adapters.dss.mapping import DssProtocolError, to_dss_events
from experience_api.chat.domain import (
    Answer,
    Citation,
    DssDelta,
    DssEvent,
    DssFinished,
    DssStarted,
    FieldError,
    FormActionOffer,
    FormBlock,
    FormErrorBlock,
    FormField,
    FormOption,
    Outcome,
    RefusalBlock,
    Source,
    TextBlock,
    TurnError,
)
from tests.support import dss_streams
from tests.support.dss_streams import CONTEXT, frame


def _events(raw: bytes) -> list[DssEvent]:
    events: list[DssEvent] = []
    for chunk in raw.decode().split("\n\n"):
        if not chunk:
            continue
        name, data = (line.split(": ", 1)[1] for line in chunk.split("\n"))
        events += to_dss_events(name, data)
    return events


def test_a_real_dss_stream() -> None:
    assert _events(dss_streams.NO_MATCH) == [
        DssStarted(
            assistant_message_id="cc8a0af4525a4a43890f12b91baeeb9c",
            trace_id="3c67dc05-6ba2-4ab4-bb7c-377e16a5ab5b",
        ),
        DssFinished(
            Answer(
                outcome=Outcome(status="no_match", cause=None),
                content=(
                    TextBlock(
                        "I could not find a way to help with that. I can assist "
                        "with agriculture and livestock questions."
                    ),
                ),
                sources=(),
            )
        ),
    ]


def test_deltas_citations_refusals_and_sources() -> None:
    events = _events(dss_streams.ANSWERED)

    # claim.completed adds nothing: the terminal frame carries every block.
    assert events[1:3] == [DssDelta("Light rain "), DssDelta("after 3 pm.")]
    assert events[3] == DssFinished(
        Answer(
            outcome=Outcome(status="partially_answered", cause="out_of_scope"),
            content=(
                TextBlock(
                    "Light rain after 3 pm.",
                    citations=(Citation(source_id="src_1", start=0, end=22),),
                ),
                RefusalBlock("I cannot give seed prices."),
            ),
            sources=(Source(id="src_1", name="IMD", url="https://mausam.imd.gov.in/"),),
        )
    )
    assert len(events) == 4


def test_a_failed_turn_is_an_answer_with_an_error() -> None:
    finished = _events(dss_streams.FAILED)[-1]

    assert isinstance(finished, DssFinished)
    assert finished.answer.outcome == Outcome("unavailable", "provider_unavailable")
    assert finished.answer.content == (TextBlock("The weather service is down."),)
    assert finished.answer.error == TurnError(
        code="provider_unavailable",
        message="A service this turn needed could not be reached.",
        retryable=True,
        retry_after_seconds=30,
    )


def test_unknown_fields_are_ignored() -> None:
    raw = frame("turn.created", 1, {"content": [], "sources": [], "mood": "sunny"})
    data = json.loads(raw.decode().split("data: ", 1)[1])
    data["context"]["region"] = "west"

    assert to_dss_events("turn.created", json.dumps(data)) == [
        DssStarted(
            assistant_message_id=CONTEXT["resMessageId"], trace_id=CONTEXT["traceId"]
        )
    ]


def test_an_unknown_event_is_skipped_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.WARNING):
        assert to_dss_events("turn.thinking", "{}") == []

    assert "turn.thinking" in caplog.text


def test_an_unknown_content_type_is_skipped() -> None:
    raw = frame(
        "turn.completed",
        2,
        {
            "outcome": {"status": "answered", "confidence": 90, "cause": None},
            "content": [{"type": "chart", "spec": {}}, {"type": "text", "text": "Hi."}],
            "sources": [],
        },
    )
    (finished,) = _events(raw)

    assert isinstance(finished, DssFinished)
    assert finished.answer.content == (TextBlock("Hi."),)


def test_a_form_comes_through_whole() -> None:
    raw = frame(
        "turn.completed",
        2,
        {
            "outcome": {"status": "requires_input", "cause": None},
            "content": [
                {"type": "text", "text": "Please fill in this form."},
                {
                    "type": "form",
                    "formId": "f-1",
                    "context": {
                        "scheme": "PMFBY",
                        "category": "Grievance",
                        "action": "support",
                    },
                    "fields": [
                        {
                            "name": "applicantPhone",
                            "label": "Phone",
                            "kind": "text",
                            "required": True,
                            "pattern": "^[0-9]{10}$",
                            "minLength": 10,
                            "maxLength": 10,
                        },
                        {
                            "name": "season",
                            "label": "Season",
                            "kind": "select",
                            "required": False,
                            "options": [{"value": "Kharif", "label": "Kharif"}],
                        },
                        {
                            "name": "case.filedOn",
                            "label": "Case filed on",
                            "kind": "date",
                            "required": True,
                            "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
                        },
                    ],
                    "actions": [{"name": "resend_init", "label": "Resend OTP"}],
                },
            ],
            "sources": [],
        },
    )
    (finished,) = _events(raw)

    assert isinstance(finished, DssFinished)
    assert finished.answer.content == (
        TextBlock("Please fill in this form."),
        FormBlock(
            form_id="f-1",
            context={"scheme": "PMFBY", "category": "Grievance", "action": "support"},
            fields=(
                FormField(
                    name="applicantPhone",
                    label="Phone",
                    kind="text",
                    required=True,
                    pattern="^[0-9]{10}$",
                    min_length=10,
                    max_length=10,
                ),
                FormField(
                    name="season",
                    label="Season",
                    kind="select",
                    required=False,
                    options=(FormOption(value="Kharif", label="Kharif"),),
                ),
                FormField(
                    name="case.filedOn",
                    label="Case filed on",
                    kind="date",
                    required=True,
                    pattern="^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
                ),
            ),
            actions=(FormActionOffer(name="resend_init", label="Resend OTP"),),
        ),
    )


def test_a_form_the_dss_sends_without_buttons_has_none() -> None:
    form = {"type": "form", "formId": "f-1", "context": {}, "fields": []}
    raw = frame(
        "turn.completed",
        2,
        {"outcome": {"status": "requires_input"}, "content": [form], "sources": []},
    )
    (finished,) = _events(raw)

    assert isinstance(finished, DssFinished)
    (block,) = finished.answer.content
    assert isinstance(block, FormBlock)
    assert block.actions == ()


def test_a_form_without_its_id_is_a_protocol_error() -> None:
    raw = frame(
        "turn.completed",
        2,
        {
            "outcome": {"status": "requires_input", "cause": None},
            "content": [{"type": "form", "context": {}, "fields": []}],
            "sources": [],
        },
    )
    data = raw.decode().split("data: ", 1)[1].strip()

    with pytest.raises(DssProtocolError, match="form"):
        to_dss_events("turn.completed", data)


def test_a_malformed_frame_names_the_problem_but_not_the_text() -> None:
    # The DSS's text can echo the user's words; it must not reach a log line
    # through an exception message.
    secret = "my farm is at Survey No. 42"
    raw = frame(
        "turn.completed",
        2,
        {
            "outcome": {"status": "answered", "cause": None},
            "content": [{"type": "text", "text": secret}],
            "sources": [{"id": "s", "url": secret}],
        },
    )
    data = raw.decode().split("data: ", 1)[1].strip()

    with pytest.raises(DssProtocolError) as caught:
        to_dss_events("turn.completed", data)

    assert "turn.completed" in str(caught.value)
    assert "name" in str(caught.value)
    assert secret not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.mark.parametrize(
    "data",
    ["not json", "[]", '{"context": {}, "message": {}}'],
    ids=["not json", "not an object", "missing ids"],
)
def test_any_malformed_frame_is_a_protocol_error(data: str) -> None:
    with pytest.raises(DssProtocolError):
        to_dss_events("turn.created", data)


def test_a_terminal_frame_without_an_outcome_is_a_protocol_error() -> None:
    raw = frame("turn.completed", 2, {"content": [], "sources": []})
    data = raw.decode().split("data: ", 1)[1].strip()

    with pytest.raises(DssProtocolError, match="outcome"):
        to_dss_events("turn.completed", data)


_CONTEXT = {"scheme": "PMFBY", "category": "Grievance", "action": "support"}


def _form_error(fields: list[dict[str, str]], **overrides: object) -> dict:
    return {
        "type": "form_error",
        "formId": "f-1",
        "context": _CONTEXT,
        "submissionId": "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
        "fields": fields,
    } | overrides


def test_a_form_error_comes_through_whole() -> None:
    raw = frame(
        "turn.completed",
        2,
        {
            "outcome": {"status": "requires_input", "cause": "invalid_input"},
            "content": [
                {"type": "text", "text": "Please check the phone number."},
                _form_error(
                    [
                        {
                            "name": "applicantPhone",
                            "label": "Phone",
                            "error": "Enter a 10-digit phone number",
                        }
                    ]
                ),
            ],
            "sources": [],
        },
    )
    (finished,) = _events(raw)

    assert isinstance(finished, DssFinished)
    assert finished.answer.content == (
        TextBlock("Please check the phone number."),
        FormErrorBlock(
            form_id="f-1",
            context=_CONTEXT,
            submission_id="9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
            fields=(
                FieldError(
                    name="applicantPhone",
                    label="Phone",
                    error="Enter a 10-digit phone number",
                ),
            ),
        ),
    )


def test_a_form_the_office_could_not_take_comes_back_with_no_fields() -> None:
    raw = frame(
        "turn.failed",
        2,
        {
            "outcome": {"status": "unavailable", "cause": "provider_rejected"},
            "content": [
                {"type": "text", "text": "Not filed. Please try again later."},
                _form_error([]),
            ],
            "sources": [],
            "error": {
                "code": "provider_rejected",
                "message": "The desk refused the filing",
                "retryable": False,
            },
        },
    )
    (finished,) = _events(raw)

    assert isinstance(finished, DssFinished)
    form_error = finished.answer.content[1]
    assert isinstance(form_error, FormErrorBlock)
    assert form_error.fields == ()
    assert finished.answer.error is not None
    assert finished.answer.error.retryable is False


@pytest.mark.parametrize("missing", ["formId", "context", "submissionId"])
def test_a_form_error_without_its_ids_is_a_protocol_error(missing: str) -> None:
    item = {k: v for k, v in _form_error([]).items() if k != missing}
    raw = frame(
        "turn.completed",
        2,
        {
            "outcome": {"status": "requires_input", "cause": "invalid_input"},
            "content": [item],
            "sources": [],
        },
    )
    data = raw.decode().split("data: ", 1)[1].strip()

    with pytest.raises(DssProtocolError, match="form_error"):
        to_dss_events("turn.completed", data)


@pytest.mark.parametrize(
    ("item", "match"),
    [
        (
            {
                "type": "form",
                "formId": "f-1",
                "context": _CONTEXT,
                "fields": [{"name": "a", "label": "A", "error": "Bad"}],
            },
            "form item",
        ),
        (
            _form_error([{"name": "a", "label": "A", "kind": "text"}]),
            "form_error item",
        ),
    ],
    ids=["a form field with no kind", "a form_error field with no error"],
)
def test_a_field_in_the_wrong_shape_is_a_protocol_error(item: dict, match: str) -> None:
    raw = frame(
        "turn.completed",
        2,
        {
            "outcome": {"status": "requires_input", "cause": None},
            "content": [item],
            "sources": [],
        },
    )
    data = raw.decode().split("data: ", 1)[1].strip()

    with pytest.raises(DssProtocolError, match=match):
        to_dss_events("turn.completed", data)
