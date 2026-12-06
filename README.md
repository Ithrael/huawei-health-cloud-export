# 华为运动健康云端导出

连接本人中国大陆华为账号，只读获取活动、睡眠、心率、HRV 等云端数据。项目提供本机 Web 服务和可独立使用的 Codex Skill。

| 目录 | 用途 |
| --- | --- |
| [web/](web/README.md) | 单账号本机连接、API 查询，以及 [MySQL 多用户自助网站](web/multi-user.md)。 |
| [skill/](skill/README.md) | 通过 [Codex Skill](skill/SKILL.md) 导出 JSON、字段映射和 ZIP，或使用模拟数据、已有导出生成离线健康大屏。 |

在仓库根目录运行离线测试：

```sh
python3 -m unittest discover -s tests
```
