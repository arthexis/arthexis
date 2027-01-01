from django.test import Client


def test_embedded_ocpp_health_is_retired() -> None:
    assert Client().get("/ocpp/health/").status_code == 404


def test_embedded_charger_websocket_is_not_routed():
    import pytest
    from asgiref.sync import async_to_sync
    from channels.testing import WebsocketCommunicator
    from django.test import override_settings
    from arthexis.asgi import build_application

    async def check():
        socket = WebsocketCommunicator(build_application(), "/ws/ocpp/fixture/")
        with pytest.raises(ValueError, match="No route found"):
            await socket.connect()

    with override_settings(PUBLIC_WEB=False):
        async_to_sync(check)()
