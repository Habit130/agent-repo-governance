urgency: urgent
must-act: yes

v7 修复了两类会影响合并判断的问题。v6 可能把允许绕过的保护规则报成合格，也可能把不适用于该 PR 的 review waiver 算作已完成。按 urgent 版本的采用规则，各仓库须在下一次交付前 Upgrade。

## habit 何时安装和采用

1. 本说明合入默认分支即发布并冻结 v7，同时建立 v8 草稿。等发布的 squash commit 通过 Linux 和 macOS push CI 后，按 README 运行 install，确认已安装版本为 7。普通版本选择、render 和 compare 默认使用 v7。v8 随安装复制，只有单次显式允许草稿才可用于 render 或 compare。
2. Install 带来支持 Antigravity 桌面对话的 PR 等待技能，以及受管的命令检查 hook。它检查受支持的字面命令和交互输入，匹配到受限的 maintainer 命令或 Actions secret 写入命令时拒绝，普通操作交给当前 preset。Machine check 核对登记、恢复记录、脚本和系统 Python。若普通命令被拦，habit 可在 app 外按 README 解除受管组，保留其他组。已安装版本是否被桌面实际加载和执行，仍待 issue #390 观察。见 PR #411、PR #425。
3. 既有仓库各自发起 Upgrade，合并后才按下文执行。新仓库 Initialize 直接采用 v7。本工具仓库在本次发布时采用 v6，其 v6 到 v7 的 Upgrade 单独交付并按 v6 审查。

## 仓库采用 v7 后

**合并审计。** 保护审计读取生效的 Gate 和 Merge 规则集，核对 agent 的绕过权限及可见的 bypass 成员。GitHub 隐藏成员名单时，报告说明须由 owner script 核对的部分。Merge watch 按合并前仓库采用的版本、风险级别及 security review 的适用性判断 waiver。Initialize 的合并前提交经核实没有 record 时，改读该 squash commit 新增的 record。无法可靠读取已有的开放 miss record 时，它报告审计不完整，并停止为该事件开新记录，以免重复。Gate、owner script 和交接复核共用 gate 身份定义，交接仍会被同名 commit status 挡住。审计读不到规则或返回值不完整时，先核对读取权限并重试。只有确认配置偏离目标时才按对应提示修复。保护审计中的跨仓库引用已注明来源。见 spec #362、PR #373、PR #412、PR #424。

**这次 Initialize 发现并修正的三项问题（issue #427）。** 评论的创建或编辑、review 提交、check 完成和 Reviewer 状态若与合并同一时刻，单凭时间戳无法排序。Merge watch 仍记录可独立证实的缺项。某个必要结论依赖同一时刻的证据时，报告 `INCOMPLETE`。同秒的无关评论若能核实未编辑，或前后两条 Reviewer 状态都能得出相同结论，仍可判断。合并后才创建的证据不计入；合并后编辑的旧评论，原文仍可能无法还原。

Gate 现在用受信任 workflow 自身的 job 报告 required check，并把判定的风险级别写入 job 日志。job 的只读权限足以完成判断。旧事件遇到已改变的 PR head 或目标分支时失败。每个成功的 job 留下可核验的摘要，绑定本次 run、attempt、PR、head、正文和实际采用的策略。

每个普通 PR 交出合并命令前都运行交接复核。复核将 GitHub 的 required check 与最新相关 run 的原生 job 对应起来，核对该次输入摘要。替代 run 未完成、判定过期或证据不可读时，暂停交接。Initialize 从下一笔 PR 起执行这项检查。

严格保证 gate 发布结论时仍使用最新策略的设计仍在 issue #314。保留 issue #296 的 Upgrade 过渡复核和 ticket #334 的合并交接复核。跨越 Upgrade 或 gate 策略变更而保持打开的 PR，交接前仍须用当前默认分支策略判断，并在给出 pinned merge 命令前再次确认。

**Product smoke。** High 交付若原仓库没有可运行产品、改动也没有引入产品，ticket 写明依据，Reviewer 核对 PR head，Builder 在实际 squash commit 再检查。仍无可运行产品时，记录“不适用”后才可交出 owner script。若复查时发现已有产品，先等该提交的产品 CI 通过。没有产品 CI 时，Builder 提出本地 smoke，经 habit 确认后在该提交上执行。合并前已知有产品且没有产品 CI 的 high ticket 须预先选好本地 smoke，Builder 在 squash commit 上执行该项检查。第一个引入产品的 PR 写下运行或检查命令。Initialize 按将生成的版本，Upgrade 和 Repair 按仓库已采用的版本。见 PR #395。

**引用 issue 和 PR。** 首次提到编号时写明类型，终端另用几个字说明事项。引用其他仓库时每次都注明仓库。遇到裸编号先确定仓库，再用一次类型查询判断是 issue 还是 PR。Commit 和 PR 标题末尾不附 ticket 编号。关闭 issue 的行、启动指令等精确格式保留。见 PR #380。

**Antigravity app。** 新对话首条消息已验证可先输入斜杠，再一次粘贴包含 skill 和角色的启动块。habit 批准 whole-spec delivery 时，Builder 在独立 worktree 中分派 ticket，串行处理共享资源，只推送一个整合分支。已观察到本地 worktree 的分工、整合和清理；桌面推送与开 PR 时的审批提示，待 issue #321 在普通交付中记录。等 PR 的 Builder 或 Reviewer 调用已安装的等待技能；技能缺失时停止并说明在等什么。Generator 仍只在 Claude Code 和 OpenCode 运行。见 PR #402、PR #404、PR #417。

## 原有章节去哪里读

| 旧位置和事项 | v7 的位置 |
| --- | --- |
| Builder → Escalations → The ticket must change | 改已发布 ticket 的共用规则在 Issue tracker → Changing a published ticket；Builder 的 Escalations 保留升级入口 |
| Builder → Results-comment tickets | 声明方式、交付范围和完成条件在 Issue tracker → Results-comment delivery |
| Builder → After merge、Issue tracker → Tickets 和 Sub-issues and blocking | 判断 ticket 完成和依赖解除的规则在 Issue tracker → Completion and blockers |
| Builder → Whole-spec delivery 和 Closing a spec | 整份 spec 的范围、PR 关闭行和最后一个 ticket 的处理在 Issue tracker → Closing a spec |
| Review → Evidence comment | Builder → Evidence comment |
| Planner → Running retro | Planner → Misses 保留调用入口，共用准则和 miss 步骤在 Class retro → Running retro |
| Class retro 开头的编号步骤 | Class retro → Class retro steps |
| Planner → Specs 的标签规则 | Triage labels → State roles。Planner → Specs 仍决定派发单位 |
| Builder → Steps、After merge | 两个同名入口排在开头；After merge 的完整步骤和 Product smoke 最终移至独立文件 `after-merge.md` |
| Builder 的六类特例 | 在上述入口之后按顺序读 A direct request、Results-comment tickets、Whole-spec delivery、Takeover、Pure reverts、Outside PRs，同名标题保留 |
| Builder 的交接、等待、升级和 secrets | 特例和 Evidence comment 后依次为 The Reviewer handoff、Syncing and waiting、Escalations、Actions secrets |
| Review → Merge summary 下的 Checks first、On the PR、In the terminal、The merge handoff | 四节同名移至 `merge-summary.md`，撰写者在写 Merge summary 时读 |
| Review → Review bots、The Codex review bot 和 Copilot code review | 三节移至 `review-bots.md`，选择、请求或核对 bot 时读 |

迁移清单见 [PR #398 的章节对照](https://github.com/Habit130/agent-repo-governance/pull/398#issuecomment-7340966737) 和 [PR #399 的四节对照](https://github.com/Habit130/agent-repo-governance/pull/399#issuecomment-7343005474)。随后 spec #405 压缩了公共入口、各角色和主题的文字。Harness 说明集中在入口表中；角色按步骤读取。测试给公共入口、三个角色的启动阅读量和固定 Markdown 总量设了上限。Merge watch 按各 base 版本的清单判断是否需要 companion Reviewer，v7 清单包含三个新增主题。见 PR #412、PR #413、PR #416。Copilot 的 required approvals 设置和共享用量说明移至本工具的 README，供 habit 配置时查阅。

Spec #381 另有三项有意改变的规则：

- 规划、等待观察和搁置的事项只保留类别标签；搁置时注明恢复条件。拆分后的 spec 移除 ready-for-agent，只保留类别标签，分别派发它的 ticket。获批整份交付时，由 spec 保留 ready-for-agent，其 ticket 不加。其他已 triage 事项各有一个类别和一个状态。
- 途中请求和最终交接写明发送方与接收方。普通交谈自由表达。
- Claude Code 无手动 skill 时，启动指令可作终端参数或首条消息。有手动 skill 时，只验证了新会话首条消息输入前缀后整块粘贴。

## 离线预期和验证范围

- PR #373 更新了 v7 及后续版本的预期。Low 的 bot-1 即使有 habit 对该 head 的 waiver，声明后也计为缺失。各 tier 对没有资格豁免的 review 种类都记录该项缺失。High 声明 security 已豁免但适用性缺失或未知时，同时记录 security 和 merge-summary 缺失。源码检查预期在事件分派前统一读取一次开放 miss record。新增的 waiver fixture 对应 miss record #361。
- PR #395 将“无可运行产品”的合格 high 交付从被阻塞改为可记录“不适用”。PR #399 和 PR #412 的 companion 测试按 base 区分新增固定文件，旧版清单保留。规则位置、按需阅读和大小检查跟随新草稿。开放 miss record 读取失败的回归测试同时覆盖 v7 和后续草稿。历史 fixture 路径均保留。
- Issue #427 新增同秒证据的回归 fixture。后续草稿沿用这一预期。Gate 的托管检查改为预期原生 job；原先验证手动发布的同名 check 的预期保留在旧版。
- 本次切版把默认选版、隔离安装和发布演练的预期推进到已发布 v7、草稿 v8。Release check 逐文件比对最终 v7 与 v8 的内容和 Git mode，仅允许省略根发布说明和递增 manifest 的版本号。
- Model scenarios 因额度成本未运行，最终 head 的模型行为未经验证。公开 sandbox 的真实 Initialize 检查候选版本，本工具仓库另行 Upgrade 验证采用流程。Repair 和 OpenCode 在发布前没有行为检查。
