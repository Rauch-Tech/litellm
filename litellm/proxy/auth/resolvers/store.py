from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Sequence

from fastapi import status
from pydantic import BaseModel

from litellm._logging import verbose_proxy_logger
from litellm.proxy._types import ProxyErrorTypes, ProxyException, UserAPIKeyAuth
from litellm.proxy.auth.auth_checks import (
    _cache_key_object,
    _copy_user_api_key_auth_for_cache,
    _fetch_key_object_from_db_with_reconnect,
    get_object_permission,
)
from litellm.proxy.auth.resolvers.mapping import map_role, team_role
from litellm.proxy.auth.resolvers.models import (
    AuthMethod,
    CredentialRef,
    EndUserIdentity,
    NetworkContext,
    OrganizationIdentity,
    Principal,
    PrincipalType,
    ProjectIdentity,
    TeamIdentity,
    TeamRole,
    UserIdentity,
)

if TYPE_CHECKING:
    from litellm.caching.caching import DualCache
    from litellm.integrations.opentelemetry import Span
    from litellm.proxy.utils import PrismaClient, ProxyLogging


class DbIdentityStore:
    """The auth flow's resolver: it owns both halves of resolving a caller.

    ``resolve_key`` does the one ``combined_view`` lookup (cache, then DB via the
    shared lower-level helpers, then write-back) and returns the key object, which
    carries the policy/budget state the rest of the request reads.
    ``principal_from_key`` projects the identity slice of that key object into a
    Principal. The Prisma client and key cache are injected so the composition
    root can build the store once the proxy DB is connected.
    ``auth_checks.get_key_object`` stays as the legacy entrypoint for its other
    callers until they migrate onto this store.
    """

    def __init__(
        self, prisma_client: "Optional[PrismaClient]", cache: "DualCache"
    ) -> None:
        self._prisma = prisma_client
        self._cache = cache

    async def resolve_key(
        self,
        hashed_token: str,
        *,
        parent_otel_span: "Optional[Span]" = None,
        proxy_logging_obj: "Optional[ProxyLogging]" = None,
        check_cache_only: Optional[bool] = None,
    ) -> UserAPIKeyAuth:
        if self._prisma is None:
            raise Exception(
                "No DB Connected. See - https://docs.litellm.ai/docs/proxy/virtual_keys"
            )

        cached = await self._cache.async_get_cache(
            key=hashed_token, model_type=UserAPIKeyAuth
        )
        if cached is not None:
            return _copy_user_api_key_auth_for_cache(user_api_key_obj=cached)

        if check_cache_only:
            raise Exception(
                f"Key doesn't exist in cache + check_cache_only=True. key={hashed_token}."
            )

        from_db: Optional[BaseModel] = await _fetch_key_object_from_db_with_reconnect(
            hashed_token=hashed_token,
            prisma_client=self._prisma,
            parent_otel_span=parent_otel_span,
            proxy_logging_obj=proxy_logging_obj,
        )
        if from_db is None:
            raise ProxyException(
                message="Authentication Error, Invalid proxy server token passed. key={}, not found in db. Create key via `/key/generate` call.".format(
                    hashed_token
                ),
                type=ProxyErrorTypes.token_not_found_in_db,
                param="key",
                code=status.HTTP_401_UNAUTHORIZED,
            )

        key = UserAPIKeyAuth(**from_db.model_dump(exclude_none=True))

        if key.object_permission_id and not key.object_permission:
            try:
                key.object_permission = await get_object_permission(
                    object_permission_id=key.object_permission_id,
                    prisma_client=self._prisma,
                    user_api_key_cache=self._cache,
                    parent_otel_span=parent_otel_span,
                    proxy_logging_obj=proxy_logging_obj,
                )
            except Exception as e:
                verbose_proxy_logger.debug(
                    f"Failed to load object_permission for key with object_permission_id={key.object_permission_id}: {e}"
                )

        await _cache_key_object(
            hashed_token=hashed_token,
            user_api_key_obj=key,
            user_api_key_cache=self._cache,
            proxy_logging_obj=proxy_logging_obj,
        )
        return key

    @staticmethod
    def principal_from_key(
        key: UserAPIKeyAuth,
        *,
        auth_method: AuthMethod,
        issuer: Optional[str] = None,
        subject_fallback: Optional[str] = None,
        scopes: Sequence[str] = (),
        credential_ref: Optional[CredentialRef] = None,
        network: Optional[NetworkContext] = None,
    ) -> Principal:
        """Project the identity slice off an already-resolved key object.

        Pure: issues no lookup. The seam calls this to assemble the per-request
        Principal from the key object resolve_key returned, so identity is
        resolved exactly once.
        """
        teams: List[TeamIdentity] = []
        if key.team_id is not None:
            role = (
                team_role(key.team_member.role) if key.team_member else TeamRole.MEMBER
            )
            teams.append(TeamIdentity(id=key.team_id, name=key.team_alias, role=role))
        organization = (
            OrganizationIdentity(id=key.org_id, name=key.organization_alias)
            if key.org_id is not None
            else None
        )
        user = (
            UserIdentity(id=key.user_id, email=key.user_email)
            if key.user_id is not None
            else None
        )
        project = (
            ProjectIdentity(id=key.project_id, name=key.project_alias)
            if key.project_id is not None
            else None
        )
        end_user = (
            EndUserIdentity(id=key.end_user_id) if key.end_user_id is not None else None
        )
        mapped = map_role(key.user_role)
        return Principal(
            principal_type=(
                PrincipalType.HUMAN if key.user_id else PrincipalType.SERVICE_ACCOUNT
            ),
            subject=key.user_id or key.key_alias or subject_fallback or "",
            issuer=issuer,
            user=user,
            organization=organization,
            teams=teams,
            project=project,
            end_user=end_user,
            roles=[mapped] if mapped else [],
            scopes=list(scopes),
            auth_method=auth_method,
            credential_ref=credential_ref or CredentialRef(),
            network=network or NetworkContext(),
        )
