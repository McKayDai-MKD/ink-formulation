# 当前状态（CURRENT）

> 这一页是给「第一次打开这个仓库的人」看的：**现在有什么、缺什么、下一步做什么。**
> 更细的现状与路线见 [ROADMAP.md](ROADMAP.md)；分层细图见 [ARCHITECTURE-DETAIL.md](ARCHITECTURE-DETAIL.md)；分档与模块见 [MODULES.md](MODULES.md)；
> **为什么这样定**见 [decisions/README.md](../decisions/README.md)（ADR-001~008）。
> 最后更新：2027-01-02 · **314 个测试**。

---

## 一句话

**这个项目不是 AI 产品，是配方系统的地基。AI 提建议，判定来自规则和计算——关掉 AI，判决照样能跑。**
**现在地基已经立起来了（314 个测试全绿）；剩下的等外部数据（企标 / 真实 TDS / 模型地址），不是代码没写。**

---

## 现在能跑（都有测试守着）

- **管理端（Strapi）**：侧边栏「inkform 运营台」页（校验 / 发布门禁 / 阻断项 / **导入确认工作台**）；
  配方编辑页两个动作（用 inkform 校验 / 过门禁发布）；`/api/inkform/*` 转发端点带**管理后台会话校验**；
  校验/发布后把 `F-xxxx` 与判定写回配方（`formula_id` 字段）。
- **原件留档（L-06）**：`serve --evidence-dir data/evidence`；导入带 `evidence_path` 或 `import-dir --evidence-dir`（目录批量）时原件按 sha256 存进归档区（内容寻址、去重、写入即校验）；`GET /api/evidence/<sha256>` 查原件在不在、是否被篡改过。
- **持久化**：`serve --store data/store.json`，每次 POST 成功落盘、启动读回，重启不丢；审计一起存。快照里还有**料号档案**（导入确认过的新料重启后仍在，`audited_by` 保留）和**导入暂存区**。
- **核心包 `src/inkform`（314 个测试）**：
  - `model/`：料号（别名归一：全半角 / 空格 / 括号 / 破折号折叠）、配方（行强制 `material_code`）、规则（6 类，带来源与版本）、生命周期（停用 / 替代 / 恢复，要人名）、字典（基材 / 印刷 / 标签）
  - `engine/validate.py`：`verdict / coverage_pct / unverified / snapshot` 四件套；六类规则真读；**无来源的规则不投票**；**D0 必带 `unverified_demo`**；覆盖率 < 阈值 → 降 `advisory`
  - `engine/solve.py`：**配方求解器（D-06）**——给定指标上下限 + 类目覆盖 + 权重，反推一组配比；`POST /api/solve` / `inkform solve` / `inkform ask`；不可行如实报 violations
- `engine/compute.py`：TDS 算固含 / 密度 / VOC（g/L 与 **质量分数 %**）/ 成本；缺的报「算不了」不猜；`reduce_solvent` 达不到报地板值；**已接 API**：`POST /api/formulas/{id}/reduce-voc`（target_voc_g_per_l）
  - `engine/banned.py`：**GB 38507-2020 附录A 禁用溶剂硬规则**（二甲苯等 → `reject`；精确匹配，不误伤「（60% 二甲苯溶液）」这种树脂名）
  - `engine/blockers.py`：阻断项清单 + 规则体检；`engine/explain.py`：可解释 + `replay()`；`engine/trial.py`：规则试算 + 条件表达式
  - `gate/`：**只有 `pass` 能进正式历史**（其余 422 + reason + blockers）；**G0 档位一律 403**；状态机；只增不改的审计日志
  - `model/bom.py` + `formula.to_production`：配方↔BOM 映射、研发/生产两视图（含损耗）
  - `api/dispatcher.py`：**REST 55+ 条路由**；`api/formulas.py`：带门禁的配方存储（版本 diff、blockers、explain、sign）；`api/lifecycle.py`：freeze / withdraw / revise / rollback；`modules/rule_import.py`：企标规则录入口（`POST /api/rules/import`，无 source 整批拒）
  - `mcp/server.py` + `mcp/http.py`：**11 个 MCP 工具**走同一 dispatcher；读写分离、写要授权、调用进审计（`mcp:<caller>`）；`POST /mcp`
  - `modules/ai.py`：AI 契约层（澄清 / 候选核对 / 溯源 / 纠偏 / 拒否抑制 / 版本化）；`modules/llm.py`：**模型地址接缝**（`INKFORM_LLM_ENDPOINT`；已实测接 DeepSeek `deepseek-chat`，不配 → 503 不假装）
  - `modules/extract.py`：文本抽取；**文本层 PDF 自己能抽**；OCR 接缝（`INKFORM_OCR_ENDPOINT`，没配就明说）
  - `modules/import_flow.py`：导入暂存 → 人工确认（**必须人名**）→ 入档；`import_directory` 目录批量
  - `profiles/profile.py`：**D×G 档位进代码**（trial / single-factory / regulated / open）+ `/api/profiles`；publish 按档位拦
  - `api/roles.py`：角色权限（viewer / submitter / reviewer / owner）；approve 要 reviewer/owner；**字段级脱敏**（非 owner 看不到 price）
  - `cli.py`：`validate` / `gate` / `import` / `import-dir` / `demo` / `mcp-serve`
- **数据**：`data/materials-researched.json`（14 种行业原料公开来源典型值，**不是工厂 TDS**）、`data/rules-from-gb38507.json`（GB 38507-2020 的 19 条 VOC 限值 + 17 项禁用溶剂，全带 source）、`data/enterprise-standard-example.json`（**企标模板**：填了就能投票）
- **旧件保留**：`calc-service`（16 测试）、`cms`（示例库）、`dify`（AI 草稿流程）——它们是「现状」，核心包稳了再决定收编还是退役

## 现在缺什么（按能否靠代码解决分）

**能靠代码补的**（能力已有、还是弱）：C-03 算法/运行日志、L-04 无 GUI、L-08 无定时、L-10 白名单、I-01 模型版本
（A-01 料号版本历史已补：TDS 改版写 history + tds_version，判定快照记当时依据的 TDS 版本 —— 见 `engine/validate.py` 的 `inputs.tds_versions`）

**必须外部给的（不是代码）**：
- ❌ **企标 / 合同条款的来源** —— 现在只有国标 GB 38507 有来源；其余规则**按设计不投票**（填 `data/enterprise-standard-example.json` 那个形状往里加）
- ❌ **真实工厂 TDS** —— 这个项目没有「厂」，研究数据是公开来源典型值
- ❌ **模型地址** —— `INKFORM_LLM_ENDPOINT` 不配，`use_llm` 就返回 503（不假装有模型）
- ❌ **OCR 后端** —— `INKFORM_OCR_ENDPOINT` 不配，扫描件读不了（文本层 PDF 能读）

## AI 在哪儿（它不是这个项目的中心）

AI 只是这一层：**读懂一句话需求、起草候选配方、解释为什么选这个料**。它给的任何原料名都要回料号档案核对，对不上就是「未建档」，不参与计算。
**它不判对错、不算数值、不下结论。** 关掉 AI，判定照样能跑（`engine` 不 import AI，有不变量测试守着）。

---

## 验证命令

```bash
git clone https://github.com/McKayDai-MKD/ink-formulation
cd ink-formulation && pip install -e . pytest && python -m pytest tests -q    # 期望：314 passed

# 一条命令走完整链路（建→校验→阻断项→BOM→签名→发布→解释），全程不碰模型
python -m inkform.cli demo                    # 期望：verdict=pass，state=published

# 示例数据 → 不可信（D0 水印）
python -m inkform.cli validate fixtures/sample.json
# 期望：verdict=advisory，snapshot.unverified_demo=true

# 研究数据当 D1 起点 → 可信
python -m inkform.cli validate fixtures/validate-d1.json --maturity D1 \
  --catalogue data/materials-researched.json --specs data/rules-from-gb38507.json
# 期望：verdict=pass，coverage=100，unverified_demo=false

# 门禁：advisory 不许发布（退出码 1）
python -m inkform.cli gate --verdict advisory

# 导入一批资料（目录批量）
python -m inkform.cli import-dir fixtures/imports --confirm alice

# 起 MCP HTTP 端点（POST /mcp）
python -m inkform.cli mcp-serve --port 8799 --research data/materials-researched.json
```

## 管理端（Strapi）怎么用

> 运营台页（`/admin/plugins/inkform`）现在多了三块：**料号下拉从 `/api/inkform/materials` 动态读**
> （不再写死 9 个料号）；**导入确认工作台**（L-04）：填 datasheet → 暂存到待确认区 →
> 点「确认入档」才写进料号档案（确认人 = 管理后台会话的账号）。导入暂存（`state.imports`）
> 也进了 `store.json` 快照，重启不丢；**版本**（B-02）：配方编辑页多了「看版本历史」动作，
> 运营台记录列表显示 `v×N` 与「N 行变动」。


内核 `inkform serve` 现在带两个新端点：`GET /api/config`（当前档位与数据量）；
`GET/POST /api/settings/async`（告诉内核「料号/规则去哪儿读」——填 Strapi 地址 + token）。
`serve --governance G1` 决定能不能发布（G0 一律 403）。

Strapi 后台（`cms/`）加了三样东西（都在 `cms/src/admin/` 与 `cms/src/api/inkform/`）：

1. **侧边栏「inkform 运营台」**（`/admin/plugins/inkform`）：写配方草稿 → 点「校验」看
   判定/覆盖率/发现/未校验/性质 → 点「提交发布」过门禁。判定全部来自内核。
2. **配方编辑页两个动作**：「用 inkform 校验」「用 inkform 过门禁发布」——读当前这条
   配方（已保存的那份）POST 给内核，弹窗显示内核的回答。
3. **`/api/inkform/validate|publish|health` 三个转发端点**，带**管理后台会话校验**：
   不带 `Authorization: Bearer <admin jwt>` 一律 401；校验方式是把 token 发回
   `/admin/users/me` 问一句——**不能匿名触发发布**。

> 注意：这些端点 `auth: false` 是故意的（否则 Strapi 的 users-permissions 会在进控制器
> 之前就 401），鉴权在控制器里自己用管理后台会话做。

## 持久化（配方与审计不随重启丢）

- `inkform serve --store data/store.json`（或环境变量 `INKFORM_STORE`）：
  **启动时读回快照，之后每次 POST 成功就写一次**（临时文件 + fsync + 改名，不半写）。
  写失败直接 500，不吞——审计线索丢了必须响。
- 快照里存：配方记录（id/name/state/verdict/validation/versions/formula/bom/
  signatures/history）+ 审计日志（who/action/detail/at）；重启后 `F-xxxx` 编号
  也不复用。
- Strapi 配方加了 `formula_id`：发布/校验时把内核记录号（`F-0003`）和判定写回
  配方，运营台列表能看到「内核记录」一列；以后按编号在两套库里对得上。
- 测试：`tests/test_persist.py`（7 条，全量 165 passed）。

## 2026-12-28 晚间批次（L-10 / L-08 / E-04 / C-03 / A-01 / 档案回写）

- **L-10 白名单**：`GET/POST/DELETE /api/whitelist`；白名单供应商的 new/revision 暂存标 `whitelisted`（conflict 仍要人确认）；快照里持久化。
- **L-08 定时拉取**：`modules/poller.py`（按 sha256 去重，重启不重复导入）；`serve --inbox <dir> --poll-interval 60` 起后台轮询线程，**新文件直接暂存进服务的待确认区**（`state.imports`，与 `POST /api/imports` 同一条路）。
- **E-04 字段级保密**：`api/roles.py` 的 `FIELD_POLICY`（viewer=只看 solids、submitter=solids+voc、reviewer=多 density/source_page、owner=全部）；`price` 对非 owner 直接剥离（旧契约），其余越权字段标 `{"hidden": true}`；`GET /api/roles/policy` 暴露策略。
- **C-03 运行日志**：每次 validate 记一条（who/name/verdict/input_hash/engine_version/ms），`GET /api/runs` `/api/runs/last`，快照里保留最近 200 条。
- **A-01 料号版本历史**：导入确认改值时把 `{field, from, to, by, at, source}` 追加到 `Material.history`。
- **导入档案回写 Strapi**：运营台确认入档后自动把该料号写回 Strapi 的 materials（按 code 查已有则 PUT，没有则 POST）；`POST /api/inkform/materials/sync` 可批量补。Strapi 的 materials 已有 16 条（含 SY-01）。

## 管理端（夜间批次）

- 运营台新增两张卡：**供应商白名单**（读/加/删，走 `GET/POST /api/inkform/whitelist`、`POST /api/inkform/whitelist/remove`）与**运行日志**（最近 8 条校验，`GET /api/inkform/runs`）。
- E-04 扩展：`/api/validate` 返回的 `properties` 也按角色脱敏（`cost_per_kg` → `{"hidden": true}`，owner 才看得到），并回带 `role`。
- 内核新端点已转发的：whitelist / runs / roles（`/api/inkform/roles` 返回字段策略）。

## 导入确认工作台 / 版本 / 原件留档（2026-12-28 新增）

- 运营台新增「导入确认工作台」卡片：datasheet → 暂存 → 待确认区 → 人工确认入档（L-04）。
- 配方编辑页「看版本历史」动作 + 运营台版本列（B-02）。
- 原件留档（L-06）：`serve --evidence-dir data/evidence`；`GET /api/evidence/<sha256>` 查原件/篡改。

## 下一步

按 [ROADMAP.md](ROADMAP.md)：**P0~P3 全部交付**；剩的是外部输入（企标、真实 TDS、模型地址）。见 [ARCHITECTURE-DETAIL.md](ARCHITECTURE-DETAIL.md) 的「还差什么」。

## 2027-01-01 · G-06 生成级反馈闭环（已实现）

- 新增 `src/inkform/model/gen_feedback.py`：`GenerationFeedback`（formula_id / demand / outcome / kind / target / before / after / reason）→ `GenerationFeedbackLog`。
- 新增路由：
  - `POST /api/feedback/generation`（必须指向真实配方，404/400 校验）
  - `GET  /api/feedback/generation`
  - `GET  /api/feedback/generation?view=lessons&demand=...`（教训）
- 回灌生成：`POST /api/ai/candidates` 自动读教训 → `guidance_from_lessons` → `apply_guidance` 过滤掉违反「人工下调过配比」的候选；`view=lessons` 可单独看 guidance。
- 落盘：`persist.py` 的 dump/load 已带 gen_feedback（重启不丢）。
- 测试：`tests/pyramid/test_contract_gen_feedback.py`（8 条）+ 不变量 1 条，全量 293 passed。
- 边界：教训只做「约束/提示」，不改 verdict；引擎仍是唯一裁决者（F-03）。
