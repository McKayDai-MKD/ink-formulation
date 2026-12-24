# 从 D0 走到 D1

> 写给要上手的人。做完这一页，校验结果会从「不可信 · 演示」变成「可信」。
> 默认你已经能跑：`pip install -e . pytest && python -m pytest tests -q`

---

## 先说一句：这个项目没有「厂」

这个仓库是**开源参考实现**——没有哪家工厂的数据可等。
所以 D1 = **用公开来源的典型数据**（`data/materials-researched.json`，每条带来源）作为起点；
如果以后有真实工厂，再把自己的 TDS 换进来即可（流程一样，见下）。

**两种走法**
- **A. 没有厂**（现在）：直接用研究数据当 D1 起点 → 见下面的「三步走」
- **B. 有厂**：把自己的 TDS 填进模板，走下面「四步走」

---

## 这一刻的你在哪

**D0 = 示例数据。** `data/materials-researched.json` 里是公开来源的典型值（不是你们厂的 TDS），
`cms/seed/` 里是编的材料。用它们算出的判定都会带 `unverified_demo: true`，**不能拿去上产线**。

**D1 = 自己厂的料号。** 有了真实料号 + TDS 后，确定性计算（固含 / 密度 / VOC / 成本）才算可信。

---

## 三步走（没有厂，用研究数据）

```bash
# 一条命令：研究数据当目录 → 校验 D1 → 带上 GB 38507 的限值
python -m inkform.cli validate fixtures/validate-d1.json --maturity D1 \
  --catalogue data/materials-researched.json \
  --specs data/rules-from-gb38507.json
```

看输出：
- `verdict` = `pass`（或 warn / reject，但你可以读）
- `coverage_pct` = 100
- `snapshot.unverified_demo` = **false** ← 水印摘掉了
- `properties` = 固含 / 密度 / VOC / 成本（都有依据）
- `unverified` = 只有「算不了」的指标（粘度 / 表面张力 / 附着力 / 干燥时间）

> 想自己改配方：改 `fixtures/validate-d1.json` 里的 `lines`（`material_code` 必须是研究目录里的料号），
> 或自己写一个 fixture。`print_type` 要写对（如 `凹印油墨`）——GB 38507 的限值按油墨类型不同。

---

## 四步走完（有厂，用你们自己的 TDS）

### 1. 把厂里的 TDS 抄进模板（也适用于研究数据）

用 `fixtures/imports/datasheets.csv` 这个表头，一行一个原料：

```csv
code,name,supplier,solids,density,voc,price,source_doc,source_page
ACR60BAC,热塑性丙烯酸树脂（60% 乙酸丁酯溶液）,某树脂厂,0.60,1.02,0.40,25,TDS-2026-11.pdf,p2
WAE45,水性丙烯酸乳液（固含 45%）,某乳液厂,0.45,1.05,0.01,18,TDS-2026-12.pdf,p1
```

- `code` 是**厂里的料号**（建议填，别留空；留空系统会按名字生成个占位 `MAT-…`，但那个料号不是厂里的编码体系）

- `solids` 是**质量分数**（0.60 = 60%），不是百分数
- `voc` 同口径（溶剂 = 1.0，水 = 0）
- `price` 元/kg，`source_doc` / `source_page` 是溯源用的（**别空着**，以后要回答「这个数哪来的」）

### 2. 先看分类，别急着确认

```bash
python -m inkform.cli import 你的datasheets.csv --catalogue 你的目录.json
```

会打印每条是 `new`（新料）/ `revision`（改版，值没变）/ `conflict`（同名但值变了）。
**这三类的处理方式不一样**：
- `new` → 正常新建
- `revision` → 没变化，可以不管
- `conflict` → **需要人来拍板**（可能供应商改了配方、或你抄错了）

### 3. 用人名确认

```bash
python -m inkform.cli import 你的datasheets.csv --catalogue 你的目录.json --confirm 你的名字
```

**不填 `--confirm` 不会写**；`--only conflict` 可以只确认冲突项。
确认后目录文件里就有料号了（`MAT-…`）、每个数带着来源页。

### 4. 校验时把档位调成 D1

```bash
python -m inkform.cli validate fixtures/sample.json --maturity D1
```

看输出里的 `snapshot.unverified_demo`：**它变成 `false` 了**，才说明你脱离了 D0。

> 也可以 `python -m inkform.cli import ...` 之后再跑校验 —— 但现在的 `validate` 读的是 fixture 里的材料，
> 要读你的目录文件，用下面的 python 片段（或等下一步把 `--catalogue` 接进 validate）：

```python
from inkform.model.material import Material, TdsValue
from inkform.modules.import_flow import stage_all
import json

cat = json.load(open("你的目录.json", encoding="utf-8"))
mats = [Material(code=m["code"], name=m["name"], tds={k: TdsValue(v) for k, v in m.get("tds", {}).items()})
        for m in cat["materials"]]
```

---

## 做完之后，你该看到什么

| 项 | D0（现在的示例） | D1（你自己的料） |
|---|---|---|
| `snapshot.unverified_demo` | `true` | `false` |
| 判定 | `advisory`（不可信） | 可以是 `pass` / `warn` / `reject` |
| 覆盖率 | 43–45% | 应该接近 100% |
| 能不能上产线 | ❌ | ✅（门禁只放 pass） |

---

## 卡住了先看这几条

- **覆盖率还是低** → 你的配方里还有没建的料（名字对不上料号）。回去 `import` 把缺的料补上。
- **`conflict` 太多** → 先查是不是同一个料用了两种写法（比如带不带空格）。别名在导入时会自动归一，但**料号本身必须是一个**。
- **`unverified_demo` 还是 true** → 你传的 `--maturity` 还是 `D0`，改成 `D1`。
- **想改某个料的值** → 走 `conflict` 流程（新人名确认），别手工改 JSON（会丢来源页）。
- **GB 38507 判得不对（比如水性限值套到溶剂配方上）** → 看 `--print-type` / fixture 里的 `ink_type` 写对了没：
  溶剂油墨写 `溶剂油墨` + `凹印油墨`；水性写 `水性油墨` + `凹印油墨`，还要给 `substrate`（吸收性/非吸收性）。
- **研究数据能不能当真？** → 不能。它是公开来源的典型值（每条有 `tds_note` 写来源），
  不是任何一家厂的 TDS。真要用，把你们厂的 TDS 按模板填进来替掉它（走四步走）。
