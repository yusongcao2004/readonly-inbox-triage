# Readonly inbox triage

[English](README.md) · 简体中文 · [Deutsch](README.de.md)

我用这条命令检查一个本地 JSON 邮箱能说明某个事项的哪些情况。在示例里，一份被转发的受理回执出现在已发送文件夹里。受理可以从原始回执得到证实。要证实发送，我得找到一条原始的发送记录。所有示例都是合成的。

## 运行审查

我在 macOS 上用 Python 3.9.6 和 3.14.6 测试过这些命令，使用标准库和 `Europe/Berlin` 的本地时区数据。我在仓库根目录运行示例。

```sh
python3 triage.py mock-mailbox.json
python3 triage.py mock-mailbox.json --coverage
```

第一条命令会跟随每个文件夹的翻页游标。它按时间顺序列出原始事件，然后是转发的副本和每个事项的摘要。每条转发都指向原始记录的 ID，所以一份副本可能比它的来源早好几页出现。原始记录缺失或在时间窗口之外的副本不提供任何证据。

第二条命令会复现 `coverage.csv`。默认窗口包含时钟回拨时两次出现的 02:20。通过在每个边界给出 UTC 偏移，我可以只选第二个小时。起点包含在内，终点不包含。我用如下所示的日期时间格式，UTC 用 `Z`，否则用带正负号的偏移。小数秒可以有一到六位。

```sh
python3 triage.py mock-mailbox.json --start 2026-10-25T02:00:00+01:00 --end 2026-10-25T03:00:00+01:00
```

## 检查一个错误结论

```sh
python3 triage.py mock-mailbox.json --check examples/wrong-claim.json
```

这条命令会故意以状态码 1 退出，并输出下面的诊断。

```text
UNSUPPORTED parcel: no original sent record in the reviewed window
```

parcel 在收件箱里有一份受理回执。已发送文件夹里的副本指回这份回执。lamp 这个事项展示了有证据支持的已发送结论是什么样子。我把每个事项的证据记录在 [expected-actions.md](expected-actions.md) 里，把我用来审查它的问题记录在 [prompts.md](prompts.md) 里。

有证据支持的结论得到状态码 0，输入错误得到状态码 2。我使用键唯一的 UTF-8 JSON 和可打印的标签，这样每条记录都能放在报告的一行里。

## 运行测试

```sh
./tests/run.sh
```

我用 POSIX shell 运行测试。运行脚本默认使用 `python3`。我可以把 `PYTHON` 设为某个解释器的路径。程序和测试都离线运行。

## 局限

我在 fixture 里明确给出了记录 ID、转发链接和事件标签。命令无法从邮件正文里推断出这些。它读取本地文件，并把报告写到标准输出。审查用的提示问题不会限制访问权限。

我只检查过合成的快照。我没有在真实邮件服务或不断变化的邮箱上验证过。示例里没有归档文件夹，所以缺失的事件是已审查证据里的一个缺口。原始发送记录不能证明邮件已送达或已被阅读。
