from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Optional

from .models import (
    AuditEvent,
    BranchGrant,
    Case,
    CasePermission,
    Document,
    MemberCore,
    MemberPII,
    MemberStatus,
    Role,
)


class AuthorizationError(PermissionError):
    pass


class ValidationError(ValueError):
    pass


class PlatformService:
    """Rule-first in-memory backend skeleton for SADE V4.1 constraints."""

    def __init__(self) -> None:
        self.members_core: dict[int, MemberCore] = {}
        self.members_pii: dict[int, MemberPII] = {}
        self.member_status_history: list[dict] = []
        self.branch_grants: dict[int, BranchGrant] = {}
        self.cases: dict[int, Case] = {}
        self.case_permissions: list[CasePermission] = []
        self.documents: dict[int, Document] = {}
        self.branch_member_counts: dict[int, dict[str, int]] = defaultdict(
            lambda: {"active": 0, "passive": 0, "total": 0}
        )
        self.audit_log: list[AuditEvent] = []
        self._last_hash = "GENESIS"
        self._ids = defaultdict(int)

    def _next_id(self, name: str) -> int:
        self._ids[name] += 1
        return self._ids[name]

    def _log(self, actor_id: int, action: str, resource_type: str, resource_id: str, reason: str) -> None:
        event_id = self._next_id("event")
        raw = f"{event_id}|{actor_id}|{action}|{resource_type}|{resource_id}|{reason}|{self._last_hash}"
        event_hash = hashlib.sha256(raw.encode()).hexdigest()
        event = AuditEvent(
            event_id=event_id,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            reason=reason,
            created_at=datetime.utcnow(),
            prev_hash=self._last_hash,
            event_hash=event_hash,
        )
        self.audit_log.append(event)
        self._last_hash = event_hash

    def add_member(
        self,
        actor_id: int,
        branch_id: int,
        status: MemberStatus,
        membership_no: str,
        first_name: str,
        last_name: str,
        tc_no: str,
        phone: str,
        email: str,
        address: str,
        birth_date: datetime,
    ) -> int:
        member_id = self._next_id("member")
        core = MemberCore(
            member_id=member_id,
            branch_id=branch_id,
            status=status,
            membership_no=membership_no,
            join_date=datetime.utcnow(),
        )
        pii = MemberPII(
            member_id=member_id,
            first_name=first_name,
            last_name=last_name,
            tc_no=tc_no,
            phone=phone,
            email=email,
            address=address,
            birth_date=birth_date,
        )
        self.members_core[member_id] = core
        self.members_pii[member_id] = pii
        self._increment_counts(branch_id, status, +1)
        self._log(actor_id, "MEMBER_CREATE", "member", str(member_id), "new membership")
        return member_id

    def _increment_counts(self, branch_id: int, status: MemberStatus, delta: int) -> None:
        counts = self.branch_member_counts[branch_id]
        if status == MemberStatus.ACTIVE:
            counts["active"] += delta
        else:
            counts["passive"] += delta
        counts["total"] += delta

    def update_member_status(self, actor_id: int, actor_branch_id: int, member_id: int, new_status: MemberStatus, reason: str) -> None:
        core = self.members_core[member_id]
        if core.branch_id != actor_branch_id:
            raise AuthorizationError("branch can only update own members")
        old_status = core.status
        if old_status == new_status:
            return
        self._increment_counts(core.branch_id, old_status, -1)
        self._increment_counts(core.branch_id, new_status, +1)
        core.status = new_status
        self.member_status_history.append(
            {
                "member_id": member_id,
                "old_status": old_status.value,
                "new_status": new_status.value,
                "reason": reason,
                "changed_by": actor_id,
                "changed_at": datetime.utcnow().isoformat(),
            }
        )
        self._log(actor_id, "MEMBER_STATUS_CHANGE", "member", str(member_id), reason)

    def list_branch_members(self, actor_role: Role, actor_branch_id: int, after_member_id: Optional[int] = None, limit: int = 50) -> list[dict]:
        if not actor_role.value.startswith("BRANCH_"):
            raise AuthorizationError("only branch roles can list members")
        rows = [m for m in self.members_core.values() if m.branch_id == actor_branch_id]
        rows.sort(key=lambda x: x.member_id)
        if after_member_id is not None:
            rows = [r for r in rows if r.member_id > after_member_id]
        rows = rows[:limit]
        self._log(0, "MEMBER_LIST", "branch", str(actor_branch_id), f"after={after_member_id}")
        return [asdict(r) for r in rows]

    def get_gm_aggregate_counts(self) -> dict:
        branch = {
            branch_id: {
                "active_count": counts["active"],
                "passive_count": counts["passive"],
                "total_count": counts["total"],
            }
            for branch_id, counts in sorted(self.branch_member_counts.items())
        }
        totals = {
            "active_total": sum(c["active_count"] for c in branch.values()),
            "passive_total": sum(c["passive_count"] for c in branch.values()),
            "grand_total": sum(c["total_count"] for c in branch.values()),
        }
        return {"branches": branch, "global": totals}

    def create_branch_grant(self, actor_id: int, branch_id: int, grantee_role: Role, scope: str, reason: str, ttl_hours: int = 24) -> int:
        grant_id = self._next_id("grant")
        now = datetime.utcnow()
        grant = BranchGrant(
            grant_id=grant_id,
            branch_id=branch_id,
            grantee_role=grantee_role,
            scope=scope,
            reason=reason,
            approved_by=actor_id,
            approved_at=now,
            expires_at=now + timedelta(hours=ttl_hours),
        )
        self.branch_grants[grant_id] = grant
        self._log(actor_id, "GRANT_CREATE", "branch_grant", str(grant_id), scope)
        return grant_id

    def create_case(self, actor_id: int, branch_id: int, member_id: int, case_type: str) -> int:
        if self.members_core[member_id].branch_id != branch_id:
            raise ValidationError("member and case branch mismatch")
        case_id = self._next_id("case")
        case = Case(
            case_id=case_id,
            branch_id=branch_id,
            member_id=member_id,
            case_type=case_type,
            status="Taslak",
            created_at=datetime.utcnow(),
        )
        self.cases[case_id] = case
        self._log(actor_id, "CASE_CREATE", "case", str(case_id), case_type)
        return case_id

    def add_case_permission(
        self,
        actor_id: int,
        case_id: int,
        grantee_role: Role,
        permission_scope: str,
        approved_by_branch: bool,
        approved_by_member: bool,
        ttl_hours: int = 24,
    ) -> None:
        now = datetime.utcnow()
        cp = CasePermission(
            case_id=case_id,
            grantee_role=grantee_role,
            permission_scope=permission_scope,
            approved_by_branch=approved_by_branch,
            approved_by_member=approved_by_member,
            approved_at=now,
            expires_at=now + timedelta(hours=ttl_hours),
            is_active=True,
        )
        self.case_permissions.append(cp)
        self._log(actor_id, "CASE_PERMISSION_CREATE", "case", str(case_id), permission_scope)

    def gm_get_member_detail(self, actor_role: Role, case_id: Optional[int], member_id: int) -> dict:
        if not actor_role.value.startswith("GM_"):
            raise AuthorizationError("only GM roles can call this route")

        if case_id is None:
            return self._masked(member_id)

        allowed = any(
            cp.case_id == case_id
            and cp.grantee_role == actor_role
            and cp.permission_scope in {"SCOPE_MEMBER_DETAIL", "SCOPE_CASE_VIEW"}
            and cp.is_active
            and cp.approved_by_branch
            and cp.approved_by_member
            and cp.expires_at > datetime.utcnow()
            for cp in self.case_permissions
        )
        if not allowed:
            return self._masked(member_id)

        pii = self.members_pii[member_id]
        return {
            "member_id": member_id,
            "first_name": pii.first_name,
            "last_name": pii.last_name,
            "phone": pii.phone,
            "email": pii.email,
        }

    def _masked(self, member_id: int) -> dict:
        pii = self.members_pii[member_id]
        return {
            "member_id": member_id,
            "first_name": pii.first_name[0] + "***",
            "last_name": pii.last_name[0] + "***",
            "phone": "***",
            "email": "***",
        }

    def submit_document(
        self,
        actor_id: int,
        case_id: int,
        branch_id: int,
        subject: str,
        doc_type: str,
        description: str,
        attachment_names: list[str],
    ) -> int:
        if not subject or not doc_type or not description:
            raise ValidationError("subject/doc_type/description metadata required")
        if not attachment_names:
            raise ValidationError("at least one attachment required")
        for attachment in attachment_names:
            lowered = attachment.lower()
            if lowered.endswith((".exe", ".bat", ".cmd", ".js")):
                raise ValidationError("file type rejected by content policy")

        document_id = self._next_id("document")
        version_no = len([d for d in self.documents.values() if d.case_id == case_id]) + 1
        doc = Document(
            document_id=document_id,
            case_id=case_id,
            branch_id=branch_id,
            version_no=version_no,
            subject=subject,
            doc_type=doc_type,
            created_at=datetime.utcnow(),
            attachment_names=attachment_names,
        )
        self.documents[document_id] = doc
        self._log(actor_id, "DOCUMENT_SUBMIT", "document", str(document_id), doc_type)
        return document_id

    def verify_log_chain(self) -> bool:
        prev = "GENESIS"
        for event in self.audit_log:
            raw = f"{event.event_id}|{event.actor_id}|{event.action}|{event.resource_type}|{event.resource_id}|{event.reason}|{prev}"
            expected = hashlib.sha256(raw.encode()).hexdigest()
            if event.prev_hash != prev or event.event_hash != expected:
                return False
            prev = expected
        return True
