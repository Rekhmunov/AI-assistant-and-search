from app.core.config import Settings
from app.main import create_app


def test_production_hides_openapi(monkeypatch):
    settings = Settings(
        environment="production",
        debug=False,
        jwt_secret="prod-secret-value",
        max_bot_webhook_secret="webhook-secret",
        admin_api_key="admin-key",
        skip_init_data_validation=False,
    )
    monkeypatch.setattr("app.main.get_settings", lambda: settings)
    app = create_app()
    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None


def test_development_keeps_openapi(monkeypatch):
    settings = Settings(environment="development")
    monkeypatch.setattr("app.main.get_settings", lambda: settings)
    app = create_app()
    assert app.docs_url == "/docs"
    assert app.openapi_url == "/openapi.json"
