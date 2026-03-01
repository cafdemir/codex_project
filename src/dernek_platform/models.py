from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Role(str, Enum):
    GM_ADMIN = "GM_ADMIN"
    GM_AUDITOR = "GM_AUDITOR"
    GM_FINANCE = "GM_FINANCE"
    GM_SUPPORT = "GM_SUPPORT"
    GM_READONLY = "GM_READONLY"
    BRANCH_ADMIN = "BRANCH_ADMIN"
    BRANCH_SECRETARY = "BRANCH_SECRETARY"
    BRANCH_TREASURER = "BRANCH_TREASURER"
    BRANCH_AUDITOR = "BRANCH_AUDITOR"
    BRANCH_DISCIPLINE = "BRANCH_DISCIPLINE"
    BRANCH_SUPPORT = "BRANCH_SUPPORT"
    MEMBER = "MEMBER"


class MemberStatus(str, Enum):
    ACTIVE = "ACTIVE"
    PASSIVE = "PASSIVE"


@dataclass(slots=True)
class MemberCore:
    member_id: int
    branch_id: int
    status: MemberStatus
    membership_no: str
    join_date: datetime
    role_flags: list[str] = field(default_factory=list)


@dataclass(slots=True)
class MemberPII:
    member_id: int
    first_name: str
    last_name: str
    tc_no: str
    phone: str
    email: str
    address: str
    birth_date: datetime


@dataclass(slots=True)
class BranchGrant:
    grant_id: int
    branch_id: int
    grantee_role: Role
    scope: str
    reason: str
    approved_by: int
    approved_at: datetime
    expires_at: datetime
    is_revoked: bool = False
    revoked_at: Optional[datetime] = None


@dataclass(slots=True)
class CasePermission:
    case_id: int
    grantee_role: Role
    permission_scope: str
    approved_by_branch: bool
    approved_by_member: bool
    approved_at: datetime
    expires_at: datetime
    is_active: bool = True


@dataclass(slots=True)
class Case:
    case_id: int
    branch_id: int
    member_id: int
    case_type: str
    status: str
    created_at: datetime


@dataclass(slots=True)
class Document:
    document_id: int
    case_id: int
    branch_id: int
    version_no: int
    subject: str
    doc_type: str
    created_at: datetime
    attachment_names: list[str]


@dataclass(slots=True)
class AuditEvent:
    event_id: int
    actor_id: int
    action: str
    resource_type: str
    resource_id: str
    reason: str
    created_at: datetime
    prev_hash: str
    event_hash: str
