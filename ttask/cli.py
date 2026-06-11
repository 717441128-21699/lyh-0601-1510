import argparse
import sys
import os
from pathlib import Path
from datetime import datetime, date, timedelta

from .config import Config
from .storage import TaskStore
from .models import Task, TASK_STATUS_TODO, TASK_STATUS_IN_PROGRESS, TASK_STATUS_DONE, TASK_STATUS_BLOCKED
from .sync import SyncManager
from .report import (
    print_tasks,
    generate_standup_summary,
    generate_markdown_report,
    print_stale_warning,
    format_task_line,
    STATUS_NAMES_CN,
)


def get_store(config: Config) -> TaskStore:
    return TaskStore(config.tasks_file)


def cmd_init(args, config: Config):
    if config.is_initialized() and not args.force:
        print("⚠️  任务清单已存在，使用 --force 覆盖初始化")
        return 1

    config.data_dir.mkdir(parents=True, exist_ok=True)
    config.config_dir.mkdir(parents=True, exist_ok=True)

    if args.username:
        config.username = args.username
    if args.sync_dir:
        config.sync_dir = os.path.abspath(args.sync_dir)

    config.save()

    store = get_store(config)
    store.save()

    print(f"✅ 初始化完成")
    print(f"   用户名: {config.username}")
    print(f"   任务文件: {config.tasks_file}")
    print(f"   配置文件: {config.config_file}")
    if config.sync_dir:
        print(f"   共享目录: {config.sync_dir}")
    else:
        print("   提示: 使用 'ttask init --sync-dir <路径>' 设置共享目录以启用同步")
    return 0


def cmd_add(args, config: Config):
    store = get_store(config)

    due_date = args.due
    if due_date and due_date == "today":
        due_date = date.today().isoformat()
    elif due_date and due_date == "tomorrow":
        due_date = (date.today() + timedelta(days=1)).isoformat()

    assignee = args.assignee or config.username

    task = Task(
        title=args.title,
        project=args.project or "default",
        assignee=assignee,
        due_date=due_date,
        description=args.description or "",
        status=TASK_STATUS_TODO,
        created_by=config.username,
    )

    if args.in_progress:
        task.status = TASK_STATUS_IN_PROGRESS

    store.add_task(task)
    print(f"✅ 已添加任务 [{task.id}] {task.title}")
    print(f"   项目: {task.project} | 负责人: {task.assignee}")
    if task.due_date:
        print(f"   截止: {task.due_date}")
    return 0


def cmd_list(args, config: Config):
    store = get_store(config)

    tasks = store.list_tasks(
        project=args.project,
        assignee=args.assignee,
        status=args.status,
        mine_only=args.mine,
        current_user=config.username,
    )

    if args.overdue:
        tasks = [t for t in tasks if t.is_overdue()]

    title_parts = []
    if args.mine:
        title_parts.append("我的任务")
    if args.project:
        title_parts.append(f"项目: {args.project}")
    if args.status:
        title_parts.append(f"状态: {STATUS_NAMES_CN.get(args.status, args.status)}")
    title = " / ".join(title_parts) if title_parts else "所有任务"

    total = len(tasks)
    print(f"\n📋 {title} (共 {total} 个)")
    print("=" * 60)
    if not tasks:
        print("  (暂无任务)")
    else:
        for task in tasks:
            print(f"  {format_task_line(task, show_project=not args.project)}")

    print()

    if args.stale:
        days = args.stale_days if args.stale_days is not None else 7
        stale_tasks = store.get_stale_tasks(days=days)
        if args.mine:
            stale_tasks = [t for t in stale_tasks
                           if t.assignee == config.username or t.created_by == config.username]
        print_stale_warning(stale_tasks, days=days)

    return 0


def cmd_done(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"❌ 未找到任务: {args.task_id}")
        return 1

    task.mark_done()
    store.update_task(task)
    print(f"✅ 任务已完成 [{task.id}] {task.title}")
    return 0


def cmd_block(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"❌ 未找到任务: {args.task_id}")
        return 1

    reason = " ".join(args.reason) if args.reason else "未说明"
    task.mark_blocked(reason)
    store.update_task(task)
    print(f"🚧 任务已标记阻塞 [{task.id}] {task.title}")
    print(f"   原因: {reason}")
    return 0


def cmd_unblock(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"❌ 未找到任务: {args.task_id}")
        return 1

    task.status = TASK_STATUS_IN_PROGRESS
    task.blocked_reason = ""
    task.touch()
    store.update_task(task)
    print(f"🚀 任务已解除阻塞 [{task.id}] {task.title}")
    return 0


def cmd_start(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"❌ 未找到任务: {args.task_id}")
        return 1

    task.status = TASK_STATUS_IN_PROGRESS
    task.touch()
    store.update_task(task)
    print(f"🚀 开始处理任务 [{task.id}] {task.title}")
    return 0


def cmd_sync(args, config: Config):
    if not config.sync_dir:
        print("❌ 未设置共享目录")
        print("   请先运行: ttask init --sync-dir <共享目录路径>")
        return 1

    store = get_store(config)
    manager = SyncManager(store, config.sync_dir, config.username)

    if args.pull:
        result = manager.pull()
        _print_pull_result(result)
    elif args.push:
        result = manager.push()
        print(f"✅ 已推送 {result['pushed']} 个任务到共享目录")
    elif args.team:
        members = manager.get_team_members()
        print(f"\n👥 团队成员 ({len(members)} 人):")
        for m in members:
            print(f"   - {m}")
        if not members:
            print("   (暂无其他成员)")
        print()
    elif args.others:
        hours = args.hours or 24
        updates = manager.get_others_updates_since(since_hours=hours)
        print(f"\n🔄 他人近 {hours} 小时更新:")
        print("=" * 50)
        if not updates:
            print("  (暂无更新)")
        else:
            for u in updates:
                print(f"\n  👤 {u['username']} ({u['count']} 项更新)")
                for t in u["tasks"]:
                    status = STATUS_NAMES_CN.get(t.status, t.status)
                    print(f"    - [{t.id}] {t.title} ({status})")
        print()
    else:
        result = manager.sync()
        print("🔄 同步完成")
        _print_pull_result(result["pull"], label="拉取")
        print(f"   推送: {result['push']['pushed']} 个任务")

    return 0


def _print_pull_result(result, label="拉取"):
    note = f" ({result.get('note', '')})" if result.get("note") else ""
    print(f"   {label}: {result.get('pulled', 0)} 个任务{note}")
    if result.get("added"):
        print(f"     新增: {result['added']}")
    if result.get("updated"):
        print(f"     更新: {result['updated']}")
    if result.get("conflicts"):
        print(f"     冲突: {result['conflicts']} (保留本地版本)")


def cmd_report(args, config: Config):
    store = get_store(config)

    tasks = store.list_tasks(
        project=args.project,
        assignee=args.assignee,
        mine_only=args.mine,
        current_user=config.username,
    )

    if args.standup:
        username = config.username if args.mine else None
        summary = generate_standup_summary(tasks, username=username)
        print(summary)

        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(summary)
            print(f"\n📄 站会摘要已保存到: {args.output}")
        return 0

    if args.stale:
        days = args.stale_days if args.stale_days is not None else 7
        stale_tasks = store.get_stale_tasks(days=days)
        if args.mine:
            stale_tasks = [t for t in stale_tasks
                           if t.assignee == config.username or t.created_by == config.username]
        if args.project:
            stale_tasks = [t for t in stale_tasks if t.project == args.project]

        print(f"\n⚠️  长期未动任务 (>={days} 天) - 共 {len(stale_tasks)} 个")
        print("=" * 60)
        if not stale_tasks:
            print("  暂无长期未动任务，继续保持！")
        else:
            for t in sorted(stale_tasks, key=lambda x: -x.days_since_updated()):
                days_old = t.days_since_updated()
                print(f"  [{t.id}] {t.title}")
                print(f"      项目: {t.project} | 负责人: {t.assignee or '未分配'} | {days_old}天未更新")
        print()
        return 0

    title = "任务报告"
    if args.project:
        title = f"{args.project} - 任务报告"
    if args.mine:
        title = f"我的{title}"

    report = generate_markdown_report(tasks, title=title)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"📄 报告已导出到: {args.output}")
    else:
        print(report)

    return 0


def cmd_projects(args, config: Config):
    store = get_store(config)
    projects = store.list_projects()
    print("\n📁 项目列表:")
    for p in projects:
        count = len(store.list_tasks(project=p))
        print(f"   {p} ({count} 个任务)")
    if not projects:
        print("   (暂无项目)")
    print()
    return 0


def cmd_edit(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"❌ 未找到任务: {args.task_id}")
        return 1

    changed = False
    if args.title:
        task.title = args.title
        changed = True
    if args.project is not None:
        task.project = args.project
        changed = True
    if args.assignee is not None:
        task.assignee = args.assignee
        changed = True
    if args.due is not None:
        task.due_date = args.due if args.due != "" else None
        changed = True
    if args.description is not None:
        task.description = args.description
        changed = True

    if not changed:
        print("⚠️  未指定修改内容")
        return 1

    task.touch()
    store.update_task(task)
    print(f"✅ 任务已更新 [{task.id}] {task.title}")
    return 0


def cmd_delete(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"❌ 未找到任务: {args.task_id}")
        return 1

    if not args.force:
        confirm = input(f"确认删除任务 [{task.id}] {task.title}? (y/N): ")
        if confirm.lower() != "y":
            print("已取消")
            return 0

    store.delete_task(task.id)
    print(f"🗑️  已删除任务 [{task.id}] {task.title}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ttask",
        description="团队任务同步命令行工具 - 快速整理每日进展",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
常用命令:
  ttask init                    初始化任务清单
  ttask add "任务标题"          添加任务
  ttask list                    查看任务列表
  ttask done <任务ID>           标记完成
  ttask block <任务ID> <原因>   标记阻塞
  ttask sync                    同步到共享空间
  ttask report --standup        生成站会摘要
  ttask report --output a.md    导出 Markdown 报告
        """,
    )
    parser.add_argument("--version", action="version", version="ttask 1.0.0")

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # init
    p_init = subparsers.add_parser("init", help="初始化本地任务清单")
    p_init.add_argument("--username", "-u", help="设置用户名")
    p_init.add_argument("--sync-dir", "-s", help="设置共享同步目录")
    p_init.add_argument("--force", "-f", action="store_true", help="强制重新初始化")

    # add
    p_add = subparsers.add_parser("add", help="添加新任务")
    p_add.add_argument("title", help="任务标题")
    p_add.add_argument("--project", "-p", help="所属项目")
    p_add.add_argument("--assignee", "-a", help="负责人 (默认当前用户)")
    p_add.add_argument("--due", "-d", help="截止日期 YYYY-MM-DD，可用 today/tomorrow")
    p_add.add_argument("--description", "-m", help="任务描述")
    p_add.add_argument("--in-progress", "-i", action="store_true", help="直接设为进行中")

    # list
    p_list = subparsers.add_parser("list", help="列出任务")
    p_list.add_argument("--project", "-p", help="按项目筛选")
    p_list.add_argument("--assignee", "-a", help="按负责人筛选")
    p_list.add_argument("--status", "-s", help="按状态筛选 (todo/in_progress/done/blocked)")
    p_list.add_argument("--mine", "-m", action="store_true", help="只显示我的任务")
    p_list.add_argument("--overdue", "-o", action="store_true", help="只显示逾期任务")
    p_list.add_argument("--stale", action="store_true", help="显示长期未动任务提醒")
    p_list.add_argument("--stale-days", type=int, default=7, help="长期未动的天数阈值 (默认7天)")

    # done
    p_done = subparsers.add_parser("done", help="标记任务完成")
    p_done.add_argument("task_id", help="任务ID (支持前缀匹配)")

    # start
    p_start = subparsers.add_parser("start", help="开始处理任务（设为进行中）")
    p_start.add_argument("task_id", help="任务ID (支持前缀匹配)")

    # block
    p_block = subparsers.add_parser("block", help="标记任务阻塞")
    p_block.add_argument("task_id", help="任务ID (支持前缀匹配)")
    p_block.add_argument("reason", nargs="*", help="阻塞原因")

    # unblock
    p_unblock = subparsers.add_parser("unblock", help="解除任务阻塞")
    p_unblock.add_argument("task_id", help="任务ID (支持前缀匹配)")

    # sync
    p_sync = subparsers.add_parser("sync", help="同步任务到共享空间")
    p_sync.add_argument("--pull", action="store_true", help="仅拉取")
    p_sync.add_argument("--push", action="store_true", help="仅推送")
    p_sync.add_argument("--team", action="store_true", help="查看团队成员")
    p_sync.add_argument("--others", action="store_true", help="查看他人更新")
    p_sync.add_argument("--hours", type=int, help="--others 的时间范围（小时）")

    # report
    p_report = subparsers.add_parser("report", help="生成任务报告")
    p_report.add_argument("--standup", action="store_true", help="生成今日站会摘要")
    p_report.add_argument("--stale", action="store_true", help="列出长期未动任务")
    p_report.add_argument("--stale-days", type=int, default=7, help="长期未动天数阈值")
    p_report.add_argument("--project", "-p", help="按项目筛选")
    p_report.add_argument("--mine", "-m", action="store_true", help="只包含我的任务")
    p_report.add_argument("--assignee", "-a", help="按负责人筛选")
    p_report.add_argument("--output", "-o", help="输出到文件 (Markdown格式)")

    # projects
    subparsers.add_parser("projects", help="列出所有项目")

    # edit
    p_edit = subparsers.add_parser("edit", help="编辑任务")
    p_edit.add_argument("task_id", help="任务ID")
    p_edit.add_argument("--title", help="修改标题")
    p_edit.add_argument("--project", "-p", help="修改项目")
    p_edit.add_argument("--assignee", "-a", help="修改负责人")
    p_edit.add_argument("--due", "-d", help="修改截止日期")
    p_edit.add_argument("--description", "-m", help="修改描述")

    # delete
    p_delete = subparsers.add_parser("delete", help="删除任务")
    p_delete.add_argument("task_id", help="任务ID")
    p_delete.add_argument("--force", "-f", action="store_true", help="不确认直接删除")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 0

    config = Config()

    if args.command != "init" and not config.is_initialized():
        print("⚠️  尚未初始化，请先运行: ttask init")
        return 1

    commands = {
        "init": cmd_init,
        "add": cmd_add,
        "list": cmd_list,
        "done": cmd_done,
        "start": cmd_start,
        "block": cmd_block,
        "unblock": cmd_unblock,
        "sync": cmd_sync,
        "report": cmd_report,
        "projects": cmd_projects,
        "edit": cmd_edit,
        "delete": cmd_delete,
    }

    handler = commands.get(args.command)
    if handler:
        return handler(args, config) or 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
