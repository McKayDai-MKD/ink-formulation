from typing import Any

import requests
from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError


class InfProvider(ToolProvider):
    """Checks the credentials once, when they are saved in the Dify admin panel."""

    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        strapi_url = str(credentials.get("strapi_url", "")).strip().rstrip("/")
        token = str(credentials.get("strapi_token", "")).strip()
        if not strapi_url or not token:
            raise ToolProviderCredentialValidationError("strapi_url and strapi_token are both required")
        try:
            response = requests.get(
                f"{strapi_url}/api/substrates",
                headers={"Authorization": f"Bearer {token}"},
                timeout=10,
            )
        except requests.RequestException as exc:
            raise ToolProviderCredentialValidationError(f"cannot reach Strapi at {strapi_url}: {exc}") from exc
        if response.status_code in (401, 403):
            raise ToolProviderCredentialValidationError(
                "Strapi rejected the token or the token has no access to the substrates collection "
                "(Settings → API Tokens → permissions)"
            )
        if response.status_code >= 400:
            raise ToolProviderCredentialValidationError(
                f"Strapi answered HTTP {response.status_code} for /api/substrates"
            )

        calc_url = str(credentials.get("calc_service_url", "")).strip().rstrip("/")
        if calc_url:
            try:
                health = requests.get(f"{calc_url}/health", timeout=10)
            except requests.RequestException as exc:
                raise ToolProviderCredentialValidationError(
                    f"cannot reach calc-service at {calc_url}: {exc}"
                ) from exc
            if health.status_code >= 400:
                raise ToolProviderCredentialValidationError(
                    f"calc-service answered HTTP {health.status_code} for /health"
                )
