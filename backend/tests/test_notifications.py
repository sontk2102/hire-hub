"""Backend notifications: events, dedupe/aggregation, inbox
permissions, read/delete, admin actions, seed and WebSocket push."""

import pytest
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app.models.notification import Notification, NotificationType
from app.models.user import User, UserRole
from app.services import notification_service
from app.services.notification_realtime import notification_manager
from app.services.seed_service import DEMO_PASSWORD, seed_demo_data
from tests.conftest import TestingSessionLocal
from tests.test_admin import make_admin
from tests.test_applications import apply
from tests.test_chat import send, setup_conversation, ws_ticket
from tests.test_jobs import create_job, register_and_login


def inbox(client, headers, **params):
    response = client.get(
        "/api/notifications", headers=headers, params=params
    )
    assert response.status_code == 200, response.text
    return response.json()


def by_type(client, headers, type_):
    return [
        item
        for item in inbox(client, headers, limit=100)["items"]
        if item["type"] == type_
    ]


def notification_ticket(client, headers):
    response = client.post("/api/notifications/ws-ticket", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["expires_in"] == 60
    return body["ticket"]


def setup_application(client):
    company = register_and_login(
        client, "company@example.com", "company", "Acme Vietnam"
    )
    candidate = register_and_login(
        client, "candidate@example.com", "candidate", "Nguyễn Văn A"
    )
    job = create_job(client, company)
    application = apply(client, candidate, job["id"]).json()
    return company, candidate, job, application


def test_application_created_status_changed_idempotent_and_inbox_ops(client):
    company, candidate, job, application = setup_application(client)

    # Company owner is notified; the candidate is not (no self-notify).
    company_inbox = inbox(client, company)
    assert company_inbox["unread_count"] == 1
    assert company_inbox["next_before_id"] is None
    created = company_inbox["items"][0]
    assert created["type"] == "application_created"
    assert created["link"] == f"/company/applications/{application['id']}"
    assert created["application_id"] == application["id"]
    assert created["job_id"] == job["id"]
    assert created["conversation_id"] is None
    assert created["actor_id"] is not None
    assert created["metadata"]["job_title"] == job["title"]
    assert created["metadata"]["candidate_name"] == "Nguyễn Văn A"
    assert created["read_at"] is None
    assert inbox(client, candidate)["items"] == []

    # Duplicate apply is a 409 and creates no second notification.
    assert apply(client, candidate, job["id"]).status_code == 409
    assert len(by_type(client, company, "application_created")) == 1

    # Status transitions notify the candidate once each; re-sending
    # the current status is idempotent and notifies nobody.
    for status in ("reviewing", "reviewing", "interview", "interview"):
        response = client.patch(
            f"/api/applications/{application['id']}/status",
            headers=company,
            json={"status": status},
        )
        assert response.status_code == 200, response.text
    status_items = by_type(
        client, candidate, "application_status_changed"
    )
    assert len(status_items) == 2
    assert status_items[0]["metadata"]["status"] == "interview"
    assert status_items[0]["metadata"]["previous_status"] == "reviewing"
    assert status_items[0]["link"] == "/candidate/applications"
    assert (
        client.get(
            "/api/notifications/unread-count", headers=candidate
        ).json()
        == {"unread_count": 2}
    )
    # The company does not get status notifications for its own action.
    assert by_type(client, company, "application_status_changed") == []

    # Cursor pagination by before_id.
    page1 = inbox(client, candidate, limit=1)
    assert len(page1["items"]) == 1
    assert page1["next_before_id"] == page1["items"][0]["id"]
    page2 = inbox(
        client, candidate, limit=1, before_id=page1["next_before_id"]
    )
    assert len(page2["items"]) == 1
    assert page2["items"][0]["id"] != page1["items"][0]["id"]
    assert page2["next_before_id"] is None

    # Mark the older one read (idempotent): reading must not
    # reorder the inbox. Then read-all.
    target = status_items[1]
    read = client.post(
        f"/api/notifications/{target['id']}/read", headers=candidate
    )
    assert read.status_code == 200
    assert read.json()["read_at"] is not None
    again = client.post(
        f"/api/notifications/{target['id']}/read", headers=candidate
    )
    assert again.json()["read_at"] == read.json()["read_at"]
    assert inbox(client, candidate)["unread_count"] == 1
    assert [item["id"] for item in inbox(client, candidate)["items"]] == [
        status_items[0]["id"],
        status_items[1]["id"],
    ]
    read_all = client.post("/api/notifications/read-all", headers=candidate)
    assert read_all.json() == {"updated": 1, "unread_count": 0}
    assert client.post(
        "/api/notifications/read-all", headers=candidate
    ).json() == {"updated": 0, "unread_count": 0}

    # Delete hides the row for the recipient.
    deleted = client.delete(
        f"/api/notifications/{target['id']}", headers=candidate
    )
    assert deleted.status_code == 204
    remaining_ids = [
        item["id"] for item in inbox(client, candidate)["items"]
    ]
    assert target["id"] not in remaining_ids
    assert (
        client.delete(
            f"/api/notifications/{target['id']}", headers=candidate
        ).status_code
        == 404
    )


def test_inbox_permissions_guest_other_user_and_admin(client):
    company, candidate, _job, application = setup_application(client)
    client.patch(
        f"/api/applications/{application['id']}/status",
        headers=company,
        json={"status": "reviewing"},
    )
    candidate_item = by_type(
        client, candidate, "application_status_changed"
    )[0]
    other_candidate = register_and_login(
        client, "other@example.com", "candidate", "Người Khác"
    )
    admin = make_admin(client)

    # Guests get 401 everywhere.
    assert client.get("/api/notifications").status_code == 401
    assert client.get("/api/notifications/unread-count").status_code == 401
    assert client.post("/api/notifications/read-all").status_code == 401
    assert (
        client.post(
            f"/api/notifications/{candidate_item['id']}/read"
        ).status_code
        == 401
    )
    assert (
        client.delete(
            f"/api/notifications/{candidate_item['id']}"
        ).status_code
        == 401
    )
    assert client.post("/api/notifications/ws-ticket").status_code == 401

    # Another user and an admin (normal API) both get 404, exactly
    # like a missing id, and cannot read/delete it.
    for headers in (other_candidate, company, admin):
        assert (
            client.post(
                f"/api/notifications/{candidate_item['id']}/read",
                headers=headers,
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/api/notifications/{candidate_item['id']}",
                headers=headers,
            ).status_code
            == 404
        )
    assert (
        client.post(
            "/api/notifications/999999/read", headers=candidate
        ).status_code
        == 404
    )
    # Admin's own inbox works and is empty; the candidate's row is
    # untouched by all of the above.
    assert inbox(client, admin)["items"] == []
    assert inbox(client, candidate)["unread_count"] == 1


def test_chat_aggregation_retry_suppression_and_read_creates_new(client):
    company, candidate, _job, _application, conversation = (
        setup_conversation(client)
    )
    cid = conversation["id"]
    # Clear the application_created notification from setup.
    client.post("/api/notifications/read-all", headers=company)
    client.post("/api/notifications/read-all", headers=candidate)

    first = send(client, candidate, cid, "Em chào anh/chị", "n-1")
    assert first.status_code == 201
    chat_items = by_type(client, company, "chat_message")
    assert len(chat_items) == 1
    aggregate = chat_items[0]
    assert aggregate["link"] == f"/messages/{cid}"
    assert aggregate["conversation_id"] == cid
    assert aggregate["metadata"]["message_count"] == 1
    assert aggregate["metadata"]["preview"] == "Em chào anh/chị"
    assert inbox(client, company)["unread_count"] == 1
    # Sender never notifies themselves.
    assert by_type(client, candidate, "chat_message") == []

    # client_message_id retry: no create, no update, no count bump.
    retry = send(client, candidate, cid, "Em chào anh/chị", "n-1")
    assert retry.status_code == 201
    chat_items = by_type(client, company, "chat_message")
    assert len(chat_items) == 1
    assert chat_items[0]["metadata"]["message_count"] == 1
    assert chat_items[0]["updated_at"] == aggregate["updated_at"]

    # A second message updates the same unread row in place.
    assert send(client, candidate, cid, "Anh/chị xem CV giúp em", "n-2").status_code == 201
    chat_items = by_type(client, company, "chat_message")
    assert len(chat_items) == 1
    assert chat_items[0]["id"] == aggregate["id"]
    assert chat_items[0]["metadata"]["message_count"] == 2
    assert chat_items[0]["metadata"]["preview"] == "Anh/chị xem CV giúp em"
    assert "2 tin nhắn mới" in chat_items[0]["title"]
    assert inbox(client, company)["unread_count"] == 1

    # After the recipient reads it, the next message creates a
    # fresh notification instead of updating the read one.
    client.post(
        f"/api/notifications/{aggregate['id']}/read", headers=company
    )
    assert send(client, candidate, cid, "Em bổ sung thêm ạ", "n-3").status_code == 201
    chat_items = by_type(client, company, "chat_message")
    assert len(chat_items) == 2
    fresh = chat_items[0]
    assert fresh["id"] != aggregate["id"]
    assert fresh["metadata"]["message_count"] == 1
    assert fresh["read_at"] is None

    # While the recipient has a chat socket in this conversation,
    # no notification is created/updated at all.
    with client.websocket_connect(f"/api/ws/conversations/{cid}") as ws:
        ws.send_json(
            {"type": "auth", "ticket": ws_ticket(client, company, cid)}
        )
        assert ws.receive_json()["type"] == "ready"
        assert send(
            client, candidate, cid, "Tin khi đang online", "n-4"
        ).status_code == 201
        assert ws.receive_json()["type"] == "message_created"
        chat_items = by_type(client, company, "chat_message")
        assert len(chat_items) == 2
        assert chat_items[0]["metadata"]["message_count"] == 1
        assert chat_items[0]["metadata"]["preview"] == "Em bổ sung thêm ạ"

    # Back offline, the next message aggregates onto the unread row
    # (the suppressed online message is not counted).
    assert send(client, candidate, cid, "Tin khi offline", "n-5").status_code == 201
    chat_items = by_type(client, company, "chat_message")
    assert len(chat_items) == 2
    assert chat_items[0]["id"] == fresh["id"]
    assert chat_items[0]["metadata"]["message_count"] == 2
    assert chat_items[0]["metadata"]["preview"] == "Tin khi offline"

    # Company reply notifies the candidate; marking the chat read
    # clears that notification too.
    assert send(client, company, cid, "Chào bạn, team đã nhận CV", "n-6").status_code == 201
    candidate_chat = by_type(client, candidate, "chat_message")
    assert len(candidate_chat) == 1
    assert candidate_chat[0]["metadata"]["sender_name"] == "Acme Vietnam"
    marked = client.post(
        f"/api/conversations/{cid}/read", headers=candidate, json={}
    )
    assert marked.status_code == 200
    candidate_chat = by_type(client, candidate, "chat_message")
    assert candidate_chat[0]["read_at"] is not None
    assert inbox(client, candidate)["unread_count"] == 0


def test_withdraw_notifies_company_with_safe_link_and_snapshot(client):
    company, candidate, job, application, conversation = (
        setup_conversation(client)
    )
    cid = conversation["id"]
    assert send(client, candidate, cid, "Em chào anh/chị", "w-1").status_code == 201

    withdrawn = client.delete(
        f"/api/candidate/applications/{application['id']}",
        headers=candidate,
    )
    assert withdrawn.status_code == 204

    items = inbox(client, company, limit=100)["items"]
    withdrawn_items = [
        item for item in items if item["type"] == "application_withdrawn"
    ]
    assert len(withdrawn_items) == 1
    item = withdrawn_items[0]
    # Safe link: the applicants list, never the deleted application
    # or conversation. Snapshot survives in body/metadata.
    assert item["link"] == f"/company/jobs/{job['id']}/applications"
    assert item["application_id"] is None
    assert item["conversation_id"] is None
    assert item["job_id"] == job["id"]
    assert item["metadata"]["job_title"] == job["title"]
    assert item["metadata"]["candidate_name"] == "Nguyễn Văn A"
    assert item["metadata"]["withdrawn_application_id"] == application["id"]
    assert job["title"] in item["body"]
    assert "Nguyễn Văn A" in item["body"]

    # Earlier notifications no longer point at deleted resources.
    for old in items:
        assert old["application_id"] != application["id"]
        assert old["conversation_id"] != cid
        assert f"/company/applications/{application['id']}" not in (
            old["link"] or ""
        )
        assert f"/messages/{cid}" not in (old["link"] or "")
    chat_items = [i for i in items if i["type"] == "chat_message"]
    assert chat_items and chat_items[0]["link"] == "/messages"

    # Candidate does not notify themselves; re-applying creates a
    # new application_created notification for the new application.
    assert by_type(client, candidate, "application_withdrawn") == []
    reapplied = apply(client, candidate, job["id"])
    assert reapplied.status_code == 201
    assert len(by_type(client, company, "application_created")) == 2
    assert len(by_type(client, company, "application_withdrawn")) == 1


def test_admin_job_and_user_notifications_noop_and_no_reason_leak(client):
    company, candidate, job, _application = setup_application(client)
    admin = make_admin(client)
    client.post("/api/notifications/read-all", headers=company)
    candidate_id = client.get("/api/auth/me", headers=candidate).json()["id"]

    secret_reason = "Lý do kiểm duyệt bí mật 123"
    closed = client.patch(
        f"/api/admin/jobs/{job['id']}/status",
        headers=admin,
        json={"status": "closed", "reason": secret_reason},
    )
    assert closed.status_code == 200, closed.text
    job_items = by_type(client, company, "admin_job_closed")
    assert len(job_items) == 1
    assert job_items[0]["job_id"] == job["id"]
    assert job_items[0]["link"] == f"/company/jobs/{job['id']}/edit"
    assert secret_reason not in job_items[0]["body"]
    assert secret_reason not in str(job_items[0]["metadata"])
    assert "reason" not in job_items[0]["metadata"]

    # No-op repeat creates nothing; reopen notifies; closing again
    # is a new occurrence and notifies again.
    client.patch(
        f"/api/admin/jobs/{job['id']}/status",
        headers=admin,
        json={"status": "closed"},
    )
    assert len(by_type(client, company, "admin_job_closed")) == 1
    client.patch(
        f"/api/admin/jobs/{job['id']}/status",
        headers=admin,
        json={"status": "published"},
    )
    client.patch(
        f"/api/admin/jobs/{job['id']}/status",
        headers=admin,
        json={"status": "published"},
    )
    assert len(by_type(client, company, "admin_job_reopened")) == 1
    client.patch(
        f"/api/admin/jobs/{job['id']}/status",
        headers=admin,
        json={"status": "closed"},
    )
    assert len(by_type(client, company, "admin_job_closed")) == 2

    # Lock: stored even though the user cannot log in; reason is
    # not leaked. Repeat lock is a no-op.
    locked = client.patch(
        f"/api/admin/users/{candidate_id}/status",
        headers=admin,
        json={"is_active": False, "reason": secret_reason},
    )
    assert locked.status_code == 200
    assert client.get("/api/notifications", headers=candidate).status_code == 401
    client.patch(
        f"/api/admin/users/{candidate_id}/status",
        headers=admin,
        json={"is_active": False},
    )
    with TestingSessionLocal() as db:
        stored = db.scalars(
            select(Notification).where(
                Notification.recipient_id == candidate_id,
                Notification.type == NotificationType.ADMIN_USER_LOCKED,
            )
        ).all()
        assert len(stored) == 1
        assert secret_reason not in stored[0].body
        assert secret_reason not in str(stored[0].metadata_json)

    # Unlock: candidate now sees both lock and unlock rows.
    client.patch(
        f"/api/admin/users/{candidate_id}/status",
        headers=admin,
        json={"is_active": True},
    )
    client.patch(
        f"/api/admin/users/{candidate_id}/status",
        headers=admin,
        json={"is_active": True},
    )
    assert len(by_type(client, candidate, "admin_user_locked")) == 1
    assert len(by_type(client, candidate, "admin_user_unlocked")) == 1
    assert by_type(client, candidate, "admin_user_locked")[0]["link"] == "/profile"


def test_seed_demo_notifications_are_idempotent(client):
    with TestingSessionLocal() as db:
        seed_demo_data(db)
        seed_demo_data(db)
        total = db.scalar(
            select(Notification.id).where(Notification.id.is_not(None))
        )
        assert total is not None
        rows = db.scalars(select(Notification)).all()
        assert len(rows) == 3

    def login(email):
        response = client.post(
            "/api/auth/login",
            json={"email": email, "password": DEMO_PASSWORD},
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    candidate = login("candidate@hirehub.demo")
    company = login("company@hirehub.demo")
    candidate_types = {
        item["type"] for item in inbox(client, candidate)["items"]
    }
    assert candidate_types == {
        "application_status_changed",
        "chat_message",
    }
    assert inbox(client, candidate)["unread_count"] == 2
    company_types = {item["type"] for item in inbox(client, company)["items"]}
    assert company_types == {"application_created"}

    # Reading/deleting then re-seeding does not resurrect rows.
    for item in inbox(client, candidate)["items"]:
        client.delete(f"/api/notifications/{item['id']}", headers=candidate)
    with TestingSessionLocal() as db:
        seed_demo_data(db)
        assert len(db.scalars(select(Notification)).all()) == 3
    assert inbox(client, candidate)["items"] == []


def test_create_notification_rollback_and_self_skip(client):
    company, candidate, _job, _application = setup_application(client)
    candidate_id = client.get("/api/auth/me", headers=candidate).json()["id"]
    company_id = client.get("/api/auth/me", headers=company).json()["id"]

    with TestingSessionLocal() as db:
        # Self-notification is skipped entirely.
        notification, created = notification_service.create_notification(
            db,
            recipient_id=candidate_id,
            actor_id=candidate_id,
            type=NotificationType.CHAT_MESSAGE,
            title="Tự gửi",
            body="Không được tạo",
            link="/messages",
        )
        assert notification is None and created is False

        # A row created inside a transaction that rolls back never
        # reaches the inbox (and is therefore never published:
        # routes publish only the events a committed service
        # call returns).
        notification, created = notification_service.create_notification(
            db,
            recipient_id=company_id,
            actor_id=candidate_id,
            type=NotificationType.APPLICATION_CREATED,
            title="Sẽ rollback",
            body="Không được tồn tại",
            link="/company/jobs",
            dedupe_key="test:rollback",
        )
        assert created is True
        db.rollback()
        assert (
            db.scalar(
                select(Notification).where(
                    Notification.dedupe_key == "test:rollback"
                )
            )
            is None
        )

        # Unsafe links / metadata are rejected or stripped.
        with pytest.raises(ValueError):
            notification_service.create_notification(
                db,
                recipient_id=company_id,
                actor_id=candidate_id,
                type=NotificationType.CHAT_MESSAGE,
                title="Link xấu",
                body="x",
                link="https://evil.example/phish",
            )
        db.rollback()
        notification, _ = notification_service.create_notification(
            db,
            recipient_id=company_id,
            actor_id=candidate_id,
            type=NotificationType.CHAT_MESSAGE,
            title="Metadata an toàn",
            body="x",
            link="/messages",
            metadata={
                "reason": "bí mật",
                "email": "a@example.com",
                "job_title": "Dev",
                "nested": {"x": 1},
            },
            dedupe_key="test:safe-metadata",
        )
        assert notification.metadata_json == {"job_title": "Dev"}
        db.rollback()


def test_websocket_ticket_ready_ping_and_realtime_events(client):
    company, candidate, job, application = setup_application(client)
    second_job = create_job(client, company, title="Second Job")

    # Bad ticket and reused ticket are rejected.
    with client.websocket_connect("/api/ws/notifications") as ws:
        ws.send_json({"type": "auth", "ticket": "not-a-ticket"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401
    ticket = notification_ticket(client, company)
    with client.websocket_connect("/api/ws/notifications") as ws:
        ws.send_json({"type": "auth", "ticket": ticket})
        ready = ws.receive_json()
        assert ready == {"type": "ready", "unread_count": 1}
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}

        # New application pushes notification_created live.
        assert apply(client, candidate, second_job["id"]).status_code == 201
        event = ws.receive_json()
        assert event["type"] == "notification_created"
        assert event["unread_count"] == 2
        assert event["notification"]["type"] == "application_created"
        assert event["notification"]["job_id"] == second_job["id"]

        # Read-all from another tab syncs the unread count.
        client.post("/api/notifications/read-all", headers=company)
        assert ws.receive_json() == {
            "type": "unread_count",
            "unread_count": 0,
        }

    with client.websocket_connect("/api/ws/notifications") as ws:
        ws.send_json({"type": "auth", "ticket": ticket})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401

    # Candidate socket receives status + chat aggregate updates.
    opened = client.post(
        f"/api/applications/{application['id']}/conversation",
        headers=candidate,
    ).json()
    cid = opened["id"]
    with client.websocket_connect("/api/ws/notifications") as ws:
        ws.send_json(
            {"type": "auth", "ticket": notification_ticket(client, candidate)}
        )
        assert ws.receive_json() == {"type": "ready", "unread_count": 0}
        client.patch(
            f"/api/applications/{application['id']}/status",
            headers=company,
            json={"status": "reviewing"},
        )
        event = ws.receive_json()
        assert event["type"] == "notification_created"
        assert event["notification"]["type"] == "application_status_changed"
        assert event["unread_count"] == 1

        send(client, company, cid, "Chào bạn", "ws-n-1")
        event = ws.receive_json()
        assert event["type"] == "notification_created"
        assert event["notification"]["type"] == "chat_message"
        assert event["unread_count"] == 2
        chat_id = event["notification"]["id"]

        send(client, company, cid, "Bạn rảnh không?", "ws-n-2")
        event = ws.receive_json()
        assert event["type"] == "notification_updated"
        assert event["notification"]["id"] == chat_id
        assert event["notification"]["metadata"]["message_count"] == 2
        assert event["unread_count"] == 2

        # Marking read over REST pushes notification_updated.
        client.post(f"/api/notifications/{chat_id}/read", headers=candidate)
        event = ws.receive_json()
        assert event["type"] == "notification_updated"
        assert event["notification"]["read_at"] is not None
        assert event["unread_count"] == 1


def test_websocket_lock_disconnects_and_role_change_is_checked(client):
    _company, candidate, _job, _application = setup_application(client)
    admin = make_admin(client)
    candidate_id = client.get("/api/auth/me", headers=candidate).json()["id"]

    with client.websocket_connect("/api/ws/notifications") as ws:
        ws.send_json(
            {"type": "auth", "ticket": notification_ticket(client, candidate)}
        )
        assert ws.receive_json()["type"] == "ready"
        # Locking cuts the live socket; the lock notification is
        # stored but not delivered to the locked account.
        client.patch(
            f"/api/admin/users/{candidate_id}/status",
            headers=admin,
            json={"is_active": False},
        )
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4403

    client.patch(
        f"/api/admin/users/{candidate_id}/status",
        headers=admin,
        json={"is_active": True},
    )
    assert len(by_type(client, candidate, "admin_user_locked")) == 1

    # A role change mid-connection fails the per-event check.
    with client.websocket_connect("/api/ws/notifications") as ws:
        ws.send_json(
            {"type": "auth", "ticket": notification_ticket(client, candidate)}
        )
        assert ws.receive_json()["type"] == "ready"
        with TestingSessionLocal() as db:
            user = db.get(User, candidate_id)
            user.role = UserRole.COMPANY
            db.commit()
        ws.send_json({"type": "ping"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4403
    assert not notification_manager.is_online(candidate_id)
