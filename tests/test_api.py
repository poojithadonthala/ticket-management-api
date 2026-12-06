def create_user(client, email="alex@example.test"):
    response = client.post("/users", json={"name": "Alex Example", "email": email})
    assert response.status_code == 201
    return response.json()


def create_ticket(client, user_id, **overrides):
    payload = {
        "title": "Printer is offline",
        "description": "Office printer cannot connect.",
        "status": "Open",
        "priority": "High",
        "user_id": user_id,
    }
    payload.update(overrides)
    response = client.post("/tickets", json=payload)
    assert response.status_code == 201
    return response.json()


def test_health_and_openapi(client):
    assert client.get("/health").json() == {"status": "healthy"}
    schema = client.get("/openapi.json").json()
    assert "/tickets" in schema["paths"]
    assert "/tickets/{ticket_id}/comments" in schema["paths"]


def test_create_and_read_user_ticket_comment(client):
    user = create_user(client)
    ticket = create_ticket(client, user["id"])
    comment = client.post(
        f"/tickets/{ticket['id']}/comments",
        json={"content": "I am investigating this issue.", "user_id": user["id"]},
    )
    assert comment.status_code == 201
    assert comment.json()["ticket_id"] == ticket["id"]

    fetched = client.get(f"/tickets/{ticket['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Printer is offline"

    comments = client.get(f"/tickets/{ticket['id']}/comments")
    assert comments.status_code == 200
    assert len(comments.json()) == 1


def test_ticket_pagination_and_filters(client):
    user = create_user(client)
    create_ticket(client, user["id"], title="High open", priority="High", status="Open")
    create_ticket(client, user["id"], title="Low closed", priority="Low", status="Closed")
    create_ticket(client, user["id"], title="Medium open", priority="Medium", status="Open")

    filtered = client.get("/tickets", params={"status": "Open", "priority": "High"})
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
    assert filtered.json()[0]["title"] == "High open"

    page = client.get("/tickets", params={"skip": 1, "limit": 1})
    assert page.status_code == 200
    assert len(page.json()) == 1


def test_patch_preserves_unspecified_fields_and_put_replaces(client):
    user = create_user(client)
    ticket = create_ticket(client, user["id"])
    patched = client.patch(f"/tickets/{ticket['id']}", json={"status": "In Progress"})
    assert patched.status_code == 200
    assert patched.json()["status"] == "In Progress"
    assert patched.json()["title"] == "Printer is offline"

    replaced = client.put(
        f"/tickets/{ticket['id']}",
        json={
            "title": "Updated ticket",
            "description": "Replacement description",
            "status": "Closed",
            "priority": "Low",
            "user_id": user["id"],
        },
    )
    assert replaced.status_code == 200
    assert replaced.json()["title"] == "Updated ticket"
    assert replaced.json()["status"] == "Closed"


def test_delete_returns_204_and_missing_resource_is_problem_details(client):
    user = create_user(client)
    ticket = create_ticket(client, user["id"])
    deleted = client.delete(f"/tickets/{ticket['id']}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    missing = client.get(f"/tickets/{ticket['id']}")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert missing.json()["status"] == 404
    assert missing.json()["title"] == "Ticket Not Found"


def test_validation_error_is_problem_details(client):
    response = client.post(
        "/users",
        json={"name": "", "email": "not-an-email"},
    )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["title"] == "Validation Error"
    assert body["status"] == 422
    assert body["errors"]


def test_duplicate_email_returns_conflict(client):
    create_user(client)
    response = client.post(
        "/users",
        json={"name": "Alex Again", "email": "alex@example.test"},
    )
    assert response.status_code == 409
    assert response.json()["status"] == 409


def test_unknown_user_and_comment_ticket_return_404(client):
    ticket = client.post(
        "/tickets",
        json={"title": "No owner", "description": "", "user_id": 999},
    )
    assert ticket.status_code == 404
    assert ticket.json()["status"] == 404

    comments = client.get("/tickets/999/comments")
    assert comments.status_code == 404


def test_query_values_are_bound_as_data_not_sql(client):
    user = create_user(client)
    create_ticket(client, user["id"], title="Normal ticket")
    response = client.get("/tickets", params={"status": "Open' OR 1=1 --"})
    assert response.status_code == 422
