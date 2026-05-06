"""Aggregates for admin dashboard charts."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, func, select

from app.extensions import db
from app.models import ClientApiKey, KhqrPayment, RequestLog
from app.persistence import db_enabled


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def _daterange_labels(days: int) -> list[str]:
    end = _utc_today()
    start = end - timedelta(days=days - 1)
    out = []
    d = start
    while d <= end:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def dashboard_charts(days: int = 14) -> dict:
    if not db_enabled():
        return {
            "logs_by_day": {"labels": [], "values": []},
            "status_mix": {"items": []},
            "khqr_by_day": {"labels": [], "values": []},
        }

    labels = _daterange_labels(days)
    label_set = set(labels)
    since_dt = datetime.combine(
        date.fromisoformat(labels[0]),
        datetime.min.time(),
        tzinfo=timezone.utc,
    )

    log_day = func.date(RequestLog.created_at).label("log_day")
    log_rows = (
        db.session.query(log_day, func.count(RequestLog.id))
        .filter(RequestLog.created_at >= since_dt)
        .group_by(log_day)
        .all()
    )
    log_map: dict[str, int] = defaultdict(int)
    for dval, cnt in log_rows:
        key = str(dval) if dval else ""
        if key in label_set:
            log_map[key] = int(cnt)

    # HTTP status distribution (window)
    status_rows = (
        db.session.query(RequestLog.status_code, func.count(RequestLog.id))
        .filter(RequestLog.created_at >= since_dt)
        .group_by(RequestLog.status_code)
        .all()
    )
    status_items = [
        {"name": str(code), "value": int(cnt)} for code, cnt in status_rows
    ]
    status_items.sort(key=lambda x: -x["value"])

    khqr_day = func.date(KhqrPayment.created_at).label("khqr_day")
    khqr_rows = (
        db.session.query(khqr_day, func.count(KhqrPayment.id))
        .filter(KhqrPayment.created_at >= since_dt)
        .group_by(khqr_day)
        .all()
    )
    khqr_map: dict[str, int] = defaultdict(int)
    for dval, cnt in khqr_rows:
        key = str(dval) if dval else ""
        if key in label_set:
            khqr_map[key] = int(cnt)

    return {
        "logs_by_day": {
            "labels": labels,
            "values": [log_map.get(lb, 0) for lb in labels],
        },
        "status_mix": {"items": status_items[:12]},
        "khqr_by_day": {
            "labels": labels,
            "values": [khqr_map.get(lb, 0) for lb in labels],
        },
    }


def _short_day_label(iso_date: str) -> str:
    try:
        d = date.fromisoformat(iso_date)
    except ValueError:
        return iso_date
    return d.strftime("%b %d")


def project_request_logs_by_day(app_id: int, days: int = 7) -> dict:
    """Request counts per day for one project (via its API keys), last `days` days UTC."""
    empty_labels = _daterange_labels(days)
    empty = {
        "labels_iso": empty_labels,
        "values": [0] * len(empty_labels),
        "display_labels": [_short_day_label(lb) for lb in empty_labels],
    }
    if not db_enabled():
        return empty

    key_ids = [
        r[0]
        for r in db.session.execute(
            select(ClientApiKey.id).where(ClientApiKey.app_id == app_id)
        ).all()
    ]
    if not key_ids:
        return empty

    labels = _daterange_labels(days)
    label_set = set(labels)
    since_dt = datetime.combine(
        date.fromisoformat(labels[0]),
        datetime.min.time(),
        tzinfo=timezone.utc,
    )

    log_day = func.date(RequestLog.created_at).label("log_day")
    log_rows = (
        db.session.query(log_day, func.count(RequestLog.id))
        .filter(
            RequestLog.created_at >= since_dt,
            RequestLog.api_key_id.in_(key_ids),
        )
        .group_by(log_day)
        .all()
    )
    log_map: dict[str, int] = defaultdict(int)
    for dval, cnt in log_rows:
        key = str(dval) if dval else ""
        if key in label_set:
            log_map[key] = int(cnt)

    return {
        "labels_iso": labels,
        "values": [log_map.get(lb, 0) for lb in labels],
        "display_labels": [_short_day_label(lb) for lb in labels],
    }


def project_logs_monitoring(key_ids: list[int], hours: int = 24) -> dict:
    """
    Last-window aggregates for developer API logs (Grafana-style dashboard).
    Hourly request rate, status mix, totals — filtered by API key ids.
    """
    now = datetime.now(timezone.utc)
    current_hour = now.replace(minute=0, second=0, microsecond=0)
    bucket_dts = [current_hour - timedelta(hours=i) for i in range(hours - 1, -1, -1)]

    def _empty_axis() -> tuple[list[str], list[int]]:
        cats: list[str] = []
        vals = [0] * len(bucket_dts)
        prev_date = None
        for b in bucket_dts:
            d = b.date()
            if prev_date is None or d != prev_date:
                cats.append(b.strftime("%b %d %H:00"))
                prev_date = d
            else:
                cats.append(b.strftime("%H:00"))
        return cats, vals

    empty_axis_cats, empty_axis_vals = _empty_axis()
    empty = {
        "chart_categories": empty_axis_cats,
        "chart_values": empty_axis_vals,
        "status_items": [],
        "total_window": 0,
        "errors_window": 0,
        "avg_latency_ms": 0.0,
        "success_rate": 0.0,
        "window_hours": hours,
    }
    if not db_enabled() or not key_ids:
        return empty

    since = now - timedelta(hours=hours)

    dialect = db.engine.dialect.name
    if dialect == "postgresql":
        hour_bucket = func.date_trunc("hour", RequestLog.created_at)
    else:
        hour_bucket = func.strftime("%Y-%m-%d %H", RequestLog.created_at)

    base_where = and_(
        RequestLog.created_at >= since,
        RequestLog.api_key_id.in_(key_ids),
    )

    log_rows = (
        db.session.query(hour_bucket, func.count(RequestLog.id))
        .filter(base_where)
        .group_by(hour_bucket)
        .order_by(hour_bucket)
        .all()
    )

    def hour_key_from_row(val) -> str:
        if isinstance(val, datetime):
            u = val if val.tzinfo else val.replace(tzinfo=timezone.utc)
            return u.astimezone(timezone.utc).strftime("%Y-%m-%d %H")
        return str(val).strip()

    rate_map: dict[str, int] = {}
    for bval, cnt in log_rows:
        rate_map[hour_key_from_row(bval)] = int(cnt)

    chart_categories: list[str] = []
    chart_values: list[int] = []
    prev_date = None
    for b in bucket_dts:
        k = b.strftime("%Y-%m-%d %H")
        d = b.date()
        if prev_date is None or d != prev_date:
            chart_categories.append(b.strftime("%b %d %H:00"))
            prev_date = d
        else:
            chart_categories.append(b.strftime("%H:00"))
        chart_values.append(rate_map.get(k, 0))

    status_rows = (
        db.session.query(RequestLog.status_code, func.count(RequestLog.id))
        .filter(base_where)
        .group_by(RequestLog.status_code)
        .all()
    )
    status_items = [{"code": int(c), "count": int(n)} for c, n in status_rows]
    status_items.sort(key=lambda x: -x["count"])

    total = int(
        db.session.scalar(select(func.count(RequestLog.id)).where(base_where)) or 0
    )
    errors = int(
        db.session.scalar(
            select(func.count(RequestLog.id)).where(
                base_where,
                RequestLog.status_code >= 400,
            )
        )
        or 0
    )
    avg_lat = db.session.scalar(
        select(func.avg(RequestLog.duration_ms)).where(base_where)
    )
    avg_lat_f = round(float(avg_lat), 1) if avg_lat is not None else 0.0
    success_rate = round(100.0 * (total - errors) / total, 1) if total else 0.0

    return {
        "chart_categories": chart_categories,
        "chart_values": chart_values,
        "status_items": status_items,
        "total_window": total,
        "errors_window": errors,
        "avg_latency_ms": avg_lat_f,
        "success_rate": success_rate,
        "window_hours": hours,
    }


def admin_logs_monitoring(
    hours: int = 24, *, filter_key_ids: list[int] | None = None
) -> dict:
    """
    All-traffic aggregates for the admin audit-log Grafana-style dashboard.
    Returns per-hour time-series for rate, latency, status classes, error rate,
    plus method breakdown and top-8 paths.

    When ``filter_key_ids`` is set (including an empty list), only rows whose
    ``api_key_id`` is in that set are included. ``None`` means no key filter
    (site-wide traffic).
    """
    now = datetime.now(timezone.utc)
    current_hour = now.replace(minute=0, second=0, microsecond=0)
    bucket_dts = [current_hour - timedelta(hours=i) for i in range(hours - 1, -1, -1)]

    # Build human-readable category labels (show date when day changes)
    chart_categories: list[str] = []
    prev_date = None
    for b in bucket_dts:
        d = b.date()
        if prev_date is None or d != prev_date:
            chart_categories.append(b.strftime("%b %d %H:00"))
            prev_date = d
        else:
            chart_categories.append(b.strftime("%H:00"))

    _zeros = [0] * hours
    empty: dict = {
        "chart_categories": chart_categories,
        "chart_rate_values": list(_zeros),
        "chart_latency_values": [0.0] * hours,
        "chart_status_2xx": list(_zeros),
        "chart_status_3xx": list(_zeros),
        "chart_status_4xx": list(_zeros),
        "chart_status_5xx": list(_zeros),
        "chart_error_rate": [0.0] * hours,
        "method_items": [],
        "top_paths": [],
        "status_items": [],
        "total_window": 0,
        "errors_window": 0,
        "avg_latency_ms": 0.0,
        "success_rate": 0.0,
        "window_hours": hours,
    }

    if not db_enabled():
        return empty

    if filter_key_ids is not None and not filter_key_ids:
        return empty

    since = now - timedelta(hours=hours)

    dialect = db.engine.dialect.name
    if dialect == "postgresql":
        hour_bucket = func.date_trunc("hour", RequestLog.created_at)
    else:
        hour_bucket = func.strftime("%Y-%m-%d %H", RequestLog.created_at)

    time_filter = RequestLog.created_at >= since
    base_where = (
        and_(time_filter, RequestLog.api_key_id.in_(filter_key_ids))
        if filter_key_ids is not None
        else time_filter
    )

    def _hour_key(val) -> str:
        if isinstance(val, datetime):
            u = val if val.tzinfo else val.replace(tzinfo=timezone.utc)
            return u.astimezone(timezone.utc).strftime("%Y-%m-%d %H")
        return str(val).strip()[:13]

    # ── 1. Per-hour × status_code  (one query covers rate + status breakdown)
    sc_rows = (
        db.session.query(hour_bucket, RequestLog.status_code, func.count(RequestLog.id))
        .filter(base_where)
        .group_by(hour_bucket, RequestLog.status_code)
        .all()
    )

    # Build: {hour_key: {status_code: count}}
    hour_sc: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for bval, sc, cnt in sc_rows:
        hour_sc[_hour_key(bval)][int(sc)] += int(cnt)

    # ── 2. Per-hour avg latency
    lat_rows = (
        db.session.query(hour_bucket, func.avg(RequestLog.duration_ms))
        .filter(base_where)
        .group_by(hour_bucket)
        .all()
    )
    hour_lat: dict[str, float] = {
        _hour_key(bval): float(avg or 0) for bval, avg in lat_rows
    }

    # ── 3. Method breakdown
    method_rows = (
        db.session.query(RequestLog.method, func.count(RequestLog.id))
        .filter(base_where)
        .group_by(RequestLog.method)
        .order_by(func.count(RequestLog.id).desc())
        .all()
    )

    # ── 4. Top 8 paths
    path_rows = (
        db.session.query(RequestLog.path, func.count(RequestLog.id))
        .filter(base_where)
        .group_by(RequestLog.path)
        .order_by(func.count(RequestLog.id).desc())
        .limit(8)
        .all()
    )

    # ── Assemble time-series vectors
    rate_vals, lat_vals = [], []
    s2xx_vals, s3xx_vals, s4xx_vals, s5xx_vals, err_rate_vals = [], [], [], [], []

    for b in bucket_dts:
        k = b.strftime("%Y-%m-%d %H")
        sc_map = hour_sc.get(k, {})
        total_h = sum(sc_map.values())
        s2xx = sum(v for c, v in sc_map.items() if 200 <= c < 300)
        s3xx = sum(v for c, v in sc_map.items() if 300 <= c < 400)
        s4xx = sum(v for c, v in sc_map.items() if 400 <= c < 500)
        s5xx = sum(v for c, v in sc_map.items() if c >= 500)
        errors_h = s4xx + s5xx
        rate_vals.append(total_h)
        lat_vals.append(round(hour_lat.get(k, 0.0), 1))
        s2xx_vals.append(s2xx)
        s3xx_vals.append(s3xx)
        s4xx_vals.append(s4xx)
        s5xx_vals.append(s5xx)
        err_rate_vals.append(round(errors_h / total_h * 100, 1) if total_h else 0.0)

    total_w = sum(rate_vals)
    errors_w = sum(s4xx_vals) + sum(s5xx_vals)
    non_zero_lats = [v for v in lat_vals if v > 0]
    avg_lat = round(sum(non_zero_lats) / len(non_zero_lats), 1) if non_zero_lats else 0.0
    success_rate = round((total_w - errors_w) / total_w * 100, 1) if total_w else 0.0

    # All-status items (for donut / bar)
    all_sc: dict[int, int] = defaultdict(int)
    for sc_map in hour_sc.values():
        for code, cnt in sc_map.items():
            all_sc[code] += cnt
    status_items = sorted(
        [{"code": c, "count": n} for c, n in all_sc.items()],
        key=lambda x: -x["count"],
    )

    return {
        "chart_categories": chart_categories,
        "chart_rate_values": rate_vals,
        "chart_latency_values": lat_vals,
        "chart_status_2xx": s2xx_vals,
        "chart_status_3xx": s3xx_vals,
        "chart_status_4xx": s4xx_vals,
        "chart_status_5xx": s5xx_vals,
        "chart_error_rate": err_rate_vals,
        "method_items": [{"name": m or "?", "count": int(c)} for m, c in method_rows],
        "top_paths": [{"path": p or "/", "count": int(c)} for p, c in path_rows],
        "status_items": status_items,
        "total_window": total_w,
        "errors_window": errors_w,
        "avg_latency_ms": avg_lat,
        "success_rate": success_rate,
        "window_hours": hours,
    }
