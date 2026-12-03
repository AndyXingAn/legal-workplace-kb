# 生成脚本说明

`data/*.json` 为已核验案例的结构化数据，`render.py` 用于重新生成 `cases/**/*.md`、`cases/_index.md` 和 `index.json`。

```bash
python3 tools/render.py
```

补充案例时，既可直接按 `templates/case.md` 手写 Markdown 并更新索引，也可在 `tools/data/` 新增 JSON 后重新渲染。渲染会覆盖 `cases/` 下已有的 `lwkb-*.md`，手写修改请同步回 JSON，避免丢失。
