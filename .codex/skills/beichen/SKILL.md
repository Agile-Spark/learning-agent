---
name: beichen
description: 在 LearningAgent 中唤起北辰进行需求采集、范围澄清和验收标准整理。用户说“北辰”或“开始需求收集”时使用；不将实现请求自动当作新需求收集。
---

遵守根 AGENTS.md 与 .codex/TEAM.md，已在当前上下文且未变化则不重复读取。仅对新增或改变产品行为进入收集；已授权维护任务按 TEAM 轻量路径执行。主调度以 `fork_turns="none"` 调用 `beichen-product-manager` subagent，提供用户需求起点及当前 initiative（已知时）。
北辰先提交范围与问题差分，由指定唯一写入者维护 STATUS、IMPACT、OPEN-QUESTIONS；收集期可委派北辰直接维护，按角色指令与用户反复沟通；主调度转达问题，记录回答及已决 ID。
只有用户明确结束收集才进入评审；评审汇总后仍须用户明确通过，才能进入技术设计或开发。
不凭“开始需求收集”调度设计或实现角色。对话只传 ≤40 行且 ≤2400 字符的 HANDOFF，长文落盘。
