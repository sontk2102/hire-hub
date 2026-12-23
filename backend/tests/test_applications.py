import io
from datetime import datetime, timedelta, timezone

from pypdf import PdfWriter

from tests.test_jobs import create_job, register_and_login


def make_pdf(marker="HireHub test CV", catalog_extra=""):
    """Build a real, minimal, parseable one-page PDF.

    The old fixture was just ``%PDF-1.4 ... %%EOF``; structural PDF
    validation (pypdf) rightly rejects that, so tests now use a
    genuine PDF with a correct xref table. ``marker`` lands in the
    content stream so tests can tell CV versions apart byte-for-byte.
    """
    content = f"BT /F1 12 Tf 72 720 Td ({marker}) Tj ET".encode()
    objects = [
        f"<< /Type /Catalog /Pages 2 0 R {catalog_extra} >>".encode(),
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


PDF_BYTES = make_pdf()


def apply(client, headers, job_id, cover_letter="Em rất phù hợp với vị trí này."):
    return client.post(
        f"/api/jobs/{job_id}/applications",
        headers=headers,
        json={"cover_letter": cover_letter},
    )


def upload_cv(client, headers, data=PDF_BYTES, filename="cv.pdf",
              content_type="application/pdf"):
    return client.post(
        "/api/candidate/cv",
        headers=headers,
        files={"file": (filename, data, content_type)},
    )


def test_apply_happy_path_duplicate_and_company_review(client):
    company = register_and_login(
        client, "company@example.com", "company", "Acme Vietnam"
    )
    candidate = register_and_login(
        client, "candidate@example.com", "candidate", "Nguyễn Văn A"
    )
    job = create_job(client, company)

    created = apply(client, candidate, job["id"])
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["status"] == "pending"
    assert body["cover_letter"] == "Em rất phù hợp với vị trí này."
    assert body["job"]["title"] == job["title"]
    assert body["job"]["company"]["name"] == "Acme Vietnam"
    assert body["candidate"]["email"] == "candidate@example.com"
    assert body["has_cv"] is False
    application_id = body["id"]

    # Duplicate application is a conflict, also without a cover letter.
    assert apply(client, candidate, job["id"]).status_code == 409
    assert (
        client.post(
            f"/api/jobs/{job['id']}/applications", headers=candidate, json={}
        ).status_code
        == 409
    )

    assert client.get(
        "/api/candidate/applied-job-ids", headers=candidate
    ).json() == [job["id"]]
    mine = client.get("/api/candidate/applications", headers=candidate)
    assert mine.status_code == 200
    assert mine.json()["total"] == 1
    assert mine.json()["items"][0]["id"] == application_id
    assert (
        client.get(
            "/api/candidate/applications",
            headers=candidate,
            params={"status": "pending"},
        ).json()["total"]
        == 1
    )
    assert (
        client.get(
            "/api/candidate/applications",
            headers=candidate,
            params={"status": "offer"},
        ).json()["total"]
        == 0
    )

    applicants = client.get(
        f"/api/company/jobs/{job['id']}/applications", headers=company
    )
    assert applicants.status_code == 200
    assert applicants.json()["total"] == 1

    detail = client.get(
        f"/api/company/applications/{application_id}", headers=company
    )
    assert detail.status_code == 200
    assert detail.json()["candidate"]["full_name"] == "Nguyễn Văn A"

    for next_status in ("reviewing", "interview", "offer"):
        updated = client.patch(
            f"/api/applications/{application_id}/status",
            headers=company,
            json={"status": next_status},
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["status"] == next_status

    # Candidate sees the final status; invalid status is rejected.
    assert client.get(
        "/api/candidate/applied-job-ids", headers=candidate
    ).json() == [job["id"]]
    mine = client.get("/api/candidate/applications", headers=candidate).json()
    assert mine["items"][0]["status"] == "offer"
    assert (
        client.patch(
            f"/api/applications/{application_id}/status",
            headers=company,
            json={"status": "hired"},
        ).status_code
        == 422
    )


def test_apply_rejects_draft_closed_missing_and_company_role(client):
    company = register_and_login(client, "company@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    published = create_job(client, company)
    draft = create_job(client, company, title="Draft", status="draft")
    closed = create_job(client, company, title="Closed", status="closed")

    # Draft/closed are invisible to candidates, like the public detail.
    assert apply(client, candidate, draft["id"]).status_code == 404
    assert apply(client, candidate, closed["id"]).status_code == 404
    assert apply(client, candidate, 999999).status_code == 404
    # Companies cannot apply; anonymous users cannot either.
    assert apply(client, company, published["id"]).status_code == 403
    assert (
        client.post(
            f"/api/jobs/{published['id']}/applications", json={}
        ).status_code
        == 401
    )
    assert (
        client.get("/api/candidate/applications", headers=company).status_code
        == 403
    )


def test_application_ownership_isolation_and_withdraw(client):
    owner = register_and_login(client, "owner@example.com", "company")
    other_company = register_and_login(client, "other@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    other_candidate = register_and_login(
        client, "other-candidate@example.com", "candidate"
    )
    job = create_job(client, owner)
    application_id = apply(client, candidate, job["id"]).json()["id"]

    # Another candidate sees nothing and cannot withdraw it.
    assert (
        client.get(
            "/api/candidate/applications", headers=other_candidate
        ).json()["total"]
        == 0
    )
    assert (
        client.delete(
            f"/api/candidate/applications/{application_id}",
            headers=other_candidate,
        ).status_code
        == 404  # non-owner looks like missing (anti-enumeration)
    )
    # Another company cannot list, view or update it; candidate neither.
    assert (
        client.get(
            f"/api/company/jobs/{job['id']}/applications",
            headers=other_company,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/company/applications/{application_id}",
            headers=other_company,
        ).status_code
        == 404
    )
    # Other company: 404 (ownership hidden). Candidate: 403 (wrong role).
    for headers, expected in ((other_company, 404), (candidate, 403)):
        assert (
            client.patch(
                f"/api/applications/{application_id}/status",
                headers=headers,
                json={"status": "rejected"},
            ).status_code
            == expected
        )
    assert (
        client.get(
            "/api/company/applications/999999", headers=owner
        ).status_code
        == 404
    )

    # Once under review it can no longer be withdrawn...
    client.patch(
        f"/api/applications/{application_id}/status",
        headers=owner,
        json={"status": "reviewing"},
    )
    assert (
        client.delete(
            f"/api/candidate/applications/{application_id}", headers=candidate
        ).status_code
        == 409
    )

    # ...but a fresh pending application can, and then re-applying works.
    second_job = create_job(client, owner, title="Second Job")
    second_id = apply(client, candidate, second_job["id"]).json()["id"]
    assert (
        client.delete(
            f"/api/candidate/applications/{second_id}", headers=candidate
        ).status_code
        == 204
    )
    assert apply(client, candidate, second_job["id"]).status_code == 201
    assert (
        client.delete(
            "/api/candidate/applications/999999", headers=candidate
        ).status_code
        == 404
    )


def test_saved_jobs_idempotent_isolated_and_unsave(client):
    company = register_and_login(client, "company@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    other = register_and_login(client, "other@example.com", "candidate")
    job = create_job(client, company)
    draft = create_job(client, company, title="Draft", status="draft")
    closed = create_job(client, company, title="Closed", status="closed")

    first = client.post(f"/api/jobs/{job['id']}/save", headers=candidate)
    assert first.status_code == 201, first.text
    assert first.json()["job"]["id"] == job["id"]
    second = client.post(f"/api/jobs/{job['id']}/save", headers=candidate)
    assert second.status_code == 200  # idempotent, no duplicate row

    saved = client.get("/api/candidate/saved-jobs", headers=candidate).json()
    assert saved["total"] == 1
    assert client.get(
        "/api/candidate/saved-job-ids", headers=candidate
    ).json() == [job["id"]]
    assert client.get(
        "/api/candidate/saved-job-ids", headers=other
    ).json() == []
    assert saved["items"][0]["job"]["company"]["name"]
    assert (
        client.get("/api/candidate/saved-jobs", headers=other).json()["total"]
        == 0
    )

    assert (
        client.post(f"/api/jobs/{draft['id']}/save", headers=candidate).status_code
        == 404
    )
    assert (
        client.post(f"/api/jobs/{closed['id']}/save", headers=candidate).status_code
        == 404
    )
    assert (
        client.post(f"/api/jobs/{job['id']}/save", headers=company).status_code
        == 403
    )
    assert client.post(f"/api/jobs/{job['id']}/save").status_code == 401

    # Closing the job afterwards keeps it listed (with its status) and
    # unsaving still works; unsaving twice is also fine.
    client.patch(
        f"/api/jobs/{job['id']}", headers=company, json={"status": "closed"}
    )
    saved = client.get("/api/candidate/saved-jobs", headers=candidate).json()
    assert saved["items"][0]["job"]["status"] == "closed"
    assert (
        client.delete(f"/api/jobs/{job['id']}/save", headers=candidate).status_code
        == 204
    )
    assert (
        client.delete(f"/api/jobs/{job['id']}/save", headers=candidate).status_code
        == 204
    )
    assert (
        client.get("/api/candidate/saved-jobs", headers=candidate).json()["total"]
        == 0
    )


def test_cv_upload_validation_replace_and_delete(client):
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    company = register_and_login(client, "company@example.com", "company")

    assert client.get("/api/candidate/cv", headers=candidate).status_code == 404
    assert (
        client.get("/api/candidate/cv/download", headers=candidate).status_code
        == 404
    )
    assert upload_cv(client, company).status_code == 403
    assert (
        client.post(
            "/api/candidate/cv",
            files={"file": ("cv.pdf", PDF_BYTES, "application/pdf")},
        ).status_code
        == 401
    )

    # Wrong content type, spoofed content type, empty and oversize files.
    assert (
        upload_cv(client, candidate, b"hello", "cv.txt", "text/plain").status_code
        == 422
    )
    assert (
        upload_cv(client, candidate, b"not really a pdf").status_code == 422
    )
    assert upload_cv(client, candidate, b"").status_code == 422
    oversize = b"%PDF-" + b"0" * (2 * 1024 * 1024)
    assert upload_cv(client, candidate, oversize).status_code == 413
    assert client.get("/api/candidate/cv", headers=candidate).status_code == 404

    created = upload_cv(client, candidate, filename="CV Nguyễn Văn A.pdf")
    assert created.status_code == 201, created.text
    metadata = created.json()
    assert metadata["filename"] == "CV Nguyễn Văn A.pdf"
    assert metadata["content_type"] == "application/pdf"
    assert metadata["size_bytes"] == len(PDF_BYTES)
    assert "data" not in metadata  # bytes never leak into JSON

    # Re-uploading replaces the single stored CV.
    newer = make_pdf("version 2")
    replaced = upload_cv(client, candidate, newer, filename="cv-v2.pdf")
    assert replaced.status_code == 200
    assert replaced.json()["filename"] == "cv-v2.pdf"
    assert replaced.json()["size_bytes"] == len(newer)

    download = client.get("/api/candidate/cv/download", headers=candidate)
    assert download.status_code == 200
    assert download.content == newer
    assert download.headers["content-type"].startswith("application/pdf")
    assert "attachment" in download.headers["content-disposition"]

    assert client.delete("/api/candidate/cv", headers=candidate).status_code == 204
    assert client.get("/api/candidate/cv", headers=candidate).status_code == 404
    assert client.delete("/api/candidate/cv", headers=candidate).status_code == 404


def test_cv_download_authorization(client):
    owner = register_and_login(client, "owner@example.com", "company")
    other_company = register_and_login(client, "other@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    other_candidate = register_and_login(
        client, "other-candidate@example.com", "candidate"
    )
    job = create_job(client, owner)
    other_job = create_job(client, other_company, title="Other Job")
    marker = make_pdf("SECRET-CV-MARKER")
    assert upload_cv(client, candidate, marker).status_code == 201
    application_id = apply(client, candidate, job["id"]).json()["id"]

    # Owner company and the candidate themself can download it.
    company_download = client.get(
        f"/api/company/applications/{application_id}/cv", headers=owner
    )
    assert company_download.status_code == 200
    assert company_download.content == marker
    assert (
        client.get("/api/candidate/cv/download", headers=candidate).content
        == marker
    )

    # Other company (even though the candidate also applied elsewhere
    # later), other candidate and anonymous users cannot.
    assert (
        client.get(
            f"/api/company/applications/{application_id}/cv",
            headers=other_company,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/company/applications/{application_id}/cv",
            headers=other_candidate,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/company/applications/{application_id}/cv"
        ).status_code
        == 401
    )
    # The other candidate's own-CV endpoint only ever serves their own CV.
    assert (
        client.get(
            "/api/candidate/cv/download", headers=other_candidate
        ).status_code
        == 404
    )

    # Listings/detail/dashboard expose has_cv only, never the CV bytes.
    for response in (
        client.get("/api/candidate/applications", headers=candidate),
        client.get(
            f"/api/company/jobs/{job['id']}/applications", headers=owner
        ),
        client.get(
            f"/api/company/applications/{application_id}", headers=owner
        ),
        client.get("/api/company/dashboard", headers=owner),
        client.get("/api/candidate/cv", headers=candidate),
    ):
        assert response.status_code == 200
        assert "SECRET-CV-MARKER" not in response.text
    applicants = client.get(
        f"/api/company/jobs/{job['id']}/applications", headers=owner
    ).json()
    assert applicants["items"][0]["has_cv"] is True
    assert other_job["id"] != job["id"]


def test_company_and_candidate_dashboard_stats(client):
    company = register_and_login(client, "company@example.com", "company")
    other_company = register_and_login(client, "other@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    second = register_and_login(client, "second@example.com", "candidate")

    published = create_job(client, company, title="Published Job")
    create_job(client, company, title="Draft Job", status="draft")
    create_job(client, company, title="Closed Job", status="closed")
    create_job(client, other_company, title="Other Company Job")

    first_application = apply(client, candidate, published["id"]).json()["id"]
    apply(client, second, published["id"])
    for next_status in ("reviewing", "interview"):
        assert (
            client.patch(
                f"/api/applications/{first_application}/status",
                headers=company,
                json={"status": next_status},
            ).status_code
            == 200
        )
    client.post(f"/api/jobs/{published['id']}/save", headers=candidate)
    upload_cv(client, candidate)

    dashboard = client.get("/api/company/dashboard", headers=company)
    assert dashboard.status_code == 200, dashboard.text
    body = dashboard.json()
    assert body["total_jobs"] == 3
    assert body["jobs_by_status"] == {
        "draft": 1,
        "published": 1,
        "closed": 1,
    }
    assert body["total_applications"] == 2
    assert body["applications_by_status"] == {
        "pending": 1,
        "reviewing": 0,
        "interview": 1,
        "offer": 0,
        "rejected": 0,
    }
    assert len(body["recent_applications"]) == 2
    assert body["recent_applications"][0]["job"]["title"] == "Published Job"

    # The other company's dashboard is isolated from these numbers.
    other = client.get("/api/company/dashboard", headers=other_company).json()
    assert other["total_jobs"] == 1
    assert other["total_applications"] == 0
    assert other["recent_applications"] == []

    candidate_dashboard = client.get(
        "/api/candidate/dashboard", headers=candidate
    ).json()
    assert candidate_dashboard["total_applications"] == 1
    assert candidate_dashboard["applications_by_status"]["interview"] == 1
    assert candidate_dashboard["saved_jobs"] == 1
    assert candidate_dashboard["has_cv"] is True
    assert len(candidate_dashboard["recent_applications"]) == 1

    assert client.get("/api/company/dashboard", headers=candidate).status_code == 403
    assert client.get("/api/candidate/dashboard", headers=company).status_code == 403
    assert client.get("/api/company/dashboard").status_code == 401


def test_cv_snapshot_isolation(client):
    company = register_and_login(client, "company@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    job = create_job(client, company, title="Snapshot Job")
    other_job = create_job(client, company, title="No CV Yet Job")

    # Applied without a CV: uploading one afterwards must not retro-
    # actively attach it to this application.
    no_cv_application = apply(client, candidate, other_job["id"]).json()
    assert no_cv_application["has_cv"] is False
    assert no_cv_application["cv_filename"] is None

    original = make_pdf("ORIGINAL-CV")
    assert upload_cv(client, candidate, original, filename="original.pdf").status_code == 201
    assert (
        client.get(
            f"/api/company/applications/{no_cv_application['id']}/cv",
            headers=company,
        ).status_code
        == 404
    )
    detail = client.get(
        f"/api/company/applications/{no_cv_application['id']}", headers=company
    ).json()
    assert detail["has_cv"] is False

    # Applied with a CV: the snapshot is frozen at apply time.
    application = apply(client, candidate, job["id"]).json()
    assert application["has_cv"] is True
    assert application["cv_filename"] == "original.pdf"
    assert application["cv_size_bytes"] == len(original)

    replaced = make_pdf("REPLACED-CV")
    assert upload_cv(client, candidate, replaced, filename="replaced.pdf").status_code == 200
    download = client.get(
        f"/api/company/applications/{application['id']}/cv", headers=company
    )
    assert download.status_code == 200
    assert download.content == original  # not the replacement
    assert download.headers["cache-control"] == "private, no-store"
    assert "original.pdf" in download.headers["content-disposition"]

    # Deleting the current CV does not remove the snapshot either,
    # while the candidate's own download now 404s.
    assert client.delete("/api/candidate/cv", headers=candidate).status_code == 204
    assert client.get("/api/candidate/cv/download", headers=candidate).status_code == 404
    download = client.get(
        f"/api/company/applications/{application['id']}/cv", headers=company
    )
    assert download.status_code == 200
    assert download.content == original
    applicants = client.get(
        f"/api/company/jobs/{job['id']}/applications", headers=company
    ).json()
    assert applicants["items"][0]["has_cv"] is True


def test_apply_after_deadline_rejected_deadline_day_allowed(client):
    company = register_and_login(client, "company@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    today = datetime.now(timezone.utc).date()
    expired = create_job(
        client,
        company,
        title="Expired Job",
        application_deadline=(today - timedelta(days=1)).isoformat(),
    )
    last_day = create_job(
        client,
        company,
        title="Last Day Job",
        application_deadline=today.isoformat(),
    )
    no_deadline = create_job(
        client, company, title="Open Job", application_deadline=None
    )

    rejected = apply(client, candidate, expired["id"])
    assert rejected.status_code == 409, rejected.text
    assert "deadline" in rejected.json()["detail"]
    # Nothing was created, and saving the expired job is still allowed.
    assert client.get("/api/candidate/applied-job-ids", headers=candidate).json() == []
    assert client.post(f"/api/jobs/{expired['id']}/save", headers=candidate).status_code == 201

    # The deadline day itself (UTC) and no-deadline jobs still accept.
    assert apply(client, candidate, last_day["id"]).status_code == 201
    assert apply(client, candidate, no_deadline["id"]).status_code == 201


def test_application_status_state_machine(client):
    company = register_and_login(client, "company@example.com", "company")
    candidate = register_and_login(client, "candidate@example.com", "candidate")
    job = create_job(client, company)
    application_id = apply(client, candidate, job["id"]).json()["id"]

    def patch(status):
        return client.patch(
            f"/api/applications/{application_id}/status",
            headers=company,
            json={"status": status},
        )

    # Skipping stages from pending is invalid; same status is idempotent.
    for invalid in ("interview", "offer"):
        response = patch(invalid)
        assert response.status_code == 409, response.text
        assert "pending" in response.json()["detail"]
    assert patch("pending").status_code == 200

    assert patch("reviewing").status_code == 200
    assert patch("pending").status_code == 409  # no going backwards
    assert patch("offer").status_code == 409  # no skipping interview
    assert patch("reviewing").status_code == 200  # idempotent

    assert patch("interview").status_code == 200
    assert patch("reviewing").status_code == 409
    assert patch("offer").status_code == 200
    # offer is terminal (same-status retry still OK).
    assert patch("rejected").status_code == 409
    assert patch("pending").status_code == 409
    assert patch("offer").status_code == 200

    # rejected is terminal too, reachable from any non-terminal stage.
    second_job = create_job(client, company, title="Second Job")
    second_id = apply(client, candidate, second_job["id"]).json()["id"]
    assert (
        client.patch(
            f"/api/applications/{second_id}/status",
            headers=company,
            json={"status": "rejected"},
        ).status_code
        == 200
    )
    for invalid in ("pending", "reviewing", "interview", "offer"):
        assert (
            client.patch(
                f"/api/applications/{second_id}/status",
                headers=company,
                json={"status": invalid},
            ).status_code
            == 409
        )


def test_cv_pdf_structural_validation(client):
    candidate = register_and_login(client, "candidate@example.com", "candidate")

    # Magic bytes + EOF only (the old test fixture) is not a real PDF.
    assert upload_cv(client, candidate, b"%PDF-1.4\n% fake\n%%EOF\n").status_code == 422
    # Truncated real PDF and header-spoofed garbage are rejected too.
    assert upload_cv(client, candidate, PDF_BYTES[: len(PDF_BYTES) // 2]).status_code == 422
    assert upload_cv(client, candidate, b"%PDF-1.4\n" + b"x" * 500).status_code == 422

    # JavaScript actions and embedded files are not accepted in a CV.
    with_js = make_pdf(
        "JS-CV",
        catalog_extra="/OpenAction << /S /JavaScript /JS (app.alert(1)) >>",
    )
    assert upload_cv(client, candidate, with_js).status_code == 422
    with_embedded = make_pdf(
        "EMBED-CV",
        catalog_extra="/Names << /EmbeddedFiles << /Names [(x) << /Type /Filespec >>] >> >>",
    )
    assert upload_cv(client, candidate, with_embedded).status_code == 422

    # Encrypted PDFs are rejected even with a known/empty password.
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("secret-password")
    buffer = io.BytesIO()
    writer.write(buffer)
    assert upload_cv(client, candidate, buffer.getvalue()).status_code == 422

    # A real PDF is accepted; a very long filename is truncated while
    # preserving the .pdf extension.
    long_name = "cv-" + "a" * 300 + ".pdf"
    created = upload_cv(client, candidate, PDF_BYTES, filename=long_name)
    assert created.status_code == 201, created.text
    assert len(created.json()["filename"]) == 255
    assert created.json()["filename"].endswith(".pdf")
