from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.http import require_safe

from .models import Task


@require_safe
def health(request):
    """起動確認。タスクの内容や件数は応答に含めない。"""
    try:
        Task.objects.exists()
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
