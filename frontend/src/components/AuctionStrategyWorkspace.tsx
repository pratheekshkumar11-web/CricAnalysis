"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Building2, CheckCircle2, ShieldAlert, Upload } from "lucide-react";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusStates";
import {
  addToShortlist,
  approveShortlistItem,
  createOrganization,
  fetchAuctionDashboard,
  fetchFranchiseConfig,
  fetchGlobalPool,
  fetchOfficialPool,
  fetchOrganizations,
  fetchSeasonRules,
  fetchShortlist,
  removeShortlistItem,
  resolveCandidate,
  saveFranchiseConfig,
  uploadOfficialAuctionList,
  upsertSeasonRule,
} from "@/services/auctionService";
import type {
  AuctionCandidateItem,
  AuctionDashboardData,
  FranchiseConfigItem,
  GlobalPoolItem,
  OrganizationItem,
  SeasonRuleItem,
  ShortlistStrategyItem,
} from "@/types/auction";

type AuctionTab = "dashboard" | "pools" | "upload" | "requirements" | "strategy";
type PoolView = "official" | "global" | "shortlist";

export function AuctionStrategyWorkspace() {
  const [tab, setTab] = useState<AuctionTab>("dashboard");
  const [poolView, setPoolView] = useState<PoolView>("official");
  const [competition, setCompetition] = useState("IPL");
  const [season, setSeason] = useState("2025");

  const [orgs, setOrgs] = useState<OrganizationItem[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [newOrgName, setNewOrgName] = useState("");

  const [dashboard, setDashboard] = useState<AuctionDashboardData | null>(null);
  const [officialPool, setOfficialPool] = useState<AuctionCandidateItem[]>([]);
  const [globalPool, setGlobalPool] = useState<GlobalPoolItem[]>([]);
  const [shortlist, setShortlist] = useState<ShortlistStrategyItem[]>([]);
  const [rules, setRules] = useState<SeasonRuleItem[]>([]);

  const [cfgForm, setCfgForm] = useState<FranchiseConfigItem>({
    competition_name: "IPL",
    season_label: "2025",
    currency: "INR_LAKHS",
    total_purse_remaining: 5000,
    current_squad_size: 16,
    current_overseas_count: 5,
    max_squad_size: 25,
    min_squad_size: 18,
    max_overseas: 8,
    players_needed_total: 5,
    required_roles: { Finisher: 2, "Pace Bowler": 2 },
    priority_positions: ["Finisher", "Death Bowler"],
    backup_requirements: { Wicketkeeper: 1 },
    custom_restrictions: {},
  });

  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadSource, setUploadSource] = useState("Official Auction Register");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadOrgs = useCallback(async () => {
    try {
      const [orgList, ruleList] = await Promise.all([fetchOrganizations(), fetchSeasonRules()]);
      setOrgs(orgList);
      setRules(ruleList);
      if (orgList.length > 0 && !selectedOrgId) {
        setSelectedOrgId(orgList[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load franchise workspaces.");
    } finally {
      setLoading(false);
    }
  }, [selectedOrgId]);

  useEffect(() => {
    void loadOrgs();
  }, [loadOrgs]);

  const loadWorkspaceData = useCallback(async () => {
    if (!selectedOrgId) return;
    setError(null);
    try {
      const [d, off, glob, sl, cfg] = await Promise.all([
        fetchAuctionDashboard(selectedOrgId, competition, season),
        fetchOfficialPool(competition, season),
        fetchGlobalPool(competition, season),
        fetchShortlist(selectedOrgId, competition, season),
        fetchFranchiseConfig(selectedOrgId, competition, season),
      ]);
      setDashboard(d);
      setOfficialPool(off);
      setGlobalPool(glob);
      setShortlist(sl);
      if (cfg) {
        setCfgForm(cfg);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load auction workspace data.");
    }
  }, [selectedOrgId, competition, season]);

  useEffect(() => {
    if (selectedOrgId) {
      void loadWorkspaceData();
    }
  }, [selectedOrgId, competition, season, loadWorkspaceData]);

  const handleCreateOrg = async () => {
    if (!newOrgName.trim()) return;
    setError(null);
    try {
      const created = await createOrganization(newOrgName.trim());
      setOrgs((prev) => [...prev, created]);
      setSelectedOrgId(created.id);
      setNewOrgName("");
      setNotice(`Created private franchise workspace "${created.name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create franchise workspace.");
    }
  };

  const handleUploadList = async () => {
    if (!uploadFile) return;
    setError(null);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("file", uploadFile);
      fd.append("source_name", uploadSource);
      fd.append("competition_name", competition);
      fd.append("season_label", season);
      const res = await uploadOfficialAuctionList(fd);
      setNotice(
        `Auction list processed: ${res.inserted} inserted, ${res.ambiguous_review} flagged for manual review, ${res.unmatched} unmatched.`
      );
      setUploadFile(null);
      await loadWorkspaceData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Auction upload failed.");
    }
  };

  const roleChartData = dashboard
    ? Object.entries(dashboard.role_distribution).map(([role, count]) => ({ role, count }))
    : [];

  return (
    <div className="space-y-5">
      {/* Header + Franchise Tenant Selector */}
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--border-subtle)] pb-4 lg:flex-row lg:items-center">
        <div>
          <span className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-cyan)]">
            Phase 7 — Auction Intelligence &amp; Decision Support
          </span>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-[var(--text-primary)]">
            Auction Strategy
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Strict separation of Player Quality, Franchise Suitability, and Estimated Market Value. Never places automated bids.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            aria-label="Competition name"
            value={competition}
            onChange={(e) => setCompetition(e.target.value)}
            className="w-28 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
            placeholder="Competition"
          />
          <input
            aria-label="Season label"
            value={season}
            onChange={(e) => setSeason(e.target.value)}
            className="w-20 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
            placeholder="Season"
          />
          <select
            aria-label="Select franchise tenant"
            value={selectedOrgId}
            onChange={(e) => setSelectedOrgId(e.target.value)}
            className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 text-xs"
          >
            {orgs.length === 0 && <option value="">No franchise yet</option>}
            {orgs.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Create Franchise Tenant Quick Bar */}
      {orgs.length === 0 && !loading && (
        <section className="rounded-lg border border-cyan-500/40 bg-cyan-500/10 p-4 text-xs">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-[var(--accent-cyan)]" />
              <span>Create your first private franchise workspace to manage shortlists &amp; budget constraints:</span>
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="e.g. Royal Challengers Workspace"
                value={newOrgName}
                onChange={(e) => setNewOrgName(e.target.value)}
                className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-1.5 text-xs"
              />
              <button
                type="button"
                onClick={() => void handleCreateOrg()}
                className="rounded bg-cyan-600 px-3 py-1.5 font-medium text-white hover:bg-cyan-500"
              >
                Create Workspace
              </button>
            </div>
          </div>
        </section>
      )}

      {notice && (
        <div className="rounded-md border border-lime-500/35 bg-lime-500/10 px-4 py-2.5 text-xs text-[var(--text-primary)]">
          {notice}
        </div>
      )}
      {loading && <LoadingState label="Loading auction strategy workspace..." />}
      {error && <ErrorState message={error} onRetry={() => void loadOrgs()} />}

      {/* Tab Navigation */}
      <div role="tablist" className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] pb-2">
        {(
          [
            ["dashboard", "Dashboard"],
            ["pools", "Three Player Pools"],
            ["upload", "Upload & Season Rules"],
            ["requirements", "Franchise Requirements"],
            ["strategy", "Bid Strategy"],
          ] as const
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={tab === k}
            onClick={() => setTab(k)}
            className={`rounded-md px-3 py-1.5 text-xs font-medium ${
              tab === k
                ? "bg-cyan-500/20 text-[var(--accent-cyan)] ring-1 ring-cyan-400/50"
                : "text-[var(--text-secondary)] hover:bg-[var(--bg-surface)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Mandatory human-in-the-loop disclaimer */}
      <div className="flex items-center gap-2 rounded-md border border-amber-500/35 bg-amber-500/10 px-3 py-2 text-[11px] text-[var(--text-primary)]">
        <ShieldAlert className="h-4 w-4 shrink-0 text-amber-300" />
        <span>
          Decision support only: automated bidding is permanently disabled. Estimated valuations are speculative ranges—not official market prices—and human approval is mandatory.
        </span>
      </div>

      {/* TAB 1: DASHBOARD */}
      {tab === "dashboard" && (
        <div className="space-y-5">
          {!selectedOrgId ? (
            <EmptyState
              title="Select or Create a Franchise Workspace"
              description="Private shortlists, budget tracking, and tenant-scoped auction dashboards require an active franchise workspace."
            />
          ) : (
            <>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                  <div className="text-[11px] uppercase text-[var(--text-muted)]">Auction List Status</div>
                  <div className="mt-1 font-mono text-base font-semibold text-[var(--accent-cyan)]">
                    {dashboard?.auction_list_status ?? "NO_LIST_UPLOADED"}
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    Registered: {dashboard?.total_registered_candidates ?? 0}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                  <div className="text-[11px] uppercase text-[var(--text-muted)]">Profiles Analysed / High-Conf</div>
                  <div className="mt-1 font-mono text-base font-semibold">
                    {dashboard?.profiles_analysed ?? 0} / {dashboard?.high_confidence_profiles ?? 0}
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    Review queue: {(dashboard?.ambiguous_candidates ?? 0) + (dashboard?.unmatched_candidates ?? 0)}
                  </div>
                </div>
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                  <div className="text-[11px] uppercase text-[var(--text-muted)]">Shortlisted / Backups</div>
                  <div className="mt-1 font-mono text-base font-semibold text-lime-400">
                    {dashboard?.shortlisted_candidates ?? 0} / {dashboard?.backup_candidates ?? 0}
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)]">Private to this franchise</div>
                </div>
                <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
                  <div className="text-[11px] uppercase text-[var(--text-muted)]">Budget / Overseas Slots</div>
                  <div className="mt-1 font-mono text-base font-semibold">
                    {dashboard?.budget_remaining !== null && dashboard?.budget_remaining !== undefined
                      ? `${dashboard.budget_remaining} ${dashboard.currency}`
                      : "Unconfigured"}
                  </div>
                  <div className="text-[11px] text-[var(--text-muted)]">
                    Overseas left: {dashboard?.overseas_slots_remaining ?? "—"} / {dashboard?.max_overseas ?? "—"}
                  </div>
                </div>
              </div>

              {roleChartData.length > 0 && (
                <section className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
                  <h2 className="mb-3 text-sm font-semibold text-[var(--text-primary)]">
                    Official Pool Role Distribution
                  </h2>
                  <div className="h-56 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={roleChartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#22304a" />
                        <XAxis dataKey="role" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                        <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                        <Tooltip />
                        <Bar dataKey="count" fill="#22d3ee" radius={[3, 3, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </section>
              )}
            </>
          )}
        </div>
      )}

      {/* TAB 2: THREE PLAYER POOLS */}
      {tab === "pools" && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["official", `Official Auction Pool (${officialPool.length})`],
                ["global", `Global Scouting Pool (${globalPool.length})`],
                ["shortlist", `Franchise Shortlist (${shortlist.length})`],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                onClick={() => setPoolView(k)}
                className={`rounded border px-3 py-1.5 text-xs ${
                  poolView === k
                    ? "border-cyan-400 bg-cyan-500/15 font-medium text-[var(--text-primary)]"
                    : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {poolView === "official" && (
            <section className="overflow-x-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              {officialPool.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">
                  No official auction candidates uploaded for {competition} {season} yet.
                </p>
              ) : (
                <table className="w-full min-w-[780px] text-left text-xs">
                  <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                    <tr>
                      <th className="py-2 pr-3">Player</th>
                      <th className="py-2 pr-3">Role / Category</th>
                      <th className="py-2 pr-3">Base Price</th>
                      <th className="py-2 pr-3">Match Status</th>
                      <th className="py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[var(--border-subtle)]">
                    {officialPool.map((c) => (
                      <tr key={c.id}>
                        <td className="py-2 pr-3">
                          <div className="font-medium">{c.player_name}</div>
                          <div className="text-[11px] text-[var(--text-muted)]">
                            {c.country || "—"} {c.is_overseas ? "· OVERSEAS" : "· DOMESTIC"}
                          </div>
                        </td>
                        <td className="py-2 pr-3">
                          {c.registered_role || "—"} {c.player_category ? `(${c.player_category})` : ""}
                        </td>
                        <td className="py-2 pr-3 font-mono">
                          {c.base_price !== null ? `${c.base_price} ${c.currency}` : "—"}
                        </td>
                        <td className="py-2 pr-3 font-mono text-[10px]">{c.match_status}</td>
                        <td className="flex flex-wrap gap-1.5 py-2">
                          {!c.player_id && (
                            <button
                              type="button"
                              onClick={async () => {
                                await resolveCandidate(c.id, "CREATE_PLAYER");
                                await loadWorkspaceData();
                              }}
                              className="rounded bg-amber-600/80 px-2 py-0.5 text-[10px] text-white"
                            >
                              Create Global Player
                            </button>
                          )}
                          {c.player_id && selectedOrgId && (
                            <button
                              type="button"
                              onClick={async () => {
                                await addToShortlist(selectedOrgId, {
                                  player_id: c.player_id!,
                                  competition_name: competition,
                                  season_label: season,
                                  target_role: c.registered_role || undefined,
                                });
                                setNotice(`Added ${c.player_name} to private franchise shortlist.`);
                                await loadWorkspaceData();
                              }}
                              className="rounded bg-cyan-600/80 px-2 py-0.5 text-[10px] text-white"
                            >
                              + Shortlist
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          )}

          {poolView === "global" && (
            <section className="overflow-x-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              <table className="w-full min-w-[680px] text-left text-xs">
                <thead className="border-b border-[var(--border-subtle)] text-[var(--text-muted)]">
                  <tr>
                    <th className="py-2 pr-3">Canonical Name</th>
                    <th className="py-2 pr-3">Country / Role</th>
                    <th className="py-2 pr-3">Auction Availability</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {globalPool.map((p) => (
                    <tr key={p.player_id}>
                      <td className="py-2 pr-3 font-medium">{p.canonical_name}</td>
                      <td className="py-2 pr-3 text-[var(--text-secondary)]">
                        {p.country || "—"} · {p.primary_role || "—"}
                      </td>
                      <td className="py-2 pr-3">
                        <span
                          className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                            p.in_official_auction_pool
                              ? "bg-lime-500/15 text-lime-400"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {p.in_official_auction_pool ? "OFFICIAL AUCTION POOL" : "NOT IN AUCTION"}
                        </span>
                      </td>
                      <td className="py-2">
                        {selectedOrgId && (
                          <button
                            type="button"
                            onClick={async () => {
                              await addToShortlist(selectedOrgId, {
                                player_id: p.player_id,
                                competition_name: competition,
                                season_label: season,
                                target_role: p.primary_role || undefined,
                                priority_tier: "WATCH",
                              });
                              await loadWorkspaceData();
                            }}
                            className="rounded border border-[var(--border-subtle)] px-2 py-0.5 text-[10px]"
                          >
                            + Watch
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}

          {poolView === "shortlist" && (
            <section className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              {shortlist.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">No players shortlisted yet for this franchise.</p>
              ) : (
                shortlist.map((s) => (
                  <div
                    key={s.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3 text-xs"
                  >
                    <div>
                      <div className="font-semibold">{s.canonical_name}</div>
                      <div className="text-[11px] text-[var(--text-muted)]">
                        {s.target_role || "General"} · Priority: {s.priority_tier} ·{" "}
                        {s.in_official_pool ? "In Official Pool" : "NOT in Official Pool"}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        await removeShortlistItem(selectedOrgId, s.id);
                        await loadWorkspaceData();
                      }}
                      className="text-[11px] text-rose-400 hover:underline"
                    >
                      Remove
                    </button>
                  </div>
                ))
              )}
            </section>
          )}
        </div>
      )}

      {/* TAB 3: UPLOAD & SEASON RULES */}
      {tab === "upload" && (
        <div className="grid gap-5 lg:grid-cols-2">
          <section className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 text-xs">
            <div className="flex items-center gap-2 font-semibold">
              <Upload className="h-4 w-4 text-[var(--accent-cyan)]" />
              <span>Upload Official Auction List (CSV / XLSX / JSON)</span>
            </div>
            <input
              type="text"
              value={uploadSource}
              onChange={(e) => setUploadSource(e.target.value)}
              className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2"
              placeholder="Source name & provenance"
            />
            <input
              type="file"
              accept=".csv,.xlsx,.json"
              onChange={(e) => setUploadFile(e.target.files?.[0] ?? null)}
              className="block w-full text-xs"
            />
            <button
              type="button"
              disabled={!uploadFile}
              onClick={() => void handleUploadList()}
              className="rounded bg-cyan-600 px-3.5 py-2 font-medium text-white hover:bg-cyan-500 disabled:opacity-50"
            >
              Validate &amp; Import Auction List
            </button>
          </section>

          <section className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 text-xs">
            <h3 className="font-semibold">Configured Season Rules ({rules.length})</h3>
            {rules.map((r) => (
              <div
                key={r.id}
                className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-3 py-2 font-mono text-[11px]"
              >
                <span>
                  {r.competition_name} {r.season_label}
                </span>
                <span>
                  Squad {r.min_squad_size}–{r.max_squad_size} · OS max {r.max_overseas}
                </span>
              </div>
            ))}
            <button
              type="button"
              onClick={async () => {
                await upsertSeasonRule({
                  competition_name: competition,
                  season_label: season,
                  currency: "INR_LAKHS",
                  default_purse: 12000,
                  min_squad_size: 18,
                  max_squad_size: 25,
                  max_overseas: 8,
                  min_bid_increment: 5,
                  notes: "Editable season template",
                });
                const updated = await fetchSeasonRules();
                setRules(updated);
                setNotice(`Saved season rule template for ${competition} ${season}.`);
              }}
              className="rounded border border-[var(--border-subtle)] px-3 py-1.5"
            >
              Save Default Rule Template ({competition} {season})
            </button>
          </section>
        </div>
      )}

      {/* TAB 4: FRANCHISE REQUIREMENTS */}
      {tab === "requirements" && selectedOrgId && (
        <section className="space-y-4 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 text-xs">
          <h3 className="text-sm font-semibold">Tenant-Private Franchise Requirements</h3>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <label className="space-y-1">
              <span className="text-[var(--text-muted)]">Purse Remaining ({cfgForm.currency})</span>
              <input
                type="number"
                value={cfgForm.total_purse_remaining}
                onChange={(e) =>
                  setCfgForm((prev) => ({ ...prev, total_purse_remaining: Number(e.target.value) }))
                }
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-1.5 font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--text-muted)]">Players Needed Total</span>
              <input
                type="number"
                value={cfgForm.players_needed_total}
                onChange={(e) =>
                  setCfgForm((prev) => ({ ...prev, players_needed_total: Number(e.target.value) }))
                }
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-1.5 font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--text-muted)]">Current Overseas Used</span>
              <input
                type="number"
                value={cfgForm.current_overseas_count}
                onChange={(e) =>
                  setCfgForm((prev) => ({ ...prev, current_overseas_count: Number(e.target.value) }))
                }
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-1.5 font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[var(--text-muted)]">Max Overseas Allowed</span>
              <input
                type="number"
                value={cfgForm.max_overseas}
                onChange={(e) =>
                  setCfgForm((prev) => ({ ...prev, max_overseas: Number(e.target.value) }))
                }
                className="w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] px-2.5 py-1.5 font-mono"
              />
            </label>
          </div>
          <button
            type="button"
            onClick={async () => {
              const saved = await saveFranchiseConfig(selectedOrgId, {
                ...cfgForm,
                competition_name: competition,
                season_label: season,
              });
              setCfgForm(saved);
              setNotice("Saved private franchise requirements.");
              await loadWorkspaceData();
            }}
            className="rounded bg-cyan-600 px-4 py-2 font-medium text-white hover:bg-cyan-500"
          >
            Save Requirements
          </button>
        </section>
      )}

      {/* TAB 5: BID STRATEGY (3 SEPARATE SCORES + HUMAN APPROVAL) */}
      {tab === "strategy" && (
        <section className="space-y-4">
          {shortlist.length === 0 ? (
            <EmptyState
              title="No Shortlisted Candidates"
              description="Add players from the Official Auction Pool or Global Scouting Pool to generate explainable suitability, speculative valuation ranges, and stop-bid guidance."
            />
          ) : (
            shortlist.map((item) => (
              <div
                key={item.id}
                className="space-y-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold">{item.canonical_name}</h3>
                    <p className="text-[var(--text-muted)]">
                      {item.target_role || "General"} · {item.bid_strategy.role_importance} ·{" "}
                      {item.suitability.t20_evidence_source}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 font-mono text-[10px]">
                    <span className="rounded bg-cyan-500/20 px-2 py-0.5 text-[var(--accent-cyan)]">
                      {item.bid_strategy.recommended_priority}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300">
                      Human Review: {item.human_approval_status}
                    </span>
                  </div>
                </div>

                {/* THREE STRICTLY SEPARATE SCORES */}
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
                    <div className="text-[10px] uppercase text-[var(--text-muted)]">1. Player Quality Score</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-[var(--accent-cyan)]">
                      {item.player_quality_score.toFixed(1)} / 100
                    </div>
                    <div className="text-[10px] text-[var(--text-muted)]">{item.player_quality_source}</div>
                  </div>
                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
                    <div className="text-[10px] uppercase text-[var(--text-muted)]">2. Franchise Suitability</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-lime-400">
                      {item.suitability.suitability_score.toFixed(1)} / 100
                    </div>
                    <div className="text-[10px] text-[var(--text-muted)]">{item.suitability.role_note}</div>
                  </div>
                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-surface-elevated)] p-3">
                    <div className="text-[10px] uppercase text-[var(--text-muted)]">
                      3. Est. Value Range (Speculative)
                    </div>
                    <div className="mt-1 font-mono text-base font-semibold text-amber-300">
                      {item.valuation.low_estimate}–{item.valuation.high_estimate} {item.valuation.currency}
                    </div>
                    <div className="text-[10px] text-[var(--text-muted)]">
                      Uncertainty: {item.valuation.uncertainty_level} · Max Bid: {item.bid_strategy.proposed_max_bid} ({item.bid_strategy.budget_impact_pct}% purse)
                    </div>
                  </div>
                </div>

                <p className="text-[var(--text-secondary)]">
                  <strong>Stop-Bid Rule:</strong> {item.bid_strategy.stop_bid_condition}
                </p>
                <p className="text-[11px] text-[var(--text-muted)]">{item.valuation.disclaimer}</p>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={async () => {
                      await approveShortlistItem(selectedOrgId, item.id, "APPROVED", "Decision Maker");
                      await loadWorkspaceData();
                    }}
                    className="inline-flex items-center gap-1 rounded bg-lime-600/85 px-3 py-1 font-medium text-white hover:bg-lime-500"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    <span>Approve Bid Plan</span>
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await approveShortlistItem(selectedOrgId, item.id, "DEFERRED", "Decision Maker");
                      await loadWorkspaceData();
                    }}
                    className="rounded border border-[var(--border-subtle)] px-3 py-1"
                  >
                    Defer
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await approveShortlistItem(selectedOrgId, item.id, "PASSED", "Decision Maker");
                      await loadWorkspaceData();
                    }}
                    className="rounded bg-rose-600/80 px-3 py-1 text-white"
                  >
                    Pass
                  </button>
                </div>
              </div>
            ))
          )}
        </section>
      )}
    </div>
  );
}
