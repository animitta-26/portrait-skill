# Portrait — 用户画像

Portrait 是一个 Claude Code skill，通过跨会话累积观察形成对用户的长期认识。它不是记忆系统——不用于记住偏好以便更好服务；它是一面镜子——记录思维模式、行为习惯、认知倾向的演变轨迹。

你说 **"为我画像"**，它回顾对话、提取模式、去重写入；你说 **"画像报告"**，它分析新出现的、活跃的、沉寂的、矛盾的模式变化。观察按频率标记追踪（首次 → 第N次 → 持续 → 消退），让模式的生灭有据可查。

设计上，机械决策归 Python 脚本，语义判断归 AI——确定性操作可编程，开放性判断留给人工。支持增量提取、乐观锁并发控制、交叉引用溯源、归档保护。

**中文 skill。** Skill instructions, observation categories, and output are all in Chinese.

## 三条规则

| 触发 | 行为 |
|------|------|
| 新会话启动 | 自动读取已有画像 |
| 用户说"为我画像" | 回顾对话 → 提取观察 → 去重 → 写入 |
| 用户说"画像报告" | 生成演变报告（新增/活跃/沉寂/矛盾模式） |

## 安装

**前置条件：** [Claude Code](https://claude.ai/code) CLI + Python 3.6+

**Unix/macOS：**
```bash
cp -r portrait/ ~/.claude/skills/portrait/
```

**Windows（PowerShell）：**
```powershell
xcopy /E /I portrait\ "%USERPROFILE%\.claude\skills\portrait\"
```

重启 Claude Code 即可。新会话中自动加载。

## 使用

- 日常无需操作，Claude 自动读取已有画像
- 说 **"为我画像"** 写入新观察
- 说 **"画像报告"** 生成演变报告
- 说 **"不要记录"** 跳过本次写入

## 设计

**脚本处理机械决策，AI 处理语义判断。** `extract_session.py` 负责模式判定、归档触发、状态追踪。Claude 仅处理需要语义理解的操作——观察提取、去重判断、总览重写。去重要求找出语义最相似的 3 条已有条目并逐条说明差异，≥2/3 才写入。

## 文件结构

```
portrait/
├── SKILL.md              # skill 指令（Claude 读取）
├── extract_session.py    # 会话提取与状态管理
├── portrait.md           # 画像数据
├── archive.md            # 历史归档
├── .portrait_state.json  # 增量状态
└── reports/              # 演变报告存档
```

## 限制

- 仅支持 Claude Code（依赖 `.jsonl` 会话格式），不支持 API / Web 端
- 多会话并发可能导致 `.portrait_state.json` 覆盖
- 受众窄：面向大量使用 Claude Code 且有自我观察需求的中文用户

## 发布动机

这是一个个人工具。发布到 GitHub 主要作为 **stateful skill 的参考实现**——展示跨会话状态管理、脚本/AI 分工、去重审计等模式。目前 skill 生态中绝大多数是无状态的技术/参考型 skill，Portrait 是一个有持久化后端的案例。

## License

MIT
