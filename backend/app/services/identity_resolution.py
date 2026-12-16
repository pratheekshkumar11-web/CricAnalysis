"""Multi-tier Player Identity Resolution engine with strict ambiguity safeguards."""

import math
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models import (
    AuctionCandidate,
    Delivery,
    Dismissal,
    ExternalSourceMapping,
    IdentityResolutionQueue,
    Player,
    PlayerAlias,
    PlayerAppearance,
    PlayerBattingStyle,
    PlayerBowlingStyle,
    PlayerExternalId,
    PlayerMatchStats,
    PlayerRole,
    PlayerStatRecord,
    Scorecard,
    ScorecardEntry,
)


def normalize_entity_name(raw_name: str) -> str:
    """Normalize accents, punctuation, and whitespace while keeping token order."""
    nfkd = unicodedata.normalize("NFKD", raw_name)
    ascii_str = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9\s]", " ", ascii_str.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _name_signature(norm_name: str) -> tuple[str, str] | None:
    """Return (first_initial, last_token) for abbreviation/initial matching."""
    tokens = norm_name.split()
    if len(tokens) < 2:
        return None
    return (tokens[0][0], tokens[-1])


def _is_abbreviated_pair(norm_a: str, norm_b: str) -> bool:
    """Return True if one name looks like initials/abbreviation of the other (e.g., 'v kohli' vs 'virat kohli')."""
    toks_a = norm_a.split()
    toks_b = norm_b.split()
    if len(toks_a) < 2 or len(toks_b) < 2:
        return False
    # Check standard first-initial + matching surname OR first-initial + shared primary surname token
    last_match = toks_a[-1] == toks_b[-1]
    shared_non_initial = bool(set(toks_a[1:]) & set(toks_b[1:]))
    if (last_match or shared_non_initial) and (len(toks_a[0]) <= 2 or len(toks_b[0]) <= 2):
        if toks_a[0][0] == toks_b[0][0]:
            return True
    return False


def _safe_str(val: Any) -> str:
    """Convert optional/NaN attribute values safely into trimmed strings."""
    if val is None:
        return ""
    if isinstance(val, float) and math.isnan(val):
        return ""
    return str(val).strip()


def _clean_attrs(attrs: dict[str, Any] | None) -> dict[str, Any]:
    """Strip NaN floats from raw attribute dicts for safe JSONB storage."""
    if not attrs:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in attrs.items():
        if isinstance(v, float) and math.isnan(v):
            cleaned[str(k)] = None
        else:
            cleaned[str(k)] = v
    return cleaned


def _attributes_conflict(player: Player, attrs: dict[str, Any]) -> bool:
    """Return True if supplied attributes directly contradict an existing player's known metadata."""
    c_in = _safe_str(attrs.get("country")).lower()
    c_existing = _safe_str(player.country).lower()
    if c_in and c_existing and c_in != c_existing:
        return True

    dob_in = _safe_str(attrs.get("date_of_birth"))[:10]
    if dob_in and player.date_of_birth:
        if dob_in != player.date_of_birth.isoformat():
            return True
    return False


def _attributes_strongly_confirm(player: Player, attrs: dict[str, Any]) -> bool:
    """Require DOB + country match (or exact verified metadata) before auto-merging abbreviations."""
    c_in = _safe_str(attrs.get("country")).lower()
    c_existing = _safe_str(player.country).lower()
    dob_in = _safe_str(attrs.get("date_of_birth"))[:10]
    if dob_in and player.date_of_birth and dob_in == player.date_of_birth.isoformat():
        if not c_in or not c_existing or c_in == c_existing:
            return True
    return False


def _classify_bowling(style_raw: str | None) -> tuple[str | None, str]:
    """Derive bowling arm and PACE/SPIN classification from style description."""
    s = (style_raw or "").lower()
    arm = "LEFT" if "left" in s else ("RIGHT" if "right" in s else None)
    spin_markers = ("spin", "orthodox", "chinaman", "legbreak", "offbreak", "googly", "slow")
    btype = "SPIN" if any(m in s for m in spin_markers) else "PACE"
    return arm, btype


async def _ensure_player_attributes(
    session: AsyncSession,
    player: Player,
    source_id: uuid.UUID | None,
    attrs: dict[str, Any],
) -> None:
    """Enrich missing canonical player fields and populate normalized role/style tables."""
    country_val = _safe_str(attrs.get("country"))
    if country_val and not player.country:
        player.country = country_val
    dob_str = _safe_str(attrs.get("date_of_birth"))[:10]
    if dob_str and not player.date_of_birth:
        player.date_of_birth = date.fromisoformat(dob_str)

    role = _safe_str(attrs.get("primary_role"))
    if role and not player.primary_role:
        player.primary_role = role
    if role:
        existing_role = (
            await session.execute(
                select(PlayerRole).where(
                    PlayerRole.player_id == player.id,
                    PlayerRole.role_code == role.upper(),
                    PlayerRole.format_code == "ALL",
                )
            )
        ).scalar_one_or_none()
        if not existing_role:
            session.add(
                PlayerRole(
                    player_id=player.id,
                    role_code=role.upper(),
                    format_code="ALL",
                    is_primary=True,
                    source_id=source_id,
                )
            )

    bat_style = _safe_str(attrs.get("batting_style"))
    if bat_style and not player.batting_style:
        player.batting_style = bat_style
    if bat_style:
        hand = "LHB" if "left" in bat_style.lower() else "RHB"
        existing_bat = (
            await session.execute(
                select(PlayerBattingStyle).where(
                    PlayerBattingStyle.player_id == player.id,
                    PlayerBattingStyle.batting_style == bat_style,
                )
            )
        ).scalar_one_or_none()
        if not existing_bat:
            session.add(
                PlayerBattingStyle(
                    player_id=player.id,
                    batting_hand=hand,
                    batting_style=bat_style,
                    is_primary=True,
                    source_id=source_id,
                )
            )

    bowl_style = _safe_str(attrs.get("bowling_style"))
    if bowl_style and not player.bowling_style:
        player.bowling_style = bowl_style
    if bowl_style:
        arm, btype = _classify_bowling(bowl_style)
        existing_bowl = (
            await session.execute(
                select(PlayerBowlingStyle).where(
                    PlayerBowlingStyle.player_id == player.id,
                    PlayerBowlingStyle.bowling_style == bowl_style,
                )
            )
        ).scalar_one_or_none()
        if not existing_bowl:
            session.add(
                PlayerBowlingStyle(
                    player_id=player.id,
                    bowling_arm=arm,
                    bowling_type=btype,
                    bowling_style=bowl_style,
                    is_primary=True,
                    source_id=source_id,
                )
            )


@dataclass
class ResolutionResult:
    player: Player
    was_created: bool
    resolution_method: str  # EXTERNAL_ID | SOURCE_MAPPING | EXACT_NAME | ATTRIBUTE_CONFIRMED | QUEUED_AMBIGUOUS | NEW_PLAYER
    identity_status: str  # VERIFIED | PROVISIONAL
    queued_for_review: bool
    confidence: float


async def resolve_player_identity(
    session: AsyncSession,
    data_source_id: uuid.UUID,
    raw_name: str,
    external_id: str | None = None,
    attributes: dict[str, Any] | None = None,
    ingestion_job_id: uuid.UUID | None = None,
    dry_run: bool = False,
) -> ResolutionResult:
    """Resolve a player strictly without ever blindly merging ambiguous names."""
    clean_name = raw_name.strip()
    norm_name = normalize_entity_name(clean_name)
    attrs = _clean_attrs(attributes)
    ext_key = _safe_str(external_id) or None

    # 1. Verified External ID (source-scoped)
    if ext_key:
        ext_match = (
            await session.execute(
                select(PlayerExternalId).where(
                    PlayerExternalId.data_source_id == data_source_id,
                    PlayerExternalId.external_id == ext_key,
                    PlayerExternalId.is_verified.is_(True),
                )
            )
        ).scalar_one_or_none()
        if ext_match:
            player = (
                await session.execute(select(Player).where(Player.id == ext_match.player_id))
            ).scalar_one()
            return ResolutionResult(player, False, "EXTERNAL_ID", player.identity_status, False, 1.0)

    # 2. Source-Specific Mapping (for source + external_key or exact raw_name under this source)
    lookup_key = ext_key or clean_name
    src_map = (
        await session.execute(
            select(ExternalSourceMapping).where(
                ExternalSourceMapping.data_source_id == data_source_id,
                ExternalSourceMapping.entity_type == "PLAYER",
                ExternalSourceMapping.external_key == lookup_key,
                ExternalSourceMapping.match_status == "RESOLVED",
                ExternalSourceMapping.canonical_entity_id.is_not(None),
            )
        )
    ).scalar_one_or_none()
    if src_map:
        player = (
            await session.execute(select(Player).where(Player.id == src_map.canonical_entity_id))
        ).scalar_one_or_none()
        if player:
            return ResolutionResult(player, False, "SOURCE_MAPPING", player.identity_status, False, 0.98)

    # 3. Exact Normalized Name or Verified Alias
    exact_players = list(
        (
            await session.execute(
                select(Player).where(
                    (Player.normalized_name == norm_name) | (Player.canonical_name == clean_name)
                )
            )
        )
        .scalars()
        .all()
    )
    alias_hits = list(
        (
            await session.execute(
                select(PlayerAlias).where(
                    PlayerAlias.normalized_alias == norm_name,
                    PlayerAlias.is_verified.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    alias_player_ids = {a.player_id for a in alias_hits}
    candidate_map: dict[uuid.UUID, Player] = {p.id: p for p in exact_players}
    for pid in alias_player_ids:
        if pid not in candidate_map:
            p = (await session.execute(select(Player).where(Player.id == pid))).scalar_one_or_none()
            if p:
                candidate_map[pid] = p

    exact_candidates = list(candidate_map.values())
    if len(exact_candidates) == 1 and not _attributes_conflict(exact_candidates[0], attrs):
        player = exact_candidates[0]
        if not dry_run:
            await _ensure_player_attributes(session, player, data_source_id, attrs)
            if ext_key:
                existing_ext = (
                    await session.execute(
                        select(PlayerExternalId).where(
                            PlayerExternalId.data_source_id == data_source_id,
                            PlayerExternalId.external_id == ext_key,
                        )
                    )
                ).scalar_one_or_none()
                if not existing_ext:
                    session.add(
                        PlayerExternalId(
                            player_id=player.id,
                            data_source_id=data_source_id,
                            external_id=ext_key,
                            external_name=clean_name,
                            is_verified=False,
                        )
                    )
        return ResolutionResult(player, False, "EXACT_NAME", player.identity_status, False, 0.92)

    # 4. Ambiguity Detection (homonyms with conflicting attributes, OR abbreviation/initial matches)
    ambiguous_candidates: list[Player] = list(exact_candidates)
    sig = _name_signature(norm_name)
    if sig is not None:
        all_players = list((await session.execute(select(Player))).scalars().all())
        for p in all_players:
            if p.id in candidate_map:
                continue
            p_norm = p.normalized_name or normalize_entity_name(p.canonical_name)
            if _is_abbreviated_pair(norm_name, p_norm):
                ambiguous_candidates.append(p)

    # Check if strong attribute evidence (DOB + country) uniquely resolves among candidates
    strong_matches = [
        p
        for p in ambiguous_candidates
        if not _attributes_conflict(p, attrs) and _attributes_strongly_confirm(p, attrs)
    ]
    if len(strong_matches) == 1:
        player = strong_matches[0]
        if not dry_run:
            await _ensure_player_attributes(session, player, data_source_id, attrs)
        return ResolutionResult(player, False, "ATTRIBUTE_CONFIRMED", player.identity_status, False, 0.96)

    # Otherwise: NEVER auto-merge! Create provisional player (if not dry-run) + queue for manual review if candidates exist.
    dob_str = _safe_str(attrs.get("date_of_birth"))[:10] or None
    if dry_run:
        dummy = Player(
            id=uuid.uuid4(),
            canonical_name=clean_name,
            normalized_name=norm_name,
            identity_status="PROVISIONAL",
        )
        return ResolutionResult(
            dummy,
            True,
            "QUEUED_AMBIGUOUS" if ambiguous_candidates else "NEW_PLAYER",
            "PROVISIONAL",
            bool(ambiguous_candidates),
            0.5 if ambiguous_candidates else 0.0,
        )

    is_verified_new = bool(ext_key) and not ambiguous_candidates
    new_status = "VERIFIED" if is_verified_new else "PROVISIONAL"
    new_player = Player(
        canonical_name=clean_name,
        normalized_name=norm_name,
        country=_safe_str(attrs.get("country")) or None,
        date_of_birth=date.fromisoformat(dob_str) if dob_str else None,
        batting_style=_safe_str(attrs.get("batting_style")) or None,
        bowling_style=_safe_str(attrs.get("bowling_style")) or None,
        primary_role=_safe_str(attrs.get("primary_role")) or None,
        is_wicketkeeper=bool(attrs.get("is_wicketkeeper") or False),
        identity_status=new_status,
        source_id=data_source_id,
        ingestion_job_id=ingestion_job_id,
    )
    session.add(new_player)
    await session.flush()

    await _ensure_player_attributes(session, new_player, data_source_id, attrs)

    session.add(
        PlayerAlias(
            player_id=new_player.id,
            alias_name=clean_name,
            normalized_alias=norm_name,
            alias_type="ABBREVIATION" if sig and len(norm_name.split()[0]) <= 2 else "SPELLING",
            data_source_id=data_source_id,
            is_verified=is_verified_new,
        )
    )

    if ext_key:
        session.add(
            PlayerExternalId(
                player_id=new_player.id,
                data_source_id=data_source_id,
                external_id=ext_key,
                external_name=clean_name,
                is_verified=is_verified_new,
            )
        )

    queued = False
    if ambiguous_candidates:
        queued = True
        cand_list = [
            {
                "player_id": str(c.id),
                "canonical_name": c.canonical_name,
                "country": c.country,
                "date_of_birth": c.date_of_birth.isoformat() if c.date_of_birth else None,
                "identity_status": c.identity_status,
            }
            for c in ambiguous_candidates[:10]
        ]
        reason = (
            f"Name '{clean_name}' resembles {len(ambiguous_candidates)} existing player(s) "
            "or conflicts on attributes; held as PROVISIONAL pending manual confirmation."
        )
        session.add(
            IdentityResolutionQueue(
                data_source_id=data_source_id,
                ingestion_job_id=ingestion_job_id,
                entity_type="PLAYER",
                raw_name=clean_name,
                normalized_name=norm_name,
                external_key=ext_key,
                provisional_player_id=new_player.id,
                raw_attributes=attrs,
                candidate_matches=cand_list,
                resolution_reason=reason,
                status="PENDING",
            )
        )
    else:
        # Record source mapping for fast future lookups
        existing_map = (
            await session.execute(
                select(ExternalSourceMapping).where(
                    ExternalSourceMapping.data_source_id == data_source_id,
                    ExternalSourceMapping.entity_type == "PLAYER",
                    ExternalSourceMapping.external_key == lookup_key,
                )
            )
        ).scalar_one_or_none()
        if not existing_map:
            session.add(
                ExternalSourceMapping(
                    data_source_id=data_source_id,
                    entity_type="PLAYER",
                    external_key=lookup_key,
                    external_name=clean_name,
                    canonical_entity_id=new_player.id,
                    match_status="RESOLVED" if is_verified_new else "UNMATCHED",
                    confidence=1.0 if is_verified_new else 0.7,
                )
            )

    return ResolutionResult(
        player=new_player,
        was_created=True,
        resolution_method="QUEUED_AMBIGUOUS" if queued else "NEW_PLAYER",
        identity_status=new_status,
        queued_for_review=queued,
        confidence=0.5 if queued else (1.0 if is_verified_new else 0.7),
    )


async def resolve_queue_item(
    session: AsyncSession,
    queue_id: uuid.UUID,
    action: str,
    target_player_id: uuid.UUID | None = None,
) -> IdentityResolutionQueue:
    """Apply explicit human confirmation for an ambiguous identity queue item."""
    item = (
        await session.execute(
            select(IdentityResolutionQueue).where(IdentityResolutionQueue.id == queue_id)
        )
    ).scalar_one_or_none()
    if not item:
        raise AppError("Identity queue item not found.", code="QUEUE_ITEM_NOT_FOUND", status_code=404)
    if item.status != "PENDING":
        raise AppError("Queue item has already been resolved.", code="ALREADY_RESOLVED", status_code=409)

    now = datetime.now(timezone.utc)

    if action == "LINK_EXISTING":
        if not target_player_id:
            raise AppError("target_player_id is required when linking to an existing player.", code="MISSING_TARGET_PLAYER", status_code=400)
        target = (
            await session.execute(select(Player).where(Player.id == target_player_id))
        ).scalar_one_or_none()
        if not target:
            raise AppError("Target canonical player not found.", code="PLAYER_NOT_FOUND", status_code=404)

        prov_id = item.provisional_player_id
        if prov_id and prov_id != target.id:
            # Reassign any foreign-key references from provisional player to verified target player.
            for model, col in (
                (Delivery, Delivery.batter_id),
                (Delivery, Delivery.non_striker_id),
                (Delivery, Delivery.bowler_id),
                (Delivery, Delivery.dismissed_player_id),
                (Dismissal, Dismissal.dismissed_player_id),
                (Dismissal, Dismissal.bowler_id),
                (Dismissal, Dismissal.fielder_id),
                (PlayerAppearance, PlayerAppearance.player_id),
                (Scorecard, Scorecard.player_id),
                (ScorecardEntry, ScorecardEntry.player_id),
                (PlayerMatchStats, PlayerMatchStats.player_id),
                (PlayerStatRecord, PlayerStatRecord.player_id),
                (AuctionCandidate, AuctionCandidate.player_id),
            ):
                await session.execute(
                    update(model).where(col == prov_id).values({col.key: target.id})
                )

            prov_player = (
                await session.execute(select(Player).where(Player.id == prov_id))
            ).scalar_one_or_none()
            if prov_player:
                await session.delete(prov_player)
                await session.flush()

        # Add verified alias
        existing_alias = (
            await session.execute(
                select(PlayerAlias).where(
                    PlayerAlias.player_id == target.id,
                    PlayerAlias.normalized_alias == item.normalized_name,
                )
            )
        ).scalar_one_or_none()
        if existing_alias:
            existing_alias.is_verified = True
        else:
            session.add(
                PlayerAlias(
                    player_id=target.id,
                    alias_name=item.raw_name,
                    normalized_alias=item.normalized_name,
                    alias_type="CONFIRMED_ALIAS",
                    data_source_id=item.data_source_id,
                    is_verified=True,
                )
            )

        if item.external_key:
            existing_ext = (
                await session.execute(
                    select(PlayerExternalId).where(
                        PlayerExternalId.data_source_id == item.data_source_id,
                        PlayerExternalId.external_id == item.external_key,
                    )
                )
            ).scalar_one_or_none()
            if existing_ext:
                existing_ext.player_id = target.id
                existing_ext.is_verified = True
            else:
                session.add(
                    PlayerExternalId(
                        player_id=target.id,
                        data_source_id=item.data_source_id,
                        external_id=item.external_key,
                        external_name=item.raw_name,
                        is_verified=True,
                    )
                )

        target.identity_status = "VERIFIED"
        item.status = "RESOLVED"
        item.resolved_player_id = target.id
        item.resolved_at = now

    elif action == "CREATE_NEW":
        if item.provisional_player_id:
            prov = (
                await session.execute(select(Player).where(Player.id == item.provisional_player_id))
            ).scalar_one_or_none()
            if prov:
                prov.identity_status = "VERIFIED"
                item.resolved_player_id = prov.id
        item.status = "CONFIRMED_DISTINCT"
        item.resolved_at = now
    else:
        raise AppError("Invalid resolution action. Use LINK_EXISTING or CREATE_NEW.", code="INVALID_ACTION", status_code=400)

    await session.commit()
    await session.refresh(item)
    return item
