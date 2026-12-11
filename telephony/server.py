"""Console entry point for the live webhook server."""

from __future__ import annotations

import os


def main() -> int:
    try:
        import uvicorn
    except ImportError as exc:  # pragma: no cover - depends on optional package
        raise RuntimeError("Install the 'voice' dependency group first.") from exc

    provider = os.getenv("VOICE_PROVIDER", "twilio").strip().lower()
    if provider == "edesy":
        try:
            edesy_port = int(os.getenv("EDESY_PORT", "8001"))
        except ValueError as exc:
            raise RuntimeError("EDESY_PORT must be a valid port number.") from exc
        if not 1 <= edesy_port <= 65535:
            raise RuntimeError("EDESY_PORT must be between 1 and 65535.")
        uvicorn.run(
            "telephony.edesy_routes:create_edesy_app",
            factory=True,
            host="127.0.0.1",
            port=edesy_port,
            reload=False,
            access_log=False,
        )
        return 0

    if provider == "bolna":
        try:
            workers = int(os.getenv("BOLNA_WORKERS", os.getenv("WEB_CONCURRENCY", os.getenv("UVICORN_WORKERS", "1"))))
        except ValueError as exc:
            raise RuntimeError("BOLNA_WORKERS must be a positive integer.") from exc
        if workers < 1:
            raise RuntimeError("BOLNA_WORKERS must be a positive integer.")
        uvicorn.run(
            "telephony.bolna_routes:create_bolna_app",
            factory=True,
            host="127.0.0.1",
            port=8000,
            reload=workers == 1,
            workers=workers,
            access_log=False,
        )
        return 0

    from .settings import VoiceSettings

    settings = VoiceSettings.from_environment()
    settings.validate_provider()
    if settings.provider == "kookoo":
        uvicorn.run(
            "telephony.kookoo_routes:create_kookoo_app",
            factory=True,
            host="127.0.0.1",
            port=8000,
            reload=True,
            access_log=False,
        )
    else:
        uvicorn.run(
            "telephony.webhook_routes:app",
            host="127.0.0.1",
            port=8000,
            reload=True,
            access_log=False,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
