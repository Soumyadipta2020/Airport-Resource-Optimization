from datetime import datetime, timedelta
import json
import math
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd
from shiny import App, reactive, render, ui
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import RedirectResponse
from starlette.routing import Mount, Route


class ProxyHeaderMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        proto = request.headers.get("x-forwarded-proto")
        if proto:
            request.scope["scheme"] = proto
        return await call_next(request)


APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR / "data"


def read_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / name, dtype=str).fillna("")


def read_meta() -> dict[str, str]:
    rows = read_csv("app_meta.csv")
    return dict(zip(rows["key"], rows["value"]))


meta = read_meta()
nav = read_csv("navigation.csv")
pages = read_csv("pages.csv")
page_kpis = read_csv("page_kpis.csv")
kpis = read_csv("kpis.csv")
touchpoints = read_csv("touchpoints.csv")
time_marks = read_csv("time_marks.csv")
terminal_sections = read_csv("terminal_sections.csv")
zones = read_csv("zones.csv")
activity_bars = read_csv("activity_bars.csv")
runways = read_csv("runways.csv")
stand_sections = read_csv("stand_sections.csv")
stands = read_csv("stands.csv")
legends = read_csv("legends.csv")
decisions = read_csv("decisions.csv")
solutions = read_csv("decision_solutions.csv")
decision_moves = read_csv("decision_moves.csv")
executive_weekly = read_csv("executive_weekly.csv")
executive_summary = read_csv("executive_summary.csv")
executive_capacity = read_csv("executive_capacity.csv")
executive_destinations = read_csv("executive_destinations.csv")
executive_segments = read_csv("executive_segments.csv")
executive_live_snapshot = read_csv("executive_live_snapshot.csv")
terminal_split = read_csv("terminal_split.csv")
risk_banners = read_csv("risk_banners.csv")
hourly_demand = read_csv("hourly_demand.csv")
long_term_forecast = read_csv("long_term_forecast.csv")
long_term_horizons = read_csv("long_term_horizons.csv")
long_term_shift_counts = read_csv("long_term_shift_counts.csv")
journey_flow = read_csv("journey_flow.csv")
staffing_gap = read_csv("staffing_gap.csv")
ensemble_weights = read_csv("ensemble_weights.csv")
short_term_days = read_csv("short_term_days.csv")
short_term_coverage = read_csv("short_term_coverage.csv")
short_term_roster_plan = read_csv("short_term_roster_plan.csv")
workforce_coverage = read_csv("workforce_coverage.csv")
workforce_roster_sample = read_csv("workforce_roster_sample.csv")
config_tabs = read_csv("config_tabs.csv")
config_shift_library = read_csv("config_shift_library.csv")
config_detail_tables = read_csv("config_detail_tables.csv")
stand_occupancy = read_csv("stand_occupancy.csv")
stand_inventory = read_csv("stand_inventory.csv")
page_sections = read_csv("page_sections.csv")


def ordered(df: pd.DataFrame, column: str = "order") -> pd.DataFrame:
    out = df.copy()
    out["_sort"] = pd.to_numeric(out[column], errors="coerce")
    return out.sort_values(["_sort", column]).drop(columns=["_sort"])


def is_true(value: str) -> bool:
    return str(value).lower() in {"true", "yes", "1", "on"}


def as_number(value: str) -> float:
    return pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]


def selected_touchpoint_id() -> str:
    selected = meta.get("selected_touchpoint", "")
    if selected in set(touchpoints["id"]):
        return selected
    return touchpoints.iloc[0]["id"]


touchpoint_choices = {
    row["id"]: row["label"] for _, row in ordered(touchpoints).iterrows()
}

CONTROL_API_BASE = os.getenv("CONTROL_API_BASE", "https://daa-mvp-production.up.railway.app")
CONTROL_API_TIMEOUT = 8


def round_js(value: float) -> int:
    return int(math.floor(value + 0.5))


def as_int(value, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        if pd.isna(value):
            return default
        return int(float(str(value).replace(",", "")))
    except (TypeError, ValueError):
        return default


def format_count(value: int) -> str:
    return f"{value:,}"


def format_k(value: int) -> str:
    return f"{value / 1000:.1f}k"


def timeline_step_from_value(value=None) -> int:
    default_step = as_int(meta.get("slider_default", "30"), 30)
    step = as_int(default_step if value is None else value, default_step)
    min_step = as_int(meta.get("slider_min", "0"), 0)
    max_step = as_int(meta.get("slider_max", "95"), 95)
    return max(min_step, min(max_step, step))


def step_label(step: int) -> str:
    step = timeline_step_from_value(step)
    total_minutes = step * 15
    return f"{total_minutes // 60:02d}:{total_minutes % 60:02d}"


def icon_for_kpi(label: str, default: str = "") -> str:
    rows = kpis[kpis["label"].str.lower() == label.lower()]
    if rows.empty:
        return default
    return rows.iloc[0]["icon"]


CHECKIN_RATE = 22
SECURITY_RATE = 65
FAST_TRACK_RATE = 55

ZONE_MODELS = {
    "t1_checkin_a": {
        "terminal": "T1",
        "touchpoint": "checkin",
        "capacity": 24 * CHECKIN_RATE,
        "min_staff": 12,
        "staff_zones": ["A"],
        "staff_roles": ["CheckinAgent"],
    },
    "t1_checkin_b": {
        "terminal": "T1",
        "touchpoint": "checkin",
        "capacity": 24 * CHECKIN_RATE,
        "min_staff": 12,
        "staff_zones": ["B"],
        "staff_roles": ["CheckinAgent"],
    },
    "t1_checkin_c": {
        "terminal": "T1",
        "touchpoint": "checkin",
        "capacity": 20 * CHECKIN_RATE,
        "min_staff": 10,
        "staff_zones": ["C"],
        "staff_roles": ["CheckinAgent"],
    },
    "t1_checkin_d": {
        "terminal": "T1",
        "touchpoint": "checkin",
        "capacity": 16 * CHECKIN_RATE,
        "min_staff": 8,
        "staff_zones": ["D"],
        "staff_roles": ["CheckinAgent"],
    },
    "t1_checkin_e": {
        "terminal": "T1",
        "touchpoint": "checkin",
        "capacity": 16 * CHECKIN_RATE,
        "min_staff": 8,
        "staff_zones": ["E"],
        "staff_roles": ["CheckinAgent"],
    },
    "t1_sec_north": {
        "terminal": "T1",
        "touchpoint": "security",
        "capacity": 6 * SECURITY_RATE,
        "min_staff": 12,
        "staff_zones": ["T1-North"],
        "staff_roles": ["SecurityOfficer"],
    },
    "t1_sec_south": {
        "terminal": "T1",
        "touchpoint": "security",
        "capacity": 4 * SECURITY_RATE,
        "min_staff": 8,
        "staff_zones": ["T1-South"],
        "staff_roles": ["SecurityOfficer"],
    },
    "t1_fast_track": {
        "terminal": "T1",
        "touchpoint": "security",
        "capacity": 2 * FAST_TRACK_RATE,
        "min_staff": 4,
        "staff_zones": ["T1-FastTrack"],
        "staff_roles": ["SecurityOfficer"],
    },
    "t1_pier_a": {
        "terminal": "T1",
        "touchpoint": "gate",
        "capacity": 4000,
        "min_staff": 30,
        "staff_zones": ["T1-Gates", "Alpha"],
        "staff_roles": ["GateAgent", "GroundHandler"],
        "staff_share": 0.5,
    },
    "t1_pier_b": {
        "terminal": "T1",
        "touchpoint": "gate",
        "capacity": 4000,
        "min_staff": 30,
        "staff_zones": ["T1-Gates", "Alpha"],
        "staff_roles": ["GateAgent", "GroundHandler"],
        "staff_share": 0.5,
    },
    "t2_checkin_f": {
        "terminal": "T2",
        "touchpoint": "checkin",
        "capacity": 20 * CHECKIN_RATE,
        "min_staff": 10,
        "staff_zones": ["F"],
        "staff_roles": ["CheckinAgent"],
    },
    "t2_checkin_g": {
        "terminal": "T2",
        "touchpoint": "checkin",
        "capacity": 20 * CHECKIN_RATE,
        "min_staff": 10,
        "staff_zones": ["G"],
        "staff_roles": ["CheckinAgent"],
    },
    "t2_checkin_h": {
        "terminal": "T2",
        "touchpoint": "checkin",
        "capacity": 18 * CHECKIN_RATE,
        "min_staff": 9,
        "staff_zones": ["H"],
        "staff_roles": ["CheckinAgent"],
    },
    "t2_security": {
        "terminal": "T2",
        "touchpoint": "security",
        "capacity": 8 * SECURITY_RATE,
        "min_staff": 16,
        "staff_zones": ["T2-Security"],
        "staff_roles": ["SecurityOfficer"],
    },
    "t2_fast_track": {
        "terminal": "T2",
        "touchpoint": "security",
        "capacity": 2 * FAST_TRACK_RATE,
        "min_staff": 4,
        "staff_zones": ["T2-FastTrack"],
        "staff_roles": ["SecurityOfficer"],
    },
    "t2_preclearance": {
        "terminal": "T2",
        "touchpoint": "immigration",
        "capacity": 1200,
        "min_staff": 3,
        "staff_zones": ["T2-Security"],
        "staff_roles": ["SecurityOfficer"],
        "staff_share": 0.25,
    },
    "t2_pier_c": {
        "terminal": "T2",
        "touchpoint": "gate",
        "capacity": 3000,
        "min_staff": 25,
        "staff_zones": ["T2-Gates", "Bravo"],
        "staff_roles": ["GateAgent", "GroundHandler"],
        "staff_share": 0.5,
    },
    "t2_pier_d": {
        "terminal": "T2",
        "touchpoint": "gate",
        "capacity": 3000,
        "min_staff": 25,
        "staff_zones": ["T2-Gates", "Bravo"],
        "staff_roles": ["GateAgent", "GroundHandler"],
        "staff_share": 0.5,
    },
}


def control_api_json(path: str, params: dict | None = None) -> dict:
    query = ""
    if params:
        query = "?" + urlencode(
            {key: value for key, value in params.items() if value not in {None, ""}}
        )
    request = Request(
        f"{CONTROL_API_BASE}{path}{query}",
        headers={
            "Accept": "application/json",
            "User-Agent": "Airport-Resource-Optimization/1.0",
        },
    )
    with urlopen(request, timeout=CONTROL_API_TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


def load_control_data() -> dict:
    empty_demand = pd.DataFrame(
        columns=["bucket_start", "terminal", "touchpoint", "demand_pax"]
    )
    empty_roster = pd.DataFrame(
        columns=["staff_id", "role", "shift", "shift_start", "shift_end", "assigned_zone"]
    )
    try:
        health = control_api_json("/health")
        summary = control_api_json("/passengers/summary")
        demand_payload = control_api_json("/passengers/touchpoint", {"limit": 20000})
        roster_payload = control_api_json("/staff/roster", {"limit": 5000})

        demand = pd.DataFrame(demand_payload.get("buckets", []))
        if demand.empty:
            demand = empty_demand
        roster = pd.DataFrame(roster_payload.get("roster", []))
        if roster.empty:
            roster = empty_roster

        roster["_shift_start_dt"] = pd.to_datetime(
            roster.get("shift_start"), errors="coerce"
        )
        roster["_shift_end_dt"] = pd.to_datetime(
            roster.get("shift_end"), errors="coerce"
        )
        return {
            "source": "api",
            "health": health,
            "summary": summary,
            "demand": demand,
            "roster": roster,
            "roster_total": as_int(roster_payload.get("total"), len(roster)),
            "roster_on_shift": as_int(
                roster_payload.get("on_shift"),
                int(
                    (
                        (roster.get("shift", "") != "REST")
                        & roster.get("shift_start", "").notna()
                        & roster.get("shift_end", "").notna()
                    ).sum()
                )
                if not roster.empty
                else 0,
            ),
        }
    except Exception:
        return {
            "source": "csv",
            "health": {"op_date": meta.get("op_day", ""), "day_type": meta.get("day_type", "")},
            "summary": {"op_date": meta.get("op_day", ""), "day_type": meta.get("day_type", ""), "total_pax": 91000},
            "demand": empty_demand,
            "roster": empty_roster,
            "roster_total": 0,
            "roster_on_shift": 0,
        }


CONTROL_DATA = load_control_data()


def demand_lookup() -> dict[tuple[str, str, str], int]:
    lookup: dict[tuple[str, str, str], int] = {}
    for _, row in CONTROL_DATA["demand"].iterrows():
        bucket = str(row.get("bucket_start", ""))[:19]
        terminal = str(row.get("terminal", ""))
        touchpoint = str(row.get("touchpoint", ""))
        if not bucket or not terminal or not touchpoint:
            continue
        key = (bucket, terminal, touchpoint)
        lookup[key] = lookup.get(key, 0) + as_int(row.get("demand_pax"))
    return lookup


CONTROL_DEMAND_LOOKUP = demand_lookup()
CONTROL_DEMAND_TOTAL = sum(CONTROL_DEMAND_LOOKUP.values())


def control_op_date() -> str:
    return (
        str(CONTROL_DATA["health"].get("op_date") or "")
        or str(CONTROL_DATA["summary"].get("op_date") or "")
        or meta.get("op_day", "")
    )


def bucket_dt_for_step(step: int) -> datetime:
    op_date = control_op_date() or meta.get("op_day", "2026-05-27")
    return datetime.fromisoformat(f"{op_date}T00:00:00") + timedelta(
        minutes=timeline_step_from_value(step) * 15
    )


def bucket_iso_for_step(step: int) -> str:
    return bucket_dt_for_step(step).strftime("%Y-%m-%dT%H:%M:%S")


def demand_for(bucket_iso: str, terminal: str, touchpoint: str) -> int:
    return CONTROL_DEMAND_LOOKUP.get((bucket_iso, terminal, touchpoint), 0)


def staff_for_model(model: dict, bucket_dt: datetime) -> int:
    roster = CONTROL_DATA["roster"]
    if roster.empty or not model.get("staff_zones"):
        return 0
    mask = roster["assigned_zone"].isin(model["staff_zones"])
    roles = model.get("staff_roles")
    if roles:
        mask &= roster["role"].isin(roles)
    mask &= roster["_shift_start_dt"].notna()
    mask &= roster["_shift_end_dt"].notna()
    mask &= roster["_shift_start_dt"] <= bucket_dt
    mask &= roster["_shift_end_dt"] >= bucket_dt
    total = int(mask.sum())
    return round_js(total * float(model.get("staff_share", 1)))


def staff_by_zone(bucket_dt: datetime) -> dict[str, int]:
    return {
        zone_id: staff_for_model(model, bucket_dt)
        for zone_id, model in ZONE_MODELS.items()
    }


def util_tone(utilisation: float) -> str:
    if utilisation >= 0.85:
        return "danger"
    if utilisation >= 0.6:
        return "warning"
    return "normal"


def wait_value(utilisation: float) -> str:
    if utilisation >= 1:
        return ">=25 min"
    if utilisation >= 0.85:
        return "~18 min"
    if utilisation >= 0.6:
        return "~8 min"
    return "<5 min"


def coverage_tone(coverage_pct: int) -> str:
    if coverage_pct >= 100:
        return "good"
    if coverage_pct >= 80:
        return "warning"
    return "danger"


def gap_tone(gap_count: int) -> str:
    if gap_count == 0:
        return "good"
    if gap_count >= 3:
        return "danger"
    return "warning"


def split_zone_demand(bucket_iso: str) -> dict[str, int]:
    zone_demand = {}
    grouped: dict[tuple[str, str], list[tuple[str, dict]]] = {}
    for zone_id, model in ZONE_MODELS.items():
        key = (model["terminal"], model["touchpoint"])
        grouped.setdefault(key, []).append((zone_id, model))

    for (terminal, touchpoint), group in grouped.items():
        total = demand_for(bucket_iso, terminal, touchpoint)
        if len(group) == 1:
            zone_demand[group[0][0]] = total
            continue
        capacity_total = sum(as_int(model.get("capacity")) for _, model in group)
        for zone_id, model in group:
            share = as_int(model.get("capacity")) / max(capacity_total, 1)
            zone_demand[zone_id] = round_js(total * share)
    return zone_demand


def dynamic_zone_rows(bucket_iso: str, bucket_dt: datetime) -> pd.DataFrame:
    if not CONTROL_DEMAND_LOOKUP:
        return zones
    out = zones.copy()
    zone_demand = split_zone_demand(bucket_iso)
    zone_staff = staff_by_zone(bucket_dt)
    for index, row in out.iterrows():
        zone_id = row["id"]
        model = ZONE_MODELS.get(zone_id)
        if not model:
            continue
        demand = zone_demand.get(zone_id, 0)
        capacity = max(as_int(model.get("capacity")), 1)
        staff = zone_staff.get(zone_id, 0)
        min_staff = as_int(model.get("min_staff"), 0)
        out.at[index, "pax_display"] = f"{format_count(demand)} pax / 15-min"
        out.at[index, "staff_badge"] = (
            f"{staff}/{min_staff} FTE" if min_staff else f"{staff} FTE"
        )
        out.at[index, "status"] = util_tone(demand / capacity)
    return out


def fallback_static_kpis() -> list[dict]:
    return [row.to_dict() for _, row in ordered(kpis).iterrows()]


def control_kpi_rows(bucket_iso: str, bucket_dt: datetime) -> list[dict]:
    if not CONTROL_DEMAND_LOOKUP or not CONTROL_DEMAND_TOTAL:
        return fallback_static_kpis()

    summary = CONTROL_DATA["summary"]
    total_pax = as_int(summary.get("total_pax"), 0)
    cumulative_touchpoint = sum(
        value
        for (bucket, _, _), value in CONTROL_DEMAND_LOOKUP.items()
        if bucket <= bucket_iso
    )
    day_share = cumulative_touchpoint / CONTROL_DEMAND_TOTAL
    cumulative_pax = round_js(total_pax * day_share)
    live_pax = sum(
        value for (bucket, _, _), value in CONTROL_DEMAND_LOOKUP.items() if bucket == bucket_iso
    )
    staff_now = sum(staff_by_zone(bucket_dt).values())
    op_date = summary.get("op_date") or control_op_date()
    day_type = summary.get("day_type") or meta.get("day_type", "average")

    return [
        {
            "label": "TOTAL PAX TODAY",
            "value": format_k(cumulative_pax),
            "subtitle": f"cumulative to {bucket_iso[11:16]} - {round_js(day_share * 100)}% of day",
            "tone": "normal",
            "icon": icon_for_kpi("TOTAL PAX TODAY"),
        },
        {
            "label": "TOTAL PAX FORECAST",
            "value": format_k(total_pax),
            "subtitle": f"full-day forecast - {day_type} day - {op_date}",
            "tone": "normal",
            "icon": icon_for_kpi("TOTAL PAX FORECAST"),
        },
        {
            "label": "TOTAL STAFF ROSTERED",
            "value": format_count(as_int(CONTROL_DATA.get("roster_total"))),
            "subtitle": f"{format_count(as_int(CONTROL_DATA.get('roster_on_shift')))} on-shift today",
            "tone": "normal",
            "icon": icon_for_kpi("TOTAL STAFF ROSTERED"),
        },
        {
            "label": "LIVE PAX NOW",
            "value": format_count(live_pax),
            "subtitle": f"15-min bucket - {bucket_iso[11:16]}",
            "tone": "normal",
            "icon": icon_for_kpi("LIVE PAX NOW"),
        },
        {
            "label": "STAFF ON DUTY NOW",
            "value": format_count(staff_now),
            "subtitle": "across all instrumented zones",
            "tone": "normal",
            "icon": icon_for_kpi("STAFF ON DUTY NOW"),
        },
    ]


def fallback_touchpoint_cards(selected_id: str) -> list[dict]:
    rows = touchpoints[touchpoints["id"] == selected_id]
    if rows.empty:
        rows = touchpoints[touchpoints["id"] == selected_touchpoint_id()]
    row = rows.iloc[0]
    return [
        {"title": "PAX AT TOUCHPOINT", "value": row["pax_value"], "subtitle": row["pax_subtitle"], "tone": row["pax_tone"], "icon": row["pax_icon"]},
        {"title": "STAFF AT TOUCHPOINT", "value": row["staff_value"], "subtitle": row["staff_subtitle"], "tone": row["staff_tone"], "icon": row["staff_icon"]},
        {"title": "WAIT TIME (EST.)", "value": row["wait_value"], "subtitle": row["wait_subtitle"], "tone": row["wait_tone"], "icon": row["wait_icon"]},
        {"title": "LIVE COVERAGE", "value": row["coverage_value"], "subtitle": row["coverage_subtitle"], "tone": row["coverage_tone"], "icon": row["coverage_icon"]},
        {"title": "GAPS IN 90 MIN", "value": row["gaps_value"], "subtitle": row["gaps_subtitle"], "tone": row["gaps_tone"], "icon": row["gaps_icon"]},
    ]


def focus_card_rows(selected_id: str, bucket_iso: str, bucket_dt: datetime) -> list[dict]:
    model = ZONE_MODELS.get(selected_id)
    if not model or not CONTROL_DEMAND_LOOKUP:
        return fallback_touchpoint_cards(selected_id)
    fallback_cards = fallback_touchpoint_cards(selected_id)

    demand = demand_for(bucket_iso, model["terminal"], model["touchpoint"])
    staff = staff_by_zone(bucket_dt).get(selected_id, 0)
    capacity = max(as_int(model.get("capacity")), 1)
    utilisation = demand / capacity
    min_staff = as_int(model.get("min_staff"), 1)
    coverage_pct = round_js((staff / max(min_staff, 1)) * 100)

    future_gaps = 0
    for minutes_ahead in range(15, 91, 15):
        future_iso = (bucket_dt + timedelta(minutes=minutes_ahead)).strftime(
            "%Y-%m-%dT%H:%M:%S"
        )
        future_demand = demand_for(future_iso, model["terminal"], model["touchpoint"])
        if future_demand / capacity > 0.85:
            future_gaps += 1

    return [
        {
            "title": "PAX AT TOUCHPOINT",
            "value": format_count(demand),
            "subtitle": "current 15-min bucket",
            "tone": "normal",
            "icon": fallback_cards[0]["icon"],
        },
        {
            "title": "STAFF AT TOUCHPOINT",
            "value": format_count(staff),
            "subtitle": "on-duty now in zone",
            "tone": "normal",
            "icon": fallback_cards[1]["icon"],
        },
        {
            "title": "WAIT TIME (EST.)",
            "value": wait_value(utilisation),
            "subtitle": f"util {round_js(utilisation * 100)}% - cap {format_count(capacity)}/15-min",
            "tone": util_tone(utilisation),
            "icon": fallback_cards[2]["icon"],
        },
        {
            "title": "LIVE COVERAGE",
            "value": f"{coverage_pct}%",
            "subtitle": f"{staff} / {min_staff} target",
            "tone": coverage_tone(coverage_pct),
            "icon": fallback_cards[3]["icon"],
        },
        {
            "title": "GAPS IN 90 MIN",
            "value": str(future_gaps),
            "subtitle": "buckets > 85% util",
            "tone": gap_tone(future_gaps),
            "icon": fallback_cards[4]["icon"],
        },
    ]


def chip(text: str, class_name: str = ""):
    return ui.tags.span(text, class_=f"chip {class_name}".strip())


def page_row(page_id: str) -> pd.Series:
    rows = pages[pages["page_id"] == page_id]
    if rows.empty:
        return pages[pages["page_id"] == "control_tower"].iloc[0]
    return rows.iloc[0]


def section_value(key: str) -> str:
    rows = page_sections[page_sections["key"] == key]
    if rows.empty:
        return ""
    return rows.iloc[0]["value"]


def nav_item(row: pd.Series, active_page: str):
    active = "active" if row["page_id"] == active_page else ""
    return ui.tags.a(
        ui.tags.span(row["icon"], class_="nav-icon", aria_hidden="true"),
        ui.tags.span(row["label"], class_="nav-label"),
        ui.tags.span("·", class_="nav-dot", aria_hidden="true"),
        ui.tags.span(row["subtitle"], class_="nav-subtitle"),
        href=row["route"],
        class_=f"nav-item {active}".strip(),
    )


def top_bar():
    return ui.tags.header(
        ui.tags.div(
            ui.tags.div(
                ui.HTML(
                    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor" width="20" height="20" aria-hidden="true">'
                    '<path d="M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L14 19v-5.5z"/>'
                    '</svg>'
                ),
                class_="logo-tile",
            ),
            ui.tags.div(
                ui.tags.div(meta["header_title"], class_="brand-title"),
                ui.tags.div(meta["header_subtitle"], class_="brand-subtitle"),
                class_="brand-copy",
            ),
            class_="brand-lockup",
        ),
        ui.tags.div(meta["center_mark"], class_="center-mark"),
        ui.tags.div(
            chip(meta["api_version"], "api-chip"),
            ui.tags.div(
                ui.tags.span(meta["op_day_label"], class_="op-label"),
                ui.tags.span(meta["op_day"], class_="op-date"),
                ui.tags.span("·", class_="op-separator"),
                ui.tags.span(meta["day_type"], class_="op-type"),
                class_="op-day chip",
            ),
            class_="top-status",
        ),
        class_="top-bar",
    )


def nav_bar(active_page: str):
    return ui.tags.nav(
        *[nav_item(row, active_page) for _, row in ordered(nav).iterrows()],
        class_="module-nav",
        aria_label="Primary sections",
    )


def hero(page: pd.Series):
    meta_items = [ui.tags.span(page["persona"], class_="eyebrow")]
    if page["status"]:
        status_class = "live-chip" if page["status"] == "LIVE" else "time-chip"
        meta_items.extend(
            [
                ui.tags.span("·", class_="hero-dot", aria_hidden="true"),
                chip(page["status"], status_class),
            ]
        )
    if page["as_of"]:
        meta_items.extend(
            [
                ui.tags.span("·", class_="hero-dot", aria_hidden="true"),
                chip(page["as_of"], "time-chip"),
            ]
        )
    return ui.tags.section(
        ui.tags.div(*meta_items, class_="hero-meta"),
        ui.tags.h1(page["title"]),
        ui.tags.p(page["description"]),
        class_="hero",
    )


def kpi_card(row: pd.Series):
    return ui.tags.article(
        ui.tags.div(
            ui.tags.span(row["label"], class_="card-label"),
            ui.tags.span(row["icon"], class_="card-icon", aria_hidden="true"),
            class_="card-topline",
        ),
        ui.tags.div(row["value"], class_="card-value"),
        ui.tags.div(row["subtitle"], class_="card-subtitle"),
        class_=f"kpi-card {row['tone']}".strip(),
    )


def page_kpi_grid(page_id: str, class_name: str = "kpi-grid"):
    source = kpis if page_id == "control_tower" else page_kpis[page_kpis["page_id"] == page_id]
    return ui.tags.section(
        *[kpi_card(row) for _, row in ordered(source).iterrows()],
        class_=class_name,
    )


def touchpoint_metric(title: str, value: str, subtitle: str, tone: str, icon: str):
    return ui.tags.article(
        ui.tags.div(
            ui.tags.span(title, class_="card-label"),
            ui.tags.span(icon, class_="card-icon", aria_hidden="true"),
            class_="card-topline",
        ),
        ui.tags.div(value, class_=f"card-value {tone}".strip()),
        ui.tags.div(subtitle, class_="card-subtitle"),
        class_=f"kpi-card focus-card {tone}".strip(),
    )


def time_bar():
    slider_min = as_number(meta["slider_min"])
    slider_max = as_number(meta["slider_max"])
    slider_value = as_number(meta["slider_default"])
    slider_step = as_number(meta["slider_step"])
    return ui.tags.section(
        ui.tags.button("▷", class_="play-button", type="button", aria_label="Play timeline"),
        ui.tags.div(meta["as_of_time"], class_="current-time-label"),
        ui.tags.div(
            ui.tags.input(
                type="range",
                id="timeline",
                name="timeline",
                class_="timeline-range",
                min=str(slider_min),
                max=str(slider_max),
                value=str(slider_value),
                step=str(slider_step),
                aria_label="Operations timeline",
            ),
            class_="timeline-slider",
        ),
        ui.output_ui("time_buttons"),
        class_="time-panel",
    )


def runway_bar():
    rows = list(ordered(runways).iterrows())
    left = rows[0][1] if rows else None
    right = rows[-1][1] if rows else None
    return ui.tags.div(
        ui.tags.div(
            ui.tags.span("▶", class_="runway-caret", aria_hidden="true"),
            ui.tags.span(left["label"] if left is not None else "", class_="runway-label"),
            class_="runway-segment runway-left",
        ),
        ui.tags.div(
            ui.tags.span(right["label"] if right is not None else "", class_="runway-label"),
            ui.tags.span("◀", class_="runway-caret", aria_hidden="true"),
            class_="runway-segment runway-right",
        ),
        class_="runway-bar",
    )


def zone_card(row: pd.Series, selected_id: str):
    selected = "selected" if row["id"] == selected_id else ""
    style = f"--zone-span:{row['span']};"
    
    pier_letter = None
    if row["id"] == "t1_pier_a": pier_letter = "A"
    elif row["id"] == "t1_pier_b": pier_letter = "B"
    elif row["id"] == "t2_pier_c": pier_letter = "C"
    elif row["id"] == "t2_pier_d": pier_letter = "D"
    
    extra_content = None
    if pier_letter is not None:
        if "pier" in activity_bars.columns:
            pbars = activity_bars[(activity_bars["terminal_id"] == row["terminal_id"]) & (activity_bars["pier"] == pier_letter)]
        else:
            tbars = activity_bars[activity_bars["terminal_id"] == row["terminal_id"]]
            if pier_letter == "A": pbars = tbars.iloc[:18]
            elif pier_letter == "B": pbars = tbars.iloc[18:]
            elif pier_letter == "C": pbars = tbars.iloc[:15]
            else: pbars = tbars.iloc[15:]
            
        extra_content = ui.tags.div(
            *[
                ui.tags.span("", class_=f"activity-bar {bar['status']}")
                for _, bar in ordered(pbars, "sort").iterrows()
            ],
            class_="activity-strip",
            aria_label="Stand activity",
        )

    return ui.tags.div(
        ui.tags.div(
            ui.tags.span(row["label"], class_="zone-name"),
            ui.tags.span(row["staff_badge"], class_="zone-badge"),
            class_="zone-head",
        ),
        ui.tags.div(row["pax_display"], class_="zone-pax"),
        extra_content,
        class_=f"zone-card {row['status']} {row['id']} {selected}".strip(),
        style=style,
    )


def terminal_panel(section: pd.Series, selected_id: str, zone_source: pd.DataFrame | None = None):
    source = zones if zone_source is None else zone_source
    terminal_zones = source[source["terminal_id"] == section["terminal_id"]]
    rows = []
    for row_name, group in terminal_zones.groupby("row_class", sort=False):
        rows.append(
            ui.tags.div(
                *[
                    zone_card(zone_row, selected_id)
                    for _, zone_row in ordered(group, "sort").iterrows()
                ],
                class_=f"zone-row {row_name}",
            )
        )
    return ui.tags.section(
        ui.tags.div(
            ui.tags.span(section["title"], class_="terminal-title"),
            ui.tags.span("·", class_="terminal-dot", aria_hidden="true"),
            ui.tags.span(section["subtitle"], class_="terminal-subtitle"),
            class_="terminal-heading",
        ),
        *rows,
        class_=f"terminal-panel {section['frame_class']}",
    )


def stand_section(section_id: str):
    section = stand_sections[stand_sections["section_id"] == section_id].iloc[0]
    rows = stands[stands["section_id"] == section_id]
    return ui.tags.div(
        ui.tags.div(
            ui.tags.span(section["title"], class_="stand-section-title"),
            ui.tags.span("·", class_="terminal-dot", aria_hidden="true"),
            ui.tags.span(section["subtitle"], class_="stand-section-subtitle"),
            class_="stand-heading",
        ),
        ui.tags.div(
            *[
                ui.tags.span(
                    row["label"],
                    class_=f"stand-pill {row['status']}".strip(),
                    title=row["status_label"],
                )
                for _, row in ordered(rows, "sort").iterrows()
            ],
            class_=f"stand-grid {section_id}",
        ),
        class_=f"stand-section {section_id}",
    )


def legend_group(group_name: str):
    items = legends[legends["group"] == group_name]
    return ui.tags.div(
        ui.tags.span(group_name.upper(), class_="legend-title"),
        *[
            ui.tags.span(
                ui.tags.span("", class_=f"legend-swatch {row['status']}"),
                row["label"],
                class_="legend-item",
            )
            for _, row in ordered(items, "sort").iterrows()
        ],
        class_="legend-group",
    )


def airport_map_view(selected_id: str, zone_source: pd.DataFrame | None = None):
    source = zones if zone_source is None else zone_source
    return ui.tags.section(
        ui.tags.div(
            ui.tags.button("⚡  Trigger disruption", class_="map-action disruption", id="trigger-disruption", type="button"),
            ui.tags.button("♙  Staff overlay on", class_="map-action staff active", id="staff-toggle", type="button"),
            class_="map-actions",
        ),
        runway_bar(),
        ui.tags.div(
            *[
                terminal_panel(section, selected_id, source)
                for _, section in ordered(terminal_sections).iterrows()
            ],
            class_="terminal-grid",
        ),
        ui.tags.div(
            stand_section("remote"),
            stand_section("cargo"),
            class_="remote-stand-wrap",
        ),
        ui.tags.div(
            legend_group("util"),
            legend_group("stand"),
            class_="legend-row",
        ),
        class_="airport-map",
        id="airport-map",
    )


def solution_header(row: pd.Series, expanded: bool):
    expanded_class = "expanded" if expanded else ""
    return ui.tags.div(
        ui.tags.span(f"#{row['rank']}", class_="solution-rank"),
        ui.tags.div(
            ui.tags.strong(f"{row['moves']} moves · {row['robustness']} robust"),
            ui.tags.span(
                f"{row['coverage_delta']} coverage · {row['travel_minutes']} travel-min · {row['status']}",
                class_="solution-meta",
            ),
            class_="solution-summary",
        ),
        ui.tags.button("⌃" if expanded else "⌄", class_="solution-toggle", type="button", aria_label="Toggle solution"),
        class_=f"solution-head {expanded_class}".strip(),
    )


def solution_card(row: pd.Series):
    expanded = is_true(row["expanded"])
    moves = decision_moves[
        (decision_moves["event_id"] == row["event_id"])
        & (decision_moves["rank"] == row["rank"])
    ]
    return ui.tags.div(
        solution_header(row, expanded),
        ui.tags.div(
            *[
                ui.tags.div(
                    ui.tags.span(move["staff_id"], class_="move-id"),
                    ui.tags.span(move["name"], class_="move-name"),
                    ui.tags.span(move["role"], class_="move-role"),
                    ui.tags.span(
                        ui.tags.span(move["from_zone"]),
                        ui.tags.span("→", class_="move-arrow"),
                        ui.tags.span(move["to_zone"]),
                        class_="move-route",
                    ),
                    ui.tags.span(move["travel_time"], class_="move-time"),
                    class_="move-row",
                )
                for _, move in ordered(moves, "sort").iterrows()
            ],
            class_="move-list",
        ),
        ui.tags.div(
            ui.tags.button("Accept (Recommended)", class_="accept-button", type="button"),
            ui.tags.button("Reasoning", class_="reason-button", type="button"),
            class_="decision-buttons",
        )
        if expanded
        else None,
        class_=f"solution-card {'expanded' if expanded else ''}".strip(),
    )


def decision_card(row: pd.Series):
    row_solutions = solutions[solutions["event_id"] == row["event_id"]]
    return ui.tags.article(
        ui.tags.div(
            ui.tags.span("⚠", class_=f"decision-alert {row['severity']}"),
            ui.tags.div(
                ui.tags.div(f"QUEUE BREACH · {row['severity'].upper()}", class_="decision-kind"),
                ui.tags.h3(row["title"]),
                ui.tags.p(f"Detected {row['detected']} · zone {row['zone']} · needs {row['needs']}"),
                class_="decision-title",
            ),
            ui.tags.div(
                ui.tags.span(f"◷ {row['due_time']}", class_="decision-time"),
                ui.tags.button("×", class_="decision-close", type="button", aria_label="Dismiss decision"),
                class_="decision-tools",
            ),
            class_="decision-card-head",
        ),
        ui.tags.div(
            ui.tags.span("RANKED RESOLUTIONS"),
            ui.tags.span(f"SOLVED IN {row['solution_time']}", class_="solved-time"),
            class_="resolution-label",
        ),
        *[solution_card(solution) for _, solution in ordered(row_solutions, "rank").iterrows()],
        ui.tags.button("Override with reason ↗", class_="override-button", type="button"),
        class_=f"decision-card {row['severity']}".strip(),
    )


def decision_drawer():
    return ui.tags.aside(
        ui.tags.div(
            ui.tags.div("!", class_="queue-icon", aria_hidden="true"),
            ui.tags.button(
                ui.tags.strong("Decision queue"),
                ui.tags.span(meta["queue_summary"]),
                class_="queue-toggle",
                type="button",
                aria_expanded="false",
            ),
            ui.tags.button("⌫", class_="queue-tool", type="button", aria_label="Clear queue"),
            ui.tags.button("⌃", class_="queue-caret", type="button", aria_label="Toggle queue"),
            class_="queue-header",
        ),
        ui.tags.div(
            *[decision_card(row) for _, row in ordered(decisions).iterrows()],
            class_="queue-content",
        ),
        class_="decision-drawer",
        id="decision-drawer",
    )


def footer():
    return ui.tags.footer(
        ui.tags.span(meta["footer_left"], class_="footer-brand"),
        ui.tags.span("·", class_="footer-dot", aria_hidden="true"),
        ui.tags.span(meta["footer_middle"], class_="footer-mid"),
        ui.tags.span(meta["footer_right"], class_="footer-right"),
        class_="app-footer",
    )


def panel(title: str, *children, subtitle: str = "", class_name: str = ""):
    header_children = [ui.tags.h2(title)]
    if subtitle:
        header_children.append(ui.tags.span(subtitle, class_="panel-subtitle"))
    return ui.tags.section(
        ui.tags.div(*header_children, class_="panel-header"),
        *children,
        class_=f"ops-panel {class_name}".strip(),
    )


def series_points(df: pd.DataFrame, value_col: str, width: int, height: int, min_y: float, max_y: float) -> str:
    values = pd.to_numeric(df[value_col], errors="coerce").fillna(0).tolist()
    if not values:
        return ""
    span = max(max_y - min_y, 1)
    points = []
    for index, value in enumerate(values):
        x = (index / max(len(values) - 1, 1)) * width
        y = height - ((value - min_y) / span) * height
        points.append(f"{x:.2f},{y:.2f}")
    return " ".join(points)


def sparkline(df: pd.DataFrame, label_col: str, class_name: str = ""):
    values = pd.to_numeric(df["p50"], errors="coerce").fillna(0)
    min_y = min(pd.to_numeric(df["p5"], errors="coerce").min(), values.min())
    max_y = max(pd.to_numeric(df["p95"], errors="coerce").max(), values.max())
    p5 = series_points(df, "p5", 100, 36, min_y, max_y)
    p50 = series_points(df, "p50", 100, 36, min_y, max_y)
    p95 = series_points(df, "p95", 100, 36, min_y, max_y)
    return ui.tags.div(
        ui.tags.svg(
            ui.Tag("polyline", points=p95, class_="chart-line p95"),
            ui.Tag("polyline", points=p5, class_="chart-line p5"),
            ui.Tag("polyline", points=p50, class_="chart-line p50"),
            viewBox="0 0 100 40",
            preserveAspectRatio="none",
            class_="spark-svg",
        ),
        ui.tags.div(
            *[
                ui.tags.span(row[label_col])
                for _, row in df.iterrows()
            ],
            class_="spark-labels",
        ),
        class_=f"sparkline {class_name}".strip(),
    )


def forecast_chart():
    df = long_term_forecast.copy()
    min_y = 0
    max_y = pd.to_numeric(df[["p5", "p50", "p80", "p95"]].stack(), errors="coerce").max()
    p5 = series_points(df, "p5", 100, 58, min_y, max_y)
    p50 = series_points(df, "p50", 100, 58, min_y, max_y)
    p80 = series_points(df, "p80", 100, 58, min_y, max_y)
    p95 = series_points(df, "p95", 100, 58, min_y, max_y)
    band = f"{p95} {' '.join(reversed(p5.split()))}"
    axis_values = [round((max_y / 4) * step) for step in range(5)]
    label_indexes = list(range(0, len(df), max(len(df) // 9, 1)))
    return ui.tags.div(
        ui.tags.div(
            *[ui.tags.span(f"{value}k") for value in reversed(axis_values)],
            class_="chart-axis",
        ),
        ui.tags.svg(
            ui.Tag("polygon", points=band, class_="forecast-band"),
            ui.Tag("polyline", points=p80, class_="chart-line p80"),
            ui.Tag("polyline", points=p95, class_="chart-line p95"),
            ui.Tag("polyline", points=p50, class_="chart-line p50"),
            ui.Tag("polyline", points=p5, class_="chart-line p5"),
            viewBox="0 0 100 58",
            preserveAspectRatio="none",
            class_="forecast-svg",
        ),
        ui.tags.div(
            *[
                ui.tags.span(df.iloc[index]["date"])
                for index in label_indexes
            ],
            class_="forecast-labels",
        ),
        ui.tags.div(
            *[
                ui.tags.span(label, class_="legend-item text-only")
                for label in ["P5 optimistic", "P50 central", "P95 pessimistic", "P80 band", "P5–P95 envelope"]
            ],
            class_="forecast-legend",
        ),
        class_="forecast-chart",
    )


def weights_chart():
    return ui.tags.div(
        *[
            ui.tags.div(
                ui.tags.span(row["model"], class_="weight-label"),
                ui.tags.span(
                    "",
                    class_=f"weight-bar {row['tone']}",
                    style=f"--weight:{row['weight']}%;",
                ),
                class_="weight-row",
            )
            for _, row in ensemble_weights.iterrows()
        ],
        class_="weights-chart",
    )


def empty_chart(title: str):
    return ui.tags.div(ui.tags.span(title), class_="empty-state")


def bar_list(df: pd.DataFrame, label_col: str, value_col: str, max_value: float | None = None, class_name: str = ""):
    values = pd.to_numeric(df[value_col], errors="coerce").fillna(0)
    max_bar = max_value or max(values.max(), 1)
    return ui.tags.div(
        *[
            ui.tags.div(
                ui.tags.div(
                    ui.tags.span(row[label_col], class_="bar-label"),
                    ui.tags.strong(row[value_col], class_="bar-value"),
                    class_="bar-head",
                ),
                ui.tags.div(
                    ui.tags.span("", class_="bar-fill", style=f"--bar:{(float(values.iloc[i]) / max_bar) * 100:.1f}%;"),
                    class_="bar-track",
                ),
                class_=f"metric-bar {row.get('tone', '')}".strip(),
            )
            for i, (_, row) in enumerate(df.iterrows())
        ],
        class_=f"bar-list {class_name}".strip(),
    )


def live_snapshot_grid():
    return ui.tags.div(
        *[
            ui.tags.div(
                ui.tags.span(row["label"]),
                ui.tags.strong(row["value"]),
                class_=f"snapshot-cell {row['tone']}",
            )
            for _, row in ordered(executive_live_snapshot).iterrows()
        ],
        class_="snapshot-grid",
    )


def terminal_split_view():
    return ui.tags.div(
        ui.tags.div(
            *[
                ui.tags.span(
                    "",
                    class_=f"split-segment {row['tone']}",
                    style=f"--share:{row['share']}%;",
                    title=f"{row['terminal']} {row['pax']} pax",
                )
                for _, row in terminal_split.iterrows()
            ],
            class_="terminal-split-bar",
        ),
        ui.tags.div(
            *[
                ui.tags.div(
                    ui.tags.span(row["terminal"], class_="split-terminal"),
                    ui.tags.strong(f"{row['pax']} pax"),
                    ui.tags.span(f"{row['share']}%"),
                    class_="split-row",
                )
                for _, row in terminal_split.iterrows()
            ],
            class_="split-list",
        ),
        class_="terminal-split",
    )


def hourly_demand_chart():
    df = hourly_demand.copy()
    width = 100
    height = 58
    max_y = pd.to_numeric(df.drop(columns=["hour"]).stack(), errors="coerce").max()
    t1 = series_points(df.rename(columns={"security_t1": "value"}), "value", width, height, 0, max_y)
    t2 = series_points(df.rename(columns={"security_t2": "value"}), "value", width, height, 0, max_y)
    return ui.tags.div(
        ui.tags.div(
            *[ui.tags.span(f"{int(value)}") for value in [max_y, max_y * 0.75, max_y * 0.5, max_y * 0.25, 0]],
            class_="chart-axis compact",
        ),
        ui.tags.svg(
            ui.Tag("polyline", points=t1, class_="chart-line p50"),
            ui.Tag("polyline", points=t2, class_="chart-line p95"),
            viewBox="0 0 100 58",
            preserveAspectRatio="none",
            class_="demand-svg",
        ),
        ui.tags.div(*[ui.tags.span(row["hour"]) for _, row in df.iterrows()], class_="demand-labels"),
        ui.tags.div(
            ui.tags.span("T1", class_="legend-item text-only"),
            ui.tags.span("T2", class_="legend-item text-only"),
            class_="demand-legend",
        ),
        class_="demand-chart",
    )


def segment_columns():
    max_value = pd.to_numeric(executive_segments["value"], errors="coerce").max()
    return ui.tags.div(
        *[
            ui.tags.div(
                ui.tags.div(
                    "",
                    class_=f"segment-column {row['tone']}",
                    style=f"--height:{(float(row['value']) / max_value) * 100:.1f}%;",
                ),
                ui.tags.span(row["segment"]),
                ui.tags.strong(row["value"]),
                class_="segment-item",
            )
            for _, row in ordered(executive_segments).iterrows()
        ],
        class_="segment-columns",
    )


def coverage_heatmap():
    hours = [col for col in short_term_coverage.columns if col not in {"order", "touchpoint", "terminal"}]
    return ui.tags.div(
        ui.tags.div(
            ui.tags.span("TOUCHPOINT", class_="heat-label"),
            *[ui.tags.span(hour) for hour in hours],
            class_="heat-row heat-head",
        ),
        *[
            ui.tags.div(
                ui.tags.span(f"{row['touchpoint']} ({row['terminal']})", class_="heat-label"),
                *[ui.tags.span("", class_=f"heat-cell {row[hour]}", title=f"{row['touchpoint']} {hour}:00 {row[hour]}") for hour in hours],
                class_="heat-row",
            )
            for _, row in ordered(short_term_coverage).iterrows()
        ],
        class_="coverage-heatmap",
    )


def journey_flow_view():
    max_value = pd.to_numeric(journey_flow["total"], errors="coerce").max()
    return ui.tags.div(
        *[
            ui.tags.div(
                ui.tags.div(row["stage"], class_="journey-stage"),
                ui.tags.div(
                    ui.tags.span("", class_="journey-fill t1", style=f"--bar:{(float(row['t1']) / max_value) * 100:.1f}%;"),
                    ui.tags.span("", class_="journey-fill t2", style=f"--bar:{(float(row['t2']) / max_value) * 100:.1f}%;"),
                    class_="journey-track",
                ),
                ui.tags.strong(row["total"]),
                class_="journey-row",
            )
            for _, row in ordered(journey_flow).iterrows()
        ],
        class_="journey-flow",
    )


def staffing_gap_view():
    week_cols = [col for col in staffing_gap.columns if col != "role"]
    return ui.tags.div(
        ui.tags.div(
            ui.tags.span("ROLE", class_="gap-role"),
            *[ui.tags.span(col) for col in week_cols],
            class_="gap-row gap-head",
        ),
        *[
            ui.tags.div(
                ui.tags.span(row["role"], class_="gap-role"),
                *[
                    ui.tags.span(
                        row[col],
                        class_=f"gap-cell {'negative' if float(row[col]) < 0 else 'positive'}",
                    )
                    for col in week_cols
                ],
                class_="gap-row",
            )
            for _, row in staffing_gap.iterrows()
        ],
        class_="staffing-gap",
    )


def config_detail_panel(tab_label: str):
    rows = config_detail_tables[config_detail_tables["section"] == tab_label]
    if rows.empty:
        return None
    return ui.tags.div(
        data_table(
            rows,
            [
                ("col1", "ITEM"),
                ("col2", "VALUE"),
                ("col3", "SCOPE"),
                ("col4", "STATUS"),
            ],
            "config-detail-table",
        ),
        class_="config-tab-panel",
        data_tab=tab_label,
    )


def data_table(df: pd.DataFrame, columns: list[tuple[str, str]], class_name: str = ""):
    return ui.tags.table(
        ui.tags.thead(
            ui.tags.tr(*[ui.tags.th(label) for _, label in columns])
        ),
        ui.tags.tbody(
            *[
                ui.tags.tr(
                    *[ui.tags.td(row[column]) for column, _ in columns]
                )
                for _, row in df.iterrows()
            ]
        ),
        class_=f"data-table {class_name}".strip(),
    )


def executive_page():
    risk = risk_banners[risk_banners["page_id"] == "executive"].iloc[0]
    hourly_max = pd.to_numeric(hourly_demand.drop(columns=["hour"]).stack(), errors="coerce").max()
    return [
        page_kpi_grid("executive"),
        ui.tags.div(
            panel(
                "⌁ Long-term · 12-week horizon",
                sparkline(executive_weekly, "week"),
                ui.tags.div(
                    *[
                        ui.tags.div(
                            ui.tags.span(row["label"], class_="card-label"),
                            ui.tags.strong(row["value"]),
                            ui.tags.span(row["subtitle"]),
                        )
                        for _, row in ordered(executive_summary).iterrows()
                    ],
                    class_="micro-card-row",
                ),
                subtitle="FORECAST",
            ),
            panel(
                "⌁ Short-term · today's plan",
                ui.tags.div(
                    chip("D", "route-chip active"),
                    chip("D+1", "route-chip"),
                    chip("D+2", "route-chip"),
                    class_="panel-tabs",
                ),
                empty_chart("Phase 1 MIP solving (≈5 s)…"),
            ),
            panel(
                "◉ Live · ops snapshot",
                empty_chart("Loading roster…"),
                subtitle="REF 14:00",
            ),
            class_="three-panel-grid",
        ),
        ui.tags.div(
            panel(
                "Hourly security demand · today",
                ui.tags.div(
                    *[chip(label, "route-chip active" if label == "Security" else "route-chip") for label in ["Security", "Check-in", "Bag drop", "Gate / boarding", "Baggage reclaim"]],
                    class_="panel-tabs right-tabs",
                ),
                empty_chart(f"{round(hourly_max / 1000)}k"),
                class_name="wide-panel",
            ),
            panel(
                "Terminal split · estimated pax today by terminal",
                empty_chart(""),
            ),
            class_="two-panel-grid wide-left",
        ),
        ui.tags.div(
            panel("Top destinations · today", empty_chart("loading…")),
            panel("Passenger segments · today", empty_chart(""), subtitle="Daily volumes by service segment — fast-track / lounge / CBP load-shapes downstream demand."),
            panel(
                "Capacity & infrastructure",
                ui.tags.div(
                    *[
                        ui.tags.div(
                            ui.tags.span(row["item"]),
                            ui.tags.strong(row["value"]),
                            class_="capacity-row",
                        )
                        for _, row in ordered(executive_capacity).iterrows()
                    ],
                    class_="capacity-list",
                ),
            ),
            class_="three-panel-grid lower-panels",
        ),
        ui.tags.section(
            ui.tags.div(risk["icon"], class_="risk-icon"),
            ui.tags.div(
                ui.tags.strong(risk["title"]),
                ui.tags.p(risk["body"]),
            ),
            class_="risk-banner",
        ),
    ]


def long_term_page():
    return [
        page_kpi_grid("long_term", "kpi-grid four"),
        ui.tags.section(
            ui.tags.div(ui.tags.span("▣", class_="toolbar-icon"), ui.tags.span("STRATEGIC HORIZON"), class_="toolbar-label"),
            ui.tags.div(
                *[
                    chip(row["label"], "route-chip active" if is_true(row["active"]) else "route-chip")
                    for _, row in ordered(long_term_horizons).iterrows()
                ],
                class_="panel-tabs",
            ),
            ui.tags.button("⌁  Add structural what-if", class_="outline-action", type="button"),
            class_="ops-toolbar",
        ),
        panel(
            "⌁ Daily passenger forecast · ensemble P5 / P50 / P95 bands",
            forecast_chart(),
            subtitle="ensemble of SARIMA-like, Prophet-like and Holt-Winters models",
            class_name="forecast-panel",
        ),
        ui.tags.div(
            ui.tags.div(
                panel("Ensemble weights", weights_chart(), ui.tags.p("1/MAE-normalised weights across SARIMA-like, Prophet-like, and Holt-Winters models. Best model gets the largest share.", class_="panel-note")),
                panel("Shift counts · Phase-1 MIP", ui.tags.div("Awaiting Phase-1 MIP…", class_="loading-line"), subtitle="2026-05-26"),
                class_="stacked-panels",
            ),
            panel(
                "Pax journey · touchpoint flow",
                ui.tags.div(
                    ui.tags.input(type="date", value=meta["op_day"], class_="dark-input"),
                    ui.tags.select(ui.tags.option("All shifts"), class_="dark-input"),
                    class_="journey-filters",
                ),
                empty_chart("loading cascade…"),
            ),
            class_="two-panel-grid long-layout",
        ),
        panel("▣ 52-week structural staffing gap · role × week", ui.tags.div("Loading 52-week gap analysis…", class_="loading-line"), subtitle="click a cell for day-of-week × shift detail"),
    ]


def short_term_page():
    return [
        page_kpi_grid("short_term"),
        ui.tags.section(
            ui.tags.div(ui.tags.span("▣", class_="toolbar-icon"), ui.tags.span("PLANNING HORIZON"), class_="toolbar-label"),
            ui.tags.div(
                *[chip(f"{row['label']}  {row['subtitle']}", "route-chip active" if is_true(row["active"]) else "route-chip") for _, row in ordered(short_term_days).iterrows()],
                class_="panel-tabs",
            ),
            class_="ops-toolbar",
        ),
        panel("", empty_chart("Loading touchpoint demand + roster…"), class_name="short-loader"),
    ]


def workforce_page():
    return [
        page_kpi_grid("workforce", "kpi-grid four"),
        panel(
            "Role × Shift coverage",
            data_table(
                workforce_coverage,
                [
                    ("role", "ROLE"),
                    ("early", "EARLY"),
                    ("mid", "MID"),
                    ("afternoon", "AFTERNOON"),
                    ("late", "LATE"),
                    ("night", "NIGHT"),
                    ("rest", "REST"),
                    ("total", "TOTAL"),
                ],
                "coverage-table",
            ),
            subtitle="counts from /staff/roster — live seed data",
        ),
        panel("▣ Recommendation audit log", ui.tags.span("· 463 entries this session", class_="panel-inline")),
        panel(
            section_value("workforce_roster_title"),
            data_table(
                workforce_roster_sample,
                [
                    ("staff", "STAFF"),
                    ("role", "ROLE"),
                    ("home", "HOME"),
                    ("shift", "SHIFT"),
                    ("assigned", "ASSIGNED"),
                    ("window", "WINDOW"),
                ],
                "roster-table",
            ),
        ),
    ]


def occupancy_lane(row: pd.Series):
    cells = []
    for index, char in enumerate(row["pattern"][:24]):
        status = {"I": "inbound", "D": "departing", "O": "onstand"}.get(char, "idle")
        cells.append(ui.tags.span("", class_=f"occ-cell {status}", title=f"{row['stand']} · {index:02d}:00"))
    return ui.tags.div(
        ui.tags.span(row["stand"], class_="occ-stand"),
        ui.tags.div(*cells, class_="occ-cells"),
        class_="occ-row",
    )


def stands_page():
    stands_total = page_kpis[
        (page_kpis["page_id"] == "stands") & (page_kpis["label"] == "STANDS TOTAL")
    ].iloc[0]["value"]
    return [
        page_kpi_grid("stands", "kpi-grid four"),
        panel(
            "Stand occupancy — first 24 stands",
            ui.tags.div(
                ui.tags.div(ui.tags.span("stand"), ui.tags.span("00"), ui.tags.span("06"), ui.tags.span("12"), ui.tags.span("18"), ui.tags.span("24"), class_="occ-axis"),
                *[occupancy_lane(row) for _, row in stand_occupancy.iterrows()],
                class_="occupancy-chart",
            ),
            ui.tags.div(*[chip(label, "route-chip active" if label == "all" else "route-chip") for label in ["all", "T1", "T2"]], class_="panel-tabs right-tabs"),
        ),
        panel(
            f"{section_value('stands_inventory_base_title')} ({stands_total})",
            data_table(
                stand_inventory,
                [
                    ("stand", "STAND"),
                    ("terminal", "TERMINAL"),
                    ("pier", "PIER"),
                    ("type", "TYPE"),
                    ("classes", "CLASSES"),
                    ("status", "STATUS"),
                ],
                "inventory-table",
            ),
        ),
    ]


def config_page():
    return [
        ui.tags.div(
            ui.tags.button("▣  Save changes", class_="outline-action save-action", type="button"),
            class_="save-row",
        ),
        ui.tags.section(
            *[chip(row["label"], "route-chip active" if is_true(row["active"]) else "route-chip") for _, row in ordered(config_tabs).iterrows()],
            class_="config-tabs",
        ),
        panel(
            "",
            ui.tags.p("Approved shift definitions. The MIP-based shift designer and the CP-SAT roster solver both read this list — adding or removing a shift changes the next solve immediately.", class_="panel-note lead"),
            ui.tags.div(
                ui.tags.div(
                    *[ui.tags.span(label) for label in ["NAME", "START", "END", "HOURS", "OVERNIGHT", ""]],
                    class_="shift-row shift-head",
                ),
                *[
                    ui.tags.div(
                        ui.tags.input(value=row["name"], class_="config-input"),
                        ui.tags.input(value=row["start"], class_="config-input time"),
                        ui.tags.input(value=row["end"], class_="config-input time"),
                        ui.tags.input(value=row["hours"], class_="config-input hours"),
                        ui.tags.input(type="checkbox", checked=is_true(row["overnight"]), class_="config-check"),
                        ui.tags.button("remove", class_="remove-button", type="button"),
                        class_="shift-row",
                    )
                    for _, row in ordered(config_shift_library).iterrows()
                ],
                ui.tags.button("+ add shift", class_="add-button", type="button"),
                class_="shift-editor",
            ),
        ),
    ]


def executive_page():
    risk = risk_banners[risk_banners["page_id"] == "executive"].iloc[0]
    return [
        page_kpi_grid("executive"),
        ui.tags.div(
            panel(
                "⌁ Long-term · 12-week horizon",
                sparkline(executive_weekly, "week"),
                ui.tags.div(
                    *[
                        ui.tags.div(
                            ui.tags.span(row["label"], class_="card-label"),
                            ui.tags.strong(row["value"]),
                            ui.tags.span(row["subtitle"]),
                        )
                        for _, row in ordered(executive_summary).iterrows()
                    ],
                    class_="micro-card-row",
                ),
                subtitle="FORECAST",
            ),
            panel(
                "⌁ Short-term · today's plan",
                ui.tags.div(chip("D", "route-chip active"), chip("D+1", "route-chip"), chip("D+2", "route-chip"), class_="panel-tabs"),
                coverage_heatmap(),
            ),
            panel("◉ Live · ops snapshot", live_snapshot_grid(), subtitle="REF 14:00"),
            class_="three-panel-grid",
        ),
        ui.tags.div(
            panel(
                "Hourly security demand · today",
                ui.tags.div(
                    *[
                        chip(label, "route-chip active" if label == "Security" else "route-chip")
                        for label in ["Security", "Check-in", "Bag drop", "Gate / boarding", "Baggage reclaim"]
                    ],
                    class_="panel-tabs right-tabs",
                ),
                hourly_demand_chart(),
                class_name="wide-panel",
            ),
            panel("Terminal split · estimated pax today by terminal", terminal_split_view()),
            class_="two-panel-grid wide-left",
        ),
        ui.tags.div(
            panel("Top destinations · today", bar_list(executive_destinations, "destination", "pax", class_name="destinations")),
            panel(
                "Passenger segments · today",
                segment_columns(),
                subtitle="Daily volumes by service segment — fast-track / lounge / CBP load-shapes downstream demand.",
            ),
            panel(
                "Capacity & infrastructure",
                ui.tags.div(
                    *[
                        ui.tags.div(ui.tags.span(row["item"]), ui.tags.strong(row["value"]), class_="capacity-row")
                        for _, row in ordered(executive_capacity).iterrows()
                    ],
                    class_="capacity-list",
                ),
            ),
            class_="three-panel-grid lower-panels",
        ),
        ui.tags.section(
            ui.tags.div(risk["icon"], class_="risk-icon"),
            ui.tags.div(ui.tags.strong(risk["title"]), ui.tags.p(risk["body"])),
            class_="risk-banner",
        ),
    ]


def long_term_page():
    return [
        page_kpi_grid("long_term", "kpi-grid four"),
        ui.tags.section(
            ui.tags.div(ui.tags.span("▣", class_="toolbar-icon"), ui.tags.span("STRATEGIC HORIZON"), class_="toolbar-label"),
            ui.tags.div(
                *[
                    chip(row["label"], "route-chip active" if is_true(row["active"]) else "route-chip")
                    for _, row in ordered(long_term_horizons).iterrows()
                ],
                class_="panel-tabs",
            ),
            ui.tags.button("⌁  Add structural what-if", class_="outline-action", type="button"),
            class_="ops-toolbar",
        ),
        panel(
            "⌁ Daily passenger forecast · ensemble P5 / P50 / P95 bands",
            forecast_chart(),
            subtitle="ensemble of SARIMA-like, Prophet-like and Holt-Winters models",
            class_name="forecast-panel",
        ),
        ui.tags.div(
            ui.tags.div(
                panel(
                    "Ensemble weights",
                    weights_chart(),
                    ui.tags.p("1/MAE-normalised weights across SARIMA-like, Prophet-like, and Holt-Winters models. Best model gets the largest share.", class_="panel-note"),
                ),
                panel(
                    "Shift counts · Phase-1 MIP",
                    data_table(
                        long_term_shift_counts,
                        [
                            ("role", "ROLE"),
                            ("early", "EARLY"),
                            ("mid", "MID"),
                            ("afternoon", "AFTERNOON"),
                            ("late", "LATE"),
                            ("night", "NIGHT"),
                            ("total", "TOTAL"),
                        ],
                        "compact-table",
                    ),
                    subtitle=meta["op_day"],
                ),
                class_="stacked-panels",
            ),
            panel(
                "Pax journey · touchpoint flow",
                ui.tags.div(ui.tags.input(type="date", value=meta["op_day"], class_="dark-input"), ui.tags.select(ui.tags.option("All shifts"), class_="dark-input"), class_="journey-filters"),
                journey_flow_view(),
            ),
            class_="two-panel-grid long-layout",
        ),
        panel("▣ 52-week structural staffing gap · role × week", staffing_gap_view(), subtitle="click a cell for day-of-week × shift detail"),
    ]


def short_term_page():
    return [
        page_kpi_grid("short_term"),
        ui.tags.section(
            ui.tags.div(ui.tags.span("▣", class_="toolbar-icon"), ui.tags.span("PLANNING HORIZON"), class_="toolbar-label"),
            ui.tags.div(
                *[
                    chip(f"{row['label']}  {row['subtitle']}", "route-chip active" if is_true(row["active"]) else "route-chip")
                    for _, row in ordered(short_term_days).iterrows()
                ],
                class_="panel-tabs",
            ),
            class_="ops-toolbar",
        ),
        ui.tags.div(
            panel("Coverage heatmap · required vs staffed", coverage_heatmap(), subtitle="green = covered · amber = tight · red = gap"),
            panel(
                "Role plan · ranked actions",
                data_table(
                    short_term_roster_plan,
                    [
                        ("role", "ROLE"),
                        ("required", "REQUIRED"),
                        ("staffed", "STAFFED"),
                        ("gap", "GAP"),
                        ("recommendation", "RECOMMENDATION"),
                    ],
                    "short-plan-table",
                ),
            ),
            class_="two-panel-grid short-grid",
        ),
    ]


def config_page():
    return [
        ui.tags.div(ui.tags.button("▣  Save changes", class_="outline-action save-action", type="button"), class_="save-row"),
        ui.tags.section(
            *[
                ui.tags.button(
                    row["label"],
                    class_=f"chip route-chip config-tab-button {'active' if is_true(row['active']) else ''}".strip(),
                    type="button",
                    data_tab=row["label"],
                )
                for _, row in ordered(config_tabs).iterrows()
            ],
            class_="config-tabs",
        ),
        panel(
            "",
            ui.tags.p(
                "Approved shift definitions. The MIP-based shift designer and the CP-SAT roster solver both read this list - adding or removing a shift changes the next solve immediately.",
                class_="panel-note lead",
            ),
            ui.tags.div(
                ui.tags.div(*[ui.tags.span(label) for label in ["NAME", "START", "END", "HOURS", "OVERNIGHT", ""]], class_="shift-row shift-head"),
                *[
                    ui.tags.div(
                        ui.tags.input(value=row["name"], class_="config-input"),
                        ui.tags.input(value=row["start"], class_="config-input time"),
                        ui.tags.input(value=row["end"], class_="config-input time"),
                        ui.tags.input(value=row["hours"], class_="config-input hours"),
                        ui.tags.input(type="checkbox", checked=is_true(row["overnight"]), class_="config-check"),
                        ui.tags.button("remove", class_="remove-button", type="button"),
                        class_="shift-row",
                    )
                    for _, row in ordered(config_shift_library).iterrows()
                ],
                ui.tags.button("+ add shift", class_="add-button", type="button"),
                class_="shift-editor config-tab-panel active",
                data_tab="Shift library",
            ),
            *[
                config_detail_panel(row["label"])
                for _, row in ordered(config_tabs).iterrows()
                if row["label"] != "Shift library"
            ],
        ),
    ]


def control_tower_page():
    return [
        ui.output_ui("kpi_cards"),
        ui.tags.section(
            ui.tags.div(
                ui.tags.label("TOUCHPOINT FOCUS", class_="touchpoint-label", for_="touchpoint"),
                ui.input_select(
                    "touchpoint",
                    "",
                    choices=touchpoint_choices,
                    selected=selected_touchpoint_id(),
                ),
                class_="touchpoint-control",
            ),
            ui.output_ui("touchpoint_cards"),
            class_="focus-layout",
        ),
        time_bar(),
        ui.output_ui("airport_map"),
        decision_drawer(),
    ]


def page_body(page_id: str):
    if page_id == "executive":
        return executive_page()
    if page_id == "long_term":
        return long_term_page()
    if page_id == "short_term":
        return short_term_page()
    if page_id == "workforce":
        return workforce_page()
    if page_id == "stands":
        return stands_page()
    if page_id == "config":
        return config_page()
    return control_tower_page()


def build_app_ui(page_id: str):
    page = page_row(page_id)
    return ui.page_fluid(
        ui.tags.head(
            ui.tags.meta(name="theme-color", content="#002A57"),
            ui.include_css(APP_DIR / "www" / "styles.css"),
            ui.include_js(APP_DIR / "www" / "app.js"),
        ),
        ui.tags.div(
            top_bar(),
            nav_bar(page_id),
            ui.tags.main(
                hero(page),
                *page_body(page_id),
                class_=f"content {page['page_class']}",
            ),
            footer(),
            class_="app-shell",
        ),
        title=meta["site_title"],
        class_=page["page_class"],
    )


def server(input, output, session):
    @reactive.calc
    def timeline_step():
        try:
            value = input.timeline()
        except Exception:
            value = None
        return timeline_step_from_value(value)

    @reactive.calc
    def current_bucket_dt():
        return bucket_dt_for_step(timeline_step())

    @reactive.calc
    def current_bucket_iso():
        return bucket_iso_for_step(timeline_step())

    @reactive.calc
    def selected_touchpoint():
        selected = input.touchpoint()
        rows = touchpoints[touchpoints["id"] == selected]
        if rows.empty:
            rows = touchpoints[touchpoints["id"] == selected_touchpoint_id()]
        return rows.iloc[0]

    @output
    @render.ui
    def kpi_cards():
        return ui.tags.section(
            *[
                kpi_card(row)
                for row in control_kpi_rows(current_bucket_iso(), current_bucket_dt())
            ],
            class_="kpi-grid",
        )

    @output
    @render.ui
    def touchpoint_cards():
        row = selected_touchpoint()
        cards = focus_card_rows(row["id"], current_bucket_iso(), current_bucket_dt())
        return ui.tags.div(
            *[
                touchpoint_metric(
                    card["title"],
                    card["value"],
                    card["subtitle"],
                    card["tone"],
                    card["icon"],
                )
                for card in cards
            ],
            class_="focus-card-grid",
        )

    @output
    @render.ui
    def time_buttons():
        step = timeline_step()
        return ui.tags.div(
            *[
                ui.tags.button(
                    row["label"],
                    class_=f"time-mark {'active' if as_int(row['value']) == step else ''}".strip(),
                    type="button",
                    data_value=row["value"],
                    data_label=row["label"],
                )
                for _, row in ordered(time_marks).iterrows()
            ],
            class_="time-marks",
        )

    @output
    @render.ui
    def airport_map():
        return airport_map_view(
            input.touchpoint(),
            dynamic_zone_rows(current_bucket_iso(), current_bucket_dt()),
        )


def make_shiny_app(page_id: str) -> App:
    return App(build_app_ui(page_id), server, static_assets=APP_DIR / "www")


async def redirect_to_control_tower(request):
    return RedirectResponse(url="/control-tower/")


async def redirect_to_config(request):
    return RedirectResponse(url="/config/")


mounted_routes = [
    Mount(row["route"], app=make_shiny_app(row["page_id"]))
    for _, row in ordered(pages).iterrows()
]


app = Starlette(
    routes=[
        Route("/", redirect_to_control_tower),
        Route("/configuration", redirect_to_config),
        *mounted_routes,
    ],
    middleware=[
        Middleware(ProxyHeaderMiddleware)
    ]
)
