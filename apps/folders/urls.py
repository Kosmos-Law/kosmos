from django.urls import path

from apps.folders.views import (
    add,
    client_status,
    delete,
    manage,
    rename,
    select,
    unsorted,
)

app_name = "folders"

urlpatterns = [
    path("folders/client/<str:status>/", client_status, name="client"),
    path("folders/select/<int:folder_id>/", select, name="select"),
    path("folders/manage/", manage, name="manage"),
    path("folders/add/", add, name="add"),
    path("folders/rename/<int:folder_id>", rename, name="rename"),
    path("folders/delete/<int:folder_id>", delete, name="delete"),
    path("folders/unsorted/", unsorted, name="unsorted"),
]
