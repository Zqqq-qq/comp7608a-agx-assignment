# 本批归档证据

入口：[最新十场说明](../../ZQQ-FPS-BATCH-20261117.md)。manifest.json 为小型文件与版本索引，不包含原始观察、metadata.seed、凭据或他人私人日志。原件取回条件和缺口见正文。

复算：取回受限原件目录（含 public-validation.json、selected.json）与 PR #25 固定版本解析器后，执行：

```sh
python3 experiments/evidence/ZQQ-FPS-BATCH-20261117/validate_archive.py --archive /path/to/archive --validator-file /path/to/pr25/tools/fpslab/fpslab/training.py
```

脚本重新解析所有已取得训练文件并更新本机 manifest/校验摘要，缺文件保持 null；不联网或训练，不覆盖原始导出。公开完整性结果是本次全量 gzip/JSON 解码的记录，不是物理引擎对拍；原始下载与公开校验明细在受限原件目录。export-receipts.json 保存此次结束时补录的 UI 最终回执，四份训练日志仍待平台恢复后补齐。
