import json

from django.test import TestCase

from .models import Task


class TaskListTests(TestCase):
    def test_home_displays_tasks_and_counts(self):
        Task.objects.create(title="Plan the week")
        Task.objects.create(title="Water the plants", completed=True)

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Plan the week")
        self.assertContains(response, "Water the plants")
        self.assertEqual(response.context["active_count"], 1)
        self.assertEqual(response.context["completed_count"], 1)

    def test_task_filters_only_show_matching_tasks(self):
        Task.objects.create(title="Still to do")
        Task.objects.create(title="Already done", completed=True)

        response = self.client.get("/", {"filter": "completed"})

        self.assertContains(response, "Already done")
        self.assertNotContains(response, "Still to do")

    def test_add_task_trims_title_and_description(self):
        response = self.client.post(
            "/tasks/add/",
            {
                "title": "  Write a note  ",
                "description": "  Keep it short  ",
                "priority": "high",
                "due_date": "2026-12-20",
            },
        )

        task = Task.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(task.title, "Write a note")
        self.assertEqual(task.description, "Keep it short")
        self.assertEqual(task.priority, Task.Priority.HIGH)
        self.assertEqual(task.due_date.isoformat(), "2026-12-20")

    def test_edit_task_updates_title_and_description(self):
        task = Task.objects.create(
            title="Original",
            description="Old note",
            completed=True,
            priority=Task.Priority.LOW,
        )

        response = self.client.post(
            f"/tasks/{task.pk}/edit/",
            {
                "title": "  Updated  ",
                "description": "  New note  ",
                "priority": "high",
                "due_date": "2026-12-20",
            },
        )

        task.refresh_from_db()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(task.title, "Updated")
        self.assertEqual(task.description, "New note")
        self.assertTrue(task.completed)
        self.assertEqual(task.priority, Task.Priority.HIGH)
        self.assertEqual(task.due_date.isoformat(), "2026-12-20")

    def test_edit_task_rejects_blank_title(self):
        task = Task.objects.create(title="Keep this")

        response = self.client.post(
            f"/tasks/{task.pk}/edit/",
            {
                "title": "   ",
                "description": "Changed note",
                "priority": task.priority,
                "due_date": "",
            },
        )

        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(task.title, "Keep this")
        self.assertEqual(task.description, "")

    def test_blank_task_is_not_created(self):
        self.client.post("/tasks/add/", {"title": "   "})

        self.assertEqual(Task.objects.count(), 0)

    def test_task_can_be_toggled_and_deleted(self):
        task = Task.objects.create(title="Read a chapter")

        toggle_response = self.client.post(f"/tasks/{task.pk}/toggle/")
        task.refresh_from_db()

        self.assertEqual(toggle_response.status_code, 302)
        self.assertTrue(task.completed)

        delete_response = self.client.post(f"/tasks/{task.pk}/delete/")
        self.assertEqual(delete_response.status_code, 302)
        self.assertFalse(Task.objects.filter(pk=task.pk).exists())

    def test_task_actions_reject_get_requests(self):
        task = Task.objects.create(title="Keep this safe")

        response = self.client.get(f"/tasks/{task.pk}/delete/")

        self.assertEqual(response.status_code, 405)
        self.assertTrue(Task.objects.filter(pk=task.pk).exists())


class TaskApiTests(TestCase):
    def test_get_collection_returns_tasks(self):
        task = Task.objects.create(title="Read a book", description="One chapter")

        response = self.client.get("/api/tasks/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tasks"], [{
            "id": task.id,
            "title": "Read a book",
            "description": "One chapter",
            "completed": False,
            "priority": "medium",
            "due_date": None,
        }])

    def test_post_creates_task(self):
        response = self.client.post(
            "/api/tasks/",
            data=json.dumps({
                "title": "  Take a walk  ",
                "description": "  Outside  ",
                "priority": "high",
                "due_date": "2026-12-20",
            }),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["title"], "Take a walk")
        self.assertEqual(response.json()["description"], "Outside")
        self.assertEqual(response.json()["priority"], "high")
        self.assertEqual(response.json()["due_date"], "2026-12-20")

    def test_api_rejects_invalid_priority_and_due_date(self):
        for field, value in (("priority", "urgent"), ("due_date", "not-a-date")):
            with self.subTest(field=field):
                response = self.client.post(
                    "/api/tasks/",
                    data=json.dumps({"title": "A task", field: value}),
                    content_type="application/json",
                )

                self.assertEqual(response.status_code, 400)
        self.assertEqual(Task.objects.count(), 0)

    def test_post_rejects_missing_title(self):
        response = self.client.post(
            "/api/tasks/",
            data=json.dumps({"description": "No title"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Task.objects.count(), 0)

    def test_detail_can_be_read_updated_and_deleted(self):
        task = Task.objects.create(title="Original")

        get_response = self.client.get(f"/api/tasks/{task.pk}/")
        update_response = self.client.patch(
            f"/api/tasks/{task.pk}/",
            data=json.dumps({
                "title": "Updated",
                "completed": True,
                "priority": "high",
                "due_date": "2026-12-20",
            }),
            content_type="application/json",
        )
        delete_response = self.client.delete(f"/api/tasks/{task.pk}/")

        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(get_response.json()["title"], "Original")
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(update_response.json()["title"], "Updated")
        self.assertTrue(update_response.json()["completed"])
        self.assertEqual(update_response.json()["priority"], "high")
        self.assertEqual(update_response.json()["due_date"], "2026-12-20")
        self.assertEqual(delete_response.status_code, 204)
        self.assertFalse(Task.objects.filter(pk=task.pk).exists())

    def test_update_rejects_invalid_json(self):
        task = Task.objects.create(title="Keep this")

        response = self.client.put(
            f"/api/tasks/{task.pk}/",
            data="{invalid",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        task.refresh_from_db()
        self.assertEqual(task.title, "Keep this")
