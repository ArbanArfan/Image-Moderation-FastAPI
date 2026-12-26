import pytest

BLUE = (30, 60, 200)
DARK_RED = (140, 10, 10)


def upload(client, data, headers, content_type="image/png"):
    return client.post(
        "/moderate", files={"file": ("photo.png", data, content_type)}, headers=headers
    )


def test_health_reports_database_state(client, store):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}
    store.online = False
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_requests_without_a_valid_token_are_rejected(client, picture, headers):
    assert upload(client, picture(BLUE), headers).status_code == 401


def test_only_admins_manage_tokens(client, member):
    assert client.get("/auth/tokens", headers=member).status_code == 403
    assert client.post("/auth/tokens", json={"name": "x"}, headers=member).status_code == 403


def test_token_is_shown_once_and_never_listed(client, admin):
    created = client.post("/auth/tokens", json={"name": "shop"}, headers=admin)
    assert created.status_code == 201
    listing = client.get("/auth/tokens", headers=admin)
    assert created.json()["token"] not in listing.text
    assert "hash" not in listing.text


def test_deleted_token_stops_working(client, admin, member):
    token_id = client.get("/auth/me", headers=member).json()["id"]
    assert client.delete(f"/auth/tokens/{token_id}", headers=admin).status_code == 204
    assert client.get("/auth/me", headers=member).status_code == 401
    assert client.delete(f"/auth/tokens/{token_id}", headers=admin).status_code == 404


def test_plain_image_is_safe(client, member, picture):
    body = upload(client, picture(BLUE), member).json()
    assert body["is_safe"] is True
    assert body["risk_score"] == 0
    assert body["engine"] == "heuristic-demo"


def test_flagged_image_names_the_category(client, member, picture):
    body = upload(client, picture(DARK_RED), member).json()
    assert body["is_safe"] is False
    assert [c["name"] for c in body["categories"] if c["flagged"]] == ["violence"]


def test_file_content_is_checked_not_its_declared_type(client, member):
    assert upload(client, b"not an image", member).status_code == 400


def test_truncated_image_is_rejected(client, member, picture):
    data = picture(BLUE, "JPEG", (400, 400))
    assert upload(client, data[: len(data) // 2], member).status_code == 400


def test_large_file_is_rejected(client, member):
    assert upload(client, b"0" * (1024 * 1024 + 1), member).status_code == 413


def test_usage_is_private_to_each_token(client, admin, member, picture):
    upload(client, picture(BLUE), member)
    assert [r["endpoint"] for r in client.get("/usage", headers=member).json()] == ["moderate"]
    assert client.get("/usage", headers=admin).json() == []
    token_id = client.get("/auth/me", headers=member).json()["id"]
    assert client.get(f"/usage/{token_id}", headers=member).status_code == 403
    assert len(client.get(f"/usage/{token_id}", headers=admin).json()) == 1
