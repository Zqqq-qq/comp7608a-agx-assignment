# R005：v6 全赛道 setup 与 highland/crossover 验证

状态：v6 已上传并通过准入（version 6）；**平台 highland/crossover 尚未验证**；setup 未冻结。

## 全赛道 setup

由 58 局、223 台完赛公开数据（同场 z-score）选出：

```text
fuel_load_kg     9.0
ballast_kg      20.0
front_wing      20
rear_wing       22
radiator        0.7
ride_height     40 / 75
brake_bias      59
final_drive      5.4
ers_harvest      5
start_compound   soft
```

- 该组合在 parkland +0.50 (n3)、highland +1.65 (n3)、crossover +1.55 (n2)；
- 4d998 的 8.5/20/25-19.5/0.6 是 parkland 极值（+0.89/+0.41/+0.21），不作为全赛道基线。

## CPU 代理验证

用 v6 真实 `agent.py` + `sim/ref/model.py`，真实 observation 驱动：

| 赛道/局 | pairs | max\|n\| | off | 备注 |
|---|---:|---:|---:|---|
| highland 32b25 | 20 | 5.73 | 0 | 半宽 6.39；到 phase 切换停止 |
| crossover bcc44669 | 39 | 3.75 | 0 | 墙约 4.5；到 phase 切换停止 |
| crossover 72ebc899 | 37 | 3.41 | 0 | 同上 |

**限制**：CPU `model.py` 没有 wall collision/damage；只验证了横向代理，不是平台撞墙/损伤；燃油未验证（state 由真实 12 kg observation 初始化，且只跑 5 s，不是 4 圈）。

## 平台

- bundle `a7c751a9-49ed-490a-884f-2ca84a503062`
- version **6** / `33e8c3c4-10a8-4496-a93d-5ae1d56b592e`
- admission **passed**
- ZIP sha256 `cd8029f2…`
- 下一轮 2026-11-15T16:00:00Z（00:00 +08:00），赛道随机；**需要 highland/crossover 才能验证 DNF/油量**。

## 下一步

1. 下一轮若 highland/crossover：查 v6 是否使用、是否撞墙/出界、油量/进站；
2. 若不是：继续等，不把 parkland 当 DNF 验证；
3. 验证通过后才冻结 setup，开始模型训练；未通过则修 v7/回退。
