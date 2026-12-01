"""The domain's answer becomes the contract's `FinalAnswer` (§5.2)."""

from experience_api.chat.adapters.http.mapping import to_final_answer
from experience_api.chat.adapters.http.schemas import wire
from experience_api.chat.domain import (
    Answer,
    Citation,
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
    TurnIds,
)
from tests.support.examples import ANSWERED

IDS = TurnIds(
    session_id="68a3872f-3f0d-4cf6-99a3-a350132a0080",
    message_id="1ab38d6c-6fdb-4849-8ea1-da5e80a8687c",
    assistant_message_id="8d2f4b61-93c7-4e0a-b1f5-2a7c9e3d6f10",
    trace_id="3c67dc05-6ba2-4ab4-bb7c-377e16a5ab5b",
)


def test_the_contract_example() -> None:
    answer = Answer(
        outcome=Outcome(status="answered", cause=None),
        content=(
            TextBlock(
                text="Tomorrow in Nashik expect light rain after 3 pm.",
                citations=(Citation(source_id="src_1", start=0, end=48),),
            ),
        ),
        sources=(Source(id="src_1", name="IMD", url="https://mausam.imd.gov.in/"),),
    )

    assert wire(to_final_answer(IDS, answer)) == ANSWERED


def test_a_refusal_has_no_citations_and_a_source_may_have_no_url() -> None:
    answer = Answer(
        outcome=Outcome(status="partially_answered", cause="out_of_scope"),
        content=(TextBlock("Sow in June."), RefusalBlock("I can't price seed.")),
        sources=(Source(id="s", name="KVK"),),
    )

    body = wire(to_final_answer(IDS, answer))

    assert body["outcome"] == {"status": "partially_answered", "cause": "out_of_scope"}
    assert body["content"] == [
        {"type": "text", "text": "Sow in June.", "citations": []},
        {"type": "refusal", "text": "I can't price seed."},
    ]
    assert body["sources"] == [{"id": "s", "name": "KVK"}]
    assert "error" not in body


def test_an_unavailable_turn_carries_its_error() -> None:
    answer = Answer(
        outcome=Outcome(status="unavailable", cause="provider_unavailable"),
        content=(),
        sources=(),
        error=TurnError(
            code="provider_unavailable",
            message="A service this turn needed could not be reached.",
            retryable=True,
            retry_after_seconds=5,
        ),
    )

    assert wire(to_final_answer(IDS, answer))["error"] == {
        "code": "provider_unavailable",
        "message": "A service this turn needed could not be reached.",
        "retryable": True,
        "retryAfterSeconds": 5,
    }


def test_a_form_goes_out_in_camel_case_with_optional_rules_left_out() -> None:
    answer = Answer(
        outcome=Outcome(status="requires_input", cause=None),
        content=(
            FormBlock(
                form_id="f-1",
                context={
                    "scheme": "PMFBY",
                    "category": "Grievance",
                    "action": "support",
                },
                fields=(
                    FormField(
                        name="applicantPhone",
                        label="Phone",
                        kind="text",
                        required=True,
                        min_length=10,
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
                actions=(),
            ),
        ),
        sources=(),
    )

    body = wire(to_final_answer(IDS, answer))

    assert body["content"] == [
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
                    "minLength": 10,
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
            # Always sent, so the client never checks for the key.
            "actions": [],
        }
    ]


def test_a_forms_buttons_go_out_with_it() -> None:
    answer = Answer(
        outcome=Outcome(status="requires_input", cause=None),
        content=(
            FormBlock(
                form_id="f-2",
                context={},
                fields=(),
                actions=(FormActionOffer(name="resend_init", label="Resend OTP"),),
            ),
        ),
        sources=(),
    )

    (form,) = wire(to_final_answer(IDS, answer))["content"]

    assert form["actions"] == [{"name": "resend_init", "label": "Resend OTP"}]


def test_a_form_error_goes_out_in_camel_case() -> None:
    answer = Answer(
        outcome=Outcome(status="requires_input", cause="invalid_input"),
        content=(
            FormErrorBlock(
                form_id="f-1",
                context={"scheme": "PMFBY"},
                submission_id="9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
                fields=(FieldError(name="applicantPhone", label="Phone", error="Bad"),),
            ),
        ),
        sources=(),
    )

    body = wire(to_final_answer(IDS, answer))

    assert body["content"] == [
        {
            "type": "form_error",
            "formId": "f-1",
            "context": {"scheme": "PMFBY"},
            "submissionId": "9e8d7c6b-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
            "fields": [{"name": "applicantPhone", "label": "Phone", "error": "Bad"}],
        }
    ]


def test_a_form_error_with_no_fields_keeps_the_empty_list() -> None:
    # The client reads an empty list as "the office could not take it"; a
    # missing key would be a different, broken answer.
    answer = Answer(
        outcome=Outcome(status="unavailable", cause="provider_unavailable"),
        content=(
            FormErrorBlock(form_id="f-1", context={}, submission_id="s-1", fields=()),
        ),
        sources=(),
        error=TurnError(code="provider_unavailable", message="m", retryable=True),
    )

    body = wire(to_final_answer(IDS, answer))

    assert body["content"][0]["fields"] == []
