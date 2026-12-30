# 旅行计划 Skill ✈️

说一句话，生成一个**可点击交互的旅行计划页面**，支持**多城市 + 来回交通 + 提前预约 Todo + 页面自由编辑**：路线总览一眼看清、要提前订的票和预约排成清单、逐日行程点着切换、预算花在哪一目了然、每个地点一键跳地图、打包清单能勾选。

![页面长这样](https://img.shields.io/badge/单文件HTML-离线可用-brightgreen)

> ⚠️ **许可证：不可商用。** 本项目采用 [PolyForm Noncommercial License 1.0.0](LICENSE)：个人学习、研究、爱好项目等非商业用途可以自由使用、修改和分享；**商业用途不在授权范围内**。

页面包含：
- 🧭 **路线总览**：出发地 → 城市A → 城市B → 出发地，点任意交通段跳到详情
- ✅ **提前办 · Todo**：机票、酒店、门票预约、餐厅订位、签证、保险流量——按最晚办理时间排序，提前量醒目标注，带预订链接，勾选进度保存在浏览器里
- 🚄 **来回与城际交通**：去程/城际/返程每段一张卡（方式、时段、时长、费用估算、查票链接、行李提醒）
- 📊 **预算一览**：长途交通/市内交通/住宿/餐饮/门票/购物分类条形图 + 总预算进度条（超支变红）
- 🗓️ **逐日行程**：点天数切换并标注所在城市，时间线排好每个景点、吃饭和交通衔接
- 📍 **地图链接**：每个地点旁边一个「地图」按钮，点开就是 Google 地图搜索
- 🎒 **打包清单**：复选框勾选，状态保存在浏览器里，关掉再打开还在
- ✏️ **自由调整**：点「调整行程」，每天的行程随便调——改时间/停留时长/地点/花费，安排可移到其他天，整天可加可删，交通段的时间方式费用也能改；改完点「保存行程」
- ⚠️ **时间冲突提醒**：改了交通或安排如果撞时间（重叠、离出发太近来不及到机场/车站、正在路上还排活动、刚到达就赶下一站、一天太满、太久没吃饭），会在那天的行程顶部标红说清哪撞了哪，天数标签也有 ⚠ 计数，改好自动消失
- 🖨️ **打印友好**：打印时自动展开全部天数；手机上也能看

## 先看示例

- `examples/japan-7days/index.html` — **多城市示例**：上海 → 东京 2 晚 → 京都 3 晚 → 大阪 2 晚 → 上海，含来回航班、新干线和城际火车段。
- `examples/kyoto-3days/index.html` — 京都 3 天单城市示例（旧数据格式，仍然兼容）。

下载下来双击就能打开点着玩。金额都是估算，换成你的目的地时 AI 会重新算。

## 怎么用

### 方法一：claude.ai 网页版（最简单，不用装任何东西）

1. 准备 **`travel-plan.zip`** 上传包。注意：**这个 zip 不在本仓库里**（仓库只放源文件），有两种拿法：
   - **直接用现成的 zip**：用视频简介 / 分享里附带的 `travel-plan.zip` 文件（不要解压，直接上传）。
   - **从仓库自己打包**：克隆本仓库后，按下面命令把源文件组装成 `travel-plan/` 文件夹再压缩（zip 里顶层必须是 `travel-plan/`，内含 `SKILL.md`、`scripts/render.py`、`templates/plan-template.json`、`LICENSE`）：

     ```bash
     git clone https://github.com/ArthurZhou1/AIEngPractice.git
     mkdir -p travel-plan/scripts travel-plan/templates
     cp AIEngPractice/Projects/TravelPlanSkill/SKILL.md AIEngPractice/Projects/TravelPlanSkill/LICENSE travel-plan/
     cp AIEngPractice/Projects/TravelPlanSkill/scripts/render.py travel-plan/scripts/
     cp AIEngPractice/Projects/TravelPlanSkill/templates/plan-template.json travel-plan/templates/
     zip -r travel-plan.zip travel-plan
     ```

2. 打开 [claude.ai](https://claude.ai)，进 **Settings → Capabilities**，打开 **Code execution**（代码执行）。免费版 / Pro / Max 都可以上传 Skill。
3. 进 **Customize → Skills**，点上传，把 `travel-plan.zip` 传上去。
4. 新开一个对话，直接说你的需求，比如：

   > 我从上海出发，东京 2 晚、京都 3 晚、大阪 2 晚，2 个人，预算 50 万日元，喜欢美食和老街，节奏适中。帮我做旅行计划。

5. Claude 会生成一个 **`index.html`** 文件给你下载。下载后双击用浏览器打开，就是可点击的行程页面（离线也能看，可以直接发给同行的人）。

### 方法二：Claude Code（命令行）

1. 把 Skill 放进 `~/.claude/skills/`，文件夹名必须叫 **`travel-plan`**（和 Skill 名一致），最终路径是 `~/.claude/skills/travel-plan/SKILL.md`。两种拿法：
   - 有现成的 `travel-plan.zip`：`unzip travel-plan.zip -d ~/.claude/skills/`（zip 里已经是 `travel-plan/` 文件夹）。
   - 从仓库来：先按方法一的命令组装出 `travel-plan/` 文件夹，再 `mkdir -p ~/.claude/skills && cp -r travel-plan ~/.claude/skills/`。（仓库里的项目文件夹叫 `TravelPlanSkill`，不能原样改个名就完事——里面还混着示例和测试文件；按上面只取 `SKILL.md`、`LICENSE`、`scripts/render.py`、`templates/plan-template.json` 四件。）
2. Claude Code 需要付费计划。在 Claude Code 里输入 `/travel-plan`，或直接用自然语言说需求，比如「帮我做个京都 3 天的旅行计划」。
3. 生成的 `index.html` 会保存在当前目录，Claude 会告诉你路径，双击用浏览器打开即可。

### 方法三：复制 Prompt（不用 Skill 框架）

打开 `prompt.md`，把整段复制给任意 AI，填上你的需求。

### 方法四：自己改数据手动生成

```bash
# 1. 复制模板，改成你的行程
cp templates/plan-template.json my-plan.json
# 2. 生成页面（Python 3 自带，不用装任何东西）
python3 scripts/render.py my-plan.json -o index.html
# 3. 双击 index.html 打开
```

## 文件结构

```
TravelPlanSkill/                    # 本仓库里的项目文件夹（仓库里没有 zip，见方法一自己打包）
├── SKILL.md                        # Skill 定义（name: travel-plan）：流程、规则、质量检查
├── LICENSE                         # PolyForm Noncommercial 1.0.0（不可商用）
├── prompt.md                       # 复制即用的提示词
├── scripts/render.py               # plan.json → 交互 HTML（零依赖）
├── tests/conflict.test.mjs         # 冲突检测/跨天移动/保存的自动化测试（node tests/conflict.test.mjs）
├── templates/plan-template.json    # 空模板
└── examples/
    ├── japan-7days/                # 多城市：东京→京都→大阪，含来回交通
    └── kyoto-3days/                # 单城市：京都 3 天（旧格式兼容）
```

注意命名：Skill 名是 `travel-plan`，所以 claude.ai 上传包（`travel-plan.zip`，不在仓库里，用附带文件或按方法一自己打包）里、以及 Claude Code 的 `~/.claude/skills/` 里，文件夹都必须叫 `travel-plan`；仓库里的项目文件夹叫 `TravelPlanSkill`，组装时只取上面四件源文件。

## 多城市数据长什么样

`plan.json` 里加 `trip`（出发地 + 城市列表）和 `transport_legs`（每段长途交通），每一天和每段住宿标 `city`：

```json
{
  "trip": {"origin": "上海",
           "destinations": [{"name": "东京", "nights": 2}, {"name": "京都", "nights": 3}],
           "travelers": 2, "budget_total": 500000, "currency": "¥"},
  "transport_legs": [
    {"kind": "outbound", "from": "上海", "to": "东京", "mode": "飞机",
     "day_index": 0, "date": "第 1 天", "depart_time": "08:30", "arrive_time": "12:30", "duration": "约 3 小时",
     "cost": 90000, "cost_note": "2 人估算，以预订页为准",
     "search_url": "https://www.google.com/travel/flights", "note": "行李提醒"},
    {"kind": "intercity", "from": "东京", "to": "京都", "mode": "新干线", "...": "..."},
    {"kind": "return", "from": "京都", "to": "上海", "mode": "飞机", "...": "..."}
  ],
  "days": [{"label": "第 1 天", "city": "东京", "items": ["..."]}],
  "lodging": [{"city": "东京", "name": "浅草附近酒店", "nights": 2, "total_cost": 40000}]
}
```

长途交通费用自动计入预算的「长途交通」类，和市内交通分开算。单城市旧格式不用改，照样能生成。

## 提前办 Todo 数据长什么样

`plan.json` 里加 `todos` 数组，页面会在路线总览下面生成「提前办 · Todo」清单（按提前量从早到晚排，勾选状态存浏览器）：

```json
{
  "todos": [
    {"title": "检查护照有效期 + 办日本签证", "category": "签证证件",
     "due": "出发前 60 天", "due_days_before": 60, "priority": "高",
     "link": "https://www.google.com/search?q=日本签证+办理",
     "note": "以领馆/代办最新要求为准", "done": false},
    {"title": "预约涩谷 SKY 日落时段门票", "category": "门票预约",
     "due": "出发前 30 天", "due_days_before": 30, "priority": "高",
     "city": "东京", "day": "第 2 天",
     "note": "热门时段很快售罄；开票时间和余票以官网为准，需核实", "done": false}
  ]
}
```

`category` 可选：机票 / 住宿 / 门票预约 / 餐厅预约 / 签证证件 / 交通票 / 其他。`due` 是给人看的提前量文案（日期已知也可加 `due_date`），`due_days_before` 是排序用的数字。AI 生成计划时会自动把机票、酒店、门票预约、餐厅、签证、保险、流量这些提前事项列进清单，只给提前量建议 + 链接，不编造开票日期。没有 `todos` 时页面不显示这一区，旧计划照样能生成。

## 页面里直接改行程

生成的页面顶部有「调整行程」按钮，不用找 AI 就能自己调：

- **调整行程**：点开后每天的行程都能自由调——每个安排的时间、停留时长、名称、地图地名、类别、备注、去下一站、花费都能改；每条安排可 ↑↓ 移动、**移到其他天**或删除（删错可撤销），每天底部可「＋ 添加行程」，整天可加可删，天名/城市/日期/主题可改。**交通段也能改**：方式、哪一天、出发/到达时间、从哪到哪、费用，路线总览和预算跟着更新。「提前办 Todo」和打包清单也能增删改。改花费时预算**实时重算**；改地名时「地图」链接自动跟着变。
- **时间冲突当场标出来**：比如把新干线改早了、和上午的安排太近，那天的行程顶部立刻出现红色提醒，写清「几点「什么安排」和几点的哪趟车太近，至少提前 30 分钟到车站」，冲突的安排被红框框住，天数标签上也有 ⚠ 数字；不用保存、不用刷新，改好提醒自己消失。安排时间重叠、一天排太满、连续太久没吃饭也会提醒（黄色）。
- **保存行程**：调整时出现的按钮，点了才保存。保存的修改存在本机浏览器（localStorage，按行程区分），刷新、关掉重开都还在；没点保存就刷新，这次调整不会保留。Todo 和打包清单的勾选不用调整，勾完立即保存。注意保存只存在这台设备这个浏览器里，换设备或清缓存就没有了。

## 说明

- 所有金额、时间为估算，班次票价以预订页为准；AI 被要求不编造班次、营业时间、票价和开票日期，只给提前量建议和查询链接。
- 生成的页面是单个 HTML 文件，无外部依赖，离线可开，可直接发给同行的人。
- 小改直接在页面里调整（包括加减天数、挪安排、改交通）；换城市这类大改找 AI 重新生成，不要手改 HTML。

---

AZ说AI · AI 工程实践 第一期配套项目：先实现、验收，再拍视频跟着做。

## 许可证

Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). Commercial use is not permitted. 个人学习、研究、爱好项目等非商业用途可以自由使用、修改和分享；商业用途不在授权范围内。
