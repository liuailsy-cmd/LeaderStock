# LeaderStock

基于 pi-agent 的 A 股龙头研究工具。V3 支持普通对话、四类龙头报告、行情查询、策略回测和个人复盘。报告先给结论，再列出证据、风险与数据缺口。仅供研究，不执行交易。

- [当前设计与数据流](docs/design.md)
- [下一步计划与验收标准](docs/roadmap.md)
- [命令行、工具示例及数据口径](stock-agent-v3/README.md)

## 本机启动

准备 Python 3.12、Node.js 24 和 pnpm。在仓库根目录用 PowerShell 执行以下命令。

~~~powershell
py -3.12 -m venv .venv
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -m pip install -r stock-agent-v3/requirements.txt
pnpm.cmd --dir stock-agent-v3 install --frozen-lockfile --ignore-scripts
if (!(Test-Path stock-agent-v3/.env)) {
    Copy-Item stock-agent-v3/.env.example stock-agent-v3/.env
}
~~~

在本机 `stock-agent-v3/.env` 填写硅基流动的 `SILICONFLOW_API_KEY` 和可用的 `SILICONFLOW_MODEL`。秘塔搜索按需填写 `METASO_API_KEY`。不提供硅基流动密钥时，对话依赖本机已配置的 pi 模型。

~~~powershell
& $py -X utf8 stock-agent-v3/market.py
& $py -X utf8 frontend/serve_v3.py
~~~

首次采集需要联网，默认初始化最近五个收盘交易日的全市场日表及四个指数。打开 [本机研究对话](http://127.0.0.1:8774/)，从侧栏查看市场概览、研究工具箱、研究记忆和我的 Skills。缺少行情时检查数据源和网络，采集成功后刷新页面。

## 使用边界

- `local` 和 `tester` 为可自由切换的本地档案，服务只监听回环地址。免密模式不提供身份认证。
- “联网补数”控制行情抓取。模型推理与秘塔搜索可能单独联网及计费。相关提问、选中的记忆和工具结果可能发送给所选模型服务。
- 数据库、聊天、交易、私有配置和安装依赖不随仓库分发。备份时保留本机 `stock-agent-v3/data/`。
- 历史报告和回测依赖对应的缓存日期，公开数据可能缺失或修订。个人规则需要手动保存，尚无自动发布策略的功能。

## 验证

~~~powershell
& $py -X utf8 -m unittest discover -s frontend -p test_agent_stream.py
~~~

完整集成测试依赖额外的本机历史样本，详见[设计文档](docs/design.md#验证范围)。
