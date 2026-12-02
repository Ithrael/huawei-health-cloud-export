# 华为运动健康云端导出

连接本人中国大陆华为账号，只读获取活动、睡眠、心率、HRV 等云端数据。项目提供本机 Web 服务和可独立使用的 Codex Skill。

| 目录 | 用途 |
| --- | --- |
| [web/](web/README.md) | 在本机完成华为登录，持续续期健康接口会话，并用 API Key 查询绑定手机号的数据。 |
| [skill/](skill/README.md) | 通过 [Codex Skill](skill/SKILL.md) 导出 JSON、字段映射和 ZIP，或使用模拟数据、已有导出生成离线健康大屏。 |

在仓库根目录运行离线测试：

```sh
python3 -m unittest discover -s tests
```
