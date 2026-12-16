from django.urls import path

from labels.views import (
    LabelBatchPdfView,
    LabelBatchPreviewView,
    LabelSettingsView,
    LabelTemplateDetailView,
    LabelTemplateListCreateView,
    LabelTestPrintView,
)

urlpatterns = [
    path('templates/', LabelTemplateListCreateView.as_view(), name='label-templates'),
    path('templates/<int:pk>/', LabelTemplateDetailView.as_view(), name='label-template-detail'),
    path('settings/', LabelSettingsView.as_view(), name='label-settings'),
    path('batch/preview/', LabelBatchPreviewView.as_view(), name='label-batch-preview'),
    path('batch/pdf/', LabelBatchPdfView.as_view(), name='label-batch-pdf'),
    path('test-print/', LabelTestPrintView.as_view(), name='label-test-print'),
]
