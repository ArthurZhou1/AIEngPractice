#!/usr/bin/env python3
"""Render a travel plan JSON into one self-contained interactive HTML page.

Usage:
    python3 scripts/render.py plan.json -o index.html

Python standard library only. No network, no CDN: the output works offline.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote_plus

CATEGORIES = [
    ("long_transport", "长途交通", "#0f766e"),
    ("transport", "市内交通", "#2563eb"),
    ("stay", "住宿", "#7c3aed"),
    ("food", "餐饮", "#ea580c"),
    ("tickets", "门票活动", "#059669"),
    ("shopping", "购物", "#db2777"),
    ("other", "其他", "#64748b"),
]
CAT_LABEL = {k: v for k, v, _ in CATEGORIES}
CAT_COLOR = {k: c for k, _, c in CATEGORIES}


def esc(x):
    return html.escape(str(x if x is not None else ""), quote=True)


def money(amount, currency):
    if amount is None:
        return "—"
    if float(amount) == int(amount):
        return f"{currency}{int(amount):,}"
    return f"{currency}{amount:,.2f}"


def map_url(place, destination):
    q = quote_plus(f"{place} {destination}".strip())
    return f"https://www.google.com/maps/search/?api=1&query={q}"


MODE_ICON = {
    "飞机": "✈️", "航班": "✈️", "新干线": "🚄", "火车": "🚆", "高铁": "🚄",
    "巴士": "🚌", "大巴": "🚌", "自驾": "🚗", "渡轮": "⛴️", "轮渡": "⛴️",
}
LEG_KIND_LABEL = {"outbound": "去程", "intercity": "城际", "return": "返程"}


TODO_CAT_COLOR = {
    "机票": "#0f766e", "住宿": "#7c3aed", "门票预约": "#059669",
    "餐厅预约": "#ea580c", "签证证件": "#dc2626", "交通票": "#2563eb",
    "其他": "#64748b",
}
PRIORITY_RANK = {"高": 0, "中": 1, "低": 2}


def todo_lead_days(todo):
    """How many days before departure this should be done (bigger = earlier).
    From due_days_before, else parsed from due text like 出发前 30 天/2 周/1 个月."""
    if todo.get("due_days_before") is not None:
        try:
            return float(todo["due_days_before"])
        except (TypeError, ValueError):
            pass
    due = str(todo.get("due") or "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(天|周|星期|个月|月)", due)
    if m:
        n = float(m.group(1))
        unit = m.group(2)
        return n * {"天": 1, "周": 7, "星期": 7, "个月": 30, "月": 30}[unit]
    if "出发前" in due or "提前" in due:
        return 7.0
    return 0.0


def sorted_todos(plan):
    """Earliest deadline first (largest lead time), then priority 高>中>低.
    Items with a concrete due_date sort by that date ahead of lead-time items
    only when no lead time is given."""
    todos = [t for t in (plan.get("todos") or []) if isinstance(t, dict) and t.get("title")]
    def key(t):
        lead = todo_lead_days(t)
        return (-lead, PRIORITY_RANK.get(str(t.get("priority") or "中"), 1))
    return sorted(todos, key=key)



# --- time conflicts (static/no-JS mirror of the page JS) ---
BUFFER_MIN = {"飞机": 60, "航班": 60, "新干线": 30, "火车": 30, "高铁": 30,
              "巴士": 30, "大巴": 30, "渡轮": 45, "轮渡": 45, "自驾": 0}

def parse_time(v):
    m = re.search(r"(\d{1,2}):(\d{2})", str(v or ""))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return h * 60 + mi if h <= 23 and mi <= 59 else None

def fmt_time(mins):
    mins = int(round(mins)) % 1440
    return f"{mins // 60:02d}:{mins % 60:02d}"

def item_span(item):
    start = parse_time(item.get("time"))
    if start is None:
        return None
    end = parse_time(item.get("end_time"))
    dur = item.get("duration_min")
    dur = float(dur) if dur is not None else (end - start if end is not None else 60)
    if dur <= 0:
        dur = 60
    if end is None or end <= start:
        end = start + dur
    return start, end

def leg_day_index(leg, plan):
    if leg.get("day_index") is not None:
        return int(leg["day_index"])
    m = re.search(r"第\s*(\d+)\s*天", str(leg.get("date") or ""))
    if m:
        return int(m.group(1)) - 1
    for i, day in enumerate(plan.get("days", [])):
        if leg.get("date") and day.get("date") == leg["date"]:
            return i
    return -1

def compute_conflicts(plan):
    days = plan.get("days", [])
    out = [[] for _ in days]
    for d, day in enumerate(days):
        warns = out[d]
        spans = []
        for i, it in enumerate(day.get("items", [])):
            sp = item_span(it)
            if sp:
                spans.append((sp[0], sp[1], i, it))
        for k in range(1, len(spans)):
            if spans[k][0] < spans[k-1][0]:
                warns.append({"level": "warn", "items": [spans[k][2]],
                    "message": f"⚠️ 「{spans[k][3].get('name','')}」是 {fmt_time(spans[k][0])}，排在更晚的安排后面，顺序可能乱了"})
        ordered = sorted(spans)
        for k in range(1, len(ordered)):
            if ordered[k][0] < ordered[k-1][1]:
                warns.append({"level": "error", "items": [ordered[k-1][2], ordered[k][2]],
                    "message": f"⚠️ {fmt_time(ordered[k][0])}「{ordered[k][3].get('name','')}」和 {fmt_time(ordered[k-1][0])}「{ordered[k-1][3].get('name','')}」时间重叠了（前一个要到 {fmt_time(ordered[k-1][1])} 才结束）"})
        total_min = sum(e - st for st, e, _, _ in spans)
        if total_min > 14 * 60:
            warns.append({"level": "warn", "items": [],
                "message": f"⚠️ 这一天安排了约 {total_min/60:.1f} 小时，太满了，容易累垮，考虑挪走一两个安排"})
        seg = {"start": None, "prev": None}
        def check_seg(end_at):
            if seg["start"] is not None and end_at is not None and end_at - seg["start"] > 5 * 60:
                warns.append({"level": "warn", "items": [],
                    "message": f"⚠️ {fmt_time(seg['start'])} 到 {fmt_time(end_at)} 连续 {(end_at-seg['start'])/60:.1f} 小时没吃饭也没休息，中间加顿饭或歇一歇吧"})
        for st, e, i, it in ordered:
            if it.get("category") == "food":
                check_seg(st); seg["start"] = e
            else:
                if seg["start"] is None:
                    seg["start"] = st
                elif seg["prev"] is not None and st - seg["prev"] >= 45:
                    check_seg(seg["prev"]); seg["start"] = st
            seg["prev"] = e
        check_seg(seg["prev"] if seg["prev"] is not None else seg["start"])
        for li, leg in enumerate(transport_legs(plan)):
            if leg_day_index(leg, plan) != d:
                continue
            dep = parse_time(leg.get("depart_time") or leg.get("time"))
            if dep is None:
                continue
            arr = parse_time(leg.get("arrive_time"))
            buf = BUFFER_MIN.get(leg.get("mode"), 30)
            station = "机场" if leg.get("mode") in ("飞机", "航班") else ("码头" if leg.get("mode") in ("渡轮", "轮渡") else "车站")
            leg_name = f"{fmt_time(dep)} 的{leg.get('mode','交通')}（{leg.get('from','')}→{leg.get('to','')}）"
            for st, e, i, it in spans:
                name = it.get("name", "")
                if arr is not None and st < arr and e > dep:
                    warns.append({"level": "error", "items": [i], "leg": li,
                        "message": f"⚠️ {fmt_time(st)}「{name}」和 {leg_name}撞上了，那个时间正在路上"})
                elif st < dep and e > dep - buf:
                    warns.append({"level": "error", "items": [i], "leg": li,
                        "message": f"⚠️ {fmt_time(st)}「{name}」和 {leg_name}太近了，至少提前 {buf} 分钟到{station}，来不及"})
                elif arr is not None and arr <= st < arr + buf:
                    warns.append({"level": "warn", "items": [i], "leg": li,
                        "message": f"⚠️ {fmt_time(st)}「{name}」离 {fmt_time(arr)} 到达{leg.get('to','')}太近，刚到先留 {buf} 分钟放行李、缓一缓"})
    return out


def trip_info(plan):
    """Normalize trip metadata. New schema: plan['trip']; old plans use
    top-level destination/budget_total/currency/travelers/dates."""
    trip = plan.get("trip") or {}
    cities = []
    for c in trip.get("destinations") or trip.get("cities") or []:
        if isinstance(c, str):
            cities.append({"name": c})
        elif isinstance(c, dict) and c.get("name"):
            cities.append(c)
    if not cities and plan.get("destination"):
        cities = [{"name": plan["destination"]}]
    return {
        "origin": trip.get("origin") or plan.get("origin", ""),
        "cities": cities,
        "travelers": trip.get("travelers", plan.get("travelers", "")),
        "budget": trip.get("budget_total", plan.get("budget_total")),
        "currency": trip.get("currency") or plan.get("currency", "¥"),
        "dates": trip.get("dates") or plan.get("dates", ""),
        "preferences": trip.get("preferences") or plan.get("preferences", ""),
    }


def transport_legs(plan):
    return plan.get("transport_legs") or plan.get("transport") or []


def collect_costs(plan):
    """Return (by_category dict, total). Costs live on items, lodging, and
    long-distance transport legs (长途交通, separate from 市内交通)."""
    by_cat = {k: 0.0 for k, _, _ in CATEGORIES}
    for day in plan.get("days", []):
        for item in day.get("items", []):
            cost = item.get("cost") or 0
            cat = item.get("category", "other")
            if cat not in by_cat:
                cat = "other"
            by_cat[cat] += float(cost)
    for stay in plan.get("lodging", []):
        by_cat["stay"] += float(stay.get("total_cost") or 0)
    for leg in transport_legs(plan):
        by_cat["long_transport"] += float(leg.get("cost") or 0)
    return by_cat, sum(by_cat.values())


CSS_EDIT = '\n.toolbar{display:flex;gap:8px;flex-wrap:wrap;align-items:center}\n.tool-btn{border:1px solid #0f766e;background:#0f766e;color:#fff;border-radius:999px;padding:8px 16px;cursor:pointer;font-size:15px}\n.tool-btn.secondary{background:#fff;color:#0f766e}\n.tool-btn:active{transform:scale(.98)}\n#edit-status{color:#4b5563;font-size:14px}\n.edit-input{border:1px solid #d1d5db;border-radius:8px;padding:6px 8px;font-size:15px;background:#fffdf5;min-width:0}\n.edit-input:focus{outline:2px solid #5eead4;border-color:#0f766e}\n.edit-input.grow{flex:1}\n.time-input{width:64px}\n.cost-wrap{display:flex;align-items:center;gap:2px;margin-left:auto;color:#ea580c;font-weight:600}\n.cost-input{width:92px;text-align:right}\n.due-input{width:132px;margin-left:auto}\n.edit-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px}\n.edit-grid label{display:flex;flex-direction:column;gap:3px;font-size:13px;color:#6b7280}\n.row-btns{display:flex;gap:6px;margin-top:8px;flex-wrap:wrap}\n.mini-btn{border:1px solid #d1d5db;background:#fff;border-radius:999px;padding:3px 12px;cursor:pointer;font-size:13px}\n.mini-btn.danger{color:#b91c1c;border-color:#fecaca}\n.add-btn{border:1px dashed #0f766e;color:#0f766e;background:#f0fdfa;border-radius:999px;padding:7px 16px;cursor:pointer;font-size:14px;margin-top:10px}\n.edit-check{display:flex;align-items:center;gap:6px}\n.conflict-banner{border-radius:10px;padding:10px 14px;margin:10px 0;font-size:14px}\n.conflict-banner.error{background:#fef2f2;border:1px solid #fecaca;color:#991b1b}\n.conflict-banner.warn{background:#fffbeb;border:1px solid #fde68a;color:#92400e}\n.conflict-banner p{margin:4px 0}\n.item.conflict{outline:2px solid #dc2626;outline-offset:-2px;border-radius:10px;background:#fef2f2}\n.item.warn-item{outline:2px solid #f59e0b;outline-offset:-2px;border-radius:10px;background:#fffbeb}\n.tab .warn-badge{display:inline-block;background:#dc2626;color:#fff;border-radius:999px;font-size:12px;padding:0 7px;margin-left:6px;vertical-align:2px}\n.tab .warn-badge.amber{background:#f59e0b}\n.tab .today-badge{display:inline-block;background:#059669;color:#fff;border-radius:999px;font-size:12px;padding:0 7px;margin-left:6px}\n.leg-warn{color:#b91c1c;font-weight:700}\n.day-edit{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}\n.day-edit label{display:flex;flex-direction:column;gap:3px;font-size:13px;color:#6b7280}\n.move-wrap{display:inline-flex;align-items:center;gap:4px;font-size:13px;color:#4b5563}\n#toast{position:fixed;left:50%;transform:translateX(-50%);bottom:22px;background:#111827;color:#fff;border-radius:999px;padding:10px 18px;display:none;gap:14px;align-items:center;z-index:50;box-shadow:0 6px 20px rgba(0,0,0,.25);font-size:14px}\n#toast button{background:none;border:none;color:#5eead4;font-weight:700;cursor:pointer;font-size:14px}\n#save-plan.dirty{box-shadow:0 0 0 3px #fde68a}\n.empty-day{color:#6b7280;background:#f6f7f9;border-radius:10px;padding:14px;text-align:center}\nbody.editing .item,body.editing .todo{background:#fffdf5;border-radius:10px;padding-left:8px;padding-right:8px}\n@media (max-width:560px){.edit-grid{grid-template-columns:1fr}.bar-amt{flex-basis:110px}.due-input{margin-left:0}}\n'

JS_PAGE = r'''
'use strict';
/* travel-plan-skill: in-page editing. Vanilla JS, offline, no CDN.
   State = {plan, packChecked[]}; persisted to localStorage per trip.
   Pure helpers are exported for Node tests; DOM init only runs in browser. */
var CATEGORIES = [
  ['long_transport', '长途交通', '#0f766e'],
  ['transport', '市内交通', '#2563eb'],
  ['stay', '住宿', '#7c3aed'],
  ['food', '餐饮', '#ea580c'],
  ['tickets', '门票活动', '#059669'],
  ['shopping', '购物', '#db2777'],
  ['other', '其他', '#64748b']
];
var CAT_LABEL = {}, CAT_COLOR = {};
CATEGORIES.forEach(function (c) { CAT_LABEL[c[0]] = c[1]; CAT_COLOR[c[0]] = c[2]; });
var MODE_ICON = {'飞机':'✈️','航班':'✈️','新干线':'🚄','火车':'🚆','高铁':'🚄','巴士':'🚌','大巴':'🚌','自驾':'🚗','渡轮':'⛴️','轮渡':'⛴️'};
var LEG_KIND = {outbound: '去程', intercity: '城际', return: '返程'};
var TODO_COLOR = {'机票':'#0f766e','住宿':'#7c3aed','门票预约':'#059669','餐厅预约':'#ea580c','签证证件':'#dc2626','交通票':'#2563eb','其他':'#64748b'};
var PRIO_RANK = {'高': 0, '中': 1, '低': 2};

function esc(x) {
  return String(x == null ? '' : x).replace(/[&<>"']/g, function (ch) {
    return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch];
  });
}
function clone(x) { return JSON.parse(JSON.stringify(x)); }
function num(x) { var n = parseFloat(x); return isFinite(n) ? n : 0; }
function money(amount, currency) {
  if (amount == null || amount === '') return '—';
  var n = num(amount);
  var s = (Math.round(n) === n) ? Math.round(n).toLocaleString('en-US')
                                 : n.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  return currency + s;
}
function mapUrl(place, dest) {
  return 'https://www.google.com/maps/search/?api=1&query=' +
    encodeURIComponent((String(place || '') + ' ' + String(dest || '')).trim()).replace(/%20/g, '+');
}
function tripInfo(plan) {
  var trip = plan.trip || {}, cities = [];
  (trip.destinations || trip.cities || []).forEach(function (c) {
    if (typeof c === 'string') cities.push({name: c});
    else if (c && c.name) cities.push(c);
  });
  if (!cities.length && plan.destination) cities = [{name: plan.destination}];
  return {
    origin: trip.origin || plan.origin || '',
    cities: cities,
    travelers: (trip.travelers != null ? trip.travelers : (plan.travelers || '')),
    budget: (trip.budget_total != null ? trip.budget_total : plan.budget_total),
    currency: trip.currency || plan.currency || '¥',
    dates: trip.dates || plan.dates || ''
  };
}
function legsOf(plan) { return plan.transport_legs || plan.transport || []; }
function computeCosts(plan) {
  var byCat = {}, total = 0;
  CATEGORIES.forEach(function (c) { byCat[c[0]] = 0; });
  (plan.days || []).forEach(function (day) {
    (day.items || []).forEach(function (it) {
      var cat = byCat.hasOwnProperty(it.category) ? it.category : 'other';
      byCat[cat] += num(it.cost);
    });
  });
  (plan.lodging || []).forEach(function (s) { byCat.stay += num(s.total_cost); });
  legsOf(plan).forEach(function (l) { byCat.long_transport += num(l.cost); });
  CATEGORIES.forEach(function (c) { total += byCat[c[0]]; });
  return {byCat: byCat, total: total};
}
function leadDays(todo) {
  if (todo.due_days_before != null && isFinite(parseFloat(todo.due_days_before)))
    return parseFloat(todo.due_days_before);
  var due = String(todo.due || '');
  var m = due.match(/(\d+(?:\.\d+)?)\s*(天|周|星期|个月|月)/);
  if (m) return parseFloat(m[1]) * {'天':1,'周':7,'星期':7,'个月':30,'月':30}[m[2]];
  if (due.indexOf('出发前') >= 0 || due.indexOf('提前') >= 0) return 7;
  return 0;
}
function sortedTodos(todos) {
  return (todos || []).filter(function (t) { return t && t.title; }).slice().sort(function (a, b) {
    var d = leadDays(b) - leadDays(a);
    if (d) return d;
    return (PRIO_RANK[a.priority] != null ? PRIO_RANK[a.priority] : 1) -
           (PRIO_RANK[b.priority] != null ? PRIO_RANK[b.priority] : 1);
  });
}

/* ---- time + conflict detection (pure, exported for tests) ---- */
var BUFFER_MIN = {'飞机': 60, '航班': 60, '新干线': 30, '火车': 30, '高铁': 30,
                  '巴士': 30, '大巴': 30, '渡轮': 45, '轮渡': 45, '自驾': 0};
function parseTime(s) {
  var m = String(s == null ? '' : s).match(/(\d{1,2}):(\d{2})/);
  if (!m) return null;
  var h = parseInt(m[1], 10), min = parseInt(m[2], 10);
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}
function fmtTime(mins) {
  mins = ((Math.round(mins) % 1440) + 1440) % 1440;
  var h = Math.floor(mins / 60), m = mins % 60;
  return (h < 10 ? '0' : '') + h + ':' + (m < 10 ? '0' : '') + m;
}
function itemSpan(item) {
  var start = parseTime(item.time);
  if (start == null) return null;
  var end = parseTime(item.end_time);
  var dur = item.duration_min != null ? num(item.duration_min)
          : (end != null ? end - start : 60);
  if (!(dur > 0)) dur = 60;
  if (end == null || end <= start) end = start + dur;
  return {start: start, end: end, dur: end - start};
}
function legDayIndex(leg, plan) {
  if (leg.day_index != null && isFinite(parseInt(leg.day_index, 10)))
    return parseInt(leg.day_index, 10);
  var m = String(leg.date || '').match(/第\s*(\d+)\s*天/);
  if (m) return parseInt(m[1], 10) - 1;
  var days = plan.days || [];
  for (var i = 0; i < days.length; i++)
    if (leg.date && days[i].date === leg.date) return i;
  return -1;
}
function legBuffer(leg) {
  return BUFFER_MIN[leg.mode] != null ? BUFFER_MIN[leg.mode] : 30;
}
function stationWord(mode) {
  if (mode === '飞机' || mode === '航班') return '机场';
  if (mode === '渡轮' || mode === '轮渡') return '码头';
  return '车站';
}
function computeConflicts(plan) {
  var days = plan.days || [], legs = legsOf(plan);
  var out = days.map(function () { return []; });
  days.forEach(function (day, d) {
    var items = day.items || [], warns = out[d];
    var spans = items.map(function (it, i) {
      var sp = itemSpan(it);
      return sp ? {i: i, item: it, start: sp.start, end: sp.end, dur: sp.dur} : null;
    }).filter(Boolean);
    // order + overlap
    for (var k = 1; k < spans.length; k++) {
      if (spans[k].start < spans[k - 1].start)
        warns.push({level: 'warn', items: [spans[k].i],
          message: '⚠️ 「' + (spans[k].item.name || '') + '」是 ' + fmtTime(spans[k].start) +
                   '，排在更晚的安排后面，顺序可能乱了'});
    }
    var sorted = spans.slice().sort(function (a, b) { return a.start - b.start; });
    for (var j = 1; j < sorted.length; j++) {
      if (sorted[j].start < sorted[j - 1].end)
        warns.push({level: 'error', items: [sorted[j - 1].i, sorted[j].i],
          message: '⚠️ ' + fmtTime(sorted[j].start) + '「' + (sorted[j].item.name || '') +
                   '」和 ' + fmtTime(sorted[j - 1].start) + '「' + (sorted[j - 1].item.name || '') +
                   '」时间重叠了（前一个要到 ' + fmtTime(sorted[j - 1].end) + ' 才结束）'});
    }
    // overloaded day
    var totalMin = spans.reduce(function (s, x) { return s + x.dur; }, 0);
    if (totalMin > 14 * 60)
      warns.push({level: 'warn', items: [],
        message: '⚠️ 这一天安排了约 ' + Math.round(totalMin / 60 * 10) / 10 +
                 ' 小时，太满了，容易累垮，考虑挪走一两个安排'});
    // long stretch without food / rest
    var segStart = null, prevEnd = null;
    function checkSeg(endAt) {
      if (segStart != null && endAt - segStart > 5 * 60)
        warns.push({level: 'warn', items: [],
          message: '⚠️ ' + fmtTime(segStart) + ' 到 ' + fmtTime(endAt) +
                   ' 连续 ' + Math.round((endAt - segStart) / 60 * 10) / 10 +
                   ' 小时没吃饭也没休息，中间加顿饭或歇一歇吧'});
    }
    sorted.forEach(function (x) {
      if (x.item.category === 'food') {
        checkSeg(x.start); segStart = x.end;
      } else {
        if (segStart == null) segStart = x.start;
        else if (prevEnd != null && x.start - prevEnd >= 45) { checkSeg(prevEnd); segStart = x.start; }
      }
      prevEnd = x.end;
    });
    checkSeg(prevEnd == null ? segStart : prevEnd);
    // transport conflicts
    legs.forEach(function (leg, li) {
      if (legDayIndex(leg, plan) !== d) return;
      var dep = parseTime(leg.depart_time || leg.time);
      if (dep == null) return;
      var arr = parseTime(leg.arrive_time);
      var buf = legBuffer(leg);
      var legName = fmtTime(dep) + ' 的' + (leg.mode || '交通') +
                    '（' + (leg.from || '') + '→' + (leg.to || '') + '）';
      spans.forEach(function (x) {
        var name = x.item.name || '';
        if (arr != null && x.start < arr && x.end > dep) {
          warns.push({level: 'error', items: [x.i], leg: li,
            message: '⚠️ ' + fmtTime(x.start) + '「' + name + '」和 ' + legName +
                     '撞上了，那个时间正在路上'});
        } else if (x.start < dep && x.end > dep - buf) {
          warns.push({level: 'error', items: [x.i], leg: li,
            message: '⚠️ ' + fmtTime(x.start) + '「' + name + '」和 ' + legName +
                     '太近了，至少提前 ' + buf + ' 分钟到' + stationWord(leg.mode) + '，来不及'});
        } else if (arr != null && x.start >= arr && x.start < arr + buf) {
          warns.push({level: 'warn', items: [x.i], leg: li,
            message: '⚠️ ' + fmtTime(x.start) + '「' + name + '」离 ' + fmtTime(arr) +
                     ' 到达' + (leg.to || '') + '太近，刚到先留 ' + buf + ' 分钟放行李、缓一缓'});
        }
      });
    });
  });
  return out;
}
function renumberDays(plan) {
  (plan.days || []).forEach(function (day, i) {
    if (!day.label || /^第\s*\d+\s*天$/.test(day.label)) day.label = '第 ' + (i + 1) + ' 天';
  });
}
function normalizeLegDays(plan) {
  legsOf(plan).forEach(function (leg) {
    var d = legDayIndex(leg, plan);
    if (d >= 0) leg.day_index = d;
  });
}
function moveItem(plan, fromDay, idx, toDay) {
  var item = plan.days[fromDay].items.splice(idx, 1)[0];
  plan.days[toDay].items = plan.days[toDay].items || [];
  plan.days[toDay].items.push(item);
  return item;
}
function insertDay(plan, at) {
  normalizeLegDays(plan);
  var city = (plan.days[at - 1] || plan.days[at] || {}).city || '';
  plan.days.splice(at, 0, {label: '', city: city, date: '', theme: '', items: []});
  legsOf(plan).forEach(function (leg) { if (leg.day_index >= at) leg.day_index++; });
  renumberDays(plan);
  return plan.days[at];
}
function deleteDay(plan, at) {
  normalizeLegDays(plan);
  var removed = plan.days.splice(at, 1)[0];
  legsOf(plan).forEach(function (leg) {
    if (leg.day_index > at) leg.day_index--;
    else if (leg.day_index === at) leg.day_index = Math.min(at, plan.days.length - 1);
  });
  renumberDays(plan);
  return removed;
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = {computeCosts: computeCosts, sortedTodos: sortedTodos,
                    leadDays: leadDays, tripInfo: tripInfo, money: money,
                    parseTime: parseTime, fmtTime: fmtTime, itemSpan: itemSpan,
                    legDayIndex: legDayIndex, computeConflicts: computeConflicts,
                    moveItem: moveItem, insertDay: insertDay, deleteDay: deleteDay};
}

if (typeof document !== 'undefined') (function () {
  var ORIGINAL = JSON.parse(document.getElementById('plan-data').textContent);
  var info0 = tripInfo(ORIGINAL);
  var TITLE0 = ORIGINAL.title || '旅行计划';
  var KEY = 'travel-plan:' + TITLE0 + ':state-v1';
  var editing = false, activeDay = 0, state = null, dirty = false, lastDeleted = null, toastTimer = null;

  function store(action, value) {
    try {
      if (action === 'get') return localStorage.getItem(value);
      if (action === 'set') localStorage.setItem(KEY, value);
      if (action === 'del') localStorage.removeItem(KEY);
    } catch (e) { /* localStorage unavailable: edits just won't persist */ }
    return null;
  }
  function freshState() {
    var plan = clone(ORIGINAL);
    plan.todos = sortedTodos(plan.todos);
    var packChecked = [];
    // migrate checkbox states saved by the pre-editing version
    (plan.packing || []).forEach(function (p) {
      if (store('get', 'pack:' + document.title + ':' + p) === '1') packChecked.push(p);
    });
    plan.todos.forEach(function (t) {
      var saved = store('get', 'todo:' + document.title + ':' + t.title);
      if (saved !== null) t.done = saved === '1';
    });
    return {plan: plan, packChecked: packChecked};
  }
  function loadState() {
    try {
      var raw = store('get', KEY);
      if (raw) {
        var s = JSON.parse(raw);
        if (s && s.plan && Array.isArray(s.plan.days)) {
          s.packChecked = Array.isArray(s.packChecked) ? s.packChecked : [];
          return s;
        }
      }
    } catch (e) {}
    return freshState();
  }
  function save() { store('set', JSON.stringify(state)); }
  function status(msg) {
    var el = document.getElementById('edit-status');
    if (el) el.textContent = msg || '';
  }
  function markDirty() {
    dirty = true;
    var b = document.getElementById('save-plan');
    if (b) { b.textContent = '保存行程 ●'; b.classList.add('dirty'); }
    status('有未保存的调整，改完点「保存行程」');
  }
  function clearDirty() {
    dirty = false;
    var b = document.getElementById('save-plan');
    if (b) { b.textContent = '保存行程'; b.classList.remove('dirty'); }
  }
  function showToast(msg) {
    var t = document.getElementById('toast');
    if (!t) return;
    t.querySelector('[data-toast-msg]').textContent = msg;
    t.style.display = 'flex';
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.style.display = 'none'; lastDeleted = null; }, 8000);
  }
  function plan() { return state.plan; }
  function info() { return tripInfo(plan()); }
  function destination() {
    return plan().destination || info().cities.map(function (c) { return c.name; }).join(' · ');
  }
  function setHTML(id, html) { var el = document.getElementById(id); if (el) el.innerHTML = html; }

  function renderHeader() {
    var p = plan(), inf = info();
    var title = p.title || TITLE0;
    document.title = title;
    var h = document.getElementById('plan-title'); if (h) h.textContent = title;
    var cities = inf.cities.map(function (c) { return c.name; });
    var route = (inf.origin ? [inf.origin] : []).concat(cities)
      .concat(inf.origin && cities.length ? [inf.origin] : []).join(' → ');
    var bits = [route || destination(), inf.dates,
                inf.travelers ? inf.travelers + ' 人' : '',
                (p.days || []).length ? p.days.length + ' 天' : ''].filter(Boolean);
    var m = document.getElementById('plan-meta'); if (m) m.textContent = bits.join(' · ');
  }

  function renderBudget() {
    var inf = info(), cur = inf.currency, costs = computeCosts(plan());
    var byCat = costs.byCat, total = costs.total, html = '';
    if (inf.budget) {
      var ratio = total / num(inf.budget) * 100, over = total > num(inf.budget);
      html += '<div class="budget-meter"><div class="budget-fill' + (over ? ' over' : '') +
        '" style="width:' + Math.min(ratio, 100).toFixed(1) + '%"></div></div>' +
        '<p class="budget-note">总预算 ' + money(inf.budget, cur) + ' · 预计花费 ' + money(total, cur) +
        '（' + Math.round(ratio) + '%，' + (over ? '超出预算' : '预算内') + '）· 金额均为估算</p>';
    } else {
      html += '<p class="budget-note">预计总花费 ' + money(total, cur) + ' · 金额均为估算</p>';
    }
    var maxCat = 1;
    CATEGORIES.forEach(function (c) { if (byCat[c[0]] > maxCat) maxCat = byCat[c[0]]; });
    CATEGORIES.forEach(function (c) {
      var amt = byCat[c[0]];
      if (amt <= 0) return;
      html += '<div class="bar-row"><span class="bar-label">' + c[1] + '</span>' +
        '<div class="bar-track"><div class="bar-fill" style="width:' + (amt / maxCat * 100).toFixed(1) +
        '%;background:' + c[2] + '"></div></div><span class="bar-amt">' + money(amt, cur) +
        ' · ' + (total ? Math.round(amt / total * 100) : 0) + '%</span></div>';
    });
    setHTML('budget-wrap', '<section class="card"><h2>预算一览</h2>' + html + '</section>');
  }

  function legWarnCount(li) {
    var n = 0;
    computeConflicts(plan()).forEach(function (ws) {
      ws.forEach(function (w) { if (w.leg === li) n++; });
    });
    return n;
  }
  function renderRoute() {
    var p = plan(), inf = info(), legs = legsOf(p);
    if (!legs.length) { setHTML('route-wrap', ''); return; }
    var cities = inf.cities.map(function (c) { return c.name; });
    var stops = (inf.origin ? [inf.origin] : []).concat(cities)
      .concat(inf.origin && cities.length ? [inf.origin] : []);
    if (!stops.length) stops = [legs[0].from || ''].concat(legs.map(function (l) { return l.to || ''; }));
    var bits = '';
    stops.forEach(function (stop, i) {
      bits += '<span class="route-stop">' + esc(stop) + '</span>';
      if (i < legs.length) {
        var leg = legs[i];
        bits += '<a class="route-leg" href="#leg-' + i + '" title="' + esc(leg.from || '') + ' → ' +
          esc(leg.to || '') + '">' + (MODE_ICON[leg.mode] || '➜') + ' ' + esc(leg.mode || '') +
          (leg.depart_time ? ' ' + esc(leg.depart_time) : '') + '</a>';
      }
    });
    var nights = inf.cities.map(function (c) {
      return esc(c.name) + (c.nights ? esc(c.nights) + '晚' : '');
    }).join(' · ');
    setHTML('route-wrap', '<section class="card"><h2>路线总览</h2><div class="route">' + bits + '</div>' +
      (nights ? '<p class="note">' + nights + ' · 点交通段跳到详情</p>' : '') + '</section>');
  }
  function renderTransport() {
    var p = plan(), cur = info().currency, legs = legsOf(p);
    if (!legs.length) { setHTML('transport-wrap', ''); return; }
    var modes = Object.keys(MODE_ICON);
    var cards = legs.map(function (leg, i) {
      var when = [leg.date, leg.depart_time && leg.arrive_time
        ? leg.depart_time + ' 出发 → ' + leg.arrive_time + ' 到达'
        : (leg.time || leg.depart_time || '')].filter(Boolean).join(' · ');
      var meta = [when, leg.duration].filter(Boolean);
      var url = leg.booking_url || leg.search_url || leg.url;
      var warnN = legWarnCount(i);
      var head = '<span class="leg-icon">' + (MODE_ICON[leg.mode] || '➜') + '</span><strong>' +
        esc(leg.from || '') + ' → ' + esc(leg.to || '') + '</strong>' +
        (LEG_KIND[leg.kind] ? '<span class="chip">' + LEG_KIND[leg.kind] + '</span>' : '') +
        '<span class="chip">' + esc(leg.mode || '') + '</span>' +
        '<span class="leg-warn" data-leg-warn="' + i + '">' +
          (warnN ? '⚠️ 和当天行程有 ' + warnN + ' 处时间冲突，看下面逐日行程' : '') + '</span>' +
        (leg.cost ? '<span class="cost">' + money(leg.cost, cur) + '（估算）</span>' : '');
      var editHtml = '';
      if (editing) {
        function lf(field, val, ph, type) {
          return '<input class="edit-input" type="' + (type || 'text') + '" data-scope="leg" data-idx="' + i +
            '" data-field="' + field + '" value="' + esc(val == null ? '' : val) + '" placeholder="' + ph + '">';
        }
        var dayOpts = (p.days || []).map(function (day, d) {
          return '<option value="' + d + '"' + (legDayIndex(leg, p) === d ? ' selected' : '') + '>' +
            esc(day.label || ('第 ' + (d + 1) + ' 天')) + (day.city ? ' · ' + esc(day.city) : '') + '</option>';
        }).join('');
        var modeOpts = modes.map(function (m) {
          return '<option value="' + m + '"' + (leg.mode === m ? ' selected' : '') + '>' + m + '</option>';
        }).join('');
        editHtml = '<div class="edit-grid">' +
          '<label>从哪出发' + lf('from', leg.from, '出发城市/车站') + '</label>' +
          '<label>到哪' + lf('to', leg.to, '到达城市/车站') + '</label>' +
          '<label>交通方式<select class="edit-input" data-scope="leg" data-idx="' + i + '" data-field="mode">' + modeOpts + '</select></label>' +
          '<label>哪一天<select class="edit-input" data-scope="leg" data-idx="' + i + '" data-field="day_index">' + dayOpts + '</select></label>' +
          '<label>出发时间' + lf('depart_time', leg.depart_time, '', 'time') + '</label>' +
          '<label>到达时间' + lf('arrive_time', leg.arrive_time, '', 'time') + '</label>' +
          '<label>费用（估算）' + lf('cost', leg.cost == null ? '' : leg.cost, '0', 'number') + '</label>' +
          '<label>提醒' + lf('note', leg.note, '行李/换乘提醒') + '</label></div>' +
          '<p class="note">改出发/到达时间后，如果和当天安排撞上，会在下面那天的行程里标红提醒。</p>';
      }
      return '<article class="leg-card" id="leg-' + i + '"><div class="leg-head">' + head + '</div>' +
        (meta.length ? '<p class="note">' + meta.map(esc).join(' · ') + '</p>' : '') +
        (leg.note && !editing ? '<p class="note">' + esc(leg.note) + '</p>' : '') +
        (leg.cost_note ? '<p class="note">' + esc(leg.cost_note) + '</p>' : '') + editHtml +
        (url ? '<a class="map-link" target="_blank" rel="noopener" href="' + esc(url) + '">' +
          (leg.booking_url ? '预订' : '查票价/班次') + '</a>' : '') + '</article>';
    }).join('');
    setHTML('transport-wrap', '<section class="card"><h2>来回与城际交通</h2>' + cards +
      '<p class="note">班次与票价为估算，预订时以预订页为准。</p></section>');
  }
  function renderRouteTransport() { renderRoute(); renderTransport(); }

  function todoRow(t, i) {
    var cat = t.category || '其他', color = TODO_COLOR[cat] || TODO_COLOR['其他'];
    var dueLabel = [t.due, t.due_date].filter(Boolean).join(' · ');
    var rel = [t.city, t.day].filter(Boolean).join(' · ');
    var link = t.link || t.url || t.booking_url || t.search_url;
    var head, extra = '';
    if (editing) {
      head = '<span class="chip" style="background:' + color + '1a;color:' + color + '">' + esc(cat) + '</span>' +
        '<input class="edit-input grow" data-scope="todo" data-idx="' + i + '" data-field="title" value="' + esc(t.title) + '" placeholder="待办事项">' +
        '<input class="edit-input due-input" data-scope="todo" data-idx="' + i + '" data-field="due" value="' + esc(t.due || '') + '" placeholder="出发前 30 天">' +
        '<button type="button" class="mini-btn danger" data-action="del-todo" data-idx="' + i + '">删除</button>';
      extra = '<div class="edit-grid">' +
        '<label>备注<input class="edit-input" data-scope="todo" data-idx="' + i + '" data-field="note" value="' + esc(t.note || '') + '"></label>' +
        '<label>链接<input class="edit-input" data-scope="todo" data-idx="' + i + '" data-field="link" value="' + esc(link || '') + '" placeholder="https://…"></label></div>';
    } else {
      head = '<span class="chip" style="background:' + color + '1a;color:' + color + '">' + esc(cat) + '</span>' +
        (t.priority ? '<span class="chip prio-' + esc(t.priority) + '">优先级' + esc(t.priority) + '</span>' : '') +
        '<strong class="todo-title">' + esc(t.title) + '</strong>' +
        (dueLabel ? '<span class="todo-due">⏰ ' + esc(dueLabel) + '</span>' : '');
    }
    return '<li class="todo' + (t.done ? ' done' : '') + '"><label class="todo-check">' +
      '<input type="checkbox" data-todo-check="' + i + '"' + (t.done ? ' checked' : '') + '></label>' +
      '<div class="todo-body"><div class="todo-head">' + head + '</div>' +
      (rel ? '<p class="note">' + esc(rel) + '</p>' : '') +
      (!editing && t.note ? '<p class="note">' + esc(t.note) + '</p>' : '') + extra +
      (!editing && link ? '<a class="map-link" target="_blank" rel="noopener" href="' + esc(link) + '">去预订/查询</a>' : '') +
      '</div></li>';
  }
  function renderTodos() {
    var todos = plan().todos || [];
    if (!todos.length && !editing) { setHTML('todos-wrap', ''); return; }
    var done = todos.filter(function (t) { return t.done; }).length;
    setHTML('todos-wrap', '<section class="card" id="todos"><h2>提前办 · Todo</h2>' +
      '<p class="note">需要提前预约、提前买票的事，按最晚办理时间排好了。' +
      '<span id="todo-progress">已完成 ' + done + '/' + todos.length + '</span> · 勾选保存在本机浏览器里；调整行程后点「保存行程」。</p>' +
      '<ol class="todo-list">' + todos.map(todoRow).join('') + '</ol>' +
      (editing ? '<button type="button" class="add-btn" data-action="add-todo">＋ 添加待办</button>' : '') +
      '</section>');
  }

  function itemRow(item, d, i, city, flag) {
    var cur = info().currency;
    var place = item.place || '', name = item.name || place;
    var cat = CAT_COLOR[item.category] ? item.category : 'other';
    var span = itemSpan(item);
    var timeLabel = item.time || '';
    if (span && item.duration_min != null) timeLabel += '–' + fmtTime(span.end);
    var map = '<a class="map-link" target="_blank" rel="noopener" href="' +
      mapUrl(place || name, city || destination()) + '">地图</a>';
    var cls = 'item' + (flag === 'error' ? ' conflict' : flag === 'warn' ? ' warn-item' : '');
    if (!editing) {
      return '<li class="' + cls + '" data-item-row data-day="' + d + '" data-idx="' + i + '">' +
        '<div class="time">' + esc(timeLabel) + '</div>' +
        '<div class="item-body"><div class="item-head"><span class="dot" style="background:' + CAT_COLOR[cat] + '"></span>' +
        '<strong>' + esc(name) + '</strong>' + (place || name ? map : '') +
        '<span class="cost">' + (item.cost ? money(item.cost, cur) : '') + '</span></div>' +
        (item.note ? '<p class="note">' + esc(item.note) + '</p>' : '') +
        (item.transport_to_next ? '<p class="transport">→ ' + esc(item.transport_to_next) + '</p>' : '') +
        '</div></li>';
    }
    var opts = CATEGORIES.map(function (c) {
      return '<option value="' + c[0] + '"' + (c[0] === cat ? ' selected' : '') + '>' + c[1] + '</option>';
    }).join('');
    function f(field, val, ph, cls2, type) {
      return '<input class="edit-input ' + (cls2 || '') + '" type="' + (type || 'text') +
        '" data-scope="item" data-day="' + d + '" data-idx="' + i + '" data-field="' + field +
        '" value="' + esc(val == null ? '' : val) + '" placeholder="' + ph + '">';
    }
    var dayOpts = (plan().days || []).map(function (day, dd) {
      return '<option value="' + dd + '"' + (dd === d ? ' selected' : '') + '>' +
        esc(day.label || ('第 ' + (dd + 1) + ' 天')) + (day.city ? ' · ' + esc(day.city) : '') + '</option>';
    }).join('');
    return '<li class="' + cls + '" data-item-row data-day="' + d + '" data-idx="' + i + '">' +
      '<div class="time">' + f('time', item.time, '', 'time-input', 'time') + '</div>' +
      '<div class="item-body"><div class="item-head"><span class="dot" data-dot style="background:' + CAT_COLOR[cat] + '"></span>' +
      f('name', name, '地点 / 安排', 'grow') + map +
      '<span class="cost-wrap">' + esc(cur) + f('cost', item.cost == null ? '' : item.cost, '0', 'cost-input', 'number') + '</span></div>' +
      '<div class="edit-grid">' +
      '<label>停留多久（分钟）' + f('duration_min', item.duration_min == null ? 60 : item.duration_min, '60', '', 'number') + '</label>' +
      '<label>地图地名' + f('place', place, '地图上能搜到的名字') + '</label>' +
      '<label>类别<select class="edit-input" data-scope="item" data-day="' + d + '" data-idx="' + i +
        '" data-field="category">' + opts + '</select></label>' +
      '<label>备注' + f('note', item.note, '为什么去 / 提醒') + '</label>' +
      '<label>去下一站' + f('transport_to_next', item.transport_to_next, '步行约 10 分钟') + '</label></div>' +
      '<div class="row-btns">' +
      '<button type="button" class="mini-btn" data-action="move-up" data-day="' + d + '" data-idx="' + i + '">↑ 上移</button>' +
      '<button type="button" class="mini-btn" data-action="move-down" data-day="' + d + '" data-idx="' + i + '">↓ 下移</button>' +
      '<span class="move-wrap">移到 <select class="edit-input" data-move-to data-day="' + d + '" data-idx="' + i + '">' + dayOpts + '</select></span>' +
      '<button type="button" class="mini-btn danger" data-action="del-item" data-day="' + d + '" data-idx="' + i + '">删除</button>' +
      '</div></div></li>';
  }
  function conflictFlags(warns) {
    var flags = {};
    warns.forEach(function (w) {
      (w.items || []).forEach(function (i) {
        if (w.level === 'error' || !flags[i]) flags[i] = w.level;
      });
    });
    return flags;
  }
  function bannerHTML(warns) {
    if (!warns.length) return '';
    var level = warns.some(function (w) { return w.level === 'error'; }) ? 'error' : 'warn';
    return '<div class="conflict-banner ' + level + '">' +
      warns.map(function (w) { return '<p>' + esc(w.message) + '</p>'; }).join('') + '</div>';
  }
  function todayIndex(days) {
    var now = new Date();
    var iso = now.getFullYear() + '-' + ('0' + (now.getMonth() + 1)).slice(-2) + '-' + ('0' + now.getDate()).slice(-2);
    for (var i = 0; i < days.length; i++) if (days[i].date === iso) return i;
    return -1;
  }
  function renderDays() {
    var days = plan().days || [], cur = info().currency;
    if (activeDay >= days.length) activeDay = Math.max(0, days.length - 1);
    var conflicts = computeConflicts(plan());
    var today = todayIndex(days);
    var tabs = days.map(function (day, i) {
      var sub = [day.city, day.date].filter(Boolean).join(' · ');
      var warns = conflicts[i] || [];
      var badge = warns.length
        ? '<span class="warn-badge' + (warns.some(function (w) { return w.level === 'error'; }) ? '' : ' amber') +
          '" data-warn-badge="' + i + '">⚠ ' + warns.length + '</span>'
        : '<span data-warn-badge="' + i + '"></span>';
      return '<button type="button" class="tab' + (i === activeDay ? ' active' : '') +
        '" data-action="show-day" data-day="' + i + '"><span data-tab-label="' + i + '">' +
        esc(day.label || ('第 ' + (i + 1) + ' 天')) + '</span>' +
        (i === today ? '<span class="today-badge">今天</span>' : '') + badge +
        '<small data-tab-sub="' + i + '">' + esc(sub) + '</small></button>';
    }).join('');
    var panels = days.map(function (day, d) {
      var dayCost = (day.items || []).reduce(function (sum, it) { return sum + num(it.cost); }, 0);
      var flags = conflictFlags(conflicts[d] || []);
      var head = '';
      if (editing) {
        function df(field, val, ph) {
          return '<input class="edit-input" data-scope="day" data-day="' + d + '" data-field="' + field +
            '" value="' + esc(val == null ? '' : val) + '" placeholder="' + ph + '">';
        }
        head = '<div class="day-edit">' +
          '<label>这一天叫什么' + df('label', day.label, '第 ' + (d + 1) + ' 天') + '</label>' +
          '<label>在哪个城市' + df('city', day.city, '城市') + '</label>' +
          '<label>日期' + df('date', day.date, '如 2027-01-23 或 抵达日') + '</label>' +
          '<label>当天主题' + df('theme', day.theme, '一句话主题') + '</label></div>' +
          '<div class="row-btns">' +
          '<button type="button" class="mini-btn" data-action="add-day" data-day="' + d + '">＋ 在这天后面加一天</button>' +
          (days.length > 1 ? '<button type="button" class="mini-btn danger" data-action="del-day" data-day="' + d + '">删除这一天</button>' : '') +
          '</div>';
      } else {
        head = (day.city ? '<p><span class="chip city-chip">📍 ' + esc(day.city) + '</span></p>' : '') +
               (day.theme ? '<h3>' + esc(day.theme) + '</h3>' : '');
      }
      var empty = (day.items || []).length ? '' :
        '<p class="empty-day">这一天还没安排' + (editing ? '，点下面「＋ 添加行程」加第一个' : '，点「调整行程」可以加') + '</p>';
      return '<section class="day-panel' + (d === activeDay ? ' active' : '') + '" id="day-' + d + '">' + head +
        '<div data-conflict-banner="' + d + '">' + bannerHTML(conflicts[d] || []) + '</div>' + empty +
        '<ol class="timeline">' + (day.items || []).map(function (it, i) {
          return itemRow(it, d, i, day.city, flags[i]);
        }).join('') + '</ol>' +
        (editing ? '<button type="button" class="add-btn" data-action="add-item" data-day="' + d + '">＋ 添加行程</button>' : '') +
        '<p class="day-total">当天预计花费（不含住宿）：<span data-day-total="' + d + '">' + money(dayCost, cur) + '</span></p></section>';
    }).join('');
    setHTML('days-wrap', '<section class="card"><h2>逐日行程</h2><div class="tabs">' + tabs + '</div>' + panels + '</section>');
  }
  /* Recompute conflicts and update banners/badges/outlines in place,
     without re-rendering inputs (so typing never loses focus). */
  function refreshConflicts() {
    var conflicts = computeConflicts(plan());
    conflicts.forEach(function (warns, d) {
      var banner = document.querySelector('[data-conflict-banner="' + d + '"]');
      if (banner) banner.innerHTML = bannerHTML(warns);
      var badge = document.querySelector('[data-warn-badge="' + d + '"]');
      if (badge) {
        if (warns.length) {
          badge.className = 'warn-badge' + (warns.some(function (w) { return w.level === 'error'; }) ? '' : ' amber');
          badge.textContent = '⚠ ' + warns.length;
        } else { badge.className = ''; badge.textContent = ''; }
      }
      var flags = conflictFlags(warns);
      document.querySelectorAll('[data-item-row][data-day="' + d + '"]').forEach(function (row) {
        var i = parseInt(row.dataset.idx, 10);
        row.classList.toggle('conflict', flags[i] === 'error');
        row.classList.toggle('warn-item', flags[i] === 'warn');
      });
    });
    legsOf(plan()).forEach(function (leg, li) {
      var el = document.querySelector('[data-leg-warn="' + li + '"]');
      if (!el) return;
      var n = 0;
      conflicts.forEach(function (ws) { ws.forEach(function (w) { if (w.leg === li) n++; }); });
      el.textContent = n ? '⚠️ 和当天行程有 ' + n + ' 处时间冲突，看下面逐日行程' : '';
    });
  }

  function renderLodging() {
    var rows = (plan().lodging || []).map(function (s) {
      return '<li>' + (s.city ? '<span class="chip city-chip">' + esc(s.city) + '</span> ' : '') +
        '<strong>' + esc(s.name || '') + '</strong> ' + esc(s.nights || '') + ' 晚 · ' +
        money(s.total_cost, info().currency) + '（估算）' +
        (s.name ? ' · <a target="_blank" rel="noopener" href="' + mapUrl(s.name, s.city || destination()) + '">地图</a>' : '') +
        (s.note ? '<br><span class="note">' + esc(s.note) + '</span>' : '') + '</li>';
    }).join('');
    setHTML('lodging-wrap', rows ? '<section class="card"><h2>住宿</h2><ul class="plain">' + rows + '</ul></section>' : '');
  }
  function renderPacking() {
    var items = plan().packing || [];
    if (!items.length && !editing) { setHTML('packing-wrap', ''); return; }
    var html = items.map(function (p, i) {
      var checked = state.packChecked.indexOf(p) >= 0 ? ' checked' : '';
      if (editing) {
        return '<span class="check edit-check"><input type="checkbox" data-pack-check="' + i + '"' + checked + '>' +
          '<input class="edit-input grow" data-scope="pack" data-idx="' + i + '" value="' + esc(p) + '">' +
          '<button type="button" class="mini-btn danger" data-action="del-pack" data-idx="' + i + '">删除</button></span>';
      }
      return '<label class="check"><input type="checkbox" data-pack-check="' + i + '"' + checked + '> ' + esc(p) + '</label>';
    }).join('');
    setHTML('packing-wrap', '<section class="card"><h2>打包清单</h2><div class="checks">' + html + '</div>' +
      (editing ? '<button type="button" class="add-btn" data-action="add-pack">＋ 添加物品</button>' : '') +
      '<p class="note">勾选保存在本机浏览器里；调整行程后点「保存行程」。</p></section>');
  }
  function renderTips() {
    var tips = plan().tips || [];
    setHTML('tips-wrap', tips.length ? '<section class="card"><h2>提醒</h2><ul class="plain">' +
      tips.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul></section>' : '');
  }
  function renderAll() {
    renderHeader(); renderRouteTransport(); renderTodos(); renderBudget();
    renderDays(); renderLodging(); renderPacking(); renderTips();
    var btn = document.getElementById('edit-toggle');
    if (btn) btn.style.display = editing ? 'none' : '';
    var saveBtn = document.getElementById('save-plan');
    if (saveBtn) saveBtn.style.display = editing ? '' : 'none';
    document.body.classList.toggle('editing', editing);
  }
  function updateDayTotal(d) {
    var el = document.querySelector('[data-day-total="' + d + '"]');
    if (!el) return;
    var day = (plan().days || [])[d] || {};
    el.textContent = money((day.items || []).reduce(function (s, it) { return s + num(it.cost); }, 0), info().currency);
  }

  document.addEventListener('input', function (e) {
    var el = e.target, scope = el.dataset && el.dataset.scope;
    if (!scope) return;
    var idx = parseInt(el.dataset.idx, 10), field = el.dataset.field;
    if (scope === 'item') {
      var d = parseInt(el.dataset.day, 10);
      var item = plan().days[d].items[idx];
      if (field === 'cost') { item.cost = el.value === '' ? 0 : num(el.value); renderBudget(); updateDayTotal(d); }
      else if (field === 'duration_min') { item.duration_min = el.value === '' ? 60 : num(el.value); refreshConflicts(); }
      else {
        item[field] = el.value;
        if (field === 'time') refreshConflicts();
        if (field === 'category') {
          var dot = el.closest('[data-item-row]').querySelector('[data-dot]');
          if (dot) dot.style.background = CAT_COLOR[el.value] || CAT_COLOR.other;
          renderBudget(); refreshConflicts();
        }
        if (field === 'name' || field === 'place') {
          var a = el.closest('[data-item-row]').querySelector('.map-link');
          var day = plan().days[d];
          if (a) a.href = mapUrl(item.place || item.name, day.city || destination());
        }
      }
    } else if (scope === 'leg') {
      var leg = legsOf(plan())[idx];
      if (field === 'cost') { leg.cost = el.value === '' ? 0 : num(el.value); renderBudget(); }
      else if (field === 'day_index') {
        leg.day_index = parseInt(el.value, 10);
        var day2 = plan().days[leg.day_index];
        leg.date = day2 ? (day2.label || ('第 ' + (leg.day_index + 1) + ' 天')) : leg.date;
        refreshConflicts();
      } else {
        leg[field] = el.value;
        if (field === 'from' || field === 'to' || field === 'mode' || field === 'depart_time') renderRoute();
        if (field === 'mode' || field === 'depart_time' || field === 'arrive_time') refreshConflicts();
      }
    } else if (scope === 'day') {
      var dd = parseInt(el.dataset.day, 10);
      plan().days[dd][field] = el.value;
      if (field === 'label') {
        var lab = document.querySelector('[data-tab-label="' + dd + '"]');
        if (lab) lab.textContent = el.value || ('第 ' + (dd + 1) + ' 天');
      }
      if (field === 'city' || field === 'date') {
        var sub = document.querySelector('[data-tab-sub="' + dd + '"]');
        var day3 = plan().days[dd];
        if (sub) sub.textContent = [day3.city, day3.date].filter(Boolean).join(' · ');
      }
    } else if (scope === 'todo') {
      var t = plan().todos[idx];
      t[field] = el.value;
      if (field === 'due') t.due_days_before = leadDays({due: el.value});
    } else if (scope === 'pack') {
      var old = plan().packing[idx];
      plan().packing[idx] = el.value;
      var ci = state.packChecked.indexOf(old);
      if (ci >= 0) state.packChecked[ci] = el.value;
    }
    markDirty();
  });

  document.addEventListener('change', function (e) {
    var el = e.target;
    if (el.dataset && el.dataset.moveTo != null) {
      var fromDay = parseInt(el.dataset.day, 10), mIdx = parseInt(el.dataset.idx, 10);
      var toDay = parseInt(el.value, 10);
      if (toDay !== fromDay) {
        var moved = moveItem(plan(), fromDay, mIdx, toDay);
        activeDay = toDay;
        renderAll(); markDirty();
        status('已把「' + (moved.name || '') + '」移到' +
               (plan().days[toDay].label || ('第 ' + (toDay + 1) + ' 天')) + '，改完点「保存行程」');
      }
      return;
    }
    if (el.dataset && el.dataset.todoCheck != null) {
      plan().todos[parseInt(el.dataset.todoCheck, 10)].done = el.checked;
      if (!editing) save();
      renderTodos();
    } else if (el.dataset && el.dataset.packCheck != null) {
      var name = plan().packing[parseInt(el.dataset.packCheck, 10)];
      var i = state.packChecked.indexOf(name);
      if (el.checked && i < 0) state.packChecked.push(name);
      if (!el.checked && i >= 0) state.packChecked.splice(i, 1);
      if (!editing) save();
    }
  });

  document.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('[data-action]') : null;
    if (!btn) return;
    var action = btn.dataset.action;
    var d = parseInt(btn.dataset.day, 10), idx = parseInt(btn.dataset.idx, 10);
    if (action === 'show-day') { activeDay = d; renderDays(); return; }
    if (action === 'undo-delete') {
      if (!lastDeleted) return;
      var u = lastDeleted; lastDeleted = null;
      document.getElementById('toast').style.display = 'none';
      if (u.kind === 'item') plan().days[u.day].items.splice(Math.min(u.idx, plan().days[u.day].items.length), 0, u.data);
      else if (u.kind === 'todo') plan().todos.splice(Math.min(u.idx, plan().todos.length), 0, u.data);
      else if (u.kind === 'pack') plan().packing.splice(Math.min(u.idx, plan().packing.length), 0, u.data);
      else if (u.kind === 'day') {
        plan().days.splice(u.day, 0, u.data);
        legsOf(plan()).forEach(function (leg) { if (leg.day_index >= u.day) leg.day_index++; });
        renumberDays(plan()); activeDay = u.day;
      }
      renderAll(); markDirty(); return;
    }
    if (action === 'add-day') {
      insertDay(plan(), d + 1); activeDay = d + 1;
      renderAll(); markDirty();
      status('已加一天，改好城市和安排后点「保存行程」'); return;
    }
    if (action === 'del-day') {
      var dayLabel = plan().days[d].label || ('第 ' + (d + 1) + ' 天');
      if (!confirm('删除「' + dayLabel + '」这一整天？里面的安排会一起删掉。')) return;
      lastDeleted = {kind: 'day', day: d, data: deleteDay(plan(), d)};
      activeDay = Math.min(d, plan().days.length - 1);
      renderAll(); markDirty(); showToast('已删除「' + dayLabel + '」'); return;
    }
    if (action === 'add-item') {
      plan().days[d].items = plan().days[d].items || [];
      plan().days[d].items.push({time: '09:00', duration_min: 60, name: '新安排', place: '', category: 'other', cost: 0, note: '', transport_to_next: ''});
    } else if (action === 'del-item') {
      lastDeleted = {kind: 'item', day: d, idx: idx, data: plan().days[d].items.splice(idx, 1)[0]};
      showToast('已删除「' + (lastDeleted.data.name || '安排') + '」');
    } else if (action === 'move-up' || action === 'move-down') {
      var items = plan().days[d].items, j = action === 'move-up' ? idx - 1 : idx + 1;
      if (j < 0 || j >= items.length) return;
      var tmp = items[idx]; items[idx] = items[j]; items[j] = tmp;
    } else if (action === 'add-todo') {
      plan().todos = plan().todos || [];
      plan().todos.push({title: '新待办', category: '其他', due: '出发前 7 天', due_days_before: 7, priority: '中', note: '', link: '', done: false});
    } else if (action === 'del-todo') {
      lastDeleted = {kind: 'todo', idx: idx, data: plan().todos.splice(idx, 1)[0]};
      showToast('已删除待办');
    } else if (action === 'add-pack') {
      plan().packing = plan().packing || [];
      plan().packing.push('新物品');
    } else if (action === 'del-pack') {
      var removed = plan().packing.splice(idx, 1)[0];
      lastDeleted = {kind: 'pack', idx: idx, data: removed};
      showToast('已删除「' + removed + '」');
      var ci = state.packChecked.indexOf(removed);
      if (ci >= 0) state.packChecked.splice(ci, 1);
    } else { return; }
    renderAll(); markDirty();
  });

  document.getElementById('edit-toggle').addEventListener('click', function () {
    editing = true; renderAll();
    status('调整中：改时间/地点/花费，安排可移到其他天，交通也能改；撞时间会在当天标红。改完点「保存行程」');
  });
  document.getElementById('save-plan').addEventListener('click', function () {
    save(); editing = false; renderAll(); clearDirty();
    status('行程已保存到本机浏览器');
  });

  window.showDay = function (i) { activeDay = i; renderDays(); };
  state = loadState();
  normalizeLegDays(plan());
  var tIdx = todayIndex(plan().days || []);
  if (tIdx >= 0) activeDay = tIdx;
  renderAll();
})();
'''

def render(plan):
    info = trip_info(plan)
    city_names = [c["name"] for c in info["cities"]]
    title = plan.get("title") or f"{' → '.join(city_names) or '旅行'}之旅"
    destination = plan.get("destination") or " · ".join(city_names)
    currency = info["currency"]
    budget = info["budget"]
    travelers = info["travelers"]
    dates = info["dates"]
    origin = info["origin"]
    legs = transport_legs(plan)
    by_cat, total = collect_costs(plan)
    days = plan.get("days", [])

    # --- budget bars ---
    max_cat = max(by_cat.values()) if by_cat and max(by_cat.values()) > 0 else 1
    bars = []
    for key, label, color in CATEGORIES:
        amt = by_cat[key]
        if amt <= 0:
            continue
        pct = amt / max_cat * 100
        share = amt / total * 100 if total else 0
        bars.append(
            f'<div class="bar-row"><span class="bar-label">{label}</span>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{pct:.1f}%;background:{color}"></div></div>'
            f'<span class="bar-amt">{money(amt, currency)} · {share:.0f}%</span></div>'
        )
    budget_html = ""
    if budget:
        ratio = total / float(budget) * 100 if budget else 0
        over = total > float(budget)
        status = "超出预算" if over else "预算内"
        budget_html = (
            f'<div class="budget-meter"><div class="budget-fill{" over" if over else ""}" '
            f'style="width:{min(ratio,100):.1f}%"></div></div>'
            f'<p class="budget-note">总预算 {money(float(budget), currency)} · 预计花费 {money(total, currency)}'
            f'（{ratio:.0f}%，{status}）· 金额均为估算</p>'
        )
    else:
        budget_html = f'<p class="budget-note">预计总花费 {money(total, currency)} · 金额均为估算</p>'

    # --- route overview + transport legs (multi-city) ---
    route_html = ""
    transport_html = ""
    if legs:
        stops = []
        if origin:
            stops.append(origin)
        stops.extend(city_names)
        if origin and city_names:
            stops.append(origin)
        if not stops:
            stops = [legs[0].get("from", "")] + [l.get("to", "") for l in legs]
        route_bits = []
        for i, stop in enumerate(stops):
            route_bits.append(f'<span class="route-stop">{esc(stop)}</span>')
            if i < len(legs):
                leg = legs[i]
                icon = MODE_ICON.get(leg.get("mode", ""), "➜")
                route_bits.append(
                    f'<a class="route-leg" href="#leg-{i}" title="{esc(leg.get("from",""))} → {esc(leg.get("to",""))}">'
                    f'{icon} {esc(leg.get("mode",""))}</a>'
                )
        nights_bits = " · ".join(
            f'{esc(c["name"])}{esc(c.get("nights"))}晚' if c.get("nights") else esc(c["name"])
            for c in info["cities"]
        )
        route_html = (
            '<section class="card"><h2>路线总览</h2>'
            f'<div class="route">{"".join(route_bits)}</div>'
            + (f'<p class="note">{nights_bits} · 点交通段跳到详情</p>' if nights_bits else "")
            + "</section>"
        )
        cards = []
        for i, leg in enumerate(legs):
            icon = MODE_ICON.get(leg.get("mode", ""), "➜")
            kind = LEG_KIND_LABEL.get(leg.get("kind", ""), "")
            leg_time = (f'{leg["depart_time"]} 出发 → {leg["arrive_time"]} 到达'
                        if leg.get("depart_time") and leg.get("arrive_time") else leg.get("time", ""))
            when = leg.get("datetime") or " · ".join(
                str(x) for x in [leg.get("date", ""), leg_time] if x)
            meta = [x for x in [when, leg.get("duration", "")] if x]
            link_url = leg.get("booking_url") or leg.get("search_url") or leg.get("url")
            link_label = "预订" if leg.get("booking_url") else "查票价/班次"
            cards.append(
                f'<article class="leg-card" id="leg-{i}">'
                f'<div class="leg-head"><span class="leg-icon">{icon}</span>'
                f'<strong>{esc(leg.get("from",""))} → {esc(leg.get("to",""))}</strong>'
                + (f'<span class="chip">{esc(kind)}</span>' if kind else "")
                + f'<span class="chip">{esc(leg.get("mode",""))}</span>'
                + (f'<span class="cost">{money(leg.get("cost"), currency)}（估算）</span>' if leg.get("cost") else "")
                + "</div>"
                + (f'<p class="note">{" · ".join(esc(m) for m in meta)}</p>' if meta else "")
                + (f'<p class="note">{esc(leg.get("note",""))}</p>' if leg.get("note") else "")
                + (f'<p class="note">{esc(leg.get("cost_note",""))}</p>' if leg.get("cost_note") else "")
                + (f'<a class="map-link" target="_blank" rel="noopener" href="{esc(link_url)}">{link_label}</a>' if link_url else "")
                + "</article>"
            )
        transport_html = (
            '<section class="card"><h2>来回与城际交通</h2>'
            + "".join(cards)
            + '<p class="note">班次与票价为估算，预订时以预订页为准。</p></section>'
        )

    # --- advance-booking todo list ---
    todos = sorted_todos(plan)
    todos_html = ""
    if todos:
        rows = []
        for i, t in enumerate(todos):
            cat = str(t.get("category") or "其他")
            color = TODO_CAT_COLOR.get(cat, TODO_CAT_COLOR["其他"])
            prio = str(t.get("priority") or "")
            due_bits = [str(x) for x in [t.get("due"), t.get("due_date")] if x]
            due_label = " · ".join(due_bits)
            rel = " · ".join(str(x) for x in [t.get("city"), t.get("day")] if x)
            link = t.get("link") or t.get("url") or t.get("booking_url") or t.get("search_url")
            rows.append(
                f'<li class="todo"><label class="todo-check">'
                f'<input type="checkbox" data-todo="{i}" data-todo-title="{esc(t.get("title",""))}"'
                + (" checked" if t.get("done") else "")
                + f'></label><div class="todo-body"><div class="todo-head">'
                f'<span class="chip" style="background:{color}1a;color:{color}">{esc(cat)}</span>'
                + (f'<span class="chip prio-{esc(prio)}">优先级{esc(prio)}</span>' if prio else "")
                + f'<strong class="todo-title">{esc(t.get("title",""))}</strong>'
                + (f'<span class="todo-due">⏰ {esc(due_label)}</span>' if due_label else "")
                + "</div>"
                + (f'<p class="note">{esc(rel)}</p>' if rel else "")
                + (f'<p class="note">{esc(t.get("note",""))}</p>' if t.get("note") else "")
                + (f'<a class="map-link" target="_blank" rel="noopener" href="{esc(link)}">去预订/查询</a>' if link else "")
                + "</div></li>"
            )
        done0 = sum(1 for t in todos if t.get("done"))
        todos_html = (
            '<section class="card" id="todos"><h2>提前办 · Todo</h2>'
            f'<p class="note">需要提前预约、提前买票的事，按最晚办理时间排好了。'
            f'<span id="todo-progress">已完成 {done0}/{len(todos)}</span> · 勾选状态保存在本机浏览器里。</p>'
            f'<ol class="todo-list">{"".join(rows)}</ol></section>'
        )

    # --- day tabs + panels ---
    tabs, panels = [], []
    conflicts = compute_conflicts(plan)
    for i, day in enumerate(days):
        label = day.get("label") or f"第 {i+1} 天"
        date = day.get("date", "")
        city = day.get("city", "")
        sub = " · ".join(str(x) for x in [city, date] if x)
        warns_i = conflicts[i] if i < len(conflicts) else []
        badge = (f'<span class="warn-badge{"" if any(w["level"]=="error" for w in warns_i) else " amber"}">⚠ {len(warns_i)}</span>'
                 if warns_i else "")
        tabs.append(
            f'<button class="tab{" active" if i==0 else ""}" data-day="{i}" '
            f'onclick="showDay({i})">{esc(label)}{badge}<small>{esc(sub)}</small></button>'
        )
        day_cost = sum(float(it.get("cost") or 0) for it in day.get("items", []))
        flags = {}
        for w in (conflicts[i] if i < len(conflicts) else []):
            for ii in w.get("items", []):
                if w["level"] == "error" or ii not in flags:
                    flags[ii] = w["level"]
        rows = []
        for item_idx, item in enumerate(day.get("items", [])):
            place = item.get("place", "")
            name = item.get("name", place)
            cat = item.get("category", "other")
            transport = item.get("transport_to_next", "")
            note = item.get("note", "")
            cost = item.get("cost")
            link = ""
            if place:
                link = (f'<a class="map-link" target="_blank" rel="noopener" '
                        f'href="{map_url(place, city or destination)}">地图</a>')
            span = item_span(item)
            time_label = item.get("time", "")
            if span and item.get("duration_min") is not None:
                time_label = f"{time_label}–{fmt_time(span[1])}"
            item_cls = "item" + (" conflict" if flags.get(item_idx) == "error"
                                 else " warn-item" if flags.get(item_idx) == "warn" else "")
            rows.append(
                f'<li class="{item_cls}"><div class="time">{esc(time_label)}</div>'
                f'<div class="item-body"><div class="item-head">'
                f'<span class="dot" style="background:{CAT_COLOR.get(cat, CAT_COLOR["other"])}"></span>'
                f'<strong>{esc(name)}</strong>{link}'
                f'<span class="cost">{money(cost, currency) if cost else ""}</span></div>'
                + (f'<p class="note">{esc(note)}</p>' if note else "")
                + (f'<p class="transport">→ {esc(transport)}</p>' if transport else "")
                + "</div></li>"
            )
        theme = day.get("theme", "")
        warns_i = conflicts[i] if i < len(conflicts) else []
        banner = ""
        if warns_i:
            lvl = "error" if any(w["level"] == "error" for w in warns_i) else "warn"
            banner = (f'<div class="conflict-banner {lvl}">'
                      + "".join(f"<p>{esc(w['message'])}</p>" for w in warns_i) + "</div>")
        empty = "" if rows else '<p class="empty-day">这一天还没安排，点「调整行程」可以加</p>'
        panels.append(
            f'<section class="day-panel{" active" if i==0 else ""}" id="day-{i}">'
            + (f'<p><span class="chip city-chip">📍 {esc(city)}</span></p>' if city else "")
            + (f'<h3>{esc(theme)}</h3>' if theme else "")
            + banner + empty
            + f'<ol class="timeline">{"".join(rows)}</ol>' 
            + f'<p class="day-total">当天预计花费（不含住宿）：{money(day_cost, currency)}</p></section>'
        )

    lodging_html = ""
    if plan.get("lodging"):
        rows = "".join(
            f'<li>' + (f'<span class="chip city-chip">{esc(s.get("city"))}</span> ' if s.get("city") else "")
            + f'<strong>{esc(s.get("name",""))}</strong> {esc(s.get("nights",""))} 晚 · '
            f'{money(s.get("total_cost"), currency)}（估算）'
            + (f' · <a target="_blank" rel="noopener" href="{map_url(s.get("name",""), s.get("city") or destination)}">地图</a>' if s.get("name") else "")
            + (f'<br><span class="note">{esc(s.get("note",""))}</span>' if s.get("note") else "")
            + "</li>"
            for s in plan["lodging"]
        )
        lodging_html = f'<section class="card"><h2>住宿</h2><ul class="plain">{rows}</ul></section>'

    packing_html = ""
    if plan.get("packing"):
        items = "".join(
            f'<label class="check"><input type="checkbox" data-pack="{esc(p)}"> {esc(p)}</label>'
            for p in plan["packing"]
        )
        packing_html = (f'<section class="card"><h2>打包清单</h2><div class="checks">{items}</div>'
                        f'<p class="note">勾选状态保存在本机浏览器里。</p></section>')

    tips_html = ""
    if plan.get("tips"):
        tips_html = ('<section class="card"><h2>提醒</h2><ul class="plain">'
                     + "".join(f"<li>{esc(t)}</li>" for t in plan["tips"]) + "</ul></section>")

    plan_json = json.dumps(plan, ensure_ascii=False).replace("</", "<\\/")
    route_label = " → ".join(([origin] if origin else []) + city_names + ([origin] if origin and city_names else []))
    meta_bits = [b for b in [route_label or destination, dates, f"{travelers} 人" if travelers else "",
                             f"{len(days)} 天" if days else ""] if b]
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:#f6f7f9;color:#1f2937}}
header{{background:linear-gradient(135deg,#0f766e,#2563eb);color:#fff;padding:28px 20px}}
header h1{{margin:0 0 6px;font-size:28px}} header p{{margin:0;opacity:.9}}
main{{max-width:860px;margin:0 auto;padding:16px}}
.card{{background:#fff;border-radius:14px;padding:18px;margin:14px 0;box-shadow:0 1px 4px rgba(0,0,0,.06)}}
h2{{margin:0 0 12px;font-size:19px}} h3{{margin:4px 0 12px;color:#0f766e}}
.tabs{{display:flex;gap:8px;overflow-x:auto;padding:4px 0}}
.tab{{flex:0 0 auto;border:1px solid #d1d5db;background:#fff;border-radius:999px;padding:8px 16px;cursor:pointer;font-size:15px}}
.tab small{{display:block;font-size:12px;color:#6b7280}} .tab.active{{background:#0f766e;color:#fff;border-color:#0f766e}}
.tab.active small{{color:#d1fae5}}
.day-panel{{display:none}} .day-panel.active{{display:block}}
.timeline{{list-style:none;margin:0;padding:0}}
.item{{display:flex;gap:12px;padding:12px 0;border-bottom:1px solid #eef0f3}}
.time{{flex:0 0 52px;font-weight:600;color:#2563eb}}
.item-body{{flex:1}} .item-head{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}
.dot{{width:10px;height:10px;border-radius:50%;display:inline-block}}
.cost{{margin-left:auto;color:#ea580c;font-weight:600}}
.map-link{{font-size:13px;color:#2563eb;text-decoration:none;border:1px solid #bfdbfe;border-radius:999px;padding:1px 10px}}
.note{{margin:4px 0;color:#4b5563;font-size:14px}} .transport{{margin:4px 0;color:#6b7280;font-size:13px}}
.day-total{{text-align:right;font-weight:600}}
.bar-row{{display:flex;align-items:center;gap:10px;margin:8px 0}}
.bar-label{{flex:0 0 72px}} .bar-track{{flex:1;background:#eef0f3;border-radius:999px;height:14px;overflow:hidden}}
.bar-fill{{height:100%;border-radius:999px}} .bar-amt{{flex:0 0 130px;text-align:right;font-size:14px}}
.budget-meter{{background:#eef0f3;border-radius:999px;height:16px;overflow:hidden;margin:12px 0 6px}}
.budget-fill{{height:100%;background:#059669}} .budget-fill.over{{background:#dc2626}}
.budget-note{{margin:4px 0;color:#4b5563}}
.checks{{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}}
.check{{background:#f6f7f9;border-radius:10px;padding:8px 10px;cursor:pointer}}
.plain{{margin:0;padding-left:20px}} .plain li{{margin:6px 0}}
.route{{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:17px}}
.route-stop{{font-weight:700;background:#ecfdf5;border:1px solid #a7f3d0;border-radius:999px;padding:6px 14px}}
.route-leg{{color:#0f766e;text-decoration:none;border:1px dashed #5eead4;border-radius:999px;padding:4px 12px;font-size:14px;background:#f0fdfa}}
.leg-card{{border:1px solid #e5e7eb;border-radius:12px;padding:14px;margin:10px 0}}
.leg-head{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}
.leg-icon{{font-size:20px}}
.chip{{font-size:12px;background:#eef2ff;color:#3730a3;border-radius:999px;padding:2px 10px}}
.city-chip{{background:#ecfdf5;color:#065f46;font-weight:600}}
.todo-list{{list-style:none;margin:0;padding:0}}
.todo{{display:flex;gap:10px;padding:12px 0;border-bottom:1px solid #eef0f3;align-items:flex-start}}
.todo-check input{{width:20px;height:20px;margin-top:2px;cursor:pointer}}
.todo-body{{flex:1}} .todo-head{{display:flex;align-items:center;gap:8px;flex-wrap:wrap}}
.todo-due{{margin-left:auto;font-weight:700;color:#dc2626;background:#fef2f2;border-radius:999px;padding:2px 12px;font-size:14px}}
.todo.done .todo-title{{text-decoration:line-through;color:#9ca3af}}
.prio-高{{background:#fef2f2;color:#b91c1c;font-weight:700}} .prio-中{{background:#fff7ed;color:#c2410c}} .prio-低{{background:#f3f4f6;color:#4b5563}}
#todo-progress{{font-weight:700;color:#0f766e}}
footer{{text-align:center;color:#9ca3af;font-size:13px;padding:20px}}
{CSS_EDIT}
@media print{{.tabs,.toolbar,.row-btns,.add-btn,.mini-btn{{display:none!important}} .edit-input{{border:none;background:transparent;padding:0}} .todo{{break-inside:avoid}} .day-panel{{display:block!important}} body{{background:#fff}} .card{{box-shadow:none;border:1px solid #ddd}}}}
</style>
</head>
<body>
<header><h1 id="plan-title">{esc(title)}</h1><p id="plan-meta">{esc(" · ".join(str(b) for b in meta_bits))}</p></header>
<main>
<section class="card toolbar-card"><div class="toolbar">
<button type="button" class="tool-btn" id="edit-toggle">调整行程</button>
<button type="button" class="tool-btn" id="save-plan" style="display:none">保存行程</button>
<span id="edit-status">行程可以直接改：点「调整行程」改时间、地点、花费，安排可移到其他天，交通也能改；时间撞上了会在当天标红提醒。改完点「保存行程」。</span>
</div></section>
<noscript><section class="card"><p class="note">你的浏览器禁用了 JavaScript：下面是只读版行程；启用 JavaScript 后可以切换天数、勾选清单并调整行程。</p></section></noscript>
<div id="route-wrap">{route_html}</div><div id="todos-wrap">{todos_html}</div>
<div id="budget-wrap"><section class="card"><h2>预算一览</h2>{budget_html}{"".join(bars)}</section></div>
<div id="transport-wrap">{transport_html}</div>
<div id="days-wrap"><section class="card"><h2>逐日行程</h2><div class="tabs">{"".join(tabs)}</div>{"".join(panels)}</section></div>
<div id="lodging-wrap">{lodging_html}</div><div id="packing-wrap">{packing_html}</div><div id="tips-wrap">{tips_html}</div>
</main>
<div id="toast"><span data-toast-msg></span><button type="button" data-action="undo-delete">撤销</button></div>
<footer>金额与时间为估算，出行前请以官方信息为准 · 由 travel-plan-skill 生成 · 点「调整行程」可自由修改，改完点「保存行程」</footer>
<script id="plan-data" type="application/json">{plan_json}</script>
<script>{JS_PAGE}</script>
</body>
</html>
"""


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render plan.json to interactive HTML")
    ap.add_argument("plan", help="path to plan.json")
    ap.add_argument("-o", "--output", default="index.html", help="output HTML path")
    args = ap.parse_args(argv)
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    if not plan.get("days"):
        print("error: plan.json needs at least one day in 'days'", file=sys.stderr)
        return 1
    out = Path(args.output)
    out.write_text(render(plan), encoding="utf-8")
    _, total = collect_costs(plan)
    print(f"wrote {out} ({len(plan['days'])} days, estimated total {total:,.0f} {trip_info(plan)['currency']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
