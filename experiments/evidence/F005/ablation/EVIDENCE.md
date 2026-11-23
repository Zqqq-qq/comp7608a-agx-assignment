# 实验材料范围

- 所有80场胜负、比分、故障与战斗统计都在 matches.csv / matches-detailed.csv；完整分组和配对统计见 summary.json。初次五图检查和53项测试另见 ../initial-checks。
- plan.json 固定四组参数、种子及 V3.1/FPSLab 身份；四组参赛代码和最小ZIP在 sources/，未改变个人默认 agent。
- experiment.py 是本次实际执行的测量脚本原件，原版使用同目录 lab/ 与 runs/。reproduce.py 在新输出目录准备运行副本，避免覆盖历史结果。
- 按仓库大文件规范，不把约39 MiB逐场原始事件/重复引擎快照、完整FPSLab工具包、虚拟环境或私有训练数据装进 Git。
- 原始实验完整保留在 Jun040504 本机：`/Users/gujuanwei/Desktop/comp7608a-agx-assignment/local-fps/jun040504/experiments/JUN-LOCAL-002`；本机原件完整性清单见 local-raw-inventory.csv。
- 当前没有异机远程备份或组员可直接下载的大日志链接；需要原件时由 Jun040504 提供。此缺口不写成已共享/已备份。
- 本机运行时快照与 FPSLab PR25 固定提交匹配；源码未随本分支重复上传。不是AGX成绩，未训练或操作线上版本。
