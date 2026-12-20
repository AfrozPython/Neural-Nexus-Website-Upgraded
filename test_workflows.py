"""Automated end-to-end test suite verifying all 15 workflows from the specification."""

from __future__ import annotations

import io
import os
import shutil
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient


def make_minimal_pdf(label: str = "Test Manual") -> bytes:
    """Create a valid minimal PDF byte payload."""
    body = f"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >> endobj
4 0 obj << /Length 44 >> stream
BT /F1 18 Tf 72 720 Td ({label}) Tj ET
endstream endobj
xref
0 5
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000202 00000 n 
trailer << /Size 5 /Root 1 0 R >>
startxref
298
%%EOF
"""
    return body.encode("latin-1")


def run_all_tests() -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="nnai_test_"))
    try:
        os.environ["DATABASE_PATH"] = str(tmp_dir / "test.db")
        os.environ["MANUALS_STORAGE_DIR"] = str(tmp_dir / "manuals")
        os.environ["COVERS_STORAGE_DIR"] = str(tmp_dir / "covers")
        os.environ["BACKUPS_STORAGE_DIR"] = str(tmp_dir / "backups")
        os.environ["ADMIN_INITIAL_USERNAME"] = "Admin"
        os.environ["ADMIN_INITIAL_PASSWORD"] = "Afroz@123"
        os.environ["SESSION_COOKIE_SECURE"] = "false"

        # Import after env vars are set
        from app.main import app

        with TestClient(app) as client:
            # 15. Unauthorized visitors cannot access Admin APIs or pages
            r_unauth_api = client.get("/api/admin/dashboard")
            assert r_unauth_api.status_code == 401, f"Expected 401, got {r_unauth_api.status_code}"
            r_unauth_page = client.get("/admin", follow_redirects=False)
            assert r_unauth_page.status_code == 302 and "/admin/login" in r_unauth_page.headers["location"]
            print("[PASS] 15. Unauthorized visitors blocked from Admin pages and APIs")

            # Verify public pages load cleanly
            assert client.get("/").status_code == 200
            assert client.get("/manuals").status_code == 200
            cats = client.get("/api/public/categories").json()["categories"]
            assert len(cats) == 20, f"Expected 20 seeded categories, got {len(cats)}"
            print("[PASS] Public Home, Library & 20 seeded categories verified")

            # 1. Visitor submits a student enquiry (+ duplicate prevention check)
            enq_payload = {
                "full_name": "Aarav Sharma",
                "mobile_number": "9876543210",
                "email": "aarav@example.com",
                "course_interested": "RAG and Agentic AI",
                "city_location": "Gurugram",
                "qualification": "B.Tech",
                "submission_key": "test-sub-key-001",
            }
            r_enq = client.post("/api/public/enquiries", json=enq_payload)
            assert r_enq.status_code == 201, r_enq.text
            enq_id = r_enq.json()["enquiry_id"]
            assert enq_id.startswith("ENQ-")

            # Duplicate check must return 409
            r_dup = client.post("/api/public/enquiries", json=enq_payload)
            assert r_dup.status_code == 409, f"Expected 409 duplicate rejection, got {r_dup.status_code}"
            print(f"[PASS] 1. Student enquiry created ({enq_id}) & duplicate prevented")

            # Ensure initial password is NOT leaked in frontend HTML
            login_html = client.get("/admin/login").text
            assert "Afroz@123" not in login_html, "Password leaked in login HTML!"
            print("[PASS] Security check: initial password never exposed in frontend HTML")

            # 2. Admin logs in directly with Admin / Afroz@123 (no forced password change)
            r_login = client.post("/api/admin/login", json={"username": "Admin", "password": "Afroz@123"})
            assert r_login.status_code == 200, r_login.text
            login_data = r_login.json()
            assert login_data["must_change_password"] is False
            assert login_data["redirect_url"] == "/admin"
            csrf = login_data["csrf_token"]
            assert client.get("/api/admin/dashboard").status_code == 200

            # Optional password change still works when desired
            new_pw = "NexusAdmin#2026"
            r_pw = client.post(
                "/api/admin/change-password",
                headers={"X-CSRF-Token": csrf},
                json={"current_password": "Afroz@123", "new_password": new_pw, "confirm_password": new_pw},
            )
            assert r_pw.status_code == 200, r_pw.text
            print("[PASS] 2. Direct Admin / Afroz@123 login & optional password change verified")

            # 3. Admin uploads a new PDF manual
            cat_id = cats[0]["id"]
            r_create = client.post(
                "/api/admin/manuals",
                headers={"X-CSRF-Token": csrf},
                data={
                    "title": "Test Production RAG Manual",
                    "short_description": "Initial short description.",
                    "detailed_description": "Initial detailed description.",
                    "category_id": str(cat_id),
                    "page_count": "75",
                    "difficulty_level": "Advanced",
                    "author": "Neural Nexus AI Institute",
                    "publication_date": "2026-12-20",
                    "tags": "rag, test, pdf",
                    "status_val": "Published",
                },
                files={"pdf_file": ("prod_rag.pdf", make_minimal_pdf("Production RAG v1"), "application/pdf")},
            )
            assert r_create.status_code == 201, r_create.text
            manual_id = r_create.json()["manual"]["id"]
            print(f"[PASS] 3. Admin uploaded new PDF manual (id={manual_id})")

            # 4. Manual appears on the public website
            pub_manuals = client.get("/api/public/manuals?search=Test Production RAG").json()["manuals"]
            assert any(m["id"] == manual_id for m in pub_manuals)
            print("[PASS] 4. Uploaded manual visible immediately on public library")

            # 5 & 6. Admin edits description WITHOUT re-uploading PDF -> reflects immediately
            updated_desc = "Updated industry-oriented RAG manual with hybrid search and evaluation."
            r_desc = client.patch(
                f"/api/admin/manuals/{manual_id}/description",
                headers={"X-CSRF-Token": csrf},
                json={"short_description": updated_desc, "detailed_description": "Expanded syllabus."},
            )
            assert r_desc.status_code == 200, r_desc.text
            pub_detail = client.get(f"/api/public/manuals/{manual_id}").json()
            assert pub_detail["short_description"] == updated_desc
            print("[PASS] 5 & 6. Description updated without re-uploading PDF & live immediately")

            # Verify direct shareable manual link redirects cleanly
            r_share = client.get(f"/manuals/{manual_id}", follow_redirects=False)
            assert r_share.status_code == 302 and f"/manuals?manual={manual_id}" in r_share.headers["location"]
            print("[PASS] Direct shareable manual link (/manuals/{id}) verified")

            # Verify permanent DB BLOB persistence even if disk files are removed
            shutil.rmtree(tmp_dir / "manuals", ignore_errors=True)
            shutil.rmtree(tmp_dir / "covers", ignore_errors=True)

            # 7, 8, 9. Visitor registers to download PDF -> gets valid PDF from DB BLOB -> record stored
            # First verify invalid token cannot bypass registration
            assert client.get("/api/public/downloads/invalid-fake-token").status_code == 403

            r_dl_req = client.post(
                f"/api/public/manuals/{manual_id}/request-download",
                json={"full_name": "Priya Verma", "mobile_number": "9123456789", "email": "priya@example.com"},
            )
            assert r_dl_req.status_code == 200, r_dl_req.text
            dl_url = r_dl_req.json()["download_url"]
            dl_rec_id = r_dl_req.json()["download_record_id"]
            assert dl_rec_id.startswith("DWN-")

            r_pdf = client.get(dl_url)
            assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF-")
            # Single-use token cannot be replayed
            assert client.get(dl_url).status_code == 403
            print(f"[PASS] 7, 8 & 9. Gated PDF download succeeded ({dl_rec_id}) & token invalidated")

            # 10. Admin views download statistics & records separately from enquiries
            dash = client.get("/api/admin/dashboard").json()
            assert dash["kpis"]["total_downloads"] >= 1
            assert dash["kpis"]["total_enquiries"] >= 1
            enq_list = client.get("/api/admin/enquiries").json()["enquiries"]
            dl_list = client.get("/api/admin/downloads").json()["downloads"]
            assert any(e["enquiry_id"] == enq_id for e in enq_list)
            assert any(d["download_record_id"] == dl_rec_id for d in dl_list)
            print("[PASS] 10. Admin download statistics & separate enquiry/download storage verified")

            # 11. Admin exports enquiries and downloads to Excel (.xlsx)
            r_exp_e = client.get("/api/admin/enquiries/export")
            assert r_exp_e.status_code == 200 and r_exp_e.content[:2] == b"PK"
            r_exp_d = client.get("/api/admin/downloads/export")
            assert r_exp_d.status_code == 200 and r_exp_d.content[:2] == b"PK"
            print("[PASS] 11. Excel (.xlsx) exports for enquiries & downloads verified")

            # 12. Admin replaces an existing PDF
            r_replace = client.put(
                f"/api/admin/manuals/{manual_id}",
                headers={"X-CSRF-Token": csrf},
                data={
                    "title": "Test Production RAG Manual v2",
                    "short_description": updated_desc,
                    "detailed_description": "Expanded syllabus v2.",
                    "category_id": str(cat_id),
                    "page_count": "92",
                    "difficulty_level": "Advanced",
                    "author": "Neural Nexus AI Institute",
                    "publication_date": "2026-12-20",
                    "tags": "rag, v2",
                    "status_val": "Published",
                },
                files={"pdf_file": ("prod_rag_v2.pdf", make_minimal_pdf("Production RAG v2"), "application/pdf")},
            )
            assert r_replace.status_code == 200, r_replace.text
            r_dl2 = client.post(
                f"/api/public/manuals/{manual_id}/request-download",
                json={"full_name": "Rohan Das", "mobile_number": "9988776655", "email": "rohan@example.com"},
            )
            pdf_v2 = client.get(r_dl2.json()["download_url"]).content
            assert b"Production RAG v2" in pdf_v2
            print("[PASS] 12. Admin replaced existing PDF successfully")

            # 13. Admin deletes a manual while preserving historical download records
            r_del = client.delete(f"/api/admin/manuals/{manual_id}", headers={"X-CSRF-Token": csrf})
            assert r_del.status_code == 200
            dl_after = client.get("/api/admin/downloads").json()["downloads"]
            assert any(d["download_record_id"] == dl_rec_id for d in dl_after), "Historical download record was lost!"
            print("[PASS] 13. Manual deleted while historical download records remained preserved")

            # Backup download test
            r_bak = client.get("/api/admin/backup/download")
            assert r_bak.status_code == 200 and len(r_bak.content) > 4096
            print("[PASS] Database backup download verified")

            # Logout
            r_out = client.post("/api/admin/logout", headers={"X-CSRF-Token": csrf})
            assert r_out.status_code == 200
            assert client.get("/api/admin/dashboard").status_code == 401

        # 14. Persistence after application restart (fresh TestClient instance)
        with TestClient(app) as client2:
            r_relogin = client2.post("/api/admin/login", json={"username": "Admin", "password": new_pw})
            assert r_relogin.status_code == 200, "Changed password did not persist!"
            enqs_after = client2.get("/api/admin/enquiries").json()["enquiries"]
            dls_after = client2.get("/api/admin/downloads").json()["downloads"]
            assert any(e["enquiry_id"] == enq_id for e in enqs_after)
            assert any(d["download_record_id"] == dl_rec_id for d in dls_after)
            print("[PASS] 14. All data & updated password persisted across application restart")

        print("\nALL 15 END-TO-END WORKFLOWS PASSED SUCCESSFULLY!")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    run_all_tests()
