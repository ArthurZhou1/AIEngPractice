# trip.json 格式

金额为数字，单位是 `currency`。`per` 为 `"person"`（按人）或 `"group"`（全组一笔）。

```json
{
  "title": "东京·京都 5 晚",
  "origin": "上海",
  "currency": "CNY",
  "people": 2,
  "rooms": 1,
  "budget": 20000,
  "start_date": "2027-04-12",
  "preferences": ["美食", "节奏适中"],
  "assumptions": ["预算含往返机票"],
  "notes": ["汇率 1 CNY = X JPY，查询于 YYYY-MM-DD"],
  "legs": [
    {"id": "out", "label": "上海 → 东京", "selected": "a",
     "options": [{"id": "a", "name": "直飞", "cost": 1800, "per": "person",
                  "mode": "plane", "fixed_start": "09:00", "duration": 180, "note": "", "url": "", "estimated": true}]}
  ],
  "cities": [
    {"id": "tyo", "name": "东京", "nights": 3, "daily_allowance": 150,
     "selected_hotel": "h1",
     "hotels": [{"id": "h1", "name": "上野商务酒店", "area": "上野", "price": 700, "note": "", "url": "", "estimated": true}],
     "alternatives": [{"id": "alt1", "title": "根津美术馆", "duration": 90, "cost": 75, "per": "person"}]}
  ],
  "days": [
    {"city": "tyo", "title": "抵达", "start": "09:00",
     "items": [
       {"id": "d1-1", "leg": "out"},
       {"id": "d1-2", "title": "浅草寺", "type": "sight", "duration": 90, "cost": 0, "per": "person",
        "place": "浅草寺 东京", "note": "", "url": "", "estimated": false,
        "open": "06:00", "close": "17:00", "closed_weekdays": []}
     ]}
  ]
}
```

说明
- `start_date`、`open`、`close`、`closed_weekdays`、`url`、`note` 可省略。`closed_weekdays` 用 0=周日 … 6=周六。
- `daily_allowance`：每人每天的市内交通和零碎开销。正餐如果列为活动，这里就不要再算。
- `hotels[].price`：每间每晚。
- `type`：`sight`、`food`、`shop`、`rest`、`transport`。
- 带 `leg` 的项目，名称、费用、时间取自该段当前选中的交通选项。
- 所有 `id` 全局唯一（同一段交通内的选项 id 只需段内唯一）。
- `fixed_start` 用当地时间；跨时区的 `duration` 填两地钟表时间之差（含时差）。
- `days` 按顺序排列，长度 = 各城市晚数之和 + 1。
- `mode`（交通选项和 `type: "transport"` 的项目都要填）：`plane`、`train`、`bus`、`other`。冲突检查靠它决定要提前多久。
- 进出机场、车站的接驳单独列一个 `type: "transport"` 项目，否则页面发现不了"赶不上飞机"。
