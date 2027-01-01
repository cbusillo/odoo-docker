from __future__ import annotations

import json
import logging
import os
from ipaddress import ip_address
from typing import TYPE_CHECKING, cast

import psycopg2
from odoo import http, release
from odoo.http import request
from odoo.tools import config
from urllib3.util import parse_url

from .readiness import ReadinessFailure, validate_contract, validate_observations

if TYPE_CHECKING:
    from odoo.http import Request

    class RoutedRequest(Request):
        db: str | None

RUNTIME_IDENTITY_ENV_KEY = "LAUNCHPLANE_RUNTIME_IDENTITY_JSON"
READINESS_REQUEST_LIMIT_BYTES = 1024 * 1024
DEVELOPER_INSTANCE_NAMES = {"", "local", "dev", "development"}
_logger = logging.getLogger(__name__)


def _release_commit_missing() -> bool:
    instance = os.environ.get("PLATFORM_INSTANCE", "").strip().lower()
    return instance not in DEVELOPER_INSTANCE_NAMES and not release.deployed_commit


if _release_commit_missing():
    _logger.error(
        "No release commit: set ODOO_RELEASE_COMMIT, or source_git_ref in %s, to the full 40-character commit",
        RUNTIME_IDENTITY_ENV_KEY,
    )


def _website_id_for_host(website: "odoo.model.website", host: str) -> int | None:
    website = website.sudo()
    resolver = getattr(website, "_get_current_website_id", None)
    if callable(resolver):
        return resolver(host, fallback=False)
    website_id = website.env["ir.http"]._get_host_id_from_domain(host)
    domain = website.browse(website_id).domain if website_id else None
    if not domain:
        return None
    domain_url = domain if "://" in domain else f"//{domain}"
    if parse_url(domain_url).host != parse_url(f"//{host}").host:
        return None
    return website_id


class LaunchplaneRuntimeHealthController(http.Controller):
    @http.route(
        "/launchplane/readiness",
        type="http",
        auth="none",
        methods=["POST"],
        save_session=False,
        csrf=False,
        readonly=True,
        max_content_length=READINESS_REQUEST_LIMIT_BYTES,
    )
    def launchplane_readiness(self, **_params: object) -> http.Response:
        # Use the transport peer, never the address substituted by ProxyFix.
        environ = request.httprequest.environ
        original = environ.get("werkzeug.proxy_fix.orig", environ)
        peer = original.get("REMOTE_ADDR", "")
        try:
            local = ip_address(peer).is_loopback
        except ValueError:
            local = False
        forwarded = any(key == "HTTP_FORWARDED" or key.startswith("HTTP_X_FORWARDED_") for key in environ)
        if not local or forwarded:
            return self._readiness_response("private_probe_required", 403)

        try:
            payload = request.get_json_data()
            contract = validate_contract(payload["contract"])
            if request.httprequest.host != contract["host"]:
                raise ReadinessFailure("host_mismatch")
            database = contract["database"]
            if (
                cast("RoutedRequest", request).db != database
                or request.httprequest.headers.get("X-Odoo-Database") != database
                or getattr(http, "router", http).db_filter([database], host=contract["host"]) != [database]
                or request.httprequest.cookies
            ):
                raise ReadinessFailure("database_mismatch")
            registry = request.registry
            if not registry or not registry.ready or not registry.loaded:
                raise ReadinessFailure("registry_unavailable")
            if not set(contract["modules"]).issubset(registry._init_modules):
                raise ReadinessFailure("modules_not_loaded")
            if config["max_cron_threads"] != 0:
                raise ReadinessFailure("cron_not_fenced")
            identity = json.loads(os.environ.get(RUNTIME_IDENTITY_ENV_KEY, "null"))
            if identity != contract["runtime_identity"]:
                raise ReadinessFailure("identity_mismatch")

            # SQL only: no registry creation, ORM hooks, render, warming or writes.
            cr = request.env.cr
            cr.execute(
                "SELECT key, value FROM ir_config_parameter WHERE key IN %s",
                [
                    ("database.uuid", "launchplane.readiness.release", "base.partially_updated_database"),
                ],
            )
            parameters = dict(cr.fetchall())
            if parameters.get("database.uuid") != contract["database_uuid"]:
                raise ReadinessFailure("database_identity_mismatch")
            if "base.partially_updated_database" in parameters:
                raise ReadinessFailure("update_pending")
            cr.execute("SELECT name, state FROM ir_module_module")
            states = dict(cr.fetchall())
            if any(state in {"to install", "to upgrade", "to remove"} for state in states.values()):
                raise ReadinessFailure("update_pending")
            if any(states.get(name) != "installed" for name in contract["modules"]):
                raise ReadinessFailure("modules_not_installed")
            website = request.env.get("website")
            if website is None:
                raise ReadinessFailure("website_unavailable")
            if _website_id_for_host(website, contract["host"]) != contract["website_id"]:
                raise ReadinessFailure("website_mismatch")
            release = json.loads(parameters.get("launchplane.readiness.release", "null"))
            if release != contract["release"]:
                raise ReadinessFailure("update_evidence_mismatch")
            validate_observations(contract, payload["observations"])
        except ReadinessFailure as exc:
            return self._readiness_response(exc.code, 503)
        except (ValueError, TypeError, KeyError, AttributeError, psycopg2.Error):
            # Database/configuration errors never expose inventories or raw values.
            _logger.warning("Readiness evidence is unavailable")
            return self._readiness_response("evidence_unavailable", 503)
        return self._readiness_response(None, 200)

    @staticmethod
    def _readiness_response(error: str | None, status: int) -> http.Response:
        body = {"status": "fail", "reason": error} if error else {"status": "pass"}
        return request.make_response(
            json.dumps(body, separators=(",", ":"), sort_keys=True),
            headers=[("Content-Type", "application/json"), ("Cache-Control", "no-store")],
            status=status,
        )

    @http.route(
        "/launchplane/health",
        type="http",
        auth="none",
        methods=["GET"],
        save_session=False,
        csrf=False,
    )
    def launchplane_health(self) -> http.Response:
        body: dict[str, object] = {"status": "pass", "runtime_identity": None}
        raw_runtime_identity = os.environ.get(RUNTIME_IDENTITY_ENV_KEY, "").strip()
        status = 200

        if raw_runtime_identity:
            try:
                parsed_runtime_identity = json.loads(raw_runtime_identity)
            except json.JSONDecodeError:
                body = {"status": "fail", "runtime_identity_error": "malformed"}
                status = 500
            else:
                if isinstance(parsed_runtime_identity, dict):
                    body["runtime_identity"] = parsed_runtime_identity
                else:
                    body = {"status": "fail", "runtime_identity_error": "not_object"}
                    status = 500

        if status == 200 and _release_commit_missing():
            body = {"status": "fail", "release_commit_error": "missing"}
            status = 500

        return request.make_response(
            json.dumps(body, separators=(",", ":"), sort_keys=True),
            headers=[
                ("Content-Type", "application/json"),
                ("Cache-Control", "no-store"),
            ],
            status=status,
        )
