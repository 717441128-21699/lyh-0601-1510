from datetime import datetime, date
from typing import List, Optional, TextIO
import sys

from .models import Task, TASK_STATUS_TODO, TASK_STATUS_IN_PROGRESS, TASK_STATUS_DONE, TASK_STATUS_BLOCKED


STATUS_ICONS = {
    TASK_STATUS_TODO: "📋",
    TASK_STATUS_IN_PROGRESS: "🚀",
    TASK_STATUS_DONE: "✅",
    TASK_STATUS_BLOCKED: "🚧",
}

STATUS_NAMES_CN = {
    TASK_STATUS_TODO: "待办",
    TASK_STATUS_IN_PROGRESS: "进行中",
    TASK_STATUS_DONE: "已完成",
    TASK_STATUS_BLOCKED: "阻塞",
}


def format_task_line(task: Task, show_project: bool = True) -> str:
    icon = STATUS_ICONS.get(task.status, "❓")
    status_name = STATUS_NAMES_CN.get(task.status, task.status)

    parts = [f"{icon} [{task.id}] {task.title}"]

    if show_project:
        parts.append(f"项目:{task.project}")

    if task.assignee:
        parts.append(f"负责人:{task.assignee}")

    if task.due_date:
        due_str = task.due_date
        if task.is_overdue():
            due_str = f"⚠️{due_str}(已逾期)"
        parts.append(f"截止:{due_str}")

    parts.append(f"状态:{status_name}")

    if task.status == TASK_STATUS_BLOCKED and task.blocked_reason:
        parts.append(f"阻塞原因:{task.blocked_reason}")

    return " | ".join(parts)


def print_tasks(tasks: List[Task], title: str = None, show_project: bool = True):
    if title:
        print(f"\n=== {title} ===")
    if not tasks:
        print("  (无)")
        return
    for task in tasks:
        print(f"  {format_task_line(task, show_project=show_project)}")


def generate_standup_summary(tasks: List[Task], username: Optional[str] = None) -> str:
    today = date.today()
    lines = []

    lines.append(f"## 站会摘要 - {today.isoformat()}")
    if username:
        lines.append(f"**发言人**: {username}")
    lines.append("")

    done_today = [t for t in tasks if t.status == TASK_STATUS_DONE and t.completed_at
                  and datetime.fromisoformat(t.completed_at).date() == today]

    in_progress = [t for t in tasks if t.status == TASK_STATUS_IN_PROGRESS]
    blocked = [t for t in tasks if t.status == TASK_STATUS_BLOCKED]
    todo = [t for t in tasks if t.status == TASK_STATUS_TODO]

    lines.append("### ✅ 已完成")
    if done_today:
        for t in done_today:
            lines.append(f"- [{t.id}] {t.title}")
    else:
        lines.append("- （暂无）")
    lines.append("")

    lines.append("### 🚀 今日计划")
    plan_tasks = in_progress + todo[:3]
    if plan_tasks:
        for t in plan_tasks:
            lines.append(f"- [{t.id}] {t.title}")
    else:
        lines.append("- （无）")
    lines.append("")

    lines.append("### 🚧 阻塞事项")
    if blocked:
        for t in blocked:
            reason = f" - {t.blocked_reason}" if t.blocked_reason else ""
            lines.append(f"- [{t.id}] {t.title}{reason}")
    else:
        lines.append("- （无）")
    lines.append("")

    overdue = [t for t in tasks if t.is_overdue()]
    if overdue:
        lines.append("### ⚠️ 逾期任务")
        for t in overdue:
            lines.append(f"- [{t.id}] {t.title} (截止: {t.due_date})")
        lines.append("")

    return "\n".join(lines)


def generate_markdown_report(tasks: List[Task], title: str = "任务报告") -> str:
    today = date.today()
    lines = []

    lines.append(f"# {title}")
    lines.append(f"> 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    total = len(tasks)
    done_count = sum(1 for t in tasks if t.status == TASK_STATUS_DONE)
    progress_count = sum(1 for t in tasks if t.status == TASK_STATUS_IN_PROGRESS)
    todo_count = sum(1 for t in tasks if t.status == TASK_STATUS_TODO)
    blocked_count = sum(1 for t in tasks if t.status == TASK_STATUS_BLOCKED)
    overdue_count = sum(1 for t in tasks if t.is_overdue())

    lines.append("## 概览")
    lines.append("")
    lines.append(f"| 指标 | 数量 |")
    lines.append(f"|------|------|")
    lines.append(f"| 总任务 | {total} |")
    lines.append(f"| ✅ 已完成 | {done_count} |")
    lines.append(f"| 🚀 进行中 | {progress_count} |")
    lines.append(f"| 📋 待办 | {todo_count} |")
    lines.append(f"| 🚧 阻塞 | {blocked_count} |")
    lines.append(f"| ⚠️ 逾期 | {overdue_count} |")
    lines.append("")

    if total > 0:
        completion_rate = done_count / total * 100
        lines.append(f"**完成率**: {completion_rate:.1f}%")
        lines.append("")

    projects = sorted(set(t.project for t in tasks))
    lines.append("## 按项目分组")
    lines.append("")
    for proj in projects:
        proj_tasks = [t for t in tasks if t.project == proj]
        lines.append(f"### {proj}")
        lines.append("")
        lines.append("| ID | 标题 | 负责人 | 状态 | 截止日期 |")
        lines.append("|----|------|--------|------|----------|")
        for t in sorted(proj_tasks, key=lambda x: x.status):
            status_icon = STATUS_ICONS.get(t.status, "")
            status_name = STATUS_NAMES_CN.get(t.status, t.status)
            assignee = t.assignee or "-"
            due = t.due_date or "-"
            if t.is_overdue():
                due = f"**{due} (逾期)**"
            lines.append(f"| {t.id} | {t.title} | {assignee} | {status_icon} {status_name} | {due} |")
        lines.append("")

    by_status = {
        TASK_STATUS_BLOCKED: [t for t in tasks if t.status == TASK_STATUS_BLOCKED],
        TASK_STATUS_IN_PROGRESS: [t for t in tasks if t.status == TASK_STATUS_IN_PROGRESS],
        TASK_STATUS_TODO: [t for t in tasks if t.status == TASK_STATUS_TODO],
        TASK_STATUS_DONE: [t for t in tasks if t.status == TASK_STATUS_DONE],
    }

    lines.append("## 按状态分组")
    lines.append("")
    for status_key, status_tasks in by_status.items():
        if not status_tasks:
            continue
        icon = STATUS_ICONS.get(status_key, "")
        name = STATUS_NAMES_CN.get(status_key, status_key)
        lines.append(f"### {icon} {name} ({len(status_tasks)})")
        lines.append("")
        for t in status_tasks:
            assignee = f" (@{t.assignee})" if t.assignee else ""
            due = f" - 截止: {t.due_date}" if t.due_date else ""
            lines.append(f"- **[{t.id}]** {t.title}{assignee}{due}")
            if status_key == TASK_STATUS_BLOCKED and t.blocked_reason:
                lines.append(f"  - 阻塞原因: {t.blocked_reason}")
            if t.description:
                lines.append(f"  - {t.description}")
        lines.append("")

    return "\n".join(lines)


def print_stale_warning(tasks: List[Task], days: int = 7):
    if not tasks:
        return
    print(f"\n⚠️  以下任务超过 {days} 天未更新，请关注：")
    for t in tasks:
        days_old = t.days_since_updated()
        print(f"  [{t.id}] {t.title} - {days_old}天未更新 (负责人: {t.assignee or '未分配'})")
