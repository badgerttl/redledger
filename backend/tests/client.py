import os
from fastapi.testclient import TestClient as BaseClient

class TestClient(BaseClient):
    __test__ = False
    def __enter__(self):
        super().__enter__()
        response = self.post("/api/auth/login", json={"username": "admin", "password": os.environ["REDLEDGER_ADMIN_PASSWORD"]})
        assert response.status_code == 200, response.text
        self.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return self
    def __exit__(self, *args):
        self.post("/api/auth/logout")
        return super().__exit__(*args)
