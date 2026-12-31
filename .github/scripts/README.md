# Computer science directory · 计算机科学目录

[Sync public projects](https://github.com/Myles-CS-Research/.github/actions/workflows/projects.yml) runs on pushes to this directory and either profile, on request, and on an hourly schedule at minute 17. GitHub may delay scheduled runs. Use **Run workflow** on `main` to check a release immediately.

- Publish a nonempty, public repository in this organization. Forks, disabled repositories and the profile itself are excluded. New projects are ordered by creation date within each area.
- Use a short heading in `README.md` and optionally `README.zh.md`. Link one paper and one Lean entry point with repository-relative paths. Each button appears only after its target can be verified. The Lean link identifies a file and does not assert proof coverage.
- An explicit topic such as `area-algorithms` takes precedence. `algorithms` also works. Otherwise titles, repository names, topics and descriptions supply evidence. See [the list of areas](areas.py).
- Each occupied area appears immediately. Above three entries the first two remain visible. Uncertain subjects remain visible under independent studies. Five matching projects with a corroborated compound topic can form a new section.
- Keep the markers in both profiles. Only the content inside the automatic block, generated section illustrations and the [28-day inventory](../project-inventory.json) are written by the workflow. No personal token or private data source is needed.

在本组织发布有内容的公开仓库即可。算法类可用 `area-algorithms` 或 `algorithms`。中英文标题分别取自项目说明，论文和 Lean 入口建议各保留一条明确的相对链接。每小时第 17 分钟计划同步，实际时间可能延后。需要立即检查时，在上方工作流页面选择 **Run workflow**。缺少插图时仍显示文字标题和项目入口。

Run the offline checks from the repository root with `python3 -B -m unittest discover -s .github/scripts -p 'test_*.py'`.
