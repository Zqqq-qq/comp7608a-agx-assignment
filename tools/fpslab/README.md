# FPS Lab：本地策略实验室

这是按 Zqqq-qq 的请求搭建的独立原型，功能参考 AGX FPS：本地运行策略、完成爆破对局、查看俯视回放、保存逐席观察/动作以及批量比较候选。

**版本 0.3 是 CPU 近似环境。不是官方 AGX 引擎，不提供竞技资格或线上胜率证明，也尚无 CUDA 后端／端到端 RL 训练器。** 详细差异见 [模型与规则边界](docs/MODEL.md)。新增烟闪／投掷、物品账本、音频接口和几何接入口，以及同伴数据具体用途，见 [0.3 功能与来源](docs/FEATURES-v0.3.md)；[0.2 校准记录](docs/CALIBRATION-v0.2.md)按历史保留。

## 先打开看看

需要 Python 3.10+，本版本不依赖 Node、NumPy、PyTorch 或其他第三方 Python 包。

macOS 可在 Finder 双击 `启动 FPS Lab.command`，保持终端窗口开启，再打开 <http://127.0.0.1:8765>。若系统要求授权本地脚本，可先用下面的终端方式。Windows / Linux 同样可以在项目目录运行：

```sh
python3 server.py --port 8765
```

Windows 若使用 `python` 命令，则运行 `python server.py --port 8765`。当前实测机器为 macOS arm64；未在 Windows / Linux 上独立验证。端口被占用时可用 `--port 8766`，浏览器地址同步改为该端口。服务只监听本机，不对局域网或公网开放；Control+C 停止。

## 第一次怎么用

1. 打开「实验工作台」，先选「铸造厂 · 训练场」、目标基线对稳健候选、快速检查、seed 42。
2. 点击「运行本地对局」。完成后自动进入回放，可播放、加速、拖动时间轴、跳转回合或保存带本地标识的回放图。
3. 页面下方分别下载公开帧、事件、地图、版本清单，以及选择某个席位的观察/动作日志。
4. 用「批量评测」比较两个策略。每对用相同 seed 并交换策略所在队伍，结果可导出 CSV。它减少部分初始位置偏差，不会把近似模型变成真实环境。
5. 理解流程后再选官方五张地图；保留候选楼层的粗图仍可能不连通，页面会显示连通分量。空格不自动补路，不将近似路径失败写成官方地图不可达。

快速模式缩短了时钟：先得 3 胜、最多 4 回合，第二回合后换边。完整时钟模式按公开时间参数运行先得 13 胜、最多 24 回合、12 回合换边、默认不加时；物理与判定仍然是近似实现。

## 接自己的策略

可选择「烟闪流程演示」查看本地烟雾／闪光与物品流程；回放的「声音：关」按钮由用户主动开启合成提示音。它不是 AGX 原音频。HowseaonLink v3.1 原样候选只用于兼容检查，不代表已正式参赛或更强。

「策略库」支持登记单个、自己信任的 Python 文件，入口为：

```python
def init(context):
    pass

def act(observation):
    return {}
```

- 每席一个独立、持久的子进程。观察结构支持原样官方 FPS v2 的本地短程适配测试，**不保证所有 AGX 策略直接兼容**。
- 当前只收单个 `.py`，没有 ZIP、辅助模块、权重上传或依赖安装管理。需要 NumPy 的自写策略，须自行在启动服务的同一 Python 环境安装；这不是本原型默认依赖。
- 只登记自己信任的代码：子进程有回调超时与 CPU 上限，但**不是 OS 安全沙盒**，代码仍可能访问本机文件或网络。不要向公网开放此服务或运行陌生策略。
- 本地回调超时/进程限制是本原型自己的保护，不是官方 CPU/RSS 验收。未实现的动作给出本地拒绝回执；`jump` 等不会凭返回字段就产生真实效果。
- 对局保存实际求值的单文件代码副本、hash 和当时进程加载的引擎源码及武器目录快照；不使用当前磁盘上的新文件冒充旧对局版本。

## 自动参数搜索（不是 RL）

项目目录运行：

```sh
python3 lab.py search --map arena --seed 1000 --seeds 2 --workers 2
```

它比较 8 组开火速度阈值、瞄准容差、最长等待参数；每个 seed 交换两次所在队伍，共 32 场。结果保存在 `data/search/<ID>/results.json`，每场保留配置、源快照与结果。只有健康完成的对局进入候选均分。

搜索 seed 的高分只是训练内指标。候选需在其他 seed / 地图上复评，再在 AGX 实测。若多组并列，就说明本次测试没有区分出优胜者，不应宣称找到更强策略。

## 用真实日志做校准材料

```sh
python3 lab.py audit /绝对路径/training.jsonl --output data/calibration/own-audit.json
python3 lab.py audit-combat /绝对路径/public-events.jsonl /绝对路径/public-frames.jsonl.gz --output data/calibration/armor-audit.json
python3 lab.py calibrate /绝对路径/training.jsonl --output data/calibration/motion-envelope.json
python3 lab.py verify /绝对路径/training.jsonl
```

支持 `.jsonl` 与 `.jsonl.gz`，识别真实 observation 行，不要求 `type=decision`。完整性按末尾 `export_complete` 的行数、原始决策字节数和 SHA-256 校验。

`audit` 增加筛选后的同场整回合留出停步比较、真实射击时钟及数据覆盖度；`audit-combat` 用已知命中事件和事前公开帧检查护甲转移，并比较装填事件。原 `calibrate` 仍只按地图统计移动包络。它们都是局部分析，不能当作全引擎校准：原始分位数只是**有效观测包络**：碰撞、姿态、武器及输入时序会混淆结果，不能当作确定物理参数。本版本不会自动覆盖引擎配置；需用留出对局和明确的场景测试验证。随本地工作区生成的 `data/calibration/` 结果可能引用此前用户提供的日志，不随源码包发布原始日志。

## 程序接口与证据

- `fpslab.World`：`observe(seat, first=False)` / `step(ten_actions)`，适合自写对照和后续训练适配。
- `fpslab.runner.run_match`：固定配置、seed、两个队伍策略并产生完整记录。
- `lab.py run --map dust2 --seed 43`：命令行运行一场本地对局。
- `data/matches/<ID>/manifest.json`：完整配置、地图与代码身份。
- `source-snapshot.zip`：保存当前运行进程加载时的自写引擎源码与目录值；不是提交 AGX 的包。
- `public-frames.jsonl.gz` / `public-events.jsonl` / `public-static.json`：公开回放材料。
- `training-seat0..9.jsonl.gz`：各席实际收到的观察与动作，使用独立 `fpslab.training-export.v1` schema。
- `data/batches/`：成对评测汇总；批量模式不保存完整轨迹，单场版本与结果仍保留。
- `data/validation/`：开发/烟雾检查，与日常实验记录分开，不当作竞技表现。

原始日志不提交 Git，也不能把整个项目或引擎放入参赛 ZIP。网页上的本地胜负没有官方评级、成绩或排名效力。

## 验证与后续

公开第三方参考见 [cs2-web 对照与 AGX 校准边界](../../docs/fpslab/cs2-web-reference.md)。历史文档指向的提交只作来源线索和局部算法对照，不是完整官方引擎；当前实现仍需用 AGX 真实对局逐项校准，本次没有复制该项目代码或资产。

```sh
python3 -m unittest discover -s tests -v
```

当前验证范围见 [验证记录](docs/VALIDATION.md)。本轮增加可运行烟闪／投掷、物品账本、分类音频与三角网查询入口；原始碰撞资产仍缺，自写算法仍需校准。下一步用新对局做独立验证，校准道具并补权威几何证据 → 测候选排序与线上结果是否对应 → 接向量化/GPU 后端与局部 RL。没有证据前不把本地 reward 或吞吐宣称为线上能力。

2026-11-15 审阅修复后：84/84本地回归通过，详情见 [Windows与严格日志校验](../../docs/fpslab/review-fixes-20261115.md)。verify/audit/calibrate 共用严格解析器，校验失败的CLI返回非零；只支持明确列出的本地v1/AGX v2导出，其他schema需另行适配。结构和摘要通过不认证metadata、不证明比赛健康或物理一致。How提供的Windows补丁已采用并保留归属，新版Windows/Linux仍待CI或同伴复验。

## 入库静态资料与数据盘

五张公开mapdata合计 **2,354,034 B**，保留在Git是为了检出后可离线加载、固定来源和复现测试；它们不是私人对局日志或官方完整碰撞资产。当前静态地图目录预算为 **5 MiB**，新增更大资产须另写来源、必要性与存储方案供审阅。截图/精简证据另列，运行生成记录不随源码提交。`IMPORT_MANIFEST.json`固定初次导入身份，后续源码变化由commit/修复清单与逐局快照追踪，不覆盖原始导入hash。

十场批次目录位于仓库外的本地数据盘/受限持久存储，见 [归档说明](../../docs/fpslab/ten-match-cycle.md)；不要把整批training/frames拖进Git或参赛ZIP。

来源：五张 JSON 地图来自此前下载的 [AGX FPS Kit](https://agx.cool/docs/schema/kits/agx-fps-kit.zip)，身份见 [data/SOURCES.json](data/SOURCES.json)；`agents/official_v2.py` 是此前保存的官方 v2 原样参考；其余平台实现由 Codex 按需求生成，待小组审阅。
