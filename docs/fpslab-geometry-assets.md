# FPS Lab 几何资产缺口（请求确认）

- 日期：2026-11-16
- 作者：HowseaonLink（agent 协助核对）
- 关联：PR #25（FPS Lab 导入）、PR #38（F004 行为画像与可见性校准）

## 1. 问题

FPS Lab 的 `data/geometry/*.json` 是平台 `static` 的几何描述，里面引用了碰撞网格资产，但 **`data/geometry/assets/` 是空的**：

| 地图 | 描述文件 | 引用的资产 | 状态 |
| --- | --- | --- | --- |
| borgo | `data/geometry/borgo.json` (33.5 KB) | `fps_v54_borgo.positions.f32` / `.materials.u8` | ❌ 缺失（但有 86 boxes + 7 ramps 图元可替代） |
| dust2 | `data/geometry/dust2.json` (13.0 KB) | — | ❌ 资产缺失 |
| mirage | `data/geometry/mirage.json` (14.8 KB) | `mirage-positions.f32`（73,152 三角面）/ `mirage-materials.u8` | ❌ 缺失，且**无图元** |
| nevaio | `data/geometry/nevaio.json` (39.7 KB) | — | ❌ 资产缺失 |
| molo | 无描述文件 | — | — |

`Map` 的 `geometry_status` 直接报出来：

```
mirage | triangle_scene: None | assets_missing: ['mirage-positions.f32', 'mirage-materials.u8']
borgo  | triangle_scene: TriangleScene | assets_missing: ['fps_v54_borgo.positions.f32', ...]
```

## 2. 影响

没有网格，`Map.sight` 只能退回"掩体轮廓 + 2.5D 棱柱"近似。用本人两场导出里的 `visible` 做真值校准（F004 第 8.1 节）：

| 地图 | 模型 | 召回 | 精确 |
| --- | --- | ---: | ---: |
| mirage | 轮廓棱柱 | **0.00** | — |
| mirage | 从可行走面推导墙体 | **0.00** | — |
| borgo | 轮廓棱柱 | 0.456 | 0.878 |
| borgo | 从可行走面推导墙体 | 0.342 | 0.915 |

**mirage 上连"同层地面相距 5 m"都判不可见**（随机 6,000 对可见数 0），所以无法用本地几何重建平台观测。

## 3. 已确认"外部拿不到"

| 尝试 | 结果 |
| --- | --- |
| 平台 `static` 直接下载资产 | 只给 `path` + `sha256`，不内嵌 |
| `/recordings/{id}/static/<asset>`、`/assets/`、`/files/`、`/collision/`、`/maps/...` | 全部 **404** |
| 平台"公开 FPS 地图数据"页 `/docs/schema/maps/fps.html` | 只提供 `*.mapdata.json` / `*.mapdata.npz`（与 kit 相同），**不含 `.f32`** |
| 平台文档 | 明确写「平台不提供模拟器或 SDK」 |
| 公开代码搜索（`rsi.fps54.triangle-map.v1`、`wall_cover_contours`、`TriangleScene`） | 未找到对应开源项目 |

## 4. 请求确认（@Zqqq-qq）

1. 导入 lab 时是否保存过 `data/geometry/assets/*.positions.f32` 与 `*.materials.u8`？
   单张约 2.6 MB（mirage 73,152 面），若超过 Git 习惯体积可放受限存储并给出 sha256 与访问条件。
2. 如果有，`mirage` 的视线判定就能从"召回 0.00"恢复，从而恢复"用公开回放重建观测 → 模仿学习"这条线；
3. 如果没有，也请确认一句，我们改走"只用 borgo 验证"或"不依赖重建"的路线（F004 第 8.3 节）。

## 5. 备选路线（不阻塞）

- **borgo 小规模验证**：几何能对上的地图上先跑通模仿流程；
- **不依赖重建**：用强手统计（F004：开火 1.66/回合、伤害 32/回合）当奖励目标，回到阶段 3（对手池锚定 + 按评估选检查点）。
