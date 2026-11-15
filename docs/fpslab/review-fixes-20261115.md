# PR #25 审阅修复：Windows 与日志完整性

2026-11-15；基于 `f3e0160f92999605d23f82b349133d251197e0b6`。这是 0.3 的运行/数据校验修复，物理与策略参数未调整。初始导入清单 `tools/fpslab/IMPORT_MANIFEST.json` 保留为历史，不把它的旧 hash 冒充修复后字节；本次源码清单见 [修复来源与校验](evidence/review-fixes-20261115.json)，之后以 Git commit 和逐局源码快照确定运行身份。

## 审阅意见与处理

| 事项 | 处理 | 来源/验证范围 |
| --- | --- | --- |
| 中文 Windows 默认编码读写 UTF-8 失败 | 显式 UTF-8；补全普通/压缩文本入口 | 采用 HowseaonLink 在 #25 提供的补丁；其 Windows before/after 是本人报告，Codex 未独立运行 Windows |
| Windows 快照 key 的反斜杠导致 KeyError | 模块和几何 key 使用 `as_posix()`；保留自检 | How 的补丁/诊断；Mac 回归及快照测试通过 |
| Windows 策略子进程管道不能由 selectors 等待 | 改为持久 I/O 线程，在同一截止时间内完成写入和响应；退出/超时清理进程 | Codex 补查：[Python 官方说明](https://docs.python.org/3/library/selectors.html)明确 Windows selectors 不支持管道；Mac 上实际测独立进程、200KB请求、超时和超大响应；Windows待CI/同伴复验 |
| metadata重复覆盖、footer非末行仍判完整 | verify/audit/calibrate 共用流式严格解析器 | 支持本地 `fpslab.training-export.v1` 与 AGX `agent-tournament.training-export.v2`；未知schema明确失败，不能猜成兼容 |
| 数据目录含义/大文件/全局规则归属 | 明确批次目录在本地或受限持久存储；地图体积与离线理由；AGENTS标明来源 | 不把无人回复写成全员确认；本次不合并 |

严格解析检查首行唯一metadata、唯一outcome→末行唯一footer、记录顺序、席位绑定、每席step递增、决策原始字节/行数/SHA和官方逐席计数。重复JSON键、损坏JSON/gzip、后置记录、决策删改及席位错配都拒绝；CLI verify/audit/calibrate 失败返回非零。无 `type=decision` 的真实行与CRLF按实际字节处理。完整性不等于健康比赛或高质量训练样本，摘要也不能认证metadata真伪；不完整数据的派生结果不得作为已验训练集使用。

## 本次实际验证

- macOS arm64/Python 3.13，`python3 -X warn_default_encoding -W error::EncodingWarning -m unittest discover -s tests -v`：**84/84**。旧69项保留，新增15个测试方法，覆盖多种有效导出格式、损坏/拼接/身份反例、CLI退出、非UTF-8默认读写模拟与策略管道。
- Dust2/seed43/quick，一场本地对局完整结束，比分2:2、十席0 fault，墙钟14.996s；十席各2936条决策，严格导出校验全部通过。只是快速本地功能复核，不是 AGX 完整时钟对拍或策略收益。
- 对 Zqqq-qq 此前提供的既有真实日志重新执行 verify/audit：29,287条决策、100,774,520决策原始字节，完整性通过；18个已观察武器时钟记录可继续分析。没有下载新对局、重拟合物理或训练。原始日志未入Git，文件身份在证据清单。
- CI增加 Ubuntu/Windows matrix，关闭UTF-8模式并启用默认编码告警检查；尚无本次远端CI结果前不得称两平台已通过。Windows cp936路径另有本地注入测试，不能把它说成这台Mac真的运行了Windows。

首次远端CI（commit `7814bc3`，[run 43691946422](https://github.com/Zqqq-qq/comp7608a-agx-assignment/actions/runs/43691946422)）：Ubuntu通过；Windows 83项通过、1项CLI测试错误。定位到包含中文metadata的JSON打印到非UTF-8 stdout会编码失败，导致没有JSON输出；已补命令行stdout显式UTF-8，并在所有主机强制cp1252输出环境复现该回归。保留此失败，新提交的Windows/Ubuntu最终状态另以实际run为准。

HowseaonLink 报告 Windows 旧69项在补丁后通过及一场完整本地演示，这些贡献与其报告保留；本次还增加了共享解析与管道修复，因此仍请其对最新提交复验，不能把旧补丁的测试当成本次全部代码的Windows验收。

## 同伴新数据与后续边界

How 已在 #25 报告持有两场本人训练导出，可提供受限共享和派生清单。Codex本轮尚未取得/独立校验，既有“未取得其私有轨迹”仍是取得状态，不代表其没有数据；逐场数量、总数与hash需以原件核对后登记。低可见率是排查接敌/视线的线索，不能单凭两局统计断言全部输因。

本轮保持零第三方默认依赖，不接入CUDA或训练器、不替成员确认GPU任务。独立可选CUDA原型可另提小PR说明依赖与CPU/GPU对拍门；不在本修复中替团队作全局决策。AGX真实数据校准、独立留出和线上实测的边界不变。

最终远端复核：`a4eba6386330dc2c837f90aa1dbc067272408241` 的 [run 43692497757](https://github.com/Zqqq-qq/comp7608a-agx-assignment/actions/runs/43692497757) 已完成，Windows与Ubuntu两任务均success（84项）。这是托管runner的本地回归，不是How本人中文Windows全部交互流程或AGX判定验收；新同伴复审仍待完成。后续仅文档补录不改变该次测试的源码字节。
