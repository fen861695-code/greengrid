// Electricity market API helper (plain fetch, not in OpenAPI schema yet)

export interface AutoStage {
  key: string
  label: string
  status: 'ok' | 'warn' | 'skipped' | 'fail' | 'error'
  metrics: Record<string, unknown>
  detail?: string
}
export interface AutoAction {
  rule: string
  title: string
  basis: string[]
  instruction: string
  [k: string]: unknown
}
export interface AutoRun {
  run_id: string
  started_at: string
  price_source?: string
  price_source_zh?: string
  stages: AutoStage[]
  actions: AutoAction[]
  kpis: Record<string, number | string>
  policy_basis: { key: string; name: string; point: string }[]
  periods?: Record<string, unknown>[]
  pushed?: { mode: string; message_id: string | null } | null
}

export interface MengxiDoc {
  document_id: string
  channel_id: string
  channel_name?: string
  title: string
  create_time?: string | null
  attachments: { path: string; name: string }[]
  has_spreadsheet: boolean
}

export interface SpotFile {
  filename: string
  size_kb: number
  mtime?: string
  ok: boolean
  province?: string | null
  date?: string | null
  points?: number
  granularity?: string
  min?: number
  max?: number
  avg?: number
  error?: string
}

const BASE = '/api/v1/electricity'

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(`Electricity API error: ${res.status}`)
  return res.json()
}

async function post<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) throw new Error(`Electricity API error: ${res.status}`)
  return res.json()
}

export function templateUrl(domain: string) {
  return `${BASE}/import/template/${domain}`
}

export type MarketOverview = {
  overview: {
    date: string; province: string
    day_ahead_avg: number; day_ahead_change: number
    peak_price: number; valley_price: number; spread: number
    green_cert_price: number; green_cert_change: number; green_premium: number
    long_term_price: number; annual_contract_price: number
  }
  provinces: Array<{ name: string; da_max: number; da_min: number; rt_max: number; rt_min: number; avg: number }>
  policies: Array<{ tag: string; tag_color: string; title: string; desc: string; date: string }>
}

export type PriceData = {
  daily: { hours: string[]; price: number[]; contract_price: number; price_cap: number; price_floor: number }
  weekly: { dates: string[]; avg_price: number[]; peak_price: number[]; valley_price: number[] }
  province_compare: { provinces: string[]; peak: number[]; flat: number[]; valley: number[] }
  stats: { avg: number; max: number; max_time: string; min: number; min_time: string; spread: number; spread_rate: number; negative_prob: number; contract_vs_spot: number }
}

export type LoadData = {
  structure: Array<{ name: string; value: number; color: string; desc: string }>
  curves: { hours: string[]; original: number[]; optimized: number[]; price: number[] }
  capacity: { max_reduction: number; reduction_duration: string; response_speed: string; fill_increase: number; flexible_ratio: number }
  schedule: Array<{ period: string; type: string; price: string; action: string; color: string }>
}

export type StrategyData = {
  mix: Array<{ name: string; value: number; price: number; color: string; desc: string }>
  bidding: { hours: string[]; rigid: number[]; flexible: number[]; price: number[] }
  revenue: { arbitrage_daily: number; arbitrage_desc: string; dr_monthly: number; dr_desc: string; green_cost_monthly: number; green_desc: string; total_cost_per_kwh: number; baseline_cost_per_kwh: number; saving_rate: number; monthly_saving: number }
}

export type ContractsData = {
  contracts: Array<{ name: string; volume: number; price: number; progress: number; type: string; status: string }>
  progress: { signed: number; target: number; policy_floor: number }
  trend: { months: string[]; signed: number[]; target: number[] }
}

export type GreenData = {
  compliance: { target: number; current: number; gap: number; days_remaining: number; status: string; annual_consumption: number; green_volume: number; target_volume: number }
  channels: Array<{ name: string; energy_price: number | null; premium: number; cert: string; advantage: string; scenario: string; color: string }>
  holdings: { months: string[]; signed: number[]; target: number[] }
  advice: Array<{ priority: string; text: string }>
}

export type DRData = {
  capability: { capacity: number; speed: string; duration: string; markets: string[]; flexible_load: string }
  provinces: Array<{ province: string; peak_comp: number; valley_comp: number | null; speed: string; status: string }>
  history: Array<{ date: string; type: string; period: string; capacity: number; price: number; revenue: number }>
}

export type SettlementData = {
  summary: { total_cost: number; total_volume: number; cost_per_kwh: number; last_month_cost: number; change: number }
  composition: Array<{ name: string; value: number; color: string }>
  daily: { dates: string[]; cost: number[]; spot_price: number[] }
  detail: Array<{ date: string; volume: number; lt_cost: number; spot_cost: number; dev_cost: number; total: number; unit_cost: number }>
  deviation: { volume: number; cost: number; rate: number; threshold: number; max_daily_rate: number; max_daily_date: string; reason: string; suggestion: string }
  pnl: Array<{ name: string; value: number; positive: boolean; desc: string }>
  net_benefit: number
}

export type WorkbenchData = {
  tasks: Array<{ id: string; title: string; deadline: string; status: string; priority: string; category: string; description: string; assignee: string; progress: number }>
  market_status: { date: string; day_ahead_published: boolean; day_ahead_publish_time: string; realtime_running: boolean; current_hour: number; current_price: number; current_load: number; renewable_share: number }
  alerts: Array<{ level: string; title: string; message: string; time: string }>
  deviation: { declared: number; actual: number; rate: number; threshold: number; period: string; status: string }
  summary: { today_cost: number; today_volume: number; today_unit_cost: number; month_cost: number; month_saving: number; green_ratio: number; dr_revenue_month: number }
  declaration_status: { date: string; volume: number; avg_price: number; estimated_cost: number; estimated_saving: number; status: string; approver: string }
  daily_report: { date: string; day_ahead_avg: number; peak_price: number; valley_price: number; total_volume: number; total_cost: number; unit_cost: number; arbitrage_gain: number; deviation_cost: number; dr_revenue: number; net_benefit: number; green_ratio: number; summary: string }
  logs: Array<{ time: string; operator: string; action: string; detail: string; type: string }>
}


export type DataSourceStatus = {
  overall: 'live' | 'simulated'
  live_count: number
  simulated_count: number
  domains: Array<{
    key: string; label: string; mode: 'live' | 'simulated'
    rows: number; updated_at: string | null; source_file: string | null
    note: string | null; source: 'enterprise' | 'public' | null
  }>
  domain_specs: Array<{ key: string; label: string; description: string; required_columns: string[] }>
}

export type ImportOutcome = {
  domain: string; accepted: number; skipped: number; ok: boolean
  errors: string[]; warnings: string[]; mapped_columns: Record<string, string>
  status: DataSourceStatus
}

export type OptimizeResult = {
  source: 'live' | 'simulated'
  period_count: number; period_minutes: number
  metrics: {
    baseline_cost_yuan: number; optimized_cost_yuan: number
    savings_yuan: number; savings_pct: number
    peak_before_mw: number; peak_after_mw: number; peak_shaving_mw: number
    shifted_energy_mwh: number; green_share_before_pct: number; green_share_after_pct: number
  }
  periods: Array<{
    period: number; label: string; price: number; green_ratio: number
    rigid_mw: number; baseline_flex_mw: number; optimized_flex_mw: number
    baseline_total_mw: number; optimized_total_mw: number
  }>
}

export type WorkloadFlex = {
  source: 'live' | 'simulated'
  task_count: number; total_mw: number; flexible_mw: number; rigid_mw: number; flexible_pct: number
  breakdown: Array<{ flex_class: string; label_zh: string; task_count: number; power_mw: number }>
  per_task: Array<{ task_id: string; flex_class: string; label_zh: string; power_mw: number; reason: string }>
  assumption: string
}

export type TariffOption = {
  key: string; label: string; two_part: boolean
  flat_yuan_kwh: number; peak_april_yuan_kwh: number; valley_april_yuan_kwh: number
  demand_price_yuan_kw_month: number | null
  capacity_price_yuan_kva_month: number | null
}

export type TariffOptions = {
  region: string; default_voltage: string
  options: TariffOption[]; season_rule: string
}

export type TariffCurve = {
  region: string; source: string; season: string
  voltage_key: string; voltage_label: string; points: number
  labels: string[]; levels: string[]; level_labels_zh: string[]
  price_yuan_kwh: number[]; price_yuan_mwh: number[]
  level_slot_counts: Record<string, number>
  april_table_crosscheck_ok: boolean; capacity_note: string; assumption: string
}

export type PublicManifest = {
  weather_archive_available: boolean; weather_date_range: string[]
  weather_forecast_available: boolean
  workloads: Record<string, { label: string; available: boolean; days: number }>
  de_price_available: boolean; de_price_days: number
  shandong_spot_available: boolean; shandong_spot_dates: string[]
  shandong_spot_province: string; note: string
}

export type ShandongSpotMeta = {
  available: boolean; province: string; market: string; unit: string
  granularity: string; date_range: string[]; day_count: number; source_note: string
}

export type ShandongSpotDay = {
  province: string; date: string; hours: string[]
  price_yuan_mwh: number[]; price_yuan_kwh: number[]
  rt_price_yuan_mwh_hourly: (number | null)[]
  daily_avg_yuan_mwh: number
  peak_hour: number; peak_price_yuan_mwh: number
  trough_hour: number; trough_price_yuan_mwh: number
  negative_hours: number[]; unit: string; data_lineage: string
}

export type GreenCurve = {
  date: string; site: string; hours: string[]
  ghi_w_m2: number[]; wind_speed_100m: number[]
  pv_mw: number[]; wind_mw: number[]; renewable_mw: number[]
  green_ratio: number[]; avg_green_share_pct: number
  params: { pv_mw: number; wind_mw: number; local_load_mw: number }
  assumptions: string
}

export type PublicWorkloadDay = {
  source_key: string; source_label: string; day_index: number; total_days: number
  cluster_it_mw: number; hours: string[]; cpu_load_factor: number[]; total_mw: number[]
  assumptions: string
}

export type ForecastBacktest = {
  mae: number; nmae_pct: number; eval_points: number
  mae_by_model: Record<string, number>; interval: string
}

export type JointForecast = {
  date: string; hours: string[]
  load_forecast_mw: number[]; load_p10_mw: number[]; load_p90_mw: number[]
  load_realized_mw: number[] | null; load_day_oos_mae_mw: number | null
  green_forecast: number[]; green_p10: number[] | null; green_p90: number[] | null
  green_realized: number[] | null; green_day_oos_mae: number | null
  load_model: string; green_mode: string; green_model: string
  load_backtest: ForecastBacktest; green_backtest: ForecastBacktest | null
  data_lineage: string
}

export interface CapabilityBlock {
  resource: string
  capacity_mw: number
  direction: string
  response_class: string
  response_label: string
  ramp_pct_per_min: number
  max_continuous_hours: number | string
  resume_hours: number
  daily_calls_limit: number
  sla_risk: string
  control_need: string
  basis: 'data' | 'assumption'
  basis_note: string
}

export interface AccessCheck {
  key: string
  scene: string
  metric: string
  threshold: string
  actual: string
  passed: boolean
  source: string
  hint: string
}

export interface CapabilityProfile {
  site_overview: {
    total_load_mw: number
    it_mw: number
    security_load_mw: number
    adjustable_mw: number
    adjustable_depth_pct: number
    equivalent_daily_hours: number
  }
  resource_blocks: CapabilityBlock[]
  excluded_resources: { resource: string; capacity_mw: number; decision: string; reason: string }[]
  access_checklist: AccessCheck[]
  bid_suggestion: {
    bid_capacity_mw: number
    fast_response_mw: number
    bid_duration_hours: number
    price_band_note: string
    timeline: string[]
    baseline_method: string
    target_deviation_pct: number
    target_deviation_note: string
  }
  sla_safeguards: string[]
  response_class_legend: Record<string, string>
  assumptions: string[]
  overridden_params: string[]
  data_lineage: string
  policy_refs: string[]
  workload_rows: number
}

export interface AccessRules {
  rules: {
    key: string; scene: string; metric: string; threshold: string
    limit_value: number; unit: string; source: string
  }[]
  response_class_legend: Record<string, { range_min: [number, number | null]; label_zh: string }>
  note: string
}

export interface SafetyCheck {
  key: string
  category: string
  category_zh: string
  name_zh: string
  severity: 'hard' | 'soft'
  level: 'pass' | 'warn' | 'block'
  limit: string
  actual: string
  source: string
  advice: string
  violations?: { period: number; [k: string]: number }[]
  deviation_pct?: number
}

export interface SafetyReview {
  verdict: 'pass' | 'warn' | 'block'
  verdict_zh: string
  counts: { pass: number; warn: number; block: number; total: number }
  by_category: Record<string, { pass: number; warn: number; block: number }>
  checks: SafetyCheck[]
  feishu_alert: {
    level: 'info' | 'warning' | 'urgent'
    needs_approval: boolean
    title: string
    text: string
    suggested_agents: string[]
    approval_note: string
  }
  rules_version: string
  policy_refs: string[]
}

export interface SafetyRules {
  rules: {
    key: string
    category: string
    category_zh: string
    name_zh: string
    severity: 'hard' | 'soft'
    threshold_desc: string
    source: string
  }[]
  envelopes: Record<string, number | [number, number]>
  policy_refs: string[]
}

export type StoragePlan = {
  points: number
  labels: string[]
  price_yuan_kwh: number[]
  tou_levels: string[] | null
  load_mw: number[]
  charge_mw: number[]
  discharge_mw: number[]
  soc_pct: number[]
  grid_load_mw: number[]
  config: {
    power_mw: number
    capacity_mwh: number
    soc_init_pct: number
    rte: number
    soc_band_used_pct: number[]
    demand_cap_mw: number | null
    demand_charge_yuan_per_kw_month: number | null
  }
  economics: {
    baseline_energy_cost_yuan: number
    storage_energy_cost_yuan: number
    arbitrage_saving_yuan_day: number
    baseline_peak_mw: number
    storage_peak_mw: number
    peak_drop_mw: number
    demand_charge_saving_yuan_month: number | null
    demand_charge_saving_yuan_day: number | null
    mean_price_yuan_kwh: number
  }
  throughput: {
    charge_mwh: number
    discharge_mwh: number
    equivalent_cycles_day: number
    realized_rte: number | null
    closed_cycle_balanced: boolean
    initial_storage_draw_mwh: number
    init_soc_pct: number
    final_soc_pct: number
  }
  charge_slots: string[]
  discharge_slots: string[]
  safety_self_check: Record<string, number | boolean>
  policy_refs: string[]
  assumptions: string
  data_lineage: string
  load_lineage?: string
}

export type StorageDefaults = {
  soc_hard_band_pct: number[]
  soc_economic_band_pct: number[]
  default_rte: number
  power_mw: number
  capacity_mwh: number
  soc_init_pct: number
  use_economic_band: boolean
  demand_cap_mw: number | null
  demand_charge_yuan_per_kw_month: number | null
  tou_charge_levels: string[]
  tou_discharge_levels: string[]
  note: string
}

export type SglsBalance = {
  load_mw: number[]
  renewable_mw: number[]
  direct_green_mw: number[]
  charge_mw: number[]
  discharge_mw: number[]
  grid_import_mw: number[]
  surplus_mw: number[]
  soc_pct: number[]
  energy_mwh: {
    load: number; renewable_generated: number; direct_green: number
    to_storage: number; from_storage: number; grid_import: number; export_or_curtail: number
  }
  grid_import_peak_mw: number
  renewable_self_consumption_pct: number
  green_share_of_load_pct: number
  curtailment_pct: number
  storage_cycles: number
  allow_export: boolean
  grid_co2_kg: number | null
  conservation_check: {
    load_balance_residual_mwh: number
    renewable_balance_residual_mwh: number
    balanced: boolean
  }
}

export type SglsScenario = {
  key: 'grid_only' | 'self_consume' | 'export_allowed'
  label: string
  grid_import_mwh: number
  grid_import_peak_mw: number
  green_share_of_load_pct: number
  renewable_self_consumption_pct: number
  export_or_curtail_mwh: number
  curtailment_pct: number
  grid_co2_kg: number | null
}

export type SglsResult = {
  renewable_meta: Record<string, unknown> | null
  selected_allow_export: boolean
  balance: SglsBalance
  scenarios: SglsScenario[]
  scenario_note: string
}

export type DrCase = {
  invitation: Record<string, number | boolean>
  capability_evaluation: {
    decision: 'accept' | 'partial' | 'reject'
    requested_mw: number; available_mw: number; recommend_declared_mw: number
    duration_hours: number; equivalent_daily_hours: number; duration_feasible: boolean
    reasons: string[]
  }
  declaration: { declared_mw: number; bid_price_yuan_per_mwh: number; duration_hours: number; frozen: boolean; note: string }
  baseline: { baseline_event_mw: number[]; baseline_event_avg_mw: number; sample_days: number; method: string }
  dispatch: {
    window: string; baseline_event_mw: number[]; target_event_mw: number[]; reduction_mw: number
    per_block: { block: string; response_class: string | null; capacity_mw: number; assigned_mw: number }[]
    security_load_mw: number; security_respected: boolean
    safety_review: { verdict: string; checks: unknown[] }
  }
  verification_settlement: {
    stage: string; status: string; data_lineage?: string
    baseline_event_avg_mw?: number; actual_event_avg_mw?: number; avg_delivered_mw?: number
    delivered_mwh?: number; declared_mwh?: number; performance_pct?: number; avg_deviation_pct?: number
    meets_performance_floor?: boolean; deviation_warning?: boolean; reward_yuan?: number | null
    note?: string
    hourly?: { baseline_mw: number[]; actual_mw: number[]; delivered_mw: number[]; deviation_pct: number[] }
    settlement?: { settled: boolean; compensation_price_yuan_per_mwh: number; reward_yuan: number; rule_note: string }
  }
  stage_gates: Record<string, string>
  baseline_lineage?: string
  policy_refs: string[]
}

export type SettlementLine = {
  category: string; category_zh: string; item: string
  system_estimate_yuan: number | null; bill_amount_yuan: number | null
  diff_yuan: number | null; diff_pct: number | null; status: string; note: string
}
export type SettlementReview = {
  period: string | null; lineage: string; verdict: string; verdict_zh: string
  statement: {
    lines: SettlementLine[]
    totals: { system_estimate_yuan: number; bill_amount_yuan: number; common_diff_yuan: number; line_count: number }
    counts: Record<string, number>; tolerance_pct: number
  }
  optimization_review: null | {
    status: string; planned_savings_yuan?: number; realized_savings_yuan?: number
    realization_pct?: number; note: string
    energy_check: null | { planned_mwh: number; actual_mwh: number; diff_pct: number; conserved: boolean }
  }
  dr_review: null | { status: string; expected_yuan?: number; bill_yuan?: number; diff_yuan?: number; note: string }
  data_note: string
}
export type SettlementTemplate = {
  headers: string[]; categories: { key: string; name_zh: string }[]
  template_items: { category: string; category_zh: string; item: string }[]
  template_csv: string; instructions: string[]
}

export type CarbonTenantBill = {
  name: string; energy_kwh: number; grid_kwh: number; certified_green_kwh: number
  claimed_green_kwh: number; green_certified: boolean
  location_based_kg: number; market_based_kg: number; green_avoided_kg: number
  market_intensity_kg_per_kwh: number; green_share_pct: number
  share_of_energy_pct: number; share_of_market_emission_pct: number
  green_note?: string; market_carbon_cost_yuan?: number
}
export type CarbonBill = {
  period: string | null; factor_kgco2_per_kwh: number; factor_lineage: string
  factor_source: string; factor_note: string; tenants: CarbonTenantBill[]; ranking: string[]
  totals: {
    energy_kwh: number; certified_green_kwh: number; green_share_pct: number
    location_based_kg: number; market_based_kg: number; green_avoided_kg: number
    location_based_t: number; market_based_t: number; market_intensity_kg_per_kwh: number
  }
  carbon_price_scenario?: { yuan_per_t: number; location_cost_yuan: number; market_cost_yuan: number; note: string }
  lineage?: string; demo_note?: string
}
export type CarbonFactors = {
  meta: Record<string, unknown>
  national: { scope: string; name_zh: string; factor_kgco2_per_kwh: number }[]
  regions: { name: string; factor_kgco2_per_kwh: number }[]
  provinces: { name: string; factor_kgco2_per_kwh: number }[]
}

export type EnergyCheckItem = {
  key: string; name: string; value: string; verdict: 'pass' | 'warn' | 'fail'
  policy_ref: string; detail?: string
}
export type EnergyCheck = {
  overall: 'pass' | 'warn' | 'fail'; overall_zh: string; annual_tce: number
  authority: { level: string; level_zh: string; carbon_evaluation_required: boolean; basis: string }
  checks: EnergyCheckItem[]; required_materials: string[]; policy_refs: string[]; reminders: string[]
}
export type CertCoverageTenant = {
  tenant: string; claimed_green_kwh: number; retired_cert_kwh: number; covered_kwh: number
  shortfall_kwh: number; coverage_pct: number; verdict: 'covered' | 'shortfall'; advice: string
}
export type GreenCertLedger = {
  certificates: { cert_id: string; source: string; buy_date?: string; purchased_mwh: number
    retired_mwh: number; held_mwh: number; status: string }[]
  totals: { purchased_mwh: number; retired_mwh: number; held_mwh: number; purchased_certs: number
    retired_certs: number; held_certs: number }
  retired_by_tenant_mwh: Record<string, number>; policy_ref: string
  coverage?: { period: string | null; tenants: CertCoverageTenant[]
    totals: { claimed_kwh: number; covered_kwh: number; shortfall_kwh: number; coverage_pct: number }
    all_covered: boolean }
  lineage?: string; demo_note?: string
}

export type RollingLogItem = {
  at_hour: number
  action: 'hold' | 'replan'
  triggers: string[]
  adjustment_mwh: number
  safety_verdict: string
  violations: string[]
  price_dev_pct?: number
  bias_rigid_mw?: number
}
export type RollingReplay = {
  lineage: string
  policy: string
  backtest_evidence: Record<string, unknown>
  points: number
  roll_log: RollingLogItem[]
  replan_count: number
  hold_count: number
  costs_yuan: Record<string, number>
  savings_yuan: Record<string, number>
  savings_pct: Record<string, number>
  peak_real_mw: Record<string, number>
  green_share_pct: Record<string, number>
  rigid_forecast_mae_mw: number
  total_adjustment_mwh: number
  safety_violation_count: number
  series: {
    hours: number[]
    prices_da: number[]
    prices_now: number[]
    rigid_real_mw: number[]
    flex_baseline_mw: number[]
    flex_dayahead_mw: number[]
    flex_rolling_mw: number[]
    green_real: number[]
  }
  note: string
  demo_inputs?: Record<string, unknown>
}

export const electricityApi = {
  overview: () => get<MarketOverview>('/overview'),
  price: () => get<PriceData>('/price'),
  load: () => get<LoadData>('/load'),
  strategy: () => get<StrategyData>('/strategy'),
  contracts: () => get<ContractsData>('/contracts'),
  green: () => get<GreenData>('/green'),
  demandResponse: () => get<DRData>('/demand-response'),
  settlement: () => get<SettlementData>('/settlement'),
  workbench: () => get<WorkbenchData>('/workbench'),
  dataSources: () => get<DataSourceStatus>('/data-sources'),
  resetDomain: (domain: string) => post<DataSourceStatus>(`/data-sources/reset/${domain}`),
  optimize: (greenCurve?: number[]) =>
    post<OptimizeResult>('/coordination/optimize', greenCurve ? { green_curve: greenCurve } : {}),
  workload: () => get<WorkloadFlex>('/coordination/workload'),
  tariffOptions: () => get<TariffOptions>('/domestic-tariff/options'),
  applyTariff: (voltage: string, month: number, points = 24) =>
    post<{ ok: boolean; curve: TariffCurve; status: DataSourceStatus }>(
      '/domestic-tariff/apply', { voltage, month, points }),
  publicManifest: () => get<PublicManifest>('/public-data/manifest'),
  greenCurve: (date: string, pvMw: number, windMw: number, loadMw: number) =>
    get<GreenCurve>(
      `/public-data/green-curve?date=${date}&pv_mw=${pvMw}&wind_mw=${windMw}&load_mw=${loadMw}`),
  applyPublicWorkload: (source: string, dayIndex: number, clusterMw: number) =>
    post<{ ok: boolean; day: PublicWorkloadDay; status: DataSourceStatus }>(
      '/public-data/workload-apply',
      { source, day_index: dayIndex, cluster_it_mw: clusterMw }),
  shandongSpotMeta: () => get<ShandongSpotMeta>('/public-data/shandong-spot/meta'),
  shandongSpot: (date: string) =>
    get<ShandongSpotDay>(`/public-data/shandong-spot?date=${date}`),
  applyShandongSpot: (date: string) =>
    post<{ ok: boolean; day: ShandongSpotDay; status: DataSourceStatus }>(
      '/public-data/shandong-spot-apply', { date }),
  jointForecast: (params: {
    date: string; source: string; dayIndex: number
    pvMw: number; windMw: number; clusterMw: number
  }) => get<JointForecast>(
    `/forecast/joint?date=${params.date}&source=${params.source}`
    + `&day_index=${params.dayIndex}&pv_mw=${params.pvMw}&wind_mw=${params.windMw}`
    + `&cluster_it_mw=${params.clusterMw}`),
  applyForecastLoad: (source: string, dayIndex: number, clusterMw: number) =>
    post<{ ok: boolean; status: DataSourceStatus }>(
      '/forecast/apply-load', { source, day_index: dayIndex, cluster_it_mw: clusterMw }),
  capabilityRules: () => get<AccessRules>('/capability/access-rules'),
  buildCapability: (params: {
    itMw: number; coolingRatio?: number; securityRatio?: number
    coolingReleasePct?: number; coolingMaxHours?: number
    storagePowerMw?: number; storageCapacityMwh?: number
  }) => post<CapabilityProfile>('/capability/profile', {
    it_mw: params.itMw,
    cooling_ratio: params.coolingRatio,
    security_ratio: params.securityRatio,
    cooling_release_pct: params.coolingReleasePct,
    cooling_max_hours: params.coolingMaxHours,
    storage_power_mw: params.storagePowerMw,
    storage_capacity_mwh: params.storageCapacityMwh,
  }),
  safetyRules: () => get<SafetyRules>('/safety/rules'),
  safetyReview: (plan: Record<string, unknown>) => post<SafetyReview>('/safety/review', plan),
  storageDefaults: () => get<StorageDefaults>('/storage/defaults'),
  storagePlan: (body: Record<string, unknown>) => post<StoragePlan>('/storage/plan', body),
  sglsBalance: (body: Record<string, unknown>) => post<SglsResult>('/sgls/balance', body),
  drStages: () => get<{ stages: { key: string; name: string; desc: string }[] }>('/dr/stages'),
  drRun: (body: Record<string, unknown>) => post<DrCase>('/dr/run', body),
  settlementTemplate: () => get<SettlementTemplate>('/settlement/template'),
  settlementReview: (body: Record<string, unknown>) => post<SettlementReview>('/settlement/review', body),
  settlementDemo: () => post<SettlementReview>('/settlement/demo', {}),
  carbonFactors: () => get<CarbonFactors>('/carbon-billing/factors'),
  carbonBillBuild: (body: Record<string, unknown>) => post<CarbonBill>('/carbon-billing/build', body),
  carbonBillDemo: () => post<CarbonBill>('/carbon-billing/demo', {}),
  energyPolicy: () => get<Record<string, unknown>>('/energy-review/policy'),
  energyCheck: (body: Record<string, unknown>) => post<EnergyCheck>('/energy-review/check', body),
  greenCertLedger: (body: Record<string, unknown>) => post<GreenCertLedger>('/green-cert/ledger', body),
  greenCertDemo: () => post<GreenCertLedger>('/green-cert/demo', {}),
  rollingEvidence: () =>
    get<Record<string, unknown>>('/rolling/evidence'),
  rollingDemo: () => post<RollingReplay>('/rolling/demo', {}),
  rollingReplay: (body: Record<string, unknown>) =>
    post<RollingReplay>('/rolling/replay', body),
  autoRules: () =>
    get<{ defaults: Record<string, unknown>; policy_basis: AutoRun['policy_basis'] }>(
      '/autopilot/rules',
    ),
  autoRun: (body: Record<string, unknown>) => post<AutoRun>('/autopilot/run', body),
  autoRuns: () => get<{ runs: AutoRun[] }>('/autopilot/runs'),
  autoNotify: (runId: string) =>
    post<{ mode: string; message_id: string | null }>('/autopilot/notify', { run_id: runId }),
  spotInbox: () => get<{ inbox_dir: string; files: SpotFile[] }>('/spot/inbox'),
  spotFetch: (url: string, filename?: string, cookie?: string, referer?: string) =>
    post<{ ok: boolean; file: Record<string, unknown>; files: SpotFile[] }>(
      '/spot/fetch', { url, filename, cookie: cookie || null, referer: referer || null },
    ),
  spotApply: (filename: string) =>
    post<{ ok: boolean; meta: Record<string, unknown> }>('/spot/apply', { filename }),
  mengxiChannels: () => get<{ channels: { channel_id: string; name: string }[] }>('/mengxi/channels'),
  mengxiSearch: (keyword: string) =>
    post<{ keyword: string; count: number; documents: MengxiDoc[] }>('/mengxi/search', { keyword }),
  mengxiPull: (documentId: string) =>
    post<{ ok: boolean; title: string; saved: string[]; files: SpotFile[] }>('/mengxi/pull', { document_id: documentId }),
    async importCsv(domain: string, file: File): Promise<ImportOutcome> {
    const form = new FormData()
    form.append('file', file)
    const res = await fetch(`${BASE}/import/${domain}`, { method: 'POST', body: form })
    if (!res.ok) throw new Error(`Import API error: ${res.status}`)
    return res.json()
  },
}
