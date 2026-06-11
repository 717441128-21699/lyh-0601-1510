import argparse
import sys
import os
from pathlib import Path
from datetime import datetime, date, timedelta

from .config import Config
from .storage import TaskStore
from .models import (
    Task, TASK_STATUS_TODO, TASK_STATUS_IN_PROGRESS, TASK_STATUS_DONE,
    TASK_STATUS_BLOCKED, parse_date_input,
)
from .sync import SyncManager
from .report import (
    print_tasks,
    generate_standup_summary,
    generate_markdown_report,
    print_stale_warning,
    format_task_line,
    format_task_history,
    STATUS_NAMES_CN,
)


def get_store(config: Config) -> TaskStore:
    return TaskStore(config.tasks_file)


def _resolve_date(raw: str):
    parsed, err = parse_date_input(raw)
    if err:
        print(f"\u274c \u65e5\u671f\u89e3\u6790\u5931\u8d25: {err}")
        return None, err
    return parsed.isoformat(), None


def cmd_init(args, config: Config):
    if config.is_initialized() and not args.force:
        print("\u26a0\ufe0f  \u4efb\u52a1\u6e05\u5355\u5df2\u5b58\u5728\uff0c\u4f7f\u7528 --force \u8986\u76d6\u521d\u59cb\u5316")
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

    print(f"\u2705 \u521d\u59cb\u5316\u5b8c\u6210")
    print(f"   \u7528\u6237\u540d: {config.username}")
    print(f"   \u4efb\u52a1\u6587\u4ef6: {config.tasks_file}")
    print(f"   \u914d\u7f6e\u6587\u4ef6: {config.config_file}")
    if config.sync_dir:
        print(f"   \u5171\u4eab\u76ee\u5f55: {config.sync_dir}")
    else:
        print("   \u63d0\u793a: \u4f7f\u7528 'ttask init --sync-dir <\u8def\u5f84>' \u8bbe\u7f6e\u5171\u4eab\u76ee\u5f55\u4ee5\u542f\u7528\u540c\u6b65")
    return 0


def cmd_add(args, config: Config):
    store = get_store(config)

    due_date = None
    if args.due:
        due_date, err = _resolve_date(args.due)
        if err:
            return 2

    assignee = args.assignee or config.username

    task = Task(
        title=args.title,
        project=args.project or "default",
        assignee=assignee,
        due_date=due_date,
        description=args.description or "",
        status=TASK_STATUS_TODO,
        created_by=config.username,
        updated_by=config.username,
    )

    if args.in_progress:
        task.mark_started(actor=config.username)

    store.add_task(task)
    print(f"\u2705 \u5df2\u6dfb\u52a0\u4efb\u52a1 [{task.id}] {task.title}")
    print(f"   \u9879\u76ee: {task.project} | \u521b\u5efa\u8005: {config.username} | \u8d1f\u8d23\u4eba: {task.assignee}")
    if task.due_date:
        print(f"   \u622a\u6b62: {task.due_date}")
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
        title_parts.append("\u6211\u7684\u4efb\u52a1")
    if args.project:
        title_parts.append(f"\u9879\u76ee: {args.project}")
    if args.status:
        title_parts.append(f"\u72b6\u6001: {STATUS_NAMES_CN.get(args.status, args.status)}")
    title = " / ".join(title_parts) if title_parts else "\u6240\u6709\u4efb\u52a1"

    total = len(tasks)
    print(f"\n\U0001f4cb {title} (\u5171 {total} \u4e2a)")
    print("=" * 60)
    if not tasks:
        print("  (\u6682\u65e0\u4efb\u52a1)")
    else:
        for task in tasks:
            print(f"  {format_task_line(task, show_project=not args.project)}")

    print()

    if args.stale:
        days = args.stale_days if args.stale_days is not None else 7
        stale_tasks = store.get_stale_tasks(days=days)
        if args.mine:
            stale_tasks = [t for t in stale_tasks
                           if t.assignee == config.username
                           or t.created_by == config.username
                           or t.updated_by == config.username]
        print_stale_warning(stale_tasks, days=days)

    return 0


def cmd_done(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"\u274c \u672a\u627e\u5230\u4efb\u52a1: {args.task_id}")
        return 1

    task.mark_done(actor=config.username)
    store.update_task(task)
    print(f"\u2705 \u4efb\u52a1\u5df2\u5b8c\u6210 [{task.id}] {task.title}")
    return 0


def cmd_block(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"\u274c \u672a\u627e\u5230\u4efb\u52a1: {args.task_id}")
        return 1

    reason = " ".join(args.reason) if args.reason else "\u672a\u8bf4\u660e"
    task.mark_blocked(reason, actor=config.username)
    store.update_task(task)
    print(f"\U0001f6a7 \u4efb\u52a1\u5df2\u6807\u8bb0\u963b\u585e [{task.id}] {task.title}")
    print(f"   \u539f\u56e0: {reason}")
    print(f"   \u64cd\u4f5c\u4eba: {config.username}")
    return 0


def cmd_unblock(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"\u274c \u672a\u627e\u5230\u4efb\u52a1: {args.task_id}")
        return 1

    task.mark_unblocked(actor=config.username)
    store.update_task(task)
    print(f"\U0001f680 \u4efb\u52a1\u5df2\u89e3\u9664\u963b\u585e [{task.id}] {task.title}")
    return 0


def cmd_start(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"\u274c \u672a\u627e\u5230\u4efb\u52a1: {args.task_id}")
        return 1

    task.mark_started(actor=config.username)
    store.update_task(task)
    print(f"\U0001f680 \u5f00\u59cb\u5904\u7406\u4efb\u52a1 [{task.id}] {task.title}")
    return 0


def cmd_show(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"\u274c \u672a\u627e\u5230\u4efb\u52a1: {args.task_id}")
        return 1

    print(format_task_history(task))
    return 0


def cmd_sync(args, config: Config):
    if not config.sync_dir:
        print("\u274c \u672a\u8bbe\u7f6e\u5171\u4eab\u76ee\u5f55")
        print("   \u8bf7\u5148\u8fd0\u884c: ttask init --sync-dir <\u5171\u4eab\u76ee\u5f55\u8def\u5f84>")
        return 1

    store = get_store(config)
    manager = SyncManager(store, config.sync_dir, config.username)

    if args.pull:
        result = manager.pull()
        _print_pull_result(result)
    elif args.push:
        result = manager.push()
        print(f"\u2705 \u5df2\u63a8\u9001 {result['pushed']} \u4e2a\u4efb\u52a1\u5230\u5171\u4eab\u76ee\u5f55 (\u7531 {result['by']} \u63a8\u9001)")
    elif args.team:
        members = manager.get_team_members()
        print(f"\n\U0001f465 \u56e2\u961f\u6210\u5458 ({len(members)} \u4eba):")
        for m in members:
            print(f"   - {m}")
        if not members:
            print("   (\u6682\u65e0\u5176\u4ed6\u6210\u5458)")
        print()
    elif args.others:
        hours = args.hours or 24
        updates = manager.get_others_updates_since(since_hours=hours)
        print(f"\n\U0001f504 \u4ed6\u4eba\u8fd1 {hours} \u5c0f\u65f6\u66f4\u65b0:")
        print("=" * 50)
        if not updates:
            print("  (\u6682\u65e0\u66f4\u65b0)")
        else:
            total = 0
            for u in updates:
                total += u["count"]
                print(f"\n  \U0001f464 {u['username']} ({u['count']} \u9879\u66f4\u65b0, \u6587\u4ef6\u66f4\u65b0: {u['file_updated_at']})")
                for t in u["tasks"]:
                    status = STATUS_NAMES_CN.get(t.status, t.status)
                    cb = t.created_by or "-"
                    ub = t.updated_by or u["username"]
                    extra = ""
                    if t.status == TASK_STATUS_BLOCKED and t.blocked_reason:
                        extra = f" | \u963b\u585e: {t.blocked_reason}"
                    print(f"    - [{t.id}] {t.title} (\u72b6\u6001:{status}, \u9879\u76ee:{t.project}, "
                          f"\u521b\u5efa:{cb}, \u66f4\u65b0:{ub}){extra}")
            print(f"\n  \u5408\u8ba1: {total} \u9879\u66f4\u65b0")
        print()
    else:
        result = manager.sync()
        print("\U0001f504 \u540c\u6b65\u5b8c\u6210")
        _print_pull_result(result["pull"], label="\u62c9\u53d6")
        print(f"   \u63a8\u9001: {result['push']['pushed']} \u4e2a\u4efb\u52a1")

    return 0


def _print_pull_result(result, label="\u62c9\u53d6"):
    note = f" ({result.get('note', '')})" if result.get("note") else ""
    srcs = result.get("sources")
    src_info = ""
    if srcs:
        src_info = f" \u6765\u6e90: {', '.join(srcs)}"
    print(f"   {label}: {result.get('pulled', 0)} \u4e2a\u4efb\u52a1{note}{src_info}")
    if result.get("added"):
        print(f"     \u65b0\u589e: {result['added']}")
    if result.get("updated"):
        print(f"     \u66f4\u65b0: {result['updated']}")
    if result.get("conflicts"):
        print(f"     \u51b2\u7a81: {result['conflicts']} (\u4fdd\u7559\u672c\u5730\u7248\u672c)")


def cmd_report(args, config: Config):
    store = get_store(config)

    tasks = store.list_tasks(
        project=args.project,
        assignee=args.assignee,
        mine_only=args.mine,
        current_user=config.username,
    )

    stale_days = args.stale_days if args.stale_days is not None else 7

    if args.stale:
        stale_tasks = store.get_stale_tasks(days=stale_days)
        if args.mine:
            stale_tasks = [t for t in stale_tasks
                           if t.assignee == config.username
                           or t.created_by == config.username
                           or t.updated_by == config.username]
        if args.project:
            stale_tasks = [t for t in stale_tasks if t.project == args.project]

        print(f"\n\u26a0\ufe0f  \u957f\u671f\u672a\u52a8\u4efb\u52a1 (>={stale_days} \u5929) - \u5171 {len(stale_tasks)} \u4e2a")
        print("=" * 60)
        if not stale_tasks:
            print("  \u6682\u65e0\u957f\u671f\u672a\u52a8\u4efb\u52a1\uff0c\u7ee7\u7eed\u4fdd\u6301\uff01")
        else:
            for t in sorted(stale_tasks, key=lambda x: -x.days_since_updated()):
                days_old = t.days_since_updated()
                who = t.assignee or "\u672a\u5206\u914d"
                updater = t.updated_by or "-"
                print(f"  [{t.id}] {t.title}")
                print(f"      \u9879\u76ee: {t.project} | \u8d1f\u8d23\u4eba: {who} | "
                      f"\u6700\u540e\u66f4\u65b0: {updater} | {days_old}\u5929\u672a\u66f4\u65b0")
        print()
        return 0

    group_mode = args.group or "project"
    if group_mode == "assignee":
        group_by_project = False
        by_assignee = True
    elif group_mode == "flat":
        group_by_project = False
        by_assignee = False
    else:
        group_by_project = True
        by_assignee = False

    if args.standup:
        username = config.username if args.mine else None
        summary = generate_standup_summary(
            tasks,
            username=username,
            group_by_project=group_by_project,
            by_assignee=by_assignee,
            include_stale=True,
            stale_days=stale_days,
        )
        print(summary)

        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(summary)
            print(f"\n\U0001f4c4 \u7ad9\u4f1a\u6458\u8981\u5df2\u4fdd\u5b58\u5230: {args.output}")
        return 0

    title = "\u4efb\u52a1\u62a5\u544a"
    if args.project:
        title = f"{args.project} - {title}"
    if args.mine:
        title = f"\u6211\u7684{title}"

    report = generate_markdown_report(tasks, title=title, include_history=args.history)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"\U0001f4c4 \u62a5\u544a\u5df2\u5bfc\u51fa\u5230: {args.output}")
        if args.open:
            try:
                if os.name == "nt":
                    os.startfile(args.output)
                elif sys.platform == "darwin":
                    os.system(f'open "{args.output}"')
                else:
                    os.system(f'xdg-open "{args.output}" >/dev/null 2>&1 &')
                print(f"\U0001f440 \u5df2\u5c1d\u8bd5\u6253\u5f00\u6587\u4ef6")
            except Exception:
                pass
    else:
        print(report)

    return 0


def cmd_projects(args, config: Config):
    store = get_store(config)
    projects = store.list_projects()
    print("\n\U0001f4c1 \u9879\u76ee\u5217\u8868:")
    for p in projects:
        count = len(store.list_tasks(project=p))
        members = sorted(set(t.assignee for t in store.list_tasks(project=p) if t.assignee))
        member_str = f" | \u53c2\u4e0e: {', '.join(members)}" if members else ""
        print(f"   {p} ({count} \u4e2a\u4efb\u52a1{member_str})")
    if not projects:
        print("   (\u6682\u65e0\u9879\u76ee)")
    print()
    return 0


def cmd_edit(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"\u274c \u672a\u627e\u5230\u4efb\u52a1: {args.task_id}")
        return 1

    edits = {}
    if args.title:
        edits["title"] = args.title
    if args.project is not None:
        edits["project"] = args.project
    if args.assignee is not None:
        edits["assignee"] = args.assignee
    if args.description is not None:
        edits["description"] = args.description

    if args.due is not None:
        if args.due == "":
            edits["due_date"] = None
        else:
            resolved, err = _resolve_date(args.due)
            if err:
                return 2
            edits["due_date"] = resolved

    if args.status:
        valid = {"todo": TASK_STATUS_TODO, "in_progress": TASK_STATUS_IN_PROGRESS,
                 "done": TASK_STATUS_DONE, "blocked": TASK_STATUS_BLOCKED}
        if args.status in valid:
            edits["status"] = valid[args.status]
            if args.status == "done":
                task.completed_at = datetime.now().isoformat()
        else:
            print(f"\u274c \u65e0\u6548\u72b6\u6001: {args.status}, \u53ef\u7528: todo, in_progress, done, blocked")
            return 2

    if not edits:
        print("\u26a0\ufe0f  \u672a\u6307\u5b9a\u4fee\u6539\u5185\u5bb9")
        return 1

    changes = task.apply_edit(actor=config.username, **edits)
    store.update_task(task)

    print(f"\u2705 \u4efb\u52a1\u5df2\u66f4\u65b0 [{task.id}] {task.title}")
    if changes:
        print("  \u53d8\u66f4\u5185\u5bb9:")
        for field, ch in changes.items():
            frm = str(ch.get("from", "-") or "\u7a7a")
            to = str(ch.get("to", "-") or "\u7a7a")
            print(f"    - {field}: '{frm}' -> '{to}'")
    print(f"  \u64cd\u4f5c\u4eba: {config.username}")
    return 0


def cmd_delete(args, config: Config):
    store = get_store(config)
    task = store.find_task_by_prefix(args.task_id)

    if not task:
        print(f"\u274c \u672a\u627e\u5230\u4efb\u52a1: {args.task_id}")
        return 1

    if not args.force:
        confirm = input(f"\u786e\u8ba4\u5220\u9664\u4efb\u52a1 [{task.id}] {task.title}? (y/N): ")
        if confirm.lower() != "y":
            print("\u5df2\u53d6\u6d88")
            return 0

    store.delete_task(task.id, actor=config.username)
    print(f"\U0001f5d1\ufe0f  \u5df2\u5220\u9664\u4efb\u52a1 [{task.id}] {task.title}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ttask",
        description="\u56e2\u961f\u4efb\u52a1\u540c\u6b65\u547d\u4ee4\u884c\u5de5\u5177 - \u5feb\u901f\u6574\u7406\u6bcf\u65e5\u8fdb\u5c55",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
\u5e38\u7528\u547d\u4ee4:
  ttask init                           \u521d\u59cb\u5316\u4efb\u52a1\u6e05\u5355
  ttask add "\u4efb\u52a1\u6807\u9898"                 \u6dfb\u52a0\u4efb\u52a1
  ttask list --mine                    \u67e5\u770b\u6211\u7684\u4efb\u52a1
  ttask show <\u4efb\u52a1ID>                    \u67e5\u770b\u4efb\u52a1\u8be6\u60c5\u548c\u53d8\u66f4\u5386\u53f2
  ttask done <\u4efb\u52a1ID>                    \u6807\u8bb0\u5b8c\u6210
  ttask block <\u4efb\u52a1ID> <\u539f\u56e0>              \u6807\u8bb0\u963b\u585e
  ttask sync                           \u540c\u6b65\u5230\u5171\u4eab\u7a7a\u95f4
  ttask sync --others                  \u67e5\u770b\u4ed6\u4eba\u66f4\u65b0
  ttask report --standup               \u751f\u6210\u7ad9\u4f1a\u6458\u8981
  ttask report --group assignee        \u6309\u8d1f\u8d23\u4eba\u751f\u6210\u7ad9\u4f1a\u6458\u8981
  ttask report --output report.md      \u5bfc\u51fa Markdown \u62a5\u544a
  ttask report --stale --stale-days 3  \u67e5\u770b\u957f\u671f\u672a\u52a8\u4efb\u52a1

\u622a\u6b62\u65e5\u671f\u652f\u6301\u5199\u6cd5:
  today / tomorrow / yesterday / \u4eca\u5929 / \u660e\u5929
  next friday / next \u5468\u4e00 / this \u5468\u4e09
  +3d / -2d / 5d
  2026-06-15 / 2026/6/15 / 6-15 / 6/15
        """,
    )
    parser.add_argument("--version", action="version", version="ttask 2.0.0")

    subparsers = parser.add_subparsers(dest="command", help="\u53ef\u7528\u547d\u4ee4")

    p_init = subparsers.add_parser("init", help="\u521d\u59cb\u5316\u672c\u5730\u4efb\u52a1\u6e05\u5355")
    p_init.add_argument("--username", "-u", help="\u8bbe\u7f6e\u7528\u6237\u540d")
    p_init.add_argument("--sync-dir", "-s", help="\u8bbe\u7f6e\u5171\u4eab\u540c\u6b65\u76ee\u5f55")
    p_init.add_argument("--force", "-f", action="store_true", help="\u5f3a\u5236\u91cd\u65b0\u521d\u59cb\u5316")

    p_add = subparsers.add_parser("add", help="\u6dfb\u52a0\u65b0\u4efb\u52a1")
    p_add.add_argument("title", help="\u4efb\u52a1\u6807\u9898")
    p_add.add_argument("--project", "-p", help="\u6240\u5c5e\u9879\u76ee")
    p_add.add_argument("--assignee", "-a", help="\u8d1f\u8d23\u4eba (\u9ed8\u8ba4\u5f53\u524d\u7528\u6237)")
    p_add.add_argument("--due", "-d", help="\u622a\u6b62\u65e5\u671f\uff0c\u652f\u6301 today/tomorrow/next monday/+3d/\u65e5\u671f")
    p_add.add_argument("--description", "-m", help="\u4efb\u52a1\u63cf\u8ff0")
    p_add.add_argument("--in-progress", "-i", action="store_true", help="\u76f4\u63a5\u8bbe\u4e3a\u8fdb\u884c\u4e2d")

    p_list = subparsers.add_parser("list", help="\u5217\u51fa\u4efb\u52a1")
    p_list.add_argument("--project", "-p", help="\u6309\u9879\u76ee\u7b5b\u9009")
    p_list.add_argument("--assignee", "-a", help="\u6309\u8d1f\u8d23\u4eba\u7b5b\u9009")
    p_list.add_argument("--status", "-s", help="\u6309\u72b6\u6001\u7b5b\u9009 (todo/in_progress/done/blocked)")
    p_list.add_argument("--mine", "-m", action="store_true", help="\u53ea\u663e\u793a\u6211\u7684\u4efb\u52a1")
    p_list.add_argument("--overdue", "-o", action="store_true", help="\u53ea\u663e\u793a\u903e\u671f\u4efb\u52a1")
    p_list.add_argument("--stale", action="store_true", help="\u663e\u793a\u957f\u671f\u672a\u52a8\u4efb\u52a1\u63d0\u9192")
    p_list.add_argument("--stale-days", type=int, default=None, help="\u957f\u671f\u672a\u52a8\u7684\u5929\u6570\u9608\u503c (\u9ed8\u8ba47\u5929)")

    p_show = subparsers.add_parser("show", help="\u67e5\u770b\u4efb\u52a1\u8be6\u60c5\u548c\u53d8\u66f4\u5386\u53f2")
    p_show.add_argument("task_id", help="\u4efb\u52a1ID (\u652f\u6301\u524d\u7f00\u5339\u914d)")

    p_done = subparsers.add_parser("done", help="\u6807\u8bb0\u4efb\u52a1\u5b8c\u6210")
    p_done.add_argument("task_id", help="\u4efb\u52a1ID (\u652f\u6301\u524d\u7f00\u5339\u914d)")

    p_start = subparsers.add_parser("start", help="\u5f00\u59cb\u5904\u7406\u4efb\u52a1\uff08\u8bbe\u4e3a\u8fdb\u884c\u4e2d\uff09")
    p_start.add_argument("task_id", help="\u4efb\u52a1ID (\u652f\u6301\u524d\u7f00\u5339\u914d)")

    p_block = subparsers.add_parser("block", help="\u6807\u8bb0\u4efb\u52a1\u963b\u585e")
    p_block.add_argument("task_id", help="\u4efb\u52a1ID (\u652f\u6301\u524d\u7f00\u5339\u914d)")
    p_block.add_argument("reason", nargs="*", help="\u963b\u585e\u539f\u56e0")

    p_unblock = subparsers.add_parser("unblock", help="\u89e3\u9664\u4efb\u52a1\u963b\u585e")
    p_unblock.add_argument("task_id", help="\u4efb\u52a1ID (\u652f\u6301\u524d\u7f00\u5339\u914d)")

    p_sync = subparsers.add_parser("sync", help="\u540c\u6b65\u4efb\u52a1\u5230\u5171\u4eab\u7a7a\u95f4")
    p_sync.add_argument("--pull", action="store_true", help="\u4ec5\u62c9\u53d6")
    p_sync.add_argument("--push", action="store_true", help="\u4ec5\u63a8\u9001")
    p_sync.add_argument("--team", action="store_true", help="\u67e5\u770b\u56e2\u961f\u6210\u5458")
    p_sync.add_argument("--others", action="store_true", help="\u67e5\u770b\u4ed6\u4eba\u66f4\u65b0")
    p_sync.add_argument("--hours", type=int, help="--others \u7684\u65f6\u95f4\u8303\u56f4\uff08\u5c0f\u65f6\uff09")

    p_report = subparsers.add_parser("report", help="\u751f\u6210\u4efb\u52a1\u62a5\u544a")
    p_report.add_argument("--standup", action="store_true", help="\u751f\u6210\u7ad9\u4f1a\u6458\u8981")
    p_report.add_argument("--stale", action="store_true", help="\u5217\u51fa\u957f\u671f\u672a\u52a8\u4efb\u52a1")
    p_report.add_argument("--stale-days", type=int, default=None, help="\u957f\u671f\u672a\u52a8\u5929\u6570\u9608\u503c")
    p_report.add_argument("--project", "-p", help="\u6309\u9879\u76ee\u7b5b\u9009")
    p_report.add_argument("--mine", "-m", action="store_true", help="\u53ea\u5305\u542b\u6211\u7684\u4efb\u52a1")
    p_report.add_argument("--assignee", "-a", help="\u6309\u8d1f\u8d23\u4eba\u7b5b\u9009")
    p_report.add_argument("--output", "-o", help="\u8f93\u51fa\u5230\u6587\u4ef6 (Markdown\u683c\u5f0f)")
    p_report.add_argument("--group", "-g", choices=["project", "assignee", "flat"],
                          default="project",
                          help="\u7ad9\u4f1a\u6458\u8981\u5206\u7ec4\u65b9\u5f0f: project(\u9ed8\u8ba4)/assignee/flat(\u4e0d\u5206\u7ec4)")
    p_report.add_argument("--history", action="store_true", help="\u5728\u5b8c\u6574\u62a5\u544a\u4e2d\u5305\u542b\u53d8\u66f4\u5386\u53f2")
    p_report.add_argument("--open", action="store_true", help="\u5bfc\u51fa\u540e\u5c1d\u8bd5\u6253\u5f00\u6587\u4ef6")

    subparsers.add_parser("projects", help="\u5217\u51fa\u6240\u6709\u9879\u76ee")

    p_edit = subparsers.add_parser("edit", help="\u7f16\u8f91\u4efb\u52a1")
    p_edit.add_argument("task_id", help="\u4efb\u52a1ID")
    p_edit.add_argument("--title", help="\u4fee\u6539\u6807\u9898")
    p_edit.add_argument("--project", "-p", help="\u4fee\u6539\u9879\u76ee")
    p_edit.add_argument("--assignee", "-a", help="\u4fee\u6539\u8d1f\u8d23\u4eba")
    p_edit.add_argument("--due", "-d", help="\u4fee\u6539\u622a\u6b62\u65e5\u671f\uff0c\u4f20\u7a7a\u5b57\u7b26\u53ef\u6e05\u9664")
    p_edit.add_argument("--description", "-m", help="\u4fee\u6539\u63cf\u8ff0")
    p_edit.add_argument("--status", "-s", help="\u76f4\u63a5\u4fee\u6539\u72b6\u6001")

    p_delete = subparsers.add_parser("delete", help="\u5220\u9664\u4efb\u52a1")
    p_delete.add_argument("task_id", help="\u4efb\u52a1ID")
    p_delete.add_argument("--force", "-f", action="store_true", help="\u4e0d\u786e\u8ba4\u76f4\u63a5\u5220\u9664")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 0

    config = Config()

    if args.command != "init" and not config.is_initialized():
        print("\u26a0\ufe0f  \u5c1a\u672a\u521d\u59cb\u5316\uff0c\u8bf7\u5148\u8fd0\u884c: ttask init")
        return 1

    commands = {
        "init": cmd_init,
        "add": cmd_add,
        "list": cmd_list,
        "show": cmd_show,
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
