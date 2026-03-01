from datetime import datetime

from dernek_platform import MemberStatus, PlatformService, Role, ValidationError


def test_gm_sees_only_aggregate_and_masked_without_case_permission() -> None:
    svc = PlatformService()
    member_id = svc.add_member(
        actor_id=11,
        branch_id=34,
        status=MemberStatus.ACTIVE,
        membership_no="M-1",
        first_name="Ayse",
        last_name="Yilmaz",
        tc_no="111",
        phone="555",
        email="a@example.org",
        address="Ankara",
        birth_date=datetime(1990, 1, 1),
    )

    counts = svc.get_gm_aggregate_counts()
    assert counts["branches"][34]["total_count"] == 1
    masked = svc.gm_get_member_detail(Role.GM_SUPPORT, case_id=None, member_id=member_id)
    assert masked["first_name"].endswith("***")


def test_case_permission_opens_gm_detail_access() -> None:
    svc = PlatformService()
    member_id = svc.add_member(
        actor_id=11,
        branch_id=1,
        status=MemberStatus.ACTIVE,
        membership_no="M-2",
        first_name="Mehmet",
        last_name="Demir",
        tc_no="222",
        phone="500",
        email="m@example.org",
        address="Istanbul",
        birth_date=datetime(1988, 3, 2),
    )
    case_id = svc.create_case(actor_id=21, branch_id=1, member_id=member_id, case_type="itiraz")
    svc.add_case_permission(
        actor_id=21,
        case_id=case_id,
        grantee_role=Role.GM_SUPPORT,
        permission_scope="SCOPE_MEMBER_DETAIL",
        approved_by_branch=True,
        approved_by_member=True,
    )

    detail = svc.gm_get_member_detail(Role.GM_SUPPORT, case_id=case_id, member_id=member_id)
    assert detail["first_name"] == "Mehmet"


def test_keyset_pagination_and_no_offset() -> None:
    svc = PlatformService()
    for idx in range(5):
        svc.add_member(
            actor_id=1,
            branch_id=5,
            status=MemberStatus.ACTIVE,
            membership_no=f"M-{idx}",
            first_name=f"N{idx}",
            last_name="User",
            tc_no=str(idx),
            phone="500",
            email=f"n{idx}@e.org",
            address="Adres",
            birth_date=datetime(1991, 1, 1),
        )

    page1 = svc.list_branch_members(Role.BRANCH_ADMIN, actor_branch_id=5, limit=2)
    page2 = svc.list_branch_members(Role.BRANCH_ADMIN, actor_branch_id=5, after_member_id=page1[-1]["member_id"], limit=2)
    assert len(page1) == 2
    assert page2[0]["member_id"] > page1[-1]["member_id"]


def test_document_validation_rejects_dangerous_attachment() -> None:
    svc = PlatformService()
    member_id = svc.add_member(
        actor_id=11,
        branch_id=1,
        status=MemberStatus.ACTIVE,
        membership_no="M-3",
        first_name="Ali",
        last_name="Can",
        tc_no="333",
        phone="501",
        email="ali@example.org",
        address="Izmir",
        birth_date=datetime(1995, 6, 12),
    )
    case_id = svc.create_case(actor_id=11, branch_id=1, member_id=member_id, case_type="dilekce")

    try:
        svc.submit_document(
            actor_id=11,
            case_id=case_id,
            branch_id=1,
            subject="Basvuru",
            doc_type="dilekce",
            description="metin",
            attachment_names=["payload.exe"],
        )
        raised = False
    except ValidationError:
        raised = True
    assert raised


def test_audit_log_chain_is_immutable_hash_linked() -> None:
    svc = PlatformService()
    svc.add_member(
        actor_id=99,
        branch_id=2,
        status=MemberStatus.PASSIVE,
        membership_no="M-9",
        first_name="Fatma",
        last_name="Kaya",
        tc_no="444",
        phone="502",
        email="f@example.org",
        address="Bursa",
        birth_date=datetime(1982, 7, 8),
    )
    assert svc.verify_log_chain() is True
