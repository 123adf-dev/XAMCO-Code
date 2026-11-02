"""
XAMCO V4 正式评价指标绘图：紧凑布局与论文配色修订版
最终保留“Figure1A_Core_Metric_Radial_Heatmap.png”  H:\LAB\out-data\out(绘图)\XAMCO_Evaluation_Matrix\draw
输入：
  XAMCO_V4_四模型正式评价指标汇总.xlsx
- 01_核心评价指标
- 02_补充评价指标

输出：
  Figure1A_Core_Metric_Radial_Heatmap.png/.pdf
  Figure2_Supplementary_Metrics_Heatmap.png/.pdf
  FigureS1_Config_RankProfile_Similarity_Matrix.png/.pdf
  plot_data_core.csv
  plot_data_supplementary.csv
  plot_data_config_similarity.csv
  绘图数据核对说明.txt

调整：
1. 删除相对于 C0 的差值图。
2. Figure 1A：四个核心指标对应四个环；压缩中心区域；
   每个模型的 C0-C2 用两侧分界线和外侧弧线括起；
   完整模型名称居中放在对应的分组外侧。
3. 每个指标在每种 Schema 条件下，四个模型中的最大值加粗。
4. 四条指标色标紧凑排列，显示指标名称、短色带和两端数值。
5. Figure 2：使用 cividis 连续配色，统一映射七项补充指标的
   实际分数范围，并根据背景色调整数值文字颜色。
6. Figure S1：正相关使用 viridis 顺序配色；存在负相关时使用
   以零为中心的双色配色。
7. 不修改原始 Excel；所有指标数值均从原表读取。
"""
from __future__ import annotations
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import matplotlib.cm as cm
import seaborn as sns
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap
DEFAULT_EXCEL = Path(
    r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset"
    r"\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold"
    r"\关键字段核查\XAMCO_V4_四模型正式评价指标汇总.xlsx"
)

DEFAULT_OUTPUT_DIR = Path(
    r"H:\LAB\out-data\out(绘图)\XAMCO_Evaluation_Matrix\draw"
)
SHEET_CORE = "01_核心评价指标"
SHEET_SUPP = "02_补充评价指标"
GENERATE_PROFILE_SIMILARITY = True
LEGEND_X = 0.65
LEGEND_WIDTH = 0.225
LEGEND_Y_SHIFT = -0.04
MODEL_LABEL_FONTSIZE = 8.2
CONDITION_LABEL_FONTSIZE = 7.0

MODEL_GROUP_COLORS = [
    "#5488B5",
    "#399887",
    "#C9954D",
    "#927CBD",
]

CONDITION_RING_COLORS = {
    "C0": "#EAF3F8",
    "C1": "#EAF4EE",
    "C2": "#F8EFE5",
}

MODEL_ORDER = [
    "DeepSeek-V4-Pro",
    "Gemini 3.8 Flash",
    "GPT-5.5",
    "Qwen3.8-Max",
]

COND_ORDER = [
    "C0_VOCABULARY",
    "C1_FLAT_SCHEMA",
    "C2_HIERARCHICAL_SCHEMA",
]

COND_SHORT = {
    "C0_VOCABULARY": "C0",
    "C1_FLAT_SCHEMA": "C1",
    "C2_HIERARCHICAL_SCHEMA": "C2",
}

CORE_METRICS = [
    "Precision",
    "Recall",
    "Typed Triple Micro-F1",
    "类型组合符合率",
]

CORE_LABELS = [
    "Precision",
    "Recall",
    "Typed Triple Micro-F1",
    "Type-combination conformity",
]

SUPP_METRICS = [
    "Entity Precision",
    "Entity Recall",
    "Entity Micro-F1",
    "Fact Triple Precision",
    "Fact Triple Recall",
    "Fact Triple Micro-F1",
    "Relation Macro-F1",
]

SUPP_LABELS = [
    "Entity\nPrecision",
    "Entity\nRecall",
    "Entity\nMicro-F1",
    "Fact Triple\nPrecision",
    "Fact Triple\nRecall",
    "Fact Triple\nMicro-F1",
    "Relation\nMacro-F1",
]

ALL_METRICS = CORE_METRICS + SUPP_METRICS

def choose_font() -> str:
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for name in ["Arial", "Liberation Sans", "DejaVu Sans", "Times New Roman"]:
        if name in installed:
            return name
    return "DejaVu Sans"

FONT_NAME = choose_font()

plt.rcParams.update(
    {
        "font.family": FONT_NAME,
        "font.size": 9,
        "axes.unicode_minus": False,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
    }
)

def truncate_cmap(
    cmap_name: str,
    low: float = 0.08,
    high: float = 0.90,
) -> LinearSegmentedColormap:
    base = plt.get_cmap(cmap_name)
    return LinearSegmentedColormap.from_list(
        f"{cmap_name}_publication",
        base(np.linspace(low, high, 256)),
    )

CORE_CMAPS = [
    truncate_cmap("Blues", 0.08, 0.72),
    truncate_cmap("Greens", 0.08, 0.70),
    truncate_cmap("YlOrBr", 0.08, 0.68),
    truncate_cmap("Purples", 0.08, 0.70),
]

SUPP_CMAP = LinearSegmentedColormap.from_list(
    "academic_teal",
    [
        "#F2F7F6",
        "#D3E4E1",
        "#B4D1CC",
        "#92BCB6",
        "#6FA79F",
        "#4D9289",
        "#2E7D72",
    ],
)

SIM_CMAP = LinearSegmentedColormap.from_list(
    "XAMCO_soft_blue",
    [
        "#F8FBFD",
        "#F0F7FA",
        "#E5F1F7",
        "#D8EAF4",
        "#C9E2EF",
        "#B8D9EA",
        "#A5CEE4",
    ],
)

DIVERGING_CMAP = LinearSegmentedColormap.from_list(
    "muted_blue_neutral_orange",
    [
        "#699BC0",
        "#C3DCE9",
        "#F7F8F6",
        "#F0D9CB",
        "#D9A58D",
    ],
)

def save_figure(
    fig: plt.Figure,
    output_stem: Path,
) -> None:
    output_stem.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        output_stem.with_suffix(".png"),
        dpi=600,
        bbox_inches="tight",
        facecolor="white",
    )
    fig.savefig(
        output_stem.with_suffix(".pdf"),
        bbox_inches="tight",
        facecolor="white",
    )
    plt.close(fig)

def text_color_for_background(color) -> str:
    r, g, b = color[:3]
    luminance = 0.299 * r + 0.587 * g + 0.114 * b
    return "#FFFFFF" if luminance < 0.48 else "#24313B"

def tangent_rotation(angle: float) -> float:
    degrees = np.degrees(angle) % 360
    rotation = -degrees
    if 90 < degrees < 270:
        rotation += 180
    return rotation

def draw_gradient_radial_line(
    ax,
    angle: float,
    r_start: float,
    r_end: float,
    base_color: str,
    n_segments: int = 28,
    linewidth: float = 1.05,
) -> None:
    base_rgb = np.array(mcolors.to_rgb(base_color))
    light_rgb = np.array(mcolors.to_rgb("#F6F9FB"))
    radii = np.linspace(r_start, r_end, n_segments + 1)

    for i in range(n_segments):
        t = (i + 0.5) / n_segments
        strength = 0.12 + 0.88 * t
        rgb = light_rgb * (1 - strength) + base_rgb * strength
        segment_color = mcolors.to_hex(rgb)
        ax.plot(
            [angle, angle],
            [radii[i], radii[i + 1]],
            color=segment_color,
            linewidth=linewidth,
            solid_capstyle="butt",
            zorder=8,
        )

def prepare_columns(
    df: pd.DataFrame,
    sheet_name: str,
) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    if "模型" not in df.columns:
        if "报告中的模型标识" in df.columns:
            df["模型"] = df["报告中的模型标识"]
        else:
            raise ValueError(f"工作表“{sheet_name}”缺少模型名称列。")

    if "Schema条件" not in df.columns:
        raise ValueError(f"工作表“{sheet_name}”缺少“Schema条件”列。")

    df["模型"] = df["模型"].astype(str).str.strip()
    df["Schema条件"] = df["Schema条件"].astype(str).str.strip()
    return df

def load_and_validate(
    excel_path: Path,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    if not excel_path.exists():
        raise FileNotFoundError(
            f"找不到正式评价指标工作簿：\n{excel_path}\n"
            "请检查路径，或使用 --excel 指定实际文件。"
        )

    xls = pd.ExcelFile(excel_path)

    for sheet in [SHEET_CORE, SHEET_SUPP]:
        if sheet not in xls.sheet_names:
            raise ValueError(
                f"缺少工作表“{sheet}”。实际工作表：{xls.sheet_names}"
            )

    core = prepare_columns(
        pd.read_excel(excel_path, sheet_name=SHEET_CORE),
        SHEET_CORE,
    )

    supp = prepare_columns(
        pd.read_excel(excel_path, sheet_name=SHEET_SUPP),
        SHEET_SUPP,
    )

    expected_pairs = {
        (model, condition)
        for model in MODEL_ORDER
        for condition in COND_ORDER
    }

    for sheet_name, df, metrics in [
        (SHEET_CORE, core, CORE_METRICS),
        (SHEET_SUPP, supp, SUPP_METRICS),
    ]:
        required = ["模型", "Schema条件", *metrics]
        missing = [col for col in required if col not in df.columns]
        if missing:
            raise ValueError(
                f"工作表“{sheet_name}”缺少列：{missing}\n"
                f"实际列名：{df.columns.tolist()}"
            )

        if len(df) != 12:
            raise ValueError(
                f"工作表“{sheet_name}”应有12行，实际为{len(df)}行。"
            )

        if df.duplicated(["模型", "Schema条件"]).any():
            raise ValueError(f"工作表“{sheet_name}”存在重复配置。")

        actual_pairs = set(
            zip(
                df["模型"].astype(str),
                df["Schema条件"].astype(str),
            )
        )

        if actual_pairs != expected_pairs:
            missing_pairs = sorted(expected_pairs - actual_pairs)
            extra_pairs = sorted(actual_pairs - expected_pairs)
            raise ValueError(
                f"工作表“{sheet_name}”的配置不匹配。\n"
                f"缺少：{missing_pairs}\n"
                f"多出：{extra_pairs}"
            )

        for col in metrics:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            if df[col].isna().any():
                raise ValueError(f"指标“{col}”存在空值或非数值。")
            if not df[col].between(0, 1).all():
                raise ValueError(f"指标“{col}”存在不属于[0,1]的分数。")

    model_dtype = pd.CategoricalDtype(categories=MODEL_ORDER, ordered=True)
    condition_dtype = pd.CategoricalDtype(categories=COND_ORDER, ordered=True)

    for df in [core, supp]:
        df["模型"] = df["模型"].astype(model_dtype)
        df["Schema条件"] = df["Schema条件"].astype(condition_dtype)
        df.sort_values(["模型", "Schema条件"], inplace=True)
        df.reset_index(drop=True, inplace=True)

    return core, supp

def draw_compact_color_scale(
    fig: plt.Figure,
    x: float,
    y: float,
    width: float,
    label: str,
    cmap,
    vmin: float,
    vmax: float,
) -> None:
    fig.text(
        x,
        y + 0.042,
        label,
        fontsize=7.5,
        fontweight="bold",
        ha="left",
        va="bottom",
    )

    cax = fig.add_axes([x, y + 0.019, width, 0.013])
    gradient = np.linspace(0, 1, 256).reshape(1, -1)
    cax.imshow(gradient, aspect="auto", cmap=cmap, interpolation="nearest")
    cax.set_axis_off()

    fig.text(
        x,
        y + 0.001,
        f"{vmin:.4f}",
        fontsize=6.4,
        color="#515D66",
        ha="left",
        va="bottom",
    )

    fig.text(
        x + width,
        y + 0.001,
        f"{vmax:.4f}",
        fontsize=6.4,
        color="#515D66",
        ha="right",
        va="bottom",
    )

def plot_radial_core(
    core: pd.DataFrame,
    output_dir: Path,
) -> None:
    n_segments = len(MODEL_ORDER) * len(COND_ORDER)
    theta = np.linspace(0, 2 * np.pi, n_segments, endpoint=False)
    sector_width = 2 * np.pi / n_segments

    inner_radius = 0.34
    ring_width = 0.48
    ring_gap = 0.025

    outer_radius = (
        inner_radius
        + len(CORE_METRICS) * ring_width
        + (len(CORE_METRICS) - 1) * ring_gap
    )

    condition_ring_bottom = outer_radius + 0.015
    condition_ring_width = 0.22
    condition_label_radius = condition_ring_bottom + condition_ring_width / 2

    bracket_radius = outer_radius + 0.29
    model_label_radius = outer_radius + 0.64
    radius_limit = outer_radius + 1.03

    fig = plt.figure(figsize=(11.0, 7.6), dpi=300)
    ax = fig.add_axes([0.005, 0.035, 0.67, 0.92], projection="polar")

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_ylim(0, radius_limit)
    ax.set_axis_off()

    rows = []
    for model in MODEL_ORDER:
        for condition in COND_ORDER:
            match = core[
                (core["模型"] == model) & (core["Schema条件"] == condition)
            ]
            if len(match) != 1:
                raise ValueError(f"无法唯一匹配配置：{model}, {condition}")
            rows.append(match.iloc[0])

    condition_band_colours = [
        CONDITION_RING_COLORS[COND_SHORT[str(row["Schema条件"])]]
        for row in rows
    ]

    ax.bar(
        theta,
        height=condition_ring_width,
        width=sector_width * 0.965,
        bottom=condition_ring_bottom,
        align="edge",
        color=condition_band_colours,
        edgecolor="white",
        linewidth=0.45,
        antialiased=True,
        zorder=3,
    )

    maxima = {}
    for metric in CORE_METRICS:
        for condition in COND_ORDER:
            scores = core.loc[
                core["Schema条件"] == condition, metric
            ].astype(float)
            maxima[(metric, condition)] = float(scores.max())

    metric_scales = []
    for metric_idx, (metric, label, cmap) in enumerate(
        zip(CORE_METRICS, CORE_LABELS, CORE_CMAPS)
    ):
        vals = np.array([float(row[metric]) for row in rows], dtype=float)
        vmin = float(vals.min())
        vmax = float(vals.max())

        if np.isclose(vmin, vmax):
            norm = mcolors.Normalize(
                vmin=max(0.0, vmin - 1e-6), vmax=min(1.0, vmax + 1e-6)
            )
        else:
            norm = mcolors.Normalize(vmin=vmin, vmax=vmax)

        colors = cmap(norm(vals))
        bottom = inner_radius + metric_idx * (ring_width + ring_gap)

        ax.bar(
            theta,
            height=ring_width,
            width=sector_width * 0.965,
            bottom=bottom,
            align="edge",
            color=colors,
            edgecolor="white",
            linewidth=0.4,
            antialiased=True,
            zorder=2,
        )

        for i, row in enumerate(rows):
            score = float(row[metric])
            condition = str(row["Schema条件"])
            is_max = np.isclose(
                score,
                maxima[(metric, condition)],
                rtol=0,
                atol=1e-12,
            )

            ax.text(
                theta[i] + sector_width / 2,
                bottom + ring_width / 2,
                f"{score:.4f}",
                ha="center",
                va="center",
                fontsize=6.8 if is_max else 6.2,
                fontweight="bold" if is_max else "normal",
                color="#273746",
                clip_on=True,
                zorder=4,
            )

        metric_scales.append(
            {
                "label": label,
                "cmap": cmap,
                "vmin": vmin,
                "vmax": vmax,
            }
        )

    for model_idx in range(len(MODEL_ORDER)):
        start_angle = model_idx * len(COND_ORDER) * sector_width
        end_angle = (model_idx + 1) * len(COND_ORDER) * sector_width

        arc_angles = np.linspace(start_angle + 0.012, end_angle - 0.012, 80)
        ax.plot(
            arc_angles,
            np.full_like(arc_angles, bracket_radius),
            color="#71818D",
            linewidth=0.85,
            zorder=6,
        )

        center_angle = (start_angle + end_angle) / 2
        ax.text(
            center_angle,
            model_label_radius,
            MODEL_ORDER[model_idx],
            rotation=tangent_rotation(center_angle),
            rotation_mode="anchor",
            ha="center",
            va="center",
            fontsize=MODEL_LABEL_FONTSIZE,
            fontweight="bold",
            color="#263746",
            clip_on=False,
            zorder=9,
        )

    line_offset = sector_width * 0.018
    for boundary_idx in range(len(MODEL_ORDER)):
        boundary_angle = boundary_idx * len(COND_ORDER) * sector_width
        previous_model_idx = (boundary_idx - 1) % len(MODEL_ORDER)
        next_model_idx = boundary_idx

        draw_gradient_radial_line(
            ax=ax,
            angle=boundary_angle - line_offset,
            r_start=inner_radius - 0.035,
            r_end=bracket_radius,
            base_color=MODEL_GROUP_COLORS[previous_model_idx],
        )
        draw_gradient_radial_line(
            ax=ax,
            angle=boundary_angle + line_offset,
            r_start=inner_radius - 0.035,
            r_end=bracket_radius,
            base_color=MODEL_GROUP_COLORS[next_model_idx],
        )

    for i, row in enumerate(rows):
        condition = str(row["Schema条件"])
        short_condition = COND_SHORT[condition]
        angle = theta[i] + sector_width / 2

        ax.text(
            angle,
            condition_label_radius,
            short_condition,
            rotation=tangent_rotation(angle),
            rotation_mode="anchor",
            ha="center",
            va="center",
            fontsize=CONDITION_LABEL_FONTSIZE,
            fontweight="bold",
            color="#38515F",
            clip_on=False,
            zorder=10,
        )

    fig.text(
        LEGEND_X,
        0.845 + LEGEND_Y_SHIFT,
        "Core evaluation metrics",
        fontsize=9.1,
        fontweight="bold",
        ha="left",
    )

    scale_y_positions = [0.735, 0.615, 0.495, 0.375]
    for item, y in zip(metric_scales, scale_y_positions):
        draw_compact_color_scale(
            fig=fig,
            x=LEGEND_X,
            y=y + LEGEND_Y_SHIFT,
            width=LEGEND_WIDTH,
            label=item["label"],
            cmap=item["cmap"],
            vmin=item["vmin"],
            vmax=item["vmax"],
        )

    save_figure(
        fig,
        output_dir / "Figure1A_Core_Metric_Radial_Heatmap",
    )

def plot_supplementary(
    supp: pd.DataFrame,
    output_dir: Path,
) -> None:
    supp.to_csv(
        output_dir / "plot_data_supplementary.csv",
        index=False,
        encoding="utf-8-sig",
    )

    values = supp[SUPP_METRICS].astype(float)
    array = values.to_numpy(dtype=float)

    vmin = float(np.min(array))
    vmax = float(np.max(array))

    if np.isclose(vmin, vmax):
        vmin = max(0.0, vmin - 1e-6)
        vmax = min(1.0, vmax + 1e-6)

    norm = mcolors.Normalize(vmin=vmin, vmax=vmax)

    row_labels = [
        f"{str(model)}  |  {COND_SHORT[str(condition)]}"
        for model, condition in zip(supp["模型"], supp["Schema条件"])
    ]

    fig, ax = plt.subplots(figsize=(11.8, 6.5), dpi=300)

    sns.heatmap(
        values,
        ax=ax,
        cmap=SUPP_CMAP,
        norm=norm,
        annot=False,
        linewidths=0.45,
        linecolor="white",
        xticklabels=SUPP_LABELS,
        yticklabels=row_labels,
        cbar=False,
        square=False,
    )

    for i in range(array.shape[0]):
        for j in range(array.shape[1]):
            score = array[i, j]
            face_color = SUPP_CMAP(norm(score))
            ax.text(
                j + 0.5,
                i + 0.5,
                f"{score:.4f}",
                ha="center",
                va="center",
                fontsize=7.6,
                color=text_color_for_background(face_color),
                zorder=4,
            )

    scalar_map = cm.ScalarMappable(norm=norm, cmap=SUPP_CMAP)
    scalar_map.set_array([])

    colorbar = fig.colorbar(
        scalar_map,
        ax=ax,
        fraction=0.025,
        pad=0.018,
        shrink=0.76,
    )

    ticks = np.linspace(vmin, vmax, 3)
    colorbar.set_ticks(ticks)
    colorbar.set_ticklabels([f"{x:.3f}" for x in ticks])
    colorbar.set_label("Score", fontsize=8, labelpad=6)
    colorbar.ax.tick_params(labelsize=7, length=2)
    colorbar.outline.set_linewidth(0.4)

    ax.set_title(
        "Supplementary evaluation metrics across models and Schema conditions",
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )

    ax.set_xlabel("")
    ax.set_ylabel("")

    ax.tick_params(axis="x", labelrotation=0, labelsize=7.3, length=0, pad=6)
    ax.tick_params(axis="y", labelrotation=0, labelsize=7.1, length=0)

    for y in [3, 6, 9]:
        ax.hlines(
            y,
            *ax.get_xlim(),
            colors="#6F7F8C",
            linewidth=0.85,
            zorder=5,
        )

    fig.tight_layout()
    save_figure(
        fig,
        output_dir / "Figure2_Supplementary_Metrics_Heatmap",
    )

def plot_config_similarity(
    core: pd.DataFrame,
    supp: pd.DataFrame,
    output_dir: Path,
) -> pd.DataFrame:
    core_use = core[["模型", "Schema条件", *CORE_METRICS]].copy()
    supp_use = supp[["模型", "Schema条件", *SUPP_METRICS]].copy()

    merged = pd.merge(
        core_use,
        supp_use,
        on=["模型", "Schema条件"],
        how="inner",
        validate="one_to_one",
    )

    merged.sort_values(["模型", "Schema条件"], inplace=True)
    merged.reset_index(drop=True, inplace=True)

    config_labels = [
        f"{str(model)}\n{COND_SHORT[str(condition)]}"
        for model, condition in zip(merged["模型"], merged["Schema条件"])
    ]

    feature_matrix = merged[ALL_METRICS].astype(float)
    corr = feature_matrix.T.corr(method="spearman")

    corr.index = config_labels
    corr.columns = config_labels

    corr.to_csv(
        output_dir / "plot_data_config_similarity.csv",
        encoding="utf-8-sig",
    )

    data = corr.to_numpy(dtype=float)
    n = len(corr)

    off_mask = ~np.eye(n, dtype=bool)
    off_diagonal = data[off_mask]
    off_diagonal = off_diagonal[np.isfinite(off_diagonal)]

    if len(off_diagonal) == 0:
        raise ValueError("相似性矩阵不存在有效的非对角线值。")

    data_min = float(off_diagonal.min())
    data_max = float(off_diagonal.max())
    has_negative = data_min < 0

    if has_negative:
        cmap = DIVERGING_CMAP
        norm = mcolors.TwoSlopeNorm(vmin=-1, vcenter=0, vmax=1)
        colorbar_ticks = [-1, -0.5, 0, 0.5, 1]
    else:
        cmap = SIM_CMAP
        color_min = min(data_min, 0.99)
        norm = mcolors.Normalize(vmin=color_min, vmax=1.0)
        colorbar_ticks = [color_min, (color_min + 1.0) / 2, 1.0]

    fig = plt.figure(figsize=(13.0, 11.3), dpi=300)
    ax = fig.add_axes([0.295, 0.265, 0.595, 0.655])

    ax.set_xlim(-0.5, n - 0.5)
    ax.set_ylim(n - 0.5, -0.5)
    ax.set_aspect("equal")

    for i in range(n):
        for j in range(n):
            value = data[i, j]

            if not np.isfinite(value):
                ax.add_patch(
                    plt.Rectangle(
                        (j - 0.5, i - 0.5),
                        1,
                        1,
                        facecolor="#ECEFF2",
                        edgecolor="white",
                        linewidth=0.45,
                    )
                )
                continue

            face_color = cmap(norm(value))

            if i > j:
                if has_negative:
                    size_strength = abs(value)
                else:
                    denominator = data_max - data_min
                    if np.isclose(denominator, 0):
                        size_strength = 0.5
                    else:
                        size_strength = np.clip(
                            (value - data_min) / denominator, 0, 1
                        )

                bubble_size = 50 + 490 * size_strength

                ax.scatter(
                    j,
                    i,
                    s=bubble_size,
                    color=face_color,
                    edgecolors="#526571",
                    linewidths=0.35,
                    alpha=0.88,
                    zorder=3,
                )
            else:
                ax.add_patch(
                    plt.Rectangle(
                        (j - 0.5, i - 0.5),
                        1,
                        1,
                        facecolor=face_color,
                        edgecolor="white",
                        linewidth=0.45,
                        zorder=1,
                    )
                )

                ax.text(
                    j,
                    i,
                    f"{value:.2f}",
                    ha="center",
                    va="center",
                    fontsize=6.5,
                    color=text_color_for_background(face_color),
                    zorder=4,
                )

    ax.set_xticks(range(n))
    ax.set_yticks(range(n))

    ax.set_xticklabels(
        config_labels,
        rotation=45,
        ha="right",
        rotation_mode="anchor",
        fontsize=6.6,
    )
    ax.set_yticklabels(config_labels, rotation=0, fontsize=6.6)
    ax.tick_params(axis="both", which="both", length=0, pad=3)

    for spine in ax.spines.values():
        spine.set_visible(False)

    cax = fig.add_axes([0.915, 0.405, 0.017, 0.36])
    scalar_map = cm.ScalarMappable(norm=norm, cmap=cmap)
    scalar_map.set_array([])

    cb = fig.colorbar(scalar_map, cax=cax)
    cb.set_ticks(colorbar_ticks)
    cb.set_ticklabels([f"{x:.2f}" for x in colorbar_ticks])
    cb.set_label("Spearman's ρ", fontsize=8, labelpad=7)
    cb.ax.tick_params(labelsize=6.8, length=2)
    cb.outline.set_linewidth(0.4)

    fig.suptitle(
        "Rank-profile similarity among model–Schema configurations",
        fontsize=10.8,
        fontweight="bold",
        y=0.968,
    )
    fig.text(
        0.295,
        0.048,
        "Spearman's ρ across 11 evaluation indicators.",
        fontsize=7.2,
        color="#52616B",
        ha="left",
    )

    save_figure(
        fig,
        output_dir / "FigureS1_Config_RankProfile_Similarity_Matrix",
    )

    print(
        "Configuration similarity range: "
        f"{np.nanmin(data):.4f} to {np.nanmax(data):.4f}"
    )

    return corr

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate XAMCO V4 Figure 1A core metrics radial heatmap."
    )
    parser.add_argument(
        "--excel",
        type=Path,
        default=DEFAULT_EXCEL,
        help="正式评价指标Excel路径。",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="图件和核对文件输出目录。",
    )

    args = parser.parse_args()

    excel_path = args.excel
    output_dir = args.output_dir

    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Input workbook: {excel_path}")
    print(f"Output directory: {output_dir}")
    print(f"Font: {FONT_NAME}")

    core, _ = load_and_validate(excel_path)

    core.to_csv(
        output_dir / "plot_data_core.csv",
        index=False,
        encoding="utf-8-sig",
    )

    plot_radial_core(core, output_dir)

    notes = [
        "XAMCO V4 Figure 1A: Core Metrics Radial Heatmap",
        "",
        "1. Data source:",
        f"   Workbook: {excel_path}",
        f"   Worksheet: {SHEET_CORE}",
        "   The original workbook is not modified.",
        "",
        "2. Figure design:",
        "   Four concentric rings represent the four core metrics.",
        "   Each model group contains three consecutive sectors:",
        "   C0, C1 and C2.",
        "   Gradient double lines and outer arcs indicate model groups.",
        "   Full model names are placed outside their corresponding groups.",
        "   Condition labels use pastel backgrounds.",
        "   Bold values indicate the maximum among the four models",
        "   within the same Schema condition for each metric.",
        "   Each metric ring uses its own observed score range.",
        "",
        "3. Metric interpretation:",
        "   Type-combination conformity refers to the observed",
        "   subject-type/relation/object-type combinations in",
        "   the fixed automatic reference graph. It is not",
        "   a complete OWL-compliance rate.",
        "",
        "4. Output:",
        "   Figure1A_Core_Metric_Radial_Heatmap.png",
        "   Figure1A_Core_Metric_Radial_Heatmap.pdf",
        "   plot_data_core.csv",
        "   绘图数据核对说明.txt",
    ]

    (output_dir / "绘图数据核对说明.txt").write_text(
        "\n".join(notes),
        encoding="utf-8",
    )

    print("\nValidation passed.")
    print(f"Core rows: {len(core)}")
    print("\nGenerated files:")

    outputs = [
        "Figure1A_Core_Metric_Radial_Heatmap.png",
        "Figure1A_Core_Metric_Radial_Heatmap.pdf",
        "plot_data_core.csv",
        "绘图数据核对说明.txt",
    ]

    for filename in outputs:
        print(f"  - {output_dir / filename}")

    print("\nFinished. Only Figure 1A was generated.")

if __name__ == "__main__":
    main()


'''
Input workbook: H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查\XAMCO_V4_四模型正式评价指标汇总.xlsx
Output directory: H:\LAB\out-data\out(绘图)\XAMCO_Evaluation_Matrix\draw
Font: Arial

Validation passed.
Core rows: 12

Generated files:
  - H:\LAB\out-data\out(绘图)\XAMCO_Evaluation_Matrix\draw\Figure1A_Core_Metric_Radial_Heatmap.png
  - H:\LAB\out-data\out(绘图)\XAMCO_Evaluation_Matrix\draw\Figure1A_Core_Metric_Radial_Heatmap.pdf
  - H:\LAB\out-data\out(绘图)\XAMCO_Evaluation_Matrix\draw\plot_data_core.csv
  - H:\LAB\out-data\out(绘图)\XAMCO_Evaluation_Matrix\draw\绘图数据核对说明.txt

Finished. Only Figure 1A was generated.

'''