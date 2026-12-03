"""生成报告用的系统结构图与执行循环图。"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

font = font_manager.FontProperties(fname=r"C:\Windows\Fonts\msyh.ttc")

INK = "#17211f"
SOFT = "#4a5a56"
ACCENT = "#0e7a6c"
ACCENT_SOFT = "#e3f3ef"
PAPER = "#faf9f5"
LINE = "#d9ded8"


def box(ax, x, y, w, h, title, body="", fill="#ffffff", edge=LINE, color=INK):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.06",
        linewidth=1.1, edgecolor=edge, facecolor=fill, zorder=2,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h - 0.10, title, ha="center", va="top", fontsize=11.5,
            fontproperties=font, color=color, weight="bold", zorder=3)
    if body:
        ax.text(x + w / 2, y + h - 0.24, body, ha="center", va="top", fontsize=8.8,
                fontproperties=font, color=SOFT, linespacing=1.45, zorder=3)


def arrow(ax, x1, y1, x2, y2, text=""):
    ax.add_patch(FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle="-|>", mutation_scale=12, linewidth=1.2,
        color=ACCENT, shrinkA=2, shrinkB=2, zorder=1,
    ))
    if text:
        ax.text((x1 + x2) / 2 + 0.05, (y1 + y2) / 2 + 0.02, text, fontsize=8,
                fontproperties=font, color=SOFT, ha="left", va="bottom")


def architecture():
    fig, ax = plt.subplots(figsize=(11.2, 5.4), dpi=200)
    ax.set_xlim(0, 11.2)
    ax.set_ylim(0, 5.4)
    ax.axis("off")
    fig.patch.set_facecolor(PAPER)

    box(ax, 3.5, 4.55, 4.2, 0.7, "用户 / Web 聊天界面", "自然语言输入 · 待确认清单 · 工具轨迹面板", fill=ACCENT_SOFT, edge="#b9ded5")
    box(ax, 0.35, 3.25, 3.15, 0.95, "Agent 循环", "LLM 工具调用 或 本地规划器\n最多 6 轮，结果回填", fill="#ffffff")
    box(ax, 3.9, 3.25, 3.0, 0.95, "会话与上下文", "最近对话 · 上一版计划\n待确认队列 · 确认状态机", fill="#ffffff")
    box(ax, 7.35, 3.25, 3.45, 0.95, "确认门禁", "create_task 检查 confirmed\n模型永远不能直接写库", fill="#fff7ea", edge="#eccf9c")
    box(ax, 2.0, 2.05, 7.2, 0.8, "工具注册表 + JSON Schema 校验", "参数类型 / 枚举 / 长度 / 额外参数拒绝 · 异常归一化 · 耗时统计", fill="#f5f7f3")
    box(ax, 0.35, 0.95, 2.45, 0.75, "get_assignments", "作业与截止日期", fill="#ffffff")
    box(ax, 3.0, 0.95, 2.2, 0.75, "get_tasks", "待办与状态", fill="#ffffff")
    box(ax, 5.4, 0.95, 2.2, 0.75, "create_task", "写入（需确认）", fill="#fff7ea", edge="#eccf9c")
    box(ax, 7.8, 0.95, 2.5, 0.75, "search_materials", "选做：本地资料检索", fill="#ffffff")
    box(ax, 0.35, 0.05, 4.55, 0.65, "SQLite：data/study_agent.db", "assignments · tasks", fill="#e9f1ed", edge="#c9ded5")
    box(ax, 5.2, 0.05, 5.1, 0.65, "执行日志：logs/trace.jsonl", "工具参数 · 结果 · 错误 · 耗时", fill="#e9f1ed", edge="#c9ded5")

    arrow(ax, 5.6, 4.55, 5.6, 4.20, "POST /api/chat")
    arrow(ax, 5.6, 4.20, 5.6, 4.55)
    arrow(ax, 2.0, 3.70, 3.90, 3.70, "读取/更新")
    arrow(ax, 5.40, 3.70, 7.35, 3.70, "写操作先入队")
    arrow(ax, 5.6, 3.25, 5.6, 2.85, "调用工具")
    arrow(ax, 3.2, 2.05, 1.6, 1.70)
    arrow(ax, 4.0, 2.05, 4.2, 1.70)
    arrow(ax, 6.5, 2.05, 6.5, 1.70)
    arrow(ax, 8.9, 2.05, 9.0, 1.70)
    arrow(ax, 1.6, 0.95, 1.6, 0.70)
    arrow(ax, 4.2, 0.95, 2.6, 0.70)
    arrow(ax, 6.5, 0.95, 6.8, 0.70)
    arrow(ax, 9.0, 0.95, 8.6, 0.70)

    plt.tight_layout(pad=0.2)
    fig.savefig(OUT / "architecture.png", facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)


def loop():
    fig, ax = plt.subplots(figsize=(9.2, 6.2), dpi=200)
    ax.set_xlim(0, 9.2)
    ax.set_ylim(0, 6.2)
    ax.axis("off")
    fig.patch.set_facecolor(PAPER)

    steps = [
        ("1", "用户输入", "自然语言需求"),
        ("2", "组装上下文", "系统提示 + 最近对话 + 待确认状态"),
        ("3", "模型 / 规划器决策", "选择工具与参数"),
        ("4", "Schema 校验", "非法参数直接拒绝"),
        ("5", "执行真实业务函数", "SQLite 读写，写操作检查 confirmed"),
        ("6", "结果回填", "untrusted 包装，模型继续或作答"),
    ]
    y = 5.55
    for idx, (num, title, body) in enumerate(steps):
        fill = "#fff7ea" if idx in (2, 4) else "#ffffff"
        box(ax, 1.35, y - 0.62, 6.4, 0.62, f"{num}. {title}", body, fill=fill,
            edge="#eccf9c" if idx in (2, 4) else LINE)
        if idx < len(steps) - 1:
            arrow(ax, 4.55, y - 0.62, 4.55, y - 0.95)
        y -= 0.95

    ax.text(0.2, 5.95, "安全分支：写工具未确认 → 暂存 pending → 回答中请求确认 → 用户确认 → 逐项写库",
            fontsize=8.6, fontproperties=font, color="#7a4c0c", va="top",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#fdf2e2", edgecolor="#eccf9c"))
    plt.tight_layout(pad=0.2)
    fig.savefig(OUT / "agent-loop.png", facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    loop()
    print("diagrams written")
