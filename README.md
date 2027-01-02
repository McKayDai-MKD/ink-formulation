<div align="center">

# InkFormulation

**开源的油墨配方系统 —— 判定只来自规则和计算，AI 只提建议。**

[![tests](https://img.shields.io/badge/tests-250%20passed-3fb950)](#status)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![site](https://img.shields.io/badge/site-inkformulation.dev-ff5a3c)](https://inkformulation.dev)
[![python](https://img.shields.io/badge/python-3.11%2B-3572A5)](pyproject.toml)

[**官网**](https://inkformulation.dev) ·
[架构](https://inkformulation.dev/architecture/) ·
[安装](https://inkformulation.dev/install/) ·
[文档](https://inkformulation.dev/docs/) ·
[API / MCP](https://inkformulation.dev/api/) ·
[做不到什么](https://inkformulation.dev/#limits)

</div>

---

## 这是什么

一个给油墨/涂料配方用的**地基系统**，不是 AI 产品。

一句话需求进来，模型可以提议两套配方草稿；但**草稿只是提议，不是结论**。能不能用，由四件事决定：

| | |
|---|---|
| **料号档案** | 每个原料的数据从哪来、谁审过、哪一版 TDS |
| **配方对象** | 组成 + 工艺 + 版本，可改版、可回滚 |
| **规则与计算** | 固含 / 密度 / VOC / 成本 是确定性算式；六类规则 + GB 38507 禁用溶剂 |
| **实验反馈** | 反馈改回档案，带版本历史 |

**关掉 AI，判定照样能跑。**

```
料号档案 → 配方草稿 → 校验（计算 + 规则）→ 门禁 → 发布 → 反馈 → 回到料号档案
```

## 30 秒看到它凭什么可信

```bash
git clone https://github.com/McKayDai-MKD/ink-formulation && cd ink-formulation
pip install -e . pytest
python -m pytest tests -q          # 250 passed
python -m inkform.cli demo         # 整条链路：建 → 校验 → 阻断 → 签名 → 发布
```

或者只看一次校验：

```bash
python -m inkform.cli validate fixtures/sample.json
# → verdict + 固含 / 密度 / VOC / 成本 + 覆盖率 + 未校验清单 + 快照
```

想连界面点：`python -m inkform.cli serve`（REST，8800）或接 Strapi 管理端，见 [安装页](https://inkformulation.dev/install/)。

## 五条铁律

1. **判定只来自规则和计算** —— 算不了的（粘度、附着力、干燥时间）明说「未校验」，不判过。
2. **AI 是提交物，不是结论** —— 模型输出的料名必须回料号档案核对；对不上标「未建档」，不参与计算。
3. **没来源的规则不投票** —— 没有 source 的规则只进 unverified，不改变 verdict；规则录入口整批拒。
4. **只有 pass 能进正式历史** —— 门禁 422 带 reason 和 blockers；每个动作进审计（只增不改）。
5. **每个结果都能回放** —— 判定快照记下当时的规则版本、引擎版本、TDS 版本。

## 现在能用的能力

- **料号档案** + TDS 版本历史（改版写 history、bump `tds_version`，判定快照记当时依据的版本）
- **六类规则**（互斥 / 依赖 / 条件 / 比例 / 用量 / 无上限）+ GB 38507 禁用溶剂
- **规则录入口** `POST /api/rules/import` —— 企标 / 合同条款，**必须带 source**，重复 id / 非法 kind 整批 400
- **状态机七态**：draft → designing → validating → reviewing → published → frozen → retired
- **生命周期动作**：freeze / withdraw（要 who + reason）/ revise（已发布开新稿）/ rollback（回历史版本）
- **审批**：角色只来自会话，请求体里的 `role` 一律忽略；无会话 401
- **乐观锁**：`POST /api/formulas/{id}/validate` 带 `if_rev`，版本不符 409
- **REST 55+ 路由** + **MCP 11 工具**（只读默认，写要显式开）
- **导入确认**：暂存 → 人工确认（要名字）→ 入档，不直连档案
- **审计** + **原件留档**（sha256 内容寻址）
- **AI 层**：澄清 / 候选 / 纠偏 / 拒否抑制 / 版本化；已实测接 DeepSeek（`deepseek-chat`，可配）

## 架构（四层，AI 在判定之外）

![四层架构：数据层、计算层、判定层、反馈层与 AI 层](https://inkformulation.dev/assets/diagram-architecture.png)

- **数据层** 料号档案 / TDS / 规则 / 导入暂存
- **计算层** 固含、密度、VOC、成本；覆盖率与未校验清单
- **判定层** 六类规则 + GB 38507 → verdict + 阻断项 + 快照（唯一能产生结论的地方）
- **反馈层** 实验反馈 → 版本历史 → 回到档案
- **AI 层**（虚线，可拔掉）提议、解释，不参与判定

更多图：[用例图](https://inkformulation.dev/architecture/)、[数据流](https://inkformulation.dev/assets/diagram-flow.png)、[部署](https://inkformulation.dev/assets/diagram-deploy.png)。

## 仓库结构

```
src/inkform/        核心包（250 tests）：料号 / 配方 / 规则 / 计算 / 门禁 / 状态机 / 审计 / 导入 / REST / MCP
tests/              测试金字塔（L0 静态 · L1 单元 · L2 契约 · L3 不变量 · L4 e2e）
site/               官网（inkformulation.dev）
docs/               STATUS / ROADMAP / ARCHITECTURE / LIMITS / ACCEPTANCE / IMPORT / MCP …
calc-service/       旧的计算服务（保留为现状）
cms/                Strapi 5 管理端（料号档案 / 规则库 / 运行日志）
dify/               工作流与插件（AI 层，独立）
infra/              compose
```

## 它不做的事（先说清楚）

- **不是 AI 产品**：AI 只提建议、给解释；判定来自规则与计算。
- **没有真实工厂 TDS**：仓库里的研究数据是公开来源典型值。
- **不做性能预测 / 配方最优化**；不替代 ERP / MES；不承诺「自动出可生产配方」。
- **企标 / 合同条款要你自己录**（没 source 不投票）。

完整边界：[docs/LIMITS.md](docs/LIMITS.md)

## 文档

| 文档 | 内容 |
|---|---|
| [docs/STATUS.md](docs/STATUS.md) | 现在是什么状态、下一步做什么 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 四层架构、五条铁律 |
| [docs/MODULES.md](docs/MODULES.md) | D×G 分档与模块清单 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 路线图 + 逐模块诚实标注 |
| [docs/LIMITS.md](docs/LIMITS.md) | 做不到什么 |
| [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) | 什么叫「做完了」 |
| [docs/IMPORT.md](docs/IMPORT.md) | 厂家资料导入（暂存 → 确认 → 入档） |
| [docs/MCP.md](docs/MCP.md) | MCP / REST 调用（含两个入口端口对照） |
| [docs/GUIDES.md](docs/GUIDES.md) | 怎么录一条规则 / 一条教训（可直接抄的示例） |
| [docs/guides/from-d0-to-d1.md](docs/guides/from-d0-to-d1.md) | 从 D0 走到 D1 |
| [decisions/](decisions/) | 决策记录（为什么这样定） |

## 状态

```
tests      250 passed · 测试金字塔 L0~L3 全绿
engine     0.2.0
规则版本    v1+1（企标 Q-1 为示例）
档位       D1 × G1
```

真实配方还没跑过；研究数据是公开来源典型值。**这个仓库是骨架和地基，不是成熟成品。**

## Provenance

`src/inkform/` 是 2026-12 另起的核心包；旧的 `calc-service/` 是当年为公开发布重写（原来的计算服务是个 `return "OK"` 的空壳），`cms/` `dify/` `infra/` 来自原项目，去掉了内部主机名和凭据、修好了读写工具。

## License

[MIT](LICENSE)
