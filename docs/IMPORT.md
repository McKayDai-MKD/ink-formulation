# 厂家资料导入（IMPORT）

> 对应需求清单 L 段（L-01~L-10）。一句话：**导入不直连档案，人工确认是唯一入口。**
> 最后更新：2026-12-24。

---

## 它怎么走

```
一份资料（CSV 模板 / JSON / TDS 文本）
   │  ① extract（可选，纯文本）
   ▼
ImportProposal ──② decide──▶ new | revision | conflict
   │  ③ 人看分类
   ▼
confirm(who=…)  ──▶ 写进目录（带 TDS 值 + 来源页 + 版本）+ 记下是谁确认的
```

- **没有「直接写库」这条路**：`decide` 只分类，不写；`confirm(who=)` 才写，且 `who` 为空会抛错。
- **新料 / 改版 / 冲突** 分得清：
  - `new` 目录里没有这个料 → 新建（料号：模板 `code` 列优先，留空才用 `MAT-…` 占位）
  - `revision` 同名、值没变 → 无事发生（不会重复创建）
  - `conflict` 同名、值变了 → **必须人来拍板**（可能供应商改配方，也可能抄错了）

---

## 三种输入

| 输入 | 谁提供 | 怎么读 |
|---|---|---|
| **CSV 模板** | 厂里自己填（或研究数据） | `load_material_imports(...)`，列：`code,name,supplier,solids,density,voc,price,source_doc,source_page` |
| **JSON** | 上游抽取器的输出契约 | `[{"name","code","fields":{...},"supplier","source_doc","source_page"}]` |
| **TDS 文本（.txt / .md）** | 复制一段厂家 TDS 的关键行 | `extract.extract_fields` 抽字段（**不依赖模型**） |

### TDS 文本抽取器（`modules/extract.py`）

- **字段同义词**：固含 / 固体份 / 不挥发物 / NVM / solids → `solids`；密度 / 比重 / specific gravity → `density`；VOC；价格
- **单位归一**：`60%` → `0.60`；**裸数字**（`固含 60`）只对 solids / voc 归一，`密度 1.02`、`价格 25` 保持原样
- **缺字段 → `warnings`**（"field not found: density"），**不瞎填**
- 输出就是 `ImportProposal`，可直接进 `decide → confirm`

> 它**不读 PDF / 不做 OCR**。要读扫描件，需要另接 OCR 或模型——但不管谁读，输出都按同一个 shape 进同一个 staging 流程。

---

## 命令

```bash
# 1) 分类，先别确认
python -m inkform.cli import fixtures/imports/datasheets.csv --catalogue cat.json

# 2) 用人名确认（默认只确认 new；--only conflict 只确认冲突）
python -m inkform.cli import fixtures/imports/datasheets.csv --catalogue cat.json --confirm alice
python -m inkform.cli import fixtures/imports/datasheets.csv --catalogue cat.json --confirm alice --only conflict

# 3) TDS 文本也能直接导入
python -m inkform.cli import fixtures/imports/tds-sample.txt --catalogue cat.json --confirm alice
```

`--confirm` 不填 → **不会写任何东西**（只会打印分类）。

---

## 几个必须知道的设计

1. **`code` 是厂里的料号**，不要留空（留空会用 `MAT-<名字缩写>` 占位，不是你们厂的编码体系）。
2. **来源必须留**：`source_doc` / `source_page` 会写进 TDS 的 `tds_doc` 与每条的 `source_page`——将来要回答「这个数哪来的」。
3. **冲突不能自动过**：`conflict` 只能由人确认；确认时才带 `who`。
4. **研究数据也是走这条路**：`data/materials-researched.json` 是研究沉淀，但真要走导入，它是另一条路径（直接当目录文件用，见 `docs/guides/from-d0-to-d1.md`「三步走」）。
5. **AI 抽取器没做**：`extract` 是纯文本、规则式；将来接 LLM/OCR，只需产出同样的 `ImportProposal`，其他不变。

---

## 测试守着这些

```bash
python -m pytest tests/test_import_flow.py tests/test_extract.py -q
```
- CSV / JSON / txt 三种输入都能加载
- 新料 → 确认 → 入目录（带 code）；再次导入 → revision
- 冲突没人确认 → 拒绝写
- CLI 端到端（子进程）能跑通
