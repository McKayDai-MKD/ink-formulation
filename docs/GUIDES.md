# 怎么录一条规则 / 一条教训（GUIDES.md）

> 2027-01-02 整改 #4：`/api/rules` 和教训库原来「有接口、没入口」——这份文档给出可直接抄的示例。
> 对应接口：`POST /api/rules/import`（规则）、`POST /api/feedback/generation`（教训）。

---

## 一、录一条规则（企标 / 内控条款）

**铁律：规则必须带 `source`，没有来源的规则不投票、整批被拒。**

```bash
curl -X POST http://127.0.0.1:8800/api/rules/import \
  -H 'Content-Type: application/json' \
  -d '{
    "source": "企标 Q/INK-002",
    "who": "alice",
    "reason": "把内控标准录进规则库",
    "rules": [
      {"rule_id": "Q-1", "kind": "quantity", "when": "溶剂",
       "limit": 65, "message": "溶剂占比不超过 65%（§4.2）", "severity": "blocker"}
    ]
  }'
# → {"ok": true, "imported": 1, "version": "v1+1", "ids": ["Q-1"]}
```

六种 `kind`：`mutual_exclusion` / `dependency` / `conditional` / `ratio` /
`quantity` / `no_upper_limit`。字段见 `docs/ARCHITECTURE.md` §规则。
模板文件：`data/rules-template-example.json`、`data/enterprise-standard-example.json`。

**预置规则**：`serve` 启动时会读 `data/rules-preset.json`（若存在），所以打开就有
2 条示例规则，不用先空跑一次。

---

## 二、录一条教训（人工确认后的差距）

**必须指向一个真实配方**（`formula_id` 不存在 → 404）。四种 `kind`：

| kind | 记什么 | 会怎样回灌生成 |
|---|---|---|
| `part` | 某料号配比被改（60→55） | 下一轮候选里该料号超过 55 的**被筛掉** |
| `metric` | 某指标被改（VOC 8→5） | 候选自带 `properties` 时，超过 5 的**被筛掉** |
| `constraint` | 漏了约束（如 UV 固化） | 候选里没有对应能力材料（code 含标签）的**被筛掉** |
| `weight` | 优先级错了（成本 0.2→0.5） | 写进 `guidance.weight_overrides`，供需求翻译层覆盖权重 |

```bash
curl -X POST http://127.0.0.1:8800/api/feedback/generation \
  -H 'Content-Type: application/json' \
  -d '{
    "formula_id": "F-0001",
    "demand": "卫生巾上印二维码",
    "outcome": "adjust",
    "kind": "part",
    "target": "ACR60",
    "before": "60", "after": "55",
    "reason": "树脂太多，成膜太硬",
    "who": "alice"
  }'
# → {"ok": true, "id": "GF-0001", "n": 1}
```

`outcome`：`ok`（照用，只进统计，**不成教训**）/ `adjust` / `reject`（被否）。

读教训：

```bash
curl 'http://127.0.0.1:8800/api/feedback/generation?view=lessons&demand=卫生巾上印二维码'
curl 'http://127.0.0.1:8800/api/feedback/generation'            # 全部
```

---

## 三、一句话需求怎么走到候选

```bash
# 1) 澄清：一句话进来，服务会先借规则库翻译（substrate/targets + translation 草案）
curl -X POST http://127.0.0.1:8800/api/ai/clarify \
  -d '{"text": "帮我算一个油墨配方，能够在卫生巾上打印出二维码"}'
# → draft.substrate = "吸收性"，translation.spec_draft = 指标草案（已核实的 + 待确认的）

# 2) 补全缺失项后再出候选（print_type 等）
curl -X POST http://127.0.0.1:8800/api/ai/candidates \
  -d '{"text": "...", "print_type": "水性柔印油墨", "substrate": "吸收性",
       "targets": {"voc_pct": 5}, "proposals": [...]}'
```

---

## 四、建配方时用错料号会立刻提示

```bash
curl -X POST http://127.0.0.1:8800/api/formulas \
  -d '{"formula": {"name": "x", "solutions": [{"lines": [{"material_code": "ACR60", "parts": 55}]}]}}'
# → 响应里带 warnings: [{"code": "unknown_material", "material": "ACR60", "suggestion": ""}]
```

料号不在库里仍会建成功，但会立刻给 `warnings`（软警告，不阻断）——不用等 blockers
才看到 coverage 0%。
