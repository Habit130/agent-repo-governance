urgency: when convenient
must-act: yes

v8 让 Merge watch 少开重复的 miss record，统一了合并交接，把两类 harness 文件加入默认 sensitive paths，并删去固定文件中重复的说明。v8 没有必须赶在下一次交付前修复的问题，各仓库可在方便时 Upgrade。采用 v8 需要 habit 安装并为每个仓库发起 Upgrade，所以 must-act 为 yes。

## habit 何时安装和采用

1. 本说明合入默认分支即发布并冻结 v8，同时建立 v9 草稿。等发布的 squash commit 通过 Linux 和 macOS push CI 后，按 README 运行 install，确认已安装版本为 8。普通版本选择、render 和 compare 默认使用 v8。v9 随安装复制，只有单次显式允许草稿才可用于 render 或 compare。
2. Install 后，下文“安装即生效”一节的改动立即生效，与仓库采用哪个版本无关。
3. 既有仓库各自发起 Upgrade，合并后才按“仓库采用 v8 后”一节执行。新仓库 Initialize 直接采用 v8。本工具仓库在本次发布时仍采用 v7，其 v7 到 v8 的 Upgrade 单独交付并按 v7 审查。

## 安装即生效，无需 Upgrade

见 PR #456（ticket #452）。

- Generator 的说明更短。只在 Antigravity 文件或 version 7 之前的政策适用时，generator 才读取随它安装的参考说明。Product smoke 按本次运行适用的政策执行。Machine check 会发现安装后对这份参考说明的改动。
- PR 等待技能 `wait-on-pr` 的说明更短。测试核对说明里的命令、等待时长和回执与它的 helper 一致。
- Machine 命令行的 install、check、list、wizard、recover-antigravity 五个命令在帮助里都有说明。

本工具仓库自身的文档和测试整理不随 install 或 Upgrade 分发，包括 PR #434、PR #444、PR #455、PR #457 和 PR #459。

## 仓库采用 v8 后

**默认 sensitive paths。** 任意目录下的 `CLAUDE.local.md`（Claude Code 的本地指令）和仓库根目录的 `opencode.jsonc`（OpenCode 的扩展配置）加入默认 sensitive paths，floor 为 medium。改动这两类文件的普通 PR 至少按 medium 审查；与其他 sensitive path 一样，经 gate 确认的 pure revert 仍按 low 审查。见 PR #458（ticket #453）。

**合并交接。** 除 Initialize 外，每个 PR 都走同一套交接流程：在新克隆的默认分支上 judge，把回执记入 Merge summary，交出命令前立即 confirm，与回执一致才交出 pinned merge 命令。v7 分三种写：跨越 Upgrade 或 gate 所读政策变更的 PR、无法确定是否跨越的 PR、普通 PR；v8 合成一条。Upgrade 仍按其 base 版本的政策判断。Pinned merge 命令现在写明仓库名，不再依赖当前目录对应的仓库。见 PR #446（ticket #445）、PR #440（ticket #427）。

**Merge watch 不再重复开记录。** 见 PR #440。

- Revert：两条记录中任一条缺少被 revert 的 PR 编号时，只要观察内容相同，仍算同一条记录。
- Missing-review：同一 PR、同一合并 head 已有开放记录时，若风险声明一致，或这次无法确定 tier，且这次证实的缺项都已在已有记录中，就不再开新记录。新证实的缺项仍会开记录。
- Red-default-branch：已有开放记录时，若无法核实它指向的 run 或 attempt，Merge watch 报告 `INCOMPLETE`，暂不为新失败开记录，以免重复。能确认已有记录不适用时，照常开新记录。

**保护审计。** Gate 或 Merge 规则集没有生效规则时，审计会读取它的适用范围。范围字段缺失、为 null 或格式不对时，v8 报告失败，建议先核对 agent 的读取权限再重试，不再同时建议重跑 owner script。能读到范围时，审计照常列出它，并提示：若它排除了默认分支，由 habit 改正后再重跑 owner script。见 PR #439（ticket #435）。

**Builder 和 review 规则。** Gate 或 CI 故障需要 habit 暂停 Gate 规则集时，Builder 会说明：History 规则集仍禁止 force-push，agent account 也受此限制，只有仓库管理员可以绕过，habit 正是管理员。Security review 按 habit 账户和 agent account 下的 session 可能犯的错误判断，两个受信任账户的蓄意滥用不在威胁模型内。外部作者、外部 PR 以及不受信任的用户、PR 和网络输入仍在审查范围内。见 PR #440。

**Gate 说明。** Gate 的模块说明写清各项输入的来源：事件提供 PR 编号和预期 head，正文、作者、head 和目标分支从实时 PR 读取。实时 head 与事件不符，或目标不是默认分支时，gate 失败。判定行为不变。见 PR #441（ticket #437）。

**更短的固定文件。** 固定文件删去了与他处重复的说明和工作流注释，共约 1.6 KB。可执行的工作流内容逐字未变，这次删减也没有改动合并交接的步骤。Builder 对外部 PR 和 pure revert 的说明、review 对 Merge watch 核对 waiver 的说明，以及 PR 模板的注释，不再复述 gate 和 Merge watch 已执行的规则，这些规则本身不变。见 PR #458。

## 离线预期和验证范围

- PR #439 让 v8 及以后版本的保护审计测试逐一模拟 Gate 和 Merge 记录中 43 个字段缺失或为 null，在公开和私有仓库下比对退出码和输出。规则集范围无法读取时，预期改为以失败退出并建议核对权限后重试。新增 fixture 对应 miss record #438。
- PR #440 新增持续红色默认分支的 fixture（miss record #430）和 History escalation 的 fixture（miss record #431）。v8 的预期是：无法核实 attempt 时暂不开新的 red-default-branch 记录，pinned merge 命令必须写明仓库。已有 fixture 和预期结果未变。
- PR #442 从 v7 起对每个版本（含草稿）比对生成的 Waivers 表与 Merge watch 的 waiver 资格判断。PR #446 的措辞检查把旧的三种交接写法对应到统一规则，并核对直到交接的步骤顺序。
- PR #456 的测试核对 generator 和 `wait-on-pr` 的说明与各自的命令行、解析器和 helper 一致。历史 v3、v4 的测试改为读取移动后的说明，已发布模板和 fixture 保留原字节。
- PR #458 新增草稿一致性检查：标签与 triage 角色和 manifest 一致，relied-on skills 是三个角色所列 skills 的并集，review bot、等待 helper、Merge watch 语法和主题索引与说明一致；普通 PR 改动检查清单中任一 harness 输入时，按默认 floor 声明 low 会被 gate 拒绝。PR #459 的检查只针对本工具仓库的指南。
- 本次切版把默认选版、隔离安装和发布演练的预期推进到已发布 v8、草稿 v9。新增一项固定在 v8 的检查，确认普通 PR 改动两类新 harness 文件时，按 low 声明会失败、按 medium 声明可通过，v9 草稿有对应检查。其余草稿检查随草稿转到 v9。Release check 逐文件比对最终 v8 与 v9 的内容和 Git mode，只允许省略根发布说明和递增 manifest 的版本号。版本 1 到 7 和所有历史 fixture 保持不变。
- Model scenarios 因额度成本未运行，最终 head 的模型行为未经验证。公开 sandbox 的真实 Initialize 检查候选版本的 Initialize，本工具仓库之后的 Upgrade 检查采用流程。Repair 和 OpenCode 在发布前没有行为检查。
