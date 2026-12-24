# inkformulation site

零依赖静态站（首页 + 4 个专题页），可部署到 Cloudflare Pages。

```
index.html          首页（定位 / 现在有什么 / 分档 / 架构 / 做不到 / 5 分钟验证）
docs/index.html     文档索引（链到仓库 docs/）
api/index.html      API / MCP（协议 / 11 工具 / 门禁路由 / 安全边界）
import/index.html   厂家资料导入（流程 / 三种输入 / 分类 / 命令）
guides/index.html   指南（D0→D1，没有厂也能走、5 分钟验证）
assets/site.css     样式
```

**内容 = 仓库当前真实状态。** 状态段落同源 `docs/STATUS.md`、`docs/MODULES.md`、`docs/ARCHITECTURE.md`、`docs/LIMITS.md`。
尚未完成的功能**不写页**；站上写「进行中」的东西必须与 PR 真实状态一致。
