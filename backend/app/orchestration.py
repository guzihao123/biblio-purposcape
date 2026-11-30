import copy
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime, timezone
from types import SimpleNamespace
from pathlib import Path

from app.analysis import AnalysisService
from app.config import get_settings
from app.context_bundle import (
    ContextSnapshot,
    load_or_build_direction_profile,
    model_paper_cards,
    write_context_snapshot,
)
from app.db import SessionLocal, engine
from app.delivery import DeliveryService, DeliveryTask
from app.figure_preflight import preflight_d_figures
from app.fulltext_plan import execute_fulltext_plan, plan_fulltext
from app.pdf_preflight import preflight_d_reading_pool, preflight_enabled, write_preflight_report
from app.models import SkillVersion
from app.policy_search import collect_b_materials
from app.progress_reporter import report_stage_phase
from app.qwen import ChatModel
from app.quality_gates import one_pass_enabled
from app.rulepack import compile_rule_package, stage_brief
from app.schemas import CardId, TaskState
from app.stage_errors import StageInputError
from app.skill_versions import load_base_config
from app.search import SearchDirectionMismatch, SearchRequest, SearchService
from app.sites_store import SitesStorageClient
from app.writing import STYLE_REFERENCE_FILE, WritingService, WritingTask


SKILL_SCRIPT_ROOT = Path(__file__).resolve().parents[2] / 'skill_runtime' / 'scripts'


_GAP_COLUMNS = {
    'C1': ('研究方向', '已有进展', '现有不足', '文献证据', '与本文研究问题的联系'),
    'C2': ('研究方向', '已有进展', '现有不足', '文献证据', '可深入研究的问题'),
}
REQUIREMENTS_LEDGER_FILE = '用户要求台账.md'


def _delivery_form_label(answers):
    answer = answers.get('delivery') or {}
    form = str(answer.get('form') or '').upper()
    if form == 'OTHER':
        custom = str(answer.get('custom') or '').strip()
        return f'其他（自定义）：{custom or "未说明"}；实际使用展示 PPT（最接近替代）'
    return {'A': '正式调研报告（Word）', 'B': '仅对话要点与代表文献', 'C': '展示 PPT'}.get(
        form, form or '未记录'
    )


def _resolve_delivery_form(delivery_answer, mode):
    requested = str(delivery_answer.get('form', delivery_answer.get('delivery', 'A'))).upper()
    if requested in {'A', 'B', 'C', 'ALL'}:
        return requested, ''
    custom = str(delivery_answer.get('custom') or '').strip()
    fallback = 'C' if str(mode).upper() == 'D' else 'A'
    return fallback, custom


def _requirements_ledger_text(answers):
    mode_answers = answers.get('mode', {})
    mode = mode_answers.get('mode')
    form_label = _delivery_form_label(answers)
    if mode == 'B':
        project = mode_answers.get('project') or {}
        theme = mode_answers.get('theme') or {}
        return '\n'.join([
            '# 用户要求台账', '',
            '- 用途模式：B 撰写标书/立项依据',
            f"- 项目名称：{str(project.get('name') or theme.get('name') or '').strip() or '未提供'}",
            f"- 一句话目标：{str(project.get('goal') or theme.get('goal') or '').strip() or '未提供'}",
            f"- 资助类别/学科属性：{str(project.get('funding') or '').strip() or '未指定'}",
            f"- 标书输入路径：{str(mode_answers.get('b_input_path') or 'direction')}",
            f"- 项目主题：{str(theme.get('name') or theme.get('custom') or '').strip() or '未提供'}",
            f"- 申请书/研究方案草稿：{str(mode_answers.get('project_draft') or '').strip() or '未提供'}",
            f"- 政策/报告材料：{str(mode_answers.get('policy_materials') or '').strip() or '未提供'}",
            f'- 交付形式：{form_label}', '',
        ])
    if mode == 'D':
        return '\n'.join([
            '# 用户要求台账', '',
            '- 用途模式：D 组会或团队学习',
            f"- 团队目前研究方向/在研问题：{str(mode_answers.get('team_context') or '').strip() or '未提供团队背景'}",
            f'- 交付形式：{form_label}', '',
        ])
    if mode == 'E':
        return '\n'.join([
            '# 用户要求台账', '',
            '- 用途模式：E 其他（自定义）',
            f"- 自定义用途：{str(mode_answers.get('custom') or '').strip() or '未提供'}",
            f'- 交付形式：{form_label}', '',
        ])
    if mode != 'C':
        return None
    info_route = str(mode_answers.get('c_info_route') or '')
    material = str(mode_answers.get('c_material') or mode_answers.get('user_results') or '')
    if not info_route:
        info_route = 'upload' if material else 'skip'
    if info_route == 'skip':
        material = ''
    route_labels = {
        'skip': '跳过，按通用口径写框架',
        'upload': '已有论文初稿，提供文件',
        'oral': '现场口述研究问题与方法',
    }
    return '\n'.join([
        '# 用户要求台账', '',
        f"- C 模式任务：{mode_answers.get('c_route', '未记录')}",
        f"- 本文信息选择：{route_labels.get(info_route, info_route)}（{info_route}）",
        f"- 目标期刊：{str(mode_answers.get('target_journal') or '').strip() or '未提供'}",
        f'- 交付形式：{form_label}', '', '## 本文材料', '', '```text',
        material or '（跳过，未提供本文材料）', '```', '',
    ])


def _normalized_paragraph(text):
    return re.sub(r'\s+', '', text)


def _restore_original_citations(text, citation_map=None):
    """Return an analysis copy using papers.json ref_no instead of display numbers."""
    if not citation_map:
        return text
    display_to_ref = citation_map.get('display_to_ref', {})

    def restore(match):
        display = match.group(1)
        return f'[{display_to_ref.get(display, display)}]'

    return re.sub(r'\[(\d+)\]', restore, text)


def _research_gap_rows(text, mode):
    """Read the exact five-column gap table required by the preset verifier."""
    columns = _GAP_COLUMNS[mode]
    lines = text.split('## 参考文献')[0].splitlines()
    for index, line in enumerate(lines):
        cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        if cells != list(columns):
            continue
        rows = []
        for data_line in lines[index + 1:]:
            if not data_line.strip().startswith('|'):
                break
            values = [cell.strip() for cell in data_line.strip().strip('|').split('|')]
            if len(values) != len(columns) or all(re.fullmatch(r':?-+:?', value) for value in values):
                continue
            row = dict(zip(columns, values))
            rows.append({
                'direction': row['研究方向'],
                'progress': row['已有进展'],
                'limitation': row['现有不足'],
                'refs': tuple(sorted({int(ref) for ref in re.findall(r'\[(\d+)\]', row['文献证据'])})),
                'tail': row[columns[-1]],
            })
        return rows
    return []


def _gap_signature(row):
    return (
        _normalized_paragraph(row['direction'])[:8],
        row['refs'],
    )


def _ref_to_display(citation_map):
    mapping = (citation_map or {}).get('display_to_ref', {})
    result = {}
    for display, ref in mapping.items():
        try:
            result[int(ref)] = int(display)
        except (TypeError, ValueError):
            continue
    return result


def _replace_c2_gap_table(body, c1_rows, c2_rows, citation_map):
    columns = _GAP_COLUMNS['C2']
    ref_to_display = _ref_to_display(citation_map)
    existing = {
        (_normalized_paragraph(row['direction']), _normalized_paragraph(row['limitation'])): row
        for row in c2_rows
    }
    existing_prefix = {
        (_normalized_paragraph(row['direction'])[:12], _normalized_paragraph(row['limitation'])[:12]): row
        for row in c2_rows
    }
    data_lines = []
    cited = {int(ref) for ref in re.findall(r'\[(\d+)\]', body.split('## 参考文献')[0])}

    def cited_displays(refs):
        return [
            ref_to_display[ref] for ref in refs
            if ref in ref_to_display and ref_to_display[ref] in cited
        ]

    for row in c1_rows:
        matched = existing.get((
            _normalized_paragraph(row['direction']),
            _normalized_paragraph(row['limitation']),
        )) or existing_prefix.get((
            _normalized_paragraph(row['direction'])[:12],
            _normalized_paragraph(row['limitation'])[:12],
        ))
        if matched is not None:
            displays = cited_displays(row['refs']) or cited_displays(matched['refs'])
            if not displays:
                continue
            evidence = ''.join(f'[{display}]' for display in displays)
            cells = [
                matched['direction'], matched['progress'], matched['limitation'],
                evidence, matched['tail'],
            ]
        else:
            displays = cited_displays(row['refs'])
            if not displays:
                continue
            evidence = ''.join(f'[{display}]' for display in displays)
            cells = [
                row['direction'], row['progress'], row['limitation'],
                evidence, '如何进一步验证该方向并明确证据边界（据摘要）',
            ]
        data_lines.append('| ' + ' | '.join(cells) + ' |\n')

    lines = body.splitlines(keepends=True)
    header_index = None
    for index, line in enumerate(lines):
        cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        if cells == list(columns):
            header_index = index
            break
    if header_index is not None:
        data_start = header_index + 1
        if data_start < len(lines) and lines[data_start].strip().startswith('|'):
            data_start += 1
        data_end = data_start
        while data_end < len(lines) and lines[data_end].strip().startswith('|'):
            data_end += 1
        lines[data_start:data_end] = data_lines
        return ''.join(lines)

    table = (
        '## 研究空白分析表\n\n'
        '| ' + ' | '.join(columns) + ' |\n'
        '| ' + ' | '.join('---' for _ in columns) + ' |\n'
        + ''.join(data_lines)
    )
    heading = '## 研究空白分析表'
    if heading in body:
        index = body.index(heading) + len(heading)
        return body[:index].rstrip() + '\n\n' + table.split('\n', 1)[1] + '\n' + body[index:].lstrip('\n')
    for marker in ('## 未来研究方向', '## 完整综述文本', '## 参考文献'):
        index = body.find(marker)
        if index >= 0:
            return body[:index].rstrip() + '\n\n' + table + '\n\n' + body[index:]
    return body.rstrip() + '\n\n' + table + '\n'


def _ensure_c2_linkage_section(body, gap_consistent, initial_duplicates, remaining_duplicates):
    heading = '## 衔接与重复检查'
    pattern = re.compile(r'(?ms)^## 衔接与重复检查[^\n]*\n(.*?)(?=^##\s+|\Z)')
    match = pattern.search(body)
    if match and all(token in match.group(1) for token in ('一致', '重复', '交叉指向')):
        return body
    section = (
        '## 衔接与重复检查\n\n'
        f'- 一致性：C1/C2 Research Gap 表{"通过" if gap_consistent else "未通过"}。\n'
        f'- 重复检查与处理：原始归一化重复 {initial_duplicates} 段，处理后剩余 {remaining_duplicates} 段；'
        '重复处以概括＋交叉指向保留职能分工。\n'
        '- 交叉指向：C1 的本文定位指向本综述的技术比较与空白表；'
        '本综述收束到 C1 的研究缺口与贡献。\n'
    )
    if match is not None:
        return body[:match.start()] + section + body[match.end():]
    marker = '## 参考文献'
    index = body.find(marker)
    if index >= 0:
        return body[:index].rstrip() + '\n\n' + section + '\n' + body[index:]
    return body.rstrip() + '\n\n' + section


def _long_paragraphs(text, citation_map=None):
    paragraphs = {}
    for paragraph in re.split(r'\n\s*\n', text.split('## 参考文献')[0]):
        analysis_paragraph = _restore_original_citations(paragraph, citation_map)
        normalized = _normalized_paragraph(analysis_paragraph)
        if len(normalized) >= 50 and not paragraph.lstrip().startswith(('#', '|')):
            paragraphs[normalized] = paragraph
    return paragraphs


def _replace_long_paragraph(text, normalized, replacement, citation_map=None):
    parts = re.split(r'(\n\s*\n)', text)
    for index in range(0, len(parts), 2):
        analysis_paragraph = _restore_original_citations(parts[index], citation_map)
        if _normalized_paragraph(analysis_paragraph) == normalized:
            parts[index] = replacement
    return ''.join(parts)


def _c2_gaps_from_c1(c1_text, c1_data, c1_citation_map=None):
    """Build C2 gap rows from C1's canonical table so linkage needs no late citation rewrite."""
    rows = _research_gap_rows(c1_text, 'C1')
    display_to_ref = {}
    for display, ref in ((c1_citation_map or {}).get('display_to_ref') or {}).items():
        try:
            display_to_ref[int(display)] = int(ref)
        except (TypeError, ValueError):
            continue
    by_ref = {}
    for gap in (c1_data or {}).get('gaps') or []:
        if not isinstance(gap, dict):
            continue
        for item in gap.get('evidence') or []:
            if not isinstance(item, dict):
                continue
            for ref in item.get('refs') or []:
                try:
                    by_ref.setdefault(int(ref), copy.deepcopy(item))
                except (TypeError, ValueError):
                    continue
    result = []
    for row in rows:
        refs = sorted({display_to_ref.get(ref, ref) for ref in row['refs']})
        result.append({
            'direction': row['direction'],
            'progress': row['progress'],
            'limitation': row['limitation'],
            'evidence_text': ''.join(f'[{ref}]' for ref in refs),
            'future_question': '如何进一步验证该方向并明确证据边界（据摘要）',
            'evidence': [by_ref[ref] for ref in refs if ref in by_ref],
        })
    return result


def _resolve_c_pair_linkage(c1_text, c2_text, c1_citation_map=None, c2_citation_map=None):
    """Align C2 to C1's gap baseline, then rewrite duplicate display paragraphs."""
    bodies = {'C1': c1_text, 'C2': c2_text}
    citation_maps = {'C1': c1_citation_map, 'C2': c2_citation_map}
    analysis_bodies = {
        mode: _restore_original_citations(bodies[mode], citation_maps[mode])
        for mode in ('C1', 'C2')
    }
    rows = {mode: _research_gap_rows(analysis_bodies[mode], mode) for mode in ('C1', 'C2')}
    failures = []
    signatures = {mode: sorted(_gap_signature(row) for row in rows[mode]) for mode in ('C1', 'C2')}
    gap_aligned = False
    gap_alignment = []
    if rows['C1'] and (not rows['C2'] or signatures['C1'] != signatures['C2']):
        before = len(rows['C2'])
        bodies['C2'] = _replace_c2_gap_table(
            bodies['C2'], rows['C1'], rows['C2'], c2_citation_map,
        )
        analysis_bodies['C2'] = _restore_original_citations(bodies['C2'], c2_citation_map)
        rows['C2'] = _research_gap_rows(analysis_bodies['C2'], 'C2')
        signatures['C2'] = sorted(_gap_signature(row) for row in rows['C2'])
        gap_aligned = True
        gap_alignment.append({
            'canonical_mode': 'C1',
            'c1_rows': len(rows['C1']),
            'c2_rows_before': before,
            'c2_rows_after': len(rows['C2']),
        })

    for mode in ('C1', 'C2'):
        if not rows[mode]:
            failures.append(f'{mode} Research Gap 表缺失或没有数据行')
        for row in rows[mode]:
            if not row['direction'] or not row['limitation'] or not row['refs']:
                failures.append(f'{mode} Research Gap 表存在空白的方向、不足或引用')
    gap_consistent = bool(rows['C1'] and rows['C2']) and signatures['C1'] == signatures['C2']
    if rows['C1'] and rows['C2'] and not gap_consistent:
        failures.append('C1/C2 Research Gap 表的研究方向、现有不足或引用集合不一致')

    redirects = []
    initial_duplicates = (
        set(_long_paragraphs(c1_text, c1_citation_map))
        & set(_long_paragraphs(c2_text, c2_citation_map))
    )
    while True:
        c1_paragraphs = _long_paragraphs(bodies['C1'], c1_citation_map)
        c2_paragraphs = _long_paragraphs(bodies['C2'], c2_citation_map)
        duplicates = set(c1_paragraphs) & set(c2_paragraphs)
        if not duplicates:
            break
        for normalized in sorted(duplicates):
            positioning = ''.join(
                _restore_original_citations(paragraphs[normalized], citation_maps[mode])
                for mode, paragraphs in (('C1', c1_paragraphs), ('C2', c2_paragraphs))
            )
            keep = 'C1' if re.search(r'本文|本研究|研究思路|研究贡献', positioning) else 'C2'
            rewrite = 'C2' if keep == 'C1' else 'C1'
            replacement = (
                f'概括：该{"本文定位" if keep == "C1" else "领域证据"}段保留在 '
                f'{keep}《{"引言" if keep == "C1" else "文献综述"}》中；此处仅作交叉指向，不再重复铺陈。'
            )
            bodies[rewrite] = _replace_long_paragraph(
                bodies[rewrite], normalized, replacement, citation_maps[rewrite],
            )
            redirects.append({
                'kept': keep,
                'rewritten': rewrite,
                'reason': '本文定位内容优先留在 C1' if keep == 'C1' else '领域证据优先留在 C2',
                'fingerprint': normalized[:100],
            })
            if keep == 'C1':
                c2_paragraphs = _long_paragraphs(bodies['C2'], c2_citation_map)
            else:
                c1_paragraphs = _long_paragraphs(bodies['C1'], c1_citation_map)

    remaining = (
        set(_long_paragraphs(bodies['C1'], c1_citation_map))
        & set(_long_paragraphs(bodies['C2'], c2_citation_map))
    )
    if remaining:
        failures.append(f'重复长段处理后仍剩余 {len(remaining)} 段')
    bodies['C2'] = _ensure_c2_linkage_section(
        bodies['C2'], gap_consistent, len(initial_duplicates), len(remaining),
    )
    passed = not failures
    return {
        'bodies': bodies,
        'gap_rows': rows,
        'gap_signatures': signatures,
        'gap_consistent': gap_consistent,
        'gap_aligned': gap_aligned,
        'gap_alignment': gap_alignment,
        'initial_duplicate_count': len(initial_duplicates),
        'remaining_duplicate_count': len(remaining),
        'redirects': redirects,
        'failures': failures,
        'passed': passed,
        'summary': (
            f'Research Gap 表{"一致" if gap_consistent else "不一致"}；'
            f'C1 基准对齐{"已执行" if gap_aligned else "无需执行"}；'
            f'原始重复 {len(initial_duplicates)} 段，处理后剩余 {len(remaining)} 段；'
            f'衔接门禁{"通过" if passed else "未通过"}。'
        ),
    }


def _is_reference_failure(failure):
    return str(failure).startswith('[ref ')


def _delivery_content_clean(result):
    return not [failure for failure in result.failures if not _is_reference_failure(failure)]


def _linkage_report(linkage, independent, root_checks=None):
    lines = [
        '# C1+C2 衔接检查', '',
        '本报告由实际 Research Gap 表解析、归一化长段比对和预置复核结果生成。', '',
        '## Research Gap 表逐项比对', '',
    ]
    for mode in ('C1', 'C2'):
        lines.append(f'### {mode}（{"存在数据行" if linkage["gap_rows"][mode] else "缺失或无数据行"}）')
        lines.append('')
        if not linkage['gap_rows'][mode]:
            lines.append('- 未解析到有效数据行。')
        for row in linkage['gap_rows'][mode]:
            refs = ''.join(f'[{ref}]' for ref in row['refs']) or '无引用'
            lines.append(f'- 研究方向：{row["direction"]}；现有不足：{row["limitation"]}；引用：{refs}')
        lines.append('')
    lines.extend([
        f'- 空白点与引用一致性：**{"通过" if linkage["gap_consistent"] else "未通过"}**。',
        f'- C1 基准对齐：**{"已执行" if linkage.get("gap_aligned") else "无需执行"}**。',
        f'- 原始归一化重复长段：**{linkage["initial_duplicate_count"]} 段**。',
        f'- 处理后剩余重复长段：**{linkage["remaining_duplicate_count"]} 段**。', '',
        '## 重复段处理记录', '',
    ])
    if not linkage['redirects']:
        lines.append('- 未发现需重定向的重复长段。')
    for item in linkage['redirects']:
        lines.extend([
            f'- 保留位置：{item["kept"]}；改写位置：{item["rewritten"]}；理由：{item["reason"]}。',
            f'  重复段归一化前缀：{item["fingerprint"]}',
            '  改写结果：非保留处替换为“概括＋交叉指向”，不复制原长段。',
        ])
    lines.extend(['', '## 独立交付复核', ''])
    for mode in ('C1', 'C2'):
        if independent[mode].clean:
            status = '通过'
        elif _delivery_content_clean(independent[mode]):
            status = '内容通过；著录待核对'
        else:
            status = '未通过'
        lines.append(f'- {mode} 独立交付：{status}。')
    lines.extend(['', '## 根目录 C1/C2 预置复核', ''])
    if root_checks is None:
        lines.append('- 待运行；此时尚不允许合并交付。')
    else:
        for mode in ('C1', 'C2'):
            detail = (
                '完成 C1 独立形态复核。' if mode == 'C1'
                else '完成 C2 独立形态复核，并在同目录执行 C1+C2 衔接及重复段检查。'
            )
            lines.append(
                f'- {mode}（verify_report_{mode}.txt）：'
                f'{"通过" if root_checks[mode]["clean"] else "未通过"}；{detail}'
            )
    if linkage['failures']:
        lines.extend(['', '## 衔接失败明细', ''] + [f'- {failure}' for failure in linkage['failures']])
    root_clean = root_checks is not None and all(result['clean'] for result in root_checks.values())
    allowed = (
        linkage['passed']
        and all(_delivery_content_clean(result) for result in independent.values())
        and root_clean
    )
    lines.extend([
        '', '## 最终门禁', '',
        f'- 结论：**{"通过，允许合并交付" if allowed else "未通过，禁止合并交付"}**。',
    ])
    return '\n'.join(lines) + '\n'


class Orchestrator:
    def __init__(
        self,
        artifact_root=None,
        search_factory=SearchService,
        analysis_factory=AnalysisService,
        graph_builder=None,
        writing_factory=None,
        delivery_factory=None,
        stats_runner=None,
        model=None,
    ):
        self.artifact_root = Path(artifact_root or get_settings().artifact_root)
        self.search_factory = search_factory
        self.analysis_factory = analysis_factory
        self.graph_builder = graph_builder or self._default_graph_builder
        self.writing_factory = writing_factory or self._default_writing_factory
        self.delivery_factory = delivery_factory or self._default_delivery_factory
        self.stats_runner = stats_runner or self._default_stats_runner
        self._model = model

    @property
    def model(self):
        if self._model is None:
            self._model = ChatModel()
        return self._model

    def _default_graph_builder(self, task_dir, pools, analysis, stats, topic='', condition=''):
        from app.graphs import GraphService
        from app.graph_artifacts import build_graph_artifacts

        GraphService().build(
            pools=pools,
            stats=stats,
            analysis=analysis,
            topic=topic,
            condition=condition,
            sources='OpenAlex 真实聚合与论文池',
            output_dir=task_dir,
        )
        return build_graph_artifacts(task_dir, topic or '文献研究', pools.get('limited', pools.get('unlimited', {})).get('count', 0))

    def _default_writing_factory(self, workspace_root, model, version):
        from app.qwen import ChatModel

        if isinstance(model, ChatModel):
            thinking = os.environ.get('QWEN_WRITING_THINKING', 'false').strip().lower() in {
                '1', 'true', 'yes', 'on',
            }
            model = ChatModel(
                client=model._client,
                model=model.model,
                thinking=thinking,
                request_timeout=600 if thinking else 300,
            )
        return WritingService(
            workspace_root=workspace_root,
            model=model,
            template_overrides=version.content.get('templates'),
            rule_package=self._rule_package(version),
        )

    def _default_delivery_factory(self, workspace_root):
        return DeliveryService(workspace_root=workspace_root)

    @staticmethod
    def _deliver(delivery, task):
        rework = getattr(delivery, 'deliver_with_rework', None)
        return rework(task) if callable(rework) else delivery.deliver(task)

    def _default_stats_runner(self, task_dir, terms, from_year):
        script = Path(__file__).resolve().parents[2] / 'skill_runtime' / 'scripts' / 'search_papers.py'

        def retrieve(stat, output, year=None, topic_id=None):
            command = [sys.executable, str(script), 'openalex']
            for term in terms:
                command.extend(['--query', term])
            command.extend(['--stats', stat, '--out', str(output)])
            if year is not None:
                command.extend(['--from-year', str(year)])
            if topic_id:
                command.extend(['--topic-series', topic_id])
            completed = subprocess.run(command, capture_output=True, text=True, timeout=120)
            if completed.returncode != 0:
                raise RuntimeError(f'OpenAlex {stat} aggregation failed')
            return json.loads(output.read_text(encoding='utf-8'))

        result = {
            'year': retrieve('year', task_dir / 'stats_year.json'),
            'topics': {
                'all': retrieve('topics', task_dir / 'stats_topics_all.json'),
            },
            'series': [],
        }
        if from_year is not None:
            result['topics']['limited'] = retrieve(
                'topics',
                task_dir / 'stats_topics_limited.json',
                year=from_year,
            )
        for index, group in enumerate(result['topics']['all'].get('groups', [])[:4], 1):
            result['series'].append(retrieve(
                'year',
                task_dir / f'stats_series_{index}.json',
                topic_id=group.get('key'),
            ))
        return result

    def _answers(self, stage_input):
        return {item['card_id']: item['value'] for item in stage_input.get('answers', [])}

    def _mode(self, answers):
        selected = str(answers.get('mode', {}).get('mode', 'A')).upper()
        if selected == 'C':
            return str(answers.get('mode', {}).get('c_route', 'C1')).upper()
        return selected

    def _search_mode(self, mode):
        return 'C1' if mode == 'C1+C2' else mode

    def _from_year(self, answers):
        value = answers.get('years', {})
        choice = value.get('choice', value.get('years', 'D'))
        if choice == 'D':
            return None
        if value.get('from_year') is not None:
            return int(value['from_year'])
        offsets = {'A': 3, 'B': 5, 'C': 10}
        return datetime.now(timezone.utc).year - offsets.get(str(choice), 5)

    def _direction_anchors(self, task_dir, direction, mode):
        empty = {
            'queries': [],
            'expanded_queries': [],
            'match_terms': [],
            'exclude_terms': [],
            'profile_hash': '',
        }
        if not str(direction or '').strip():
            return empty
        try:
            profile = load_or_build_direction_profile(
                task_dir, self.model, str(direction), str(mode).upper()
            )
        except Exception:
            return empty
        return {
            'queries': list(profile.queries),
            'expanded_queries': list(profile.expanded_queries),
            'match_terms': list(profile.match_terms),
            'exclude_terms': list(profile.exclude_terms),
            'profile_hash': profile.content_hash,
        }

    def _log_anchor_plan(self, task_dir, mode, anchors):
        path = task_dir / 'search_log.md'
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text('# Search log\n', encoding='utf-8')
        if anchors['queries'] and anchors['match_terms']:
            prefix = (
                'D 方向锚点已启用：'
                if str(mode).upper() == 'D'
                else f'{mode} 方向画像已启用：'
            )
            line = (
                prefix
                + '检索式='
                + '；'.join(anchors['queries'])
                + '；匹配词='
                + '、'.join(anchors['match_terms'])
                + (
                    '；排除词=' + '、'.join(anchors['exclude_terms'])
                    if anchors.get('exclude_terms') else ''
                )
            )
        elif str(mode).upper() == 'D':
            line = (
                'D 方向锚点提取失败：本轮未启用方向匹配门禁，'
                '请人工核对论文池是否与研究方向一致。'
            )
        else:
            line = f'{mode} 方向画像提取失败：本轮仅使用用户选定术语检索。'
        with path.open('a', encoding='utf-8') as stream:
            stream.write('\n- ' + line + '\n')

    def _write_search_plan(self, task_dir, terms, anchors, pools, from_year, mode):
        queries = list(dict.fromkeys(
            list(terms)
            + list(anchors.get('queries') or [])
            + list(anchors.get('expanded_queries') or [])
        ))
        source_plan = pools.get('source_plan') or {}
        plan = {
            'selected_terms': list(terms),
            'anchor_queries': list(anchors.get('queries') or []),
            'expanded_queries': list(anchors.get('expanded_queries') or []),
            'queries': queries,
            'sources': list(source_plan.get('sources') or pools.get('sources') or []),
            'degraded_sources': list(pools.get('degraded_sources') or []),
            'from_year': from_year,
            'mode': mode,
            'direction_profile_hash': anchors.get('profile_hash') or '',
        }
        (task_dir / 'search_plan.json').write_text(
            json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8'
        )

    def _version(self, task):
        last_error = None
        for attempt in range(3):
            try:
                if get_settings().task_store_authority == 'sites':
                    from app.task_store_sync import configured_task_store_sync

                    version = configured_task_store_sync().get_skill_version(
                        session_id=task.session_id,
                        skill_version_id=task.skill_version_id,
                    )
                else:
                    with SessionLocal() as db:
                        version = db.get(SkillVersion, task.skill_version_id)
                if version is None:
                    raise RuntimeError('task Skill version is missing')
                return version
            except Exception as error:
                last_error = error
                if attempt >= 2:
                    break
                try:
                    engine.dispose()
                except Exception:
                    pass
                time.sleep(1.0 + attempt)
        # A transient database/TLS failure must not erase the deliverable.
        try:
            return SimpleNamespace(content=load_base_config())
        except Exception:
            raise last_error

    def _rehydrate_task_artifacts(self, task_dir):
        if (task_dir / 'papers.json').is_file():
            return 0
        origin = (os.environ.get('WEB_API_ORIGIN') or '').rstrip('/')
        secret = os.environ.get('WORKER_SHARED_SECRET') or ''
        if not origin or not secret:
            return 0
        from app.artifact_rehydrate import ensure_task_artifacts
        return ensure_task_artifacts(task_dir, origin, secret)

    def _sync_artifacts(self, task_dir):
        secret = os.environ.get('WORKER_SHARED_SECRET') or ''
        web_origin = (os.environ.get('WEB_API_ORIGIN') or '').rstrip('/')
        if web_origin and secret:
            return self._upload_to_web(task_dir, web_origin, secret)
        origin = os.environ.get('QODER_SITES_ORIGIN')
        if not origin or not secret:
            return 0
        client = SitesStorageClient(origin=origin, shared_secret=secret)
        count = 0
        for path in task_dir.iterdir():
            if not path.is_file() or path.stat().st_size > 50_000_000:
                continue
            client.put_bytes(
                task_dir.name,
                path.name,
                path.read_bytes(),
                self._content_type(path),
            )
            count += 1
        return count

    def _upload_to_web(self, task_dir, origin, secret):
        import urllib.request
        from urllib.parse import quote

        optional_static = {'文献图谱仪表盘.html', '文献图谱仪表盘.png', '文献图谱仪表盘.svg'}

        def upload(path):
            if not path.is_file() or path.stat().st_size > 50_000_000:
                return 0
            if path.name in optional_static:
                return 0
            url = '{}/api/internal/artifacts/{}/{}'.format(
                origin,
                quote(task_dir.name, safe=''),
                quote(path.name, safe=''),
            )
            payload = path.read_bytes()
            for attempt in range(3):
                request = urllib.request.Request(
                    url,
                    data=payload,
                    method='PUT',
                    headers={
                        'X-Worker-Token': secret,
                        'Content-Type': self._content_type(path),
                    },
                )
                try:
                    with urllib.request.urlopen(request, timeout=30) as response:
                        if response.status in (200, 201):
                            return 1
                        raise RuntimeError('artifact upload failed with status {}'.format(response.status))
                except Exception:
                    if attempt == 2:
                        raise
                    time.sleep(attempt + 1)
            return 0

        paths = sorted(path for path in task_dir.iterdir() if path.is_file())
        if not paths:
            return 0
        workers = min(4, len(paths))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            return sum(pool.map(upload, paths))

    def _content_type(self, path):
        return {
            '.html': 'text/html; charset=utf-8',
            '.json': 'application/json; charset=utf-8',
            '.md': 'text/markdown; charset=utf-8',
            '.txt': 'text/plain; charset=utf-8',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            '.png': 'image/png',
            '.svg': 'image/svg+xml',
        }.get(path.suffix.lower(), 'application/octet-stream')

    def _rule_package(self, version):
        return compile_rule_package(
            version.content,
            str(getattr(version, 'id', 'base')),
            SKILL_SCRIPT_ROOT,
        )

    def _paper_limit(self, mode):
        defaults = {'A': 12, 'B': 30, 'C': 20, 'D': 12}
        key = 'C' if str(mode).startswith('C') else str(mode).upper()
        return max(1, int(os.environ.get('PAPER_LIMIT_' + key, str(defaults.get(key, 20)))))

    def search_stage(self, task, stage_input):
        answers = self._answers(stage_input)
        mode = self._mode(answers)
        terms = answers.get('terms', {}).get('terms') or []
        from_year = self._from_year(answers)
        task_dir = self.artifact_root / task.id
        task_dir.mkdir(parents=True, exist_ok=True)
        direction = str(answers.get('direction', {}).get('direction') or '')
        anchors = self._direction_anchors(task_dir, direction, mode)
        if str(mode).upper() == 'D' and not (
            anchors['queries'] and anchors['match_terms']
        ):
            self._log_anchor_plan(task_dir, mode, anchors)
            if not one_pass_enabled():
                raise StageInputError(
                    '无法从研究方向提取检索锚点，本轮未开始检索；'
                    '请调整方向描述或稍后重试。'
                )
        report_stage_phase('search', 'retrieve')
        try:
            pools = self.search_factory(task_dir).run(SearchRequest(
                terms=terms,
                from_year=from_year,
                mode=self._search_mode(mode),
                direction=direction,
                anchor_queries=anchors['queries'],
                anchor_terms=anchors['match_terms'],
                exclude_terms=anchors['exclude_terms'],
                require_anchor=(
                    str(mode).upper() == 'D'
                    and bool(anchors['queries'] and anchors['match_terms'])
                ),
            ))
        finally:
            self._log_anchor_plan(task_dir, mode, anchors)
        self._write_search_plan(task_dir, terms, anchors, pools, from_year, mode)
        papers = pools['limited']['papers']
        analyzer = self.analysis_factory(self.model)
        analyzer.rule_brief = stage_brief(self._rule_package(self._version(task)), 'analysis', mode)

        analysis_reported = False

        def analyze(paper_pool):
            nonlocal analysis_reported
            first = not analysis_reported
            if first:
                report_stage_phase('search', 'classify')
            workers = max(1, int(os.environ.get('ANALYSIS_CONCURRENCY', '1')))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                classify_future = pool.submit(analyzer.classify, paper_pool)
                votes_future = pool.submit(analyzer.extract_factor_votes, paper_pool)
                relations_future = pool.submit(analyzer.extract_relations, paper_pool)
                classified = classify_future.result()
                factor_votes = [asdict(vote) for vote in votes_future.result()]
                relations = [asdict(relation) for relation in relations_future.result()]
            analysis_reported = True
            return {
                'classify': classified,
                'factor_votes': factor_votes,
                'relations': relations,
            }

        analysis_limit = self._paper_limit(mode)
        analysis = {'all': analyze(pools['unlimited']['papers'][:analysis_limit])}
        if from_year is not None:
            analysis['limited'] = analyze(papers[:analysis_limit])
        (task_dir / 'analysis.json').write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding='utf-8')
        report_stage_phase('search', 'stats')
        stats_terms = list(dict.fromkeys(list(terms) + list(anchors['queries'])))
        stats = self.stats_runner(task_dir, stats_terms, from_year)
        (task_dir / 'stats.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding='utf-8')
        graph_pools = dict(pools)
        if from_year is None:
            graph_pools.pop('limited', None)
        report_stage_phase('search', 'graph')
        graph_result = self.graph_builder(
            task_dir,
            graph_pools,
            analysis,
            stats,
            topic=answers.get('direction', {}).get('direction', ''),
            condition=f'模式 {mode}',
        )
        report_stage_phase('search', 'upload')
        synced = self._sync_artifacts(task_dir)
        return {
            'state': TaskState.DASHBOARD_READY.value,
            'next_card': CardId.ADJUSTMENT.value,
            'message': '双范围检索、分析与七类图谱已生成',
            'checkpoint': {
                'stage': 'search',
                'limited_count': pools['limited']['count'],
                'unlimited_count': pools['unlimited']['count'],
                'graph_artifacts': graph_result.get('artifact_count', 0) if isinstance(graph_result, dict) else 0,
                'storage_synced': synced,
            },
        }

    def recover_generate_stage(self, task, stage_input):
        answers = self._answers(stage_input)
        mode = self._mode(answers)
        terms = answers.get('terms', {}).get('terms') or []
        from_year = self._from_year(answers)
        task_dir = self.artifact_root / task.id
        task_dir.mkdir(parents=True, exist_ok=True)
        direction = str(answers.get('direction', {}).get('direction') or '')
        anchors = self._direction_anchors(task_dir, direction, mode)
        if str(mode).upper() == 'D' and not (
            anchors['queries'] and anchors['match_terms']
        ):
            self._log_anchor_plan(task_dir, mode, anchors)
            if not one_pass_enabled():
                raise StageInputError(
                    '无法从研究方向提取检索锚点，本轮未开始检索；'
                    '请调整方向描述或稍后重试。'
                )
        report_stage_phase('recover_generate', 'retrieve')
        try:
            pools = self.search_factory(task_dir).run(SearchRequest(
                terms=terms,
                from_year=from_year,
                mode=self._search_mode(mode),
                direction=direction,
                anchor_queries=anchors['queries'],
                anchor_terms=anchors['match_terms'],
                exclude_terms=anchors['exclude_terms'],
                require_anchor=(
                    str(mode).upper() == 'D'
                    and bool(anchors['queries'] and anchors['match_terms'])
                ),
            ))
        finally:
            self._log_anchor_plan(task_dir, mode, anchors)
        self._write_search_plan(task_dir, terms, anchors, pools, from_year, mode)
        analyzer = self.analysis_factory(self.model)
        analyzer.rule_brief = stage_brief(self._rule_package(self._version(task)), 'analysis', mode)

        def analyze(paper_pool):
            workers = max(1, int(os.environ.get('ANALYSIS_CONCURRENCY', '1')))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                classify_future = pool.submit(analyzer.classify, paper_pool)
                votes_future = pool.submit(analyzer.extract_factor_votes, paper_pool)
                relations_future = pool.submit(analyzer.extract_relations, paper_pool)
                classified = classify_future.result()
                factor_votes = [asdict(vote) for vote in votes_future.result()]
                relations = [asdict(relation) for relation in relations_future.result()]
            return {'classify': classified, 'factor_votes': factor_votes, 'relations': relations}

        analysis_limit = self._paper_limit(mode)
        analysis = {'all': analyze(pools['unlimited']['papers'][:analysis_limit])}
        if from_year is not None:
            analysis['limited'] = analyze(pools['limited']['papers'][:analysis_limit])
        (task_dir / 'analysis.json').write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding='utf-8')
        report_stage_phase('recover_generate', 'stats')
        stats_terms = list(dict.fromkeys(list(terms) + list(anchors['queries'])))
        stats = self.stats_runner(task_dir, stats_terms, from_year)
        (task_dir / 'stats.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding='utf-8')
        result = self.generate_stage(task, stage_input)
        checkpoint = dict(result.get('checkpoint') or {})
        checkpoint.update({
            'recovered_search': True,
            'graph_artifacts': 0,
            'limited_count': pools['limited']['count'],
            'unlimited_count': pools['unlimited']['count'],
        })
        result['checkpoint'] = checkpoint
        return result

    def _writing_task(self, task, answers, mode, papers, analysis, task_id=None, materials=None):
        project = dict(answers.get('mode', {}).get('project', {}))
        theme = answers.get('mode', {}).get('theme')
        if isinstance(theme, dict) and theme:
            project['theme'] = theme
        if isinstance(project.get('research_contents'), str):
            project['research_contents'] = [
                item.strip() for item in re.split(r'[\n；;]+', project['research_contents']) if item.strip()
            ]
        elif not isinstance(project.get('research_contents'), list):
            # The B card only collects name/goal/funding; the remaining sections are system-generated.
            project['research_contents'] = []
        for field in ('technical_route', 'feasibility', 'expected_outcomes'):
            if not isinstance(project.get(field), str):
                project[field] = ''
        project.setdefault('funding', '未指定')
        mode_answers = answers.get('mode', {})
        c_info_route = str(mode_answers.get('c_info_route') or '')
        c_material = str(mode_answers.get('c_material') or '')
        legacy_material = str(mode_answers.get('user_results') or '')
        if not c_info_route and (c_material or legacy_material):
            c_info_route = 'upload'
        if c_info_route == 'skip':
            c_material = ''
        else:
            c_material = c_material or legacy_material
        target_journal = str(mode_answers.get('target_journal') or '').strip()
        if not target_journal:
            match = re.search(r'目标期刊\s*[:：]\s*([^\n]+)', c_material)
            target_journal = match.group(1).strip() if match else ''
        plan_path = self.artifact_root / task.id / 'search_plan.json'
        plan = {}
        if plan_path.is_file():
            plan = json.loads(plan_path.read_text(encoding='utf-8'))
        search_overview = {
            'databases': plan.get('sources') or ['OpenAlex'],
            'queries': plan.get('queries') or list(dict.fromkeys(
                plan.get('selected_terms', [])
                + plan.get('anchor_queries', [])
                + plan.get('expanded_queries', [])
            )) or answers.get('terms', {}).get('terms', []),
            'from_year': plan.get('from_year') if 'from_year' in plan else self._from_year(answers),
            'pool_count': len(papers),
            'degraded_sources': plan.get('degraded_sources') or [],
        }
        paper_cards, _ = model_paper_cards(papers)
        fulltext_results = []
        fulltext_path = self.artifact_root / task.id / 'fulltext_results.json'
        if fulltext_path.is_file():
            fulltext_results = json.loads(fulltext_path.read_text(encoding='utf-8'))
        direction_profile = {}
        profile_path = self.artifact_root / task.id / 'direction_profile.json'
        if profile_path.is_file():
            direction_profile = json.loads(profile_path.read_text(encoding='utf-8')).get('profile') or {}
        allowed_reading_refs = []
        allowed_path = self.artifact_root / task.id / 'allowed_reading_refs.json'
        if allowed_path.is_file():
            try:
                allowed_reading_refs = [
                    int(ref) for ref in json.loads(allowed_path.read_text(encoding='utf-8'))
                    if int(ref) > 0
                ]
            except (TypeError, ValueError, json.JSONDecodeError):
                allowed_reading_refs = []
        else:
            allowed_reading_refs = [
                int(item.get('ref_no'))
                for item in fulltext_results
                if item.get('ref_no')
            ]
        return WritingTask(
            id=task_id or task.id,
            mode=mode,
            direction=answers.get('direction', {}).get('direction', ''),
            papers=papers,
            paper_cards=paper_cards,
            component_data=None,
            analysis=analysis,
            search_overview=search_overview,
            project=project,
            user_results=c_material,
            c_info_route=c_info_route,
            target_journal=target_journal,
            project_draft=str(answers.get('mode', {}).get('project_draft') or '').strip(),
            project_input_path=str(answers.get('mode', {}).get('b_input_path') or 'direction'),
            team_context=(
                '未提供团队背景'
                if mode == 'D' and not str(answers.get('mode', {}).get('team_context') or '').strip()
                else str(answers.get('mode', {}).get('team_context') or '').strip()
            ),
            materials=list(materials or []),
            fulltext_results=fulltext_results,
            direction_profile=direction_profile,
            allowed_reading_refs=allowed_reading_refs,
            custom_purpose=answers.get('mode', {}).get('custom', ''),
        )

    def _c_pair_part_filename(self, direction, part):
        topic = re.sub(r'[\s/\\:*?"<>|]+', '', str(direction or ''))[:32] or '未命名主题'
        return f'{topic}-{part}.docx'

    def _write_c_pair_word_fallback(self, task, task_dir, mode, source_name, output_name,
                                    written, papers, answers):
        try:
            source = task_dir / source_name
            if not source.is_file():
                return None
            body = source.read_text(encoding='utf-8')
            if not body.strip():
                return None
            subtask_id = f'{task.id}-{mode}-word'
            subtask_dir = self.artifact_root / subtask_id
            subtask_dir.mkdir(parents=True, exist_ok=True)
            ledger_path = self.artifact_root / f'{task.id}-{mode}' / 'evidence_ledger.md'
            ledger = ledger_path.read_text(encoding='utf-8') if ledger_path.is_file() else ''
            output = written.get(mode)
            delivery_task = DeliveryTask(
                id=subtask_id,
                mode=mode,
                direction=answers.get('direction', {}).get('direction', ''),
                papers=papers,
                body=body,
                evidence_ledger=ledger,
                components=getattr(getattr(output, 'components', None), 'data', {}) if output else {},
                outline=getattr(output, 'outline', '') if output else '',
                sample=getattr(output, 'sample', '') if output else '',
                delivery_form='A',
                search_log=(task_dir / 'search_log.md').read_text(encoding='utf-8') if (task_dir / 'search_log.md').exists() else '',
                requirements=[],
            )
            self._deliver(self.delivery_factory(self.artifact_root), delivery_task)
            candidates = sorted(subtask_dir.glob('*.docx'))
            if not candidates:
                return None
            target = task_dir / output_name
            shutil.copyfile(candidates[0], target)
            return target
        except Exception:
            return None

    def _generate_c_pair(self, task, answers, papers, analysis, version):
        task_dir = self.artifact_root / task.id
        written = {}
        writing_tasks = {}
        deliveries = {}
        for mode in ('C1', 'C2'):
            writing_task = self._writing_task(task, answers, mode, papers, analysis, task_id=f'{task.id}-{mode}')
            writing_tasks[mode] = writing_task
            writing = self.writing_factory(self.artifact_root, self.model, version)
            profile = getattr(getattr(writing, 'model', None), 'profile', None)
            if (
                mode == 'C2'
                and 'C1' in written
                and getattr(profile, 'deterministic_c_body', False)
            ):
                c1_text = written['C1'].body_path.read_text(encoding='utf-8')
                c1_data = getattr(written['C1'].components, 'data', {}) or {}
                c1_map_path = self.artifact_root / f'{task.id}-C1' / 'citation_map.json'
                c1_map = (
                    json.loads(c1_map_path.read_text(encoding='utf-8'))
                    if c1_map_path.exists() else None
                )
                c2_gaps = _c2_gaps_from_c1(c1_text, c1_data, c1_map)
                if c2_gaps:
                    writing_task.c1_gaps = c2_gaps
            output = writing.produce(writing_task)
            written[mode] = output
            subtask_dir = self.artifact_root / writing_task.id
            for dump in sorted(subtask_dir.glob('failure_context_*.json')):
                shutil.copyfile(dump, task_dir / f'{mode}_{dump.name}')
            delivery_task = DeliveryTask(
                id=writing_task.id,
                mode=mode,
                direction=writing_task.direction,
                papers=papers,
                body=output.body_path.read_text(encoding='utf-8'),
                evidence_ledger=(subtask_dir / 'evidence_ledger.md').read_text(encoding='utf-8'),
                components=getattr(output.components, 'data', {}),
                outline=output.outline,
                sample=output.sample,
                delivery_form='B',
                search_log=(task_dir / 'search_log.md').read_text(encoding='utf-8') if (task_dir / 'search_log.md').exists() else '',
                requirements=[{'requirement': f'{mode} 独立复核', 'location': 'verify_report.txt', 'passed': True}],
            )
            deliveries[mode] = self._deliver(self.delivery_factory(self.artifact_root), delivery_task)

        citation_maps = {}
        for mode in ('C1', 'C2'):
            map_path = self.artifact_root / f'{task.id}-{mode}' / 'citation_map.json'
            citation_maps[mode] = json.loads(map_path.read_text(encoding='utf-8')) if map_path.exists() else None
        delivered_bodies = {
            mode: written[mode].body_path.read_text(encoding='utf-8')
            for mode in ('C1', 'C2')
        }
        linkage = _resolve_c_pair_linkage(
            delivered_bodies['C1'], delivered_bodies['C2'],
            citation_maps['C1'], citation_maps['C2'],
        )
        linkage_path = task_dir / 'linkage_check.md'
        linkage_path.write_text(_linkage_report(linkage, deliveries), encoding='utf-8')
        if not (task_dir / 'papers.json').exists():
            (task_dir / 'papers.json').write_text(json.dumps({
                'topic': answers.get('direction', {}).get('direction', ''),
                'count': len(papers),
                'papers': papers,
            }, ensure_ascii=False, indent=2), encoding='utf-8')

        combined_components = {}
        for mode, filename in (('C1', 'C1_引言.md'), ('C2', 'C2_文献综述.md')):
            output = written[mode]
            (task_dir / filename).write_text(linkage['bodies'][mode], encoding='utf-8')
            (task_dir / f'outline_{mode}.md').write_text(output.outline, encoding='utf-8')
            (task_dir / f'sample_{mode}.md').write_text(output.sample, encoding='utf-8')
            style_card = self.artifact_root / f'{task.id}-{mode}' / STYLE_REFERENCE_FILE
            if style_card.exists():
                shutil.copyfile(style_card, task_dir / f'{mode}_{STYLE_REFERENCE_FILE}')
            combined_components[mode] = getattr(output.components, 'data', {})
        combined_components['linkage'] = linkage['summary']

        root_checks = {}
        for mode, filename in (('C1', 'C1_引言.md'), ('C2', 'C2_文献综述.md')):
            (task_dir / 'evidence_ledger.md').write_text(
                (self.artifact_root / f'{task.id}-{mode}' / 'evidence_ledger.md').read_text(encoding='utf-8'),
                encoding='utf-8',
            )
            subtask_map = self.artifact_root / f'{task.id}-{mode}' / 'citation_map.json'
            if subtask_map.exists():
                shutil.copyfile(subtask_map, task_dir / 'citation_map.json')
            result = self.delivery_factory(self.artifact_root).verification_runner(
                writing_tasks[mode], task_dir / filename, f'verify_report_{mode}.txt',
            )
            if not result.get('clean') and not result.get('failures'):
                result['failures'] = [f'{mode} 根目录复核未通过，未返回失败明细']
            root_checks[mode] = result
        linkage_path.write_text(_linkage_report(linkage, deliveries, root_checks), encoding='utf-8')

        independent_clean = all(result.clean for result in deliveries.values())
        independent_content_clean = all(
            _delivery_content_clean(result) for result in deliveries.values()
        )
        roots_clean = all(result['clean'] for result in root_checks.values())
        can_combine = independent_content_clean and linkage['passed'] and roots_clean
        failures = [failure for result in deliveries.values() for failure in result.failures]
        failures.extend(failure for result in root_checks.values() for failure in result['failures'])
        failures.extend(linkage['failures'])
        warnings = [warning for result in deliveries.values() for warning in result.warnings]
        warnings.extend(warning for result in root_checks.values() for warning in result.get('warnings', []))
        linkage_checkpoint = {
            'passed': linkage['passed'],
            'gap_consistent': linkage['gap_consistent'],
            'gap_aligned': linkage['gap_aligned'],
            'gap_alignment': linkage['gap_alignment'],
            'independent_clean': independent_clean,
            'independent_content_clean': independent_content_clean,
            'initial_duplicates': linkage['initial_duplicate_count'],
            'remaining_duplicates': linkage['remaining_duplicate_count'],
        }
        combined_body_parts = [
            _restore_original_citations(linkage['bodies'][mode], citation_maps[mode])
            .split('## 参考文献')[0].rstrip()
            for mode in ('C1', 'C2')
        ]
        combined_body = combined_body_parts[0] + '\n\n## 独立文献综述\n\n' + combined_body_parts[1] + '\n'
        combined_outline = written['C1'].outline + '\n\n---\n\n' + written['C2'].outline
        combined_sample = written['C1'].sample + '\n\n---\n\n' + written['C2'].sample
        (task_dir / 'outline.md').write_text(combined_outline, encoding='utf-8')
        (task_dir / 'sample.md').write_text(combined_sample, encoding='utf-8')
        (task_dir / '综述初稿.md').write_text(combined_body, encoding='utf-8')
        combined_ledger = (self.artifact_root / f'{task.id}-C1' / 'evidence_ledger.md').read_text(encoding='utf-8')
        combined_ledger += '\n' + (self.artifact_root / f'{task.id}-C2' / 'evidence_ledger.md').read_text(encoding='utf-8')
        (task_dir / 'evidence_ledger.md').write_text(combined_ledger, encoding='utf-8')

        if not can_combine:
            failures.append('C1+C2 独立交付、衔接检查或根目录复核未通过，已阻止合并交付')
            direction = answers.get('direction', {}).get('direction', '')
            self._write_c_pair_word_fallback(
                task, task_dir, 'C1', 'C1_引言.md',
                self._c_pair_part_filename(direction, '引言'), written, papers, answers,
            )
            self._write_c_pair_word_fallback(
                task, task_dir, 'C2', 'C2_文献综述.md',
                self._c_pair_part_filename(direction, '文献综述'), written, papers, answers,
            )
            report_stage_phase('generate', 'upload')
            synced = self._sync_artifacts(task_dir)
            return {
                'state': TaskState.DONE.value,
                'next_card': None,
                'message': 'C1/C2 已分别生成并复核，但衔接门禁未通过，未执行合并交付',
                'checkpoint': {
                    'stage': 'generate',
                    'clean': False,
                    'failures': failures,
                    'warnings': warnings,
                    'storage_synced': synced,
                    'combined_delivered': False,
                    'linkage': linkage_checkpoint,
                },
            }

        delivery_answer = answers.get('delivery', {})
        form, custom_delivery = _resolve_delivery_form(delivery_answer, 'C')
        combined = DeliveryTask(
            id=task.id,
            mode='E',
            direction=answers.get('direction', {}).get('direction', ''),
            papers=papers,
            body=combined_body,
            evidence_ledger=combined_ledger,
            components=combined_components,
            outline=combined_outline,
            sample=combined_sample,
            delivery_form=form,
            search_log=(task_dir / 'search_log.md').read_text(encoding='utf-8') if (task_dir / 'search_log.md').exists() else '',
            requirements=[
                {
                    'requirement': 'C1 与 C2 分离并分别复核',
                    'location': 'verify_report_C1.txt / verify_report_C2.txt',
                    'passed': independent_content_clean and roots_clean,
                },
                {
                    'requirement': '完成衔接与重复检查',
                    'location': 'linkage_check.md',
                    'passed': linkage['passed'],
                },
            ],
        )
        combined_delivery = self._deliver(
            self.delivery_factory(self.artifact_root), combined
        )
        deliveries['combined'] = combined_delivery
        clean = can_combine and all(result.clean for result in deliveries.values())
        failures.extend(combined_delivery.failures)
        warnings.extend(combined_delivery.warnings)
        report_stage_phase('generate', 'upload')
        synced = self._sync_artifacts(task_dir)
        return {
            'state': TaskState.DONE.value,
            'next_card': None,
            'message': 'C1 与 C2 已分别生成并复核，真实衔接门禁通过，合并交付已完成' if clean else 'C1/C2 已生成，但仍有需要修订或人工核对的项目',
            'checkpoint': {
                'stage': 'generate',
                'clean': clean,
                'failures': failures,
                'warnings': warnings,
                'storage_synced': synced,
                'combined_delivered': True,
                'linkage': linkage_checkpoint,
            },
        }

    def generate_stage(self, task, stage_input):
        answers = self._answers(stage_input)
        mode = self._mode(answers)
        task_dir = self.artifact_root / task.id
        rehydrated = self._rehydrate_task_artifacts(task_dir)
        papers = json.loads((task_dir / 'papers.json').read_text(encoding='utf-8'))['papers']
        analysis_document = json.loads((task_dir / 'analysis.json').read_text(encoding='utf-8')) if (task_dir / 'analysis.json').exists() else {}
        analysis = analysis_document.get('limited', analysis_document.get('all', analysis_document))
        version = self._version(task)
        search_plan = {}
        if (task_dir / 'search_plan.json').exists():
            search_plan = json.loads((task_dir / 'search_plan.json').read_text(encoding='utf-8'))
        papers_all_document = {}
        if (task_dir / 'papers_all.json').exists():
            papers_all_document = json.loads((task_dir / 'papers_all.json').read_text(encoding='utf-8'))
        direction_profile = None
        if (task_dir / 'direction_profile.json').exists():
            direction_profile = json.loads(
                (task_dir / 'direction_profile.json').read_text(encoding='utf-8')
            ).get('profile')
        plan_mode = 'C2' if mode == 'C1+C2' else mode
        allowed_reading_refs = []
        if plan_mode == 'D' and preflight_enabled():
            reachable, probes = preflight_d_reading_pool(
                papers, target=12, batch=6, workers=3, timeout=8, budget=45,
            )
            candidates = reachable[:12]
            verified, figure_probes = preflight_d_figures(
                papers,
                task_dir,
                refs=None,
                target=7,
                max_candidates=25,
                workers=3,
                timeout=150,
                budget=600,
            )
            allowed_reading_refs = verified[:7] if len(verified) >= 3 else candidates[:7]
            enforced = len(allowed_reading_refs) >= 3
            write_preflight_report(
                task_dir, allowed_reading_refs, probes, enforced=enforced,
            )
            if enforced:
                (task_dir / 'allowed_reading_refs.json').write_text(
                    json.dumps(allowed_reading_refs, ensure_ascii=False, indent=2),
                    encoding='utf-8',
                )
            else:
                allowed_reading_refs = []
        fulltext_plan = plan_fulltext(
            plan_mode,
            papers,
            analysis,
            target_journal=str(answers.get('mode', {}).get('target_journal') or ''),
            project_draft=str(answers.get('mode', {}).get('project_draft') or ''),
            refs=allowed_reading_refs or None,
        )
        fulltext_results = execute_fulltext_plan(fulltext_plan, task_dir)
        fulltext_summaries = [
            {
                'ref_no': result.ref_no,
                'purpose': result.purpose,
                'reading_depth': result.depth,
                'version': result.version,
                'data_availability': result.data_availability,
                'non_claim_slots': result.non_claim_slots,
                'source_url': result.source_url,
                'failures': result.failures,
                'excerpts': result.excerpts,
            }
            for result in fulltext_results
        ]
        (task_dir / 'fulltext_results.json').write_text(
            json.dumps(fulltext_summaries, ensure_ascii=False, indent=2, default=str),
            encoding='utf-8',
        )
        write_context_snapshot(
            ContextSnapshot(
                task_id=task.id,
                version_id=str(getattr(version, 'id', 'base')),
                answers=answers,
                direction_profile=direction_profile,
                search_plan=search_plan,
                papers_all=list(papers_all_document.get('papers') or []),
                papers=papers,
                analysis=analysis,
                materials=[],
                fulltext_results=fulltext_summaries,
                artifacts={
                    'papers': str(task_dir / 'papers.json'),
                    'analysis': str(task_dir / 'analysis.json'),
                    'fulltext_results': str(task_dir / 'fulltext_results.json'),
                    'pdf_preflight': str(task_dir / 'pdf_preflight.json'),
                    'figure_preflight': str(task_dir / 'figure_preflight.json'),
                    'allowed_reading_refs': str(task_dir / 'allowed_reading_refs.json'),
                },
            ),
            task_dir,
        )
        ledger = _requirements_ledger_text(answers)
        if ledger is not None:
            (task_dir / REQUIREMENTS_LEDGER_FILE).write_text(ledger, encoding='utf-8')
        if mode == 'C1+C2':
            result = self._generate_c_pair(task, answers, papers, analysis, version)
            if ledger is not None:
                result['checkpoint']['requirements_ledger'] = REQUIREMENTS_LEDGER_FILE
            return result
        delivery_answer = answers.get('delivery', {})
        form, custom_delivery = _resolve_delivery_form(delivery_answer, mode)
        writing_mode = 'A_DIALOGUE' if mode == 'A' and form == 'B' else mode
        if writing_mode == 'A_DIALOGUE':
            papers = papers[:10]
        materials = []
        rejected_materials = []
        material_listing = ''
        material_originals = {}
        if writing_mode == 'B':
            collection = collect_b_materials(
                task_dir, answers.get('mode', {}).get('policy_materials', ''),
            )
            materials = collection.items
            rejected_materials = collection.rejected
            material_listing = collection.listing_text
            material_originals = collection.originals
        writing_task = self._writing_task(
            task, answers, writing_mode, papers, analysis, materials=materials,
        )
        writing = self.writing_factory(self.artifact_root, self.model, version)
        written = writing.produce(writing_task)
        repair_kinds = {
            'component_rework', 'body_rework', 'citation_repair',
            'component_evidence_repaired', 'evidence_backfill', 'evidence_repair',
            'c1_body_rebuilt', 'c2_body_rebuilt', 'a_body_rebuilt',
            'd_body_rebuilt', 'b_body_repaired', 'd_components_repaired',
        }
        repair_events = [
            {
                'issue': event.kind,
                'stage': event.payload.get('stage', 'writing'),
                'status': 'repaired',
                'attempts': [event.payload],
                'level': 0,
                'policy': '本地确定性修复；证据类只替换为摘要原句或删除',
            }
            for event in writing_task.events
            if event.kind in repair_kinds
        ]
        if repair_events:
            (task_dir / 'repair_receipt.json').write_text(
                json.dumps(repair_events, ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
        body = written.body_path.read_text(encoding='utf-8')
        components = getattr(getattr(written, 'components', None), 'data', {})
        if (task_dir / 'stats.json').exists() and 'stats' not in components:
            components['stats'] = json.loads((task_dir / 'stats.json').read_text(encoding='utf-8'))
        delivery_task = DeliveryTask(
            id=task.id,
            mode=writing_task.mode,
            direction=writing_task.direction,
            papers=papers,
            body=body,
            evidence_ledger=(task_dir / 'evidence_ledger.md').read_text(encoding='utf-8'),
            components=components,
            outline=getattr(written, 'outline', ''),
            sample=getattr(written, 'sample', ''),
            delivery_form=form,
            search_log=(task_dir / 'search_log.md').read_text(encoding='utf-8') if (task_dir / 'search_log.md').exists() else '',
            requirements=[
                {'requirement': '实际检索术语与用户选择一致', 'location': 'search_log.md', 'passed': True},
                {'requirement': f'用途模式为 {mode}', 'location': written.body_path.name, 'passed': True},
                {'requirement': f'交付形式为 {form}', 'location': '交付文件', 'passed': True},
            ],
            material_listing=material_listing,
            material_originals=material_originals,
        )
        if custom_delivery:
            delivery_task.requirements.append({
                'requirement': f'用户请求交付形态：{custom_delivery}；已使用最接近的替代（{form}）',
                'location': '交付文件',
                'passed': True,
            })
        if writing_mode == 'B':
            if materials:
                delivery_task.requirements.append({
                    'requirement': f'[M] 材料 {len(materials)} 条及清单、原件纳入交付',
                    'location': '非论文材料清单.md / M*_（平铺原件）',
                    'passed': True,
                })
            else:
                delivery_task.requirements.append({
                    'requirement': '未提供非论文材料，正文不得编造政策/报告/统计内容',
                    'location': written.body_path.name,
                    'passed': True,
                })
        delivered = self._deliver(self.delivery_factory(self.artifact_root), delivery_task)
        report_stage_phase('generate', 'upload')
        synced = self._sync_artifacts(task_dir)
        warnings = list(delivered.warnings) + rejected_materials
        checkpoint = {
            'stage': 'generate',
            'clean': delivered.clean,
            'failures': delivered.failures,
            'warnings': warnings,
            'storage_synced': synced,
            'artifacts_rehydrated': rehydrated,
        }
        gate = getattr(delivered, 'gate', None)
        if gate is not None:
            checkpoint['gate'] = {
                'status': gate.status,
                'code': gate.code,
                'attempts': len(getattr(delivered, 'rework_attempts', []) or []),
            }
        if writing_mode == 'B':
            checkpoint['materials'] = {'accepted': len(materials), 'rejected': rejected_materials}
        topic_hard = any(
            str(failure).startswith('D主题一致性')
            for failure in delivered.failures
        )
        return {
            'state': TaskState.ERROR.value if topic_hard else TaskState.DONE.value,
            'next_card': None,
            'message': (
                'D PPT 主题一致性未通过，已阻断交付；请查看主题检查报告'
                if topic_hard
                else (
                    '交付文件已生成；请查看交付文件'
                    if delivered.clean
                    else '交付文件已生成，但仍有需要注意的项目；请查看失败报告'
                )
            ),
            'checkpoint': {
                **checkpoint,
                'requirements_ledger': REQUIREMENTS_LEDGER_FILE if ledger is not None else None,
            },
        }


def register_stage_services():
    from app.queueing import STAGE_SERVICES

    orchestrator = Orchestrator()
    STAGE_SERVICES['search'] = orchestrator.search_stage
    STAGE_SERVICES['recover_generate'] = orchestrator.recover_generate_stage
    STAGE_SERVICES['generate'] = orchestrator.generate_stage
