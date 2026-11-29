# 图谱仪表盘数据细则（第 6 步必读）

六类主图：①文章引用关系网络 ②主题分布 ③比较分析 ④总体趋势 ⑤因素→结局影响关系 ⑥研究方法思维导图。
**第七类（双入口版最后一张）：⑦语义关系图谱**（节点=池内论文；边=支持/改进/冲突/差异；见 §9）。
渲染一律用预置脚本 `scripts/build_dashboard.py`（不得临场另写渲染代码），数据按本文件准备成 `dashboard_data.json`。

## 1. 范围规则

- `scopes.all` = 不限年限范围，恒生成；`scopes.limited` = 用户年限限定范围，**仅当确认点 3 未选年限 D"不限"时生成**。年限选 D 只出不限范围（仪表盘自动隐藏切换 tab）。
- ①②⑤⑥ 双范围各一份；③④ 固定不限范围。
- ②③④ 的计数来自 OpenAlex **全量命中聚合**（group_by，不下载论文，可达数万篇口径）；①⑤⑥ 来自 ≤50 篇论文池。两类口径在仪表盘页脚已注明，对话呈现时同样说清"分布/趋势是全量命中口径，网络/图谱/导图是池内口径"。
- **移动端渲染约束（硬性）**：全部图 `animation: false`；引用网络与知识图谱**不得用 `layout:'force'`**，须先同步预计算坐标、以 `layout:'none'` + data 的 x/y 渲染（力导向模拟依赖动画帧，部分手机浏览器不执行→整图空白）；树图设 `animationDurationUpdate: 0`。build_dashboard.py 已内置该实现。
- **点击回溯一致性（硬性）**：①（球=文献）点击出详情；⑤（球=因素/结局）点击球或箭头出关联论文清单；⑥ 点击方法结点出论文清单——三张池内图一脉相承，任何一张都不得出现"点了没反应"的死球。**⑤的球=因素/结局、①的球=文献，含义不同不得混用。**

## 2. 聚合统计（②③④的数据）

术语 OR 合并 = 把用户选定术语逐个 `--query` 传入（脚本按 OR 合并）。

```
python3 {skill_dir}/scripts/search_papers.py openalex --query <t1> --query <t2> --stats year  --out <dir>/stats_year.json          # ④ 总体趋势
python3 ... --stats topics --out <dir>/stats_topics_all.json                                                                      # ② 不限
python3 ... --stats topics --from-year <当前年-N> --out <dir>/stats_topics_limited.json                                            # ② 限定（选D跳过）
python3 ... --topic-series <topic_id> --out <dir>/stats_series_<i>.json                                                           # ③ 前4主题各一次
```

- ④ = stats_year.json 的 groups（year→count）。
- ② = 对应 stats_topics_*.json 的 groups 前 40（name→count）。
- ③ = stats_topics_all.json 命中量前 4 的 topic，各取其 --topic-series 年度序列；name 用 topic 显示名。
- **汉化**：topics 与 compare 的每条须附 `name_zh`（LLM 译成准确通顺的中文，专名缩写可保留，如"车载自组织网络（VANETs）"）。仪表盘一律显示中文，鼠标悬停展示中英对照；文字描述也用中文。
- 聚合失败（网络/限流）重试一次仍败：该图数据置空数组，仪表盘如实显示"无数据"，并在 search_log 与交付说明注明，**不得用池内计数冒充全量口径**。

## 3. 引用网络（①，每范围）

- 结点 = 该范围池内每篇：`id` 用 OpenAlex id（arXiv 篇用 "arxiv:<id>"），`ref`、`label`、`title`、`authors`、`year`、`venue`、`cited`、`url`、`excerpt`（摘要前 200 字，无摘要省略）。
- `label` 格式仿参考图："姓, 名首字母 年份"，如 `Holdridge, J 2005`（取 authors[0]，姓=末 token、名首字母=首 token 首字母；单名作者原样+年份）。
- 边 = 池内互引：A 的 `referenced_works` 含 B 的 id → `{"s": A.id, "t": B.id}`（s 引用 t）。只认真实互引，不补边。
- 池内互引边 <3 时允许补一次"高被引样本"：`--sort citations --limit 30`（不限范围、无 from-year）取回并入**仅图谱用**结点（`ref` 置 null、label 同规则），边仍只认真实 referenced_works；补充结点不得进入写作池/引用编号，记 search_log。限定范围不补样本。
- **气泡大小与标注（硬性）**：球径 ∝ 被引数（渲染式 10+8×ln(1+被引)，约 10-56px——被引越多球越大，不封顶）；**被引数前 12 的大球必须常显标注**（label 同规则），小球默认不标、悬停看详情，提供"显示全部标注"开关——不得"全是光球没标注"，也不得所有球挤满字。页面注明"球越大=被引越多"；点击结点→右侧详情面板（含原文/题录链接与池内引文关系）。

## 4. 因素→结局影响关系图谱（⑤，每范围 · 级联判定器）

**球的含义（硬性）**：⑤ 的每个球 = **研究内容里的因素或结局**（如"降雨""路面湿滑""超速""疲劳驾驶"→"事故严重程度"），**不是文献**——文献只出现在点击后的论文清单里。① 的球才是文献；两张图球的含义不同，不得混用。**关系本身不得做成球**：一条关系 = 因素 → 结局的箭头。

构建（级联判定器）：
1. **报名卡**：池内每篇有摘要者抽取（因素 | 结局 | 极性（正/负/无）| 效应量（OR/β/HR/RR/系数等原文数字）| 摘要原句）。无摘要篇不参与（约束 4）。
2. **因素/结局归并**：同义因素合并为同一结点（降雨≡下雨天）；结局通常收敛为少量枢纽（如"事故严重程度""事故风险"）；结点名须能在摘要原句中核到（原名或可追溯的同义缩写）；孤立单篇因素可保留（1 篇边），但不得硬造。
3. **逐篇判定**：**规则层优先**——摘要明确给出数值与方向（如 "OR = 2.03, 95% CI 1.36-3.04"、"increased/decreased risk"）直接判极性+效应量；规则判不了 → LLM 按摘要文本蕴含判；摘要不足以判 → **不投票**（约束 6）。
4. **边**：边 = 因素→结局；`support` = 支撑篇数（真实文章数）；渲染绿色=正向（加重/增强）、红色=负向（减轻/削弱），线越粗=篇数越多。**连线上不显示文字标签**（2026-11-20 起；效应量、篇数、争议标记一律进悬停 tooltip 与右侧面板——用户裁定"线上的字冗余，单击点开能看到细节就行"）。同一对因素→结局出现相反极性时**两条边并存**（各自篇数，`disputed=true`，tooltip/面板标注"（争议）"）；同一对多值效应量取最常见/代表性原文值并在面板说明口径，不得编造。
5. **台账**：每票一行记入 `<dir>/graph_evidence.md`：因素→结局 | 极性 | ref_no | 摘要原句（逐字）。挂不上原句的票删除。
6. **点击回溯（硬性）**：点击因素/结局结点或色带 → 右侧面板列出该结点/该关系涉及论文（[ref] 作者 年份 + 标题 + 原文链接，字段缺就省）——与①引用网络一脉相承。**点击同时仅选中项发光/高亮、其余压暗，再点同一对象取消**；桑基无缩放（见下条）。
7. 凝练不出任何可核验的"因素→结局"对 → 该范围 knowledge 置空，仪表盘如实提示"未凝练出可核验的影响关系（不硬造）"。
8. 旧版"结论对/支持-不支持"数据仍兼容渲染（无 `polarity` 字段时自动走旧模式），但**新运行一律按本节因素→结局口径生成**。
9. **满血版渲染＝桑基图（2026-11-20 用户裁定，对齐参考稿的桑基排版）**：用 ECharts `sankey`（不再是 graph 力导向）。**分层自动**：因素列 →（存在链式关系时自动加中间列，如 因素→中间结点→结局）→ 结局列，列数由链路长度决定；`nodeAlign:'justify'`、`nodeWidth:14`、`nodeGap:16`、`layoutIterations:32`、`draggable:false`；左右留白（右侧预留标签区：宽屏 330 / 窄屏 190）。**连线一律不显示任何文字标签**（效应量/篇数点击后在右侧面板看——用户原话"线上的字冗余，单击点开能看到细节就行"）；带宽=支撑篇数（value≥1）；连线颜色=极性：正向 `rgba(52,211,153,.42)`、负向 `rgba(251,113,133,.46)`，curveness .5。结点标签 `position:'right'`、distance 6、`width` 宽屏 240 / 窄屏 150、overflow break，**不与结点/图标重叠**；结点色=因素 `#38bdf8`、结局 `#f59e0b`；选中结点发光（shadowBlur≈24 + 亮描边）。**桑基结点对象严禁带 `id` 字段（2026-11-20 实机 bug）**：ECharts sankey 会把 `id` 当作结点标识——标签显示成 ID、连线按 `name` 匹配失败、整图布局塌缩到左上角零尺寸；点击回溯一律用 `name→byId` 反查真实 ID。**桑基不支持缩放**：⑤ 卡内不设点按缩放/手势缩放控件，只保留"重置视图"（清空选中）；连线点击走 ECharts 原生事件（`dataType:'edge'`），无需 zr 兜底。**右侧留白按结局标签自适应**：`right = min(280, 30 + 结局名最大字数×12)`（宽屏）/ 窄屏 `min(150, 24 + 同一值×10)`——固定 330 会在结局名较短时留下大片空白（2026-11-20 二次投诉）。**点击聚焦放大特写（桑基无原生 zoom）**：以点击点为 `transform-origin` 给 canvas 加 CSS `scale(1.5)`（结点）/ `scale(1.3)`（色带）、`transition: transform .3s ease`、容器 `overflow:hidden` 裁剪；点击同一对象取消或"重置视图"时还原 `transform=''`（每次重渲染先清再按点击重设）；位图放大文字略软属预期。**轻量版同构**：`static_charts.factor_graph` 同步为桑基式静态图——自动分层（因素→中间→结局）、色带宽度∝篇数、绿/红=极性、**连线上无文字**、结点标签右侧、右留白按结局标签自适应、高度按列内容自适应；结点/色带保留 `data-panel` 点击看论文。

## 5. 研究方法思维导图（⑥，每范围）

- **两张分类不得混用（硬性）**：第 5 步"分堆"是**主题堆**（这个领域在谈什么）；⑥是**方法树**（这些研究是怎么做出来的）。**方法树不得复用堆名/子堆名作任何分支**——根以外的每一级都必须是方法名词。历史事故：按"堆 → 方法类"出图，整棵树长成"领域综述与路线图 / LLM 智能体与自主发现 / 基准与领域适配…"，与"研究方法"无关。
- **先定义"研究方法"再分类（硬性，先写判定卡）**：方法 = 论文**如何获得数据 + 用什么技术测量/分析**，落在两类词上：①数据获取手段（问卷、实验、观测、仪器、二次数据库、文献语料、系统检索）；②分析/测量技术（回归、结构方程、机器学习、模拟计算、元分析、基准评测等）。**不是方法、不得作分支名**：研究主题/任务目标（如"车型风险对比""实验设计与优化""LLM 智能体与自主发现"）、比较目的（如"中美比较"）、研究对象、变量与数据处理步骤（如"暴露量校正"）——出现即重新归类。**分类前先在 search_log.md 写一节"方法判定卡"（定义 + 正例×3 + 反例×3）并附逐篇归类表**（用 AI 约束 AI）。
- **层级结构（反转层级，硬性）**：根 = 主题；**一级 = 数据获取手段/方法族**（回答"数据从哪来"，按领域实际归纳 3–6 个；示例：文献语料与知识库 / 数据集构建与模型评测 / 建模仿真与生成 / 自动化实验与机器人 / 智能体与工具编排 / 证据综合与观点）；**二级 = 具体测量/分析技术**（回答"用了什么技术"，技术名 + 括注做法，如"自驱动实验室闭环（机器人+主动学习）""LLM 信息抽取与文本挖掘（命名实体/关系抽取）""基准数据集构建与题库评测（MaScQA 类）"）；每篇按摘要归 1–2 个技术，判不了归"其他（未明确方法）"。D 模式无全景树同样适用，不得拿"代表作清单的方向堆名"顶替一级。
- **正例/反例（AI×材料示例）**：正例 =「文献语料与知识库」「自驱动实验室闭环（机器人+主动学习）」「第一性原理与合成数据模拟（DFT 数据训练）」；反例 =「领域综述与路线图」「LLM 智能体与自主发现」「基准与领域适配」「合成规划」「实验设计与优化」——均为主题/任务词，不得作分支。
- **出图前逐结点自检（硬性）**：一级逐个问"这是数据获取方式吗？"，二级逐个问"这是能落到动作上的技术吗？"；任一为否 → 该结点重分类重建。自检结果记入 search_log 的判定卡小节。
- **满血版行距与标签（2026-11-20 两轮用户裁定后定稿）**：容器高度按叶子数自适应 `max(640, 叶数×48+140)px`（每叶≈48px 行距，容纳至多 3 行标签），setOption 前设置并 `chart.resize()`。**所有层级标签统一 `position:'right'`（`distance:8`、`align:'left'`、`verticalAlign:'middle'`）**——ECharts tree 默认标签在节点左侧，长标签向左伸、换行后与相邻叶标签上下叠压，根标签还会被裁在画布左缘（2026-11-20 二次投诉实例）。叶标签 `width` 宽屏 330/窄屏 170，内部结点宽屏 240/窄屏 110–120，`overflow:'break'`、`lineHeight:16`；序列 `right` 预留标签区（宽屏 370/窄屏 200）、`left:20` 防根结点贴边裁切。禁止沿用固定 560px 高摊 30+ 叶子——每叶不足 18px 会导致标签叠压不可读（2026-11-20 实例）。通用交互版/静态长图的方法树未同步本规则，如后续同样拥挤再套用同式。
- 叶子 `count` = 篇数、`papers` = "[ref] label" 列表或 `{ref,label,title?,url?}` 对象（推荐对象，便于点击回溯）。**篇数由渲染脚本按 `count` 自动附加到名称后**（名称里不要再写"（N篇）"，否则会重复）；根 name = 主题。
- **点击回溯（硬性）**：点击方法叶子/内部结点 → 右侧面板列出使用该方法的论文（[ref] 作者 年份 + 标题 + 原文链接），与①⑤一致；内部结点无明细时如实提示。

## 6. dashboard_data.json 接口（与 build_dashboard.py 隐性约定，必须遵守）

```json
{"topic": str, "generated_at": "YYYY-MM-DD", "condition": "检索条件原文", "sources": "OpenAlex（arXiv 本轮贡献…）",
 "trend_all": [{"year": 1990, "count": 12}],
 "compare": [{"name": str, "name_zh": str, "series": [{"year": 1990, "count": 12}]}],
 "scopes": {
   "all": {"label": "不限年限", "total_hits": int, "pool_count": int,
     "topics": [{"name": str, "name_zh": str, "count": int}],
     "network": {"nodes": [{"id": str, "ref": int|null, "label": str, "title": str, "authors": str, "year": int, "venue": str, "cited": int|null, "url": str, "excerpt": str}], "edges": [{"s": str, "t": str}]},
     "knowledge": {"nodes": [{"id": str, "name": str, "type": "factor|outcome", "papers": [{"ref": int, "label": str, "title": str, "url": str}]}],
                   "edges": [{"s": str, "t": str, "polarity": "pos|neg", "effect": "OR 1.98", "support": int, "papers": [{"ref": int, "label": str, "title": str, "url": str}], "disputed": bool}]},
     "methods": {"name": str, "children": [{"name": str, "children": [{"name": str, "count": int, "papers": [{"ref": int, "label": str, "title": str, "url": str}]}]}]},
     "relations": {"types": {"support": {"name": str, "color": str}, "improve": {...}, "conflict": {...}, "difference": {...}}, "edges": [{"s": str, "t": str, "s_ref": int, "t_ref": int, "type": "support|improve|conflict|difference", "reason": str, "evidence_ref": int, "quote": str, "basis_ref": int, "basis_quote": str, "confidence": str}]}},
   "limited": {"label": "限定 YYYY–YYYY", "from_year": int, "...": "同 all"}
 }}
```

顶层四键与 scopes.all 必备；limited 可选（**limited 须带 from_year**，页末"分布总览·文字描述"用它算"近 N 年"口径）。空数据用空数组，脚本会显示如实提示。
说明：knowledge 新版以 `polarity` 字段区分（pos=绿/正、neg=红/负），无 `polarity` 的旧版"结论对"数据由渲染脚本自动按兼容模式绘制；methods 的 papers 推荐用对象形态（点击可回溯原文），旧字符串形态仍兼容；network 的球径与标注由渲染脚本按 cited 自动计算（无需外部传 symbolSize）。**knowledge/methods 的 papers 条目必须尽量从写作池回填 `title` 与 `url`**（面板要显示论文标题与原文链接；只存 ref+label 会导致面板只剩"作者-年份"，与引用网络面板不一致）。
**移动端/无脚本兜底（渲染脚本内置）**：build_dashboard.py 会把六类图预渲染为**内联静态 SVG 图表** + 文字版数据，装入 `staticFallback` 区块——当查看环境不执行脚本或图表库 CDN 不可用（典型：手机文件预览）时自动显示、图表可用时自动隐藏；另带移动端响应式布局与强制浅色。无需联网即可看到图形。

**文字描述（先总后分）**：脚本自动在**页首**（各图之前）生成"分布总览·文字描述"：不限年限总命中数+占比最多的前 3 主题（中文）；限定范围同式（"近 N 年……占比最多"）；总体趋势峰值年。占比口径=该范围主题命中数之和（与饼图同口径）。对话呈现先讲这段总览再给各图（见 §7）。排版：饼图模式不带底部坐标轴（防遮挡），柱图模式才显示类目底座。

## 7. 组装与呈现

1. 写 `<dir>/dashboard_data.json` → `python3 {skill_dir}/scripts/build_dashboard.py --data <dir>/dashboard_data.json --out <dir>/文献图谱仪表盘.html`。**脚本同时导出同名 `.svg` 与 `.png` 静态长图**（全部六类图纵向拼成一张，预览器/图片查看器直接打开即可看图，不依赖脚本与网络；macOS 用 sips 栅格化、无工具时仍保留 SVG）——手机文件预览等"不执行脚本"的环境请直接看长图。
2. 用系统浏览器打开（macOS `open`，一次任务只拉一次），让用户交互查看。
3. 对话呈现（**先总后分**）：**先讲文字总览**——①不限年限总共检索到多少篇、什么主题占比比较多（前 2-3 主题+占比，中文）；②年限选 D 以外时接着说限定范围：近 N 年共多少篇、近 N 年什么主题占比比较多，可再加一句与不限范围的结构差异——再给文件链接与分图要点：③其余关键数字（趋势峰值年、两范围池篇数、**因素→结局图谱最粗的边**：因素→结局、绿正红负、支撑篇数+效应量）+ 一句口径说明（分布/趋势=全量命中口径；网络/图谱/导图=池内口径）。文字描述数字须与仪表盘页首"分布总览"段及 stats 文件一致。**不贴 JSON、不贴参数**。
4. 调整卡片（第 7 步）后的重生成规则：
   - 改术语 → 两范围重检索+重聚合+重做①⑤⑥，全部重渲染；
   - 改年限 → 仅限定范围重检索+重聚合（②限定），不限范围**直接复用上一轮数据**（"从上面复制"）；
   - 改用途 → 重载模式卡；图原则上复用，但写作池/精读集按新模式重筛（必要时补检索）并重做池内图（①⑤⑥），②③④全量统计可复用；台账注明变化；只有新模式不要求不同检索/筛选时才直接复用全部图；
   - 重渲染后再次呈现第 7 步调整卡片，直到用户选"按原计划继续"。

## 8. 仪表盘双入口交付（满血版 / 轻量版本）

**入口页硬性要求（每次第 6 步仪表盘交付都一样，不需要用户额外要求）**：每次交付仪表盘都必须生成 `index.html`、`desktop.html`、`mobile.html`，入口页 `index.html` **必须同时提供两个入口**：
- 卡片一：「**满血版**」+ 标签「功能最全」→ desktop.html
- 卡片二：「**轻量版**」+ 标签「兼容优先」→ mobile.html

介绍词必须写全：满血版=完整交互能力清单（见下）；轻量版=「与满血版同一份数据、内容完全一致；内含 PNG 格式长图和可交互式图表；适用于性能不足或无法兼容满血版的环境」。**默认打开/呈现 `index.html`**，让用户自己选；桌面建议满血版，手机/受限 webview 建议轻量版。两个页面文件必须同时存在；不得只给一个版本，也不得写"推荐手机/电脑打开"式设备限制语（满血版在手机 Chrome 上亦可运行）。若用户还要求发布公网，发布目录同样包含三件套，走 sites-hosting 流程。

**满血版**（`python3 scripts/build_desktop_premium.py --data dashboard_data.json --out desktop.html`）：
- 视觉：深色科幻（渐变/辉光/玻璃卡片/KPI 概览条）；宽屏满血、**窄屏自动轻量适配**（dpr≤2、动画缩短、辉光减弱、关闭滚动重播、移动布局、加大触控目标）。
- **幻灯片滚动（边界感知，2026-11-20 用户裁定"翻一半就被切走"后定稿）**：滚轮一格切一张卡片（阈值累积 + 950ms 锁），上下键/PageUp/PageDown 同步；右下角开关默认开；面板内、按钮上、图表缩放开启时不劫持；最后一张下滑回到普通滚动。**高卡片（高度超过视口，如⑥方法树 1600px+）不得按"一格"直接翻页**：向下时若当前卡片 `getBoundingClientRect().bottom > innerHeight + 6`（还有内容在视口下方）→ 不拦截滚轮、交还原生滚动，滚到卡片底边进入视口后再滚一格才切下一张；向上时若当前卡片 `top < pad() - 6`（尚未回到卡片顶部吸顶位）→ 同样自由滚动，回到卡片顶再滚一格才切回上一张。短卡片行为不变（一格一张、整页对齐）。实现：`next(dir)` 内加上述两个边界判断，返回 false 即不 `preventDefault`；右下角提示文案"滚轮一格切图；长图内自由滚动"。验收（模拟 wheel + mock 几何）：高卡片中段向下/向上滚轮不跳转（不调用 scrollTo）、底边/顶边处再滚一格精确跳到相邻卡片顶部（`go` 目标 = 卡片 top − pad）、短卡片一格一张不变。
- 动效：弹性/缓动/逐点错峰入场 + 趋势线末端脉冲光点；**滚动到图重播 = clear() + 完整重建 + 整图光扫**（等同刷新时的从无到有）；点击结点后右侧面板滑入 + 光线扫过 + 正文逐行淡入错开。
- 交互：范围切换条放在**受影响的四图之前**（趋势/比较分析注明"固定口径"）；主题分布饼/柱切换 + 显示数量 10/20/30/40；引用网络球径∝被引、大球标注、"全部标注"短标签模式；**点击结点聚焦特写**（放大发光、邻接高亮、其余变暗、轻推近），再点取消/「重置视图」恢复；**缩放**：每张可缩放图提供「点按缩放 −/百分比/＋」按钮（50%–300%），手势缩放单独开关且默认关，避免手机端捏合过灵敏；「重置视图」同时复位聚焦与缩放；饼图双层立体 + 中心总数严格居中；因素→结局箭头标注**具体支撑论文**（编号+作者+年份，自动换行）；点击球/箭头出论文面板（标题+原文链接）。
- 健壮性：ECharts 内嵌（免联网免 CDN）；启动 600ms 后检测容器高度 <40px 自动撑高并 resize；`?debug=1` 显示调试角标（echarts/charts/canvas/容器高度/画布像素尺寸）。

**轻量版本**（`python3 scripts/build_static_site.py --data dashboard_data.json --out mobile.html --long-image 长图.png`）：
- 首屏内联全部图表 SVG（不依赖图表库/动画，受限环境可读）；顶部附 **PNG 长图（必须包含六类图全量：趋势/比较/主题饼图+柱图/网络/因素结局/方法）**。
- **三图交互**（内联 ECharts，渲染失败自动保留静态图）：总体趋势、比较分析（悬停查看）、主题分布（悬停 + 饼柱切换 + 显示数量）。
- **三图静态可点**：引用网络/因素→结局/方法导图——"圆球+文字"整体包 `<g data-panel>` 作为点击热区（不得只让 4px 小圆点可点），父级分类结点也出面板（子类清单）。
- 适用：应用内预览、低性能设备、无法运行满血版的环境；内容与满血版一致。

**通用交互版**（build_dashboard.py 输出）照旧保留：预布局 + 关动画 + 内嵌库 + 静态/文字兜底 + 同名 .svg/.png 长图。

**入口页模板钉死（硬性，2026-11-20 用户裁定）**：`index.html` 一律从 `{skill_dir}/scripts/index_template.html` 复制，只替换三个占位符——`__TOPIC__`（出现 2 处：`<title>` 与 `<h1>`，用研究方向原文）、`__POOL_COUNT__`（池内篇数）、`__DATE__`（生成日期）——其余文字、卡片列表、样式一字不改；不得自拟版式或改写卡片文案（历史事故：入口页逐轮自由发挥导致"封面"跨轮漂移，用户裁定钉死）。发布到 Qoder Sites 后宿主追加的"Made with Qoder"徽标不属本地模板内容，不视为改动。

**满血版/通用版首屏头部短模板（同属封面钉死）**：`dashboard_data.json` 的 `condition` 与 `sources` 逐轮固定格式，不得自由发挥：
- `condition` 五段式一句话（≤80 字）：「模式 X；术语：英文术语1 + 英文术语2（选定/扩展说明）；年限 D 不限 或 近N年；库名；写作池 N 篇。」
- `sources` 按批次报「库名 语义 命中数/取回数」串联，如「OpenAlex 主检索 9698/25 + 84/25；经典补检索 10+10；最新补检索 10+10」。
- 长检索细节（每批命令、剔除、截断规则）只进 search_log.md，不上封面（2026-11-20 实例：自由长文本把首屏头部撑高变形）。

兼容经验（血泪教训，已固化在脚本里）：
1. 手机浏览器/应用内预览常见"能显示首屏静态内容，但不绘制运行时图表"——静态优先页兜底；安卓 Chrome 实测可完整运行满血版（desktop-diag.html 五项自检全绿）。**轻量版 live ECharts 不能在 `display:none` 容器里 `init`（宽度为 0）**：先 `display:block` → `init` → `setOption` → `resize()` + `requestAnimationFrame(resize)`；渲染失败则隐藏 live 容器、保留静态回退。
2. 力导向与树动画依赖 rAF，部分 webview 不跑 → 预计算坐标（graph 用 `layout:'none'` + data x/y）并 `animation:false`（树 `animationDurationUpdate:0`）；满血版宽屏保留动效、窄屏收缩。
3. 图表库不依赖 CDN：`scripts/vendor/echarts.min.js` 随页面内嵌，缺失才回退 CDN 链。
4. 每次生成导出同名 `.svg`/`.png` 长图；长图必须含七类图（六类主图 + 语义关系图谱；含饼图，历史曾漏）。
5. 发布走 sites-hosting（`dist/` 下 index.html + mobile.html + desktop.html + 长图资源），页面须消费 `--site-*` 设计变量（外观/圆角/间距/字号），保持 design 登记一致。
6. **注入坑**：把内联脚本/JSON 注入页面时必须用 `rfind('</body>')` 定位注入点——echarts 源码内含 `</body>`/`<script>` 字面量，按首个匹配会把数据注进库代码导致整库失效（历史事故）。
7. **窄屏容器塌陷**：图表容器在部分手机浏览器高度变 0 → 启动后检查 clientHeight<40 自动撑高再 resize。满血版窄屏 `.flex` 纵向后 `.chart` 的 `flex:1 1 0%` 也会把图表压成 0 高：用 `.flex .chart{flex:0 0 auto;width:100%}`。
8. **可点热区/ID 对齐**：静态 SVG 的 `data-panel` 与面板 id 必须一一对应（曾因多拼字符导致点击无反应）；点击热区覆盖圆+文字。
9. 引用网络布局参数（当前值）：斥力 5200、弹簧目标距 165、斥力上限 80；节点 >24 时球径×0.75、边距 90/60——防止大球拥挤重叠。
10. 调试工具：满血版 `?debug=1` 角标；`desktop-diag.html` 环境诊断页（JS/库/Canvas/rAF/ECharts 五项自检）。

### 8.1 工程细节（已固化，改动时保留）

**A. 主题分布中心总数（如“3358 篇命中”）**
- 位置常量：`narrow = chartWidth < 700`；`pcx = narrow ? '50%' : '38%'`；环形图圆心 `[pcx, narrow ? '40.5%' : '51%']`（桌面右侧留图例，故为 38%）。
- 中心文字用**一个 title 的 `text` + `subtext`**，不要用两个独立 title 分段定位——两段各自按百分比对齐，在不同高度会错位。
- 必须 `padding:0`；title 默认 padding 5 会把文字整体向右/向下推。
- 垂直：`textVerticalAlign:'middle'` 只把**第一行**锚在 `top`，第二行在下方；因此 `top` 取 `Math.round(chartHeight * centerRatio - 14)`，让“数字+篇命中”两行整体以圆心为对称中心（数字中心在圆心上方 14px，标签中心在下方 14px）。
- 水平：`left:pcx` + `textAlign:'center'`，`padding:0` 后文字中心=pcx。
- 尺寸变化：`window.resize` 先 `charts.resize()`，再 `renderTopics()` 重算 `titleTop`；否则宽高变化后像素 top 失效。
- 验收：读取 zrender 文本元素的 boundingRect，数字与“篇命中”的 cx 必须等于 `chartWidth*pcx`，cy 分别等于 `centerY-14` 与 `centerY+14`。窄屏 488×460 时圆心 (244,186)、数字 cy=172、标签 cy=200；宽屏 1000×460 时圆心 (380,235)、数字 cy=221、标签 cy=249。
- 饼图模式外圈标签在窄屏可读性有限时，优先保证中心文字与图例可读；不要用缩小字号硬塞。

**B. 点按缩放 / 手势缩放**
- 四张可缩放图中当前为**三张**（引用网络 / 方法树 / 语义关系）各有一组 `.zoomctl`：`点按缩放` + `−` + `.zoomVal` + `＋`；步长 0.1，范围 0.5–3.0，标签显示百分比。**⑤ 自 2026-11-20 起为桑基图，不支持 ECharts 原生缩放，卡内不设点按缩放/手势缩放控件（只保留重置视图）；点击缩放特写走 canvas CSS transform（见 §4 第 9 条）**。
- `state.zoom = {network:1, knowledge:1, methods:1, relations:1}`；`zoomBy(id,delta)` 更新 state、`syncZoom(id)` 更新标签、再按 id 重渲染对应图。不要只 `setOption` 局部 zoom，因为各 render 函数同时维护 focus 与数据重建。
- series 写法：`zoom:(focus?focusScale:1)*(state.zoom[id]||1)`；并给 graph/tree series 加 `scaleLimit:{min:0.5,max:3}`。graph 与 tree 都支持 `series.zoom`；tree 的视图通过 `setZoom` 生效。
- “手势缩放”是独立开关（`.roamToggle`，文案“手势缩放：开/关”），默认 **关**；`roam` 与 `draggable` 都跟它走。手机端默认不启用捏合；需要时再开，且有 3x 上限。ECharts 没有捏合灵敏度参数，默认关闭手势是主要防误触手段。
- “重置视图”必须同时复位 focus 与该图 `state.zoom[id]=1` 并 `syncZoom`；语义关系图重置还要 `state.roam.relations=false`。
- 工具栏 `flex-wrap:wrap`，`.zoomctl` 高约 28px，窄屏 488px 卡片内不得横向溢出；`zoomCap` 文案要保留，用户才知道这是点按缩放。
- 验收：点 `＋` 两次标签 120%、`getOption().series[0].zoom=1.2`；点重置回 100%/1；手势开关切换 `roam` true/false；窄屏 toolbar `scrollWidth<=clientWidth`。tree 的 `convertToPixel` 可能不可用，用 `getOption().series[0].zoom` 与 coordinateSystem 的 `getZoom()` 验证。

**C. 改动顺序**
1. 修改 `scripts/build_desktop_premium.py`；
2. 本地重建 `desktop.html`；
3. 用浏览器或脚本核对 title 文本 boundingRect 与 zoom option；
4. 复制到 `dist/`；
5. 新建 action 发布同一 `projectId`，不要复用已发布 action。

**D. 发光与选中高亮（默认不发光，仅选中项发光；2026-11-20 用户裁定，硬性）**
- **默认态**：① 引用网络、⑤ 桑基图、⑥ 方法树、⑦ 语义关系的结点与连线默认 `shadowBlur=0`（趋势/比较等单序列折线图的装饰性辉光不受此限）；⑤ 桑基连线默认**无任何文字标签**。全图默认发光会让特写失去对比，用户原话："都分不出来"。
- **⑤ 桑基图（点击缩放特写）**：点结点 → 仅该结点发光（shadowBlur≈24 + 亮描边，label 提亮加粗）、邻接色带 opacity 1、其余结点 opacity ≤.16 / 其余色带 ≤.08，并以点击点为原点 canvas CSS `scale(1.5)`；点色带 → 仅该色带 opacity 1、其余 ≤.06，两端结点发光、其余结点 ≤.18，canvas `scale(1.3)`；再点同一对象取消（还原 transform）；**不设 ECharts zoom/center、不做 zr 兜底**（桑基连线为原生可命中图形，`dataType:'edge'`）；卡内不设缩放控件。
- **⑦ 语义关系图（放大聚焦特写）**：点结点 → `shadowBlur≈30` + 亮描边 + ×2.0、series `zoom:1.5`、`center`=该结点坐标；相邻结点正常且不发光；无关结点 opacity ≤.15、无关边 ≤.1 且隐藏标签；再点取消。点连线 → 仅该边 `shadowBlur≈18`、宽 ≥3.5、显示其标签；其余边 opacity ≤.08、不发光、隐藏标签；两端结点 ×1.6 且发光；series `zoom = clamp(fitZ,0.5,1.3)`、`center`=两端中点；再点取消。
- **选中对象不得出界（硬性，2026-11-20 二次投诉，适用于⑦）**：只设 zoom 不设 center 会把选中连线裁到画布外。`fitZ = 0.86×min(bboxW/spanX, bboxH/spanY)`（bbox=结点坐标包围盒，span=选中边两端差），`zoom = clamp(fitZ, 0.5, 1.3)`——长边自动降倍（跨图长边通常 <1）保证两端与标签完整可见，短边才放大到 1.3。验收口径：按 `bbox/zoom` 算可视半窗，两端点距中点的 |dx|、|dy| 必须均不超出半窗。
- **实现要点**：⑤ 的色带身份用 `eid`（kg.edges 下标）存入 `state.kgEdge={i,s,t}`、结点用 `state.kgFocus`，二者互斥；⑦ 用 `relFocus`/`relEdge`；⑦ 的 zr 兜底命中边后必须与原生点击共用同一"选中/取消"逻辑再重渲染。
- **重置视图**：必须清空 `state.kgFocus` / `state.kgEdge`（⑦ 为 `relFocus`/`relEdge`）与该图 `state.zoom[id]=1`。
- **验收（实测口径）**：默认全部 data/links `shadowBlur=0`；⑤ 点结点/色带后仅选中项发光、其余 opacity 压暗、无 zoom 变化；⑦ 点结点后仅该结点 glow>0、`zoom=1.5`、`center`=结点坐标；点连线后仅该边 glow>0 且宽≥3.5、`zoom≤1.3`、`center`=边中点、其余 glow=0；再点同一对象后全部归零。窄屏（isNarrow）下 NB() 会把 30/24/18 压到 10，属预期。

## 9. 语义关系图谱（双入口最后一张）

**用途**：展示池内论文之间的语义关系，不是引用关系。节点=检索池论文；边=支持 / 改进 / 冲突 / 差异；一种关系一种颜色。

**颜色（固定）**
- 支持 support：`#61d6a6`（绿）
- 改进 improve：`#63b3ff`（蓝）
- 冲突 conflict：`#ff7b7b`（红）
- 差异 difference：`#b58cff`（紫）

**级联判定（硬性）**
1. **候选对**：池内引用边 + 标题/摘要关键词相似 + 同方法/同主题聚类；不把引用边直接当语义边。
2. **规则层**：摘要中扫描 improve（outperform / surpass / reduce / better）、support（consistent / support / confirm）、conflict（fail / limited / however / does not）、difference（different / in contrast / whereas）等线索。
3. **LLM 判定**：逐对读两侧摘要，判 1 类或“无关系”；必须能回指至少一段摘要原句。
4. **证据审计**：每条边至少一段摘要原句；无原句不画边；冲突/差异标置信度（high/medium/low），并尽量附目标侧依据。
5. 不得凭标题、引用次数或“看起来相关”造边；不得把引用关系冒充语义关系。

**数据（`dashboard_data.json` → `scopes.<scope>.relations`）**
```json
{"types":{"support":{"name":"支持","color":"#61d6a6"},"improve":{"name":"改进","color":"#63b3ff"},"conflict":{"name":"冲突","color":"#ff7b7b"},"difference":{"name":"差异","color":"#b58cff"}},
 "edges":[{"s":"<paper id>","t":"<paper id>","s_ref":39,"t_ref":18,"type":"support",
           "reason":"一句话关系判断","evidence_ref":39,"quote":"摘要原句",
           "basis_ref":18,"basis_quote":"目标侧摘要原句（可选）","confidence":"high"}]}
```
- 节点复用 `scope.network.nodes`（全部池内论文，不只连接到的论文）。
- 边可引用同一节点多次；孤立节点保留，不硬连。

**呈现**
- 轻量版：`static_charts.relation_network_svg` 圆形预布局 + 四色图例 + 原生 `<title>` 悬停提示；固定在所有主图之后。
- 满血版：ECharts `layout:'none'` 预布局；四色图例；节点/边点击打开右侧面板，显示关系、reason、摘要原句、目标侧依据与置信度；固定在最后一张图。
  - **聚焦参数（特写，2026-11-20 用户修订）**：点节点 → series `zoom:1.5` + `center`=该节点坐标，选中节点 ×2.0、邻接节点 ×1.2、其余节点 opacity .15；点连线 → `zoom=clamp(0.86×min(bboxW/spanX,bboxH/spanY),0.5,1.3)` + `center`=两端中点（自适应降倍保证选中边完整可见，见 §8.1-D"选中对象不得出界"），两端节点 ×1.6、选中边 width 3.5、其余边 opacity .08；再点同一对象或"重置视图"取消；面板内不劫持滚轮。
  - **辉光只给选中对象（硬性，2026-11-20 用户裁定）**：未聚焦与默认状态下，节点与连线一律 `shadowBlur=0`（不发光）；辉光与亮描边仅出现在聚焦态的选中节点（shadowBlur≈30 + 亮边框）与选中连线（shadowBlur≈18）。全图默认发光会让特写失去对比、分不清点了什么。
  - **边点击 zr 级兜底（硬性，2026-11-20 实测发现并修复）**：ECharts graph 的边 path 在视图变换（layout:'none' 的自动缩放居中）下不参与命中测试——findHover 全画布网格扫描 0 命中，原生 `dataType==='edge'` 点击从未生效（节点不受影响）。满血版 ⑦语义关系图与 ⑤因素→结局图必须挂 zr 级 click 兜底：空点（无命中元素）时把点击像素 convertFromPixel 回数据坐标，逐边采样二次贝塞尔（cp=中点±法向×curveness×边长；⑦ 固定 curveness .1，⑤ 用链接自带 curveness 双符号采样）取最近距离，≤12 屏幕像素容差即按该边响应（⑦ 走聚焦特写+证据面板，⑤ 走影响关系+支撑论文面板）。验证法：convertToPixel 算曲线中点后派发点击，面板必须更新且 zoom 生效。已知遗留：边的 hover tooltip 仍依赖原生命中测试，兜底只修 click。
  - 轻量版为静态 SVG，保留悬停看论文；聚焦特写只在满血版。
- 两版都不得省略；空数据如实提示“暂无可核验的论文关系”。
- 关系证据台账另存 `relations_evidence.md`，每条边一行挂原句。
