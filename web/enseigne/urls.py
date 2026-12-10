# adapte de tp-mlops/tp11-projet/web_django/banque/urls.py (TP11)
from django.contrib import admin
from django.urls import path

from commandes import views

urlpatterns = [
    path("", views.commander, name="commander"),               # la page du chef de rayon
    path("historique/", views.historique, name="historique"),  # les commandes conseillees
    path("admin/", admin.site.urls),                           # l'administration
]
