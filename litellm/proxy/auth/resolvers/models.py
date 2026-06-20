from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from litellm.proxy.auth.resolvers.roles import Role


class AuthMethod(str, Enum):
    API_KEY = "api_key"
    HTTP_BASIC = "http_basic"
    BEARER_JWT = "bearer_jwt"
    OAUTH2_INTROSPECTION = "oauth2_introspection"
    OIDC = "oidc"
    SAML = "saml"
    MUTUAL_TLS = "mutual_tls"


class PrincipalType(str, Enum):
    HUMAN = "human"
    SERVICE_ACCOUNT = "service_account"


class TeamRole(str, Enum):
    ADMIN = "admin"
    MEMBER = "member"


class UserIdentity(BaseModel):
    id: str
    external_id: Optional[str] = None
    user_name: Optional[str] = None
    email: Optional[str] = None
    display_name: Optional[str] = None


class OrganizationIdentity(BaseModel):
    id: str
    name: Optional[str] = None


class TeamIdentity(BaseModel):
    id: str
    name: Optional[str] = None
    role: TeamRole = TeamRole.MEMBER


class ProjectIdentity(BaseModel):
    id: str
    name: Optional[str] = None


class EndUserIdentity(BaseModel):
    id: str


class CredentialRef(BaseModel):
    key_id: Optional[str] = None
    token_id: Optional[str] = None


class NetworkContext(BaseModel):
    client_ip: Optional[str] = None
    host: Optional[str] = None
    via_trusted_proxy: bool = False


class Principal(BaseModel):
    """Normalized caller identity, resolved once per request at the auth seam.

    Identity only: no policy, budget, or rate-limit state, which stay on the key
    object. Frozen and constructed fresh per request, never cached or shared.
    """

    model_config = ConfigDict(frozen=True)

    principal_type: PrincipalType
    subject: str
    issuer: Optional[str] = None
    audience: List[str] = Field(default_factory=list)

    user: Optional[UserIdentity] = None
    organization: Optional[OrganizationIdentity] = None
    teams: List[TeamIdentity] = Field(default_factory=list)
    project: Optional[ProjectIdentity] = None
    end_user: Optional[EndUserIdentity] = None

    roles: List[Role] = Field(default_factory=list)
    scopes: List[str] = Field(default_factory=list)

    auth_method: AuthMethod
    credential_ref: CredentialRef = Field(default_factory=CredentialRef)
    network: NetworkContext = Field(default_factory=NetworkContext)
