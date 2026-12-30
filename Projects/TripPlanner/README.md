# Trip Planner · 旅行计划 Skill ✈️

说一句话，Claude 帮你生成一个**可点击、可调整的旅行计划页面**：多城市、来回和城际交通、逐日行程、预算一览。页面上点「调整行程」就能改时间、时长、名称和花费，改完点「保存行程」存进浏览器；改交通撞了时间，当天顶部会标红提醒，改回去自动消失。

这是 **AZ说AI · AI 工程实践** 第一期的配套代码，是在 Claude 里用官方 **skill-creator** 一步步做出来的那一版。视频教的是怎么做你自己的 Skill，旅行计划只是案例。

> ⚠️ **许可证：不可商用。** 本项目采用 [PolyForm Noncommercial License 1.0.0](LICENSE)：个人学习、研究、爱好项目等非商业用途可以自由使用、修改和分享；**商业用途不在授权范围内**。

## 先看示例

`examples/tokyo-kyoto-example.html` 是这个 Skill 实际生成的一张行程页面（东京·京都示例，金额为估算）。下载下来双击打开，就能点着看、试着调整。

## 怎么在 Claude 里跑

### 方法一：claude.ai 网页版

1. 把 `trip-planner` 文件夹打包成 zip（顶层文件夹名必须是 `trip-planner`，里面是 `SKILL.md`）。仓库里只放源代码，自己打包一行命令：

   ```bash
   cd Projects/TripPlanner && zip -r trip-planner.zip trip-planner
   ```

2. 打开 [claude.ai](https://claude.ai)，进 **Settings → Capabilities**，打开 **Create and edit files**。
3. 进 **Explore → Plugins → Add → Upload plugin**，把 `trip-planner.zip` 传上去并打开它。
4. 新开一个对话，直接说需求，比如：

   > 我从上海出发，东京 2 晚、京都 3 晚、大阪 2 晚，2 个人，预算 50 万日元，喜欢美食和老街，节奏适中。帮我做旅行计划。

   也可以输入 `/trip-planner` 明确调用。Claude 会收集出发地、城市和晚数、预算、人数、偏好，查证价格（查不到的标「估算」），最后交付一个行程页面文件，下载后用浏览器打开。

### 方法二：Claude Code

```bash
git clone https://github.com/ArthurZhou1/AIEngPractice.git
cp -r AIEngPractice/Projects/TripPlanner/trip-planner ~/.claude/skills/
```

然后在 Claude Code 里输入 `/trip-planner`，或直接说你的旅行需求。

## 页面能调整什么

- 点「调整行程」进入调整模式：改每个安排的时间、停留时长、名称、花费，能增删、上下移动、移到其他天；交通段的出发/到达时间、方式、费用也能改，预算跟着重算。
- 只有点「保存行程」才存进当前浏览器，刷新后还在；没保存的修改刷新后丢弃。
- 实时检查时间冲突：安排重叠、离出发太近（飞机提前 60 分钟到机场、火车提前 30 分钟到站）、正在路上还排活动、刚到达就赶下一站——在当天行程顶部和相关安排上标红，改好自动消失。

## 目录结构

```
TripPlanner/
├── trip-planner/            # Skill 本体，整个文件夹就是 Skill
│   ├── SKILL.md             # 触发条件和工作流程
│   ├── references/schema.md # 行程数据格式
│   ├── assets/template.html # 页面模板（交互、预算、冲突检查）
│   └── scripts/build.py     # 数据 + 模板 → 行程页面
├── examples/                # 实际生成的示例页面
├── LICENSE
└── README.md
```

## 许可证

Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). Commercial use is not permitted.
