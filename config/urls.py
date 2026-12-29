from django.shortcuts import redirect
from django.urls import include, path

# React interface at "/", its JSON API at "/api/", the server-rendered classic interface at "/classic/".
urlpatterns = [
    path("classic/", include("factory.urls")),
    path("app/", lambda request: redirect("/")),
    path("", include("factory.api_urls")),
]
