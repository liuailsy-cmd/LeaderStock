# LeaderStock 数据库

使用 SQLite。公共库默认路径为 `database/data/market.sqlite`，可以通过 `LEADER_MARKET_DB` 更换。用户库位于 `database/data/users/<用户名的 SHA-256>.sqlite`，每个账号一个文件。时间戳字段如 created、updated 使用 Unix 秒，研究日期为 YYYY-MM-DD。

## 公共行情库

| 表或视图 | 用途 |
|---|---|
| sessions | 交易日和上一交易日 |
| snapshots、quotes | 收盘快照的行数、校验信息及每日证券行情 |
| bars、history_cache | OHLCV 日线与历史收盘缓存 |
| daily_feeds | 按日期、来源和参数保存的行情接口快照 |
| daily_flow | 按交易日及代码保存的个股资金流 |
| feeds | 原接口缓存存档和秘塔搜索缓存 |
| cooldown、gaps | 接口冷却时间及日线缺口重试时间 |
| daily_collection | 每日采集状态、完整性和重试进度 |
| daily_market（视图） | 合并快照与日线 |
| daily_coverage（视图） | 按日期统计收盘证券、K 线、资金及接口快照条数 |

### 行情日期

`day` 采用北京时间的 YYYY-MM-DD。收盘行情、指数和个股 K 线、资金流按交易日记录。涨停、炸板和龙虎榜等支持指定日期的接口按请求交易日归档。财报、业绩预告、新闻、概念和其他实时来源按采集日保存。报告期保留在 params 中，fetched 记录实际采集时刻。同一天相同来源与参数的再次采集更新当天快照，其他日期不变。

首次升级从旧 feeds 缓存复制仍可确定日期的行情数据，保留旧表。历史查询只读取指定日期快照，当日未采集时提示未更新。旧库中已覆盖的版本无法复原。接口快照统计按来源和参数分组计数，不代表证券数。

```sql
SELECT * FROM daily_coverage ORDER BY day DESC;
SELECT source, params, datetime(fetched,'unixepoch','+8 hours') AS collected
FROM daily_feeds WHERE day = '2026-12-28';
```

## 登录库

`database/data/auth.sqlite` 与业务数据分离。accounts 保存账号、随机盐、scrypt 密码摘要、一次性激活码摘要与失败锁定状态。login_sessions 保存随机会话令牌的摘要、账号和过期时间。后端从 HttpOnly Cookie 识别登录身份，注销删除对应会话。仅允许配置中已有的交互账号，system 无登录权限。原有用户名仍映射到原来的用户库。

## 用户库

系统账号 system 使用独立的用户库，不出现在手动用户列表中。每天的研究任务创建独立会话，原始提问和回答在 turns，body.daily 内含当时的技能全文、模型名、提示词和快照日期。SDK 原始会话保存在 research_workspaces.entries，CLI 模式保存 body.daily.cli_messages。对比日报时可在系统库执行以下查询。

```sql
SELECT t.research_day, json_extract(t.body,'$.daily.snapshot') AS snapshot,
       t.question,t.answer,t.session
FROM turns t JOIN research_workspaces w ON w.turn_id=t.id
WHERE w.state='completed' AND length(trim(t.answer))>0
ORDER BY t.research_day;
```

每位用户一个文件，仅有三张表。首次升级前在同级 backups 目录保留旧库副本，后缀为 .sqlite.bak。备份含对话和旧资料，按个人数据保管。

| 表 | 每行内容 |
|---|---|
| turns | 一轮对话。day 按提问创建时间换算为北京时间，research_day 是研究截止日。question、answer 可直接浏览。body 包含完整记录，summary 保存按需生成的摘要 |
| skills | 一个技能当前生效的内容。共享技能从项目文件同步，个人规则保存后替换旧内容，清空后删除 |
| research_workspaces | 一个会话的研究空间。goal、day、state 对应最新一轮，evidence 保存工具证据数组，entries 和 revision 用于恢复 SDK 会话 |

turns 建有 (day,id) 和 (session,id) 两个索引。按日期读取可请求 GET /api/v3/me?day=2026-12-29，携带登录会话 Cookie。跨日继续同一会话会复用原工作区。工作区只供后端使用。

```sql
SELECT day,session,question,answer,research_day
FROM turns WHERE day='2026-12-29' ORDER BY id;

SELECT name,version,source,body FROM skills;

SELECT session,goal,state,turns,calls,ok,partial,failed
FROM research_workspaces ORDER BY turn_id DESC;

SELECT w.session, json_extract(e.value,'$.tool') AS tool,
       json_extract(e.value,'$.note') AS note
FROM research_workspaces w, json_each(w.evidence) e
WHERE w.session=:session;
```
