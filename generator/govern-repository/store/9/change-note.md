urgency: when convenient
must-act: yes

v9 让 review bot 变为可选、独立 Reviewer 从 medium 起必备，统一五种 harness 的 PR 等待方式，并收紧 owner script 读取 gate script 的方式。v9 没有必须赶在下一次交付前修复的问题，各仓库可在方便时 Upgrade。采用 v9 需要 habit 安装，并为每个仓库发起 Upgrade，所以 must-act 为 yes。

## habit 何时安装和采用

1. 本说明合入默认分支即发布并冻结 v9，同时建立 v10 草稿。等发布的 squash commit 通过 Linux 和 macOS push CI 后，按 README 运行 install，确认已安装版本为 9。普通版本选择、render 和 compare 默认使用 v9。v10 随安装复制，只有单次显式允许草稿才可用于 render 或 compare。
2. Install 后，下文“安装即生效”一节的改动立即生效，与仓库采用哪个版本无关。
3. 既有仓库各自发起 Upgrade，合并后才按“仓库采用 v9 后”一节执行。新仓库 Initialize 直接采用 v9。本工具仓库在本次发布时仍采用 v8，其 v8 到 v9 的 Upgrade 单独交付并按 v8 审查。

## 安装即生效，无需 Upgrade

**统一的 PR 等待。** 见 PR #493、PR #501（ticket #499）和 PR #505（ticket #502）。

- `wait-on-pr` 使用统一的 50 分钟墙钟期限和有上限的递增退避（15 秒起，最多 300 秒）。一次等待不会反复续期，到期时报告仍在等待什么并停止。
- Builder 等 Reviewer、Reviewer 等 Builder 时可以用 `--direction review` 或 `--direction builder` 只等对方那一侧的交接信号，不会被自己这一侧的写入唤醒。
- Claude Code、deepseekharness Desktop 和 OpenCode 现在都有对应的 driver，连同原有的 Codex Desktop Local 和 Antigravity app，五种 harness 使用同一份等待逻辑。Codex 的 30 分钟和 Copilot 的 15 分钟 bot 等待上限不变。

**Generator 的 Initialize 说明。** 见 PR #476 和 PR #495。

- Generator 报告每个 PR job 检查的是合并提交、PR head 还是无法确定，Builder 据此写清 CI 到底覆盖了哪些命令，不再把问题留给 Initialize 时猜测。
- Initialize 的回滚清单要求先记下 owner script 将要替换的全部内容：三条规则集及其 bypass 名单、其他规则集和经典分支保护、各项仓库设置，以及仅公开仓库才有的 secret scanning、push protection 和 event policy。回滚时先停用 Gate，再按这份记录恢复。
- 从 v9 起，supported review bots 是可选的附加项。Initialize 默认提出空的 enabled list，habit 可以确认其中任意子集并排序；一个 bot 都不启用也是合法的确认值，不需要为它连接任何 bot。

**本工具仓库的发布流程。** 见 PR #477 和 PR #495。下一次切版直接使用这些流程，不需要任何仓库 Upgrade。

- 切版先在本仓库完成审查（CI、核心命令、本仓库采用 v8 期间要求的 `bot-1` 完成或 habit 的同 head waiver，且 Reviewer 无未答 Important），审查通过后才重置和运行公开 sandbox，问题在 sandbox 运行前解决。
- `live.py reuse` 给出裁决：后续 push 若只改了不影响 sandbox 结果的文件，之前通过的端到端运行和 live check 可以继续沿用；裁决为不可沿用时才重跑，端到端运行先重新 reset。
- 本仓库采用 v9 后的切版不再要求任何 bot：reset 不描述 bot 槽，end-to-end 不请求 bot，prepare 以空的 enabled list 渲染 v9。

## 仓库采用 v9 后

**Review bot 可选，Reviewer 从 medium 起必备。** 见 PR #494。

- 强制的 `bot-1` 槽、为填补该槽的 Reviewer 替代规则、Copilot 陪审规则和 `bot-1` waiver 退役。此后没有任何 tier 要求 bot；请求 bot 审查时仍按 enabled list 的顺序进行，排在前面的 bot 不可用时尝试下一个。可选 bot 若在 head 上运行，其 Important 发现仍然有效并记录为一次可选审查。拒绝可选 bot 的 Important 时，low 只升到 medium 并引入独立 Reviewer，medium 和 high 由该 tier 的 Reviewer 裁决，不再升 tier。
- medium 起必须有独立 Reviewer：medium 允许与 Builder 相同厂商的模型，high 必须使用不同厂商。`reviewer` waiver 扩展到 medium 和 high。Nit 在任何 tier 都只是建议，不再阻塞合并或拖住 Merge summary。
- v9 的 Merge watch 按合并时 base 的版本审计：v9 及以后的仓库走无 bot 必备的审查阶梯，summary 声明 `self-verification` 和 `reviewer`（high 另记安全审查适用性），可选 bot 未运行时不声明 `bot-1`，运行了才按完成或兜底声明。v4 到 v8 的历史审计规则保持不变。无 bot 运行的 probe（`merge-watch-v9-high`、`merge-watch-v9-medium`、`merge-watch-v9-miss`，enabled list 为空）是本工具仓库切版时在公开 sandbox 运行的检查工具，覆盖三条路径，不随 Upgrade 分发。

**统一的 PR 等待路由和有界的自动唤醒。** 见 PR #496、PR #501 和 PR #505。采用 v9 后，Claude Code、OpenCode、deepseekharness Desktop、Codex Desktop Local 和 Antigravity app 的 Builder 与 Reviewer 都通过已安装的 `wait-on-pr` 等待，不再按 harness 分别处理。

- Builder 与 Reviewer 的相互自动唤醒以 3 轮为上限：Builder 在交出 Reviewer 或答完一轮后，最后更新 evidence comment 并 arm `--direction review` 的等待；Reviewer 在一轮以未答 Important 结束且未达上限时，在发送 Comment review 和 `Reviewer` status 后 arm `--direction builder` 的等待；达到上限则升级给 habit，不再自动唤醒。
- Reviewer 在 Important 未决时保留 detached worktree，唤醒后刷新到 PR head 并从第一步重新审查；Merge summary 和交接完成后才删除该 worktree。
- 审查已 clear 时，Builder 不为 Nit 单独 push，因为 pinned merge 命令绑定已审查的 head；确需修复时按新 head 走新一轮。
- harness 行记录了已验证的观察：deepseekharness 的 `/name` 一次粘贴可用、子会话嵌套深度上限为 2；OpenCode 的 `@name` 一次粘贴可用（有文档和 habit 的实际观察）、只支持一级子 agent。等待方式本身只在统一段落里写一次。

**Initialize 审查收紧到变量输出。** 见 PR #475。exact comparison 无差异时，审查只判断 confirmed values、仓库自有内容、未改动的产品文件、Verification 证据和 revert 说明，不再对已证明相同的固定内容阻塞；固定内容问题改为开或链接本工具仓库的 `needs-triage` issue 并以 “Not fixing” 回答。comparison 缺失或有差异时仍按原规则审查，能立即利用的高危安全缺陷和会让 Initialize 硬失败的问题仍是 Important。

**不再出现裸的外仓库 issue 编号。** 见 PR #475（issue #463）。v9 及以后渲染的模板引用本工具仓库的 spec 时写成带仓库名的完整形式，例如 `Habit130/agent-repo-governance#41`，避免在被治理仓库里被解析成该仓库自己的 issue 编号。Start instruction 示例中的编号不变。

**Owner script 只从已核对的源码字节加载 gate script。** 见 PR #473 和 PR #485。核对通过后，owner script 直接编译它刚读到的 gate.py 源码，不再经过可能命中 `__pycache__` 字节码缓存的路径加载；工作树不一致、copy 不是默认分支 head 或身份不对时在加载前就拒绝，gate.py 不会被执行。报告和写入行为不变。

**无法读取的 workflow 不引用原文。** 见 PR #482。检查无法解析的 workflow 时只用固定措辞说明原因，不再把原行或重复的 key 写进诊断输出。这项 generator 行为随 install 更新即生效：此后任何会话运行新版 generator 做 Initialize 或 Upgrade，inspect 输出都不再引用无法解析的 workflow 原文。

## 离线预期和验证范围

- PR #493 统一等待引擎并加入 Claude Code driver，PR #501 和 PR #505 再加入 deepseekharness Desktop 和 OpenCode 的 driver，之后离线 replay 覆盖五种 harness 的身份互斥、各自的 slot、方向性唤醒和 50 分钟墙钟期限。PR #501 和 PR #505 分别为 deepseekharness 和 OpenCode 新增 driver 测试：arm、stop、notice 生命周期，不合规的 session token 被拒且不打印原文。
- PR #494 更新 Merge watch 的状态、声明和 historical policy 测试，并新增 v9 的 waiver 资格 fixture；v9 的 summary 对可选 bot 只声明完成或兜底，未运行的可选 bot 不声明，历史 v4 到 v8 的状态解析保持不变。PR #495 让 live runner 对 v9 及以后版本的切版、reset、end-to-end 和 prepare 都不要求 bot，空的 enabled list 可以正常渲染和 compare。
- PR #475 新增 Initialize 审查范围和裸编号检测的测试（覆盖 v9 及以后每个渲染版本）。PR #473 和 PR #485 的测试向 owner script 的 preconditions 注入带标记的 gate.py 和字节码缓存：核对未通过时标记必须不存在，核对通过时只执行已核对的源码。
- PR #476 让 inspect 为每个 PR job 输出 checkout 事实并同步 Initialize 回滚清单，PR #483 把回滚清单的核对改为从 target state 和最新 draft 的 owner script 派生。PR #482 新增测试，保证无法解析的 workflow 原文不会出现在 inspect 输出中。
- PR #477 新增 reuse 裁决测试；PR #484 只刷新 `tests/unit_durations.json` 的计时数值，不改任何预期结果。PR #496 的测试用已安装 helper 的事件判断核对文档里的 evidence 首行和 Merge summary 标题正是唤醒对方的信号。
- 本次切版把默认选版、隔离安装和发布演练的预期推进到已发布 v9、草稿 v10。Release check 逐文件比对最终 v9 与 v10 的内容和 Git mode，只允许省略根发布说明和递增 manifest 的版本号。版本 1 到 8 和所有历史 fixture 保持不变。
- Model scenarios 因额度成本未运行，最终 head 的模型行为未经验证。公开 sandbox 的真实 Initialize 检查候选版本的 Initialize，本工具仓库之后的 Upgrade 检查采用流程。Repair 和 OpenCode 在发布前没有行为检查。
