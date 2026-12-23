"""Focused regression checks for the bounded #177 candidate, Qt optional."""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import ui_adoption_support as policy

ROOT = Path(__file__).resolve().parents[1]
# Revision that integrated the #177 evidence, with every input as it was tested.
TESTED_REVISION = 'f394ece9d139b9af1a0ae14faea5d7982816a33a'
# Sources that kept evolving after #177. The archive is checked against the
# tested revision for these paths only, so it says nothing about the current
# window. Every other input must still match the working tree.
# The probe drives that window by its button labels, so it moves with it.
SUPERSEDED = ('woff/p0_desktop/', 'scripts/ui_adoption_probe.py')


def _historical_p0_input_names() -> set[str]:
    tested = subprocess.check_output(
        ['git', 'ls-tree', '-r', '--name-only', TESTED_REVISION, '--', *SUPERSEDED], cwd=ROOT, text=True
    ).splitlines()
    assert tested, 'Tested window sources must stay reachable'
    current = policy.provenance()['input_sha256']
    return {name for name in current if not name.startswith(SUPERSEDED)} | set(tested)


def _historical_p0_input_bytes(name: str) -> bytes:
    if name.startswith(SUPERSEDED):
        return subprocess.check_output(['git', 'show', f'{TESTED_REVISION}:{name}'], cwd=ROOT)
    raw = (ROOT / name).read_bytes()
    if name != 'pyproject.toml':
        return raw
    # #187 adds only two source-preview package exclusions, and #153 removes only
    # the `windows` extra, whose pywin32 was never imported. Authenticate the
    # historical metadata from the exact integrated base, and require EVERY
    # current metadata byte to equal that base plus the explicit bounded delta.
    # This does not relabel the old package evidence as a new preview execution.
    base = subprocess.check_output(
        ['git', 'show', '10be2bbd923b69720fe4aa3f64de17bc41187779:pyproject.toml'], cwd=ROOT
    ).replace(b'\r\n', b'\n')
    before = b'"woff.p0_desktop.*"]'
    after = b'"woff.p0_desktop.*", "woff.source_preview_desktop", "woff.source_preview_desktop.*"]'
    unused_extra = b'windows = ["pywin32>=306; platform_system == \'Windows\'"]\n'
    assert base.count(before) == base.count(unused_extra) == 1
    current = base.replace(before, after).replace(unused_extra, b'')
    assert raw.replace(b'\r\n', b'\n') == current, 'Unapproved package metadata drift'
    return base


def test_preview_exclusion_does_not_weaken_historical_p0_metadata_check(monkeypatch):
    actual = Path.read_bytes
    def changed(path):
        raw = actual(path)
        return raw.replace(b'watchdog>=3.0', b'watchdog>=99.0') if path == ROOT / 'pyproject.toml' else raw
    monkeypatch.setattr(Path, 'read_bytes', changed)
    with pytest.raises(AssertionError, match='Unapproved package metadata drift'):
        _historical_p0_input_bytes('pyproject.toml')


def test_only_the_superseded_window_is_read_from_the_tested_revision(monkeypatch):
    actual = Path.read_bytes
    monkeypatch.setattr(Path, 'read_bytes', lambda path: actual(path) + b'drift')
    for name in _historical_p0_input_names() - {'pyproject.toml'}:
        drifted = _historical_p0_input_bytes(name).endswith(b'drift')
        assert drifted is not name.startswith(('woff/p0_desktop/', 'scripts/ui_adoption_probe.py')), name


def test_optional_dependency_policy():
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        import pip._vendor.tomli as tomllib  # type: ignore[no-redef]
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']
    assert project['optional-dependencies']['ui'] == ['PySide6==6.11.2']
    assert not any('pyside' in dep.lower() or 'pyqt' in dep.lower() for dep in project['dependencies'])


@pytest.mark.parametrize('alternate', ['PyQt5', 'PyQt6', 'PySide2', 'PySide'])
@pytest.mark.parametrize('discovery', ['metadata', 'import'])
def test_reject_mixed_bindings(monkeypatch, alternate, discovery):
    names = ['PySide6', alternate] if discovery == 'metadata' else ['PySide6']
    monkeypatch.setattr(policy.metadata, 'distributions', lambda: [SimpleNamespace(metadata={'Name': n}) for n in names])
    monkeypatch.setattr(policy.importlib.util, 'find_spec', lambda name: object() if name in (['PySide6', alternate] if discovery == 'import' else []) else None)
    with pytest.raises(RuntimeError, match='Expected Qt bindings'):
        policy.check_bindings()


def test_base_requires_zero_bindings_and_ui_exact_version(monkeypatch):
    monkeypatch.setattr(policy.metadata, 'distributions', lambda: [])
    monkeypatch.setattr(policy.importlib.util, 'find_spec', lambda name: None)
    assert policy.check_bindings(base=True) == {'bindings': [], 'versions': {}}
    with pytest.raises(RuntimeError):
        policy.check_bindings()
    monkeypatch.setattr(policy.importlib.util, 'find_spec', lambda name: object() if name == 'PySide6' else None)
    monkeypatch.setattr(policy.metadata, 'version', lambda name: '6.11.1')
    with pytest.raises(RuntimeError, match='must all be'):
        policy.check_bindings()
    with pytest.raises(RuntimeError):
        policy.check_bindings(base=True)


@pytest.mark.parametrize('path', [
    'PySide6/Qt/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll',
    'PySide6/Qt/lib/libQt6VirtualKeyboard.so.6', 'PySide6/Qt6Quick.dll',
    'PySide6/Qt/plugins/imageformats/qpdf.dll', 'PySide6/Qt/plugins/tls/qopensslbackend.dll',
    'PySide6/Qt/plugins/platforms/qfuture.dll', 'PyQt6/QtCore.pyd',
])
def test_forbidden_bundle_components_fail_closed(path):
    assert not policy.allowed_qt_file(path)


def test_allow_retained_widgets_platform_and_svg():
    for name in ['PySide6/Qt6Widgets.dll', 'PySide6/Qt/lib/libQt6Svg.so.6',
                 'PySide6/Qt/plugins/platforms/qwindows.dll', 'PySide6/QtTest.pyd']:
        assert policy.allowed_qt_file(name)


def test_candidate_boundary_and_historical_render_inputs_unchanged():
    forbidden = {'sqlite3', 'requests', 'watchdog', 'woff.database', 'woff.parsers', 'woff.repositories', 'woff.woff_watchdog'}
    for filename in ['ui_adoption_launcher.py', 'scripts/ui_adoption_probe.py', 'scripts/ui_adoption_support.py']:
        for node in ast.walk(ast.parse((ROOT / filename).read_text())):
            names = ([n.name for n in node.names] if isinstance(node, ast.Import) else
                     [node.module or ''] if isinstance(node, ast.ImportFrom) else [])
            assert not any(n == f or n.startswith(f + '.') for n in names for f in forbidden)
    for name in ['woff/p0_desktop/fixtures.py',
                 'woff/ui_contracts.py', 'p0_desktop.spec', 'build.spec']:
        prior = subprocess.check_output(['git', 'rev-parse', f'741bad8192517c4ade38e9e718845f086beff849:{name}'], cwd=ROOT).strip()
        # Git's canonical blob respects checkout LF/CRLF filters on Windows.
        current = subprocess.check_output(['git', 'hash-object', f'--path={name}', name], cwd=ROOT).strip()
        assert current == prior


@pytest.mark.skipif(policy.importlib.util.find_spec('PySide6') is None, reason='Optional UI extra unavailable')
@pytest.mark.parametrize('scale', ['1', '1.25', '1.5', '2'])
def test_actual_candidate_keyboard_and_accessibility(tmp_path, scale):
    output = tmp_path / 'smoke.json'
    result = subprocess.run([sys.executable, 'ui_adoption_launcher.py', '--smoke', '--evidence', str(output)],
                            cwd=ROOT, env=dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_SCALE_FACTOR=scale),
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    data = json.loads(output.read_text())
    assert data['status'] == 'passed'
    assert len(data['controls']) == 10
    assert data['environment']['qt'] == policy.VERSION
    assert len(data['layout']) == 5
    assert all(row['brand_advance'] <= row['brand_available'] for row in data['layout'])
    assert len(data['selector_focus']) == 3
    assert all(row['qt_accessible_focused'] for row in data['selector_focus'])
    assert data['basic_windows_uia'] == 'not measured by Qt interface probe'


def test_pre_fix_evidence_remains_intact_and_truthful():
    evidence = ROOT / 'docs/ui/evidence/issue-177-adoption'
    assert evidence.is_dir(), 'Committed adoption evidence must not disappear'
    assert hashlib.sha256((evidence / 'index.json').read_bytes()).hexdigest() == '74d2f06ac5a7299bd39eea336dc4c8f245438d0788c0b0881c8f5133964f58b6'
    index = json.loads((evidence / 'index.json').read_text())
    assert index['physical_windows10_delta'] == 'pending'
    assert index['adr_status'] == 'Proposed'
    assert index['p1_authorized'] is False
    required = {f'source-linux-py{v}.json' for v in ('310', '311', '312', '313', '314')}
    required |= {f'{kind}-{system}-py{v}.json' for system in ('linux', 'windows')
                 for v in ('310', '314') for kind in ('bundled', 'inventory')}
    required |= {f'{kind}-windows-py{v}.json' for v in ('310', '314') for kind in ('source', 'hosted-uia')}
    assert set(index['sha256']) == required
    expected_inputs = _historical_p0_input_names()
    for relative, expected in index['sha256'].items():
        path = evidence / relative
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
        report = json.loads(path.read_text(encoding='utf-8-sig'))
        record = report['provenance']
        assert record['input_tree_dirty'] is False
        assert len(record['revision']) == 40
        inputs = record['input_sha256']
        assert set(inputs) == expected_inputs
        assert record['input_digest'] == hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        # Authorized correction supersedes these inputs; the pre-fix archive
        # stays byte-identical and is never advertised as current execution.
        corrected = {'woff/p0_desktop/window.py', 'scripts/ui_adoption_probe.py',
                     'scripts/validate_ui_adoption_windows.ps1'}
        for name, digest in inputs.items():
            if name in corrected:
                continue
            data = _historical_p0_input_bytes(name)
            candidates = [data]
            try:
                data.decode('utf-8')
            except UnicodeDecodeError:
                pass
            else:
                # Raw evidence retains native bytes; Git checkouts may use CRLF.
                canonical = data.replace(b'\r\n', b'\n')
                candidates.extend([canonical, canonical.replace(b'\n', b'\r\n')])
            assert digest in {hashlib.sha256(value).hexdigest() for value in candidates}, name
        if 'inventory' in relative:
            assert all(policy.allowed_qt_file(f['path']) for f in report['files'])
            assert report['provenance']['environment']['qt'] == policy.VERSION
        else:
            assert report['status'] == 'passed'
        if 'hosted-uia' in relative:
            assert report['physical_windows10'] is False
            assert len(report['controls']) == 10
            assert all(c['focusable'] for c in report['controls'])


@pytest.mark.skipif(policy.importlib.util.find_spec('PySide6') is None, reason='Optional UI extra unavailable')
def test_compact_rail_reserves_native_brand_metrics():
    # Deterministically exercise metrics wider than the original 120px slot,
    # including on hosts without the Windows Georgia font.
    code = """
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from woff.p0_desktop.window import P0Window
app = QApplication([])
w = P0Window()
w.show()
w.brand_name.setText('WoFF Mate WWWW')
w.resize(680, 520)
QTest.qWait(100)
advance = w.brand_name.fontMetrics().horizontalAdvance(w.brand_name.text())
assert advance > 120
assert w.brand_name.width() >= advance, (advance, w.brand_name.width())
assert w.brand_symbol.geometry().right() < w.brand_name.geometry().left()
w.close()
"""
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT,
                            env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


def test_post_fix_evidence_is_complete_and_bound_to_tested_candidate():
    root = ROOT / 'docs/ui/evidence/issue-177-correction'
    index = json.loads((root / 'index.json').read_text())
    assert index['physical_windows10_delta'] == 'pending'
    assert index['adr_status'] == 'Proposed' and not index['p1_authorized']
    assert index['adoption_conclusion'] == 'success'
    matrix = [f'linux-py{v}' for v in ('310', '311', '312', '313', '314')]
    matrix += ['windows-py310', 'windows-py314']
    required = {f'{case}/{name}.json' for case in matrix
                for name in ('source', 'source-scale-1.25', 'source-scale-1.5', 'source-scale-2')}
    required |= {f'{system}-py{v}/{name}.json' for system in ('linux', 'windows')
                 for v in ('310', '314') for name in ('bundled', 'inventory')}
    required |= {f'windows-py{v}/hosted-uia.json' for v in ('310', '314')}
    assert set(index['sha256']) == required
    current = _historical_p0_input_names()
    for relative, digest in index['sha256'].items():
        path = root / relative
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        report = json.loads(path.read_text(encoding='utf-8-sig'))
        record = report['provenance']
        assert record['revision'] == index['execution_revision']
        assert record['input_tree_dirty'] is False
        inputs = record['input_sha256']
        assert set(inputs) == current
        assert record['input_digest'] == hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        for name, expected in inputs.items():
            raw = _historical_p0_input_bytes(name)
            candidates = [raw]
            try:
                raw.decode('utf-8')
            except UnicodeDecodeError:
                pass
            else:
                canonical = raw.replace(b'\r\n', b'\n')
                candidates.extend([canonical, canonical.replace(b'\n', b'\r\n')])
            assert expected in {hashlib.sha256(data).hexdigest() for data in candidates}, name
        if path.name == 'inventory.json':
            assert all(policy.allowed_qt_file(item['path']) for item in report['files'])
        else:
            assert report['status'] == 'passed'
        if path.name.startswith('source') or path.name == 'bundled.json':
            assert len(report['layout']) == 5
            assert all(row['brand_advance'] <= row['brand_available'] for row in report['layout'])
            assert len(report['selector_focus']) == 3
            assert all(row['widget_focus'] and row['qt_accessible_focused'] for row in report['selector_focus'])
        if path.name == 'hosted-uia.json':
            assert report['physical_windows10'] is False
            assert len(report['selector_keyboard']) == 2
            assert all(row['tab_focus_verified'] and row['has_keyboard_focus_observed']
                       and row['shift_tab_verified'] and row['up_restored']
                       and row['before'] != row['after_down'] for row in report['selector_keyboard'])
            inventory = path.with_name('inventory.json')
            assert report['inventory_sha256'] == hashlib.sha256(inventory.read_bytes()).hexdigest()


def test_physical_windows10_completion_preserves_raw_reports_and_attestation():
    root = ROOT / 'docs/ui/evidence/issue-177-physical-windows10'
    index = json.loads((root / 'index.json').read_text())
    assert index['bounded_adoption_readiness'] == 'complete'
    assert index['tested_head'] == 'f1346f99287df4202ad6495eae17acef520d4c34'
    assert index['ci_merge_checkout'] == 'c35fe885c7f8ffeabfd3d00c773042f2fa01845b'
    assert index['tested_head'] != index['ci_merge_checkout']
    assert index['workflow_run'] == 37215636055
    assert index['adr_status'] == 'Proposed' and not index['p1_authorized']
    assert not index['product_gates_approved'] and not index['repeated_r2_performed']
    assert index['real_windows_display_scales_percent'] == [100, 125, 150, 200]
    assert index['raw_reports_byte_identical'] is True
    expected_names = {f'physical-windows10-{scale}.json' for scale in (100, 125, 150, 200)}
    assert set(index['sha256']) == expected_names | {'run-8-inventory.json'}
    inventory_path = root / 'run-8-inventory.json'
    inventory = json.loads(inventory_path.read_text(encoding='utf-8-sig'))
    assert hashlib.sha256(inventory_path.read_bytes()).hexdigest() == index['inventory_sha256']
    assert all(policy.allowed_qt_file(item['path']) for item in inventory['files'])
    executable = next(item for item in inventory['files'] if item['path'] == 'WoFFMateAdoption.exe')
    assert executable['sha256'] == index['executable_sha256']
    expected_roles = {'Skip to content': 'ControlType.Button',
                      'Select synthetic career': 'ControlType.ComboBox',
                      'P0 fixture state': 'ControlType.ComboBox'}
    expected_roles.update({name: 'ControlType.CheckBox' for name in
                           ('Operations', 'Pilot Dossier', 'Missions', 'Squadron',
                            'War Diary', 'Reports', 'Data & System Status')})
    for name in expected_names:
        data = (root / name).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        assert digest == index['sha256'][name] == '56441592b93c933fed2edc6cc3ae33859322db272a0d70cc083f4d6aa4d5f6f1'
        assert len(data) == 29491
        report = json.loads(data.decode('utf-8-sig'))
        assert report['status'] == 'passed' and report['physical_windows10'] is True
        assert report['os'] == {'caption': 'Microsoft Windows 10 Pro', 'version': '10.0.19045', 'build': '19045'}
        assert report['inventory_sha256'] == index['inventory_sha256']
        assert report['executable_sha256'] == index['executable_sha256']
        assert report['provenance'] == inventory['provenance']
        assert {c['name']: c['role'] for c in report['controls']} == expected_roles
        assert all(c['focusable'] for c in report['controls'])
        assert {c['name'] for c in report['selector_keyboard']} == {'Select synthetic career', 'P0 fixture state'}
        assert all(c['tab_focus_verified'] and c['shift_tab_verified'] and c['has_keyboard_focus_observed']
                   and c['up_restored'] and c['before'] != c['after_down'] for c in report['selector_keyboard'])
        assert len(report['programmatic_combo_focus_warnings']) == 2
        assert report['visible_focus_manual'] == 'pending maintainer observation'
        assert report['physical_layout_delta'].startswith('pending:')
    record = inventory['provenance']
    assert record['revision'] == index['ci_merge_checkout'] and record['input_tree_dirty'] is False
    assert record['environment']['bindings'] == ['PySide6']
    assert record['environment']['qt'] == policy.VERSION
    assert record['environment']['python'] == '3.10.11'
    assert all(v == policy.VERSION for v in record['environment']['versions'].values())
    inputs = record['input_sha256']
    assert set(inputs) == _historical_p0_input_names()
    assert record['input_digest'] == hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    for name, expected in inputs.items():
        data = _historical_p0_input_bytes(name)
        candidates = [data]
        try:
            data.decode('utf-8')
        except UnicodeDecodeError:
            pass
        else:
            canonical = data.replace(b'\r\n', b'\n')
            candidates.extend([canonical, canonical.replace(b'\n', b'\r\n')])
        assert expected in {hashlib.sha256(value).hexdigest() for value in candidates}, name
    attestation = (root / index['manual_attestation']).read_text()
    for scale, checks in index['manual_checks_by_scale'].items():
        assert set(checks.values()) == {'passed'}
        assert f'| {scale}% | passed | passed | passed | passed | passed | passed | passed | none |' in attestation
    assert 'validator does not encode active Windows display' in attestation
    assert 'separate manual attestation above resolves' in attestation
    graph = (ROOT / 'docs/architecture/project-graph.yaml').read_text()
    item = graph.split('  issue-177:\n', 1)[1].split('  review-r2:\n', 1)[0]
    assert 'state: done' in item
