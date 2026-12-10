"""
Tests for task API endpoints.
"""
import pytest

import main


@pytest.fixture(autouse=True)
def clear_tasks():
    """Tasks live in module memory, so reset them around each test."""
    main.tasks.clear()
    main.next_task_number = 1
    yield
    main.tasks.clear()
    main.next_task_number = 1


NEW_TASK = {"title": "Check Q4 stock", "priority": "high", "dueDate": "2026-12-20"}


class TestTasksEndpoints:
    """Test suite for task-related endpoints."""

    def test_get_tasks_starts_empty(self, client):
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_task(self, client):
        response = client.post("/api/tasks", json=NEW_TASK)
        assert response.status_code == 201

        task = response.json()
        assert task["id"] == "task-1"
        assert task["status"] == "pending"
        assert task["title"] == "Check Q4 stock"
        assert client.get("/api/tasks").json() == [task]

    def test_get_tasks_newest_first(self, client):
        client.post("/api/tasks", json=NEW_TASK)
        client.post("/api/tasks", json={**NEW_TASK, "title": "Second"})

        ids = [t["id"] for t in client.get("/api/tasks").json()]
        assert ids == ["task-2", "task-1"]

    @pytest.mark.parametrize("bad", [{"title": "   "}, {"priority": "urgent"}])
    def test_create_task_invalid(self, client, bad):
        response = client.post("/api/tasks", json={**NEW_TASK, **bad})
        assert response.status_code == 400
        assert client.get("/api/tasks").json() == []

    def test_toggle_task(self, client):
        task_id = client.post("/api/tasks", json=NEW_TASK).json()["id"]

        assert client.patch(f"/api/tasks/{task_id}").json()["status"] == "completed"
        assert client.patch(f"/api/tasks/{task_id}").json()["status"] == "pending"

    def test_delete_task_does_not_reuse_id(self, client):
        task_id = client.post("/api/tasks", json=NEW_TASK).json()["id"]

        assert client.delete(f"/api/tasks/{task_id}").status_code == 200
        assert client.get("/api/tasks").json() == []
        assert client.post("/api/tasks", json=NEW_TASK).json()["id"] == "task-2"

    @pytest.mark.parametrize("method", ["patch", "delete"])
    def test_missing_task(self, client, method):
        response = getattr(client, method)("/api/tasks/task-999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
