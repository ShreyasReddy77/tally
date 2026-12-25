import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Any, Self

import pytest
from conftest import png, real_verdict
from fastapi.testclient import TestClient

from tally import storage
from tally.api import app
from tally.receipt import Change, FieldBox, LineItem
from tally.review import changes, doubtful_items
from tally.seed import seed

VISITOR = "a" * 32
BOX = FieldBox(field="line_items", item=0, left=0.25, top=0.5, width=0.5, height=0.125)

pytestmark = pytest.mark.usefixtures("samples")


@pytest.fixture
def client() -> TestClient:
    return new_visitor()


def new_visitor() -> TestClient:
    """A browser with no cookie yet. Over https, else the client would not send the Secure cookie back."""
    return TestClient(app, base_url="https://testserver")


def fields_of(client: TestClient, receipt_id: str = "dev-001") -> dict[str, Any]:
    fields: dict[str, Any] = client.get(f"/api/review/{receipt_id}").json()["fields"]
    return fields


def visitor_of(client: TestClient) -> str:
    visitor = client.cookies["tally_visitor"]
    assert isinstance(visitor, str)
    return visitor


def decide(client: TestClient, decision: str, fields: dict[str, Any]) -> int:
    """The status code of the answer."""
    answer = client.post("/api/review/dev-001/decision", json={"decision": decision, "fields": fields})
    return int(answer.status_code)


def undo(client: TestClient) -> int:
    return int(client.post("/api/review/dev-001/undo").status_code)


def audit_log_of(client: TestClient) -> list[dict[str, Any]]:
    answer = client.get("/api/review/audit")
    assert answer.status_code == 200
    events: list[dict[str, Any]] = answer.json()
    return events


@pytest.mark.parametrize(
    ("receipt_id", "items"),
    [
        ("dev-008", [1, 2]),  # "AMOUNT" and "MIKA KECIL": not in every reading
        ("dev-028", [1]),  # "donnut" in two readings, "donut" in the third
        ("dev-021", []),  # its amounts are doubtful, its items are not
    ],
)
def test_doubtful_items_are_the_ones_the_readers_differ_on(receipt_id: str, items: list[int]) -> None:
    assert doubtful_items(real_verdict(receipt_id)) == items


def test_every_item_is_doubtful_when_none_stands_out() -> None:
    verdict = real_verdict("dev-028")
    same = dict.fromkeys(verdict.readings, verdict.fields)
    failed_sum = verdict.model_copy(update={"readings": same, "doubtful": {"line_items": ["failed sum"]}})

    assert doubtful_items(failed_sum) == [0, 1]


def test_an_item_without_a_price_is_doubtful() -> None:
    verdict = real_verdict("dev-028")
    bread, donut = verdict.fields.line_items
    unpriced = verdict.fields.model_copy(update={"line_items": [bread, donut.model_copy(update={"price": None})]})
    same = dict.fromkeys(verdict.readings, unpriced)

    assert doubtful_items(verdict.model_copy(update={"readings": same, "fields": unpriced})) == [1]


def test_seeding_again_drops_the_old_boxes_and_keeps_reviews(saved_run: Path) -> None:
    sample = storage.load_sample("dev-001")
    assert sample is not None
    read = sample.verdict.fields
    corrected = read.model_copy(update={"total": 25_000})
    for receipt_id in ("dev-000", "dev-001"):
        storage.save_boxes(receipt_id, [BOX])
    assert storage.decide(VISITOR, "dev-001", "approve", corrected, changes(read, corrected))

    seed(["dev-001"], saved_run)

    assert storage.load_boxes("dev-001") == []
    assert storage.load_boxes("dev-000") == [BOX]  # only the receipt that was seeded again
    review = storage.load_reviews(VISITOR)["dev-001"]
    assert (review.decision, review.fields.total) == ("approve", 25_000)
    assert len(storage.list_audit_events(VISITOR)) == 1


def test_review_queue_lists_only_receipts_not_auto_approved(client: TestClient) -> None:
    answer = client.get("/api/review")

    assert answer.status_code == 200
    assert answer.json() == [
        {
            "receipt_id": "dev-001",
            "total": 32_000,
            "doubtful_fields": 2,
            "near_duplicate_of": None,
            "decision": None,
        }
    ]
    assert client.get("/api/review/dev-000").status_code == 404  # auto-approved
    assert client.get("/api/review/dev-999").status_code == 404
    unlisted = {"decision": "reject", "fields": fields_of(client)}
    assert client.post("/api/review/dev-000/decision", json=unlisted).status_code == 404
    assert client.post("/api/review/dev-000/undo").status_code == 404


def test_review_receipt_gives_reasons_and_the_items_the_readers_differ_on(client: TestClient) -> None:
    verdict = real_verdict("dev-008")
    storage.save_sample(storage.Sample(receipt_id="dev-008", verdict=verdict, mismatched_fields=[]), png(8, 8))

    answer = client.get("/api/review/dev-008")

    assert answer.status_code == 200
    fields = {
        "line_items": [
            {"name": "TALAM UNGU", "quantity": 3, "price": 19_500},
            {"name": "AMOUNT", "quantity": None, "price": -7_800},
            {"name": "MIKA KECIL", "quantity": 1, "price": 0},
        ],
        "subtotal": 11_700,
        "tax": None,
        "service_charge": None,
        "discount": None,
        "total": 11_700,
    }
    assert answer.json() == {
        "receipt_id": "dev-008",
        "read": fields,
        "fields": fields,
        "doubtful": {"line_items": ["disagreement"], "discount": ["disagreement"]},
        "doubtful_items": [1, 2],
        "boxes": [],
        "near_duplicate_of": None,
        "decision": None,
    }


def test_saved_boxes_reach_the_review_receipt(client: TestClient) -> None:
    storage.save_boxes("dev-001", [BOX])

    assert client.get("/api/review/dev-001").json()["boxes"] == [
        {"field": "line_items", "item": 0, "left": 0.25, "top": 0.5, "width": 0.5, "height": 0.125}
    ]


def test_edited_fields_are_checked_by_the_validation_rules(client: TestClient) -> None:
    def doubts(fields: dict[str, Any]) -> Any:
        answer = client.post("/api/review/check", json=fields)
        assert answer.status_code == 200
        return answer.json()

    fields = fields_of(client)  # one item of 25,000 and a total of 32,000
    failed = {name: ["failed sum"] for name in ("line_items", "tax", "service_charge", "discount", "total")}
    assert doubts(fields) == failed

    assert doubts({**fields, "total": 25_000}) == {}  # total corrected
    fields["line_items"].append({"name": "Roti", "quantity": 1, "price": 7_000})
    assert doubts(fields) == {}  # item added
    fields["line_items"].pop(0)
    assert doubts(fields) == failed  # item removed


def test_one_visitors_review_never_shows_for_another() -> None:
    first, second = new_visitor(), new_visitor()
    queue, receipt = second.get("/api/review").json(), second.get("/api/review/dev-001").json()

    assert decide(first, "approve", {**fields_of(first), "total": 25_000}) == 204

    [mine] = first.get("/api/review").json()
    assert (mine["decision"], mine["total"]) == ("approve", 25_000)
    assert second.get("/api/review").json() == queue
    assert second.get("/api/review/dev-001").json() == receipt
    assert decide(second, "reject", receipt["fields"]) == 204
    assert first.get("/api/review/dev-001").json()["decision"] == "approve"
    assert [event.action for event in storage.list_audit_events(visitor_of(first))] == ["approve"]
    assert [event.action for event in storage.list_audit_events(visitor_of(second))] == ["reject"]
    assert undo(second) == 204
    assert first.get("/api/review/dev-001").json()["decision"] == "approve"


def test_approve_saves_the_edits_and_writes_an_audit_event(client: TestClient) -> None:
    edited = {
        **fields_of(client),
        "line_items": [
            {"name": "Kopi Susu", "quantity": 2, "price": 25_000},
            {"name": "Roti", "quantity": 1, "price": 7_000},
        ],
        "tax": 0,
    }

    before = datetime.now(UTC)
    assert decide(client, "approve", edited) == 204

    receipt = client.get("/api/review/dev-001").json()
    assert (receipt["decision"], receipt["fields"]) == ("approve", edited)
    assert receipt["read"]["line_items"] == [{"name": "Kopi Hitam", "quantity": 2, "price": 25_000}]
    [event] = storage.list_audit_events(visitor_of(client))
    assert (event.receipt_id, event.action) == ("dev-001", "approve")
    assert before <= event.at <= datetime.now(UTC)
    assert event.changes == [
        Change(
            field="line_items",
            old=LineItem(name="Kopi Hitam", quantity=2, price=25_000),
            new=LineItem(name="Kopi Susu", quantity=2, price=25_000),
        ),
        Change(field="line_items", old=None, new=LineItem(name="Roti", quantity=1, price=7_000)),
        Change(field="tax", old=None, new=0),
    ]


def test_an_edited_item_is_paired_with_the_item_of_the_same_name(client: TestClient) -> None:
    sample = storage.Sample(receipt_id="dev-001", verdict=real_verdict("dev-008"), mismatched_fields=[])
    storage.save_sample(sample, png(8, 8))
    fields = fields_of(client)
    talam, _, mika = fields["line_items"]  # the one between them, "AMOUNT", is removed
    fields["line_items"] = [{**talam, "name": "Talam"}, {**mika, "price": 500}]

    assert decide(client, "approve", fields) == 204

    [event] = storage.list_audit_events(visitor_of(client))
    assert [(change.old, change.new) for change in event.changes] == [
        (LineItem(name="MIKA KECIL", quantity=1, price=0), LineItem(name="MIKA KECIL", quantity=1, price=500)),
        (LineItem(name="TALAM UNGU", quantity=3, price=19_500), LineItem(name="Talam", quantity=3, price=19_500)),
        (LineItem(name="AMOUNT", quantity=None, price=-7_800), None),
    ]


def test_a_renamed_item_is_paired_with_the_item_of_the_same_quantity_and_price() -> None:
    read = real_verdict("dev-008").fields
    talam, amount, mika = read.line_items
    renamed = mika.model_copy(update={"name": "MIKA KECIL 1"})

    found = changes(read, read.model_copy(update={"line_items": [talam, renamed]}))

    assert [(change.old, change.new) for change in found] == [(mika, renamed), (amount, None)]


def test_reject_saves_the_edits_and_writes_an_audit_event(client: TestClient) -> None:
    edited: dict[str, Any] = {**fields_of(client), "line_items": [], "total": None}  # a reject needs no total

    assert decide(client, "reject", edited) == 204

    receipt = client.get("/api/review/dev-001").json()
    assert (receipt["decision"], receipt["fields"]) == ("reject", edited)
    [event] = storage.list_audit_events(visitor_of(client))
    assert (event.receipt_id, event.action) == ("dev-001", "reject")
    assert event.changes == [
        Change(field="line_items", old=LineItem(name="Kopi Hitam", quantity=2, price=25_000), new=None),
        Change(field="total", old=32_000, new=None),
    ]


def test_a_decided_receipt_is_not_decided_again(client: TestClient) -> None:
    fields = fields_of(client)
    assert decide(client, "approve", fields) == 204

    assert decide(client, "approve", fields) == 409  # a double click
    assert decide(client, "reject", {**fields, "total": 1}) == 409  # a second tab

    receipt = client.get("/api/review/dev-001").json()
    assert (receipt["decision"], receipt["fields"]) == ("approve", fields)
    assert len(storage.list_audit_events(visitor_of(client))) == 1


def test_of_many_decisions_or_undos_at_the_same_moment_one_is_saved(client: TestClient) -> None:
    body = {"decision": "approve", "fields": fields_of(client)}

    def press(button: str) -> int:
        cookie = {"Cookie": f"tally_visitor={VISITOR}"}
        return int(client.post(f"/api/review/dev-001/{button}", json=body, headers=cookie).status_code)

    with ThreadPoolExecutor(8) as visitors_tabs:
        for button in ("decision", "undo", "decision"):  # the last one updates a row, the first makes it
            assert sorted(visitors_tabs.map(press, [button] * 8)) == [204] + [409] * 7

    assert [event.action for event in storage.list_audit_events(VISITOR)] == ["approve", "undo", "approve"]


def test_undo_puts_the_receipt_back_with_its_edits(client: TestClient) -> None:
    assert undo(client) == 409  # nothing decided yet
    edited = {**fields_of(client), "total": 25_000}
    assert decide(client, "reject", edited) == 204

    assert undo(client) == 204
    assert undo(client) == 409

    receipt = client.get("/api/review/dev-001").json()
    assert (receipt["decision"], receipt["fields"]) == (None, edited)
    assert decide(client, "approve", edited) == 204  # it can be decided again
    events = storage.list_audit_events(visitor_of(client))
    assert [event.action for event in events] == ["approve", "undo", "reject"]  # newest first
    assert events[0].changes == [Change(field="total", old=32_000, new=25_000)]  # against what Tally read

    visitor = visitor_of(client)
    assert storage.decide(visitor, "dev-008", "reject", real_verdict("dev-008").fields, [])
    assert undo(client) == 204
    assert storage.load_reviews(visitor)["dev-008"].decision == "reject"  # only the receipt that was undone


def test_one_visitors_audit_log_never_shows_for_another() -> None:
    first, second = new_visitor(), new_visitor()
    fields = fields_of(first)
    assert decide(first, "approve", fields) == 204
    assert decide(second, "reject", fields) == 204

    assert [event["action"] for event in audit_log_of(first)] == ["approve"]
    assert [event["action"] for event in audit_log_of(second)] == ["reject"]


def test_audit_log_lists_events_newest_first(client: TestClient) -> None:
    fields = fields_of(client)
    assert (decide(client, "approve", fields), undo(client), decide(client, "reject", fields)) == (204, 204, 204)

    events = audit_log_of(client)

    assert [event["action"] for event in events] == ["reject", "undo", "approve"]
    times = [datetime.fromisoformat(event["at"]) for event in events]
    assert times == sorted(times, reverse=True)


def test_events_of_the_same_instant_are_listed_last_saved_first(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class StoppedClock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Self:
            return cls(2026, 12, 24, 9, 24, 47, tzinfo=tz)

    monkeypatch.setattr(storage, "datetime", StoppedClock)
    fields = fields_of(client)
    assert (decide(client, "approve", fields), undo(client), decide(client, "reject", fields)) == (204, 204, 204)

    events = audit_log_of(client)

    assert len({event["at"] for event in events}) == 1
    assert [event["action"] for event in events] == ["reject", "undo", "approve"]


def test_audit_log_gives_the_receipt_the_changes_the_decision_and_the_time(client: TestClient) -> None:
    fields = fields_of(client)
    fields["line_items"].append({"name": "Roti", "quantity": 1, "price": 7_000})
    before = datetime.now(UTC)
    assert decide(client, "approve", {**fields, "total": 25_000}) == 204

    [event] = audit_log_of(client)

    at = event.pop("at")
    assert at.endswith("Z")
    assert before <= datetime.fromisoformat(at) <= datetime.now(UTC)
    assert event == {
        "receipt_id": "dev-001",
        "action": "approve",
        "changes": [
            {"field": "line_items", "old": None, "new": {"name": "Roti", "quantity": 1, "price": 7_000}},
            {"field": "total", "old": 32_000, "new": 25_000},
        ],
    }


@pytest.mark.parametrize("cookie", [None, "mine", VISITOR])
def test_audit_log_of_somebody_who_only_looked_is_empty(client: TestClient, cookie: str | None) -> None:
    assert decide(new_visitor(), "approve", fields_of(client)) == 204  # somebody else's event
    answer = client.get("/api/review/audit", headers={"Cookie": f"tally_visitor={cookie}"} if cookie else None)

    assert (answer.status_code, answer.json()) == (200, [])
    assert "set-cookie" not in answer.headers


@pytest.mark.parametrize("total", [None, 0, -5])
def test_approve_needs_a_total(client: TestClient, total: int | None) -> None:
    fields = {**fields_of(client), "total": total}

    assert decide(client, "approve", fields) == 422

    assert client.get("/api/review").json()[0]["decision"] is None
    assert decide(client, "reject", fields) == 204


def test_approve_is_allowed_while_the_sums_fail(client: TestClient) -> None:
    fields = fields_of(client)
    assert client.post("/api/review/check", json=fields).json() != {}

    assert decide(client, "approve", fields) == 204


@pytest.mark.parametrize(
    "edit",
    [
        {"line_items": [{"name": "Kopi", "quantity": 1, "price": 1}] * 101},
        {"line_items": [{"name": "K" * 201, "quantity": 1, "price": 1}]},
        {"line_items": [{"name": "Kopi", "quantity": 10**12, "price": 1}]},
        {"line_items": [{"name": "Kopi", "quantity": 1, "price": -(10**12)}]},
        {"total": 10**12},
        {"total": "abc"},
        {"total": 12.5},
    ],
)
def test_oversized_edits_are_refused(client: TestClient, edit: dict[str, Any]) -> None:
    fields = {**fields_of(client), **edit}

    assert decide(client, "approve", fields) == 422
    assert client.post("/api/review/check", json=fields).status_code == 422

    assert "tally_visitor" not in client.cookies


@pytest.mark.parametrize(
    ("body", "said"),
    [
        ({"total": 10**12}, "12-digit amounts"),
        ({"total": "secret"}, "total"),
        ({"line_items": [{"name": "secret \ud83d", "quantity": 1, "price": 1}]}, "name"),
        ({"total": None}, "above 0"),
    ],
)
def test_a_422_says_what_is_wrong_in_one_sentence(client: TestClient, body: dict[str, Any], said: str) -> None:
    fields = {**fields_of(client), **body}
    answer = client.post(
        "/api/review/dev-001/decision",
        content=json.dumps({"decision": "approve", "fields": fields}),  # not `json=`: httpx refuses half an emoji
        headers={"Content-Type": "application/json"},
    )

    assert answer.status_code == 422
    detail = answer.json()["detail"]
    assert isinstance(detail, str)
    assert said in detail
    assert "secret" not in detail and "ud83d" not in detail  # the body is not repeated


@pytest.mark.parametrize(
    "rubbish", [{"total": float("nan")}, {"line_items": [{"name": "\ud83d", "quantity": 1, "price": 1}]}]
)
def test_a_body_that_cannot_be_repeated_is_still_a_422(client: TestClient, rubbish: dict[str, Any]) -> None:
    body = json.dumps({**fields_of(client), **rubbish})  # not `json=`: httpx refuses to send these

    headers = {"Content-Type": "application/json"}
    assert client.post("/api/review/check", content=body, headers=headers).status_code == 422


def test_the_largest_edit_allowed_is_saved(client: TestClient) -> None:
    items = [{"name": "K" * 200, "quantity": 10**12 - 1, "price": -(10**12 - 1)}] * 100
    fields = {**fields_of(client), "line_items": items, "total": 10**12 - 1}

    assert decide(client, "approve", fields) == 204
    assert fields_of(client) == fields


@pytest.mark.parametrize("made_up", ["mine", "A" * 32, "a" * 33, "' OR 1=1 --"])
def test_a_malformed_visitor_cookie_gets_a_new_sandbox(client: TestClient, made_up: str) -> None:
    fields = fields_of(client)
    answer = client.post(
        "/api/review/dev-001/decision",
        json={"decision": "approve", "fields": fields},
        headers={"Cookie": f"tally_visitor={made_up}"},
    )

    assert answer.status_code == 204
    assert len(visitor_of(client)) == 32
    assert visitor_of(client) != made_up
    assert storage.load_reviews(made_up) == {}
    assert storage.load_reviews(visitor_of(client)).keys() == {"dev-001"}


def test_opening_the_queue_sets_no_cookie(client: TestClient) -> None:
    fields = fields_of(client)
    for looked in (client.get("/api/review"), client.post("/api/review/check", json=fields)):
        assert looked.status_code == 200
    assert not client.cookies  # nothing is kept for somebody who only looks

    saved = client.post("/api/review/dev-001/decision", json={"decision": "approve", "fields": fields})

    visitor = visitor_of(client)
    assert saved.headers["set-cookie"] == (
        f"tally_visitor={visitor}; HttpOnly; Max-Age=604800; Path=/api; SameSite=lax; Secure"
    )
    assert client.post("/api/review/dev-001/undo").headers["set-cookie"] == saved.headers["set-cookie"]


def test_review_answers_are_never_cached(client: TestClient) -> None:
    fields = fields_of(client)
    good = {"decision": "approve", "fields": fields}
    answers = [
        client.get("/api/review"),
        client.get("/api/review/audit"),
        client.get("/api/review/dev-001"),
        client.get("/api/review/dev-999"),
        client.post("/api/review/check", json=fields),
        client.post("/api/review/check", json={}),
        client.post("/api/review/dev-001/undo"),
        client.post("/api/review/dev-001/decision", json=good),
        client.post("/api/review/dev-001/decision", json=good),
        client.post("/api/review/dev-001/undo"),
    ]

    assert [answer.status_code for answer in answers] == [200, 200, 200, 404, 200, 422, 409, 204, 409, 204]
    assert {answer.headers.get("cache-control") for answer in answers} == {"private, no-store"}
