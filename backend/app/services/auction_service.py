"""Tenant-isolated Auction Intelligence service layer (Phase 7).

Handles:
- Official auction list uploads (CSV/XLSX/JSON) with strict ambiguity-safe player matching
- Optional historical auction sale price comps upload
- Configurable per-season auction rules
- Tenant-private franchise requirements, shortlists, and mandatory human approvals
- Three-pool queries (Global Scouting Pool, Official Auction Pool, Franchise Shortlist)
- Separate Quality, Suitability, Valuation Range & Bid Strategy outputs
- Real-database-only Auction Dashboard metrics
- 2–3 player comparison including valuation & risk factors
"""

import io
import json
import re
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models import (
    AuctionAuditEntry,
    AuctionCandidate,
    AuctionSeasonRule,
    DataSource,
    FranchiseAuctionConfig,
    FranchiseShortlistItem,
    HistoricalAuctionPrice,
    Organization,
    Player,
    PlayerAlias,
    PlayerExternalId,
    PlayerReliabilityProfile,
)
from app.services.auction_engine import (
    build_bid_strategy,
    compute_franchise_suitability,
    compute_player_quality_score,
    estimate_auction_valuation,
)
from app.services.cricket_analytics import get_player_intelligence_analytics
from app.services.identity_resolution import _is_abbreviated_pair, normalize_entity_name


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return s or f"org-{uuid.uuid4().hex[:6]}"


def _parse_upload_dataframe(filename: str, content: bytes) -> pd.DataFrame:
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        return pd.read_csv(io.BytesIO(content))
    if ext in {".xlsx", ".xls"}:
        return pd.read_excel(io.BytesIO(content), engine="openpyxl")
    if ext == ".json":
        data = json.loads(content.decode("utf-8"))
        if isinstance(data, dict):
            data = data.get("items") or data.get("candidates") or [data]
        return pd.DataFrame(data)
    raise AppError(
        f"Unsupported auction file format '{ext}'. Use CSV, XLSX, or JSON.",
        code="UNSUPPORTED_FILE_FORMAT",
        status_code=400,
    )


def _to_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"true", "1", "yes", "y", "overseas"}


def _to_float(val: Any) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _clean_opt(val: Any) -> str | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    return s or None


async def _ensure_org(session: AsyncSession, org_id: uuid.UUID) -> Organization:
    org = (await session.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
    if org is None:
        raise AppError("Franchise organization not found.", code="ORGANIZATION_NOT_FOUND", status_code=404)
    return org


async def _match_candidate_to_global_player(
    session: AsyncSession,
    raw_name: str,
    country: str | None,
    external_id: str | None,
    source_id: uuid.UUID,
) -> tuple[uuid.UUID | None, str, dict[str, Any]]:
    """Strict non-auto-merging identity matcher for official auction lists."""
    # 1. Verified external ID match
    if external_id:
        ext_row = (
            await session.execute(
                select(PlayerExternalId).where(
                    PlayerExternalId.data_source_id == source_id,
                    PlayerExternalId.external_id == external_id,
                )
            )
        ).scalar_one_or_none()
        if ext_row:
            return ext_row.player_id, "MATCHED_VERIFIED", {"matched_by": "external_id"}

    norm = normalize_entity_name(raw_name)
    all_players = list((await session.execute(select(Player))).scalars().all())
    exact = [p for p in all_players if (p.normalized_name or normalize_entity_name(p.canonical_name)) == norm]
    if len(exact) == 1:
        status = "MATCHED_VERIFIED" if exact[0].identity_status == "VERIFIED" else "MATCHED_AUTO"
        return exact[0].id, status, {"matched_by": "exact_normalized_name"}
    if len(exact) > 1:
        # Disambiguate strictly by country if unique, otherwise flag AMBIGUOUS_REVIEW
        if country:
            c_match = [p for p in exact if (p.country or "").lower() == country.lower()]
            if len(c_match) == 1:
                return c_match[0].id, "MATCHED_AUTO", {"matched_by": "exact_name_and_country"}
        return (
            None,
            "AMBIGUOUS_REVIEW",
            {
                "reason": "Multiple canonical players share exact normalized name.",
                "possible_matches": [
                    {"player_id": str(p.id), "canonical_name": p.canonical_name, "country": p.country}
                    for p in exact[:5]
                ],
            },
        )

    # 2. Verified alias check
    alias_rows = (
        await session.execute(
            select(PlayerAlias).where(PlayerAlias.normalized_alias == norm)
        )
    ).scalars().all()
    if len(alias_rows) == 1 and alias_rows[0].is_verified:
        return alias_rows[0].player_id, "MATCHED_VERIFIED", {"matched_by": "verified_alias"}

    # 3. Abbreviated / surname similarity -> NEVER auto-merge! Queue for manual review.
    ambig = []
    for p in all_players:
        p_norm = p.normalized_name or normalize_entity_name(p.canonical_name)
        if _is_abbreviated_pair(norm, p_norm) or (
            len(norm.split()) >= 2 and norm.split()[-1] == p_norm.split()[-1] and norm.split()[0][:1] == p_norm.split()[0][:1]
        ):
            ambig.append({"player_id": str(p.id), "canonical_name": p.canonical_name, "country": p.country})

    if ambig:
        return (
            None,
            "AMBIGUOUS_REVIEW",
            {
                "reason": "Similar or abbreviated player name found; manual review required (never auto-merged).",
                "possible_matches": ambig[:5],
            },
        )

    return None, "UNMATCHED", {"reason": "No matching player found in global scouting database."}


async def upload_official_auction_list(
    session: AsyncSession,
    filename: str,
    content: bytes,
    source_name: str,
    provider: str | None,
    license_name: str | None,
    source_url: str | None,
    default_competition: str,
    default_season: str,
) -> dict[str, Any]:
    """Validate, privately persist, and ingest an official auction list with identity verification."""
    settings = get_settings()
    if len(content) > settings.max_upload_size_bytes:
        raise AppError("Uploaded auction file exceeds maximum size limit.", code="FILE_TOO_LARGE", status_code=413)

    # Save raw file privately (outside public web root)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(filename).name)
    raw_dir = Path(settings.raw_data_dir) / "auction_lists"
    raw_dir.mkdir(parents=True, exist_ok=True)
    private_path = raw_dir / f"{uuid.uuid4().hex[:8]}_{safe_name}"
    private_path.write_bytes(content)

    # Register or reuse provenance DataSource
    src = (await session.execute(select(DataSource).where(DataSource.name == source_name))).scalar_one_or_none()
    if src is None:
        src = DataSource(
            name=source_name,
            source_type="MANUAL",
            provider=provider or "Official Auction Upload",
            license_name=license_name or "Authorized Franchise / Official Public List",
            source_url=source_url,
            dataset_type="auction_lists",
            format_scope="T20",
        )
        session.add(src)
        await session.flush()

    df = _parse_upload_dataframe(filename, content)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    counts = {
        "total_rows": int(len(df)),
        "inserted": 0,
        "skipped_duplicates": 0,
        "matched_verified": 0,
        "matched_auto": 0,
        "ambiguous_review": 0,
        "unmatched": 0,
    }

    for rec in df.to_dict(orient="records"):
        p_name = _clean_opt(rec.get("player_name") or rec.get("name") or rec.get("player"))
        if not p_name:
            continue
        comp = _clean_opt(rec.get("competition_name") or rec.get("competition")) or default_competition
        season = _clean_opt(rec.get("season_label") or rec.get("season")) or default_season

        dup = (
            await session.execute(
                select(AuctionCandidate).where(
                    AuctionCandidate.competition_name == comp,
                    AuctionCandidate.season_label == season,
                    AuctionCandidate.player_name == p_name,
                )
            )
        ).scalar_one_or_none()
        if dup:
            counts["skipped_duplicates"] += 1
            continue

        country = _clean_opt(rec.get("country") or rec.get("nationality"))
        ext_id = _clean_opt(rec.get("external_id") or rec.get("player_external_id"))
        pid, m_status, attrs = await _match_candidate_to_global_player(
            session=session,
            raw_name=p_name,
            country=country,
            external_id=ext_id,
            source_id=src.id,
        )
        attrs["raw_source_file"] = safe_name

        cand = AuctionCandidate(
            competition_name=comp,
            season_label=season,
            player_id=pid,
            player_name=p_name,
            country=country,
            registered_role=_clean_opt(rec.get("registered_role") or rec.get("role") or rec.get("specialism")),
            base_price=_to_float(rec.get("base_price") or rec.get("reserve_price")),
            currency=_clean_opt(rec.get("currency")) or "INR_LAKHS",
            is_overseas=_to_bool(rec.get("is_overseas") if "is_overseas" in rec else rec.get("overseas")),
            capped_status=_clean_opt(rec.get("capped_status") or rec.get("capped")),
            player_category=_clean_opt(rec.get("player_category") or rec.get("category") or rec.get("set")),
            registration_ref=_clean_opt(rec.get("registration_ref") or rec.get("lot_no") or rec.get("sr_no")),
            match_status=m_status,
            availability_status="REGISTERED",
            candidate_attributes=attrs,
            source_id=src.id,
        )
        session.add(cand)
        counts["inserted"] += 1
        if m_status == "MATCHED_VERIFIED":
            counts["matched_verified"] += 1
        elif m_status == "MATCHED_AUTO":
            counts["matched_auto"] += 1
        elif m_status == "AMBIGUOUS_REVIEW":
            counts["ambiguous_review"] += 1
        else:
            counts["unmatched"] += 1

    session.add(
        AuctionAuditEntry(
            organization_id=None,
            action_type="AUCTION_POOL_UPLOAD",
            entity_type="data_source",
            entity_id=str(src.id),
            actor_label="auction_admin",
            details={"competition": default_competition, "season": default_season, **counts},
        )
    )
    await session.commit()
    return {
        "source_id": src.id,
        "competition_name": default_competition,
        "season_label": default_season,
        "file_stored_privately": True,
        **counts,
    }


async def upload_historical_prices(
    session: AsyncSession, filename: str, content: bytes, source_name: str
) -> dict[str, Any]:
    df = _parse_upload_dataframe(filename, content)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    src = (await session.execute(select(DataSource).where(DataSource.name == source_name))).scalar_one_or_none()
    if src is None:
        src = DataSource(
            name=source_name,
            source_type="MANUAL",
            provider="Historical Auction Comps",
            dataset_type="historical_auction_prices",
        )
        session.add(src)
        await session.flush()

    inserted = 0
    for rec in df.to_dict(orient="records"):
        pname = _clean_opt(rec.get("player_name") or rec.get("player"))
        sold = _to_float(rec.get("sold_price") or rec.get("price"))
        if not pname or sold is None:
            continue
        norm = normalize_entity_name(pname)
        p_obj = (
            await session.execute(select(Player).where(Player.normalized_name == norm).limit(1))
        ).scalar_one_or_none()
        session.add(
            HistoricalAuctionPrice(
                player_id=p_obj.id if p_obj else None,
                player_name=pname,
                competition_name=_clean_opt(rec.get("competition_name") or rec.get("competition")) or "IPL",
                season_label=_clean_opt(rec.get("season_label") or rec.get("season")) or "2024",
                role=_clean_opt(rec.get("role")),
                base_price=_to_float(rec.get("base_price")),
                sold_price=sold,
                currency=_clean_opt(rec.get("currency")) or "INR_LAKHS",
                is_overseas=_to_bool(rec.get("is_overseas")),
                sold_status=_clean_opt(rec.get("sold_status")) or "SOLD",
                source_id=src.id,
            )
        )
        inserted += 1
    await session.commit()
    return {"source_id": src.id, "inserted": inserted}


async def resolve_auction_candidate(
    session: AsyncSession,
    candidate_id: uuid.UUID,
    action: str,
    player_id: uuid.UUID | None,
    actor_label: str,
) -> AuctionCandidate:
    cand = (
        await session.execute(select(AuctionCandidate).where(AuctionCandidate.id == candidate_id))
    ).scalar_one_or_none()
    if cand is None:
        raise AppError("Auction candidate not found.", code="CANDIDATE_NOT_FOUND", status_code=404)

    if action == "LINK_PLAYER":
        if player_id is None:
            raise AppError("player_id is required for LINK_PLAYER.", code="PLAYER_ID_REQUIRED", status_code=400)
        p_obj = (await session.execute(select(Player).where(Player.id == player_id))).scalar_one_or_none()
        if p_obj is None:
            raise AppError("Target player not found.", code="PLAYER_NOT_FOUND", status_code=404)
        cand.player_id = p_obj.id
        cand.match_status = "MATCHED_VERIFIED"
    elif action == "CREATE_PLAYER":
        norm = normalize_entity_name(cand.player_name)
        new_p = Player(
            canonical_name=cand.player_name,
            normalized_name=norm,
            country=cand.country,
            primary_role=cand.registered_role,
            identity_status="PROVISIONAL",
            source_id=cand.source_id,
        )
        session.add(new_p)
        await session.flush()
        cand.player_id = new_p.id
        cand.match_status = "MATCHED_VERIFIED"
    elif action == "MARK_UNAVAILABLE":
        cand.availability_status = "UNAVAILABLE"
    elif action == "MARK_AVAILABLE":
        cand.availability_status = "VERIFIED_AVAILABLE"

    session.add(
        AuctionAuditEntry(
            organization_id=None,
            action_type=f"CANDIDATE_{action}",
            entity_type="auction_candidate",
            entity_id=str(cand.id),
            actor_label=actor_label,
            details={"player_id": str(cand.player_id) if cand.player_id else None, "match_status": cand.match_status},
        )
    )
    await session.commit()
    await session.refresh(cand)
    return cand


async def _evaluate_player_for_auction(
    session: AsyncSession,
    player_id: uuid.UUID,
    competition_name: str,
    season_label: str,
    franchise_cfg: FranchiseAuctionConfig | None,
    target_role_override: str | None = None,
) -> dict[str, Any]:
    intel = await get_player_intelligence_analytics(session, player_id=player_id)
    cand = (
        await session.execute(
            select(AuctionCandidate).where(
                AuctionCandidate.player_id == player_id,
                AuctionCandidate.competition_name == competition_name,
                AuctionCandidate.season_label == season_label,
            )
        )
    ).scalar_one_or_none()
    in_pool = cand is not None
    effective_role = target_role_override or (cand.registered_role if cand else None) or intel["player"].get("primary_role")
    is_overseas = bool(cand.is_overseas) if cand else False
    avail_status = cand.availability_status if cand else "NOT_REGISTERED"
    base_price = float(cand.base_price) if (cand and cand.base_price is not None) else None
    currency = (franchise_cfg.currency if franchise_cfg else None) or (cand.currency if cand else "INR_LAKHS")

    # Reliability profile (prefer T20 then ALL)
    rel_rows = (
        await session.execute(
            select(PlayerReliabilityProfile).where(
                PlayerReliabilityProfile.player_id == player_id,
                PlayerReliabilityProfile.format_code.in_(["T20", "ALL"]),
            )
        )
    ).scalars().all()
    eb_bat_q = next((r.performance_quality_score for r in rel_rows if r.discipline == "BATTING"), None)
    eb_bowl_q = next((r.performance_quality_score for r in rel_rows if r.discipline == "BOWLING"), None)
    rel_scores = [r.reliability_score for r in rel_rows if r.reliability_score is not None]
    conf_scores = [r.evidence_confidence_score for r in rel_rows if r.evidence_confidence_score is not None]
    reliability_score = max(rel_scores) if rel_scores else None
    evidence_conf = max(conf_scores) if conf_scores else None

    quality_score, quality_source = compute_player_quality_score(
        batting_overall=intel["batting"]["overall"],
        bowling_overall=intel["bowling"]["overall"],
        eb_quality_batting=eb_bat_q,
        eb_quality_bowling=eb_bowl_q,
    )

    cfg_dict = (
        {
            "required_roles": franchise_cfg.required_roles,
            "priority_positions": franchise_cfg.priority_positions,
            "max_overseas": franchise_cfg.max_overseas,
            "current_overseas_count": franchise_cfg.current_overseas_count,
            "total_purse_remaining": float(franchise_cfg.total_purse_remaining),
            "players_needed_total": franchise_cfg.players_needed_total,
        }
        if franchise_cfg
        else None
    )

    suitability = compute_franchise_suitability(
        quality_score=quality_score,
        batting_overall=intel["batting"]["overall"],
        bowling_overall=intel["bowling"]["overall"],
        batting_by_phase=intel["batting"]["by_phase"],
        bowling_by_phase=intel["bowling"]["by_phase"],
        batting_by_comp=intel["batting"]["by_competition"],
        batting_by_format=intel["batting"]["by_format"],
        pressure_dashboard=intel["pressure_dashboard"],
        reliability_score=reliability_score,
        evidence_confidence=evidence_conf,
        recent_form=intel["recent_form"],
        target_role=effective_role,
        is_overseas=is_overseas,
        availability_status=avail_status,
        in_official_pool=in_pool,
        franchise_cfg=cfg_dict,
    )

    # Role scarcity strictly within the official auction pool for this competition & season
    pool_all = (
        await session.execute(
            select(AuctionCandidate).where(
                AuctionCandidate.competition_name == competition_name,
                AuctionCandidate.season_label == season_label,
            )
        )
    ).scalars().all()
    if effective_role:
        scarcity_cnt = sum(
            1
            for c in pool_all
            if c.registered_role and (effective_role.lower() in c.registered_role.lower() or c.registered_role.lower() in effective_role.lower())
        )
    else:
        scarcity_cnt = len(pool_all)

    # Historical comparable sold prices (real uploaded comps only!)
    hist_stmt = select(HistoricalAuctionPrice).where(
        HistoricalAuctionPrice.competition_name == competition_name,
        HistoricalAuctionPrice.sold_status == "SOLD",
    )
    if effective_role:
        hist_stmt = hist_stmt.where(HistoricalAuctionPrice.role.ilike(f"%{effective_role}%"))
    hist_rows = (await session.execute(hist_stmt)).scalars().all()
    comp_prices = [float(h.sold_price) for h in hist_rows if h.sold_price is not None]

    purse = float(franchise_cfg.total_purse_remaining) if franchise_cfg else 5000.0
    needed_total = int(franchise_cfg.players_needed_total) if franchise_cfg else 5
    valuation = estimate_auction_valuation(
        base_price=base_price,
        currency=currency,
        quality_score=quality_score,
        suitability_score=suitability["suitability_score"],
        evidence_confidence=evidence_conf,
        role_scarcity_count=max(1, scarcity_cnt),
        historical_comp_prices=comp_prices,
        purse_remaining=purse,
        players_needed_total=needed_total,
    )

    # Real backup candidates in the same official auction pool & role
    backups = []
    for c in pool_all:
        if c.player_id == player_id or c.player_id is None:
            continue
        if effective_role and c.registered_role and (
            effective_role.lower() in c.registered_role.lower() or c.registered_role.lower() in effective_role.lower()
        ):
            backups.append(
                {
                    "player_id": str(c.player_id),
                    "canonical_name": c.player_name,
                    "base_price": float(c.base_price) if c.base_price is not None else None,
                    "is_overseas": c.is_overseas,
                }
            )

    needed_in_role = 0
    if franchise_cfg and effective_role:
        for rk, rv in (franchise_cfg.required_roles or {}).items():
            if rk.lower() in effective_role.lower() or effective_role.lower() in rk.lower():
                needed_in_role = max(needed_in_role, int(rv))

    return {
        "player_id": str(player_id),
        "canonical_name": intel["player"]["canonical_name"],
        "country": intel["player"]["country"],
        "target_role": effective_role,
        "in_official_pool": in_pool,
        "availability_status": avail_status,
        "is_overseas": is_overseas,
        "player_quality_score": quality_score,
        "player_quality_source": quality_source,
        "reliability_score": reliability_score,
        "evidence_confidence_score": evidence_conf,
        "suitability": suitability,
        "valuation": valuation,
        "backup_candidates": backups,
        "needed_in_role": needed_in_role,
        "batting_overall": intel["batting"]["overall"],
        "bowling_overall": intel["bowling"]["overall"],
        "batting_high_pressure": intel["batting"]["by_pressure_tier"].get("HIGH_OR_CRITICAL"),
        "bowling_high_pressure": intel["bowling"]["by_pressure_tier"].get("HIGH_OR_CRITICAL"),
        "batting_by_format": intel["batting"]["by_format"],
    }


async def get_franchise_shortlist_with_strategy(
    session: AsyncSession,
    org_id: uuid.UUID,
    competition_name: str,
    season_label: str,
) -> list[dict[str, Any]]:
    await _ensure_org(session, org_id)
    cfg = (
        await session.execute(
            select(FranchiseAuctionConfig).where(
                FranchiseAuctionConfig.organization_id == org_id,
                FranchiseAuctionConfig.competition_name == competition_name,
                FranchiseAuctionConfig.season_label == season_label,
            )
        )
    ).scalar_one_or_none()

    # STRICT tenant boundary filter
    items = (
        await session.execute(
            select(FranchiseShortlistItem).where(
                FranchiseShortlistItem.organization_id == org_id,
                FranchiseShortlistItem.competition_name == competition_name,
                FranchiseShortlistItem.season_label == season_label,
            )
            .order_by(FranchiseShortlistItem.created_at.desc())
        )
    ).scalars().all()

    out: list[dict[str, Any]] = []
    for item in items:
        ev = await _evaluate_player_for_auction(
            session=session,
            player_id=item.player_id,
            competition_name=competition_name,
            season_label=season_label,
            franchise_cfg=cfg,
            target_role_override=item.target_role,
        )
        strat = build_bid_strategy(
            player_name=ev["canonical_name"],
            target_role=ev["target_role"],
            suitability=ev["suitability"],
            valuation=ev["valuation"],
            human_max_bid_override=float(item.human_max_bid_override) if item.human_max_bid_override is not None else None,
            human_approval_status=item.human_approval_status,
            backup_candidates=ev["backup_candidates"],
            in_official_pool=ev["in_official_pool"],
            needed_in_role=ev["needed_in_role"],
        )
        out.append(
            {
                "id": str(item.id),
                "organization_id": str(item.organization_id),
                "player_id": str(item.player_id),
                "canonical_name": ev["canonical_name"],
                "target_role": ev["target_role"],
                "priority_tier": item.priority_tier,
                "is_backup_for_role": item.is_backup_for_role,
                "human_approval_status": item.human_approval_status,
                "human_max_bid_override": float(item.human_max_bid_override) if item.human_max_bid_override is not None else None,
                "approved_by_name": item.approved_by_name,
                "approved_at": item.approved_at.isoformat() if item.approved_at else None,
                "notes": item.notes,
                "in_official_pool": ev["in_official_pool"],
                "availability_status": ev["availability_status"],
                "is_overseas": ev["is_overseas"],
                "player_quality_score": ev["player_quality_score"],
                "player_quality_source": ev["player_quality_source"],
                "suitability": ev["suitability"],
                "valuation": ev["valuation"],
                "bid_strategy": strat,
            }
        )
    return out


async def get_auction_dashboard(
    session: AsyncSession,
    org_id: uuid.UUID,
    competition_name: str,
    season_label: str,
) -> dict[str, Any]:
    await _ensure_org(session, org_id)
    candidates = (
        await session.execute(
            select(AuctionCandidate).where(
                AuctionCandidate.competition_name == competition_name,
                AuctionCandidate.season_label == season_label,
            )
        )
    ).scalars().all()
    cfg = (
        await session.execute(
            select(FranchiseAuctionConfig).where(
                FranchiseAuctionConfig.organization_id == org_id,
                FranchiseAuctionConfig.competition_name == competition_name,
                FranchiseAuctionConfig.season_label == season_label,
            )
        )
    ).scalar_one_or_none()
    shortlist = (
        await session.execute(
            select(FranchiseShortlistItem).where(
                FranchiseShortlistItem.organization_id == org_id,
                FranchiseShortlistItem.competition_name == competition_name,
                FranchiseShortlistItem.season_label == season_label,
            )
        )
    ).scalars().all()

    matched_pids = [c.player_id for c in candidates if c.player_id is not None]
    profiles_analysed = 0
    high_conf_profiles = 0
    if matched_pids:
        rel_rows = (
            await session.execute(
                select(PlayerReliabilityProfile).where(PlayerReliabilityProfile.player_id.in_(matched_pids))
            )
        ).scalars().all()
        by_p: dict[uuid.UUID, float] = {}
        for r in rel_rows:
            by_p[r.player_id] = max(by_p.get(r.player_id, 0.0), float(r.evidence_confidence_score))
        profiles_analysed = len(by_p)
        high_conf_profiles = sum(1 for v in by_p.values() if v >= 60.0)

    role_counts = Counter(c.registered_role or "Unspecified" for c in candidates)
    ambig_cnt = sum(1 for c in candidates if c.match_status == "AMBIGUOUS_REVIEW")
    unmatched_cnt = sum(1 for c in candidates if c.match_status == "UNMATCHED")
    backup_cnt = sum(1 for s in shortlist if s.priority_tier == "BACKUP" or s.is_backup_for_role)

    list_status = (
        "NO_LIST_UPLOADED"
        if not candidates
        else ("REVIEW_PENDING" if (ambig_cnt + unmatched_cnt) > 0 else "VERIFIED_READY")
    )

    return {
        "competition_name": competition_name,
        "season_label": season_label,
        "auction_list_status": list_status,
        "total_registered_candidates": len(candidates),
        "ambiguous_candidates": ambig_cnt,
        "unmatched_candidates": unmatched_cnt,
        "profiles_analysed": profiles_analysed,
        "high_confidence_profiles": high_conf_profiles,
        "shortlisted_candidates": len(shortlist),
        "backup_candidates": backup_cnt,
        "role_distribution": dict(sorted(role_counts.items())),
        "budget_remaining": float(cfg.total_purse_remaining) if cfg else None,
        "currency": cfg.currency if cfg else "INR_LAKHS",
        "overseas_slots_remaining": max(0, cfg.max_overseas - cfg.current_overseas_count) if cfg else None,
        "max_overseas": cfg.max_overseas if cfg else None,
        "players_needed_total": cfg.players_needed_total if cfg else None,
        "auto_bid_enabled": False,
    }


async def compare_auction_candidates(
    session: AsyncSession,
    org_id: uuid.UUID,
    player_ids: list[uuid.UUID],
    competition_name: str,
    season_label: str,
) -> dict[str, Any]:
    await _ensure_org(session, org_id)
    if len(player_ids) < 2 or len(player_ids) > 3:
        raise AppError("Select 2 or 3 players to compare.", code="INVALID_COMPARISON_COUNT", status_code=400)
    cfg = (
        await session.execute(
            select(FranchiseAuctionConfig).where(
                FranchiseAuctionConfig.organization_id == org_id,
                FranchiseAuctionConfig.competition_name == competition_name,
                FranchiseAuctionConfig.season_label == season_label,
            )
        )
    ).scalar_one_or_none()
    evaluated = [
        await _evaluate_player_for_auction(
            session=session,
            player_id=pid,
            competition_name=competition_name,
            season_label=season_label,
            franchise_cfg=cfg,
        )
        for pid in player_ids
    ]
    return {
        "organization_id": str(org_id),
        "competition_name": competition_name,
        "season_label": season_label,
        "players": evaluated,
        "disclaimer": evaluated[0]["valuation"]["disclaimer"] if evaluated else "",
    }
