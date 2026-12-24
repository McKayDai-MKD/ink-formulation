# 当前状态（CURRENT）

> 这一页是给「第一次打开这个仓库的人」看的：**现在有什么、缺什么、下一步做什么。**
> 更细的现状与路线见 [ROADMAP.md](ROADMAP.md)；分档与模块见 [MODULES.md](MODULES.md)。
> 最后更新：2026-12-24。

---

## 一句话

**这个项目不是 AI 产品，是配方系统的地基。AI 提建议，判定来自规则和计算——关掉 AI，判决照样能跑。**

现在这个仓库有的：**示例材料库、配方骨架、确定性计算、一个 AI 草稿流程**。
现在没有的：**料号档案、真实料号（TDS/标签/版本）、能被执行的真规则、判定门禁、实验反馈**。

**当前档位：D0 × G0（试用档）→ 正往 D1×G1 走**（P0/P1 地基已起：料号模型、规则引擎、判定门禁、审计；真实数据尚未接）——所有判定必须盖「不可信」水印，不可被下游引用。

---

## 现在能跑

- **核心包 `src/inkform`（P0+P1+P2+基线补齐，123 个测试）**：
  - `model/`：料号（别名归一：全角半角 / 空格 / 括号全折平）、配方（行强制 `material_code`）、规则（6 类，带来源与版本）
  - `engine/validate.py`：`verdict / coverage_pct / unverified / snapshot` 四件套；六类规则被真读；无来源的规则不投票、只进「未校验」；**D0 必带 `unverified_demo`**；覆盖率 < 阈值 → 降 `advisory`
  - `gate/`：**只有 `pass` 能进正式历史**（`advisory`、`warn`、`reject` 一律拒）；状态机（草稿→设计中→验证中→评审中→已发布→已冻结→已退役）；**只增不改的审计日志**
  - `cli.py`：`inkform validate fixtures/sample.json` / `inkform gate --verdict advisory` —— 一条命令出判定，全程不碰模型
  - `compute.py`：从 TDS 算固含 / 密度 / VOC（g/L 与 **质量分数 %** 两种）/ 成本；缺的报「算不了」不猜；`reduce_solvent` 达不到就报地板值
  - **GB 38507-2020 的 19 条 VOC 限值已接进 `validate()`**（`data/rules-from-gb38507.json`，全部带 source）：有来源的规格会投票——VOC 超限 → `reject`；无来源 / 范围不明 → 只进「未校验」
  - **GB 38507-2020 附录A 禁用溶剂是硬规则**（`engine/banned.py`）：配方里出现**二甲苯 / 甲苯**等禁用溶剂 → 直接 `reject`（精确匹配，不会因为树脂名字带"二甲苯溶液"误伤）
  - `model/rule_load.py`：**把 Strapi 的 `property-rule` 记录加载成规则集**（六类规则）；无 source 的规则不投票
  - `model/match.py`（别名 + 人工纠偏）、`model/importing.py`（导入暂存，人工确认才入档）、`model/feedback.py`（反馈指向真实料号/规则）、`model/experiment.py`（检测对照规格）
  - `profiles/profile.py`：**D×G 档位**（D0∧G0 → watermark + 不能发布；D1∧G1 → 可发布）
  - `api/dispatcher.py`：REST（materials / validate / publish / rules / audit）
  - `mcp/server.py`：**11 个 MCP 工具**，读写分离、写要授权、每次调用进审计
  - **基线补齐**：`Lifecycle` 料号停用/替代/恢复、字典(A-05)、配方两视图/预混料/工艺/BOM、纠偏接入校验与导入、阻断项清单、可解释+回放、规则试算、角色权限(approve 门)、实验/反馈/批次谱系 REST、AI 契约层(clarify/candidates/corrections/versioning)、webhook、benchmark
  - `modules/`：**profile 装载器**（json / yaml 两种）、厂家资料 JSON 装载、标准 MCP 服务器装配；`profiles/` 下有两个现成 profile（`solo.yaml` = D0×G0、`single-factory.json` = D1×G1）
  - `fixtures/imports/datasheets.json`：两家厂家的资料样例（供 staging 测试）
- `calc-service`：固含 / 密度 / VOC / 成本 + 5 条硬限值 + 求解器（16 测试）
- 插件 4 工具：3 个保存 + 1 个调计算器（25 测试）
- `GET /api/formula-histories/:documentId/full`：能读出配方两层明细
- 数据：料 12 / 基材 6 / 印刷方式 5 / 标签 17 / 规则 2 套（**全部是示例数据**）

## 现在不能跑 / 不能信

- ❌ **没有料号**：原料靠名字 + 11 条手写别名表匹配，空格差一个就失配（一次 run 覆盖率 **43–45%**）
- ❌ **规则库的数据还在 Strapi 里，没人读**：核心包 `engine` 已经会读「规则集」（六类规则），但还没有从 Strapi 的 `property-rule` 接过来
- ❌ **真实数据没接**：规则、TDS、标签还只有示例；`rules_version` 有字段但未接来源
- ❌ **没有反馈**：`Production_Feedback` 全空，系统不「越用越准」
- ❌ **没有导入**：厂家资料（TDS）只能手工 seed
- ❌ **没有 API / MCP**：只有 Strapi 的 content API
- ❌ **没有分档**：没有 D×G 机制，也没有「不可信」水印

## AI 在哪儿（它不是这个项目的中心）

AI 是这一层、且只是这一层：**读懂一句话需求、起草两套配方、解释为什么选这个料**。
它提供的任何原料名都要回到料号档案核对，对不上就是「未建档」，不参与计算。
**它不判对错、不算数值、不下结论。** 现在的草稿流程是把 AI 放在了「出配方」的位置——
那是错的，将来它会退到「提建议 + 解释」，判定交还给规则与计算。

## 还能验证的一条

```bash
git clone https://github.com/McKayDai-MKD/ink-formulation
cd ink-formulation && pip install -e . pytest && python -m pytest tests -q    # 期望：22 passed
python -m inkform.cli validate fixtures/sample.json   # 期望：verdict 不是 pass、带水印
```

## 一条命令走完整链路（不用 AI）

```bash
python -m inkform.cli demo
# create -> blockers -> bom -> sign -> publish -> explain
# 期望：verdict=pass，publish 200，state=published
```

## 导入一条命令（批量）

```bash
python -m inkform.cli import-dir fixtures/imports --confirm alice
# 一个目录里的 .txt/.md/.csv/文本层 .pdf 全部抽取 → 暂存 → 以 alice 确认
```

## 还有一条要验证的（MCP / API）

```python
from inkform.api.dispatcher import State, dispatch
from inkform.mcp.server import McpServer
srv = McpServer(State(materials=[]))       # 读写分离
srv.call("list_materials")                  # 读: 200
srv.call("create_experiment", {})           # 写: 403 需授权
```

## 下一步（P0）

按 [ROADMAP.md](ROADMAP.md)：

1. **料号档案**（唯一料号 + TDS + 标签 + 版本）
2. **别名归一化**（空格 / 全半角 → 匹配率 100%）
3. **未校验项 + 覆盖率用于降级**（少算一半原料的「通过」= 危险）
4. **判定 + 门禁**（只有「通过」能进正式配方历史）
5. **D0 水印**（示例数据算出的判定必须标「不可信」）

---

## 怎么验证

```bash
# ① 确定性计算能跑（不需要模型、不需要服务器）
cd calc-service && python -m pytest -q        # 期望：16 passed

# ② 校验一次配方，看输出里有没有「未校验项 / 覆盖率 / 判定」
#    期望：三者都在，且覆盖率低于阈值时判定不是「通过」

# ③ 关掉 AI，判定还在——这是这个项目该有的样子
```
