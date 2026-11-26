# 知跃 AI｜测试与评测

## 离线业务回归测试

在项目根目录执行（需安装 pytest）：

```bash
python -m pip install pytest
python -m pytest -q tests/test_mvp.py
```

测试使用独立临时数据库和模拟模型返回，不调用真实模型、不消耗 API 额度，不代表 AI 语义质量。

## 真实 AI 综合评测

`run_eval.py` 为 30 项、6 大维度的最新版评测脚本，包含自动断言和人工复核；采用独立数据库。原 `evaluate_zhiyue_fixed.py` 仅改为统一名称，并修正输出目录和模型配置读取方式。

在项目根目录、已明确配置 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_MODEL` 后运行：

```bash
python tests/run_eval.py
```

真实模型调用可能产生 API 费用，运行前需要确认。原始报告默认保存至 `tests/evaluation_reports/<运行时间>/`，该目录仅在本地保留，不提交仓库。

离线复核已有报告（不会调用模型）：

```bash
python tests/run_eval.py --review tests/evaluation_reports/report.json
```

注意：该命令会更新指定 JSON 与对应 CSV；如需保留原始报告不变，直接在现有 Excel 中记录人工复核即可。

## 历史验证口径

2026-11-25 第二轮评测：17 PASS、13 REVIEW、0 FAIL、0 BLOCKED、0 NOT_RUN。13 项 AI 辅助评审建议通过，仍需人工确认，不宣称已完成 100% 综合通过率。

5 个独立路径场景、固定课程辅导和固定答卷的多个维度评估构成 30 项；并非 30 次独立模型调用。测验动态出题的接口与业务逻辑由离线测试和产品实际演示另行验证。
