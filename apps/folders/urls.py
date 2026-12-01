from django.urls import path

from apps.folders.views import (
    add,
    delete,
    delete_confirm,
    edit,
    manage,
)

app_name = "folders"

urlpatterns = [
    path("folders/", manage, name="manage"),
    path("folders/add/", add, name="add"),
    path("folders/edit/<str:folder_id>", edit, name="edit"),
    path(
        "folders/delete/<int:folder_id>/confirm", delete_confirm, name="delete-confirm"
    ),
    path("folders/delete/<int:folder_id>", delete, name="delete"),
]
