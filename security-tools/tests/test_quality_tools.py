import json
from pathlib import Path
from types import SimpleNamespace

from common.models import Finding
from quality import quality_runner as qr


def test_detect_languages(tmp_path):
    (tmp_path / 'app.py').write_text('x=1')
    (tmp_path / 'web.tsx').write_text('const x = 1')
    (tmp_path / 'Main.java').write_text('class Main {}')
    (tmp_path / 'node_modules').mkdir()
    (tmp_path / 'node_modules' / 'hidden.py').write_text('x=1')
    assert qr.detect_languages(tmp_path) == {'python', 'javascript', 'java'}


def test_json_parsers_normalize_findings(tmp_path):
    data=[{'filename':str(tmp_path/'a.py'),'code':'F401','message':'unused import','location':{'row':4,'column':1}}]
    out=qr._parse_json('ruff',data,tmp_path)
    assert len(out)==1 and out[0].source_tool=='ruff'
    assert out[0].file_path=='a.py' and out[0].line_start==4


def test_text_parser_handles_mypy_and_flake8(tmp_path):
    out=qr._parse_text('mypy','src/a.py:12:4: error: incompatible type',tmp_path)
    assert len(out)==1 and out[0].line_start==12 and out[0].file_path=='src/a.py'


def test_no_supported_language_is_skipped(tmp_path):
    (tmp_path/'README.md').write_text('# hi')
    result=qr.scan(str(tmp_path),'scan-1')
    assert result.tool_executions[0].status=='skipped'


def test_missing_tools_report_skipped_not_clean(tmp_path, monkeypatch):
    (tmp_path/'app.py').write_text('x=1')
    monkeypatch.setattr(qr,'_commands',lambda root, langs: [])
    result=qr.scan(str(tmp_path),'scan-2')
    statuses={x.tool_name:x.status for x in result.tool_executions}
    assert statuses['ruff']=='skipped'
    assert statuses['bandit']=='skipped'
    assert statuses['sonarqube']=='skipped'


def test_tool_failure_does_not_abort_following_tools(tmp_path, monkeypatch):
    (tmp_path/'app.py').write_text('x=1')
    monkeypatch.setattr(qr,'_commands',lambda root, langs: [('ruff',['ruff'],'json'),('pylint',['pylint'],'json')])
    calls=[]
    def fake_run(cmd, timeout, scan_id):
        calls.append(cmd[0])
        if cmd[0]=='ruff': raise RuntimeError('simulated failure')
        return SimpleNamespace(returncode=0,stdout='[]',stderr='')
    monkeypatch.setattr(qr.proc,'run',fake_run)
    result=qr.scan(str(tmp_path),'scan-3')
    statuses={x.tool_name:x.status for x in result.tool_executions}
    assert calls==['ruff','pylint']
    assert statuses['ruff']=='failed' and statuses['pylint']=='success'


def test_full_profile_includes_quality_runner():
    import orchestrator
    assert orchestrator.quality_runner in orchestrator.PROFILES['full']
    assert orchestrator.PROFILES['quality'] == [orchestrator.quality_runner]


def test_pmd_json_parser_maps_priority_and_location(tmp_path):
    data={'files':[{'filename':str(tmp_path/'src'/'A.java'),'violations':[{'priority':2,'beginline':9,'begincolumn':3,'rule':'AvoidFoo','description':'Avoid foo'}]}]}
    out=qr._parse_json('pmd',data,tmp_path)
    assert len(out)==1 and out[0].severity=='MEDIUM'
    assert out[0].file_path=='src/A.java' and out[0].line_start==9
