from pathlib import Path
import tomllib
for name in ['README','MASTER_PROMPT','AGENTS','TASKS','PROGRESS','CHANGELOG','docs/API','docs/DECISIONS']:
    assert Path(name+'.md').read_text().strip(), name
assert tomllib.loads(Path('.codex/config.toml').read_text())['agents']['max_depth']==1
for role in ['qa','backend','frontend','telegram','reviewer']:
    a=tomllib.loads(Path(f'.codex/agents/{role}.toml').read_text())
    assert a['name']=='cu_'+role and a['developer_instructions'] and a['description']
    if role=='reviewer':
        assert a['sandbox_mode']=='read-only'
print('Codex configuration and documentation OK')
