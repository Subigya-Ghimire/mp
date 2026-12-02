from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import SavedTutorialViewSet, generate_tutorial

router = DefaultRouter()
router.register(r'', SavedTutorialViewSet, basename='saved-tutorial')

urlpatterns = [
    path('generate/', generate_tutorial, name='generate-tutorial'),
    path('', include(router.urls)),
]
