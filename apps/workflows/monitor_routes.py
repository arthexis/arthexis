from django.urls import re_path

from .monitor_consumer import WorkflowMonitorConsumer

websocket_urlpatterns = [
    re_path(r"^admin/ws/workspace/workflow/(?P<instance_id>[1-9][0-9]{0,15})/$",
            WorkflowMonitorConsumer.as_asgi()),
]
