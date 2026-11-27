"""Tests for /cases endpoints."""
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


def test_create_and_get_case():
    session_id = "test_sess_001"
    headers = {"X-Session-ID": session_id}

    # 1. Create Case
    create_payload = {
        "session_id": session_id,
        "issue_type": "tenancy",
        "title": "Dispute with Landlord Sharma in Noida",
        "description": "Landlord deducted 50000 rupees security deposit without any repair receipts.",
        "entities": {
            "opposing_party": "Landlord Sharma",
            "location": "Noida",
            "amount": 50000
        }
    }
    create_resp = client.post("/cases", json=create_payload, headers=headers)
    assert create_resp.status_code == 200
    case_data = create_resp.json()
    case_id = case_data["case_id"]
    assert case_id.startswith("case_")
    assert case_data["entities"]["locality_bucket"] == "Noida / Greater Noida (UP)"
    assert case_data["entities"]["amount_bucket"] == "₹25,000–₹1,00,000"

    # 2. Get Case by ID
    get_resp = client.get(f"/cases/{case_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["case_id"] == case_id

    # 3. Patch Case
    patch_payload = {
        "title": "Updated Dispute with Landlord Sharma",
        "consent_status": "granted"
    }
    patch_resp = client.patch(f"/cases/{case_id}", json=patch_payload, headers=headers)
    assert patch_resp.status_code == 200
    assert patch_resp.json()["title"] == "Updated Dispute with Landlord Sharma"
    assert patch_resp.json()["consent_status"] == "granted"

    # 4. List Cases
    list_resp = client.get("/cases", headers=headers)
    assert list_resp.status_code == 200
    assert len(list_resp.json()) >= 1

    # 5. Save and List Case Drafts (Step 2 persistence check)
    save_draft_resp = client.post(
        f"/cases/{case_id}/drafts",
        json={"action_type": "notice", "title": "Test Notice", "content": "Demand Rs 50,000"},
        headers=headers,
    )
    assert save_draft_resp.status_code == 200
    drafts_resp = client.get(f"/cases/{case_id}/drafts", headers=headers)
    assert drafts_resp.status_code == 200
    assert any(d["title"] == "Test Notice" for d in drafts_resp.json()["drafts"])

    # 6. Upload Evidence Document & Extract Facts
    upload_resp = client.post(
        f"/cases/{case_id}/evidence/upload",
        files={"file": ("lease_notice.txt", b"Paid Rs 50000 deposit on 10-01-2026 in Noida.", "text/plain")},
        data={"title": "Signed Lease Receipt", "category": "receipt"},
        headers=headers,
    )
    assert upload_resp.status_code == 200
    assert any(e["source_filename"] == "lease_notice.txt" for e in upload_resp.json()["evidence"])

    # 7. DPDP Data Export & Erasure
    exp_resp = client.get("/privacy/export", headers=headers)
    assert exp_resp.status_code == 200
    assert len(exp_resp.json()["cases"]) >= 1

    erase_resp = client.delete("/privacy/erasure", headers=headers)
    assert erase_resp.status_code == 200
    assert erase_resp.json()["status"] == "erased"
    assert client.get(f"/cases/{case_id}", headers=headers).status_code == 404
