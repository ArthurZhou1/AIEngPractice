#!/usr/bin/env python3
"""校验 trip.json 并注入模板，生成单文件行程页。"""
import datetime as dt, json, math, pathlib, sys

def mins(s):
    h, m = s.split(":"); return int(h) * 60 + int(m)

# 交通方式: (出发前需提前, 到达后需缓冲) 分钟，须与模板中的 MODES 一致
BUFFER = {"plane": (60, 60), "train": (30, 20), "bus": (15, 15), "other": (0, 0)}

def check(t):
    err, warn = [], []
    for k in ("title", "origin", "currency", "people", "budget", "legs", "cities", "days"):
        if k not in t: err.append(f"缺少字段 {k}")
    if err: return err, warn
    cities = {c["id"]: c for c in t["cities"]}
    legs = {l["id"]: l for l in t["legs"]}
    nights = sum(c["nights"] for c in t["cities"])
    if len(t["days"]) != nights + 1:
        err.append(f"days 应有 {nights+1} 天（总晚数+1），现在是 {len(t['days'])}")
    seen = set()
    def uniq(i):
        if i in seen: err.append(f"id 重复: {i}")
        seen.add(i)
    for l in t["legs"]:
        if l.get("selected") not in [o["id"] for o in l["options"]]: err.append(f"交通段 {l['id']} 的 selected 无效")
    for c in t["cities"]:
        if c.get("selected_hotel") not in [h["id"] for h in c["hotels"]]: err.append(f"{c['name']} 的 selected_hotel 无效")
        if len(c["hotels"]) < 2: warn.append(f"{c['name']} 只有 1 个住宿选项")
        for a in c.get("alternatives", []): uniq(a["id"])
    used = set()
    slots = []
    for n, d in enumerate(t["days"], 1):
        if d.get("city") not in cities: err.append(f"第{n}天的 city 无效")
        clock = mins(d.get("start", "09:00"))
        wd = None
        if t.get("start_date"):
            wd = (dt.date.fromisoformat(t["start_date"]) + dt.timedelta(n - 1)).isoweekday() % 7
        for it in d["items"]:
            uniq(it["id"])
            if "leg" in it:
                l = legs.get(it["leg"])
                if not l: err.append(f"第{n}天引用了不存在的交通段 {it['leg']}"); continue
                used.add(it["leg"])
                it_ = next((o for o in l["options"] if o["id"] == l.get("selected")), {})
                name = l["label"]
            else:
                it_, name = it, it.get("title", it["id"])
                for k in ("title", "duration", "cost", "per"):
                    if k not in it: err.append(f"{name} 缺少 {k}")
            if it_.get("fixed_start"): clock = mins(it_["fixed_start"])
            elif it_.get("open"): clock = max(clock, mins(it_["open"]))
            end = clock + it_.get("duration", 60)
            mode = it_.get("mode", "other") if ("leg" in it or it.get("type") == "transport") else None
            if mode is not None and mode not in BUFFER: err.append(f"{name} 的 mode 无效: {mode}"); mode = "other"
            slots.append(((n - 1) * 1440 + clock, (n - 1) * 1440 + end, mode, n, name))
            if it_.get("close") and end > mins(it_["close"]): warn.append(f"第{n}天：「{name}」结束时已过关门时间")
            if wd is not None and wd in it_.get("closed_weekdays", []): warn.append(f"第{n}天：「{name}」当天休息")
            clock = end + 30
        if clock - 30 > 22 * 60 + 30: warn.append(f"第{n}天结束太晚")
    slots.sort(key=lambda x: x[0])
    for i, a in enumerate(slots):
        for c in slots[i + 1:]:
            need = max(BUFFER[c[2]][0] if c[2] else 0, BUFFER[a[2]][1] if a[2] else 0)
            if c[0] - a[1] < need: warn.append(f"第{c[3]}天时间冲突：「{a[4]}」与「{c[4]}」")
    for i in legs.keys() - used: err.append(f"交通段 {i} 没有排进任何一天")
    if err: return err, warn
    p = t["people"]; rooms = t.get("rooms") or math.ceil(p / 2)
    mul = lambda x: x.get("cost", 0) * (p if x.get("per") == "person" else 1)
    total = 0
    for l in t["legs"]: total += mul(next(o for o in l["options"] if o["id"] == l["selected"]))
    for c in t["cities"]:
        total += next(h for h in c["hotels"] if h["id"] == c["selected_hotel"])["price"] * c["nights"] * rooms
    for d in t["days"]:
        total += cities[d["city"]].get("daily_allowance", 0) * p
        total += sum(mul(i) for i in d["items"] if "leg" not in i)
    print(f"合计 {total:,.0f} {t['currency']} / 预算 {t['budget']:,.0f}")
    if total > t["budget"]: warn.append(f"超预算 {total - t['budget']:,.0f}")
    return err, warn

def main():
    if len(sys.argv) != 3: sys.exit("用法: build.py trip.json trip.html")
    t = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    err, warn = check(t)
    for w in warn: print("提醒:", w)
    if err:
        for e in err: print("错误:", e)
        sys.exit(1)
    tpl = (pathlib.Path(__file__).parent.parent / "assets" / "template.html").read_text(encoding="utf-8")
    data = json.dumps(t, ensure_ascii=False).replace("<", "\\u003c")
    title = t["title"].replace("&", "&amp;").replace("<", "&lt;")
    pathlib.Path(sys.argv[2]).write_text(tpl.replace("__TITLE__", title).replace("__TRIP_JSON__", data), encoding="utf-8")
    print("已生成", sys.argv[2])

if __name__ == "__main__":
    main()
