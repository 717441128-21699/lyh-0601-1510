from datetime import datetime, date
from typing import List, Optional, Dict, Any
from collections import defaultdict

from .models import (
    Task, TASK_STATUS_TODO, TASK_STATUS_IN_PROGRESS, TASK_STATUS_DONE,
    TASK_STATUS_BLOCKED, STATUS_NAMES_CN, ACTION_NAMES_CN,
)


STATUS_ICONS = {
    TASK_STATUS_TODO: "\u23ed",
    TASK_STATUS_IN_PROGRESS: "\U0001f680",
    TASK_STATUS_DONE: "\u2705",
    TASK_STATUS_BLOCKED: "\U0001f6a7",
}


def _ts_display(ts: str) -> str:
    try:
        return datetime.fromisoformat(ts).strftime("%m-%d %H:%M")
    except (ValueError, TypeError):
        return ts or "-"


def format_task_line(task: Task, show_project: bool = True) -> str:
    icon = STATUS_ICONS.get(task.status, "?")
    status_name = STATUS_NAMES_CN.get(task.status, task.status)

    parts = [f"{icon} [{task.id}] {task.title}"]

    if show_project:
        parts.append(f"项目:{task.project}")

    if task.assignee:
        parts.append(f"负责人:{task.assignee}")

    created_by = task.created_by or "-"
    updated_by = task.updated_by or "-"
    parts.append(f"创建:{created_by}")
    if updated_by != created_by:
        parts.append(f"最后更新:{updated_by}")

    if task.due_date:
        due_str = task.due_date
        if task.is_overdue():
            due_str = f"\u26a0\ufe0f{due_str}(已逾期)"
        parts.append(f"截止:{due_str}")

    parts.append(f"状态:{status_name}")

    if task.status == TASK_STATUS_BLOCKED and task.blocked_reason:
        parts.append(f"阻塞原因:{task.blocked_reason}")

    return " | ".join(parts)


def print_tasks(tasks: List[Task], title: str = None, show_project: bool = True):
    if title:
        print(f"\n=== {title} ===")
    if not tasks:
        print("  (\u65e0)")
        return
    for task in tasks:
        print(f"  {format_task_line(task, show_project=show_project)}")


def _task_bullet(task: Task, show_assignee: bool = True, show_project: bool = False) -> str:
    extra = []
    if show_project:
        extra.append(f"{{{task.project}}}")
    if show_assignee and task.assignee:
        extra.append(f"@{task.assignee}")
    if task.due_date:
        due = f"\u23f0{task.due_date}"
        if task.is_overdue():
            due = f"\u26a0\ufe0f{task.due_date}(逾期)"
        extra.append(due)
    extra_str = (" " + " ".join(extra)) if extra else ""
    return f"- [{task.id}] {task.title}{extra_str}"


def generate_standup_summary(
    tasks: List[Task],
    username: Optional[str] = None,
    group_by_project: bool = True,
    include_stale: bool = True,
    stale_days: int = 7,
    by_assignee: bool = False,
) -> str:
    today = date.today()
    today_str = today.isoformat()
    lines: List[str] = []

    title = "\u7ad9\u4f1a\u6458\u8981"
    if username:
        title = f"{username} - {title}"
    lines.append(f"## {title} - {today_str}")
    lines.append("")

    done_today = [t for t in tasks if t.status == TASK_STATUS_DONE and t.completed_at
                  and datetime.fromisoformat(t.completed_at).date().isoformat() == today_str]

    in_progress = [t for t in tasks if t.status == TASK_STATUS_IN_PROGRESS]
    blocked = [t for t in tasks if t.status == TASK_STATUS_BLOCKED]
    todo = [t for t in tasks if t.status == TASK_STATUS_TODO]
    overdue = [t for t in tasks if t.is_overdue()]
    stale = [t for t in tasks if t.status != TASK_STATUS_DONE and t.days_since_updated() >= stale_days]

    plan_candidates = in_progress + todo

    def _render_section(heading: str, task_list: List[Task], note: str = None):
        lines.append(heading)
        if task_list:
            for t in task_list:
                lines.append(_task_bullet(t, show_assignee=not username,
                                          show_project=group_by_project is False))
            if note:
                lines.append(f"  > {note}")
        else:
            lines.append("- \uff08\u6682\u65e0\uff09")
        lines.append("")

    if group_by_project and not by_assignee:
        projects = sorted(set(t.project for t in tasks))

        for proj in projects:
            p_done = [t for t in done_today if t.project == proj]
            p_progress = [t for t in in_progress if t.project == proj]
            p_blocked = [t for t in blocked if t.project == proj]
            p_overdue = [t for t in overdue if t.project == proj]
            p_todo = [t for t in todo if t.project == proj]
            p_stale = [t for t in stale if t.project == proj]
            if not any([p_done, p_progress, p_blocked, p_overdue, p_todo, p_stale]):
                continue

            lines.append(f"### \U0001f4c1 {proj}")
            lines.append("")

            if p_done:
                lines.append("**\u2705 \u5df2\u5b8c\u6210**")
                for t in p_done:
                    lines.append(_task_bullet(t, show_assignee=not username))
                lines.append("")

            plan_in = p_progress + p_todo[:3]
            if plan_in:
                lines.append("**\U0001f680 \u4eca\u65e5\u8ba1\u5212**")
                for t in plan_in:
                    lines.append(_task_bullet(t, show_assignee=not username))
                lines.append("")

            if p_blocked:
                lines.append("**\U0001f6a7 \u963b\u585e\u4e8b\u9879**")
                for t in p_blocked:
                    reason = f" \u2014 {t.blocked_reason}" if t.blocked_reason else ""
                    lines.append(_task_bullet(t, show_assignee=not username) + reason)
                lines.append("")

            if p_overdue:
                lines.append("**\u26a0\ufe0f \u903e\u671f\u4efb\u52a1**")
                for t in p_overdue:
                    lines.append(_task_bullet(t, show_assignee=not username))
                lines.append("")

            if include_stale and p_stale:
                lines.append(f"**\u23f3 \u957f\u671f\u672a\u52a8 (>={stale_days}\u5929)**")
                for t in p_stale:
                    days_old = t.days_since_updated()
                    who = f" (@{t.assignee})" if t.assignee else ""
                    lines.append(f"- [{t.id}] {t.title}{who} - {days_old}\u5929\u672a\u66f4\u65b0")
                lines.append("")

    elif by_assignee:
        assignees = sorted(set(t.assignee for t in tasks if t.assignee))
        unassigned = [t for t in tasks if not t.assignee]
        if unassigned:
            assignees.append("(未分配)")

        for who in assignees:
            if who == "(未分配)":
                at = unassigned
            else:
                at = [t for t in tasks if t.assignee == who]

            a_done = [t for t in done_today if t in at]
            a_progress = [t for t in in_progress if t in at]
            a_blocked = [t for t in blocked if t in at]
            a_overdue = [t for t in overdue if t in at]
            a_todo = [t for t in todo if t in at]
            a_stale = [t for t in stale if t in at]
            if not any([a_done, a_progress, a_blocked, a_overdue, a_todo, a_stale]):
                continue

            lines.append(f"### \U0001f464 {who}")
            lines.append("")

            if a_done:
                lines.append("**\u2705 \u5df2\u5b8c\u6210**")
                for t in a_done:
                    lines.append(_task_bullet(t, show_assignee=False,
                                              show_project=True))
                lines.append("")
            plan_in = a_progress + a_todo[:3]
            if plan_in:
                lines.append("**\U0001f680 \u4eca\u65e5\u8ba1\u5212**")
                for t in plan_in:
                    lines.append(_task_bullet(t, show_assignee=False,
                                              show_project=True))
                lines.append("")
            if a_blocked:
                lines.append("**\U0001f6a7 \u963b\u585e\u4e8b\u9879**")
                for t in a_blocked:
                    reason = f" \u2014 {t.blocked_reason}" if t.blocked_reason else ""
                    lines.append(_task_bullet(t, show_assignee=False,
                                              show_project=True) + reason)
                lines.append("")
            if a_overdue:
                lines.append("**\u26a0\ufe0f \u903e\u671f\u4efb\u52a1**")
                for t in a_overdue:
                    lines.append(_task_bullet(t, show_assignee=False,
                                              show_project=True))
                lines.append("")
            if include_stale and a_stale:
                lines.append(f"**\u23f3 \u957f\u671f\u672a\u52a8 (>={stale_days}\u5929)**")
                for t in a_stale:
                    days_old = t.days_since_updated()
                    lines.append(f"- [{t.id}] {t.title} {{{t.project}}} - {days_old}\u5929\u672a\u66f4\u65b0")
                lines.append("")

    else:
        _render_section("### \u2705 \u5df2\u5b8c\u6210", done_today)
        _render_section("### \U0001f680 \u4eca\u65e5\u8ba1\u5212", plan_candidates)
        _render_section("### \U0001f6a7 \u963b\u585e\u4e8b\u9879", blocked,
                        note="\u5982\u6709\u963b\u585e\u539f\u56e0\uff0c\u8bf7\u534f\u52a9\u89e3\u51b3")
        _render_section("### \u26a0\ufe0f \u903e\u671f\u4efb\u52a1", overdue)
        if include_stale:
            _render_section(f"### \u23f3 \u957f\u671f\u672a\u52a8 (>={stale_days}\u5929)", stale)

    lines.append("---")
    stats = (
        f"\u7edf\u8ba1: \u603b\u8ba1 {len(tasks)} | "
        f"\u2705\u5df2\u5b8c\u6210 {len(done_today)} | "
        f"\u8fdb\u884c\u4e2d {len(in_progress)} | "
        f"\u8ba1\u5212 {len(todo)} | "
        f"\u963b\u585e {len(blocked)} | "
        f"\u903e\u671f {len(overdue)}"
    )
    if include_stale:
        stats += f" | \u957f\u671f\u672a\u52a8 {len(stale)}"
    lines.append(f"> {stats}")
    lines.append("")

    return "\n".join(lines)


def generate_markdown_report(
    tasks: List[Task],
    title: str = "\u4efb\u52a1\u62a5\u544a",
    include_history: bool = False,
) -> str:
    today = date.today()
    lines: List[str] = []

    lines.append(f"# {title}")
    lines.append(f"> \u751f\u6210\u65f6\u95f4: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    total = len(tasks)
    done_count = sum(1 for t in tasks if t.status == TASK_STATUS_DONE)
    progress_count = sum(1 for t in tasks if t.status == TASK_STATUS_IN_PROGRESS)
    todo_count = sum(1 for t in tasks if t.status == TASK_STATUS_TODO)
    blocked_count = sum(1 for t in tasks if t.status == TASK_STATUS_BLOCKED)
    overdue_count = sum(1 for t in tasks if t.is_overdue())

    lines.append("## \u6982\u89c8")
    lines.append("")
    lines.append("| \u6307\u6807 | \u6570\u91cf |")
    lines.append("|------|------|")
    lines.append(f"| \u603b\u4efb\u52a1 | {total} |")
    lines.append(f"| \u2705 \u5df2\u5b8c\u6210 | {done_count} |")
    lines.append(f"| \U0001f680 \u8fdb\u884c\u4e2d | {progress_count} |")
    lines.append(f"| \u23ed \u5f85\u529e | {todo_count} |")
    lines.append(f"| \U0001f6a7 \u963b\u585e | {blocked_count} |")
    lines.append(f"| \u26a0\ufe0f \u903e\u671f | {overdue_count} |")
    lines.append("")

    if total > 0:
        completion_rate = done_count / total * 100
        lines.append(f"**\u5b8c\u6210\u7387**: {completion_rate:.1f}%")
        lines.append("")

    lines.append("## \u7ad9\u4f1a\u6458\u8981\uff08\u6309\u9879\u76ee\u5206\u7ec4\uff09")
    lines.append("")
    lines.append(generate_standup_summary(tasks, group_by_project=True, include_stale=True))
    lines.append("")

    lines.append("## \u7ad9\u4f1a\u6458\u8981\uff08\u6309\u8d1f\u8d23\u4eba\u5206\u7ec4\uff09")
    lines.append("")
    lines.append(generate_standup_summary(tasks, by_assignee=True, group_by_project=False,
                                          include_stale=True))
    lines.append("")

    projects = sorted(set(t.project for t in tasks))
    lines.append("## \u6309\u9879\u76ee\u5217\u8868")
    lines.append("")
    for proj in projects:
        proj_tasks = [t for t in tasks if t.project == proj]
        lines.append(f"### {proj}")
        lines.append("")
        lines.append("| ID | \u6807\u9898 | \u8d1f\u8d23\u4eba | \u521b\u5efa\u8005 | \u6700\u540e\u66f4\u65b0\u8005 | \u72b6\u6001 | \u622a\u6b62\u65e5\u671f |")
        lines.append("|----|------|--------|--------|----------|------|----------|")
        for t in sorted(proj_tasks, key=lambda x: x.status):
            status_icon = STATUS_ICONS.get(t.status, "")
            status_name = STATUS_NAMES_CN.get(t.status, t.status)
            assignee = t.assignee or "-"
            due = t.due_date or "-"
            if t.is_overdue():
                due = f"**{due} (\u903e\u671f)**"
            cb = t.created_by or "-"
            ub = t.updated_by or "-"
            lines.append(f"| {t.id} | {t.title} | {assignee} | {cb} | {ub} | "
                         f"{status_icon} {status_name} | {due} |")
        lines.append("")

    by_status = {
        TASK_STATUS_BLOCKED: [t for t in tasks if t.status == TASK_STATUS_BLOCKED],
        TASK_STATUS_IN_PROGRESS: [t for t in tasks if t.status == TASK_STATUS_IN_PROGRESS],
        TASK_STATUS_TODO: [t for t in tasks if t.status == TASK_STATUS_TODO],
        TASK_STATUS_DONE: [t for t in tasks if t.status == TASK_STATUS_DONE],
    }

    lines.append("## \u6309\u72b6\u6001\u5206\u7ec4")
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
            creator = f" \u521b\u5efa\u8005:{t.created_by}" if t.created_by else ""
            updater = f" \u66f4\u65b0\u8005:{t.updated_by}" if t.updated_by and t.updated_by != t.created_by else ""
            due = f" - \u622a\u6b62: {t.due_date}" if t.due_date else ""
            lines.append(f"- **[{t.id}]** {t.title}{assignee}{creator}{updater}{due}")
            if status_key == TASK_STATUS_BLOCKED and t.blocked_reason:
                lines.append(f"  - \u963b\u585e\u539f\u56e0: {t.blocked_reason}")
            if t.description:
                lines.append(f"  - {t.description}")
            if include_history and t.history:
                lines.append("  - \u53d8\u66f4\u5386\u53f2:")
                for h in t.history:
                    ts = _ts_display(h.timestamp)
                    note = f" - {h.note}" if h.note else ""
                    lines.append(f"    - `{ts}` **{h.actor}** \u2192 {h.action}{note}")
                    if h.changes:
                        for field, ch in h.changes.items():
                            frm = ch.get("from", "-") or "\u7a7a"
                            to = ch.get("to", "-") or "\u7a7a"
                            lines.append(f"        - {field}: `{frm}` \u2192 `{to}`")
        lines.append("")

    overdue = [t for t in tasks if t.is_overdue()]
    if overdue:
        lines.append("### \u26a0\ufe0f \u903e\u671f\u4efb\u52a1\u8be6\u60c5")
        lines.append("")
        for t in overdue:
            lines.append(_task_bullet(t, show_project=True))
        lines.append("")

    return "\n".join(lines)


def print_stale_warning(tasks: List[Task], days: int = 7):
    if not tasks:
        return
    print(f"\n\u26a0\ufe0f  \u4ee5\u4e0b\u4efb\u52a1\u8d85\u8fc7 {days} \u5929\u672a\u66f4\u65b0\uff0c\u8bf7\u5173\u6ce8\uff1a")
    for t in tasks:
        days_old = t.days_since_updated()
        who = t.assignee or "\u672a\u5206\u914d"
        updater = t.updated_by or "-"
        print(f"  [{t.id}] {t.title} - {days_old}\u5929\u672a\u66f4\u65b0 "
              f"(\u8d1f\u8d23\u4eba: {who}, \u6700\u540e\u66f4\u65b0: {updater})")


def format_task_history(task: Task) -> str:
    lines: List[str] = []
    lines.append(f"## [{task.id}] {task.title}")
    lines.append("")
    lines.append(f"- **\u9879\u76ee**: {task.project}")
    lines.append(f"- **\u8d1f\u8d23\u4eba**: {task.assignee or '\u672a\u5206\u914d'}")
    lines.append(f"- **\u521b\u5efa\u8005**: {task.created_by or '-'}")
    lines.append(f"- **\u6700\u540e\u66f4\u65b0\u8005**: {task.updated_by or '-'}")
    lines.append(f"- **\u72b6\u6001**: {STATUS_NAMES_CN.get(task.status, task.status)}")
    lines.append(f"- **\u521b\u5efa\u65f6\u95f4**: {_ts_display(task.created_at)}")
    lines.append(f"- **\u6700\u540e\u66f4\u65b0**: {_ts_display(task.updated_at)}")
    if task.due_date:
        flag = " (\u26a0\u903e\u671f)" if task.is_overdue() else ""
        lines.append(f"- **\u622a\u6b62\u65e5\u671f**: {task.due_date}{flag}")
    if task.completed_at:
        lines.append(f"- **\u5b8c\u6210\u65f6\u95f4**: {_ts_display(task.completed_at)}")
    if task.description:
        lines.append(f"- **\u63cf\u8ff0**: {task.description}")
    if task.status == TASK_STATUS_BLOCKED and task.blocked_reason:
        lines.append(f"- **\u963b\u585e\u539f\u56e0**: {task.blocked_reason}")
    lines.append("")
    lines.append("### \u53d8\u66f4\u5386\u53f2")
    lines.append("")
    if not task.history:
        lines.append("- (\u65e0\u53d8\u66f4\u8bb0\u5f55)")
    else:
        action_order = {"create": 0, "start": 1, "edit": 2, "block": 3,
                        "unblock": 4, "done": 5, "delete": 6, "reassign": 7, "synced_from": 8}
        sorted_hist = sorted(
            task.history,
            key=lambda h: (h.timestamp or "", action_order.get(h.action, 99))
        )
        for h in sorted_hist:
            ts = _ts_display(h.timestamp)
            action = ACTION_NAMES_CN.get(h.action, h.action)
            note = f" \u2014 {h.note}" if h.note else ""
            lines.append(f"- `{ts}` **{h.actor}** \u2192 {action}{note}")
            if h.changes:
                for field, ch in h.changes.items():
                    frm = str(ch.get("from", "-") or "\u7a7a")
                    to = str(ch.get("to", "-") or "\u7a7a")
                    lines.append(f"    - {field}: `{frm}` \u2192 `{to}`")
    lines.append("")
    return "\n".join(lines)
