# 计划数据格式

写计划数据前读这份。完整空模板在 `assets/plan-template.json`，复制它改数值最稳妥。数据文件在内部叫 plan.json，这个名字只给 AI 和脚本看，不要在对用户的话里提，用户只需要知道最后拿到一个行程页面。

## 顶层字段

- `title`：行程标题，如「日本 7 天之旅」。
- `trip`：出发地和城市列表，见下。
- `transport_legs`：每段长途交通，见下。
- `days`：逐日行程数组。
- `lodging`：住宿数组，每城一段。
- `todos`：提前办清单数组，见下。
- `packing`：打包清单，字符串数组，8–12 项。
- `tips`：提醒，字符串数组，3–5 条。

单城市旧格式（顶层 `destination` 等、不写 `trip` 和 `transport_legs`）仍兼容渲染，但新计划一律用下面的多城市结构，单城市也一样写，这样来回交通和 Todo 都齐全。

## trip

```json
{
  "origin": "上海",
  "destinations": [{"name": "东京", "nights": 2}, {"name": "京都", "nights": 3}],
  "travelers": 2,
  "budget_total": 500000,
  "currency": "¥",
  "preferences": "美食和老街，节奏适中"
}
```

## transport_legs 交通段

去程、城际、返程每段一条，费用自动计入预算的「长途交通」类，和市内交通分开；总花费 = 长途交通 + 各天花费 + 住宿。

每段字段：

- `kind`：`outbound`（出发地到第一城）/ `intercity`（城与城之间）/ `return`（最后一城回出发地）
- `from`、`to`：起止地点
- `mode`：飞机 / 新干线 / 火车 / 巴士 / 自驾 / 渡轮
- `day_index`：第几天，0 起；冲突检查靠它把交通段对到具体那天
- `date`：给人看的日期文案，如「第 1 天」
- `depart_time`、`arrive_time`：具体出发和到达时刻，HH:MM；冲突检查靠它算缓冲
- `time`：给人看的时段文案，如「08:30 出发 → 12:30 到达（示例时间，可改）」
- `duration`：时长文案，如「约 3 小时」
- `cost`、`cost_note`：费用估算和说明，如「2 人估算，以预订页为准」
- `search_url` 或 `booking_url`：查真实班次票价的链接
- `note`：行李、换乘提醒

不编造班次和票价：时刻写示意并在 `time` 里标注「示例时间，可改」，费用标估算；用户已订好票就写真实信息并注明已订。

## days 逐日行程

每天：`label`（如「第 1 天」）、`city`（当天在哪个城市）、`date`、`theme`（当天主题一句话）、`items`（安排数组）。

每个安排：

- `time`：开始时刻 HH:MM
- `duration_min`：停留时长，分钟（或用 `end_time`）；页面靠它检查重叠和冲突，写实
- `name`：安排名称
- `place`：地图上能搜到的地名，页面用它生成地图链接
- `category`：只能用 `long_transport`（长途交通，一般由交通段自动计入）/ `transport`（市内交通）/ `stay`（住宿）/ `food`（餐饮）/ `tickets`（门票活动）/ `shopping`（购物）/ `other`（其他）
- `cost`：预计花费，估算
- `note`：为什么去、注意什么
- `transport_to_next`：去下一站怎么走、多久

## lodging 住宿

每城一段：`city`、`name`（酒店名或区域）、`nights`、`total_cost`（总价估算）、`note`。不要把住宿塞进某一天的花费里。

## todos 提前办清单

页面在路线总览下方按最晚办理时间排序展示，可勾选，勾选状态存浏览器。没有 `todos` 时页面不显示这一区。

每条字段：

- `title`：要办的事
- `category`：机票 / 住宿 / 门票预约 / 餐厅预约 / 签证证件 / 交通票 / 其他
- `due`：提前量文案，如「出发前 30 天」；日期已知可加 `due_date`
- `due_days_before`：数字，排序用，越大越早办
- `priority`：高 / 中 / 低
- `link`：预订或查询链接
- `note`：说明，热门预约写「以官网为准，需核实」
- `city`、`day`：可选，关联城市和天
- `done`：默认 false，用户已订好的写 true

不编造开票日期和确切放票时间，只给提前量建议加链接。
