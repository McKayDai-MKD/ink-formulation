#!/usr/bin/env bash
# ink-formulation 测试金字塔 · 一页式跑法（可重复跑）
#   用法： bash scripts/run-tests.sh
#   L4 不进这里：它要真实服务 + 浏览器，见 tests/e2e/run_e2e.py
set -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 2

PY=python
command -v "$PY" >/dev/null 2>&1 || { echo "找不到 python"; exit 2; }

$PY -c "import inkform" 2>/dev/null || {
  echo "-> 安装核心包: pip install -e . pytest"
  $PY -m pip install -q -e . pytest || exit 2
}

run_layer() {
  local name="$1"; local path="$2"
  echo ""
  echo "=== $name ==="
  $PY -m pytest "$path" -q 2>&1 | tail -2
  local rc=${PIPESTATUS[0]}
  [ "$rc" -eq 0 ] && echo "  [PASS] $name" || echo "  [FAIL] $name (rc=$rc)"
  return "$rc"
}

rc=0
run_layer "L0 静态（import）" tests/test_baseline.py 2>/dev/null || true
run_layer "L2 契约（鉴权）"   tests/pyramid/test_contract_auth.py   || rc=1
run_layer "L2 契约（门禁）"   tests/pyramid/test_contract_gate.py   || rc=1
run_layer "L2 契约（端点）"   tests/pyramid/test_contract_endpoints.py || rc=1
run_layer "L2 契约（持久化）" tests/pyramid/test_contract_persist.py || rc=1
run_layer "L2 契约（MCP）"    tests/pyramid/test_contract_mcp.py     || rc=1
run_layer "L2 契约（规则录入）" tests/pyramid/test_contract_rules.py   || rc=1
run_layer "L2 契约（生命周期）" tests/pyramid/test_contract_lifecycle.py || rc=1
run_layer "L2 契约（版本化）" tests/pyramid/test_contract_versions.py  || rc=1
run_layer "L2 契约（求解器）" tests/pyramid/test_contract_solver.py    || rc=1
run_layer "L1 求解器（穷举）" tests/test_solver_exhaustive.py           || rc=1
run_layer "L3 不变量"         tests/pyramid/test_invariant_domain.py || rc=1
run_layer "L3 不变量（接线）" tests/pyramid/test_invariant_wiring.py || rc=1
echo ""
echo "=== L1 单元（全部） ==="
$PY -m pytest tests -q 2>&1 | tail -1
[ "${PIPESTATUS[0]}" -eq 0 ] || rc=1

echo ""
if [ "$rc" -eq 0 ]; then
  echo "金字塔 L0~L3 全绿。L4: python tests/e2e/run_e2e.py"
else
  echo "有层失败（rc=$rc）"
fi
exit "$rc"
