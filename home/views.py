import json
from datetime import date

from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from .models import Task


def _task_data(task):
    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "completed": task.completed,
        "priority": task.priority,
        "due_date": task.due_date.isoformat() if task.due_date else None,
    }


def _json_body(request):
    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _validate_task_fields(data, *, creating=False):
    allowed_fields = {"title", "description", "completed", "priority", "due_date"}
    if set(data) - allowed_fields:
        return "Unsupported task field."
    if creating and "title" not in data:
        return "A title is required."
    if "title" in data:
        if not isinstance(data["title"], str) or not data["title"].strip():
            return "Title must be a non-empty string."
        if len(data["title"].strip()) > 200:
            return "Title must be 200 characters or fewer."
    if "description" in data and not isinstance(data["description"], str):
        return "Description must be a string."
    if "completed" in data and type(data["completed"]) is not bool:
        return "Completed must be true or false."
    if "priority" in data and (
        not isinstance(data["priority"], str)
        or data["priority"] not in Task.Priority.values
    ):
        return "Priority must be low, medium, or high."
    if "due_date" in data and data["due_date"] not in (None, ""):
        if not isinstance(data["due_date"], str):
            return "Due date must be an ISO date (YYYY-MM-DD) or null."
        try:
            date.fromisoformat(data["due_date"])
        except ValueError:
            return "Due date must be a valid ISO date (YYYY-MM-DD)."
    if not creating and not data:
        return "Provide at least one field to update."
    return None


def _parse_due_date(value):
    return date.fromisoformat(value) if value else None


@require_http_methods(["GET", "POST"])
def task_collection(request):
    if request.method == "GET":
        tasks = Task.objects.order_by("-id")
        return JsonResponse({"tasks": [_task_data(task) for task in tasks]})

    data = _json_body(request)
    if data is None:
        return JsonResponse({"error": "Request body must be a JSON object."}, status=400)
    error = _validate_task_fields(data, creating=True)
    if error:
        return JsonResponse({"error": error}, status=400)

    task = Task.objects.create(
        title=data["title"].strip(),
        description=data.get("description", "").strip(),
        completed=data.get("completed", False),
        priority=data.get("priority", Task.Priority.MEDIUM),
        due_date=_parse_due_date(data.get("due_date")),
    )
    return JsonResponse(_task_data(task), status=201)


@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
def task_detail(request, task_id):
    task = get_object_or_404(Task, pk=task_id)

    if request.method == "GET":
        return JsonResponse(_task_data(task))

    if request.method == "DELETE":
        task.delete()
        return HttpResponse(status=204)

    data = _json_body(request)
    if data is None:
        return JsonResponse({"error": "Request body must be a JSON object."}, status=400)
    error = _validate_task_fields(data)
    if error:
        return JsonResponse({"error": error}, status=400)

    if "title" in data:
        task.title = data["title"].strip()
    if "description" in data:
        task.description = data["description"].strip()
    if "completed" in data:
        task.completed = data["completed"]
    if "priority" in data:
        task.priority = data["priority"]
    if "due_date" in data:
        task.due_date = _parse_due_date(data["due_date"])
    task.save()
    return JsonResponse(_task_data(task))


def home(request):
    task_filter = request.GET.get("filter", "all")
    tasks = Task.objects.order_by("completed", "-id")
    if task_filter == "active":
        tasks = tasks.filter(completed=False)
    elif task_filter == "completed":
        tasks = tasks.filter(completed=True)
    else:
        task_filter = "all"

    return render(
        request,
        "home/home.html",
        {
            "tasks": tasks,
            "active_filter": task_filter,
            "total_count": Task.objects.count(),
            "active_count": Task.objects.filter(completed=False).count(),
            "completed_count": Task.objects.filter(completed=True).count(),
        },
    )


@require_POST
def add_task(request):
    title = request.POST.get("title", "").strip()
    description = request.POST.get("description", "").strip()
    priority = request.POST.get("priority", Task.Priority.MEDIUM)
    due_date = request.POST.get("due_date", "").strip() or None
    data = {
        "title": title,
        "description": description,
        "priority": priority,
        "due_date": due_date,
    }

    error = _validate_task_fields(data, creating=True)
    if error:
        messages.error(request, error)
    else:
        Task.objects.create(
            title=title,
            description=description,
            priority=priority,
            due_date=_parse_due_date(due_date),
        )
        messages.success(request, "Task added to your list.")

    return redirect("home")


@require_http_methods(["GET", "POST"])
def edit_task(request, task_id):
    task = get_object_or_404(Task, pk=task_id)
    form_data = {
        "title": task.title,
        "description": task.description,
        "priority": task.priority,
        "due_date": task.due_date.isoformat() if task.due_date else "",
    }

    if request.method == "POST":
        form_data = {
            "title": request.POST.get("title", "").strip(),
            "description": request.POST.get("description", "").strip(),
            "priority": request.POST.get("priority", ""),
            "due_date": request.POST.get("due_date", "").strip() or None,
        }
        error = _validate_task_fields(form_data)
        if error:
            messages.error(request, error)
        else:
            task.title = form_data["title"]
            task.description = form_data["description"]
            task.priority = form_data["priority"]
            task.due_date = _parse_due_date(form_data["due_date"])
            task.save(update_fields=["title", "description", "priority", "due_date"])
            messages.success(request, "Task updated.")
            return redirect("home")

    return render(
        request,
        "home/edit_task.html",
        {
            "task": task,
            "form_data": form_data,
            "priorities": Task.Priority.choices,
        },
    )


@require_POST
def toggle_task(request, task_id):
    task = get_object_or_404(Task, pk=task_id)
    task.completed = not task.completed
    task.save(update_fields=["completed"])
    return redirect("home")


@require_POST
def delete_task(request, task_id):
    task = get_object_or_404(Task, pk=task_id)
    task.delete()
    messages.success(request, "Task removed.")
    return redirect("home")
