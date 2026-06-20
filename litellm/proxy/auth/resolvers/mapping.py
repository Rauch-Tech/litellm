from __future__ import annotations

from typing import Dict, Optional

from litellm.proxy.auth.resolvers.models import TeamRole
from litellm.proxy.auth.resolvers.roles import Role

_ROLE_MAP: Dict[str, Role] = {
    "proxy_admin": Role.PLATFORM_ADMIN,
    "proxy_admin_viewer": Role.PLATFORM_VIEWER,
    "org_admin": Role.ORG_ADMIN,
}


def map_role(value: Optional[str]) -> Optional[Role]:
    """Map a LiteLLM ``user_role`` string to a platform Role."""
    if value is None:
        return None
    return _ROLE_MAP.get(value)


def team_role(role: Optional[str]) -> TeamRole:
    return TeamRole.ADMIN if role == "admin" else TeamRole.MEMBER
