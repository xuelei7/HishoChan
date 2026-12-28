from django.urls import path

from planner import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("api/v1/tasks/", views.tasks),
    path("api/v1/tasks/<int:task_id>/", views.task_detail),
    path("api/v1/task-changes/", views.task_changes),
    path("api/v1/proposals/", views.proposal),
    path("api/v1/settings/", views.settings),
    path("api/v1/operations/<uuid:operation_id>/", views.operation),
]
