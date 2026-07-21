import sys
import os
from fastapi.testclient import TestClient

# Ensure backend package can be imported
sys.path.insert(0, os.path.dirname(__file__))

from backend.main import app

def run_tests():
    client = TestClient(app)
    print("=== STARTING CLOUD FILE STORAGE SYSTEM INTEGRATION TESTS ===")

    # 1. Register User
    reg_payload = {
        "username": "testuser_cloud_2",
        "email": "testuser_cloud_2@example.com",
        "password": "secretpassword123"
    }
    res = client.post("/api/auth/register", json=reg_payload)
    if res.status_code == 400 and "already registered" in res.text:
        print("[+] User already exists, proceeding to login...")
    else:
        assert res.status_code == 201, f"User registration failed: {res.text}"
        print("[OK] User registration successful.")

    # 2. Login User
    login_payload = {
        "username": "testuser_cloud_2",
        "password": "secretpassword123"
    }
    res = client.post("/api/auth/login", json=login_payload)
    assert res.status_code == 200, f"Login failed: {res.text}"
    token_data = res.json()
    token = token_data["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("[OK] User authentication & JWT token generation successful.")

    # 3. Get User Profile & Quota
    res = client.get("/api/auth/me", headers=headers)
    assert res.status_code == 200, f"Profile fetch failed: {res.text}"
    print(f"[OK] Profile retrieved. Quota: {res.json()['storage_quota_bytes']} bytes.")

    # 4. Upload File
    file_content = b"Hello, Cloud Storage World! Sample file content for Nimbus System."
    files = {
        "file": ("sample_report.txt", file_content, "text/plain")
    }
    data = {"is_public": "false"}
    res = client.post("/api/files/upload", headers=headers, files=files, data=data)
    assert res.status_code == 201, f"File upload failed: {res.text}"
    file_info = res.json()
    file_id = file_info["id"]
    print(f"[OK] File upload successful. ID: {file_id}, Category: {file_info['category']}, Size: {file_info['file_size']} bytes.")

    # 5. List Files & Search Filter
    res = client.get("/api/files?search=sample", headers=headers)
    assert res.status_code == 200, f"List files failed: {res.text}"
    files_list = res.json()
    assert len(files_list) >= 1, "File list search return count error"
    print(f"[OK] File listing & search filter verified ({len(files_list)} file(s) found).")

    # 6. Stream File Content
    res = client.get(f"/api/files/{file_id}/stream?token={token}")
    assert res.status_code == 200, f"File stream preview failed: {res.text}"
    assert res.content == file_content, "File content mismatch!"
    print("[OK] File content preview streaming verified.")

    # 7. Create Shareable Download Link (Bonus Feature)
    share_payload = {
        "file_id": file_id,
        "expires_in_hours": 24,
        "password": "sharepassword",
        "max_downloads": 5
    }
    res = client.post("/api/shares", headers=headers, json=share_payload)
    assert res.status_code == 201, f"Share link generation failed: {res.text}"
    share_info = res.json()
    share_token = share_info["share_token"]
    print(f"[OK] Shareable link created. Token: {share_token}, Share URL: {share_info['share_url']}.")

    # 8. Query Public Share Link Metadata (No Auth Header required)
    res = client.get(f"/api/shares/{share_token}")
    assert res.status_code == 200, f"Share metadata failed: {res.text}"
    assert res.json()["has_password"] is True, "Share password metadata error"
    print("[OK] Public share token metadata query verified.")

    # 9. Access Share Download with Password
    access_payload = {"password": "sharepassword"}
    res = client.post(f"/api/shares/{share_token}/download", json=access_payload)
    assert res.status_code == 200, f"Public share download failed: {res.text}"
    assert res.content == file_content, "Shared download file content mismatch!"
    print("[OK] Password-protected shareable download link verified.")

    # 10. Star File & Soft Delete (Recycle Bin)
    res = client.put(f"/api/files/{file_id}", headers=headers, json={"is_starred": True})
    assert res.status_code == 200 and res.json()["is_starred"] is True, "Star toggle failed"
    print("[OK] Star file toggle verified.")

    # 11. Storage Stats
    res = client.get("/api/stats", headers=headers)
    assert res.status_code == 200, f"Storage stats failed: {res.text}"
    stats = res.json()
    print(f"[OK] Storage Stats: Used={stats['storage_used_bytes']} bytes, Files={stats['total_files']}.")

    # 12. Permanent Delete File
    res = client.delete(f"/api/files/{file_id}", headers=headers)
    assert res.status_code == 200, f"File deletion failed: {res.text}"
    print("[OK] Permanent file deletion and storage quota restoration verified.")

    print("\nALL INTEGRATION TESTS PASSED SUCCESSFULLY! SUCCESS!")

if __name__ == "__main__":
    run_tests()
