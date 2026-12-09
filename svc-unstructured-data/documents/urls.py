from django.urls import path
from documents.views import (
    AIResultQueryView,
    AIResultStatusUpdateView,
    DocumentCreateView,
    DocumentDetailView,
    DocumentListView,
    IdentityEventView
)
from .activity_views import (
    ActivityEventCreateView
)

urlpatterns = [
    # Endpoint used to create flexible documents in MongoDB.
    path('', DocumentCreateView.as_view(), name='document-create'),

    # Endpoint used to receive identity events.
    path('identity-events/', IdentityEventView.as_view(), name='identity-event-create'),

    # Endpoint used to receive activity history events.
    path('activity-events/', ActivityEventCreateView.as_view(), name='activity-event-create'),

    # Endpoint used to retrieve AI results by request ID and authenticated user.
    path('ai-results/<str:request_id>/', AIResultQueryView.as_view(), name='ai-results-query'),

    # Endpoint used to update the processing status of an AI request.
    path('ai-results/<str:request_id>/status/', AIResultStatusUpdateView.as_view(), name='ai-results-status-update'),

    # Endpoint used to retrieve all documents from a collection.
    path('<str:document_type>/', DocumentListView.as_view(), name='document-list'),

    # Endpoint used to retrieve a specific document by its MongoDB ID.
    path('<str:document_type>/<str:document_id>/', DocumentDetailView.as_view(), name='document-detail'),
]