# agent-repo-governance

借鉴 Anthropic 的代码审查实践与 mattpocock/skills，构建个性化仓库治理体系。Claude Code、OpenCode、deepseekharness 和 Codex harness 均支持角色 session；Antigravity app 支持角色 session，需同时满足三个条件：仓库已采用 version 6、machine check 的 Antigravity app 项通过、仓库里没有该 app 自己的指令或配置文件，Antigravity CLI 不受支持；Codex review bot 是独立的 PR review bot。

## 运行

Governance model version 6 已发布，version 7 是草稿。Generator `govern-repository` 仅在 Claude Code 和 OpenCode 中运行。Suites、检查和 CI 的命令见 `docs/agents/build.md`。

### 新机器

新机器第一次 install 之前，按顺序做一次：

1. 装好 Command Line Tools（`xcode-select --install`），它带来 `git` 和 `/usr/bin/python3`；再用 Homebrew 装 `gh`。Account wizard 不安装任何东西，只检查它们在不在。
2. 安装各 harness 并手动登录。
3. 在 habit 自己的终端（Terminal 等）里运行下面这条 account wizard 命令，不要在 Claude Code 里用 `!` 前缀运行，因为两次登录要在终端里回答 gh：

   ```text
   /bin/bash -c 'set -eu; d="$(mktemp -d)"; trap "rm -rf \"\$d\"" EXIT; git clone --quiet --depth 1 https://github.com/Habit130/agent-repo-governance.git "$d/src"; /usr/bin/python3 "$d/src/machine/scripts/machine.py" wizard'
   ```

   它把 agent account Habit098 设为 gh 的默认登录（scopes `repo`、`read:org`、`gist`、`workflow`），让 git 的 GitHub credential 经过 gh，把 git 的全局 commit 身份设为 Habit098 的 noreply 地址；再在 `~/.config/gh-maintainer` 里登录 maintainer account Habit130，并在 `~/.zshrc` 里定义 `ghm`。两次登录都会打开浏览器：第一次在浏览器里以 Habit098 登录，第二次以 Habit130 登录；浏览器已登录别的账户时，先在无痕窗口打开 gh 给的网址。Token 只存在 keychain 里，wizard 从不读取或显示它。某一步做不完时，wizard 停在那一步并用中文说明怎么处理；处理后重跑，已完成的步骤会跳过。Wizard 不会登出任何账户。
4. Wizard 最后一行给出下一步：运行下面的 install ready command。
5. Codex harness 询问时，信任 governed repositories。

### Install

habit 在 generator、machine 配置和配套 skills 积累成一组连贯更新后决定何时安装，不设固定 issue 数量门槛；紧急 bug 或严重影响使用体验时可以提前安装。合并修复、发布 governance model、安装本机组件与 skills、让仓库采用版本是分别决定的步骤，PR merge 不自动触发后三者。安装也不会自动 Upgrade 仓库；普通版本选择只使用已发布的 model，即使复制的 generator 中带有 draft。

决定安装时，habit 在 Claude Code 里用 `!` 前缀运行这条 ready command。它每次都相同：重新 clone `origin` 默认分支的最新 commit 到临时目录，从那里 install 到本机，不用本地 checkout。

```text
/bin/bash -c 'set -eu; d="$(mktemp -d)"; trap "rm -rf \"\$d\"" EXIT; git clone --quiet --filter=blob:none https://github.com/Habit130/agent-repo-governance.git "$d/src"; /usr/bin/python3 "$d/src/machine/scripts/machine.py" install --source "$d/src" --home "$HOME"'
```

Install 之后，machine check 和 governed-repository list 可单独运行。两者都不改动 skills、规则、链接或 installed state；只有它们调用的 Codex 和交互式登录 shell 可能按各自习惯写自己的文件：

```text
/usr/bin/python3 ~/.agents/governance/machine/scripts/machine.py check
/usr/bin/python3 ~/.agents/governance/machine/scripts/machine.py list
```

Install 会把 Antigravity 的受管 hook 登记到当前系统账户的全局配置。安装时请留出独占窗口，关闭 hook 配置编辑器。Machine check 检查登记、脚本和 Python；桌面 app 是否加载该版本，需另外观察。

如果 Antigravity 连普通命令也被 hook 拦住，habit 在 **Antigravity 之外的终端** 运行以下命令，解除受管组，保留其他组。恢复后在 app 中重试普通命令。下次 install 会重新登记。

```sh
/usr/bin/python3 ~/.agents/governance/machine/scripts/machine.py recover-antigravity
```

安装中断、Python 不可用或配置有冲突时，见[手动恢复与验证边界](docs/build/machine.md#antigravity-desktop-hook)。

Install 只写 machine skills，从不写 personal skill，也不经 personal skill 里的链接写入。Machine check 里，machine skill 缺少 Codex user-only key、在 Codex skill list 里被省略或描述被截短时算失败；personal skill 出现同样的问题只报告（`说明`），不算失败。

### 第一次 Initialize

Install 带来已发布的 version 6 后，一个 repository 的第一次 Initialize 这样走。

1. 在这个 repository 的 checkout 目录里启动 Claude Code 或 OpenCode，不带参数调用 generator：Claude Code 里是 `/govern-repository`，OpenCode 里是 `@govern-repository`。Codex harness、deepseekharness 和 Antigravity app 不能运行它。
2. Generator 给出 checklist，其中列出支持的 review bot。habit 按指引邀请 agent account 成为 collaborator，agent 随后接受邀请。
3. Generator 发来一次中文确认，列出 sensitive paths、required checks、owner script 要替换的 rulesets 和要创建的 labels。habit 一次确认，包括启用哪些 review bot 以及顺序，并按 checklist 连接已选的 bot。Private repository 还要 habit 确认已了解两项限制。GitHub 在那里不检测或阻止 credential，Actions 分钟数有限。
4. 按 Builder 的指引走完 high 的 review。按确认的顺序请求一个 review bot，当前 bot 不可用时按 Builder 的指引处理。按原样粘贴 Builder 的启动指令，启动一位 model vendor 与所有推送过提交的 Builder session 都不同的 Reviewer。读 high-risk report，运行 pinned merge 命令。原 Builder 仍在等待时，无需回复。等待不受支持、中断或 GitHub 证据不足而停止时，habit 可在原 Builder 对话说“继续”。
5. 合并后的 product smoke 通过后，用 `!` 前缀运行 Builder 交给 habit 的 owner script 命令。从这时起只有 habit 能 merge。

从 version 7 起，如果仓库没有可运行的产品，且 Initialize 也没有新增产品，generator 会在确认清单中列出依据。合并后，Builder 在实际的 squash commit 上复查。product smoke 通过，或复查确认仍然不适用，Builder 才交给 habit 运行 owner script 的命令。

GitHub:https://github.com/habit130/agent-repo-governance

### Review bot 设置

启用 Copilot code review 时，habit 自己保持两点，version 7 的固定文档不再提醒，脚本也不检查：

- 仓库里让 Copilot review 计入 required approvals 的设置保持关闭。
- Copilot 每月的 AI credits 与 habit 的其他 Copilot 用量共享。

## 项目状态

本仓库已完成 Initialize，目前采用 version 6（#350）。治理工具和 machine skills 的安装流程已交付。后续修复与改进仍按独立 ticket 推进；其他仓库的治理落地分别交付。

## Agent instructions

Agents and contributors start from `AGENTS.md`; verified commands are in `docs/agents/build.md`.
