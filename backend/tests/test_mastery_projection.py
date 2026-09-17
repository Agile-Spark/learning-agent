"""T5.3 mastery projection — frozen authoritative track (明镜附录 A)."""

from __future__ import annotations

import math
import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.application.mastery_service import (
    MasteryService,
    reset_mastery_service_for_tests,
)
from app.core.config import get_settings
from app.core.mastery import (
    MasteryOutboxStore,
    MasteryProjectionUnit,
    reset_mastery_stores_for_tests,
)
from app.core.profiles import reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.assessment.models import (
    ERROR_MASTERY_LOW_CONFIDENCE,
    LAYER_CAN_DO,
    LAYER_CAN_EXPLAIN,
    LAYER_CAN_TRANSFER,
    REASON_RULE_CONFLICT,
    REASON_TRANSFER_EVIDENCE_MISSING,
    SCORE_NOT_ASSESSED,
    SCORE_PARTIAL,
    EvidenceCandidate,
)
from app.domain.mastery.models import (
    ADVISORY_PROVISIONAL,
    ALGORITHM_STATE,
    ALGORITHM_VERSION,
    D_HINT,
    D_REPEAT,
    DISPLAY_MASTERED,
    DISPLAY_NEEDS_REVIEW,
    DISPLAY_PROVISIONAL,
    EVENT_MASTERY_PROJECTION_UPDATED,
    FORBIDDEN_COPY_PHRASES,
    STATUS_MASTERED,
    STATUS_PROVISIONAL,
    T_E,
    W_DO,
    W_EXPLAIN,
    W_TRANSFER,
    MasteryEvidence,
    MasteryOutboxEvent,
)
from app.domain.mastery.projector import (
    assert_no_forbidden_copy,
    compute_derate_product,
    project_fingerprint,
    project_from_evidence,
)
from app.main import create_app


@pytest.fixture()
def unit() -> MasteryProjectionUnit:
    u = MasteryProjectionUnit()
    reset_mastery_stores_for_tests(u)
    reset_mastery_service_for_tests(MasteryService(unit=u))
    return u


@pytest.fixture()
def service(unit: MasteryProjectionUnit) -> MasteryService:
    return MasteryService(unit=unit)


@pytest.fixture()
def client(unit: MasteryProjectionUnit) -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ.setdefault("APP_ENV", "development")
    os.environ.pop("REDIS_URL", None)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_mastery_stores_for_tests(unit)
    reset_mastery_service_for_tests(MasteryService(unit=unit))
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_mastery_stores_for_tests()
    reset_mastery_service_for_tests()
    reset_login_rate_limiter_for_tests()


def _login(client: TestClient, user_id: str = "usr_t53") -> str:
    response = client.post(
        "/api/v1/auth/dev/login",
        json={"user_id": user_id, "display_name": "T53"},
    )
    assert response.status_code == 200
    settings = get_settings()
    csrf = client.cookies.get(settings.csrf_cookie_name)
    assert csrf
    return str(csrf)


def _refs_for(layer: str, eid: str) -> tuple[str, ...]:
    if layer == LAYER_CAN_TRANSFER:
        return (f"transfer:{eid}",)
    return (f"ref:{eid}",)


def _ev(
    *,
    eid: str,
    layer: str,
    user_id: str = "usr_t53",
    node_id: str = "node_a",
    confidence: float | None = None,
    reason_codes: tuple[str, ...] = (),
    item_id: str | None = None,
    course_version: str | None = None,
    locked_course_version: str | None = None,
    help_pending_retest: bool = False,
    algorithm_version: str = ALGORITHM_VERSION,
    refs: tuple[str, ...] | None = None,
) -> MasteryEvidence:
    weight = {
        LAYER_CAN_DO: W_DO,
        LAYER_CAN_EXPLAIN: W_EXPLAIN,
        LAYER_CAN_TRANSFER: W_TRANSFER,
    }[layer]
    return MasteryEvidence(
        id=eid,
        user_id=user_id,
        node_id=node_id,
        layer=layer,
        refs=refs if refs is not None else _refs_for(layer, eid),
        weight=weight,
        confidence=confidence,
        reason_codes=reason_codes,
        item_id=item_id,
        course_version=course_version,
        locked_course_version=locked_course_version,
        help_pending_retest=help_pending_retest,
        algorithm_version=algorithm_version,
    )


def _three_layers() -> list[MasteryEvidence]:
    return [
        _ev(eid="mev_do", layer=LAYER_CAN_DO),
        _ev(eid="mev_ex", layer=LAYER_CAN_EXPLAIN, confidence=0.9),
        _ev(eid="mev_tr", layer=LAYER_CAN_TRANSFER, confidence=0.85),
    ]


# --- MW-REPLAY ---


def test_mw_replay_01_consistency(service: MasteryService) -> None:
    """MW-REPLAY-01: fixed evidence → identical projection fingerprint."""
    rows = _three_layers()
    first = service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=rows,
        publish=True,
    )
    replayed = service.replay_projection(
        user_id="usr_t53", node_id="node_a", persist=False
    )
    assert project_fingerprint(first.projection) == project_fingerprint(replayed)
    pure = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=rows
    )
    assert project_fingerprint(pure) == project_fingerprint(first.projection)
    assert first.projection.mastered is True
    assert first.projection.status == STATUS_MASTERED


def test_mw_replay_02_order_independent() -> None:
    """MW-REPLAY-02: shuffled write order → same fingerprint."""
    rows_a = [
        _ev(eid="mev_do", layer=LAYER_CAN_DO),
        _ev(eid="mev_ex", layer=LAYER_CAN_EXPLAIN, confidence=0.9),
        _ev(eid="mev_tr", layer=LAYER_CAN_TRANSFER, confidence=0.85),
    ]
    rows_b = list(reversed(rows_a))
    a = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=rows_a
    )
    b = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=rows_b
    )
    assert project_fingerprint(a) == project_fingerprint(b)


def test_mw_replay_03_non_frozen_version_not_authoritative() -> None:
    """MW-REPLAY-03: non-table algorithm_version → no silent v0 mastered."""
    rows = [
        _ev(eid="mev_do", layer=LAYER_CAN_DO, algorithm_version="evidence_weight_v99"),
        _ev(
            eid="mev_ex",
            layer=LAYER_CAN_EXPLAIN,
            confidence=0.9,
            algorithm_version="evidence_weight_v99",
        ),
        _ev(
            eid="mev_tr",
            layer=LAYER_CAN_TRANSFER,
            confidence=0.9,
            algorithm_version="evidence_weight_v99",
        ),
    ]
    proj = project_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=rows,
        algorithm_version="evidence_weight_v99",
    )
    assert proj.mastered is False
    assert proj.status != STATUS_MASTERED
    assert proj.algorithm_state == "provisional"


# --- MW-AND / authoritative mastered ---


def test_mw_and_04_three_layers_authoritative_no_skip(
    service: MasteryService,
) -> None:
    """MW-AND-04: three layers → mastered; skip_allowed stays false."""
    result = service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=_three_layers(),
    )
    proj = result.projection
    assert proj.mastered is True
    assert proj.skip_allowed is False
    assert proj.status == STATUS_MASTERED
    assert proj.display_status == DISPLAY_MASTERED
    assert proj.algorithm_version == ALGORITHM_VERSION
    assert proj.algorithm_state == ALGORITHM_STATE
    assert set(proj.layers_met) == {
        LAYER_CAN_DO,
        LAYER_CAN_EXPLAIN,
        LAYER_CAN_TRANSFER,
    }
    assert proj.score == pytest.approx(W_DO + W_EXPLAIN + W_TRANSFER)
    assert result.review_item is not None
    assert result.review_item.enqueued is False
    body = proj.to_dict()
    assert body["mastered"] is True
    assert body["skip_allowed"] is False
    for phrase in FORBIDDEN_COPY_PHRASES:
        assert phrase not in str(body)
        assert phrase not in ADVISORY_PROVISIONAL
    assert "已达标（可复习）" in body["display_status"]


def test_mw_and_01_weighted_single_layer_cannot_grant_mastered() -> None:
    """MW-AND-01: inflated W_do alone must not grant mastered."""
    rows = [_ev(eid="mev_do", layer=LAYER_CAN_DO)]
    proj = project_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=rows,
        layer_weights={
            LAYER_CAN_DO: 100.0,
            LAYER_CAN_EXPLAIN: 0.01,
            LAYER_CAN_TRANSFER: 0.01,
        },
    )
    assert proj.mastered is False
    assert proj.status != STATUS_MASTERED
    assert proj.layers_met == (LAYER_CAN_DO,)
    assert proj.score == pytest.approx(100.0)


def test_mw_and_02_partial_layer_blocks_mastered() -> None:
    """MW-AND-02: partial/not_assessed on one layer → not mastered."""
    rows = [
        _ev(eid="mev_do", layer=LAYER_CAN_DO),
        _ev(
            eid="mev_ex",
            layer=LAYER_CAN_EXPLAIN,
            confidence=0.95,
            reason_codes=(SCORE_PARTIAL,),
        ),
        _ev(eid="mev_tr", layer=LAYER_CAN_TRANSFER, confidence=0.95),
    ]
    proj = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=rows
    )
    assert proj.mastered is False
    assert LAYER_CAN_EXPLAIN not in proj.layers_met

    rows2 = [
        _ev(eid="mev_do2", layer=LAYER_CAN_DO),
        _ev(eid="mev_ex2", layer=LAYER_CAN_EXPLAIN, confidence=0.95),
        _ev(
            eid="mev_tr2",
            layer=LAYER_CAN_TRANSFER,
            confidence=0.95,
            reason_codes=(SCORE_NOT_ASSESSED,),
        ),
    ]
    proj2 = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=rows2
    )
    assert proj2.mastered is False


# --- MW-LAYER ---


def test_mw_layer_missing_not_mastered(service: MasteryService) -> None:
    """MW-LAYER-01/02: missing layer → not mastered."""
    only_do = service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=[_ev(eid="mev_do", layer=LAYER_CAN_DO)],
    )
    assert only_do.projection.mastered is False
    assert only_do.projection.status != STATUS_MASTERED

    two = service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_b",
        evidence_rows=[
            _ev(eid="mev_do_b", layer=LAYER_CAN_DO, node_id="node_b"),
            _ev(
                eid="mev_ex_b",
                layer=LAYER_CAN_EXPLAIN,
                confidence=0.9,
                node_id="node_b",
            ),
        ],
    )
    assert two.projection.mastered is False
    assert two.projection.status == STATUS_PROVISIONAL
    assert two.projection.display_status == DISPLAY_PROVISIONAL


def test_mw_layer_05_transfer_requires_independent_evidence() -> None:
    """MW-LAYER-05: transfer without independent refs → layer fails."""
    rows = [
        _ev(eid="mev_do", layer=LAYER_CAN_DO),
        _ev(eid="mev_ex", layer=LAYER_CAN_EXPLAIN, confidence=0.9),
        _ev(
            eid="mev_tr",
            layer=LAYER_CAN_TRANSFER,
            confidence=0.9,
            refs=("ref:reuse_do_only",),
            reason_codes=(REASON_TRANSFER_EVIDENCE_MISSING,),
        ),
    ]
    proj = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=rows
    )
    assert proj.mastered is False
    assert LAYER_CAN_TRANSFER not in proj.layers_met


# --- MW-TE ---


@pytest.mark.parametrize(
    ("confidence", "expect_layer", "expect_error"),
    [
        (0.699, False, True),  # MW-TE-01
        (0.7, True, False),  # MW-TE-02 == T_e
        (0.701, True, False),  # MW-TE-03
    ],
)
def test_mw_te_confidence_boundary(
    service: MasteryService,
    confidence: float,
    expect_layer: bool,
    expect_error: bool,
) -> None:
    result = service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=[
            _ev(eid="mev_ex", layer=LAYER_CAN_EXPLAIN, confidence=confidence),
        ],
    )
    assert result.projection.dimensions[LAYER_CAN_EXPLAIN] is expect_layer
    assert result.projection.mastered is False
    if expect_error:
        assert result.error_code == ERROR_MASTERY_LOW_CONFIDENCE
        assert result.projection.display_status == DISPLAY_NEEDS_REVIEW
    else:
        assert result.error_code is None


def test_mw_te_04_null_nan_oob_low_confidence(service: MasteryService) -> None:
    """MW-TE-04: null / NaN / OOB confidence → low confidence path."""
    for eid, conf in (
        ("mev_null", None),
        ("mev_nan", float("nan")),
        ("mev_neg", -0.1),
        ("mev_hi", 1.1),
    ):
        unit = MasteryProjectionUnit()
        svc = MasteryService(unit=unit)
        result = svc.project_mastery_from_evidence(
            user_id="usr_t53",
            node_id="node_a",
            evidence_rows=[
                _ev(eid=eid, layer=LAYER_CAN_EXPLAIN, confidence=conf),
            ],
        )
        assert result.projection.layers_met == ()
        assert result.projection.mastered is False
        if conf is None or (isinstance(conf, float) and math.isnan(conf)):
            assert result.error_code == ERROR_MASTERY_LOW_CONFIDENCE


# --- MW-DERATE ---


def test_mw_derate_01_repeat_reduces_w_eff_not_layer() -> None:
    """MW-DERATE-01: D_repeat multiplies W_eff; layer still passes."""
    first = _ev(
        eid="mev_do_a",
        layer=LAYER_CAN_DO,
        item_id="item_1",
    )
    second = _ev(
        eid="mev_do_b",
        layer=LAYER_CAN_DO,
        item_id="item_1",
    )
    # Select first (lowest id) → full weight; assert derate on second row.
    assert compute_derate_product(second, prior_eligible_same_item=True) == pytest.approx(
        D_REPEAT
    )
    proj = project_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=[first, second],
    )
    assert LAYER_CAN_DO in proj.layers_met
    # Selected evidence is mev_do_a (lowest id) → full W_do.
    assert proj.layer_weights_eff[LAYER_CAN_DO] == pytest.approx(W_DO)


def test_mw_derate_01b_selected_repeat_row_has_reduced_w_eff() -> None:
    """When selected row has a prior same item_id, W_eff uses D_repeat."""
    prior = _ev(
        eid="mev_a_prior",
        layer=LAYER_CAN_EXPLAIN,
        confidence=0.9,
        item_id="item_1",
    )
    second = _ev(eid="mev_b_do", layer=LAYER_CAN_DO, item_id="item_1")
    stale_first = _ev(
        eid="mev_stale",
        layer=LAYER_CAN_DO,
        item_id="item_1",
        course_version="cv_old",
        locked_course_version="cv_new",
    )
    proj = project_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=[prior, second],
    )
    assert LAYER_CAN_DO in proj.layers_met
    assert proj.layer_weights_eff[LAYER_CAN_DO] == pytest.approx(W_DO * D_REPEAT)

    proj_stale = project_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=[stale_first],
    )
    assert LAYER_CAN_DO not in proj_stale.layers_met


def test_mw_derate_02_hint_reduces_w_eff_not_layer() -> None:
    """MW-DERATE-02: D_hint on help→explain path; layer still passes."""
    row = _ev(
        eid="mev_ex",
        layer=LAYER_CAN_EXPLAIN,
        confidence=0.9,
        help_pending_retest=True,
    )
    assert compute_derate_product(row, prior_eligible_same_item=False) == pytest.approx(
        D_HINT
    )
    proj = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=[row]
    )
    assert LAYER_CAN_EXPLAIN in proj.layers_met
    assert proj.layer_weights_eff[LAYER_CAN_EXPLAIN] == pytest.approx(W_EXPLAIN * D_HINT)


def test_mw_derate_03_repeat_times_hint() -> None:
    """MW-DERATE-03: W_eff = W × 0.5 × 0.7."""
    prior = _ev(eid="mev_a", layer=LAYER_CAN_DO, item_id="item_x")
    row = _ev(
        eid="mev_b",
        layer=LAYER_CAN_EXPLAIN,
        confidence=0.95,
        item_id="item_x",
        help_pending_retest=True,
    )
    product = compute_derate_product(row, prior_eligible_same_item=True)
    assert product == pytest.approx(D_REPEAT * D_HINT)
    proj = project_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=[prior, row],
    )
    assert LAYER_CAN_EXPLAIN in proj.layers_met
    assert proj.layer_weights_eff[LAYER_CAN_EXPLAIN] == pytest.approx(
        W_EXPLAIN * D_REPEAT * D_HINT
    )


def test_mw_derate_04_stale_version_voids_evidence() -> None:
    """MW-DERATE-04: D_stale_version=0 → not counted for layer."""
    row = _ev(
        eid="mev_do",
        layer=LAYER_CAN_DO,
        course_version="cv_old",
        locked_course_version="cv_locked",
    )
    assert compute_derate_product(row, prior_eligible_same_item=False) == 0.0
    proj = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=[row]
    )
    assert LAYER_CAN_DO not in proj.layers_met
    assert proj.mastered is False


def test_mw_derate_05_cannot_stack_ineligible_to_pass_layer() -> None:
    """MW-DERATE-05: multiple low-quality rows cannot sum into layer pass."""
    rows = [
        _ev(eid="mev_ex1", layer=LAYER_CAN_EXPLAIN, confidence=0.4),
        _ev(eid="mev_ex2", layer=LAYER_CAN_EXPLAIN, confidence=0.5),
        _ev(eid="mev_ex3", layer=LAYER_CAN_EXPLAIN, confidence=0.6),
    ]
    proj = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=rows
    )
    assert LAYER_CAN_EXPLAIN not in proj.layers_met
    assert proj.score == pytest.approx(0.0)


def test_mw_derate_06_three_layers_with_derate_still_mastered() -> None:
    """MW-DERATE-06: derate does not block AND mastery."""
    rows = [
        _ev(eid="mev_do", layer=LAYER_CAN_DO, item_id="item_z"),
        _ev(
            eid="mev_ex",
            layer=LAYER_CAN_EXPLAIN,
            confidence=0.9,
            item_id="item_z",
            help_pending_retest=True,
        ),
        _ev(
            eid="mev_tr",
            layer=LAYER_CAN_TRANSFER,
            confidence=0.9,
            help_pending_retest=True,
        ),
    ]
    proj = project_from_evidence(
        user_id="usr_t53", node_id="node_a", evidence_rows=rows
    )
    assert proj.mastered is True
    assert proj.skip_allowed is False
    assert proj.display_status == DISPLAY_MASTERED
    assert proj.layer_weights_eff[LAYER_CAN_EXPLAIN] == pytest.approx(
        W_EXPLAIN * D_REPEAT * D_HINT
    )


# --- MW-COPY / API ---


def test_mw_copy_api_mastered_no_skip_phrases(
    client: TestClient, service: MasteryService
) -> None:
    """MW-COPY-01/02: API reflects mastered; never skip copy."""
    _login(client)
    service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=_three_layers(),
    )
    response = client.get("/api/v1/me/mastery")
    assert response.status_code == 200
    body = response.json()
    assert body["algorithm_version"] == ALGORITHM_VERSION
    assert body["algorithm_state"] == ALGORITHM_STATE
    assert body["advisory"] == ADVISORY_PROVISIONAL
    item = body["items"][0]
    assert item["mastered"] is True
    assert item["skip_allowed"] is False
    assert item["status"] == STATUS_MASTERED
    assert item["display_status"] == DISPLAY_MASTERED
    assert T_E == pytest.approx(0.7)
    assert_no_forbidden_copy(str(body))
    assert "已掌握可跳过" not in str(body)
    assert "掌握概率" not in str(body)


def test_get_me_mastery_partial_still_provisional(
    client: TestClient, service: MasteryService
) -> None:
    _login(client)
    service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=[
            _ev(eid="mev_do", layer=LAYER_CAN_DO),
            _ev(eid="mev_ex", layer=LAYER_CAN_EXPLAIN, confidence=0.9),
        ],
    )
    response = client.get("/api/v1/me/mastery")
    body = response.json()
    item = body["items"][0]
    assert item["mastered"] is False
    assert item["skip_allowed"] is False
    assert item["status"] == STATUS_PROVISIONAL


def test_get_me_mastery_empty(client: TestClient) -> None:
    _login(client)
    response = client.get("/api/v1/me/mastery")
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["algorithm_state"] == ALGORITHM_STATE
    assert body["advisory"] == ADVISORY_PROVISIONAL


def test_rule_conflict_no_positive_projection(service: MasteryService) -> None:
    result = service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=[
            _ev(
                eid="mev_ex_conflict",
                layer=LAYER_CAN_EXPLAIN,
                confidence=0.99,
                reason_codes=(REASON_RULE_CONFLICT,),
            ),
        ],
    )
    assert result.projection.layers_met == ()
    assert result.projection.mastered is False
    assert result.skipped_positive_update is True


def test_transaction_order_publish_only_after_commit(
    service: MasteryService, unit: MasteryProjectionUnit
) -> None:
    result = service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        evidence_rows=_three_layers(),
        publish=True,
    )
    assert result.published is True
    assert result.outbox_event is not None
    assert result.outbox_event.event_type == EVENT_MASTERY_PROJECTION_UPDATED
    assert result.outbox_event.committed is True
    assert result.outbox_event.published is True
    published = unit.outbox.list_published()
    assert len(published) == 1
    assert published[0].payload["mastered"] is True
    assert published[0].payload["skip_allowed"] is False
    assert published[0].payload["display_status"] == DISPLAY_MASTERED


def test_refuse_publish_uncommitted_outbox() -> None:
    store = MasteryOutboxStore()
    pending = store.append_pending(
        MasteryOutboxEvent(
            id="obx_1",
            event_type=EVENT_MASTERY_PROJECTION_UPDATED,
            user_id="usr_t53",
            node_id="node_a",
            payload={"mastered": False},
        )
    )
    with pytest.raises(RuntimeError, match="uncommitted"):
        store.publish_committed(pending.id)


def test_candidate_path_writes_algorithm_version(service: MasteryService) -> None:
    cand = EvidenceCandidate(
        id="evc_1",
        layer=LAYER_CAN_DO,
        user_id="usr_t53",
        node_id="node_a",
        reason_codes=("CAN_DO_RULE_PASS",),
    )
    result = service.project_mastery_from_evidence(
        user_id="usr_t53",
        node_id="node_a",
        candidates=[cand],
    )
    assert result.evidence_written[0].algorithm_version == ALGORITHM_VERSION
    assert result.evidence_written[0].weight == W_DO
    assert result.projection.algorithm_version == ALGORITHM_VERSION
    assert result.projection.mastered is False


def test_skip_allowed_invariant_raises() -> None:
    from app.domain.mastery.models import NodeMasteryProjection

    with pytest.raises(ValueError, match="skip_allowed"):
        NodeMasteryProjection(
            user_id="u",
            node_id="n",
            dimensions={
                LAYER_CAN_DO: True,
                LAYER_CAN_EXPLAIN: True,
                LAYER_CAN_TRANSFER: True,
            },
            score=3.0,
            skip_allowed=True,
        )
