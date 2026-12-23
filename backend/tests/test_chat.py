import pytest
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from tests.test_applications import apply
from tests.test_jobs import create_job, register_and_login


def setup_conversation(client):
    company = register_and_login(
        client, "company@example.com", "company", "Acme Vietnam"
    )
    candidate = register_and_login(
        client, "candidate@example.com", "candidate", "Nguyễn Văn A"
    )
    job = create_job(client, company)
    application = apply(client, candidate, job["id"]).json()
    opened = client.post(
        f"/api/applications/{application['id']}/conversation",
        headers=candidate,
    )
    assert opened.status_code == 200, opened.text
    return company, candidate, job, application, opened.json()


def send(client, headers, conversation_id, body, client_message_id=None):
    payload = {"body": body}
    if client_message_id:
        payload["client_message_id"] = client_message_id
    return client.post(
        f"/api/conversations/{conversation_id}/messages",
        headers=headers,
        json=payload,
    )


def ws_ticket(client, headers, conversation_id):
    response = client.post(
        f"/api/conversations/{conversation_id}/ws-ticket", headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()["ticket"]


def test_open_conversation_is_idempotent_and_participant_only(client):
    company, candidate, _job, application, conversation = (
        setup_conversation(client)
    )
    # Company opening the same application gets the same conversation.
    again = client.post(
        f"/api/applications/{application['id']}/conversation",
        headers=company,
    )
    assert again.status_code == 200
    assert again.json()["id"] == conversation["id"]
    assert conversation["job_title"] == "Fullstack Developer"
    assert conversation["can_send"] is True
    # Participant email is not exposed in chat payloads.
    assert "email" not in conversation["other_participant"]

    other_candidate = register_and_login(
        client, "other@example.com", "candidate", "Người Khác"
    )
    other_company = register_and_login(
        client, "other-co@example.com", "company", "Other Co"
    )
    for headers in (other_candidate, other_company):
        # Non-participants cannot tell it exists.
        assert (
            client.post(
                f"/api/applications/{application['id']}/conversation",
                headers=headers,
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/conversations/{conversation['id']}", headers=headers
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/conversations/{conversation['id']}/messages",
                headers=headers,
            ).status_code
            == 404
        )
        assert (
            send(client, headers, conversation["id"], "hello").status_code
            == 404
        )
    assert (
        client.get(f"/api/conversations/{conversation['id']}").status_code
        == 401
    )
    # Missing application/conversation look identical.
    assert (
        client.post(
            "/api/applications/999999/conversation", headers=candidate
        ).status_code
        == 404
    )


def test_send_unread_mark_read_and_history_pagination(client):
    company, candidate, _job, _application, conversation = (
        setup_conversation(client)
    )
    cid = conversation["id"]

    first = send(client, candidate, cid, "  Em chào anh/chị  ", "msg-1")
    assert first.status_code == 201, first.text
    assert first.json()["body"] == "Em chào anh/chị"
    # Idempotent retry returns the same stored message.
    retry = send(client, candidate, cid, "Em chào anh/chị", "msg-1")
    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]

    assert send(client, company, cid, "Chào bạn!", "msg-2").status_code == 201
    assert send(client, company, cid, "Bạn rảnh phỏng vấn không?", "msg-3").status_code == 201

    unread = client.get("/api/conversations/unread-count", headers=candidate)
    assert unread.json() == {
        "unread_count": 2,
        "conversations_with_unread": 1,
    }
    listed = client.get("/api/conversations", headers=candidate).json()
    assert listed["total"] == 1
    assert listed["items"][0]["unread_count"] == 2
    assert listed["items"][0]["last_message"]["body"] == (
        "Bạn rảnh phỏng vấn không?"
    )

    marked = client.post(
        f"/api/conversations/{cid}/read", headers=candidate, json={}
    )
    assert marked.json() == {"marked_read": 2}
    assert (
        client.get("/api/conversations/unread-count", headers=candidate)
        .json()["unread_count"]
        == 0
    )
    history = client.get(
        f"/api/conversations/{cid}/messages", headers=company
    ).json()
    assert [m["body"] for m in history["items"]] == [
        "Em chào anh/chị",
        "Chào bạn!",
        "Bạn rảnh phỏng vấn không?",
    ]
    # Read receipts: candidate's message is still unread by company,
    # company's messages now carry read_at.
    assert history["items"][0]["read_at"] is None
    assert history["items"][1]["read_at"] is not None

    # Cursor pagination: newest page, then older via before_id.
    page = client.get(
        f"/api/conversations/{cid}/messages",
        headers=candidate,
        params={"limit": 2},
    ).json()
    assert [m["body"] for m in page["items"]] == [
        "Chào bạn!",
        "Bạn rảnh phỏng vấn không?",
    ]
    assert page["has_more"] is True
    older = client.get(
        f"/api/conversations/{cid}/messages",
        headers=candidate,
        params={"before_id": page["next_before_id"]},
    ).json()
    assert [m["body"] for m in older["items"]] == ["Em chào anh/chị"]
    assert older["has_more"] is False
    # after_id refetch (reconnect sync).
    newer = client.get(
        f"/api/conversations/{cid}/messages",
        headers=candidate,
        params={"after_id": first.json()["id"]},
    ).json()
    assert len(newer["items"]) == 2


def test_message_validation_and_terminal_status_read_only(client):
    company, candidate, _job, application, conversation = (
        setup_conversation(client)
    )
    cid = conversation["id"]
    assert send(client, candidate, cid, "   ").status_code == 422
    assert send(client, candidate, cid, "x" * 2001).status_code == 422
    assert send(client, candidate, cid, "x" * 2000).status_code == 201

    for next_status in ("reviewing", "interview", "offer"):
        updated = client.patch(
            f"/api/applications/{application['id']}/status",
            headers=company,
            json={"status": next_status},
        )
        assert updated.status_code == 200, updated.text

    detail = client.get(f"/api/conversations/{cid}", headers=candidate)
    assert detail.json()["can_send"] is False
    assert detail.json()["application_status"] == "offer"
    # History stays readable, sending is closed for both sides.
    assert (
        client.get(
            f"/api/conversations/{cid}/messages", headers=candidate
        ).status_code
        == 200
    )
    assert send(client, candidate, cid, "cảm ơn").status_code == 409
    assert send(client, company, cid, "chào bạn").status_code == 409


def test_message_rate_limit(client, monkeypatch):
    _company, candidate, _job, _application, conversation = (
        setup_conversation(client)
    )
    monkeypatch.setattr(settings, "chat_rate_limit_attempts", 3)
    monkeypatch.setattr(settings, "chat_rate_limit_window_seconds", 60)
    cid = conversation["id"]
    for index in range(3):
        assert (
            send(client, candidate, cid, f"tin {index}").status_code == 201
        )
    blocked = send(client, candidate, cid, "tin nữa")
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")


def test_websocket_realtime_typing_presence_and_read_receipt(client):
    company, candidate, _job, _application, conversation = (
        setup_conversation(client)
    )
    cid = conversation["id"]

    with client.websocket_connect(f"/api/ws/conversations/{cid}") as ws_company:
        ws_company.send_json(
            {"type": "auth", "ticket": ws_ticket(client, company, cid)}
        )
        ready = ws_company.receive_json()
        assert ready["type"] == "ready"
        assert ready["other_online"] is False

        with client.websocket_connect(
            f"/api/ws/conversations/{cid}"
        ) as ws_candidate:
            ws_candidate.send_json(
                {
                    "type": "auth",
                    "ticket": ws_ticket(client, candidate, cid),
                }
            )
            ready = ws_candidate.receive_json()
            assert ready["other_online"] is True
            presence = ws_company.receive_json()
            assert presence == {
                "type": "presence",
                "user_id": ready["user_id"],
                "online": True,
            }

            # Typing indicator reaches only the other side.
            ws_candidate.send_json({"type": "typing", "is_typing": True})
            typing = ws_company.receive_json()
            assert typing["type"] == "typing"
            assert typing["is_typing"] is True

            # Candidate sends over WS; both sides get message_created.
            ws_candidate.send_json(
                {
                    "type": "send_message",
                    "body": "Em gửi qua WebSocket",
                    "client_message_id": "ws-1",
                }
            )
            received = ws_company.receive_json()
            assert received["type"] == "message_created"
            assert received["message"]["body"] == "Em gửi qua WebSocket"
            ack = ws_candidate.receive_json()
            assert ack["type"] == "message_created"
            assert ack["message"]["id"] == received["message"]["id"]

            # Retry with same client id: ack only, no duplicate push.
            ws_candidate.send_json(
                {
                    "type": "send_message",
                    "body": "Em gửi qua WebSocket",
                    "client_message_id": "ws-1",
                }
            )
            retry_ack = ws_candidate.receive_json()
            assert retry_ack["type"] == "message_ack"

            # Company replies; candidate marks read; company sees receipt.
            ws_company.send_json(
                {
                    "type": "send_message",
                    "body": "Đã nhận được nhé",
                    "client_message_id": "ws-2",
                }
            )
            reply = ws_candidate.receive_json()
            assert reply["message"]["body"] == "Đã nhận được nhé"
            assert ws_company.receive_json()["type"] == "message_created"
            ws_candidate.send_json(
                {
                    "type": "mark_read",
                    "up_to_message_id": reply["message"]["id"],
                }
            )
            ack = ws_candidate.receive_json()
            assert ack["type"] == "read_ack"
            assert ack["marked_read"] == 1
            receipt = ws_company.receive_json()
            assert receipt["type"] == "message_read"
            assert receipt["up_to_message_id"] == reply["message"]["id"]

            ws_candidate.send_json({"type": "ping"})
            assert ws_candidate.receive_json() == {"type": "pong"}

        # Candidate disconnected: company sees presence offline.
        offline = ws_company.receive_json()
        assert offline["type"] == "presence"
        assert offline["online"] is False

    # History persisted and unread cleared for candidate.
    history = client.get(
        f"/api/conversations/{cid}/messages", headers=candidate
    ).json()
    assert len(history["items"]) == 2
    assert (
        client.get("/api/conversations/unread-count", headers=candidate)
        .json()["unread_count"]
        == 0
    )


def test_websocket_rejects_bad_or_reused_ticket_and_non_participant(client):
    company, candidate, _job, _application, conversation = (
        setup_conversation(client)
    )
    cid = conversation["id"]

    # Garbage ticket.
    with client.websocket_connect(f"/api/ws/conversations/{cid}") as ws:
        ws.send_json({"type": "auth", "ticket": "not-a-ticket"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401

    # Ticket is one-time: second use is rejected.
    ticket = ws_ticket(client, candidate, cid)
    with client.websocket_connect(f"/api/ws/conversations/{cid}") as ws:
        ws.send_json({"type": "auth", "ticket": ticket})
        assert ws.receive_json()["type"] == "ready"
    with client.websocket_connect(f"/api/ws/conversations/{cid}") as ws:
        ws.send_json({"type": "auth", "ticket": ticket})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401

    # A ticket for one conversation cannot open another, and a
    # non-participant cannot even mint a ticket.
    other = register_and_login(
        client, "outsider@example.com", "candidate", "Outsider"
    )
    assert (
        client.post(
            f"/api/conversations/{cid}/ws-ticket", headers=other
        ).status_code
        == 404
    )
    wrong_room_ticket = ws_ticket(client, company, cid)
    with client.websocket_connect("/api/ws/conversations/999999") as ws:
        ws.send_json({"type": "auth", "ticket": wrong_room_ticket})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401


def test_websocket_invalid_body_type_returns_error_not_crash(client):
    _company, candidate, _job, _application, conversation = (
        setup_conversation(client)
    )
    ticket = ws_ticket(client, candidate, conversation["id"])
    with client.websocket_connect(
        f"/api/ws/conversations/{conversation['id']}"
    ) as socket:
        socket.send_json({"type": "auth", "ticket": ticket})
        assert socket.receive_json()["type"] == "ready"
        socket.send_json(
            {"type": "send_message", "body": 123, "client_message_id": "x1"}
        )
        event = socket.receive_json()
        assert event["type"] == "error"
        # Connection survives and a valid message still works.
        socket.send_json(
            {
                "type": "send_message",
                "body": "Tin hợp lệ",
                "client_message_id": "x2",
            }
        )
        assert socket.receive_json()["type"] == "message_created"
