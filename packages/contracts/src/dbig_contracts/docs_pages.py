"""The documentation pages every service serves: Swagger UI, ReDoc, and the schema behind them.

Owner decision (2026-11-28, option "B", both views): `/docs`, `/redoc` and `/openapi.json`
answer without a caller key so any colleague with a browser on the LAN can read the API;
`dbig_contracts.service::ServiceGuard` exempts exactly these three paths, and every call the
pages can make is still guarded. The earlier rule (both pages off, schema behind a key) was
dropped because the schema holds no secret and the LAN boundary already limits who can connect.

The pages load their JavaScript from this package, never from a public CDN: a LAN-only caller
has no route to the internet, so a CDN page would be a blank screen. The vendored copies
(swagger-ui-dist 5.32.0 Apache-2.0, redoc 2.5.0 MIT) are byte-identical to the npm registry
tarballs, checked 2026-11-28; their license notices ship in `static/` beside them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

STATIC_DIR = Path(__file__).parent / "static"

_SWAGGER_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title} — API</title>
<link rel="stylesheet" href="/static/swagger-ui.css">
</head>
<body>
<div id="openapi"></div>
<script src="/static/swagger-ui-bundle.js"></script>
<script>
window.ui = SwaggerUIBundle({{
  url: "/openapi.json",
  dom_id: "#openapi",
  docExpansion: "list",
  // Try it out is kept (owner, 2026-11-28): a call without a key answers 401, so the open
  // page adds no power a curl holder of the same key did not already have.
  presets: [SwaggerUIBundle.presets.apis],
  layout: "BaseLayout",
}});
</script>
</body>
</html>
"""

_REDOC_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title} — API</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body>
<div id="redoc"></div>
<script src="/static/redoc.standalone.js"></script>
<script>
Redoc.init("/openapi.json", {{scrollYOffset: "header", hideDownloadButton: true}},
           document.getElementById("redoc"));
</script>
</body>
</html>
"""


def enable_docs(app: FastAPI, *, title: str) -> None:
    """Mount the local assets and the two pages on `app`; call it in every `create_app`."""
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="dbig-docs-static")

    @app.get("/docs", include_in_schema=False, response_class=HTMLResponse)
    def swagger_page() -> Any:
        return _SWAGGER_PAGE.format(title=title)

    @app.get("/redoc", include_in_schema=False, response_class=HTMLResponse)
    def redoc_page() -> Any:
        return _REDOC_PAGE.format(title=title)
